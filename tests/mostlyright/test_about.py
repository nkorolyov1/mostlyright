"""The page About: why the guide exists, with its sources, and which steps it named are done.

The steps in the tests of the states are invented; the four steps of `plan.toml` are checked
against the list of what changed.
"""

from __future__ import annotations

import re
from datetime import date
from html import escape
from pathlib import Path
from typing import Any

import pytest

from mostlyright.cli import main
from mostlyright.edition import write_edition
from mostlyright.naming import HOME, NAME, PROGRAM_AUTHOR
from mostlyright.page import long_date, render_page
from mostlyright.question_file import read_question_file
from mostlyright.report import Report
from mostlyright.site import SURVEYS, WHY, Kept, Site, Step, changes, kept, plan, render_site

from .test_found import _report, _run

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "question-file.toml"
#: The address of a guide that somebody else makes with the program.
ANOTHER = "https://example.org/guide/"
NEXT, DONE = "What comes next", "What was announced, and when it was done"
CHANGED = '<a href="../method/#changes">What changed</a>'


@pytest.fixture
def report(tmp_path: Path) -> Report:
    return _report(tmp_path, _run("groq/b"))


def _parts(report: Report, site: Site | None = None, **given: Any) -> dict[str, str]:
    """Return what the page About holds under each of its headings, in their order.

    It is that of the guide whose steps `plan.toml` lists, unless `site` is another.
    """
    page = render_site(report, None, site=site or Site(HOME), **given)["about/index.html"]
    return _headed(page)


def _headed(page: str) -> dict[str, str]:
    found = re.findall(
        r'<section class="part"><div class="part-head"><h2(?: id="[a-z]+")?>(.*?)</h2></div>'
        r'<div class="part-body">(.*?)</div></section>',
        page,
        flags=re.DOTALL,
    )
    assert len(found) == page.count('<section class="part') == len(dict(found))
    return dict(found)


def test_the_page_about_gives_two_dated_figures_and_where_they_were_read(report: Report) -> None:
    gallup = "https://news.gallup.com/poll/704090/routine-college-students-despite-campus-limits"
    pew = "https://www.pewresearch.org/internet/2026/02/24/how-teens-use-and-view-ai/"
    assert _parts(report)["Why it exists"] == (
        # The share is that of the students: the first survey asked other adults, too.
        "<p>In a survey in October 2025, 57% of US college students said that they use AI in "
        "their coursework at least once a week "
        f'(<a href="{gallup}.aspx" rel="noreferrer">Gallup</a>). In a survey in September and '
        "October 2025, 54% of US teenagers aged 13 to 17 said that they had used an AI chatbot "
        f'to get help with schoolwork (<a href="{pew}" rel="noreferrer">Pew Research Center</a>)'
        f".</p><p>{escape(WHY)}</p>"
        "<p>Sources, read on 30 December 2026: Gallup, \u201cAI Is Routine for College Students, "
        "Despite Campus Limits\u201d, 1 April 2026; Pew Research Center, \u201cHow Teens Use and "
        "View AI\u201d, 24 February 2026.</p>"
    )


def test_every_figure_of_the_page_about_has_its_source_and_its_days(report: Report) -> None:
    said = _parts(report)["Why it exists"]
    # No figure stands on the page without a row, and no row without its sentence.
    assert re.findall(r"(\d+)%", said) == [str(found.figure) for found in SURVEYS]
    assert said.count("In a survey in ") == said.count("<a ") == len(SURVEYS)
    for found in SURVEYS:
        # Whom, in which year, and where: a newer survey does not make the sentence untrue.
        assert re.search(r"\b20\d\d$", found.asked) and found.group and found.said
        assert found.link.startswith("https://") and said.count(f'"{escape(found.link)}"') == 1
        assert date.fromisoformat(found.published) <= date.fromisoformat(found.read)
        assert int(found.asked[-4:]) <= date.fromisoformat(found.published).year
    # The page names one day for all of them.
    assert len({found.read for found in SURVEYS}) == 1


def test_the_steps_that_are_done_are_read_apart_from_the_ones_to_come(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    listed = tmp_path / "plan.toml"
    listed.write_text(
        '[[step]]\nwhen = "March 2028"\ntext = "More of them."\n'
        '[[kept]]\ntext = """Questions of a\nnew  kind"""\nwhen = "March  2027"\n'
        "named = 2027-01-09\ndone = 2027-02-28\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("mostlyright.site.resources.files", lambda _: tmp_path)
    assert kept() == [
        Kept(
            text="Questions of a new kind", when="March 2027", named="2027-01-09", done="2027-02-28"
        )
    ]
    assert plan() == [Step(when="March 2028", text="More of them.")]
    listed.write_text("# Nothing at present.\n", encoding="utf-8")
    assert kept() == [] and plan() == []


def test_a_step_that_is_done_has_a_note_on_its_day() -> None:
    steps = kept()
    assert [step.done for step in steps] == sorted((step.done for step in steps), reverse=True)
    for step in steps:
        assert date.fromisoformat(step.named) <= date.fromisoformat(step.done)
        assert step.text and step.text[0].isupper() and not step.text.endswith(".")
        # The note of the day says that the page About had named the step, and for when.
        when = re.escape(step.when.removeprefix("From "))
        words = rf"The page About had named [^.;]* (?:for|from) {when}[.;]"
        notes = [
            change
            for change in changes()
            if change.day == step.done and re.search(words, change.text)
        ]
        assert len(notes) == 1, step


def test_the_four_steps_of_december_2026_have_the_days_of_their_notes() -> None:
    """The days of the first steps, each with the words of two notes in the list of changes."""
    first = "The page About now says why the guide exists, what comes next and"
    for word, named, naming, done, doing in (
        (
            "graph",
            "2026-12-24",
            first,
            "2026-12-24",
            "The graph test joins the guide.",
        ),
        (
            "second edition",
            "2026-12-24",
            first,
            "2026-12-25",
            "The guide has a second edition of its questions:",
        ),
        (
            "physics and chemistry",
            "2026-12-24",
            first,
            "2026-12-25",
            "The guide asks questions of first-year physics and chemistry:",
        ),
        (
            "geometry",
            "2026-12-25",
            "it now names questions of geometry for January 2027.",
            "2026-12-28",
            "The guide has a new set of questions, of plane and solid geometry:",
        ),
    ):
        (step,) = [step for step in kept() if word in step.text and step.done <= "2026-12-28"]
        assert (step.named, step.done) == (named, done)
        for day, words in ((named, naming), (done, doing)):
            assert [change.day for change in changes() if words in change.text] == [day], words


def test_the_page_about_shows_what_was_named_and_what_is_done(
    report: Report, monkeypatch: pytest.MonkeyPatch
) -> None:
    ahead = [Step(when="March 2028", text="Questions of a <new> kind."), Step("Later", "More.")]
    past = [
        Kept("Questions of a <second> kind", "May 2027", "2027-01-09", "2027-02-28"),
        Kept("A first kind", "April 2027", "2026-12-31", "2026-12-31"),
    ]

    def parts(steps: list[Step], done: list[Kept]) -> dict[str, str]:
        monkeypatch.setattr("mostlyright.site.plan", lambda: steps)
        monkeypatch.setattr("mostlyright.site.kept", lambda: done)
        return _parts(report)

    listed = (
        '<ul class="next-steps"><li><strong>March 2028.</strong> Questions of a &lt;new&gt; kind.'
        "</li><li><strong>Later.</strong> More.</li></ul>"
    )
    table = (
        # The heading is only there with a step to come, and the sentence holds without one.
        "<p>This page named each of these steps before it was done, under the heading "
        "\u201cWhat comes next\u201d, which it has only while a step is planned. A step counts as "
        f"done on the day of its note under {CHANGED}, which says what it brought.</p>"
        '<div class="scroll stacks"><table class="versions"><thead><tr><th scope="col">Step</th>'
        '<th scope="col">Named on</th><th scope="col">Done on</th></tr></thead><tbody>'
        '<tr><th scope="row">Questions of a &lt;second&gt; kind</th>'
        '<td data-label="Named on"><time datetime="2027-01-09">9 January 2027</time></td>'
        '<td data-label="Done on"><time datetime="2027-02-28">28 February 2027</time></td></tr>'
        '<tr><th scope="row">A first kind</th>'
        '<td data-label="Named on"><time datetime="2026-12-31">31 December 2026</time></td>'
        '<td data-label="Done on"><time datetime="2026-12-31">31 December 2026</time></td></tr>'
        "</tbody></table>"
    )
    # Neither; only steps to come, as before; only steps that are done; both.
    neither = parts([], [])
    assert NEXT not in neither and DONE not in neither
    only = parts(ahead, [])
    assert DONE not in only
    assert only[NEXT] == f"{listed}<p>What was done is listed, with its date, under {CHANGED}.</p>"
    over = parts([], past)
    assert NEXT not in over and over[DONE].startswith(table)
    both = parts(ahead, past)
    assert both[NEXT] == listed and both[DONE] == over[DONE]
    names = list(both)
    assert names[names.index(NEXT) : names.index(NEXT) + 3] == [NEXT, DONE, "How it works"]
    # The other parts of the page do not change with them, and the link stands once.
    for found in (only, over, both):
        assert {name: found[name] for name in neither} == neither
        assert sum(body.count(CHANGED) for body in found.values()) == 1


def test_the_page_about_shows_the_steps_of_the_guide(report: Report) -> None:
    parts = _parts(report)
    assert (NEXT in parts) == bool(plan()) and (DONE in parts) == bool(kept())
    rows = re.findall(r"<tr><th scope=\"row\">(.*?)</th>(.*?)</tr>", parts.get(DONE, ""))
    assert [name for name, _ in rows] == [escape(step.text) for step in kept()]
    for (_, days), step in zip(rows, kept(), strict=True):
        assert re.findall(r"<time [^>]*>([^<]*)</time>", days) == [
            long_date(step.named),
            long_date(step.done),
        ]


# --------------------------------------------------------------------------
# A guide that somebody else makes with the program
# --------------------------------------------------------------------------


@pytest.mark.parametrize("address", [ANOTHER, f"{HOME}next/", HOME.replace("https", "http"), None])
def test_another_guide_shows_no_step_that_it_did_not_announce(
    report: Report, monkeypatch: pytest.MonkeyPatch, address: str | None
) -> None:
    monkeypatch.setattr("mostlyright.site.plan", lambda: [Step("Later", "More of them.")])
    monkeypatch.setattr(
        "mostlyright.site.kept", lambda: [Kept("A first kind", "Later", "2026-12-31", "2027-01-02")]
    )
    home, other = _parts(report), _parts(report, Site(address))
    assert home.pop(NEXT) and home.pop(DONE)
    # Everything else is the same page.
    assert other == home


def test_the_guide_of_a_question_file_claims_nothing_that_this_guide_did(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    done = Kept("Questions of a first kind", "May 2027", "2027-01-09", "2027-02-28")
    monkeypatch.setattr("mostlyright.site.kept", lambda: [done])
    monkeypatch.setattr("mostlyright.site.plan", lambda: [Step("Later", "More of them.")])
    edition = tmp_path / "mine.jsonl"
    write_edition(read_question_file(EXAMPLE), edition)
    simulated = tmp_path / "simulated"
    arguments = ["simulate", "--out", str(simulated), "--edition", str(edition)]
    assert main([*arguments, "--profiles", "steady"]) == 0
    out = tmp_path / "site"
    arguments = ["report", str(simulated / "logs"), "--out", str(out), "--address", ANOTHER]
    arguments += ["--author", "A. Teacher", "--doi", "10.5281/zenodo.1234567"]
    assert main(arguments) == 0
    about = (out / "about" / "index.html").read_text(encoding="utf-8")
    assert f"<p>{NAME} is made by A. Teacher.</p>" in about
    # The sets of the program are not those of this guide, and no page of it announced them.
    assert done.text not in about and "More of them." not in about
    assert NEXT not in _headed(about) and DONE not in _headed(about)
    # The archive has the questions and the author of the program, not those of this guide.
    cite = (out / "cite" / "index.html").read_text(encoding="utf-8")
    assert (
        "Each release there has a DOI of its own and holds the program\u2019s own questions" in cite
    )
    [program] = re.findall(r'<pre id="bibtex-3" class="reply">(.*?)</pre>', cite, flags=re.DOTALL)
    assert f"author = {{{PROGRAM_AUTHOR}}}" in program and "A. Teacher" not in program


# --------------------------------------------------------------------------
# Who makes it
# --------------------------------------------------------------------------


def test_its_code_is_that_of_the_guide_also_beside_the_words_of_the_author(report: Report) -> None:
    link = "https://example.org/code"
    is_open = f'code, method and questions are open: <a href="{link}">example.org/code</a>.</p>'
    made, note = f"<p>{NAME} is made by A. Person.</p>", "I also write a <chess> program."
    words = f"<p>{escape(note)}</p>"
    write = '<p id="contact">'
    alone = is_open.replace("questions are", f"questions of {NAME} are")
    for author, before in (("A. Person", f"{made}<p>Its {is_open}"), (None, f"<p>The {alone}")):
        for said, after in ((None, ""), (note, words)):
            site = Site(HOME, contact="guide@example.org", author_note=said)
            who = _parts(report, site, author=author, code_link=link)["Who makes it"]
            # What the author says comes after the code: "its" is the guide, not their program.
            assert who.startswith(f"{before}{after}{write}"), (author, said)
    # The main page says it in the same way.
    for author, said in (
        (None, f"The {alone}"),
        ("A. Person", f"{NAME} is made by A. Person. Its "),
    ):
        assert f"<h2>About</h2><p>{said}" in render_page(report, author=author, code_link=link)
