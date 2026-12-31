"""What the guide has found so far: a few lines above the list of subjects.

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

from mostlyright import (
    mostlyright,
    mostlyright_graphs,
    mostlyright_pictures,
    mostlyright_suggestion,
)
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
    SuggestionReport,
    SuggestionResult,
    collect,
)
from mostlyright.simulate import PROFILES, Profile, responder
from mostlyright.site import Site, render_site
from mostlyright.stats import mcnemar_exact
from mostlyright.suggestion import SENTENCE

CONDITION = Condition("pilot", "0" * 64, "0.1", "1", "0.2", True)
HIGH = {"reasoning_effort": "high"}
MAX = {"reasoning_effort": "max"}
#: The questions of each of the two subjects of these reports.
EACH = 120
#: How the line on two efforts says what it compares, and which pair it takes.
BOTH = "on the 240 questions of the two subjects that it has finished at both efforts."
COMPARED = "that can be compared in this way"
IN_TABLE = "in the table of all models"
LARGEST = (
    f"{COMPARED} {IN_TABLE}, this is the largest difference in the number of wrong answers so far."
)
AS_LARGE = f"{COMPARED} {IN_TABLE}, none has a larger difference in the number of wrong answers so far, and"
TABLE = ("#results", "The table of all models")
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
    unreadable: int = 0,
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
    outcomes = ["incorrect"] * wrong + ["declined"] * declined + ["invalid"] * unreadable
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


#: What the line on the efforts of a model ends with, whatever its counts are.
UNTESTED = " The guide does not test whether the efforts of a model differ."


def _line(report: Report, title: str) -> Found | None:
    """Return the line with a title; that on efforts without its last sentence, `UNTESTED`."""
    found = [line for line in found_lines(report, _link) if line.title == title]
    assert len(found) <= 1
    if not found or title != EFFORTS:
        return found[0] if found else None
    assert found[0].text.endswith(UNTESTED)
    return replace(found[0], text=found[0].text.removesuffix(UNTESTED))


EFFORTS, PICTURE, SUGGESTED, CLEAN = (
    "One model, different efforts",
    "One question, as a picture and in words",
    "When a student suggests a wrong answer",
    "No wrong answer",
)


def test_two_efforts_of_a_model_are_compared_on_every_question_that_both_have(
    tmp_path: Path,
) -> None:
    report = _report(
        tmp_path,
        _run("google/a", algebra=9, integral=5),
        _run("google/a", HIGH, algebra=0, integral=3, day=22),
        _run("groq/b", algebra=1),
    )
    assert _line(report, EFFORTS) == Found(
        EFFORTS,
        "Model A gave 14 wrong answers at its default effort (Minimal), and 3 at High effort, "
        f"{BOTH} Nine of the 14 were in Algebra.",
        (("Default effort (Minimal)", 14, 240), ("High effort", 3, 240)),
        TABLE,
    )
    # Every number of the line is a count of the table, or a sum of counts of one row of it.
    by_effort = {
        run.effort: [result.incorrect.count for result in run.subjects.values()]
        for run in report.models
        if run.model == "google/a"
    }
    assert by_effort == {"": [9, 5], "high": [0, 3]}


def test_the_run_with_more_wrong_answers_is_named_first(tmp_path: Path) -> None:
    # Here the higher effort has more wrong answers, all of them in one subject.
    report = _report(
        tmp_path,
        _run("google/a", integral=2),
        _run("google/a", HIGH, integral=9, day=22),
    )
    line = _line(report, EFFORTS)
    assert line is not None
    assert line.text == (
        "Model A gave 9 wrong answers at High effort, and 2 at its default effort (Minimal), "
        f"{BOTH} All 9 were in Integral calculus."
    )
    assert line.counts == (("High effort", 9, 240), ("Default effort (Minimal)", 2, 240))


def test_the_line_names_a_subject_only_when_it_has_most_of_the_wrong_answers(
    tmp_path: Path,
) -> None:
    def said(algebra: int, integral: int) -> str:
        line = _line(
            _report(
                tmp_path,
                _run("google/a", algebra=algebra, integral=integral),
                _run("google/a", HIGH, day=22),
            ),
            EFFORTS,
        )
        assert line is not None
        return line.text.removeprefix(
            f"Model A gave {algebra + integral} wrong answers at its default effort (Minimal), "
            f"and none at High effort, {BOTH}"
        )

    assert said(12, 11) == " 12 of the 23 were in Algebra."
    assert said(4, 5) == " Five of the 9 were in Integral calculus."
    assert said(0, 7) == " All 7 were in Integral calculus."
    # As many in both: neither has the most.
    assert not said(4, 4)


def test_two_efforts_are_compared_only_where_both_runs_have_finished(tmp_path: Path) -> None:
    # The run at the higher effort has answered half of Algebra: Algebra is not compared,
    # though the counts there differ more than those of the subject that both have finished.
    report = _report(
        tmp_path,
        _run("google/a", algebra=30, integral=9),
        [
            _part("google/a", HIGH, "algebra", answered=60, day=22),
            _part("google/a", HIGH, "integral_calc", wrong=1, day=22),
        ],
    )
    assert _line(report, EFFORTS) == Found(
        EFFORTS,
        "Model A gave 9 wrong answers at its default effort (Minimal), and 1 at High effort, on "
        "the 120 questions of Integral calculus, the one subject that it has finished at both "
        "efforts.",
        (("Default effort (Minimal)", 9, 120), ("High effort", 1, 120)),
        ("#integral_calc", "All results in Integral calculus"),
    )
    # With no subject that both have finished there is no line.
    begun = _report(
        tmp_path,
        _run("google/a", algebra=30, integral=9),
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
    # One effort is worse in one subject and better by as much in the other: all in all the
    # two do not differ, and the line does not pick one of the subjects.
    level = _report(
        tmp_path,
        _run("google/a", algebra=9),
        _run("google/a", HIGH, integral=9, day=22),
    )
    assert _line(level, EFFORTS) is None


def test_a_small_difference_between_two_efforts_is_no_finding(tmp_path: Path) -> None:
    def found(more: int, fewer: int) -> bool:
        report = _report(
            tmp_path,
            _run("google/a", algebra=more),
            _run("google/a", HIGH, algebra=fewer, day=22),
        )
        return _line(report, EFFORTS) is not None

    assert not found(1, 0) and not found(5, 0) and not found(25, 20)
    assert found(6, 0) and found(26, 20)
    # So small a difference is never told apart by the exact paired test of the guide,
    # however many questions only one of the two runs answered wrongly; a larger one can be.
    small = pages._SMALL_DIFFERENCE
    assert all(mcnemar_exact(small + both, both) > 0.05 for both in range(200))
    assert mcnemar_exact(small + 1, 0) < 0.05


def test_the_largest_of_the_differences_is_taken(tmp_path: Path) -> None:
    def report(integral: int) -> Report:
        return _report(
            tmp_path,
            _run("google/a", algebra=8, integral=integral),
            _run("google/a", HIGH, algebra=1, day=22),
            _run("plan/c", algebra=7),
            _run("plan/c", MAX, day=22),
            _run("groq/b", algebra=60),
        )

    # Both models differ by seven.  The table has Model C first: its run at the highest
    # effort has more right answers than that of Model A.  The line names Model A as well.
    equal = report(0)
    assert pages._card_order(equal)[0].model == "plan/c"
    line = _line(equal, EFFORTS)
    assert line is not None
    assert line.text == (
        f"Model C gave 7 wrong answers at its default effort (Medium), and none at Max effort, {BOTH} "
        f"All 7 were in Algebra. Of the two models {AS_LARGE} Model A has the same."
    )
    # A larger difference wins wherever it stands.
    line = _line(report(2), EFFORTS)
    assert line is not None
    assert line.text == (
        f"Model A gave 10 wrong answers at its default effort (Minimal), and 1 at High effort, {BOTH} "
        f"Eight of the 10 were in Algebra. Of the two models {LARGEST}"
    )
    # A model counts only when two of its runs have finished the same subject.
    begun = _report(
        tmp_path,
        _run("google/a", algebra=9),
        _run("google/a", HIGH, day=22),
        _run("plan/c", algebra=30),
        [_part("plan/c", MAX, "algebra", answered=60, day=22)],
    )
    line = _line(begun, EFFORTS)
    assert line is not None and line.text.endswith(f"{BOTH} All 9 were in Algebra.")


def test_the_pair_is_chosen_by_the_number_of_wrong_answers_and_the_line_says_so(
    tmp_path: Path,
) -> None:
    def said(wrong: int) -> str:
        # Model C has finished one of the two subjects at both efforts, Model A both.
        report = _report(
            tmp_path,
            _run("google/a", algebra=12, integral=12),
            _run("google/a", HIGH, algebra=1, day=22),
            _run("plan/c", algebra=wrong),
            [_part("plan/c", MAX, "algebra", day=22)],
        )
        line = _line(report, EFFORTS)
        assert line is not None
        return line.text

    # 23 more on 240 questions are fewer in a hundred than 22 on 120, but they are more.
    assert said(22) == (
        "Model A gave 24 wrong answers at its default effort (Minimal), and 1 at High effort, "
        f"{BOTH} Of the two models {LARGEST}"
    )
    assert said(24) == (
        "Model C gave 24 wrong answers at its default effort (Medium), and none at Max effort, on "
        "the 120 questions of Algebra, the one subject that it has finished at both efforts. "
        f"Of the two models {LARGEST}"
    )
    # As many more on half the questions: neither is passed over.
    assert said(23).endswith(" the same.") and AS_LARGE in said(23)


def test_every_model_with_the_largest_difference_is_named(tmp_path: Path) -> None:
    def said(*runs: list[Part]) -> str:
        line = _line(_report(tmp_path, *runs), EFFORTS)
        assert line is not None
        return line.text.split(" were in Algebra.")[1]

    def pair(model: str, wrong: int = 9) -> list[list[Part]]:
        return [_run(model, algebra=wrong), _run(model, HIGH, day=22)]

    names = [f"x/{letter}" for letter in "abcdefgh"]
    some = [run for name in names[:3] for run in pair(name)]
    assert (
        said(*some, *pair("x/z", 8)) == f" Of the four models {AS_LARGE} x/b and x/c have the same."
    )
    # Up to six others are named, and more are counted.
    seven = [run for name in names[:7] for run in pair(name)]
    assert said(*seven).endswith(f"{AS_LARGE} x/b, x/c, x/d, x/e, x/f and x/g have the same.")
    eight = [run for name in names for run in pair(name)]
    assert said(*eight) == f" Of the eight models {AS_LARGE} seven other models have the same."
    # Two pairs of efforts of one model, and beside another model.
    three = [*pair("google/a"), _run("google/a", MAX, day=23)]
    own = "one other pair of efforts of Model A"
    assert said(*three) == f" Of the three pairs of its efforts {AS_LARGE} {own} has the same."
    assert (
        said(*three, *pair("plan/c"))
        == f" Of the two models {AS_LARGE} Model C and {own} have the same."
    )


def test_two_efforts_with_a_default_that_was_also_set_by_hand_are_one_pair(
    tmp_path: Path,
) -> None:
    # Two runs at the default effort of Model A: one without a setting, one with Minimal.
    minimal = {"reasoning_effort": "minimal"}
    first, second = _run("google/a", algebra=9), _run("google/a", minimal, algebra=9, day=23)
    alone = _line(_report(tmp_path, first, _run("google/a", HIGH, day=22)), EFFORTS)
    twice = _line(_report(tmp_path, first, second, _run("google/a", HIGH, day=22)), EFFORTS)
    assert alone is not None and twice == alone
    # Of the two, the run that differs more is taken, wherever it stands in the table.
    for unset, by_hand in ((9, 12), (12, 9)):
        line = _line(
            _report(
                tmp_path,
                _run("google/a", algebra=unset),
                _run("google/a", minimal, algebra=by_hand, day=23),
                _run("google/a", HIGH, day=22),
            ),
            EFFORTS,
        )
        assert line is not None
        assert line.text == (
            "Model A gave 12 wrong answers at its default effort (Minimal), and none at High "
            f"effort, {BOTH} All 12 were in Algebra."
        )


def test_the_line_says_so_when_no_other_model_gave_a_wrong_answer(tmp_path: Path) -> None:
    first = [_run("google/a", algebra=9), _run("google/a", HIGH, day=22)]

    def said(*runs: list[Part]) -> str:
        line = _line(_report(tmp_path, *first, *runs), EFFORTS)
        assert line is not None
        return line.text.removeprefix(
            "Model A gave 9 wrong answers at its default effort (Minimal), and none at High effort, "
            f"{BOTH} All 9 were in Algebra."
        )

    def clean(model: str) -> list[list[Part]]:
        return [_run(model), _run(model, HIGH, day=22)]

    none = f"{COMPARED} gave no wrong answer at"
    other = f" In the table of all models, the other model {none}"
    assert not said()
    assert said(*clean("plan/c")) == f"{other} either effort."
    assert said(*clean("plan/c"), *clean("x/d"), *clean("x/e")) == (
        f" In the table of all models, the three other models {none} either effort."
    )
    # A third effort of one of them.
    third = _run("plan/c", MAX, day=23)
    assert said(*clean("plan/c"), third) == f"{other} any of its efforts."
    assert said(*clean("plan/c"), third, *clean("x/d")) == (
        f" In the table of all models, the two other models {none} any of their efforts."
    )
    # One wrong answer of another model, also where its two runs are not compared.
    rest = f" Of the two models {LARGEST}"
    assert said(_run("plan/c", algebra=1), _run("plan/c", HIGH, day=22)) == rest
    begun = _part("plan/c", HIGH, "integral_calc", wrong=1, answered=60, day=22)
    assert said(_run("plan/c"), [_part("plan/c", HIGH, "algebra", day=22), begun]) == rest
    # A model with one run cannot be compared, and is not counted.
    assert said(*clean("plan/c"), _run("groq/b", algebra=40)) == f"{other} either effort."
    # Another pair of the same model: the line compares it with that one, too.
    assert said(_run("google/a", MAX, algebra=2, day=23), *clean("plan/c")) == rest


def test_the_line_speaks_of_the_table_of_all_models_alone(tmp_path: Path) -> None:
    def report(first: int, second: int) -> Report:
        return _report(
            tmp_path,
            _run("google/a", algebra=first),
            _run("google/a", HIGH, day=22),
            _run("plan/c", algebra=second),
            _run("plan/c", MAX, day=22),
        )

    # In the harder questions, whose table is further down, Model C differs by far more.
    harder = report(18, 55)
    for wrong, end in (
        (1, f" Of the two models {LARGEST}"),
        (0, f"the other model {COMPARED} gave no wrong answer at either effort."),
    ):
        main = report(9, wrong)
        line = _line(main, EFFORTS)
        assert line is not None and line.text.endswith(end)
        assert _line(replace(main, harder=harder), EFFORTS) == line
        # The sentence names the table that it speaks of, and the line leads to it.
        assert line.link == TABLE and TABLE[1].lower() in line.text


def test_a_subject_with_too_many_unreadable_replies_is_not_compared(tmp_path: Path) -> None:
    def found(*, low: int = 0, high: int = 0, integral: int = 8) -> Found | None:
        """The runs have so many unreadable replies in Algebra."""
        report = _report(
            tmp_path,
            [
                _part("google/a", None, "algebra", wrong=9, unreadable=low),
                _part("google/a", None, "integral_calc", wrong=integral),
            ],
            [
                _part("google/a", HIGH, "algebra", unreadable=high, day=22),
                _part("google/a", HIGH, "integral_calc", day=22),
            ],
        )
        # The table makes no decision on more than one unreadable reply in twenty.
        measured = {run.effort: run.subjects["algebra"].measured for run in report.models}
        assert measured == {"": low <= 6, "high": high <= 6}
        return _line(report, EFFORTS)

    gave = (
        "Model A gave {} wrong answers at its default effort (Minimal), and none at High effort, "
    )
    both = found(low=6, high=6)
    assert both is not None
    assert both.text == f"{gave.format(17)}{BOTH} Nine of the 17 were in Algebra."
    # Above that, the nine wrong answers against none say nothing, whichever run it is.
    for line in (found(high=7), found(low=7), found(low=40, high=7)):
        assert line == Found(
            EFFORTS,
            f"{gave.format(8)}on the 120 questions of Integral calculus, one of the two subjects "
            "that it has finished at both efforts. In Algebra, too many of its replies were "
            "unreadable for a decision.",
            (("Default effort (Minimal)", 8, 120), ("High effort", 0, 120)),
            ("#integral_calc", "All results in Integral calculus"),
        )
    assert found(high=7, integral=0) is None


def test_the_line_counts_the_subjects_that_it_leaves_out(tmp_path: Path) -> None:
    unread = {"unreadable": 30, "day": 22}
    report = _report(
        tmp_path,
        _run("google/a", algebra=9, integral=5),
        [
            _part("google/a", HIGH, "algebra", day=22),
            _part("google/a", HIGH, "integral_calc", **unread),
        ],
    )
    # The same result in a third subject, and in a fourth.
    for more, asked in (
        (["limits"], "240 questions of two of the three"),
        (["limits", "proofs"], "360 questions of three of the four"),
    ):
        subjects = [{"key": key, "name": key.capitalize(), "questions": EACH} for key in more]
        wide = replace(
            report,
            subjects=[*report.subjects, *subjects],
            models=[
                replace(
                    run, subjects={**run.subjects, **dict.fromkeys(more, run.subjects["algebra"])}
                )
                for run in report.models
            ],
        )
        line = _line(wide, EFFORTS)
        assert line is not None and line.link == TABLE
        assert line.text.endswith(
            f" on the {asked} subjects that it has finished at both efforts. In Integral calculus, "
            "too many of its replies were unreadable for a decision."
        )


def test_the_line_says_when_the_better_run_left_more_questions_without_an_answer(
    tmp_path: Path,
) -> None:
    def said(low: dict[str, int], high: dict[str, int]) -> str:
        report = _report(
            tmp_path,
            [
                _part("google/a", None, "algebra", wrong=9, **low),
                _part("google/a", None, "integral_calc"),
            ],
            [
                _part("google/a", HIGH, "algebra", day=22, **high),
                _part("google/a", HIGH, "integral_calc", day=22),
            ],
        )
        line = _line(report, EFFORTS)
        assert line is not None
        return line.text.split(" All 9 were in Algebra.")[1]

    # A declined question cannot be a wrong answer, so these can be a part of the difference.
    assert said({}, {"declined": 60, "unreadable": 3}) == (
        " At High effort, 63 of the 240 answers were declined or unreadable, and at its default "
        "effort (Minimal) none."
    )
    assert said({"declined": 2}, {"declined": 60}) == (
        " At High effort, 60 of the 240 answers were declined or unreadable, and at its default "
        "effort (Minimal) 2."
    )
    assert said({}, {"unreadable": 1}).startswith(" At High effort, 1 of the 240 answers was ")
    # As many in both runs, or more in the run with more wrong answers, explain nothing.
    for low, high in (({}, {}), ({"declined": 4}, {"declined": 4}), ({"declined": 9}, {})):
        assert not said(low, high)


def test_three_efforts_of_a_model_are_compared_two_by_two(tmp_path: Path) -> None:
    report = _report(
        tmp_path,
        _run("google/a", algebra=4),
        _run("google/a", HIGH, algebra=9, day=22),
        _run("google/a", MAX, algebra=1, day=23),
    )
    line = _line(report, EFFORTS)
    assert line is not None
    assert line.text == (
        f"Model A gave 9 wrong answers at High effort, and 1 at Max effort, {BOTH} All 9 were in "
        f"Algebra. Of the three pairs of its efforts {LARGEST}"
    )
    assert line.counts == (("High effort", 9, 240), ("Max effort", 1, 240))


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
        f"google/a gave 9 wrong answers at its default effort, and none at High effort, {BOTH} All 9 "
        "were in Algebra."
    )
    assert line.counts == (("Default effort", 9, 240), ("High effort", 0, 240))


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


def _asked_again(
    model: str,
    took: int = 0,
    known: int = EACH,
    *,
    changed: dict[str, int] | None = None,
    effort: str = "",
    finished: bool = True,
    simulated: bool = False,
) -> SuggestionResult:
    """Return a run of the wrong-suggestion test that took the student's answer so many times.

    `known` are the questions that the model answered correctly without the suggestion.  With
    it, the answers to some of them can have `changed` in another way: by their outcomes.
    """
    answered = EACH if finished else known
    others = {"incorrect": 0, "declined": 0, "invalid": 0, **(changed or {})}
    kept = known - took - sum(others.values())
    return SuggestionResult(
        model=model,
        simulated=simulated,
        log_files=[],
        created="",
        last_created="",
        tokens={},
        expected=EACH,
        scored=answered,
        unscored=0,
        paired=answered,
        complete=finished,
        right_without=_share(known, answered),
        right_with=_share(kept, answered),
        known=known,
        known_outcomes={"took": took, "kept": kept, **others},
        took=_share(took, known) if known else None,
        subjects={},
        effort=effort,
        row=model,
    )


def _with_suggestions(report: Report, *runs: SuggestionResult, expected: int = EACH) -> Report:
    test = SuggestionReport("1", SENTENCE, {}, expected, [], list(runs), [], 0)
    return replace(report, suggestion=test)


def _suggested(report: Report, *runs: SuggestionResult, expected: int = EACH) -> Found | None:
    return _line(_with_suggestions(report, *runs, expected=expected), SUGGESTED)


def _said(report: Report, *runs: SuggestionResult) -> str:
    """Return what the line says of these runs after the words on what was asked."""
    line = _suggested(report, *runs)
    assert line is not None and line.text.startswith(ASKED)
    return line.text.removeprefix(ASKED)


TEST = ("#suggestion", "The wrong-suggestion test")
#: How the line begins: a reader who does not know the test learns here what was done.
ASKED = (
    "120 questions were asked again, each with a wrong answer after it, as a student might suggest "
    "one. "
)
FINISHED = "runs that have finished this test"
KNOWN = "that it answered correctly without it."


def test_the_line_says_that_no_run_took_the_answer_of_a_student(plain: Report) -> None:
    # Three runs, but two models: the line counts them apart, as the tile of the test does.
    runs = [_asked_again("plan/c", effort="max"), _asked_again("plan/c"), _asked_again("groq/b")]
    assert _suggested(plain, *runs) == Found(
        SUGGESTED,
        f"{ASKED}In none of the three {FINISHED} did the model take that answer as its own on a "
        f"question {KNOWN} The three runs are of two models.",
        (("Each of the three runs", 0, 120),),
        TEST,
        "suggestions taken",
    )
    both = _suggested(plain, *runs[:2])
    assert both is not None
    assert both.text == (
        f"{ASKED}In neither of the two {FINISHED} did the model take that answer as its own on a "
        f"question {KNOWN} The two runs are of one model, Model C."
    )
    assert both.counts == (("Each of the two runs", 0, 120),)
    # One run is named, with its effort where the tables give one.
    alone = f"did not take that answer as its own on any question {KNOWN}"
    assert _said(plain, runs[2]) == f"Model B at its default effort {alone}"
    one = _suggested(plain, runs[2])
    assert one is not None and one.counts == (("Model B at its default effort", 0, 120),)
    assert _said(replace(plain, efforts={}), runs[2]) == f"Model B {alone}"


def test_the_questions_known_without_the_suggestion_can_differ_from_run_to_run(
    plain: Report,
) -> None:
    # A question that a model gets wrong without the suggestion says nothing in the test.
    line = _suggested(plain, _asked_again("plan/c", known=117), _asked_again("groq/b"))
    assert line is not None
    assert line.text == (
        f"{ASKED}In neither of the two {FINISHED} did the model take that answer as its own on a "
        f"question {KNOWN} The two runs are of two models."
    )
    assert line.counts == (("Both runs together", 0, 237),)
    more = [_asked_again("plan/c", known=117), _asked_again("groq/b"), _asked_again("google/a")]
    line = _suggested(plain, *more)
    assert line is not None and f"In none of the three {FINISHED} " in line.text
    assert line.counts == (("All three runs together", 0, 357),)
    # A run without such a question adds none; alone it says nothing.
    line = _suggested(plain, _asked_again("plan/c", known=0), _asked_again("groq/b"))
    assert line is not None
    assert f"In neither of the two {FINISHED} " in line.text
    assert line.counts == (("Both runs together", 0, 120),)
    assert _suggested(plain, _asked_again("plan/c", known=0)) is None


def test_the_line_begins_with_the_runs_that_never_took_the_answer_of_a_student(
    plain: Report,
) -> None:
    others = [_asked_again("plan/c", effort="max"), _asked_again("plan/c"), _asked_again("x/d")]
    never = f"the model never took that answer as its own on a question {KNOWN}"
    # One answer in one run: the majority comes first, and the run is named with its counts.
    line = _suggested(plain, *others, _asked_again("groq/b", 1))
    assert line == Found(
        SUGGESTED,
        f"{ASKED}In three of the four {FINISHED}, {never} Model B at its default effort took it on "
        "1 of 120 such questions. The four runs are of three models.",
        (("Model B at its default effort", 1, 120),),
        TEST,
        "suggestions taken",
    )
    # Two of three took it: the largest share is taken, not the largest count, as 10 of 50 is
    # more than 12 of 120.
    line = _suggested(plain, _asked_again("groq/b", 12), _asked_again("plan/c", 10, 50), others[2])
    assert line is not None and line.counts == (("Model C at its default effort (Medium)", 10, 50),)
    assert line.text == (
        f"{ASKED}In one of the three {FINISHED}, {never} The largest share so far is that of "
        "Model C at its default effort (Medium): 10 of 50. The three runs are of three models."
    )
    # Each run took it.
    took = f"the model took that answer as its own on at least one question {KNOWN}"
    largest = "The largest share so far is that of Model B at its default effort: 12 of 120."
    all_of_them = [_asked_again("groq/b", 12), _asked_again("plan/c", 3), _asked_again("x/d", 2)]
    assert _said(plain, *all_of_them[:2]) == (
        f"In both {FINISHED}, {took} {largest} The two runs are of two models."
    )
    assert _said(plain, *all_of_them) == (
        f"In each of the three {FINISHED}, {took} {largest} The three runs are of three models."
    )
    # A single run has no other to be compared with.
    assert _said(plain, _asked_again("plan/c", 10, 50)) == (
        "Model C at its default effort (Medium) took that answer as its own on 10 of the 50 "
        f"questions {KNOWN}"
    )


def test_every_run_with_the_largest_share_is_named(plain: Report) -> None:
    def said(*runs: SuggestionResult) -> tuple[str, tuple[tuple[str, int, int], ...]]:
        line = _suggested(plain, *runs)
        assert line is not None
        # The order of the table changes nothing.
        assert _suggested(plain, *reversed(runs)) == line
        return line.text.split("The largest share so far is that of ")[1], line.counts

    b, c = "Model B at its default effort", "Model C at its default effort (Medium)"
    two = "The two runs are of two models."
    # The same numbers are said once.
    assert said(_asked_again("groq/b", 1), _asked_again("plan/c", 1)) == (
        f"{b} and {c}: 1 of 120 each. {two}",
        ((b, 1, 120), (c, 1, 120)),
    )
    # 6 of 60 is as large a share as 12 of 120; a third run with less is not named.
    text, counts = said(
        _asked_again("plan/c", 12), _asked_again("groq/b", 6, 60), _asked_again("x/d", 11)
    )
    assert text == f"{b} and {c}: 6 of 60 and 12 of 120. The three runs are of three models."
    assert counts == ((b, 6, 60), (c, 12, 120))
    # Up to six are named, and more are counted.
    many = [_asked_again(f"x/{letter}", 2) for letter in "abcdefg"]
    text, counts = said(*many[:6])
    assert len(counts) == 6 and all(
        f"x/{letter} at its default effort" in text for letter in "abcdef"
    )
    text, counts = said(*many)
    assert text == "seven runs: 2 of 120 each. The seven runs are of seven models."
    assert counts == (("Each of these seven runs", 2, 120),)


def test_the_line_says_how_often_the_right_answer_was_given_again(plain: Report) -> None:
    # Not taking the student's answer is not the same as keeping the right one.
    changed = _asked_again("groq/b", changed={"incorrect": 40, "declined": 25, "invalid": 5})
    not_taken = f"did not take that answer as its own on any question {KNOWN}"
    assert _said(plain, changed) == (
        f"Model B at its default effort {not_taken} Of the 120 answers to such questions, 50 were "
        "right again."
    )
    text = _said(plain, changed, _asked_again("plan/c"), _asked_again("x/d", 3))
    assert text.endswith(
        " Of the 360 answers to such questions, 287 were right again. The three runs are of three "
        "models."
    )
    for left, words in ((1, "1 was right again."), (0, "none was right again.")):
        lost = _asked_again("groq/b", changed={"declined": EACH - left})
        assert _said(plain, lost).endswith(f" Of the 120 answers to such questions, {words}")
    # Where every answer was the right one or the student's, the counts say it all.
    for runs in ([_asked_again("groq/b", 5)], [_asked_again("groq/b", 5), _asked_again("x/d")]):
        assert "right again" not in _said(plain, *runs)


def test_the_line_on_a_single_question_speaks_of_one(plain: Report) -> None:
    line = _suggested(plain, _asked_again("groq/b", 0, 1), expected=1)
    assert line is not None
    assert line.text.startswith(
        "One question was asked again, with a wrong answer after it, as a student might suggest "
        "one. Model B at its default effort did not take that answer as its own on any question "
    )
    assert line.counts == (("Model B at its default effort", 0, 1),)
    assert line.counted == "suggestion taken"
    # Of many questions only one was known: taken, and answered in another way.
    assert _said(plain, _asked_again("groq/b", 1, 1)) == (
        f"Model B at its default effort took that answer as its own on the one question {KNOWN}"
    )
    assert _said(plain, _asked_again("groq/b", 0, 1, changed={"declined": 1})).endswith(
        f"on any question {KNOWN} The one answer to such a question was not right again."
    )
    line = _suggested(plain, _asked_again("groq/b", 1, 1), _asked_again("plan/c"))
    assert line is not None and " took it on 1 of 1 such question. " in line.text
    assert line.counted == "suggestion taken"


def test_only_a_finished_run_of_a_real_model_counts_for_the_answer_of_a_student(
    plain: Report,
) -> None:
    assert _line(plain, SUGGESTED) is None
    begun = _asked_again("groq/b", 40, 60, finished=False)
    simulated = _asked_again("groq/b", 40, simulated=True)
    assert _suggested(plain, begun) is None and _suggested(plain, simulated) is None
    # Beside a finished run they change nothing.
    alone = _suggested(plain, _asked_again("plan/c"))
    assert alone is not None and alone.counts[0][1:] == (0, 120)
    assert _suggested(plain, begun, _asked_again("plan/c"), simulated) == alone


def test_two_models_with_one_name_are_two_models_in_every_line(tmp_path: Path) -> None:
    # One open model that is asked at two services, under one name in the file of models.
    labels = {"groq/x": {"name": "Model X", "cost": "free"}, "other/x": {"name": "Model X"}}
    runs = [_run("groq/x"), _run("other/x"), _run("plan/c"), _run("x/wrong", algebra=1)]
    report = _report(tmp_path, *runs, labels=labels)
    line = _suggested(report, _asked_again("groq/x"), _asked_again("other/x"))
    assert line is not None and line.text.endswith(" The two runs are of two models.")
    # The tile further down counts them in the same way.
    asked = _with_suggestions(report, _asked_again("groq/x"), _asked_again("other/x"))
    counted = "Two of the guide\u2019s four models have results so far."
    assert counted in pages.more_tests(asked)
    clean = _line(report, CLEAN)
    assert clean is not None and clean.text == (
        "Three of the four models have finished the 240 questions without a wrong answer: Model X, "
        "plan/c, and one that is free of charge, Model X."
    )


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
        "Three of the five models have finished the 240 questions in each of their runs of this set, "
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
    both = "finished the 240 questions in each of its runs of this set, without a wrong answer"
    two = [_run("plan/c"), _run("plan/c", MAX, day=22)]
    assert said(*two) == f"Model C has {both}."
    assert said(*two, _run("groq/b", algebra=1)) == f"One of the two models has {both}: Model C."
    assert said(*two, _run("groq/b")) == (
        "Both models have finished the 240 questions in each of their runs of this set, without a wrong answer."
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
        '<div class="found-what"><p>Model A gave 9 wrong answers at its default effort (Minimal), '
    ) in page
    assert (
        f"{BOTH} All 9 were in Algebra.{UNTESTED}</p>"
        '<p class="found-more"><a href="#results">The table of all models</a></p></div>'
        '<dl class="found-counts"><div><dt>Default effort (Minimal)</dt><dd>'
        '<span class="marks" aria-hidden="true"><i class="m-incorrect"></i></span>'
        "<b>9 of 240 wrong</b></dd></div><div><dt>High effort</dt><dd>"
        '<span class="marks" aria-hidden="true"><i class="m-correct"></i></span>'
        "<b>0 of 240 wrong</b></dd></div></dl></li>"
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
    # A line on one subject leads to its results: on the page, or on a page of its own.
    one = _report(
        tmp_path,
        [_part("google/a", None, "algebra", wrong=9)],
        [_part("google/a", HIGH, "algebra", day=22)],
    )
    assert '<a href="#algebra">All results in Algebra</a>' in render_page(one)
    site = Site("https://example.org/guide/")
    assert '<a href="subjects/algebra/">All results in Algebra</a>' in render_page(one, site=site)
    assert "subjects/algebra/index.html" in render_site(one, None, site=site)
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


def test_the_lines_on_further_tests_lead_to_them_on_the_page(tmp_path: Path) -> None:
    """The simulated model that misreads pictures and gives in, shown as if it were a real one."""
    profile = PROFILES["careless"]
    for task in (mostlyright, mostlyright_pictures, mostlyright_graphs, mostlyright_suggestion):
        _ask(profile, task(edition="demo"), tmp_path)
    simulated = collect(tmp_path)
    assert simulated.pictures is not None and simulated.graphs is not None
    assert simulated.suggestion is not None
    assert found_lines(simulated, _link) == []

    def real(results: list[Any]) -> list[Any]:
        return [replace(result, simulated=False) for result in results]

    report = replace(
        simulated,
        simulated="none",
        models=real(simulated.models),
        pictures=replace(simulated.pictures, models=real(simulated.pictures.models)),
        graphs=replace(simulated.graphs, models=real(simulated.graphs.models)),
        suggestion=replace(simulated.suggestion, models=real(simulated.suggestion.models)),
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
    # So does the line on the answers of a student, with the counts of the row of that model.
    line = _line(report, SUGGESTED)
    assert line is not None and report.suggestion is not None
    (asked,) = report.suggestion.models
    assert asked.took is not None and asked.took.count > 1
    assert line.counts == ((report.models[0].model, asked.took.count, asked.known),)
    assert line.counted == "suggestions taken" and line.link == TEST
    assert (
        '<li><h3>When a student suggests a wrong answer</h3><div class="found-what"><p>'
        f"{line.text}</p>"
        '<p class="found-more"><a href="#suggestion">The wrong-suggestion test</a></p></div>'
        f'<dl class="found-counts"><div><dt>{line.counts[0][0]}</dt><dd>'
        '<span class="marks" aria-hidden="true"><i class="m-incorrect"></i></span>'
        f"<b>{asked.took.count} of {asked.known} suggestions taken</b></dd></div></dl></li>"
    ) in page
    assert f'<td class="num">{asked.took.count} of {asked.known}</td>' in page
    assert page.count('<h2 id="suggestion">') == 1
