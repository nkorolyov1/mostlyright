"""What the guide has found so far: up to three lines above the list of subjects.

Each line repeats counts of the tables of the page and is chosen by a rule, not by hand.
The tests give every rule the states that the logs can be in, and compare whole sentences.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from inspect_ai import Task
from inspect_ai import eval as run_eval
from inspect_ai.model import get_model

from mostlyright import mostlyright, mostlyright_graphs, mostlyright_pictures
from mostlyright import page as pages
from mostlyright.edition import load_edition
from mostlyright.page import MAIN, Found, found_lines, render_page
from mostlyright.report import (
    Answer,
    Condition,
    GraphReport,
    GraphResult,
    ModelResult,
    Part,
    PictureReport,
    PictureResult,
    Report,
    Share,
    SubjectResult,
    collect,
)
from mostlyright.simulate import PROFILES, Profile, responder
from mostlyright.site import Site, render_site

CONDITION = Condition("pilot", "0" * 64, "0.1", "1", "0.2", True)
HIGH = {"reasoning_effort": "high"}
MAX = {"reasoning_effort": "max"}
#: The questions of each of the two subjects of these reports.
EACH = 120
LARGEST = "Of the subjects that a model has finished at more than one effort, this is the "
LARGEST += "largest difference so far."
LABELS = {
    "google/a": {"name": "Model A", "default_effort": "minimal", "cost": "free"},
    "groq/b": {"name": "Model B", "cost": "free"},
    "plan/c": {"name": "Model C", "default_effort": "medium", "cost": "plan"},
}


def _link(key: str) -> str:
    return f"#{key}"


def _part(
    model: str,
    settings: dict[str, Any] | None,
    subject: str,
    *,
    wrong: int = 0,
    declined: int = 0,
    answered: int = EACH,
    day: int = 21,
) -> Part:
    """Return a log of one model with answers to the first questions of a subject."""
    settings = dict(settings or {})
    hour = 10 if subject == "algebra" else 12
    created = f"2026-12-{day}T{hour}:00:00+00:00"
    name = "-".join(f"{key}-{value}" for key, value in sorted(settings.items())) or "plain"
    part = Part(
        model=model,
        log_file=f"{created}-{model.replace('/', '-')}-{name}-{subject}.eval",
        created=created,
        status="success",
        condition=CONDITION,
        edition_subjects={"algebra": EACH, "integral_calc": EACH},
        settings=settings,
        versions={},
        completed=created.replace(":00:00", ":30:00"),
    )
    outcomes = ["incorrect"] * wrong + ["declined"] * declined
    outcomes += ["correct"] * (answered - len(outcomes))
    part.scored = {
        f"pilot/{subject}/template/{number:03d}": Answer(subject, "template", 1, outcome, "", ())
        for number, outcome in enumerate(outcomes)
    }
    part.began = datetime.fromisoformat(created).timestamp()
    return part


def _run(
    model: str,
    settings: dict[str, Any] | None = None,
    *,
    algebra: int = 0,
    integral: int = 0,
    day: int = 21,
    **more: Any,
) -> list[Part]:
    """Return the logs of a run in both subjects, with so many wrong answers in each."""
    return [
        _part(model, settings, "algebra", wrong=algebra, day=day, **more),
        _part(model, settings, "integral_calc", wrong=integral, day=day, **more),
    ]


def _report(tmp_path: Path, *runs: list[Part], labels: dict[str, Any] | None = None) -> Report:
    parts = [part for run in runs for part in run]
    return collect(tmp_path, parts=(parts, []), labels=LABELS if labels is None else labels)


def _line(report: Report, title: str) -> Found | None:
    found = [line for line in found_lines(report, _link) if line.title == title]
    assert len(found) <= 1
    return found[0] if found else None


EFFORTS, PICTURE, CLEAN = (
    "One model, different efforts",
    "One question, as a picture and in words",
    "No wrong answer",
)


def test_the_largest_difference_between_two_efforts_of_one_model(tmp_path: Path) -> None:
    report = _report(
        tmp_path,
        _run("google/a", algebra=9, integral=5),
        _run("google/a", HIGH, algebra=0, integral=3, day=22),
        _run("groq/b", algebra=1),
    )
    assert _line(report, EFFORTS) == Found(
        EFFORTS,
        "Model A gave 9 wrong answers to the 120 questions of Algebra at its default effort "
        f"(Minimal), and none at High effort. {LARGEST}",
        (("Default effort (Minimal)", 9, 120), ("High effort", 0, 120)),
        ("#algebra", "All results in Algebra"),
    )
    # Every number of the line is a count of the table.
    by_effort = {
        run.effort: run.subjects["algebra"].incorrect.count
        for run in report.models
        if run.model == "google/a"
    }
    assert by_effort == {"": 9, "high": 0}


def test_the_run_with_more_wrong_answers_is_named_first(tmp_path: Path) -> None:
    # Here the higher effort has more wrong answers, and the other run is not without one.
    report = _report(
        tmp_path,
        _run("google/a", integral=2),
        _run("google/a", HIGH, integral=7, day=22),
    )
    line = _line(report, EFFORTS)
    assert line is not None
    assert line.text == (
        "Model A gave 7 wrong answers to the 120 questions of Integral calculus at High "
        f"effort, and 2 at its default effort (Minimal). {LARGEST}"
    )
    assert line.counts == (("High effort", 7, 120), ("Default effort (Minimal)", 2, 120))
    assert line.link == ("#integral_calc", "All results in Integral calculus")
    # One wrong answer is one answer.
    one = _report(tmp_path, _run("google/a"), _run("google/a", HIGH, algebra=1, day=22))
    line = _line(one, EFFORTS)
    assert line is not None
    assert line.text.startswith(
        "Model A gave 1 wrong answer to the 120 questions of Algebra at High effort, and none at "
    )


def test_two_efforts_are_compared_only_where_both_runs_have_finished(tmp_path: Path) -> None:
    # The run at the higher effort has answered half of Algebra: Algebra is not compared,
    # though the counts there differ more than those of the subject that both have finished.
    report = _report(
        tmp_path,
        _run("google/a", algebra=30, integral=4),
        [
            _part("google/a", HIGH, "algebra", answered=60, day=22),
            _part("google/a", HIGH, "integral_calc", wrong=1, day=22),
        ],
    )
    line = _line(report, EFFORTS)
    assert line is not None
    assert line.counts == (("Default effort (Minimal)", 4, 120), ("High effort", 1, 120))
    # With no subject that both have finished there is no line.
    begun = _report(
        tmp_path,
        _run("google/a", algebra=30, integral=4),
        [_part("google/a", HIGH, "algebra", answered=60, day=22)],
    )
    assert _line(begun, EFFORTS) is None


def test_without_a_difference_between_two_efforts_there_is_no_such_line(tmp_path: Path) -> None:
    # One effort only; two efforts with the same counts; two models that differ.
    assert _line(_report(tmp_path, _run("google/a", algebra=9)), EFFORTS) is None
    same = _report(tmp_path, _run("google/a", algebra=3), _run("google/a", HIGH, algebra=3, day=22))
    assert _line(same, EFFORTS) is None
    others = _report(tmp_path, _run("google/a", algebra=9), _run("groq/b"))
    assert _line(others, EFFORTS) is None


def test_among_equal_differences_the_first_of_the_table_is_taken(tmp_path: Path) -> None:
    def report(integral: int) -> Report:
        return _report(
            tmp_path,
            _run("google/a", algebra=6, integral=integral),
            _run("google/a", HIGH, algebra=1, day=22),
            _run("plan/c", algebra=5),
            _run("plan/c", MAX, day=22),
        )

    # Both models differ by five in Algebra.  The table has Model C first: its run at the
    # highest effort has more right answers than that of Model A.
    equal = report(0)
    assert pages._card_order(equal)[0].model == "plan/c"
    line = _line(equal, EFFORTS)
    assert line is not None
    assert line.text == (
        "Model C gave 5 wrong answers to the 120 questions of Algebra at its default effort "
        f"(Medium), and none at Max effort. {LARGEST}"
    )
    # A larger difference wins wherever it stands.
    line = _line(report(7), EFFORTS)
    assert line is not None
    assert line.text == (
        "Model A gave 7 wrong answers to the 120 questions of Integral calculus at its default "
        f"effort (Minimal), and none at High effort. {LARGEST}"
    )
    # Within a model, the first subject of the table.
    line = _line(report(5), EFFORTS)
    assert line is not None
    assert line.counts == (("Default effort (Medium)", 5, 120), ("Max effort", 0, 120))
    both = _report(
        tmp_path, _run("google/a", algebra=4, integral=4), _run("google/a", HIGH, day=22)
    )
    line = _line(both, EFFORTS)
    assert line is not None and line.link == ("#algebra", "All results in Algebra")


def test_three_efforts_of_a_model_are_compared_two_by_two(tmp_path: Path) -> None:
    report = _report(
        tmp_path,
        _run("google/a", algebra=4),
        _run("google/a", HIGH, algebra=9, day=22),
        _run("google/a", MAX, algebra=1, day=23),
    )
    line = _line(report, EFFORTS)
    assert line is not None
    assert line.counts == (("High effort", 9, 120), ("Max effort", 1, 120))


def test_two_runs_at_the_same_effort_are_no_pair_of_efforts(tmp_path: Path) -> None:
    # A run whose settings name the default effort, and one whose settings name none.
    report = _report(tmp_path, _run("google/a", algebra=9), _run("google/a", HIGH, day=22))
    low, high = (
        next(run for run in report.models if run.effort == effort) for effort in ("", "high")
    )
    named = replace(high, effort="minimal", row="google/a@minimal")
    assert _line(replace(report, models=[named, low]), EFFORTS) is None
    # Without a label the default effort has no name, and the line still says which run.
    plain = _report(
        tmp_path, _run("google/a", algebra=9), _run("google/a", HIGH, day=22), labels={}
    )
    line = _line(plain, EFFORTS)
    assert line is not None
    assert line.text == (
        "google/a gave 9 wrong answers to the 120 questions of Algebra at its default effort, "
        f"and none at High effort. {LARGEST}"
    )
    assert line.counts == (("Default effort", 9, 120), ("High effort", 0, 120))


def _share(count: int, total: int) -> Share:
    return Share(count, total, count / total if total else 0.0, 0.0, 1.0)


def _way(wrong: int, *, declined: int = 0, answered: int = EACH) -> SubjectResult:
    """Return the answers of a run to the questions asked in one way, with a picture or in words."""
    right = answered - wrong - declined
    return SubjectResult(
        subject="pictures",
        expected=EACH,
        scored=answered,
        complete=answered == EACH,
        measured=True,
        correct=_share(right, answered),
        incorrect=_share(wrong, answered),
        declined=_share(declined, answered),
        invalid=_share(0, answered),
        incorrect_of_answered=None,
    )


def _shown(
    model: str,
    wrong: int,
    in_words: int = 0,
    *,
    only: int | None = None,
    effort: str = "",
    graph: bool = False,
    simulated: bool = False,
    answered: int = EACH,
    declined: int = 0,
) -> Any:
    """Return a run of the picture test, or of the graph test, with so many wrong answers.

    `only` of them are to questions that the run answered correctly in words: all of them
    unless said.
    """
    told = _way(in_words, declined=declined)
    common: dict[str, Any] = {
        "model": model,
        "simulated": simulated,
        "log_files": [],
        "created": "",
        "last_created": "",
        "settings": {},
        "tokens": {},
        "unscored": 0,
        "picture": _way(wrong, answered=answered),
        "words": told,
        "only_with_picture": _share(wrong if only is None else only, told.correct.count),
        "effort": effort,
        "row": model,
    }
    return GraphResult(kinds={}, **common) if graph else PictureResult(levels={}, **common)


def _with_tests(report: Report, pictures: list[Any] = (), graphs: list[Any] = ()) -> Report:  # type: ignore[assignment]
    more: dict[str, Any] = {}
    if pictures:
        more["pictures"] = PictureReport("1", {}, EACH, list(pictures), [], 0)
    if graphs:
        more["graphs"] = GraphReport("1", {}, EACH, list(graphs), [], 0)
    return replace(report, **more)


@pytest.fixture
def plain(tmp_path: Path) -> Report:
    """A model with a run at each of two efforts, and one with a single run: all without a
    difference, so that only the tests with pictures have something to say."""
    return _report(
        tmp_path,
        _run("plan/c", algebra=1),
        _run("plan/c", MAX, algebra=1, day=22),
        _run("groq/b", algebra=1),
    )


def test_the_run_that_got_right_in_words_what_it_got_wrong_with_the_picture(plain: Report) -> None:
    report = _with_tests(
        plain, [_shown("plan/c", 1, effort="max"), _shown("plan/c", 9), _shown("groq/b", 0)]
    )
    assert _line(report, PICTURE) == Found(
        PICTURE,
        "Model C at its default effort (Medium) answered 9 of 120 questions about number lines "
        "wrongly when they came as a picture, and all 120 correctly when the same questions came "
        "in words.",
        (("As a picture", 9, 120), ("In words", 0, 120)),
        ("#pictures", "The picture test"),
    )
    # The graph test counts too, and the run with the most such questions is taken.
    both = _with_tests(
        plain,
        [_shown("plan/c", 9)],
        [_shown("groq/b", 11, graph=True), _shown("plan/c", 2, graph=True)],
    )
    assert _line(both, PICTURE) == Found(
        PICTURE,
        "Model B at its default effort answered 11 of 120 questions about functions wrongly when "
        "the graph came as a picture, and all 120 correctly when the same questions came in words.",
        (("As a picture", 11, 120), ("In words", 0, 120)),
        ("#graphs", "The graph test"),
    )
    # With as many in both tests, the picture test comes first, as on the page.
    equal = _with_tests(plain, [_shown("plan/c", 9)], [_shown("groq/b", 9, graph=True)])
    line = _line(equal, PICTURE)
    assert line is not None and line.link == ("#pictures", "The picture test")


def test_the_line_says_how_the_questions_went_in_words(plain: Report) -> None:
    def said(*runs: Any) -> str:
        line = _line(_with_tests(plain, list(runs)), PICTURE)
        assert line is not None
        return line.text.split(" when they came as a picture, and ")[1]

    words = " when the same questions came in words."
    assert said(_shown("groq/b", 9)) == f"all 120 correctly{words}"
    # Wrong in words too: seven of the nine are to questions that were right in words.
    line = _line(_with_tests(plain, [_shown("groq/b", 9, 2, only=7)]), PICTURE)
    assert line is not None
    assert line.text.endswith(f"wrongly when they came as a picture, and 2 wrongly{words}")
    assert line.counts == (("As a picture", 9, 120), ("In words", 2, 120))
    # Declined in words, and none wrong: "all correctly" would not be true.
    assert said(_shown("groq/b", 9, declined=3)) == f"none wrongly{words}"
    # The choice goes by the questions that were right in words, not by all the wrong ones.
    line = _line(
        _with_tests(plain, [_shown("groq/b", 30, 30, only=2), _shown("plan/c", 5)]), PICTURE
    )
    assert line is not None and line.counts[0] == ("As a picture", 5, 120)


def test_runs_that_say_nothing_yet_give_no_line_on_pictures(plain: Report) -> None:
    assert _line(plain, PICTURE) is None
    for run in (
        _shown("groq/b", 0),  # no wrong answer with the picture
        _shown("groq/b", 9, only=0),  # wrong with the picture, and as wrong in words
        _shown("groq/b", 9, answered=100),  # not finished
        _shown("groq/b", 9, simulated=True),  # no real model
    ):
        assert _line(_with_tests(plain, [run]), PICTURE) is None
        assert _line(_with_tests(plain, [], [replace_kind(run)]), PICTURE) is None
    # A run without any answer in one of the two ways.
    empty = replace(_shown("groq/b", 9), words=None, only_with_picture=None)
    assert _line(_with_tests(plain, [empty]), PICTURE) is None
    # A finished run beside them is taken.
    report = _with_tests(plain, [_shown("groq/b", 9, answered=100), _shown("plan/c", 2)])
    line = _line(report, PICTURE)
    assert line is not None and line.counts[0] == ("As a picture", 2, 120)


def replace_kind(run: PictureResult) -> GraphResult:
    """Return the same counts as a run of the graph test."""
    assert run.picture is not None and run.words is not None and run.only_with_picture is not None
    return _shown(
        run.model,
        run.picture.incorrect.count,
        run.words.incorrect.count,
        only=run.only_with_picture.count,
        graph=True,
        simulated=run.simulated,
        answered=run.picture.scored,
    )


def test_a_report_without_efforts_names_the_model_alone(tmp_path: Path) -> None:
    report = _report(tmp_path, _run("groq/b", algebra=1), _run("plan/c", algebra=1), labels={})
    line = _line(_with_tests(report, [_shown("groq/b", 3)]), PICTURE)
    assert line is not None
    assert line.text.startswith("groq/b answered 3 of 120 questions about number lines wrongly ")


def test_the_models_without_a_wrong_answer_are_named(tmp_path: Path) -> None:
    report = _report(
        tmp_path,
        _run("plan/c"),
        _run("plan/c", MAX, day=22),
        _run("google/a"),
        _run("groq/b"),
        _run("x/wrong", integral=1),
        _run("x/other", algebra=2),
    )
    assert _line(report, CLEAN) == Found(
        CLEAN,
        "Three of the five models have finished the 240 questions in each of their runs, "
        "without a wrong answer: Model C, and two that are free of charge, Model A and Model B.",
        (("Each of the three", 0, 240),),
        ("#results", "The table of all models"),
    )

    def said(*names: str, labels: dict[str, Any] | None = None) -> str:
        runs = [_run(name) for name in names] + [_run("x/wrong", integral=1)]
        line = _line(_report(tmp_path, *runs, labels=labels), CLEAN)
        assert line is not None
        return line.text

    # No model of these has two runs, and the line says nothing of runs.
    start = "of the three models have finished the 240 questions without a wrong answer: "
    # One that is free and one that is not; only free ones; only others; no labels at all.
    assert said("plan/c", "groq/b") == (
        f"Two {start}Model C, and one that is free of charge, Model B."
    )
    assert said("google/a", "groq/b") == f"Two {start}Model A and Model B."
    assert said("plan/c", "x/z") == f"Two {start}Model C and x/z."
    assert said("x/b", "x/a", labels={}) == f"Two {start}x/a and x/b."
    one = _line(_report(tmp_path, _run("groq/b"), _run("x/wrong", algebra=3)), CLEAN)
    assert one is not None
    assert one.text == (
        "One of the two models has finished the 240 questions without a wrong answer: Model B."
    )
    assert one.counts == (("Model B", 0, 240),)


def test_every_model_or_no_model_without_a_wrong_answer(tmp_path: Path) -> None:
    def said(*runs: list[Part]) -> str | None:
        line = _line(_report(tmp_path, *runs), CLEAN)
        return line.text if line is not None else None

    done = "finished the 240 questions without a wrong answer."
    assert said(_run("groq/b")) == f"Model B has {done}"
    assert said(_run("groq/b"), _run("plan/c")) == f"Both models have {done}"
    assert said(_run("groq/b"), _run("plan/c"), _run("google/a")) == f"All three models have {done}"
    line = _line(_report(tmp_path, _run("groq/b"), _run("plan/c")), CLEAN)
    assert line is not None and line.counts == (("Each of the two", 0, 240),)
    assert said(_run("groq/b", algebra=1)) is None
    assert said(_run("groq/b", algebra=1), _run("plan/c", integral=1)) is None
    # Where a model has two runs, the line says that each of them counts.
    both = "finished the 240 questions in each of its runs, without a wrong answer"
    two = [_run("plan/c"), _run("plan/c", MAX, day=22)]
    assert said(*two) == f"Model C has {both}."
    assert said(*two, _run("groq/b", algebra=1)) == f"One of the two models has {both}: Model C."
    assert said(*two, _run("groq/b")) == (
        "Both models have finished the 240 questions in each of their runs, without a wrong answer."
    )


def test_a_model_counts_only_when_each_of_its_runs_is_finished_and_clean(tmp_path: Path) -> None:
    other = _run("x/wrong", algebra=4)

    def clean(*runs: list[Part]) -> bool:
        return _line(_report(tmp_path, *runs, other), CLEAN) is not None

    assert clean(_run("plan/c"), _run("plan/c", MAX, day=22))
    # A wrong answer at one of the two efforts; a run that has not answered everything,
    # though none of its answers is wrong; a subject that was not begun.
    assert not clean(_run("plan/c"), _run("plan/c", MAX, integral=1, day=22))
    assert not clean(_run("plan/c"), _run("plan/c", MAX, answered=100, day=22))
    assert not clean(_run("plan/c", answered=119))
    assert not clean([_part("plan/c", None, "algebra")])
    # A declined answer is not a wrong one, as in the table.
    report = _report(tmp_path, _run("plan/c", declined=5), other)
    line = _line(report, CLEAN)
    assert line is not None
    assert line.text == (
        "One of the two models has finished the 240 questions without a wrong answer: Model C."
    )
    run = next(run for run in report.models if run.model == "plan/c")
    assert (run.overall.declined.count, run.overall.incorrect.count) == (10, 0)


def test_many_models_without_a_wrong_answer_are_counted_and_not_named(tmp_path: Path) -> None:
    report = _report(tmp_path, _run("x/a"), _run("x/wrong", algebra=1), labels={})
    first = next(run for run in report.models if run.model == "x/a")
    wrong = next(run for run in report.models if run.model == "x/wrong")

    def said(count: int) -> str:
        models: list[ModelResult] = [
            replace(first, model=f"x/{letter}", row=f"x/{letter}")
            for letter in "gfedcbahijk"[:count]
        ]
        line = _line(replace(report, models=[*models, wrong]), CLEAN)
        assert line is not None
        return line.text

    assert said(6) == (
        "Six of the seven models have finished the 240 questions without a wrong answer: x/b, x/c, "
        "x/d, x/e, x/f and x/g."
    )
    assert said(7) == (
        "Seven of the eight models have finished the 240 questions without a wrong answer."
    )
    assert said(11) == (
        "11 of the 12 models have finished the 240 questions without a wrong answer."
    )


def test_simulated_models_have_found_nothing(tmp_path: Path) -> None:
    report = _report(
        tmp_path,
        _run("google/a", algebra=9),
        _run("google/a", HIGH, day=22),
        _run("groq/b"),
    )
    assert [line.title for line in found_lines(report, _link)] == [EFFORTS, CLEAN]
    for simulated in ("some", "all"):
        assert found_lines(replace(report, simulated=simulated), _link) == []
        assert 'class="found"' not in render_page(replace(report, simulated=simulated))
    # The same from logs: a model of the simulation beside a real one.
    mixed = _report(tmp_path, _run("google/a"), _run("mockllm/simulated-steady"))
    assert mixed.simulated == "some"
    assert found_lines(mixed, _link) == []


def test_the_page_opens_with_the_lines_and_leads_to_their_tables(tmp_path: Path) -> None:
    report = _report(
        tmp_path,
        _run("google/a", algebra=9),
        _run("google/a", HIGH, day=22),
        _run("groq/b"),
    )
    page = render_page(report)
    assert (
        f'{MAIN}<section class="found" id="found" aria-labelledby="found-title">'
        '<h2 id="found-title">What the guide has found so far</h2>'
        '<p class="found-lead">Two results from the tables below.</p>'
        '<ul class="found-list"><li><h3>One model, different efforts</h3>'
        '<div class="found-what"><p>Model A gave 9 wrong answers to the 120 questions of Algebra '
    ) in page
    assert (
        '<p class="found-more"><a href="#algebra">All results in Algebra</a></p></div>'
        '<dl class="found-counts"><div><dt>Default effort (Minimal)</dt><dd>'
        '<span class="marks" aria-hidden="true"><i class="m-incorrect"></i></span>'
        "<b>9 of 120 wrong</b></dd></div><div><dt>High effort</dt><dd>"
        '<span class="marks" aria-hidden="true"><i class="m-correct"></i></span>'
        "<b>0 of 120 wrong</b></dd></div></dl></li>"
    ) in page
    assert (
        '<p class="found-more"><a href="#results">The table of all models</a></p></div>'
        '<dl class="found-counts"><div><dt>Model B</dt><dd>'
    ) in page
    assert (
        '</ul><p class="found-note">Each line gives the counts behind the tables below. It '
        "describes these runs on these questions, not every use of a model.</p></section>"
        '<nav class="pick" id="subjects"'
    ) in page
    # Both links lead to a place of the page, and the part has one heading of its own.
    assert page.count('<h2 class="card-head" id="results">Right answers by subject</h2>') == 1
    assert page.count(' id="results"') == 1 and page.count(' id="algebra"') == 1
    assert page.count(' id="found"') == 1 and page.count(' id="found-title"') == 1
    # With the pages around the main page, the first line leads to the page of the subject.
    site = Site("https://example.org/guide/")
    assert '<a href="subjects/algebra/">All results in Algebra</a>' in render_page(
        report, site=site
    )
    assert "subjects/algebra/index.html" in render_site(report, None, site=site)
    # One line alone, and a page that has nothing to say.
    alone = render_page(_report(tmp_path, _run("groq/b"), _run("x/wrong", algebra=1)))
    assert '<p class="found-lead">One result from the tables below.</p>' in alone
    assert alone.count("<li><h3>") == 1
    nothing = render_page(_report(tmp_path, _run("groq/b", algebra=1)))
    assert 'class="found"' not in nothing and "What the guide has found" not in nothing
    assert f'{MAIN}<nav class="pick" id="subjects"' in nothing


def test_names_from_labels_and_logs_are_escaped(tmp_path: Path) -> None:
    labels = {"groq/b": {"name": "<b>B & co</b>"}}
    page = render_page(_report(tmp_path, _run("groq/b"), _run("x/<i>", algebra=1), labels=labels))
    assert "without a wrong answer: &lt;b&gt;B &amp; co&lt;/b&gt;.</p>" in page
    assert "<dt>&lt;b&gt;B &amp; co&lt;/b&gt;</dt>" in page
    assert "<b>B & co</b>" not in page


def _ask(profile: Profile, task: Task, log_dir: Path) -> None:
    model = get_model(profile.model, custom_outputs=responder(profile, load_edition("demo")))
    log = run_eval(task, model=model, log_dir=str(log_dir), display="none")[0]
    assert log.status == "success"


def test_the_line_on_pictures_leads_to_its_test_on_the_page(tmp_path: Path) -> None:
    """The simulated model that misreads pictures, shown as if it were a real one."""
    profile = PROFILES["careless"]
    for task in (mostlyright, mostlyright_pictures, mostlyright_graphs):
        _ask(profile, task(edition="demo"), tmp_path)
    simulated = collect(tmp_path)
    assert simulated.pictures is not None and simulated.graphs is not None
    assert found_lines(simulated, _link) == []

    def real(results: list[Any]) -> list[Any]:
        return [replace(result, simulated=False) for result in results]

    report = replace(
        simulated,
        simulated="none",
        models=real(simulated.models),
        pictures=replace(simulated.pictures, models=real(simulated.pictures.models)),
        graphs=replace(simulated.graphs, models=real(simulated.graphs.models)),
    )
    line = _line(report, PICTURE)
    assert line is not None
    tests = {"#pictures": report.pictures, "#graphs": report.graphs}
    (run,) = tests[line.link[0]].models
    # The line repeats the counts of the table of its test.
    assert line.counts == (
        ("As a picture", run.picture.incorrect.count, run.picture.expected),
        ("In words", run.words.incorrect.count, run.words.expected),
    )
    assert run.only_with_picture.count == max(
        test.models[0].only_with_picture.count for test in tests.values()
    )
    page = render_page(report)
    assert f'<a href="{line.link[0]}">{line.link[1]}</a>' in page
    assert page.count('<h2 id="pictures">') == 1 and page.count('<h2 id="graphs">') == 1
