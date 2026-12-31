"""Count the visits of a published guide, and keep no address of a reader.

The web server writes a note of each request into a file.  Before a note is
written, the address of the reader is shortened to its network, the address of
the linking page to its site, and everything else that a browser sends is left
out (deploy/README.md has the settings for Caddy).  At midnight the web server
closes the file of the day and begins a new one.

``mostlyright visits`` reads the closed files, adds what they hold to the
counts of their days, and deletes them.  What stays is one small file for each
day: how many pages browsers were shown and from how many networks, by page,
by country and by linking site, and which files they fetched; which data files
programs and feed readers fetched, by the kind or name of the program and by
country; how many subscribers a feed reader says that it has; and which robots
came.  No address is kept, shortened or not.

The counts say less than they seem to.  A robot that calls itself a browser is
counted as one, several readers behind one network are one network, and one
reader on two networks is two.  They show whether the guide is read at all,
from where, and which sites send readers.

A data file fetched by a program is not yet a person who uses it: the program
can be a test, or a crawler that does not say so.  Such a crawler is counted by
the tool that it names, or as one of the "other programs".  One program that
fetches every log is counted once for each log, and one that reads a file in
parts once for each part; the number of networks shows that it was one.  Its
country is that of the computer it runs on, which can be far from the person
who started it.
"""

from __future__ import annotations

import bisect
import csv
import gzip
import ipaddress
import json
import os
import re
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .fonts import FACES, FOLDER
from .naming import PROGRAM

#: The version of the files of counts.  Since version 2 the data files that programs and
#: feed readers fetched are counted apart (`programs` and `feed_readers`); in a file of
#: version 1 these requests are among the robots.
COUNTS_FORMAT = 2

#: What a file of version 2 holds beside what one of version 1 does.
_TOLD_APART = ("programs", "feed_readers")

#: The name of the file that the web server is writing to; closed files carry
#: the moment they were closed between this stem and the ending.
ACTIVE = "access.log"

#: The country of a network that the table does not hold.
UNKNOWN = "??"

#: The file in the folder of counts that lists the closed files already counted.
LEDGER = "counted.json"

#: How many names the ledger keeps: closed files are deleted once counted, so
#: the list only has to bridge a run that was interrupted.
LEDGER_SIZE = 200

#: Files that browsers fetch by themselves; they say nothing about a reader.
_ICONS = ("/favicon.ico", "/apple-touch-icon.png", "/apple-touch-icon-precomposed.png")

#: The typefaces of the pages, which a browser fetches with a page and not because a
#: reader asked for them; a guide can lie in a folder of its site, so the end counts.
_FONTS = tuple(f"/{FOLDER}{name}" for name, *_ in FACES)

#: The data files of the guide that lie beside its main page; the files of the editions
#: and the logs lie in folders of their own (see `data_file`).
DATA_FILES = ("report.json", "report.md", "feed.xml", "answers.csv.gz")

#: How the web server answers a request that gets its file: with the whole file, with a
#: part of it, or with the word that it has not changed since the last time.  The last is
#: what a feed reader is told most of the time.
_FETCHED = (200, 206, 304)

#: What a feed reader calls itself, in small letters, and the name it is counted under.
#: The first match counts, and it counts before the names of the robots: Gwene, a gateway
#: that passes feeds on as news, writes "Googlebot" beside its own name.
_FEED_READERS = (
    ("feedly", "Feedly"),
    ("inoreader", "Inoreader"),
    ("newsblur", "NewsBlur"),
    ("feedbin", "Feedbin"),
    ("theoldreader", "The Old Reader"),
    ("netnewswire", "NetNewsWire"),
    ("miniflux", "Miniflux"),
    ("freshrss", "FreshRSS"),
    ("tiny tiny rss", "Tiny Tiny RSS"),
    ("akregator", "Akregator"),
    ("liferea", "Liferea"),
    ("newsboat", "Newsboat"),
    ("gwene/", "Gwene"),
    ("reeder/", "Reeder"),
    ("thunderbird/", "Thunderbird"),
)

#: What a robot calls itself, in small letters, and the name it is counted under.
#: The first match counts.  Search engines, the crawlers of AI makers, archives
#: and the fetchers that draw a preview when a link is shared are named; every
#: other robot is counted as "other robots".
_NAMED = (
    ("googlebot", "Google"),
    ("google-inspectiontool", "Google"),
    ("googleother", "Google"),
    ("google-extended", "Google"),
    ("adsbot-google", "Google"),
    ("mediapartners-google", "Google"),
    ("feedfetcher-google", "Google"),
    ("bingbot", "Bing"),
    ("msnbot", "Bing"),
    ("bingpreview", "Bing"),
    ("duckduckbot", "DuckDuckGo"),
    ("duckassistbot", "DuckDuckGo"),
    ("yandex", "Yandex"),
    ("baiduspider", "Baidu"),
    ("applebot", "Apple"),
    ("gptbot", "OpenAI"),
    ("chatgpt-user", "OpenAI"),
    ("oai-searchbot", "OpenAI"),
    ("claudebot", "Anthropic"),
    ("claude-user", "Anthropic"),
    ("claude-searchbot", "Anthropic"),
    ("anthropic-ai", "Anthropic"),
    ("perplexitybot", "Perplexity"),
    ("perplexity-user", "Perplexity"),
    ("mistralai-user", "Mistral"),
    ("ccbot", "Common Crawl"),
    ("archive.org_bot", "Internet Archive"),
    ("ia_archiver", "Internet Archive"),
    ("amazonbot", "Amazon"),
    ("bytespider", "ByteDance"),
    ("petalbot", "Huawei"),
    ("meta-externalagent", "Meta"),
    ("facebookexternalhit", "link preview: Meta"),
    ("facebot", "link preview: Meta"),
    ("whatsapp", "link preview: WhatsApp"),
    ("telegrambot", "link preview: Telegram"),
    ("slackbot", "link preview: Slack"),
    ("slack-imgproxy", "link preview: Slack"),
    ("discordbot", "link preview: Discord"),
    ("twitterbot", "link preview: X"),
    ("linkedinbot", "link preview: LinkedIn"),
    ("redditbot", "link preview: Reddit"),
    ("mastodon", "link preview: Mastodon"),
    ("bluesky", "link preview: Bluesky"),
    ("skypeuripreview", "link preview: Microsoft"),
    ("iframely", "link preview: Iframely"),
    ("semrushbot", "Semrush"),
    ("ahrefsbot", "Ahrefs"),
    ("mj12bot", "Majestic"),
    ("dotbot", "Moz"),
)

#: Words by which a robot says that it walks, watches or tests sites.
_CRAWLER_WORDS = (
    "bot",
    "crawl",
    "spider",
    "slurp",
    "scan",
    "monitor",
    "check",
    "probe",
    "preview",
    "headless",
    "phantomjs",
    "lighthouse",
    "pingdom",
    "uptime",
    "zgrab",
    "masscan",
    "nmap",
    "nuclei",
    "censys",
    "expanse",
    "measurement",
)

#: Words that mark any other program that is not a browser a person reads with.
_PROGRAM_WORDS = (
    "fetch",
    "curl",
    "wget",
    "python",
    "go-http-client",
    "java/",
    "okhttp",
    "libwww",
    "httpclient",
    "http-client",
    "node-fetch",
    "axios",
    "ruby",
    "perl",
    "php/",
    "postman",
    "feed",
    "rss",
)

#: The words are looked for anywhere in a name, because most robots write theirs in one
#: word, as in "SomeNewBot".  These hold such a word, or the name of a robot, by chance:
#: names of phones and of an app, with which a person reads, and the word "feedback".
_BY_CHANCE = re.compile(r"\b(?:cubot|yandexsearch)|feedback")

#: What a program says that it is like: a feed reader writes "like FeedFetcher-Google", a
#: crawler "treat like Googlebot".  It is not the program that it names there, but it is no
#: browser either: only the search for a listed name leaves these words out (`_listed`).
_COMPARED = re.compile(r"\b(?:like|compatible with|fake)[ -][\w-]+")

#: The kinds of program that fetch data files, each with what its name holds, in small
#: letters.  The first match counts: R, Julia and Python can name curl beside themselves.
#: The functions that come with R name only the library ("libcurl/8.5.0"), and any other
#: program may do the same: that name is a kind of its own.  So is the program of the
#: guide, for whoever downloads the data files with a command of it.
_KINDS = (
    (PROGRAM, re.compile(rf"^{PROGRAM}\b")),
    ("R", re.compile(r"^r/|\br \(\d|\br-curl/|\bhttr2?/|\brstudio\b")),
    ("Julia", re.compile(r"\bjulia/|\bhttp\.jl/")),
    ("Python", re.compile(r"python|pandas|aiohttp|pycurl")),
    ("Java", re.compile(r"\bjava(?!script|[;)])|okhttp")),
    ("JavaScript", re.compile(r"^node\b|node-fetch|\bundici\b|\baxios/|^deno/|^bun/")),
    ("Go", re.compile(r"\bgo-http-client|\bgo-resty")),
    ("Wget", re.compile(r"^wget")),
    ("curl", re.compile(r"^curl/")),
    ("libcurl", re.compile(r"^libcurl/")),
)

#: For how many people a feed reader says that it fetches a feed.
_SUBSCRIBERS = re.compile(r"(?<![\d.,])(\d{1,9}) subscribers?\b")

#: What every browser of today puts into its name.
_BROWSER_MARKS = ("Chrome/", "Safari/", "Firefox/", "Edg/", "OPR/", "Version/")

OTHER_ROBOTS = "other robots"
OTHER_PROGRAMS = "other programs"
OTHER_FEED_READERS = "other feed readers"


def network(address: str) -> str:
    """Return the network of an address, or an empty text for what is no address.

    The network is the first 24 bits of an IPv4 address and the first 48 bits
    of an IPv6 address, written as an address whose other bits are zero.  The
    web server shortens an address in the same way before it writes a note;
    done again here, nothing longer can pass, whatever the note holds.
    """
    try:
        parsed = ipaddress.ip_address(address.strip())
    except ValueError:
        return ""
    if parsed.version == 6 and parsed.ipv4_mapped is not None:
        parsed = parsed.ipv4_mapped
    bits = 24 if parsed.version == 4 else 48
    return str(ipaddress.ip_network((parsed, bits), strict=False).network_address)


def _small(agent: str) -> str:
    """Return the name of a program in small letters, without the words that mislead by chance."""
    return _BY_CHANCE.sub("", agent.lower())


def _listed(small: str, names: tuple[tuple[str, str], ...]) -> str:
    """Return the name that stands beside the first mark found, or an empty text.

    A program is never the one that it only says it is like.
    """
    its_own = _COMPARED.sub("", small)
    return next((name for mark, name in names if mark in its_own), "")


def reader(agent: str) -> str:
    """Return an empty text for a browser, or the name a robot is counted under.

    A program that is no browser is a robot here, whatever it is for.  A page shown inside
    an app on an iPhone can come with the name of the engine alone, without that of a
    browser: that is a person who reads.
    """
    small = _small(agent)
    a_browsers_name = agent.startswith("Mozilla/") and (
        any(mark in agent for mark in _BROWSER_MARKS)
        or ("AppleWebKit/" in agent and "Mobile/" in agent)
    )
    # Inside a browser's name, that of a feed reader stands for an app that shows the page
    # to a person, as NetNewsWire does; anywhere else it is the program that fetches the
    # feed.  A name with "feed" or "rss" in it, such as Feedly's, is a robot's in both
    # places: programs that fetch feeds write these words beside a browser's name as well.
    if not a_browsers_name and (name := _listed(small, _FEED_READERS)):
        return f"feed reader: {name}"
    if name := _listed(small, _NAMED):
        return name
    if a_browsers_name and not any(word in small for word in (*_CRAWLER_WORDS, *_PROGRAM_WORDS)):
        return ""
    return OTHER_ROBOTS


def _is_unknown(agent: str) -> bool:
    """Say whether a program is no browser, is on no list here and names itself no crawler."""
    small = _small(agent)
    if reader(agent) != OTHER_ROBOTS or _listed(small, _FEED_READERS):
        return False
    return not any(word in small for word in _CRAWLER_WORDS)


def program(agent: str) -> str:
    """Return the kind of a program that is neither a browser nor a robot of the web.

    The text is empty for a browser, for a robot or a feed reader that is listed by name,
    and for a robot that says what it is: with a word such as "crawler", or, when no kind
    is known, with the address of a page for those whose site it visits ("+https://").
    """
    if not _is_unknown(agent):
        return ""
    small = _small(agent)
    kind = next((kind for kind, mark in _KINDS if mark.search(small)), "")
    return kind or ("" if "+http" in small else OTHER_PROGRAMS)


def subscribers(agent: str) -> int:
    """Return for how many subscribers a feed reader says that it fetches a feed, or 0."""
    found = _SUBSCRIBERS.search(agent.lower())
    return int(found.group(1)) if found else 0


def feed_reader(agent: str) -> str:
    """Return the name of a feed reader, or an empty text for any other program.

    One that is not listed is told by a name that speaks of feeds or of subscribers, and
    counted as one of the other feed readers.
    """
    small = _small(agent)
    if name := _listed(small, _FEED_READERS):
        return name
    if _is_unknown(agent) and ("feed" in small or "rss" in small or subscribers(agent)):
        return OTHER_FEED_READERS
    return ""


def data_file(path: str) -> str:
    """Return the name under which a data file of the guide is counted, or an empty text.

    The guide can lie in a folder of its site, so the end of the path counts.  All logs
    have one name: a log begins with the time of its run or ends in ".eval".  Another file
    beside them, such as a list of the logs, has its own.
    """
    name = path.rsplit("/", 1)[-1]
    if name and "/logs/" in path:
        return "logs" if name[0].isdigit() or name.endswith(".eval") else name
    if name in DATA_FILES or ("/editions/" in path and name.endswith(".jsonl")):
        return name
    return ""


def site_of(address: str) -> str:
    """Return the site of a linking page: its host name in small letters, without a port."""
    text = address.strip()
    if "://" in text:
        text = text.split("://", 1)[1]
    for end in "/?#":
        text = text.split(end, 1)[0]
    text = text.rsplit("@", 1)[-1]
    if text.startswith("["):  # an IPv6 address in brackets says nothing about a site
        return ""
    return text.split(":", 1)[0].lower()[:120]


@dataclass(frozen=True, slots=True)
class Request:
    """What one note of the web server says."""

    #: The day of the request in UTC, as YYYY-MM-DD.
    day: str
    method: str
    status: int
    #: The path without anything after a question mark.
    path: str
    #: The network of the reader's address (see `network`), or an empty text.
    network: str
    #: What the browser or the robot calls itself.
    agent: str
    #: The site of the page that linked here, or an empty text.
    linked_from: str
    #: The host name that was asked, in small letters and without a port.
    host: str


def _first(value: Any) -> str:
    """Return a header as one text: the web server notes the values of a header as a list."""
    if isinstance(value, list):
        value = value[0] if value else ""
    return value if isinstance(value, str) else ""


def _day(moment: Any) -> str:
    if isinstance(moment, (int, float)):
        return datetime.fromtimestamp(moment, UTC).strftime("%Y-%m-%d")
    if isinstance(moment, str):
        try:
            parsed = datetime.fromisoformat(moment.replace("Z", "+00:00"))
        except ValueError:
            return ""
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC).strftime("%Y-%m-%d")
    return ""


def read_note(line: str) -> Request | None:
    """Return what a line of the web server's file says, or None for a line that is no note.

    The line is one JSON object as Caddy writes it.  The settings of
    deploy/README.md add the fields ``agent`` and ``linked_from`` and leave the
    headers out; a note that still carries the headers is read too.
    """
    try:
        note = json.loads(line)
    except ValueError:
        return None
    if not isinstance(note, dict) or not isinstance(note.get("request"), dict):
        return None
    asked = note["request"]
    day = _day(note.get("ts"))
    status = note.get("status")
    if not day or not isinstance(status, int):
        return None
    headers = asked.get("headers") if isinstance(asked.get("headers"), dict) else {}
    agent = note.get("agent")
    if not isinstance(agent, str):
        agent = _first(headers.get("User-Agent"))
    linked = note.get("linked_from")
    if not isinstance(linked, str):
        linked = _first(headers.get("Referer"))
    address = asked.get("client_ip") or asked.get("remote_ip") or ""
    uri = asked.get("uri") if isinstance(asked.get("uri"), str) else ""
    return Request(
        day=day,
        method=str(asked.get("method") or ""),
        status=status,
        path=uri.split("?", 1)[0].split("#", 1)[0][:160],
        network=network(address) if isinstance(address, str) else "",
        agent=agent[:400],
        linked_from=site_of(linked),
        host=site_of(str(asked.get("host") or "")),
    )


def _number(address: str) -> tuple[int, int]:
    """Return the version of an address and its value as a number."""
    if ":" not in address:
        first, second, third, fourth = address.split(".")
        return 4, (int(first) << 24) | (int(second) << 16) | (int(third) << 8) | int(fourth)
    return 6, int(ipaddress.IPv6Address(address))


class Countries:
    """A table that names the country of a range of addresses.

    It is read from a file with three columns and no heading: the first
    address of a range, its last address, and the two letters of the country
    (the layout of the free table "IP to Country Lite" of DB-IP).  The file
    may be compressed with gzip.
    """

    def __init__(self, source: str) -> None:
        #: The name of the file, written into the counts made with it.
        self.source = source
        self._starts: dict[int, list[int]] = {4: [], 6: []}
        self._ends: dict[int, list[int]] = {4: [], 6: []}
        self._codes: dict[int, list[str]] = {4: [], 6: []}

    @classmethod
    def load(cls, path: Path) -> Countries:
        table = cls(path.name)
        ranges: dict[int, list[tuple[int, int, str]]] = {4: [], 6: []}
        opener = gzip.open if path.name.endswith(".gz") else open
        with opener(path, "rt", encoding="utf-8", newline="") as handle:
            for row in csv.reader(handle):
                if len(row) < 3 or not row[0] or row[0].startswith("#"):
                    continue
                try:
                    version, first = _number(row[0].strip())
                    other, last = _number(row[1].strip())
                except ValueError:
                    continue
                if version != other or last < first:
                    continue
                ranges[version].append((first, last, row[2].strip().upper()[:2]))
        for version, found in ranges.items():
            found.sort()
            table._starts[version] = [first for first, _, _ in found]
            table._ends[version] = [last for _, last, _ in found]
            table._codes[version] = [code for _, _, code in found]
        return table

    def __len__(self) -> int:
        return len(self._starts[4]) + len(self._starts[6])

    def of(self, address: str) -> str:
        """Return the two letters of the country of an address, or `UNKNOWN`."""
        try:
            version, value = _number(address)
        except ValueError:
            return UNKNOWN
        place = bisect.bisect_right(self._starts[version], value) - 1
        if place < 0 or value > self._ends[version][place]:
            return UNKNOWN
        return self._codes[version][place] or UNKNOWN


@dataclass(slots=True)
class Fetches:
    """The data files that one sort of program fetched in a day, while they are counted.

    The sorts are the feed readers and all other programs; a kind is the name of a feed
    reader or a kind of program.  The networks are forgotten afterwards.
    """

    files: Counter[str] = field(default_factory=Counter)
    kinds: Counter[str] = field(default_factory=Counter)
    networks: set[str] = field(default_factory=set)
    kind_networks: dict[str, set[str]] = field(default_factory=dict)
    country_networks: dict[str, set[str]] = field(default_factory=dict)

    def add(self, file: str, kind: str, network: str, countries: Countries | None) -> None:
        """Count one fetch of a file by a program of a kind."""
        self.files[file] += 1
        self.kinds[kind] += 1
        if not network:
            return
        self.networks.add(network)
        self.kind_networks.setdefault(kind, set()).add(network)
        if countries is not None:
            self.country_networks.setdefault(countries.of(network), set()).add(network)

    def record(self) -> dict[str, Any]:
        """Return the counts as they are kept: numbers only, no network."""
        return {
            "networks": len(self.networks),
            "files": _sorted(self.files),
            "kinds": _sorted(self.kinds),
            "networks_by_kind": _sizes(self.kind_networks),
            "networks_by_country": _sizes(self.country_networks),
        }


@dataclass(slots=True)
class Day:
    """The counts of one day while they are made; the networks are forgotten afterwards."""

    requests: int = 0
    shown: int = 0
    networks: set[str] = field(default_factory=set)
    beyond: set[str] = field(default_factory=set)
    pages: Counter[str] = field(default_factory=Counter)
    countries: Counter[str] = field(default_factory=Counter)
    country_networks: dict[str, set[str]] = field(default_factory=dict)
    linked_from: Counter[str] = field(default_factory=Counter)
    files: Counter[str] = field(default_factory=Counter)
    not_found: int = 0
    programs: Fetches = field(default_factory=Fetches)
    feed_readers: Fetches = field(default_factory=Fetches)
    subscribers: Counter[str] = field(default_factory=Counter)
    robots: Counter[str] = field(default_factory=Counter)
    own: int = 0

    def add(
        self,
        request: Request,
        *,
        countries: Countries | None = None,
        own: frozenset[str] = frozenset(),
        hosts: frozenset[str] = frozenset(),
    ) -> None:
        """Count one request.

        Args:
            request: the note of the request.
            countries: the table of countries, or None to count no country.
            own: the networks of the maker of the guide; their requests are
                counted apart and nowhere else.
            hosts: further names of the guide's own site.  A link from the host
                that was asked, or from one of these, is no linking site.
        """
        self.requests += 1
        if request.network and request.network in own:
            self.own += 1
            return
        robot = reader(request.agent)
        if robot:
            if not self._fetched(request, countries):
                self.robots[robot] += 1
            return
        if request.method != "GET" or request.path in _ICONS or request.path.endswith(_FONTS):
            return
        if request.status in (404, 410):
            self.not_found += 1
            return
        path = request.path or "/"
        if path.endswith("/index.html"):
            path = path[: -len("index.html")]
        if not (path.endswith("/") or path.endswith(".html")):
            if request.status in _FETCHED:
                self.files[data_file(path) or path.rsplit("/", 1)[-1]] += 1
            return
        if request.status not in (200, 304):
            return
        self.shown += 1
        self.pages[path] += 1
        if request.network:
            self.networks.add(request.network)
            if path != "/":
                self.beyond.add(request.network)
            if countries is not None:
                country = countries.of(request.network)
                self.countries[country] += 1
                self.country_networks.setdefault(country, set()).add(request.network)
        if request.linked_from and request.linked_from not in hosts | {request.host}:
            self.linked_from[request.linked_from] += 1

    def _fetched(self, request: Request, countries: Countries | None) -> bool:
        """Count the request if a program or a feed reader got a data file; say whether it did.

        Every other request of a robot stays with the robots: that of a crawler, one for
        anything but a data file, and one that got no file.
        """
        file = data_file(request.path)
        if not file or request.method != "GET" or request.status not in _FETCHED:
            return False
        if name := feed_reader(request.agent):
            self.feed_readers.add(file, name, request.network, countries)
            if stated := subscribers(request.agent):
                self.subscribers[name] = max(self.subscribers[name], stated)
            return True
        if kind := program(request.agent):
            self.programs.add(file, kind, request.network, countries)
            return True
        return False

    def record(self, day: str, table: str | None) -> dict[str, Any]:
        """Return the counts as they are kept: numbers only, no network."""
        return {
            "format": COUNTS_FORMAT,
            "day": day,
            "parts": 1,
            "requests": self.requests,
            "browsers": {
                "pages_shown": self.shown,
                "networks": len(self.networks),
                "networks_beyond_the_main_page": len(self.beyond),
                "pages": _sorted(self.pages),
                "countries": _sorted(self.countries),
                "networks_by_country": _sizes(self.country_networks),
                "linked_from": _sorted(self.linked_from),
                "files": _sorted(self.files),
                "not_found": self.not_found,
            },
            "programs": self.programs.record(),
            "feed_readers": {
                **self.feed_readers.record(),
                "subscribers": _sorted(self.subscribers),
            },
            "robots": _sorted(self.robots),
            "own": self.own,
            "countries_table": table,
        }


def _sorted(counts: Counter[str]) -> dict[str, int]:
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def _sizes(networks: dict[str, set[str]]) -> dict[str, int]:
    return _sorted(Counter({name: len(found) for name, found in networks.items()}))


def _added(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Return two groups of numbers and of lists of numbers as one, with every number added."""
    both: dict[str, Any] = {}
    for key, value in new.items():
        if isinstance(value, dict):
            both[key] = _sorted(Counter(old.get(key, {})) + Counter(value))
        else:
            both[key] = int(old.get(key, 0)) + value
    return both


def _stated(groups: list[dict[str, Any]]) -> Counter[str]:
    """Return the largest number of subscribers that each feed reader stated."""
    largest: Counter[str] = Counter()
    for found in groups:
        largest |= Counter(found.get("subscribers", {}))
    return largest


def _tells_apart(record: dict[str, Any]) -> bool:
    """Say whether a record has programs and feed readers apart from the other robots."""
    return all(group in record for group in _TOLD_APART)


def _fetches(record: dict[str, Any], group: str) -> int:
    """Return how many data files the programs or the feed readers of a record fetched."""
    return sum(record.get(group, {}).get("files", {}).values())


def _as_version_1(record: dict[str, Any]) -> dict[str, Any]:
    """Return a record with its programs and feed readers among the robots, as before."""
    fetched = _fetches(record, "programs") + _fetches(record, "feed_readers")
    plain = {key: found for key, found in record.items() if key not in _TOLD_APART}
    plain["format"] = 1
    plain["robots"] = _sorted(Counter(record["robots"]) + Counter({OTHER_ROBOTS: fetched}))
    return plain


def _merged(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Return two records of one day as one.

    A day normally arrives whole.  When it arrives in parts, the numbers are
    added; the numbers of networks are then sums over the parts, which can
    count a network twice, and ``parts`` says so.  Of the numbers of
    subscribers that a feed reader states, the largest is kept.

    A day whose first part is in a file of version 1 stays in that version: its
    programs are either all told from the robots, or none of them.
    """
    if not _tells_apart(old):
        new = _as_version_1(new)
    merged = dict(new)
    merged["parts"] = int(old.get("parts", 1)) + int(new.get("parts", 1))
    merged["requests"] = int(old.get("requests", 0)) + new["requests"]
    merged["own"] = int(old.get("own", 0)) + new["own"]
    merged["robots"] = _sorted(Counter(old.get("robots", {})) + Counter(new["robots"]))
    merged["countries_table"] = new["countries_table"] or old.get("countries_table")
    merged["browsers"] = _added(old.get("browsers", {}), new["browsers"])
    if _tells_apart(old):
        for group in _TOLD_APART:
            merged[group] = _added(old[group], new[group])
        stated = _stated([old["feed_readers"], new["feed_readers"]])
        merged["feed_readers"]["subscribers"] = _sorted(stated)
    return merged


def closed_files(folder: Path) -> list[Path]:
    """Return the files of notes that the web server has closed, oldest name first."""
    stem = ACTIVE.rsplit(".", 1)[0]
    found = [
        path
        for path in folder.iterdir()
        if path.is_file()
        and not path.is_symlink()
        and path.name != ACTIVE
        and path.name.startswith(f"{stem}-")
        and (path.name.endswith(".log") or path.name.endswith(".log.gz"))
    ]
    return sorted(found, key=lambda path: path.name)


def _lines(path: Path) -> Iterator[str]:
    opener = gzip.open if path.name.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8", errors="replace") as handle:
        yield from handle


def _write(path: Path, text: str) -> None:
    """Write a file so that it is whole or not there, readable by its owner only."""
    waiting = path.with_name(path.name + ".part")
    handle = os.open(waiting, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        out.write(text)
    os.replace(waiting, path)


def _ledger(counts: Path) -> list[str]:
    try:
        found = json.loads((counts / LEDGER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [name for name in found if isinstance(name, str)] if isinstance(found, list) else []


def count_visits(
    notes: Path,
    counts: Path,
    *,
    countries: Countries | None = None,
    own: Iterable[str] = (),
    hosts: Iterable[str] = (),
    keep: bool = False,
) -> list[str]:
    """Count the closed files of notes, delete them, and return what was done in words.

    Args:
        notes: the folder into which the web server writes its notes.
        counts: the folder of the counts, one file for each day.
        countries: the table of countries, or None.
        own: the networks of the maker of the guide (see `Day.add`).
        hosts: further names of the guide's own site.
        keep: count and write nothing, and delete nothing: say what would be done.
    """
    done: list[str] = []
    if not notes.is_dir():
        return [f"{notes} is no folder: nothing to count"]
    listed = _ledger(counts)
    waiting = []
    for path in closed_files(notes):
        if path.name in listed:
            # Counted by a run that was interrupted before it could delete the file.
            if not keep:
                path.unlink()
            done.append(f"{path.name}: counted before, deleted")
        else:
            waiting.append(path)
    if not waiting:
        return [*done, "no closed file of notes: nothing to count"]

    own_networks = frozenset(found for found in (network(text) for text in own) if found)
    own_hosts = frozenset(host.lower() for host in hosts)
    days: dict[str, Day] = {}
    for path in waiting:
        read = skipped = 0
        for line in _lines(path):
            if not line.strip("\x00 \r\n"):
                continue
            request = read_note(line.lstrip("\x00"))
            if request is None:
                skipped += 1
                continue
            read += 1
            days.setdefault(request.day, Day()).add(
                request, countries=countries, own=own_networks, hosts=own_hosts
            )
        done.append(
            f"{path.name}: {read} notes"
            + (f", {skipped} lines that are no note" if skipped else "")
        )

    table = countries.source if countries is not None else None
    for day in sorted(days):
        record = days[day].record(day, table)
        target = counts / f"{day}.json"
        if target.exists():
            try:
                record = _merged(json.loads(target.read_text(encoding="utf-8")), record)
            except (OSError, ValueError):
                done.append(f"{target.name} could not be read and is written anew")
        shown = record["browsers"]
        programs, readers = (_fetches(record, group) for group in _TOLD_APART)
        done.append(
            f"{day}: {record['requests']} requests; browsers were shown {shown['pages_shown']} "
            f"pages from {shown['networks']} networks; robots {sum(record['robots'].values())}"
            + (f"; data files fetched by programs {programs}" if programs else "")
            + (f"; data files fetched by feed readers {readers}" if readers else "")
            + (f"; own {record['own']}" if record["own"] else "")
            + (f"; in {record['parts']} parts" if record["parts"] > 1 else "")
        )
        if not keep:
            counts.mkdir(parents=True, exist_ok=True)
            os.chmod(counts, 0o700)
            _write(target, json.dumps(record, indent=1, ensure_ascii=False) + "\n")
    if keep:
        return [*done, "nothing was written and nothing deleted"]
    names = [*listed, *(path.name for path in waiting)][-LEDGER_SIZE:]
    _write(counts / LEDGER, json.dumps(names, indent=0) + "\n")
    for path in waiting:
        path.unlink()
    return [*done, f"{len(waiting)} closed files of notes deleted"]


def read_counts(counts: Path, since: str = "", until: str = "") -> list[dict[str, Any]]:
    """Return the records of the days from `since` to `until` (both included), oldest first."""
    found = []
    for path in sorted(counts.glob("[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].json")):
        day = path.stem
        if (since and day < since) or (until and day > until):
            continue
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(record, dict) and record.get("day") == day:
            found.append(record)
    return found


def _top(counts: Counter[str], most: int, beside: dict[str, Counter[str]] | None = None) -> str:
    """Return the names with the largest numbers, each with its number.

    `beside` holds other counts of the same names, by their titles: what they hold for a
    name follows its number in brackets.
    """
    if not counts:
        return "none"
    listed = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    shown = []
    for name, number in listed[:most]:
        more = [f"{title} {other[name]}" for title, other in (beside or {}).items() if other[name]]
        shown.append(f"{name} {number}" + (f" ({', '.join(more)})" if more else ""))
    rest = sum(number for _, number in listed[most:])
    return ", ".join(shown) + (f", others {rest}" if rest else "")


def _total(groups: list[dict[str, Any]], key: str) -> Counter[str]:
    """Return one of the lists of numbers that each group holds, added up."""
    return sum((Counter(group.get(key, {})) for group in groups), Counter())


def _data_files(part: list[dict[str, Any]], most: int) -> list[str]:
    """Return the lines of the table on the data files that programs and feed readers fetched.

    A day in a file of version 1 has them among the robots.  Where there is such a day,
    a line of its own says so: that they were not told apart does not mean that none came.
    Of the numbers of subscribers that a feed reader stated, the largest is shown.
    """
    told = [record for record in part if _tells_apart(record)]
    title = "  data files fetched by"
    if not told:
        return [f"{title} programs and feed readers: not told apart from the robots on these days"]
    lines = []
    if len(told) < len(part):
        lines.append(
            f"{title} programs and feed readers: told apart from the robots on "
            f"{len(told)} of these {len(part)} days"
        )
    for group, sort, by in (
        ("programs", "programs", "by kind of program"),
        ("feed_readers", "feed readers", "by name"),
    ):
        found = [record[group] for record in told]
        files = _total(found, "files")
        lines.append(f"{title} {sort}: {_top(files, most)}")
        if files:
            beside = {
                "networks": _total(found, "networks_by_kind"),
                "subscribers stated": _stated(found),
            }
            lines += [
                f"    {by}: {_top(_total(found, 'kinds'), most, beside)}",
                "    their networks, added up day by day: "
                f"{sum(counted['networks'] for counted in found)}",
                "    their networks, by country: "
                f"{_top(_total(found, 'networks_by_country'), most)}",
            ]
    return lines


def table(records: list[dict[str, Any]], most: int = 12) -> str:
    """Return the counts of some days as text: the totals of each month, then of all days.

    The networks of a month are the sum of the networks of its days: a reader
    who comes on three days is counted three times.
    """
    if not records:
        return "No day has been counted.\n"
    lines = [
        f"Visits from {records[0]['day']} to {records[-1]['day']}: {len(records)} days counted."
    ]
    months: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        months.setdefault(record["day"][:7], []).append(record)
    for title, part in [*months.items(), ("all days", records)]:
        if title == "all days" and len(months) == 1:
            break
        browsers = [record["browsers"] for record in part]
        total = {
            key: _total(browsers, key)
            for key in ("pages", "countries", "networks_by_country", "linked_from", "files")
        }
        robots = _total(part, "robots")
        own = sum(record.get("own", 0) for record in part)
        lines += [
            "",
            f"{title} ({len(part)} days)",
            f"  pages shown to browsers: {sum(found['pages_shown'] for found in browsers)}",
            f"  networks, added up day by day: {sum(found['networks'] for found in browsers)}"
            f" (beyond the main page: "
            f"{sum(found['networks_beyond_the_main_page'] for found in browsers)})",
            f"  pages: {_top(total['pages'], most)}",
            f"  pages shown, by country: {_top(total['countries'], most)}",
            f"  networks, by country: {_top(total['networks_by_country'], most)}",
            f"  linking sites: {_top(total['linked_from'], most)}",
            f"  files fetched by browsers: {_top(total['files'], most)}",
            *_data_files(part, most),
            f"  robots: {_top(robots, most)}",
            f"  requests of the maker's own networks: {own}",
        ]
    return "\n".join(lines) + "\n"


def own_networks(path: Path) -> list[str]:
    """Return the addresses listed in a file, one on a line; `#` begins a remark."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    found = (line.split("#", 1)[0].strip() for line in text.splitlines())
    return [address for address in found if address]
