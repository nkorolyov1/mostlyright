"""Counting the visits of a published guide without keeping an address."""

from __future__ import annotations

import gzip
import json
import re
from datetime import UTC, datetime
from pathlib import Path

import pytest

from mostlyright.cli import main
from mostlyright.visits import (
    ACTIVE,
    LEDGER,
    OTHER_ROBOTS,
    UNKNOWN,
    Countries,
    Day,
    closed_files,
    count_visits,
    network,
    read_counts,
    read_note,
    reader,
    site_of,
    table,
)

EXAMPLE = Path(__file__).resolve().parents[2] / "deploy" / "Caddyfile.example"
BROWSER = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/140.0.0.0 Safari/537.36"
PHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 20_1 like Mac OS X) Version/20.1 Mobile Safari/604.1"
DAY = "2026-12-25"


def _moment(day: str, clock: str = "12:00:00") -> float:
    return datetime.fromisoformat(f"{day}T{clock}+00:00").timestamp()


def note(
    path: str = "/",
    *,
    address: str = "198.51.100.0",
    agent: str = BROWSER,
    linked_from: str = "",
    status: int = 200,
    method: str = "GET",
    day: str = DAY,
    clock: str = "12:00:00",
    host: str = "guide.example.org",
) -> str:
    """Return a line as the web server writes it with the settings of deploy/README.md."""
    return json.dumps({
        "level": "info",
        "ts": _moment(day, clock),
        "logger": "http.log.access.log0",
        "msg": "handled request",
        "request": {
            "remote_ip": address,
            "client_ip": address,
            "method": method,
            "host": host,
            "uri": path,
        },
        "status": status,
        "linked_from": linked_from,
        "agent": agent,
    })


def _closed(folder: Path, name: str, lines: list[str]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
    return path


def _table(folder: Path, rows: list[str], name: str = "countries.csv") -> Path:
    path = folder / name
    path.write_text("".join(f"{row}\n" for row in rows), encoding="utf-8")
    return path


ROWS = [
    "198.51.100.0,198.51.100.255,US",
    "203.0.113.0,203.0.113.255,CH",
    "192.0.2.0,192.0.2.127,FR",
    "192.0.2.128,192.0.2.255,BE",
    "2001:db8::,2001:db8:ffff:ffff:ffff:ffff:ffff:ffff,DE",
]


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        ("198.51.100.77", "198.51.100.0"),
        ("198.51.100.0", "198.51.100.0"),
        (" 203.0.113.255 ", "203.0.113.0"),
        ("2001:db8:1234:5678:9abc:def0:1234:5678", "2001:db8:1234::"),
        ("::ffff:198.51.100.77", "198.51.100.0"),
        ("::1", "::"),
        ("", ""),
        ("not an address", ""),
        ("198.51.100.77:443", ""),
    ],
)
def test_an_address_is_shortened_to_its_network(address: str, expected: str) -> None:
    assert network(address) == expected
    # Shortening twice changes nothing: the web server has done it once already.
    assert network(network(address)) == expected


@pytest.mark.parametrize(
    ("agent", "expected"),
    [
        (BROWSER, ""),
        (PHONE, ""),
        ("Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:140.0) Gecko/20100101 Firefox/140.0", ""),
        ("Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)", "Google"),
        (
            "Mozilla/5.0 AppleWebKit/537.36 (compatible; GPTBot/1.2) Chrome/140 Safari/537.36",
            "OpenAI",
        ),
        ("Mozilla/5.0 (compatible; ClaudeBot/1.0; +claudebot@anthropic.com)", "Anthropic"),
        ("Mozilla/5.0 (compatible; bingbot/2.0) Chrome/116.0 Safari/537.36", "Bing"),
        ("WhatsApp/2.23.20.0", "link preview: WhatsApp"),
        ("Slackbot-LinkExpanding 1.0 (+https://api.slack.com/robots)", "link preview: Slack"),
        ("curl/8.5.0", OTHER_ROBOTS),
        ("python-requests/2.32", OTHER_ROBOTS),
        ("Mozilla/5.0 (X11; Linux x86_64) HeadlessChrome/140.0.0.0 Safari/537.36", OTHER_ROBOTS),
        ("Mozilla/5.0 (compatible; SomeNewCrawler/1.0)", OTHER_ROBOTS),
        ("Mozilla/5.0", OTHER_ROBOTS),
        ("", OTHER_ROBOTS),
    ],
)
def test_a_browser_is_told_from_a_robot_by_its_name(agent: str, expected: str) -> None:
    assert reader(agent) == expected


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        ("https://courses.example.edu/math101/week3?student=42#top", "courses.example.edu"),
        ("courses.example.edu", "courses.example.edu"),
        ("http://WWW.Example.org:8080/", "www.example.org"),
        ("https://user:secret@example.org/page", "example.org"),
        ("android-app://com.example.reader/", "com.example.reader"),
        ("https://[2001:db8::1]/page", ""),
        ("", ""),
    ],
)
def test_a_linking_page_is_shortened_to_its_site(address: str, expected: str) -> None:
    assert site_of(address) == expected


def test_a_note_is_read_as_the_web_server_writes_it() -> None:
    request = read_note(
        note("/about/", linked_from="courses.example.edu", address="198.51.100.0", clock="23:59:59")
    )
    assert request is not None
    assert (request.day, request.method, request.status, request.path) == (
        DAY,
        "GET",
        200,
        "/about/",
    )
    assert (request.network, request.linked_from, request.host) == (
        "198.51.100.0",
        "courses.example.edu",
        "guide.example.org",
    )
    assert request.agent == BROWSER


def test_a_note_with_everything_a_browser_sent_gives_up_only_what_is_counted() -> None:
    # A web server without the settings of deploy/README.md notes the whole address, the
    # whole linking page and every header.  Reading keeps the network and the site.
    line = json.dumps({
        "ts": "2026-12-25T23:30:00+02:00",
        "request": {
            "remote_ip": "198.51.100.77",
            "method": "GET",
            "host": "Guide.Example.org:443",
            "uri": "/subjects/calculus/?utm_source=mail&name=Ada#rules",
            "headers": {
                "User-Agent": [BROWSER],
                "Referer": ["https://mail.example.com/inbox/ada.lovelace/message-17"],
                "Cookie": ["session=secret"],
            },
        },
        "status": 200,
    })
    request = read_note(line)
    assert request is not None
    assert request.day == "2026-12-25"  # 23:30 at +02:00 is 21:30 UTC of the same day
    assert request.network == "198.51.100.0"
    assert request.path == "/subjects/calculus/"
    assert request.linked_from == "mail.example.com"
    assert request.host == "guide.example.org"
    kept = repr(request)
    for gone in ("198.51.100.77", "ada", "Ada", "secret", "utm_source", "message-17"):
        assert gone not in kept


@pytest.mark.parametrize(
    "line",
    [
        "",
        "not json",
        "[1, 2]",
        '{"ts": 1, "status": 200}',
        '{"ts": "yesterday", "status": 200, "request": {}}',
        '{"ts": 1798200000, "status": "200", "request": {}}',
    ],
)
def test_a_line_that_is_no_note_is_passed_over(line: str) -> None:
    assert read_note(line) is None


def test_the_table_of_countries_names_the_country_of_a_network(tmp_path: Path) -> None:
    countries = Countries.load(
        _table(tmp_path, [*ROWS, "# a remark", "", "9.9.9.9,1.1.1.1,XX", "x,y,ZZ"])
    )
    assert len(countries) == 5
    assert countries.source == "countries.csv"
    assert countries.of("198.51.100.0") == "US"
    assert countries.of("203.0.113.0") == "CH"
    assert countries.of("192.0.2.0") == "FR"
    assert countries.of("192.0.2.200") == "BE"
    assert countries.of("2001:db8:1234::") == "DE"
    assert countries.of("233.252.0.0") == UNKNOWN
    assert countries.of("2001:db9::") == UNKNOWN
    assert countries.of("nonsense") == UNKNOWN


def test_the_table_of_countries_may_be_gzipped(tmp_path: Path) -> None:
    path = tmp_path / "countries.csv.gz"
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        handle.write("\n".join(ROWS) + "\n")
    countries = Countries.load(path)
    assert countries.of("198.51.100.0") == "US"
    assert countries.source == "countries.csv.gz"


def _requests(lines: list[str]) -> Day:
    day = Day()
    for line in lines:
        request = read_note(line)
        assert request is not None
        day.add(request)
    return day


def test_a_day_counts_pages_networks_sites_files_and_robots(tmp_path: Path) -> None:
    countries = Countries.load(_table(tmp_path, ROWS))
    lines = [
        note("/", address="198.51.100.0", linked_from="www.google.com"),
        note("/about/", address="198.51.100.0"),
        note("/", address="198.51.100.0", status=304),
        note("/", address="203.0.113.0", agent=PHONE, linked_from="courses.example.edu"),
        note("/subjects/calculus/index.html", address="2001:db8:1234::"),
        note("/", address="233.252.0.0", linked_from="guide.example.org"),
        note("/", address="233.252.0.0", linked_from="www.guide.example.org"),
        note("/report.json", address="198.51.100.0"),
        note("/logs/2026-12-24T10-00-00_task_abc.eval", address="198.51.100.0", status=206),
        note("/favicon.ico", address="198.51.100.0"),
        # A browser fetches the typefaces with a page: they are no file that a reader asked
        # for, also when the guide lies in a folder of its site.  A licence text is one.
        note("/fonts/besley.woff2", address="198.51.100.0"),
        note("/guide/fonts/libre-franklin.woff2", address="198.51.100.0"),
        note("/fonts/OFL-Besley.txt", address="198.51.100.0"),
        note("/wp-login.php", address="233.252.0.0", status=404),
        note("/", address="198.51.100.0", method="HEAD"),
        note("/old/", address="198.51.100.0", status=301),
        note("/", agent="Mozilla/5.0 (compatible; Googlebot/2.1)", address="192.0.2.0"),
        note("/robots.txt", agent="Mozilla/5.0 (compatible; Googlebot/2.1)", address="192.0.2.0"),
        note("/", agent="curl/8.5.0", address="192.0.2.0"),
        # A network that the table splits between two countries counts for the first one:
        # the count sees the network, not the address.
        note("/", address="192.0.2.200"),
    ]
    day = Day()
    for line in lines:
        request = read_note(line)
        assert request is not None
        day.add(
            request,
            countries=countries,
            own=frozenset({"203.0.113.0"}),
            hosts=frozenset({"www.guide.example.org"}),
        )
    record = day.record(DAY, countries.source)
    assert record == {
        "format": 1,
        "day": DAY,
        "parts": 1,
        "requests": 20,
        "browsers": {
            "pages_shown": 7,
            "networks": 4,
            "networks_beyond_the_main_page": 2,
            "pages": {"/": 5, "/about/": 1, "/subjects/calculus/": 1},
            "countries": {"US": 3, UNKNOWN: 2, "DE": 1, "FR": 1},
            "networks_by_country": {UNKNOWN: 1, "DE": 1, "FR": 1, "US": 1},
            "linked_from": {"www.google.com": 1},
            "files": {"OFL-Besley.txt": 1, "logs": 1, "report.json": 1},
            "not_found": 1,
        },
        "robots": {"Google": 2, OTHER_ROBOTS: 1},
        "own": 1,
        "countries_table": "countries.csv",
    }
    # The record holds numbers and names of pages, countries, sites and robots: no network.
    kept = json.dumps(record)
    for gone in ("198.51.100", "203.0.113", "192.0.2", "233.252", "2001:db8"):
        assert gone not in kept


def test_without_a_table_no_country_is_counted() -> None:
    record = _requests([note("/"), note("/about/")]).record(DAY, None)
    assert record["browsers"]["countries"] == {}
    assert record["browsers"]["networks_by_country"] == {}
    assert record["countries_table"] is None
    assert record["browsers"]["networks"] == 1


def test_only_closed_files_are_counted_and_the_open_one_is_left_alone(tmp_path: Path) -> None:
    notes, counts = tmp_path / "notes", tmp_path / "counts"
    open_file = _closed(notes, ACTIVE, [note("/", day="2026-12-26")])
    _closed(notes, "access-2026-12-26T00-00-00.011-time.log", [note("/"), note("/about/")])
    _closed(notes, "other.log", [note("/")])
    _closed(notes, "access.log.bak", [note("/")])
    (notes / "access-folder.log").mkdir()
    assert [path.name for path in closed_files(notes)] == [
        "access-2026-12-26T00-00-00.011-time.log"
    ]

    done = count_visits(notes, counts)

    assert done == [
        "access-2026-12-26T00-00-00.011-time.log: 2 notes",
        f"{DAY}: 2 requests; browsers were shown 2 pages from 1 networks; robots 0",
        "1 closed files of notes deleted",
    ]
    assert sorted(path.name for path in notes.iterdir()) == [
        "access-folder.log",
        ACTIVE,
        "access.log.bak",
        "other.log",
    ]
    assert open_file.read_text(encoding="utf-8").count("\n") == 1
    assert sorted(path.name for path in counts.iterdir()) == [f"{DAY}.json", LEDGER]
    assert (counts.stat().st_mode & 0o777) == 0o700
    assert ((counts / f"{DAY}.json").stat().st_mode & 0o777) == 0o600
    record = json.loads((counts / f"{DAY}.json").read_text(encoding="utf-8"))
    assert record["browsers"]["pages"] == {"/": 1, "/about/": 1}
    # A second run finds nothing and changes nothing.
    assert count_visits(notes, counts) == ["no closed file of notes: nothing to count"]
    assert json.loads((counts / f"{DAY}.json").read_text(encoding="utf-8")) == record


def test_a_file_of_two_days_and_a_gzipped_one_go_to_their_days(tmp_path: Path) -> None:
    notes, counts = tmp_path / "notes", tmp_path / "counts"
    _closed(
        notes,
        "access-2026-12-26T00-00-00.011-time.log",
        [
            note("/", day="2026-12-24", clock="23:59:59", address="198.51.100.0"),
            note("/", day=DAY, clock="00:00:00", address="198.51.100.0"),
            "a line that is no note",
            "\x00\x00\x00" + note("/about/", day=DAY, address="203.0.113.0"),
        ],
    )
    with gzip.open(
        notes / "access-2026-12-25T09-00-00.000-size.log.gz", "wt", encoding="utf-8"
    ) as out:
        out.write(note("/use/", day=DAY, address="198.51.100.0") + "\n")

    done = count_visits(notes, counts)

    assert "access-2026-12-26T00-00-00.011-time.log: 3 notes, 1 lines that are no note" in done
    assert "access-2026-12-25T09-00-00.000-size.log.gz: 1 notes" in done
    assert done[-1] == "2 closed files of notes deleted"
    days = {record["day"]: record for record in read_counts(counts)}
    assert sorted(days) == ["2026-12-24", DAY]
    assert days["2026-12-24"]["browsers"]["pages_shown"] == 1
    # The two files of 25 December are one day: its networks are counted once.
    assert days[DAY]["parts"] == 1
    assert days[DAY]["browsers"]["pages"] == {"/": 1, "/about/": 1, "/use/": 1}
    assert days[DAY]["browsers"]["networks"] == 2
    assert closed_files(notes) == []


def test_a_day_that_arrives_in_two_runs_is_added_up_and_says_so(tmp_path: Path) -> None:
    notes, counts = tmp_path / "notes", tmp_path / "counts"
    _closed(notes, "access-2026-12-25T12-00-00.000-size.log", [note("/"), note("/about/")])
    count_visits(notes, counts)
    _closed(
        notes,
        "access-2026-12-26T00-00-00.011-time.log",
        [note("/"), note("/", agent="curl/8.5.0"), note("/", linked_from="example.edu")],
    )
    done = count_visits(notes, counts)
    assert (
        f"{DAY}: 5 requests; browsers were shown 4 pages from 2 networks; robots 1; in 2 parts"
        in done
    )
    (record,) = read_counts(counts)
    assert record["parts"] == 2
    assert record["requests"] == 5
    assert record["browsers"]["pages"] == {"/": 3, "/about/": 1}
    assert record["browsers"]["linked_from"] == {"example.edu": 1}
    assert record["robots"] == {OTHER_ROBOTS: 1}


def test_a_file_counted_by_an_interrupted_run_is_not_counted_again(tmp_path: Path) -> None:
    notes, counts = tmp_path / "notes", tmp_path / "counts"
    name = "access-2026-12-26T00-00-00.011-time.log"
    _closed(notes, name, [note("/")])
    count_visits(notes, counts)
    before = (counts / f"{DAY}.json").read_text(encoding="utf-8")
    # The run wrote the counts and its list, and stopped before it deleted the file.
    _closed(notes, name, [note("/")])
    assert count_visits(notes, counts) == [
        f"{name}: counted before, deleted",
        "no closed file of notes: nothing to count",
    ]
    assert (counts / f"{DAY}.json").read_text(encoding="utf-8") == before
    assert closed_files(notes) == []


def test_a_dry_run_writes_and_deletes_nothing(tmp_path: Path) -> None:
    notes, counts = tmp_path / "notes", tmp_path / "counts"
    path = _closed(notes, "access-2026-12-26T00-00-00.011-time.log", [note("/")])
    done = count_visits(notes, counts, keep=True)
    assert done[-1] == "nothing was written and nothing deleted"
    assert path.exists()
    assert not counts.exists()


def test_a_missing_folder_of_notes_is_said(tmp_path: Path) -> None:
    assert count_visits(tmp_path / "none", tmp_path / "counts") == [
        f"{tmp_path / 'none'} is no folder: nothing to count"
    ]


def test_the_table_adds_the_days_of_a_month(tmp_path: Path) -> None:
    notes, counts = tmp_path / "notes", tmp_path / "counts"
    countries = Countries.load(_table(tmp_path, ROWS))
    _closed(
        notes,
        "access-2027-01-02T00-00-00.011-time.log",
        [
            note("/", day="2026-12-31", address="198.51.100.0", linked_from="example.edu"),
            note("/about/", day="2026-12-31", address="203.0.113.0"),
            note("/", day="2027-01-01", address="198.51.100.0"),
            note("/report.json", day="2027-01-01", address="198.51.100.0"),
            note("/", day="2027-01-01", agent="Mozilla/5.0 (compatible; bingbot/2.0)"),
        ],
    )
    count_visits(notes, counts, countries=countries)
    text = table(read_counts(counts))
    assert text.startswith("Visits from 2026-12-31 to 2027-01-01: 2 days counted.\n")
    assert "2026-12 (1 days)\n  pages shown to browsers: 2\n" in text
    assert "  networks, added up day by day: 2 (beyond the main page: 1)\n" in text
    assert "  pages shown, by country: CH 1, US 1\n" in text
    assert "  linking sites: example.edu 1\n" in text
    assert "2027-01 (1 days)\n  pages shown to browsers: 1\n" in text
    assert "  files fetched: report.json 1\n" in text
    assert "  robots: Bing 1\n" in text
    assert "all days (2 days)\n  pages shown to browsers: 3\n" in text
    assert table(read_counts(counts, since="2027-01-01")).startswith(
        "Visits from 2027-01-01 to 2027-01-01: 1 days counted.\n"
    )
    assert table([]) == "No day has been counted.\n"


def test_the_command_counts_and_shows(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    notes, counts = tmp_path / "notes", tmp_path / "counts"
    _closed(
        notes,
        "access-2026-12-26T00-00-00.011-time.log",
        [note("/", address="198.51.100.0"), note("/about/", address="203.0.113.200")],
    )
    own = tmp_path / "own.txt"
    own.write_text("# the maker's connection at home\n203.0.113.201  # shortened when read\n\n")
    arguments = ["visits", "--notes", str(notes), "--counts", str(counts), "--own", str(own)]
    arguments += ["--countries", str(_table(tmp_path, ROWS)), "--host", "www.guide.example.org"]

    assert main([*arguments, "--dry-run"]) == 0
    assert "nothing was written and nothing deleted" in capsys.readouterr().out
    assert main(arguments) == 0
    output = capsys.readouterr().out
    assert "countries: 5 ranges of countries.csv" in output
    assert (
        f"{DAY}: 2 requests; browsers were shown 1 pages from 1 networks; robots 0; own 1" in output
    )
    assert main(["visits", "--counts", str(counts), "--table"]) == 0
    assert "pages shown, by country: US 1" in capsys.readouterr().out

    assert main(["visits", "--counts", str(counts)]) == 2
    assert "--notes" in capsys.readouterr().out
    missing = [
        "visits",
        "--notes",
        str(notes),
        "--counts",
        str(counts),
        "--countries",
        str(tmp_path / "x"),
    ]
    assert main(missing) == 0
    assert "no table, so no country is counted" in capsys.readouterr().out


def test_a_moment_is_a_day_in_utc() -> None:
    late = read_note(note("/", day=DAY, clock="23:59:59"))
    early = read_note(note("/", day="2026-12-26", clock="00:00:00"))
    assert late is not None and early is not None
    assert (late.day, early.day) == (DAY, "2026-12-26")
    assert datetime.fromtimestamp(_moment(DAY), UTC).strftime("%Y-%m-%d") == DAY


def _filter_lines() -> list[list[str]]:
    """Return the lines of the example's filter, each as its words."""
    text = EXAMPLE.read_text(encoding="utf-8")
    block = text[text.index("format filter {") : text.index("wrap json")]
    return [line.split() for line in block.splitlines()[1:] if line.strip()]


def test_the_example_keeps_only_the_site_of_a_linking_address() -> None:
    """The pattern of deploy/Caddyfile.example, tried as the web server applies it."""
    (pattern,) = [words[2] for words in _filter_lines() if words[:2] == ["linked_from", "regexp"]]
    kept = {
        "https://courses.example.edu/math101/week3?student=42#top": "courses.example.edu",
        "https://example.org": "example.org",
        "https://example.org?x=1": "example.org",
        "https://example.org/?next=https://other.example/page": "example.org",
        "https://WWW.Example.org:8443/Page": "WWW.Example.org:8443",
        "android-app://com.example.reader/path": "com.example.reader",
        "https://ada:word@mail.example.com/inbox/17": "mail.example.com",
        "https://a@b@c.example/path": "c.example",
        # Nothing is kept of an address that has no part which is surely only the site.
        "": "",
        "courses.example.edu/no-scheme": "",
        "/a/page?x=1": "",
        "https://": "",
        "https://user@": "",
        "https://user:word@": "",
        "ada:word@host/path": "",
        "about:blank": "",
    }
    for address, site in kept.items():
        assert re.sub(pattern, r"\1", address, count=1) == site, address
        # What is kept is what the count reads as the site, but for capitals and a port.
        assert site_of(site) == site_of(address) or not site, address


def test_the_example_notes_what_the_page_about_names_and_nothing_else() -> None:
    lines = _filter_lines()
    assert ["request>uri", "regexp", "\\?.*$", '""'] in lines
    for address in ("request>remote_ip", "request>client_ip"):
        assert [address, "ip_mask", "24", "48"] in lines
    deleted = {words[0] for words in lines if words[1:] == ["delete"]}
    assert deleted == {
        "request>remote_port",
        "request>proto",
        "request>headers",
        "request>tls",
        "resp_headers",
        "user_id",
        "bytes_read",
        "duration",
        "size",
    }
    # What is left of a note is what the tests of this file build one from.
    built = json.loads(note("/about/", linked_from="example.org"))
    assert set(built) == {
        "level",
        "ts",
        "logger",
        "msg",
        "request",
        "status",
        "linked_from",
        "agent",
    }
    assert set(built["request"]) == {"remote_ip", "client_ip", "method", "host", "uri"}
