"""Count the visits of a published guide, and keep no address of a reader.

The web server writes a note of each request into a file.  Before a note is
written, the address of the reader is shortened to its network, the address of
the linking page to its site, and everything else that a browser sends is left
out (deploy/README.md has the settings for Caddy).  At midnight the web server
closes the file of the day and begins a new one.

``mostlyright visits`` reads the closed files, adds what they hold to the
counts of their days, and deletes them.  What stays is one small file for each
day: how many pages browsers were shown and from how many networks, by page,
by country and by linking site, and which robots came.  No address is kept,
shortened or not.

The counts say less than they seem to.  A robot that calls itself a browser is
counted as one, several readers behind one network are one network, and one
reader on two networks is two.  They show whether the guide is read at all,
from where, and which sites send readers.
"""

from __future__ import annotations

import bisect
import csv
import gzip
import ipaddress
import json
import os
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .fonts import FACES, FOLDER

#: The version of the files of counts.
COUNTS_FORMAT = 1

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

#: Words that mark any other program that is not a browser a person reads with.
_ROBOT_WORDS = (
    "bot",
    "crawl",
    "spider",
    "slurp",
    "scan",
    "fetch",
    "monitor",
    "check",
    "probe",
    "preview",
    "headless",
    "phantomjs",
    "lighthouse",
    "pingdom",
    "uptime",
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
    "zgrab",
    "masscan",
    "nmap",
    "nuclei",
    "censys",
    "expanse",
    "measurement",
)

#: What every browser of today puts into its name.
_BROWSER_MARKS = ("Chrome/", "Safari/", "Firefox/", "Edg/", "OPR/", "Version/")

OTHER_ROBOTS = "other robots"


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


def reader(agent: str) -> str:
    """Return an empty text for a browser, or the name a robot is counted under."""
    small = agent.lower()
    for mark, name in _NAMED:
        if mark in small:
            return name
    if any(word in small for word in _ROBOT_WORDS):
        return OTHER_ROBOTS
    if agent.startswith("Mozilla/") and any(mark in agent for mark in _BROWSER_MARKS):
        return ""
    return OTHER_ROBOTS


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
            if request.status in (200, 206, 304):
                self.files["logs" if path.startswith("/logs/") else path.rsplit("/", 1)[-1]] += 1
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
                "networks_by_country": _sorted(
                    Counter({
                        country: len(found) for country, found in self.country_networks.items()
                    })
                ),
                "linked_from": _sorted(self.linked_from),
                "files": _sorted(self.files),
                "not_found": self.not_found,
            },
            "robots": _sorted(self.robots),
            "own": self.own,
            "countries_table": table,
        }


def _sorted(counts: Counter[str]) -> dict[str, int]:
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def _merged(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Return two records of one day as one.

    A day normally arrives whole.  When it arrives in parts, the numbers are
    added; the numbers of networks are then sums over the parts, which can
    count a network twice, and ``parts`` says so.
    """
    merged = dict(new)
    merged["parts"] = int(old.get("parts", 1)) + int(new.get("parts", 1))
    merged["requests"] = int(old.get("requests", 0)) + new["requests"]
    merged["own"] = int(old.get("own", 0)) + new["own"]
    merged["robots"] = _sorted(Counter(old.get("robots", {})) + Counter(new["robots"]))
    merged["countries_table"] = new["countries_table"] or old.get("countries_table")
    before, after = old.get("browsers", {}), new["browsers"]
    browsers: dict[str, Any] = {}
    for key, value in after.items():
        if isinstance(value, dict):
            browsers[key] = _sorted(Counter(before.get(key, {})) + Counter(value))
        else:
            browsers[key] = int(before.get(key, 0)) + value
    merged["browsers"] = browsers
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
        done.append(
            f"{day}: {record['requests']} requests; browsers were shown {shown['pages_shown']} "
            f"pages from {shown['networks']} networks; robots {sum(record['robots'].values())}"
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


def _top(counts: Counter[str], most: int) -> str:
    if not counts:
        return "none"
    listed = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    shown = ", ".join(f"{name} {number}" for name, number in listed[:most])
    rest = sum(number for _, number in listed[most:])
    return shown + (f", others {rest}" if rest else "")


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
        total: dict[str, Counter[str]] = {
            key: sum((Counter(found.get(key, {})) for found in browsers), Counter())
            for key in ("pages", "countries", "networks_by_country", "linked_from", "files")
        }
        robots = sum((Counter(record.get("robots", {})) for record in part), Counter())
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
            f"  files fetched: {_top(total['files'], most)}",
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
