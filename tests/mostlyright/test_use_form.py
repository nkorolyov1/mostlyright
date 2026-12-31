"""The form where a user says how they use the guide, and the two pages that lead to it.

The address of the form, the e-mail address and the results in this module are invented: test
data only.
"""

from __future__ import annotations

import re
import shlex
from datetime import date, timedelta
from html import escape
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest
import yaml

from mostlyright import cli
from mostlyright.cli import main
from mostlyright.daily import Daily, build_daily
from mostlyright.edition import load_edition
from mostlyright.page import Site, render_page
from mostlyright.report import Report, collect, read_parts, utc_day
from mostlyright.site import render_site

ROOT = Path(__file__).resolve().parents[2]
FORMS = ROOT / ".github" / "ISSUE_TEMPLATE"
#: The address of a form with a sign that an attribute has to escape.
FORM = "https://example.org/new?template=use.yml&labels=use"
CONTACT = "guide@example.org"
ADDRESS = "https://example.org/guide/"
USE, CITE = "use/index.html", "cite/index.html"

#: The words that both pages say about the form.
TELL = (
    f'<a href="{escape(FORM, quote=True)}">Tell the guide how you use it</a>: a few lines are '
    "enough. You need a GitHub account, and what you write is public."
)


def _mail(subject: str) -> str:
    """Return the link that opens a message with a subject to the address of the guide."""
    return f'<a href="mailto:{CONTACT}?subject={quote(subject)}">{CONTACT}</a>'


COURSE_MAIL = _mail("Mostly Right in a course")
USER_MAIL = _mail("How I use Mostly Right")

#: What the two pages say in the four states: under the text for a syllabus, and on Cite.
STATES = {
    "neither": (Site(ADDRESS), "", ""),
    "address only": (
        Site(ADDRESS, contact=CONTACT),
        f"<p>If you use the guide in a course, a line to {COURSE_MAIL} is welcome: it shows where "
        "the guide is useful and what it should measure next. Say which course it is, and "
        "where, if you may.</p>",
        f"<p>If you use or cite the guide in a course, a paper or a product, a line to {USER_MAIL} "
        "is welcome. It shows where the guide is useful. Say which course, paper or product it "
        "is, if you may.</p>",
    ),
    "form only": (
        Site(ADDRESS, users_link=FORM),
        f"<p>Do you use the guide in a course? {TELL} It shows where the guide is useful and what "
        "it should measure next.</p>",
        f"<p>Do you use or cite the guide in a course, a paper or a product? {TELL} It shows "
        "where the guide is useful.</p>",
    ),
    "both": (
        Site(ADDRESS, contact=CONTACT, users_link=FORM),
        f"<p>Do you use the guide in a course? {TELL} It shows where the guide is useful and what "
        f"it should measure next. Without an account, a line to {COURSE_MAIL} is welcome too: "
        "say which course it is, and where, if you may.</p>",
        f"<p>Do you use or cite the guide in a course, a paper or a product? {TELL} It shows "
        f"where the guide is useful. Without an account, a line to {USER_MAIL} is welcome too: "
        "say which course, paper or product it is, if you may.</p>",
    ),
}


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
    return report, build_daily(
        read_parts(logs)[0], report, today=_day(logs), edition=load_edition("demo")
    )


@pytest.mark.parametrize("daily_too", [True, False])
@pytest.mark.parametrize("state", list(STATES))
def test_the_two_pages_ask_for_a_word_in_each_of_the_four_states(
    guide: tuple[Report, Daily], state: str, daily_too: bool
) -> None:
    report, daily = guide
    site, syllabus, cite = STATES[state]
    pages = render_site(report, daily if daily_too else None, site=site)
    # The word stands right under the button that copies the text for a syllabus.
    button = '<button type="button" data-copy="syllabus-words" hidden>Copy the text</button>'
    assert f"{button}{syllabus}</div></section>" in pages[USE]
    heading = '<h2 id="users">If you use the guide</h2></div><div class="part-body">'
    if cite:
        assert f"{heading}{cite}</div></section>" in pages[CITE]
    else:
        assert 'id="users"' not in pages[CITE]
    # The link to the form stands once on each of the two pages, and on no other one.
    pages["index.html"] = render_page(report, daily=daily if daily_too else None, site=site)
    counts = {path: text.count("Tell the guide how you use it") for path, text in pages.items()}
    asked = 1 if site.users_link else 0
    assert {path for path, count in counts.items() if count} == ({USE, CITE} if asked else set())
    assert counts[USE] == counts[CITE] == asked


def test_the_form_changes_the_two_pages_and_no_other_file(logs: Path, tmp_path: Path) -> None:
    def written(name: str, *extra: str) -> dict[str, bytes]:
        out = tmp_path / name
        arguments = ["report", str(logs), "--out", str(out), "--today", _day(logs), "--every-day"]
        assert main([*arguments, "--address", ADDRESS, "--author", "A. Person", *extra]) == 0
        return {
            path.relative_to(out).as_posix(): path.read_bytes()
            for path in out.rglob("*")
            if path.is_file()
        }

    before, after = written("without"), written("with", "--users-link", FORM)
    assert set(before) == set(after)
    assert {path for path in before if before[path] != after[path]} == {USE, CITE}
    # The option alone asks for the pages, as the options of the other forms do.
    arguments = ["report", str(logs), "--out", str(tmp_path / "alone"), "--today", _day(logs)]
    assert main([*arguments, "--users-link", FORM]) == 0
    alone = (tmp_path / "alone" / USE).read_text(encoding="utf-8")
    assert alone.count(TELL) == 1


def test_the_option_takes_only_the_https_address_of_a_form(logs: Path, tmp_path: Path) -> None:
    for bad in ("http://example.org/new", f"{FORM}#top", "https://x/ y", "use.yml"):
        with pytest.raises(SystemExit):
            main(["report", str(logs), "--out", str(tmp_path / "bad"), "--users-link", bad])
    assert not (tmp_path / "bad").exists()


def _form(name: str) -> dict[str, Any]:
    found = yaml.safe_load((FORMS / name).read_text(encoding="utf-8"))
    assert isinstance(found, dict)
    return found


def test_the_form_has_the_keys_that_github_asks_for() -> None:
    form = _form("use.yml")
    assert set(form) == {"name", "description", "title", "labels", "body"}
    # The link on the pages names the form as the form names itself.
    assert form["name"] == "Tell the guide how you use it" and form["labels"] == ["use"]
    kinds = [item["type"] for item in form["body"]]
    assert kinds[0] == "markdown" and kinds.count("markdown") == 1
    assert set(kinds[1:]) == {"dropdown", "textarea", "input"}
    fields = form["body"][1:]
    # Every field has an identifier and a label of its own, in the signs that GitHub allows.
    ids = [item["id"] for item in fields]
    assert ids == ["where", "how", "name", "link", "next", "named"]
    assert all(re.fullmatch(r"[A-Za-z0-9_-]+", key) for key in ids)
    labels = [item["attributes"]["label"] for item in fields]
    assert len(set(labels)) == len(labels)
    # A yes or a no without quotes would be read as a truth value, which GitHub refuses, and
    # it keeps the word None for itself.
    for item in fields:
        for option in item["attributes"].get("options", []):
            assert isinstance(option, str) and option.strip().lower() != "none", option
        if item["type"] == "dropdown":
            options = item["attributes"]["options"]
            assert len(options) >= 2 and len(set(options)) == len(options)
    # Every field says whether it is needed: the others say that they are not.
    needed = {item["id"] for item in fields if item.get("validations", {}).get("required")}
    assert needed == {"where", "how", "named"}
    for item in fields:
        told = item["attributes"].get("description", "").startswith("Not needed.")
        assert told == (item["id"] not in needed), item["id"]


def test_the_form_says_that_it_is_public_and_that_nobody_is_named_without_a_yes() -> None:
    form = _form("use.yml")
    greeting = " ".join(form["body"][0]["attributes"]["value"].split())
    assert "This form is a public entry at GitHub under your GitHub name." in greeting
    assert "Do not put the names of students" in greeting
    assert "only if you say below that it may." in greeting
    assert "taken off the page whenever you ask here." in greeting
    asked = form["body"][-1]["attributes"]
    assert asked["label"] == "May a page of the guide name it?"
    assert asked["options"] == ["Yes, it may", "No, it may not"]
    # It leads a report of a mistake to the form for it, by the name of that form.
    assert f"use the form “{_form('mistake.yml')['name']}” instead." in greeting


def test_every_form_has_a_name_and_a_label_of_its_own() -> None:
    forms = [_form(path.name) for path in sorted(FORMS.glob("*.yml"))]
    assert len(forms) >= 4
    names = [form["name"] for form in forms]
    labels = [label for form in forms for label in form["labels"]]
    assert len(set(names)) == len(names) and len(set(labels)) == len(labels) == len(forms)


def _service(name: str) -> str:
    return (ROOT / "deploy" / name).read_text(encoding="utf-8")


def _options(name: str) -> list[str]:
    """Return what a service gives to the program, one word or value at a time."""
    [command] = re.findall(r"^ExecStart=((?:.*\\\n)*.*)$", _service(name), re.MULTILINE)
    program, *words = shlex.split(command.replace("\\\n", " "))
    assert program.endswith("/mostlyright")
    return words


def test_the_services_name_the_form() -> None:
    form = "https://github.com/nkorolyov1/mostlyright/issues/new?template="
    for name in ("mostlyright-run.service", "mostlyright-page.service"):
        assert (
            f"    --course-link {form}course.yml \\\n    --users-link {form}use.yml \\\n"
        ) in _service(name), name
        # The form that the service names is a file of the repository.
        given = cli._parser().parse_args(_options(name))
        assert (FORMS / given.users_link.removeprefix(form)).is_file()
    explained = " ".join(_service("mostlyright-run.service").replace("\n#", " ").split())
    assert "--users-link is the address of its form for a word on how the guide is" in explained


def test_the_two_services_give_the_program_the_same_options_and_it_knows_them() -> None:
    run, page = _options("mostlyright-run.service"), _options("mostlyright-page.service")
    assert [*run, "--page-only"] == page
    for words in (run, page):
        given = cli._parser().parse_args(words)
        assert given.command == "run" and given.users_link and given.course_link
