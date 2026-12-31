"""How the guide, one of its questions, its program and its author are named in a citation.

The names, addresses, DOIs and results in this module are invented: test data only.  The ORCID
iD 0000-0002-1825-0097 is the sample that ORCID uses in its own documents.
"""

from __future__ import annotations

import json
import re
import shlex
import tomllib
from dataclasses import replace
from datetime import date, timedelta
from html import escape, unescape
from pathlib import Path
from typing import Any

import pytest
import yaml
from packaging.version import Version

from mostlyright.cli import main
from mostlyright.daily import Daily, build_daily
from mostlyright.edition import load_edition
from mostlyright.naming import HOME, NAME, PROGRAM_AUTHOR, TITLE
from mostlyright.page import (
    Site,
    citation,
    cite_body,
    long_date,
    program_entry,
    question_address,
    render_page,
)
from mostlyright.report import Report, collect, read_parts, utc_day
from mostlyright.site import render_site

ROOT = Path(__file__).resolve().parents[2]
ADDRESS = "https://example.org/guide/"
DOI = "10.5281/zenodo.1234567"
ARCHIVE = f"https://doi.org/{DOI}"
ORCID = "0000-0002-1825-0097"
AUTHOR = "A. Person"
QUESTION = "pilot/integral_calc/definite_integral/017"
CITE, ABOUT, DATA = "cite/index.html", "about/index.html", "data/index.html"
BRIEF = "brief/index.html"
SENTENCE = "The program that makes the guide is archived at"


def _entry(bibtex: str) -> tuple[str, str, dict[str, str]]:
    """Return the type, the key and the fields of an entry, which has one field on each line."""
    first, *lines, last = bibtex.split("\n")
    head = re.fullmatch(r"@([a-z]+)\{([A-Za-z0-9_-]+),", first)
    assert head is not None and last == "}"
    fields = {}
    for number, line in enumerate(lines, start=1):
        found = re.fullmatch(r"  ([a-z]+) = \{(.*)\}(,?)", line)
        assert found is not None, line
        # Every field but the last one ends in a comma, and its braces are in pairs.
        assert bool(found[3]) == (number < len(lines)), line
        assert found[2].count("{") == found[2].count("}") and found[1] not in fields
        fields[found[1]] = found[2]
    return head[1], head[2], fields


def _cite(**given: Any) -> Any:
    whole = {"author": AUTHOR, "day": "2026-12-22", "edition": "pilot", "method": "0.2"}
    return citation(**{**whole, "address": ADDRESS, **given})


# --------------------------------------------------------------------------
# A citation of the guide and of a question
# --------------------------------------------------------------------------


def test_without_a_doi_a_citation_is_as_it_was_before_there_was_one() -> None:
    guide = _cite()
    assert not guide.archive
    assert guide.bibtex == (
        "@misc{mostlyright,\n"
        "  author = {A. Person},\n"
        "  title = {Mostly Right: how often {AI} models answer course questions correctly, by "
        "subject},\n"
        "  year = {2026},\n"
        "  note = {Edition pilot, method 0.2, version of 22 December 2026},\n"
        "  url = {https://example.org/guide/}\n"
        "}"
    )
    assert cite_body(guide) == (
        f'<p class="cite-words">{AUTHOR} (2026). {TITLE}. Edition pilot, method 0.2, version of '
        f'22 December 2026. <a href="{ADDRESS}">{ADDRESS}</a></p>'
        '<details class="bibtex"><summary>BibTeX</summary>'
        f'<pre class="reply">{escape(guide.bibtex)}</pre></details>'
    )
    question = _cite(question=QUESTION)
    assert _entry(question.bibtex)[2]["note"] == (
        "Edition pilot, method 0.2, version of 22 December 2026"
    )
    assert "archived" not in cite_body(question, 1)


def test_the_citation_of_the_guide_names_the_archive_in_words_and_in_bibtex() -> None:
    found = _cite(doi=DOI, author=PROGRAM_AUTHOR)
    # In words: the address of the guide, and after it the one of the archive.
    assert cite_body(found, 1).startswith(
        f'<p id="cite-1" class="cite-words quote">{PROGRAM_AUTHOR} (2026). {TITLE}. Edition pilot, '
        f'method 0.2, version of 22 December 2026. <a href="{ADDRESS}">{ADDRESS}</a>. {SENTENCE} '
        f'<a href="{ARCHIVE}" rel="noreferrer">{ARCHIVE}</a></p>'
    )
    kind, key, fields = _entry(found.bibtex)
    assert (kind, key) == ("misc", "mostlyright")
    assert list(fields) == ["author", "title", "year", "note", "url", "doi"]
    assert fields["doi"] == DOI and fields["url"] == ADDRESS
    # The older styles print the note alone, so it holds both addresses, and no stop at its
    # end, which a style adds.
    assert fields["note"] == (
        f"Edition pilot, method 0.2, version of 22 December 2026, {ADDRESS}. {SENTENCE} {ARCHIVE}"
    )
    # A style that writes titles in small letters leaves the name of the guide alone.
    assert fields["title"].startswith(f"{{{NAME}}}: how often {{AI}} models")
    # Without a public address the archive is named all the same.
    alone = _cite(doi=DOI, address=None)
    assert f"version of 22 December 2026. {SENTENCE} <a " in cite_body(alone)
    assert "url" not in _entry(alone.bibtex)[2]
    assert _entry(alone.bibtex)[2]["note"].endswith(f"22 December 2026. {SENTENCE} {ARCHIVE}")


@pytest.mark.parametrize("author", [AUTHOR, None])
def test_the_guide_of_another_person_does_not_pass_for_what_the_doi_leads_to(
    author: str | None,
) -> None:
    # The field would say that this person wrote the archived program.
    found = _cite(doi=DOI, author=author)
    own = _cite(doi=DOI, author=PROGRAM_AUTHOR)
    fields = _entry(found.bibtex)[2]
    assert fields.get("author") == author and "doi" not in fields
    # Nothing else is missing: the note still names the archive as that of the program.
    others = {name: text for name, text in fields.items() if name != "author"}
    assert others == {
        name: text for name, text in _entry(own.bibtex)[2].items() if name not in ("author", "doi")
    }
    assert fields["note"].endswith(f"{SENTENCE} {ARCHIVE}")


def test_the_citation_of_a_question_names_the_archive_but_has_no_doi_of_its_own() -> None:
    found = _cite(doi=DOI, question=QUESTION)
    page = f"{ADDRESS}{question_address(QUESTION)}"
    assert (
        f'<a href="{page}">{page}</a>. {SENTENCE} <a href="{ARCHIVE}" rel="noreferrer">{ARCHIVE}'
        "</a></p>"
    ) in cite_body(found)
    kind, _, fields = _entry(found.bibtex)
    # The field would send a reader of the reference to the program and not to the question.
    assert kind == "misc" and "doi" not in fields and fields["url"] == page
    printed = fields["note"].replace("\\_", "_")
    assert printed == (
        f"Edition pilot, method 0.2, version of 22 December 2026, {page}. {SENTENCE} {ARCHIVE}"
    )


def test_an_address_with_signs_of_latex_is_printed_as_it_is() -> None:
    given = {"doi": "10.1234/a_b", "address": "https://example.org/~a_person/"}
    fields = _entry(_cite(author=PROGRAM_AUTHOR, **given).bibtex)[2]
    assert "https://example.org/\\textasciitilde{}a\\_person/. " in fields["note"]
    assert fields["note"].endswith("https://doi.org/10.1234/a\\_b")
    # The fields that a style sets as an address keep the signs.
    assert fields["url"] == "https://example.org/~a_person/" and fields["doi"] == "10.1234/a_b"


def test_the_entry_of_the_program_leaves_the_release_to_the_reader() -> None:
    kind, key, fields = _entry(program_entry(DOI))
    assert (kind, key) == ("software", "mostlyright-program")
    assert fields == {
        "author": PROGRAM_AUTHOR,
        "title": f"{{{NAME}}}: how often {{AI}} models answer course questions correctly, by subject",
        # Never without a year: the style apalike then stops the paper with an error.
        "year": "n.d.",
        "publisher": "Zenodo",
        "note": f"Computer program, archived at {ARCHIVE}",
        "url": ARCHIVE,
        "doi": DOI,
    }
    # Another archive is not called Zenodo.
    other = _entry(program_entry("10.1234/abc"))[2]
    assert set(fields) - set(other) == {"publisher"} and set(other) < set(fields)


# --------------------------------------------------------------------------
# The pages
# --------------------------------------------------------------------------


@pytest.fixture(scope="module")
def logs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("logs")
    arguments = ["simulate", "--out", str(folder), "--edition", "demo", "--profiles", "careless"]
    assert main(arguments) == 0
    return folder / "logs"


def _day(logs: Path) -> str:
    first = date.fromisoformat(utc_day(read_parts(logs)[0][0].created))
    return (first + timedelta(days=1)).isoformat()


@pytest.fixture(scope="module")
def guide(logs: Path) -> tuple[Report, Daily]:
    report = collect(logs, edition="demo")
    daily = build_daily(read_parts(logs)[0], report, today=_day(logs), edition=load_edition("demo"))
    assert daily.question is not None
    return report, daily


def _pages(guide: tuple[Report, Daily], site: Site, author: str | None = AUTHOR) -> dict[str, str]:
    """Return every page of the guide, the main page too."""
    report, daily = guide
    pages = render_site(report, daily, site=site, author=author, edition_files=("",))
    return {"index.html": render_page(report, daily=daily, site=site, author=author), **pages}


def test_every_citation_on_the_pages_names_the_archive(guide: tuple[Report, Daily]) -> None:
    pages = _pages(guide, Site(ADDRESS, doi=DOI), PROGRAM_AUTHOR)
    sentence = f'{SENTENCE} <a href="{ARCHIVE}" rel="noreferrer">{ARCHIVE}</a>'
    questions = {f"{question_address(key)}index.html" for key in guide[1].questions}
    assert questions and questions <= set(pages)
    # The main page, the page In brief, the page of each question of the day, and Cite, which
    # cites the guide and a question.
    assert {path: text.count(sentence) for path, text in pages.items() if sentence in text} == {
        "index.html": 1,
        BRIEF: 1,
        CITE: 2,
        **dict.fromkeys(questions, 1),
    }
    # Every entry of BibTeX on the pages can be read, and only a question has no field `doi`.
    for path, text in pages.items():
        for shown in re.findall(r'<pre(?: id="bibtex-\d")? class="reply">(@.*?)</pre>', text, re.S):
            kind, key, fields = _entry(unescape(shown))
            assert ARCHIVE in fields["note"], (path, key)
            assert ("doi" in fields) == ("howpublished" not in fields), (path, key)
            assert kind == ("software" if key.endswith("-program") else "misc"), (path, key)
    # Without the option no citation speaks of an archive.
    plain = _pages(guide, Site(ADDRESS))
    assert not [path for path, text in plain.items() if SENTENCE in text or "doi.org" in text]


def test_the_page_cite_gives_the_entry_of_the_program_only_with_a_doi(
    guide: tuple[Report, Daily],
) -> None:
    # Whoever makes the guide, the program is the work of its author.
    for author in (PROGRAM_AUTHOR, AUTHOR, None):
        page = _pages(guide, Site(ADDRESS, doi=DOI), author)[CITE]
        entry = escape(program_entry(DOI))
        assert f"  author = {{{PROGRAM_AUTHOR}}},\n" in entry
        assert (
            '<details class="bibtex"><summary>BibTeX</summary>'
            f'<pre id="bibtex-3" class="reply">{entry}</pre>'
            '<button type="button" data-copy="bibtex-3" hidden>Copy the BibTeX entry</button>'
            "</details></div></section>"
        ) in page
        # The words tell the reader to add what the entry cannot know.
        assert (
            "in the entry below, put the year of the release that you used in place of "
            "\u201cn.d.\u201d (no date), and add its version."
        ) in page
        assert page.count("<pre id=") == 3 and "@software{mostlyright-program," in page
    plain = _pages(guide, Site(ADDRESS))[CITE]
    assert "@software" not in plain and 'id="bibtex-3"' not in plain and 'id="program"' not in plain


def test_the_page_cite_says_what_a_release_of_the_archive_holds(
    guide: tuple[Report, Daily],
) -> None:
    holds = (
        "the program\u2019s own questions and its method as they were on the day of the release."
    )
    for doi, has in ((DOI, "has a DOI of its own and holds"), ("10.1234/abc", "holds")):
        # Only of Zenodo does the program know that each release has a DOI there.
        page = _pages(guide, Site(ADDRESS, doi=doi))[CITE]
        assert f"{doi}</a>. Each release there {has} {holds} Cite the program" in page


def test_the_page_and_the_citation_file_agree_on_what_to_cite(guide: tuple[Report, Daily]) -> None:
    page = _pages(guide, Site(ADDRESS, doi=DOI))[CITE]
    message = " ".join(_citation_file()["message"].split())
    assert "Cite the program when you use it or its questions:" in page
    assert message.startswith(
        "If you use this program or its question editions, please cite the program "
    )
    # Both send the reader of a result to the citation of the guide, and say what it names.
    says = "that citation names the day of the version you read, and the archive too."
    assert f"For a result, cite the guide as above: {says}</p>" in page
    # It is the day of the page and not that of the newest answer, which is another one here.
    report, daily = guide
    assert f"version of {long_date(daily.today)}." in page
    assert daily.today != utc_day(report.latest_run) and "the day of the result" not in message
    [address] = re.findall(r"For a result, cite the guide as its page Cite shows, (\S+): ", message)
    assert message.endswith(f": {says}")
    given = _options("mostlyright-page.service")
    assert address == f"{given[given.index('--address') + 1]}cite/"


# --------------------------------------------------------------------------
# The files of the repository
# --------------------------------------------------------------------------


def _citation_file() -> dict[str, Any]:
    found = yaml.safe_load((ROOT / "CITATION.cff").read_text(encoding="utf-8"))
    assert isinstance(found, dict)
    return found


def _options(name: str) -> list[str]:
    """Return what a service gives to the program, one word or value at a time."""
    text = (ROOT / "deploy" / name).read_text(encoding="utf-8")
    [command] = re.findall(r"^ExecStart=((?:.*\\\n)*.*)$", text, re.MULTILINE)
    return shlex.split(command.replace("\\\n", " "))


def test_the_doi_is_the_same_wherever_the_repository_names_it() -> None:
    file = _citation_file()
    [listed] = [item["value"] for item in file["identifiers"] if item["type"] == "doi"]
    given = {file["doi"], listed}
    for name in ("mostlyright-page.service", "mostlyright-run.service"):
        words = _options(name)
        given.add(words[words.index("--doi") + 1])
    assert len(given) == 1, given


def test_the_program_names_its_author_and_its_guide_as_the_repository_does() -> None:
    file = _citation_file()
    [author] = file["authors"]
    assert f"{author['given-names']} {author['family-names']}" == PROGRAM_AUTHOR
    assert file["url"] == HOME
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert [person["name"] for person in project["authors"]] == [PROGRAM_AUTHOR]
    # The services make the guide of the author at that address: with another name its entry
    # would lose the field `doi`, and at another address the page About its steps.
    for name in ("mostlyright-page.service", "mostlyright-run.service"):
        words = _options(name)
        given = {option: words[words.index(option) + 1] for option in ("--author", "--address")}
        assert given == {"--author": PROGRAM_AUTHOR, "--address": HOME}, name
        # The iD beside the name is the one that the citation file gives.
        assert f"https://orcid.org/{words[words.index('--orcid') + 1]}" == author["orcid"], name


def test_the_citation_file_names_the_newest_release_and_a_changed_program_another_version() -> None:
    file = _citation_file()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    changes = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    # The newest release stands on top; changes that wait for one stand under another heading.
    version, day = re.findall(r"^## (\d+\.\d+\.\d+) \((.+)\)$", changes, re.MULTILINE)[0]
    assert file["version"] == version
    assert long_date(str(file["date-released"])) == day
    # The data files name the version of the program that wrote them: a program with changes that
    # wait for a release does not carry the number of the one that is archived.
    waiting = changes.partition("## Not released yet")[2].partition("\n## ")[0].strip()
    assert (project["version"] == version) == (not waiting)
    assert Version(project["version"]) >= Version(version)


# --------------------------------------------------------------------------
# The ORCID iD of the author
# --------------------------------------------------------------------------


def _record(page: str) -> dict[str, Any]:
    """Return the facts of a page for search engines."""
    [found] = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.DOTALL)
    return dict(json.loads(found))


def test_the_orcid_id_stands_beside_the_name_on_the_pages_and_in_the_record(
    guide: tuple[Report, Daily],
) -> None:
    link = f"https://orcid.org/{ORCID}"
    shown = f'ORCID iD <a href="{link}" rel="noreferrer">{ORCID}</a>'
    pages = _pages(guide, Site(ADDRESS, orcid=ORCID))
    for path in (ABOUT, BRIEF):
        assert f"<p>{NAME} is made by {AUTHOR} ({shown}).</p>" in pages[path]
    assert f"</details><p>Its author is {AUTHOR}, {shown}.</p></div></section>" in pages[CITE]
    assert _record(pages[DATA])["creator"] == {"@type": "Person", "name": AUTHOR, "sameAs": link}
    assert {path for path, text in pages.items() if "orcid" in text.lower()} == {
        ABOUT,
        BRIEF,
        CITE,
        DATA,
    }
    # It is the iD of a person who is named: without the name it stands nowhere.
    for path, text in _pages(guide, Site(ADDRESS, orcid=ORCID), None).items():
        assert "orcid" not in text.lower(), path
    # Without it the pages are the ones without the option.
    plain = _pages(guide, Site(ADDRESS))
    assert f"<p>{NAME} is made by {AUTHOR}.</p>" in plain[ABOUT] and "Its author" not in plain[CITE]
    assert _record(plain[DATA])["creator"] == {"@type": "Person", "name": AUTHOR}
    assert [path for path in plain if plain[path] != pages[path]] == [DATA, CITE, BRIEF, ABOUT]


def test_the_option_takes_an_orcid_id_only_with_its_right_check_digit(
    logs: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = ["report", str(logs), "--today", _day(logs), "--author", AUTHOR, "--out"]
    # The last sign can be an X, which stands for ten, as in this number that nobody has.
    for given in (ORCID, f"https://orcid.org/{ORCID}", "0000-0000-0000-001X"):
        out = tmp_path / str(len(given)) / given[-1]
        assert main([*arguments, str(out), "--orcid", given]) == 0
        found = given.removeprefix("https://orcid.org/")
        about = (out / ABOUT).read_text(encoding="utf-8")
        assert f'<a href="https://orcid.org/{found}" rel="noreferrer">{found}</a>' in about
    for bad in (
        "0000-0002-1825-0098",  # a wrong last digit
        "0000-0002-1852-0097",  # two digits in the wrong order
        "0000-0000-0000-0010",
        "0000-0000-0000-001x",
        "0000000218250097",
        "0000-0002-1825-009",
        f"http://orcid.org/{ORCID}",
        f"https://example.org/{ORCID}",
        "",
    ):
        with pytest.raises(SystemExit):
            main([*arguments, str(tmp_path / "bad"), "--orcid", bad])
    assert not (tmp_path / "bad").exists()
    assert "look for a wrong digit" in capsys.readouterr().err


def test_the_orcid_id_of_the_citation_file_passes_the_check_of_the_option(
    logs: Path, tmp_path: Path
) -> None:
    [author] = _citation_file()["authors"]
    out = tmp_path / "site"
    arguments = ["report", str(logs), "--today", _day(logs), "--author", AUTHOR]
    assert main([*arguments, "--out", str(out), "--orcid", author["orcid"]]) == 0


# --------------------------------------------------------------------------
# The files of the editions in the record of the data
# --------------------------------------------------------------------------


def test_the_record_lists_the_file_of_each_edition_that_is_published(
    logs: Path, tmp_path: Path, guide: tuple[Report, Daily]
) -> None:
    arguments = ["report", str(logs), "--today", _day(logs), "--author", AUTHOR]
    names = {}
    for option in (["--doi", DOI], ["--orcid", ORCID], []):
        out = tmp_path / (option or ["none"])[0].strip("-")
        assert main([*arguments, "--out", str(out), "--address", ADDRESS, *option]) == 0
        listed = _record((out / DATA).read_text(encoding="utf-8"))["distribution"]
        for file in listed:
            assert file["@type"] == "DataDownload" and file["contentUrl"].startswith(ADDRESS)
            assert (out / file["contentUrl"].removeprefix(ADDRESS)).is_file()
        names[out.name] = [(file["name"], file["encodingFormat"]) for file in listed]
        files = sorted(path.name for path in (out / "editions").iterdir())
        assert files == ["demo.jsonl"]
    two = [("report.json", "application/json"), ("report.md", "text/markdown")]
    # Every format is given as a media type.
    assert names["doi"] == names["orcid"] == [*two, ("demo.jsonl", "application/jsonl")]
    # Without both options the record is the one that it was.
    assert names["none"] == two
    # An edition whose file is not written is not listed.
    report, daily = guide
    pages = render_site(report, daily, site=Site(ADDRESS, doi=DOI), author=AUTHOR)
    assert [file["name"] for file in _record(pages[DATA])["distribution"]] == [
        name for name, _ in two
    ]


def test_the_record_lists_the_files_of_the_other_editions_too(
    guide: tuple[Report, Daily],
) -> None:
    report, daily = guide
    # The other editions stand in a report under the name of their part.
    condition = replace(report.condition, edition="demo-harder")
    both = replace(report, harder=replace(report, condition=condition))
    for files, names in (
        (("", "harder"), ["demo.jsonl", "demo-harder.jsonl"]),
        (("harder",), ["demo-harder.jsonl"]),
        ((), []),
    ):
        page = render_site(both, daily, site=Site(ADDRESS, doi=DOI), edition_files=files)[DATA]
        listed = [file["contentUrl"] for file in _record(page)["distribution"]]
        assert listed == [
            f"{ADDRESS}report.json",
            f"{ADDRESS}report.md",
            *(f"{ADDRESS}editions/{name}" for name in names),
        ]
