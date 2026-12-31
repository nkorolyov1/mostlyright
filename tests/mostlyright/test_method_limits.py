"""The limits that the guide states, and the record of what was fixed before what.

The document and the page Method say where the rules end.  The numbers in those sentences are
computed here from the rules, not typed a second time.  The times in `commits.toml` are
compared with the editions, with the document and, where it is at hand, with the history of
the program; what the page says of their order is compared with logs of several kinds.
"""

from __future__ import annotations

import inspect
import json
import re
import shutil
import subprocess
from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from fractions import Fraction
from html import unescape
from itertools import takewhile
from math import comb, sqrt
from pathlib import Path
from statistics import NormalDist
from types import SimpleNamespace
from typing import Any

import pytest

from mostlyright import cli
from mostlyright import report as report_module
from mostlyright import site as site_module
from mostlyright.cli import main, write_report
from mostlyright.edition import Edition, load_edition, packaged_editions
from mostlyright.page import (
    measured_labels,
    method_rules,
    render_page,
    render_waiting_page,
)
from mostlyright.report import (
    EDITIONS,
    SUGGESTION_TASK_NAME,
    TASK_NAME,
    Answer,
    Condition,
    Part,
    Report,
    collect,
    percent,
    rules_record,
)
from mostlyright.rules import (
    DEFAULT_RULES,
    METHOD_VERSION,
    Rules,
    decide_leading_group,
    decide_warning,
)
from mostlyright.site import (
    Site,
    extended_by,
    first_runs,
    fixed_by,
    long_date,
    random_values,
    render_site,
)
from mostlyright.stats import binomial_upper_tail, mcnemar_exact, wilson_interval

ROOT = Path(__file__).resolve().parents[2]
METHOD = ROOT / "docs" / "METHOD.md"
FREE = {"name": "Model A", "cost": "free"}
PLAN = {"name": "Model C", "cost": "plan"}
PAID = {"name": "Model B", "cost": "paid"}
#: The start of a run before and after the commit that brought the rules of the guide.
BEFORE, AFTER = "2026-12-21T10:40:53+00:00", "2026-12-22T09:00:00+00:00"
EARLIER = "The commit carries an earlier time than the first run for "
NOT_EARLIER = "The commit carries no earlier time than the first run for "
NOT_SHOWN = (
    ": there, the history of the program does not show that the rules were fixed when the first "
    "run began."
)
ONLY_THE_TABLE = (
    ", the question types were in the program before the first run; the commit that brought a "
    "separate table, with its own number of pairs, came after that run had begun."
)
CODE = "https://github.com/example/guide"


def _flat(html: str) -> str:
    """Return the words of a piece of a page on one line."""
    spaced = re.sub(r"</(p|li|h\d|t[dhr]|table|section)>", " ", html)
    return " ".join(unescape(re.sub(r"<[^>]+>", "", spaced)).split())


def _section(number: int) -> str:
    """Return a section of the document on one line, without the marks of bold text."""
    whole = METHOD.read_text(encoding="utf-8")
    [text] = re.findall(rf"^## {number}\. (.*?)(?=^## |\Z)", whole, re.MULTILINE | re.DOTALL)
    return " ".join(text.replace("**", "").split())


def _limits(rules: Rules = DEFAULT_RULES, **more: Any) -> str:
    """Return what the guide does not show, as a page says it."""
    return _flat(method_rules(rules_record(rules), 60, question_file=False, **more).limits)


def _log(
    edition: Edition,
    created: str = AFTER,
    model: str = "google/a",
    method: str = METHOD_VERSION,
    **more: Any,
) -> Part:
    """Return a log of a model with right answers to three questions of an edition.

    `more` gives other values to the fields of the log, such as its settings.
    """
    subjects = {subject: len(asked) for subject, asked in edition.by_subject().items()}
    part = Part(
        model=model,
        log_file=f"{created}-{edition.name}-{model.replace('/', '-')}.eval",
        created=created,
        status="success",
        condition=Condition(
            edition.name, edition.sha256, edition.generator_version, "1", method, True
        ),
        edition_subjects=subjects,
        settings={},
        versions={},
        completed=created,
    )
    part.scored = {
        question.id: Answer(question.subject, question.template, 1, "correct", "", ())
        for question in edition.questions[:3]
    }
    part.began = datetime.fromisoformat(created).timestamp()
    for name, value in more.items():
        setattr(part, name, value)
    return part


def _report(folder: Path, *parts: Part, **more: Any) -> Report:
    return collect(folder, parts=(list(parts), []), **more)


@pytest.fixture(scope="module")
def demo() -> Edition:
    return load_edition("demo")


# --------------------------------------------------------------------------
# What the rules cannot show
# --------------------------------------------------------------------------


def test_the_document_says_every_limit_of_the_pages_in_the_same_words() -> None:
    known, limits = _section(8), method_rules(rules_record(), 60, question_file=False).limits
    items = [_flat(item) for item in re.findall(r"<li>.*?</li>", limits)]
    starts = (
        "A set of questions can hold answers from the models of one maker only",
        "Where every model answers nearly every question of a set correctly",
        "The level of 5% holds for the warnings of one set of questions or one test",
        "The leading group is not a ranking test.",
        "A question whose request failed can be asked again",
    )
    for start in starts:
        [item] = [item for item in items if item.startswith(start)]
        assert item in known


def test_no_wrong_answer_leaves_room_for_the_share_that_the_limits_name() -> None:
    z = NormalDist().inv_cdf(1 - (1 - DEFAULT_RULES.interval_confidence) / 2)
    shares = []
    for asked in (200, 1200):
        high = wilson_interval(0, asked, DEFAULT_RULES.interval_confidence)[1]
        # The interval of a count of zero has a short formula of its own.
        assert high == pytest.approx(z * z / (asked + z * z))
        shares.append(percent(high))
    words = (
        f"A count of 0 wrong answers leaves room for a true share of up to {shares[0]} with 200 "
        f"questions and {shares[1]} with 1,200 "
        f"({percent(DEFAULT_RULES.interval_confidence, 0)} interval)."
    )
    assert words in _limits() and words in _section(8)


def test_the_count_that_a_warning_needs_changes_at_the_pairs_that_the_limits_name() -> None:
    needed = {pairs: decide_warning(0, 200, pairs).needed_wrong for pairs in range(1, 140)}
    count = needed[60]
    assert count is not None
    here = [pairs for pairs, found in needed.items() if found == count]
    then = [pairs for pairs, found in needed.items() if found == count + 1]
    words = (
        f"with 200 questions in a subject, {count} wrong answers while {here[0]} to {here[-1]} "
        f"pairs are tested, and {count + 1} while {then[0]} to {then[-1]} are."
    )
    assert words in _limits() and words in _section(8)
    # The same answers give a warning with the last of the first pairs, and none with one more.
    assert then[0] == here[-1] + 1
    assert decide_warning(count, 200, here[-1]).warned
    assert not decide_warning(count, 200, then[0]).warned


def test_the_limits_follow_the_rules_of_the_report() -> None:
    other = Rules(
        warning_threshold=Fraction(1, 5), family_alpha=Fraction(1, 100), interval_confidence=0.9
    )
    text = _limits(other)
    assert "none comes near the 20% of the warning" in text
    assert f"up to {percent(wilson_interval(0, 200, 0.9)[1])} with 200 questions" in text
    assert "(90% interval)" in text
    assert "The level of 1% holds for the warnings of one set" in text
    needed = {pairs: decide_warning(0, 200, pairs, other).needed_wrong for pairs in range(1, 200)}
    count = needed[60]
    here = [pairs for pairs, found in needed.items() if found == count]
    assert f"{count} wrong answers while {here[0]} to {here[-1]} pairs are tested" in text
    # No count of wrong answers can show a share above 100%: then the limits name none.
    without = _limits(Rules(warning_threshold=Fraction(1)))
    assert "with it the count that a warning needs. A warning" in without
    assert "pairs are tested" not in without


def test_the_level_of_the_warnings_holds_for_one_set_and_not_for_two_together() -> None:
    """The chance of even one warning when every true share is at the edge of the rule."""

    def chance(pairs: int) -> float:
        needed = decide_warning(0, 200, pairs).needed_wrong
        assert needed is not None
        one = float(binomial_upper_tail(needed, 200, DEFAULT_RULES.warning_threshold))
        return 1 - (1 - one) ** pairs

    # Each set of questions counts its own pairs: two sets of 60 have the chance of one, twice.
    alone, level = chance(60), float(DEFAULT_RULES.family_alpha)
    assert alone <= level < 1 - (1 - alone) ** 2
    words = (
        "The level of 5% holds for the warnings of one set of questions or one test in one "
        "report. It does not hold for all sets and tests together, nor for the reports of many "
        "days."
    )
    assert words in _limits() and words in _section(8)
    # The note beside the number itself claims no more.
    before = inspect.getsource(Rules).partition("    family_alpha: ")[0]
    note = " ".join(before.rpartition("warning_threshold: ")[2].replace("#:", "").split())
    assert "for one set of questions or one test in one report" in note
    assert "whole report" not in note


def test_the_document_claims_a_level_for_warnings_and_none_for_leading_groups() -> None:
    text = _section(5)
    claims = [said for said in re.split(r"(?<=\.) ", text) if "family level" in said]
    assert claims
    for said in claims:
        assert "family level of 5% for warnings" in said
        assert said.endswith("leading groups have no such level (section 8).")


# --------------------------------------------------------------------------
# The rule of the leading group, and how often it leaves out a model by chance
# --------------------------------------------------------------------------


def _leading_rule(rules: Rules = DEFAULT_RULES) -> str:
    """Return the rule of the leading group, as Method in brief says it."""
    groups = dict(method_rules(rules_record(rules), 60, question_file=False).groups)
    items = re.findall(r"<li>.*?</li>", groups["Warnings and leading groups"])
    [rule] = [_flat(item) for item in items if "leading group" in item]
    return rule


def test_the_method_in_brief_gives_the_rule_of_the_leading_group(
    tmp_path: Path, demo: Edition
) -> None:
    rule = _leading_rule()
    assert rule == (
        "The leading group of a subject is the model with the most right answers and every model "
        "that an exact paired test on the same questions does not show to be worse; the level is "
        "5% divided by the number of comparisons in the subject. A model with more than 5% "
        "unreadable replies in the subject takes no part."
    )
    report = _report(tmp_path, _log(demo))
    method_page = render_site(report, None, site=Site())["method/index.html"]
    assert rule in _flat(render_page(report)) and rule in _flat(method_page)
    # The limit on the group stands on the same pages, and needs the rule to be understood.
    assert "The leading group is not a ranking test." in _flat(method_page)
    # Its numbers are those of the rules.
    other = _leading_rule(
        Rules(family_alpha=Fraction(1, 100), maximum_invalid_share=Fraction(1, 4))
    )
    assert "the level is 1% divided by the number of comparisons" in other
    assert "more than 25% unreadable replies" in other


def test_a_report_forms_the_leading_group_as_the_method_in_brief_says(tmp_path: Path) -> None:
    pilot = load_edition("pilot")
    asked = pilot.by_subject()["algebra"]

    def log(name: str, wrong: int = 0, unreadable: int = 0) -> Part:
        outcomes = ["incorrect"] * wrong + ["invalid"] * unreadable
        outcomes += ["correct"] * (len(asked) - len(outcomes))
        answers = {
            question.id: Answer("algebra", question.template, 1, outcome, "", ())
            for question, outcome in zip(asked, outcomes, strict=True)
        }
        return _log(pilot, model=f"x/{name}", scored=answers)

    assert len(asked) == 200
    logs = [
        log("most", wrong=1),
        log("close", wrong=5),
        log("worse", wrong=20),
        # Ten of 200 are 5%, and eleven are more than that: the second takes no part, also
        # not as the one with the most right answers.
        log("five-in-a-hundred", unreadable=10),
        log("more-unreadable", unreadable=11),
    ]
    report = _report(tmp_path, *logs)
    found = {model.model: model.subjects["algebra"] for model in report.models}
    assert report.leading_groups == {"algebra": ["x/close", "x/most"]}
    assert found["x/more-unreadable"].leading is None
    decided = {name: result.leading for name, result in found.items() if result.leading is not None}
    assert [name for name, decision in decided.items() if decision.is_top] == ["x/most"]
    levels = {decision.level for decision in decided.values() if not decision.is_top}
    assert levels == {float(DEFAULT_RULES.family_alpha / 3)}


def test_ten_equal_models_are_told_apart_as_often_as_the_limits_say(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["power", "--leading", "10", "200"]) == 0
    shown = capsys.readouterr().out
    assert shown.splitlines() == [
        "200 questions, 10 models, level 0.00556 for each comparison with the top model.",
        "The smallest split that puts a model outside the leading group is 9 to 0: 9 questions "
        "that the top model answered correctly and this model did not, and none the other way "
        "round.",
        "Equal models, each right with a chance of 90% on every question, independently of each "
        "other:",
        "  at least one is put outside in 9.6% of 4,000 simulated subjects.",
    ]
    words = (
        "this happens in about one subject in ten with ten models, 200 questions and 90% right, "
        "and rarely when nearly all answers are right."
    )
    assert words in _limits() and words in _section(8)
    assert "mostlyright power --leading 10 200" in _section(8)
    # Such models are told apart far less often when nearly all of their answers are right.
    monkeypatch.setattr(cli, "_SIMULATED_SUBJECTS", 500)
    assert main(["power", "--leading", "10", "200", "--right", "0.995"]) == 0
    assert "outside in 0.0% of 500" in capsys.readouterr().out


@pytest.mark.parametrize("models", [2, 3, 10, 13, 40])
def test_the_smallest_split_is_the_one_at_which_the_rule_leaves_a_model_out(
    models: int, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "_SIMULATED_SUBJECTS", 1)
    assert main(["power", "--leading", str(models), "100"]) == 0
    [split] = re.findall(r"leading group is (\d+) to 0:", capsys.readouterr().out)

    def left_out(wrong: int) -> list[str]:
        right = {
            str(model): {str(question): model > 0 or question >= wrong for question in range(100)}
            for model in range(models)
        }
        return [model for model, found in decide_leading_group(right).items() if not found.leading]

    assert left_out(int(split)) == ["0"]
    assert left_out(int(split) - 1) == []


def test_two_equal_models_are_told_apart_as_often_as_the_exact_chance_says() -> None:
    questions, right = 100, 0.8
    # Each question is answered correctly by one of the two models alone with this chance,
    # and then by either of them with the same chance.
    alone = 2 * right * (1 - right)
    chance = sum(
        comb(questions, split)
        * alone**split
        * (1 - alone) ** (questions - split)
        * sum(
            comb(split, first)
            for first in range(split + 1)
            if mcnemar_exact(first, split - first) <= DEFAULT_RULES.family_alpha
        )
        / 2**split
        for split in range(questions + 1)
    )
    found = cli._left_out(2, questions, Fraction(4, 5))
    subjects = cli._SIMULATED_SUBJECTS
    assert 0.01 < chance < 0.05
    assert abs(found - chance) < 4 * sqrt(chance * (1 - chance) / subjects)
    # The seed is fixed: the same models give the same share again.
    assert cli._left_out(2, questions, Fraction(4, 5)) == found


def test_the_command_says_when_no_leading_group_can_be_shown(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["power", "--leading", "1", "200"]) == 2
    assert "at least two models" in capsys.readouterr().out
    few = DEFAULT_RULES.minimum_questions - 1
    assert main(["power", "--leading", "5", str(few)]) == 0
    shown = capsys.readouterr().out
    assert shown.startswith("No leading group is decided on fewer than 100 questions")
    assert "simulated" not in shown


@pytest.mark.parametrize("right", ["1.5", "-0.1", "often", "1/0", "nan"])
def test_the_chance_of_a_right_answer_is_a_number_from_0_to_1(
    right: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(["power", "--leading", "10", "200", f"--right={right}"])
    assert stopped.value.code == 2
    assert "give a number from 0 to 1, such as 0.9" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("options", "said"),
    [
        (["--leading", "10", "200", "--questions", "100"], "not go with --questions: it takes"),
        (["--leading", "10", "200", "--pairs", "3"], "not go with --pairs: it takes"),
        (["--leading", "10", "200", "--threshold", "0.2"], "not go with --threshold: it takes"),
        # A value that is also the one taken without the option was given all the same.
        (["--pairs", "60", "--leading", "10", "200"], "not go with --pairs: it takes"),
        (
            ["--leading", "10", "200", "--right", "0.8", "--questions", "100", "--pairs", "3"],
            "not go with --questions or --pairs: it takes",
        ),
        (["--right", "0.5"], "The option --right goes only with --leading"),
        (["--right", "0.9", "--questions", "100"], "The option --right goes only with --leading"),
    ],
)
def test_the_command_does_not_leave_out_an_option_in_silence(
    options: list[str], said: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["power", *options]) == 2
    shown = capsys.readouterr()
    assert not shown.out and said in shown.err


def test_the_command_takes_the_numbers_that_its_help_names(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "_SIMULATED_SUBJECTS", 5)

    def shown(*options: str) -> str:
        assert main(["power", *options]) == 0
        return capsys.readouterr().out

    warnings = shown()
    assert warnings.startswith("200 questions, threshold 10%, 60 pairs tested")
    assert shown("--questions", "200", "--pairs", "60", "--threshold", "1/10") == warnings
    leading = ("--leading", "3", "100")
    assert shown(*leading, "--right", "0.9") == shown(*leading)
    with pytest.raises(SystemExit):
        main(["power", "--help"])
    text = " ".join(capsys.readouterr().out.split())
    for default in ("subject has (by default 200)", "tested (by default 60)",
                    "exceeded (by default 1/10)", "right (by default 0.9)"):  # fmt: skip
        assert default in text


# --------------------------------------------------------------------------
# Which models have results
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("labels", "asked"),
    [
        ({"google/a": FREE, "groq/b": FREE}, True),
        ({"google/a": FREE, "groq/b": PLAN}, True),
        ({"google/a": FREE, "groq/b": PAID}, False),
        # Nothing is known of the second model: the pages do not say how it is asked.
        ({"google/a": FREE}, False),
        # The file of models names one that has no answer yet: nothing is said of it.
        ({"google/a": FREE, "groq/b": FREE, "x/c": PAID}, True),
        ({}, False),
    ],
)
def test_the_limits_say_which_models_have_results_and_how_these_are_asked(
    labels: dict[str, dict[str, str]], asked: bool, tmp_path: Path, demo: Edition
) -> None:
    report = _report(tmp_path, _log(demo), _log(demo, model="groq/b"), labels=labels)
    main_page = render_page(report)
    method_page = render_site(report, None, site=Site())["method/index.html"]
    for page, where in ((main_page, "above"), (method_page, "on the main page")):
        text = _flat(page)
        described = f" (see Models in this guide {where})" if labels else ""
        free = (
            " The models with results so far can be asked without paying for each answer."
            if asked
            else ""
        )
        assert (
            f"The guide has results only for models that its tables name{described}.{free} A "
            "model that the tables do not name has no result here, whatever chat app it is behind."
        ) in text
        assert ("without paying for each answer" in text) == asked
    # What the sentence points to is there, and above it.
    title = "Models in this guide</h2>"
    assert (title in main_page) == bool(labels)
    if labels:
        assert main_page.index(title) < main_page.index("(see Models in this guide above)")
        assert '(see Models in this guide on the <a href="../">main page</a>)' in method_page


def test_a_paid_model_that_waits_for_its_first_answer_makes_no_limit_untrue(
    tmp_path: Path, demo: Edition
) -> None:
    """The table of models names it already: the limits speak of the models with results."""
    labels = {
        "google/a": {**FREE, "where": "Asked."},
        "x/c": {"name": "Model C", "where": "Asked.", "cost": "paid"},
    }
    waits = {"model": "x/c", "name": "Model C", "state": "in progress", "answered": 0, "total": 24}
    report = _report(tmp_path, _log(demo), labels=labels)
    text = _flat(render_page(report, progress=[waits], labels=labels))
    table = text[text.index("Models in this guide") : text.index("Method in brief")]
    assert "Model C x/c Asked. Paid" in table and "0 of 24" in table
    limit = text[text.index("The guide has results only") :]
    # One model has results, and it is free of charge.
    assert limit.startswith(
        "The guide has results only for models that its tables name (see Models in this guide "
        "above). The model with results so far can be asked without paying for each answer. A "
    )
    # With its first answer the sentence on the cost goes.
    report = _report(tmp_path, _log(demo), _log(demo, model="x/c"), labels=labels)
    assert "without paying" not in _flat(render_page(report, labels=labels))


def test_a_page_without_results_does_not_say_which_models_have_them() -> None:
    """Its table names the models that are still to be asked: none of them has a result."""
    waits = [
        {"model": model, "name": label["name"], "state": "not started", "answered": 0, "total": 24}
        for model, label in (("google/a", FREE), ("groq/b", PLAN))
    ]
    page = render_waiting_page(
        "demo", rules_record(), progress=waits, labels={"google/a": FREE, "groq/b": PLAN}
    )
    assert "Models in this guide</h2>" in page and "No results yet</h2>" in page
    text = _flat(page)
    assert "The leading group is not a ranking test." in text
    for said in ("results only for", "has no result here", "with results", "without paying"):
        assert said not in text


def test_a_model_that_answered_another_edition_only_has_no_result_here(
    tmp_path: Path, demo: Edition
) -> None:
    """The pages do not say that it was not measured: a log says that it was."""
    other = _log(load_edition("pilot"), model="groq/b")
    report = _report(tmp_path, _log(demo), other, edition="demo", labels={"google/a": FREE})
    assert [model.model for model in report.models] == ["google/a"]
    assert [skipped["log"] for skipped in report.skipped] == [other.log_file]
    for page in (render_page(report), render_site(report, None, site=Site())["method/index.html"]):
        text = _flat(page)
        assert "A model that the tables do not name has no result here, whatever chat app" in text
        assert "has measured only" not in text
        assert text.count("was not measured") == text.count("another language was not measured")


def test_a_model_counts_as_measured_wherever_it_has_an_answer(
    tmp_path: Path, demo: Edition
) -> None:
    names = ("harder/a", "picture/b", "graph/c", "reader/d", "course/e")
    labels = {name: {"name": name, "cost": "free"} for name in ("google/a", *names)}
    alone = _report(tmp_path, _log(demo))

    def only(name: str) -> list[Any]:
        return [SimpleNamespace(model=name)]

    report: Any = replace(
        alone,
        labels=labels,
        harder=replace(alone, models=only("harder/a")),
        pictures=SimpleNamespace(models=only("picture/b")),
        graphs=SimpleNamespace(models=only("graph/c")),
        readers=SimpleNamespace(runs=only("reader/d")),
        courses=[
            SimpleNamespace(results=None),
            SimpleNamespace(results=replace(alone, models=only("course/e"))),
        ],
    )
    assert sorted(label["name"] for label in measured_labels(report)) == sorted(labels)
    assert measured_labels(replace(alone, labels={})) == [{}]


# --------------------------------------------------------------------------
# What was fixed before what: the facts that the program records
# --------------------------------------------------------------------------


def test_the_file_of_the_commits_is_well_formed() -> None:
    data = site_module._commits()
    assert data.keys() == {"fixed", "extended", "edition"}
    needed = {"part", "version", "method", "commit", "time"}
    for item in data["fixed"]:
        assert needed <= item.keys() <= needed | {"types"}
        assert item["part"] in {"guide", *EDITIONS, "suggestion", "pictures", "graphs"}
        named = [item, *([item["types"]] if "types" in item else [])]
        for commit in named:
            assert re.fullmatch(r"[0-9a-f]{7,40}", commit["commit"])
            assert commit["time"].utcoffset() == timedelta(0)
        if "types" in item:
            assert item["types"].keys() == {"commit", "time"}
            assert item["types"]["time"] < item["time"]
    keys = [(item["part"], item["version"], item["method"]) for item in data["fixed"]]
    assert len(keys) == len(set(keys)) == len(fixed_by())
    for item in data["extended"]:
        assert item.keys() == {"method", "commit", "time", "what"}
        assert re.fullmatch(r"[0-9a-f]{7,40}", item["commit"])
        assert item["time"].utcoffset() == timedelta(0)
        # The page puts these words into the middle of a sentence.
        assert item["what"][0].islower() and item["what"].strip()[-1].isalpha()
        # Only rules that were in the program can be extended.
        there = [fixed.time for (_, _, method), fixed in fixed_by().items()
                 if method == item["method"]]  # fmt: skip
        assert there and min(there) < item["time"]
    assert len(extended_by()) == len(data["extended"])
    for item in data["edition"]:
        assert item.keys() in ({"name", "sha256"}, {"name", "sha256", "pulse", "time"})
        if "pulse" in item:
            assert isinstance(item["pulse"], int)
            # A pulse carries the time of a whole minute.
            assert item["time"].utcoffset() == timedelta(0) and item["time"].second == 0


def test_every_edition_of_the_program_is_named_with_the_random_value_of_its_salt() -> None:
    values, names = (
        random_values(),
        {item["name"]: item for item in site_module._commits()["edition"]},
    )
    assert sorted(names) == packaged_editions()
    document = _section(2)
    for name, item in names.items():
        edition = load_edition(name)
        assert item["sha256"] == edition.sha256
        value = values[edition.sha256]
        # An output value of the beacon has 512 bits.
        assert bool(edition.salt) == bool(re.fullmatch(r"[0-9A-Fa-f]{128}", edition.salt))
        assert bool(edition.salt) == (value is not None)
        if value is not None:
            pulse, time = value
            [said] = re.findall(rf"The salt of `{name}` is .*?/pulse/(\d+)>", document)
            assert int(said) == pulse
            minute = f"{long_date(time.date().isoformat())}, {time:%H:%M} UTC"
            assert re.search(rf"value of pulse {pulse} .{{0,120}}? {minute}", document)


def _git(*arguments: str) -> str | None:
    """Return what git says of the history of the program, or None when it knows nothing of it."""
    git = shutil.which("git")
    if git is None or not (ROOT / ".git").exists():
        return None
    shown = subprocess.run(
        [git, "-C", str(ROOT), *arguments], capture_output=True, text=True, check=False
    )
    return shown.stdout.strip() if shown.returncode == 0 else None


def _named_commits() -> dict[str, datetime]:
    """Return every commit that the file of the commits names, with the time that it gives."""
    named = {later.commit: later.time for later in extended_by()}
    for fixed in fixed_by().values():
        named[fixed.commit] = fixed.time
        if fixed.types is not None:
            named[fixed.types[0]] = fixed.types[1]
    return named


def test_the_commits_carry_the_times_that_the_file_gives() -> None:
    named = _named_commits()
    found = {commit: _git("show", "-s", "--format=%ct", commit) for commit in named}
    if not any(found.values()):
        pytest.skip("the history of the program is not at hand")
    for commit, time in named.items():
        assert found[commit] is not None, commit
        assert datetime.fromtimestamp(int(str(found[commit])), UTC) == time, commit


def _holds(commit: str, text: str) -> bool:
    """Tell whether the program or its documents held a text at a commit."""
    search = ("grep", "--quiet", "--fixed-strings", "-e", text)
    return _git(*search, commit, "--", "src", "docs") is not None


def _at_hand(commit: str) -> bool:
    return _git("rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}") is not None


#: What has to be in the program for the question types and the rules of a part to be fixed:
#: the version of its types, or of its test, and the part of the document with its rules.
NEEDED = {
    "guide": ('GENERATOR_VERSION = "0.1"', "## 5. Statistics and the two rules"),
    "harder": ('HARDER_GENERATOR_VERSION = "harder-0.2"', "### The harder questions"),
    "units": ('UNITS_GENERATOR_VERSION = "units-0.1"', "### The physics and chemistry questions"),
    "geometry": ('GEOMETRY_GENERATOR_VERSION = "geometry-0.1"', "### The geometry questions"),
    "statistics": (
        'STATISTICS_GENERATOR_VERSION = "statistics-0.2"',
        "### The probability and statistics questions",
    ),
    "second": ('GENERATOR_VERSION = "0.1"', "### The second edition"),
    "suggestion": ('SUGGESTION_VERSION = "1"', "## 10. The wrong-suggestion test"),
    "pictures": ('PICTURE_VERSION = "1"', "## 11. The picture test"),
    "graphs": ('GRAPH_VERSION = "1"', "## 12. The graph test"),
}


@pytest.mark.parametrize("part", NEEDED)
def test_the_types_and_the_rules_of_a_part_came_into_the_program_with_its_commit(
    part: str,
) -> None:
    """Both were there with the commit that the file names, and not with the one before it."""
    types, rules = NEEDED[part]
    [fixed] = [
        found
        for (name, version, method), found in fixed_by().items()
        if name == part and f'"{version}"' in types and method == "0.2"
    ]
    if not _at_hand(fixed.commit):
        pytest.skip("the history of the program is not at hand")
    assert _holds(fixed.commit, types) and _holds(fixed.commit, rules)
    if _at_hand(f"{fixed.commit}^"):
        before = f"{fixed.commit}^"
        assert not (_holds(before, types) and _holds(before, rules))
        # Types that were there already are named with a commit of their own.
        assert _holds(before, types) == (fixed.types is not None)
    if fixed.types is not None:
        first = fixed.types[0]
        assert _holds(first, types) and not _holds(first, rules)
        assert not _at_hand(f"{first}^") or not _holds(f"{first}^", types)


#: What each commit that extended the rules brought into section 5 of the document.
EXTENSIONS = {"388863a": "at more than one effort counts once for each of these runs"}


def test_every_commit_of_the_file_is_checked_against_the_history_here() -> None:
    for part, version, _ in fixed_by():
        assert f'"{version}"' in NEEDED[part][0], part
    assert {later.commit for later in extended_by()} == EXTENSIONS.keys()


@pytest.mark.parametrize("commit", EXTENSIONS)
def test_an_extension_of_the_rules_came_into_the_program_with_its_commit(commit: str) -> None:
    if not _at_hand(commit):
        pytest.skip("the history of the program is not at hand")
    assert EXTENSIONS[commit] in _section(5) and _holds(commit, EXTENSIONS[commit])
    assert not _holds(f"{commit}^", EXTENSIONS[commit])


# --------------------------------------------------------------------------
# What was fixed before what: which run was the first
# --------------------------------------------------------------------------

#: The start of a log that is older than every commit, and so than the run of the tests.
OLDEST = "2026-12-20T08:00:00+00:00"


def _at(time: str) -> datetime:
    return datetime.fromisoformat(time)


def test_the_first_run_is_the_earliest_of_the_logs_whatever_clock_they_carry(
    tmp_path: Path, demo: Edition
) -> None:
    report = _report(tmp_path, _log(demo))

    def first(*times: str) -> datetime | None:
        logs = [_log(demo, model=f"x/{number}", created=AFTER) for number in range(len(times))]
        for log, time in zip(logs, times, strict=True):
            log.created = time
        return first_runs(report, logs, {}).get("guide")

    assert first(AFTER, BEFORE, "") == _at(BEFORE)
    # Another clock, and a time without one, which is read as UTC.
    assert first("2026-12-22T01:30:00+02:00", AFTER) == _at("2026-12-21T23:30:00+00:00")
    assert first("2026-12-22T01:30:00", AFTER, "unknown") == _at("2026-12-22T01:30:00+00:00")
    assert first("unknown", "") is None and first() is None


def test_a_run_that_a_newer_one_replaced_in_the_tables_is_still_the_first(
    tmp_path: Path, demo: Edition
) -> None:
    old, new = _log(demo, BEFORE, settings={"temperature": 1}), _log(demo, AFTER)
    report = _report(tmp_path, old, new)
    assert [model.log_files for model in report.models] == [[new.log_file]]
    assert [skipped["log"] for skipped in report.skipped] == [old.log_file]
    assert first_runs(report, [old, new], {}) == {"guide": _at(BEFORE)}


def test_a_log_counts_for_its_own_questions_and_versions_only(
    tmp_path: Path, demo: Edition
) -> None:
    pilot = load_edition("pilot")
    report: Any = _report(tmp_path, _log(demo), _log(pilot), edition="demo", harder="pilot")
    report = replace(report, suggestion=SimpleNamespace(version="1"))
    logs = [_log(demo), _log(pilot, "2026-12-23T09:00:00+00:00")]
    began = {"guide": _at(AFTER), "harder": _at("2026-12-23T09:00:00+00:00")}
    assert first_runs(report, logs, {}) == began
    others = {
        "another version of the method": _log(demo, OLDEST, method="0.1"),
        "other questions": _log(load_edition("second-2026-12"), OLDEST),
        "no scored answer": _log(demo, OLDEST, scored={}),
    }
    for why, other in others.items():
        assert first_runs(report, [*logs, other], {}) == began, why
    # The same holds for the logs of a further test, which has a version of its own too.
    of_test = _log(demo, "2026-12-24T09:00:00+00:00", test_version="1")
    others["another version of the test"] = _log(demo, OLDEST, test_version="2")
    for why, other in others.items():
        other.test_version = other.test_version or "1"
        found = first_runs(report, logs, {"suggestion": [of_test, other]})
        assert found == {**began, "suggestion": _at("2026-12-24T09:00:00+00:00")}, why
    # A test without results has no first run, and neither has one without its logs.
    assert first_runs(report, logs, {"pictures": [of_test], "suggestion": []}) == began


def test_a_written_page_takes_the_first_runs_from_all_the_logs(
    tmp_path: Path, demo: Edition, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Newer runs with other settings took the place of the first ones, in a set and in a test."""
    other = {"settings": {"temperature": 1}}
    test = {"test_version": "1", "test_subjects": {"algebra": 3}}
    logs = {
        TASK_NAME: [
            _log(demo, BEFORE, **other, log_file="old-run.eval"),
            _log(demo, "2026-12-23T09:00:00+00:00", log_file="new-run.eval"),
        ],
        SUGGESTION_TASK_NAME: [
            _log(demo, AFTER, **test, **other, log_file="old-test.eval"),
            _log(demo, "2026-12-24T09:00:00+00:00", **test, log_file="new-test.eval"),
        ],
    }
    monkeypatch.setattr(
        report_module,
        "read_parts",
        lambda folder, task=TASK_NAME, until=None: (logs.get(task, []), []),
    )
    out = tmp_path / "guide"
    assert write_report(tmp_path, out, "demo", None, site=Site(), code_link=CODE) == 0
    written = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert [item["log"] for item in written["skipped"]] == ["old-run.eval", "old-test.eval"]
    assert [model["log_files"] for model in written["models"]] == [["new-run.eval"]]
    assert [model["log_files"] for model in written["suggestion"]["models"]] == [["new-test.eval"]]
    page = (out / "method" / "index.html").read_text(encoding="utf-8")
    text = _flat(page)
    came_in = "21 December 2026, 10:56 (commit 2ff761d) None"
    main = "Questions of the guide (the main set, edition demo)"
    assert f"{main} {came_in} 21 December 2026, 10:40 " in text
    assert f"Wrong-suggestion test {came_in} 22 December 2026, 09:00 " in text
    assert (
        f"{EARLIER}the wrong-suggestion test. It does not for the questions of the guide{NOT_SHOWN}"
    ) in text
    assert f'<a href="{CODE}/commit/2ff761d"><code>2ff761d</code></a>' in page


# --------------------------------------------------------------------------
# What was fixed before what: the table and its sentences
# --------------------------------------------------------------------------


def _document_rows() -> list[list[str]]:
    """Return the cells of the table in section 7 of the document, without its marks of code."""
    lines = METHOD.read_text(encoding="utf-8").splitlines()
    start = lines.index(
        "| Set or test | Question types and rules | Public random value | First run |"
    )
    rows = takewhile(lambda line: line.startswith("|"), lines[start + 2 :])
    return [[cell.strip().replace("`", "") for cell in row.split("|")[1:-1]] for row in rows]


def _time(said: str) -> datetime:
    """Return the first moment that a cell of the table names."""
    [moment] = re.findall(r"^\d+ \w+ \d{4}, \d\d:\d\d", said)
    return datetime.strptime(moment, "%d %B %Y, %H:%M").replace(tzinfo=UTC)


#: A report, and when the first run of each of its sets and tests began.
Shown = tuple[Report, Mapping[str, datetime]]


def _fixed(shown: Shown, code_link: str | None = None) -> Any:
    """Return the part of the page Method on what was fixed before what."""
    [part] = site_module._fixed_before(*shown, code_link)
    return part


def _table(shown: Shown) -> list[list[str]]:
    """Return the cells of its table."""
    rows = re.findall(r"<tr>(.*?)</tr>", _fixed(shown).wide)
    return [[_flat(cell) for cell in re.findall(r"<t[dh].*?>(.*?)</t[dh]>", row)] for row in rows]


def _said(shown: Shown) -> list[str]:
    """Return its paragraphs.

    The second is on the order of the times, and the last on what the times are worth; what
    extended the rules stands between them.
    """
    return [_flat(said) for said in re.findall(r"<p>(.*?)</p>", _fixed(shown).body)]


def _order(shown: Shown) -> str:
    return _said(shown)[1]


#: The parts of a report that are tests of their own, by their names in the table.
TESTS = {"Wrong-suggestion test": "suggestion", "Picture test": "pictures", "Graph test": "graphs"}


@pytest.fixture(scope="module")
def published(tmp_path_factory: pytest.TempPathFactory) -> Shown:
    """A report with every set and test, whose first runs began when the document says."""
    sets: list[Part] = []
    tests: dict[str, Part] = {}
    for title, _, _, first in _document_rows():
        # The first cell ends with the name of the edition, or with the version of the test.
        name, last = title.split(", ")
        began = _time(first).isoformat()
        if name in TESTS:
            version = last.removeprefix("version ")
            tests[TESTS[name]] = _log(load_edition("pilot"), began, test_version=version)
        else:
            sets.append(_log(load_edition(last), began))
    guide, *others = (log.condition.edition for log in sets)
    report: Any = _report(
        tmp_path_factory.mktemp("published"),
        *sets,
        edition=guide,
        **dict(zip(EDITIONS, others, strict=True)),
    )
    of_tests: Any = {part: SimpleNamespace(version=log.test_version) for part, log in tests.items()}
    report = replace(report, **of_tests)
    return report, first_runs(report, sets, {part: [log] for part, log in tests.items()})


def _only(folder: Path, edition: Edition, time: str) -> Shown:
    """Return a report on one edition, whose first run began at a time."""
    log = _log(edition, time)
    report = _report(folder, log)
    return report, first_runs(report, [log], {})


def test_the_page_and_the_document_have_the_same_table(published: Shown) -> None:
    document = _document_rows()
    head, *rows = _table(published)
    assert head == ["Set or test", "Question types and rules", "Public random value", "First run"]
    assert [row[1:] for row in rows] == [row[1:] for row in document]
    # The document adds the edition of a set, or the version of a test, to its name; the page
    # says of the first one which of the sets it is.
    assert rows[0][0] == "Questions of the guide (the main set, edition pilot)"
    for row, shown in zip(document, rows, strict=True):
        assert row[0].startswith(f"{shown[0].partition(' (')[0]}, ")


def test_the_sentences_on_the_order_follow_the_table(published: Shown) -> None:
    before = (
        "the harder questions, the physics and chemistry questions, the geometry questions, the "
        "probability and statistics questions, the wrong-suggestion test and the graph test"
    )
    after = "the questions of the guide and the picture test"
    assert _order(published) == (
        f"{EARLIER}{before}. It does not for {after}{NOT_SHOWN} "
        f"For the second edition{ONLY_THE_TABLE}"
    )
    # The document names the same three, and says by how much the commit came later.
    late = {}
    for title, commit, _, first in _document_rows():
        if _time(commit) >= _time(first):
            late[title.split(",")[0]] = round((_time(commit) - _time(first)).total_seconds() / 60)
    assert late == {"Questions of the guide": 16, "Second edition": 31, "Picture test": 29}
    text = _section(7)
    assert (
        "In six of the nine rows the commit carries an earlier time than the first run. In the "
        "other three it does not. For two of them the history of the repository does not show "
        "that the rules were fixed when the first run began: - The questions of the guide. "
    ) in text
    assert "about 16 minutes after the first five runs" in text
    assert "- The picture test. Its commit came about 29 minutes after its first run" in text
    assert (
        "For the third, the second edition, the question types and the numbers of the two rules "
        "had been in the repository since 21 December 2026. Only the commit that gave it a table "
        "of its own, with its own number of pairs, came later: about half an hour after its first "
        "three runs had begun"
    ) in text


def test_the_page_names_the_sets_whose_commit_came_after_their_random_value(
    published: Shown,
) -> None:
    said = (
        "For the harder questions and the second edition, the commit came after that value; the "
        "question types were in the program before it."
    )
    assert f"could not be known before that minute. {said} None means" in _said(published)[-1]
    # The names follow from the table of the document, which says the same in its own words.
    later = []
    for title, commit, value, _ in _document_rows():
        if value != "None" and _time(value) < _time(commit):
            later.append(title.split(",")[0])
            types = commit.partition("question types since ")[2]
            assert _time(types) < _time(value), title
    assert later == ["Harder questions", "Second edition"]
    assert (
        "Two of the five sets that were drawn from a public random value have a commit that is "
        "later than this value: the harder questions, by eleven minutes, and the second edition, "
        "by about half an hour."
    ) in _section(7)


def test_types_that_came_before_the_first_run_are_told_apart_from_their_table(
    published: Shown,
) -> None:
    """A set can have its question types in the program before it has a table of its own."""
    report, began = published
    [second] = [fixed for (part, _, _), fixed in fixed_by().items() if part == "second"]
    [harder] = [fixed for (part, _, _), fixed in fixed_by().items() if part == "harder"]
    assert second.types is not None and harder.types is not None
    one = timedelta(seconds=1)

    def order(**times: datetime) -> str:
        return _order((report, {**began, **times}))

    # From the first second after its types on, up to the commit of its table.
    for time in (second.types[1] + one, second.time - one):
        assert order(second=time).endswith(f"For the second edition{ONLY_THE_TABLE}")
    # Once the table was there too, the set stands with those whose rules came first.
    late = order(second=second.time + one)
    assert "questions, the second edition, the wrong-suggestion test and the graph test." in late
    assert "separate table" not in late
    # Before its types were there, nothing of it was fixed.
    early = order(second=second.types[1])
    assert (
        f"the questions of the guide, the second edition and the picture test{NOT_SHOWN}" in early
    )
    assert "separate table" not in early
    # Two such sets share the sentence.
    both = order(harder=harder.types[1] + one)
    assert both.endswith(f"For the harder questions and the second edition{ONLY_THE_TABLE}")


def test_the_page_names_the_sets_whose_first_run_began_before_the_rules_were_extended(
    published: Shown,
) -> None:
    [later] = extended_by()
    said = (
        "On 24 December 2026, 10:29 (commit 388863a), the rules for warnings and leading groups "
        "were extended: each run of a model that is shown at more than one effort counts as a "
        "model of its own. For the questions of the guide, the harder questions, the "
        "wrong-suggestion test and the picture test this came after the first run had begun."
    )
    assert _said(published)[2:-1] == [said]
    # The document says the same, with the section that has the rule.
    assert said in _section(7).replace("`", "").replace(" (section 3)", "")
    # The names follow from the table.
    begun = [row[0].split(",")[0] for row in _document_rows() if _time(row[3]) < later.time]
    assert begun == [
        "Questions of the guide",
        "Harder questions",
        "Wrong-suggestion test",
        "Picture test",
    ]


def test_the_page_names_an_extension_of_the_rules_only_when_a_run_had_begun(
    tmp_path: Path, demo: Edition, monkeypatch: pytest.MonkeyPatch
) -> None:
    [later] = extended_by()
    shown = _only(tmp_path, demo, (later.time - timedelta(seconds=1)).isoformat())
    [_, _, extended, _] = _said(shown)
    assert extended.endswith(
        "For the questions of the guide this came after the first run had begun."
    )
    # A run that began in the second of the commit, or later, did not begin before it.
    after = _only(tmp_path, demo, later.time.isoformat())
    assert len(_said(after)) == 3 and "388863a" not in _fixed(after).body
    # An extension of another version of the method says nothing of these runs.
    monkeypatch.setattr(site_module, "extended_by", lambda: [replace(later, method="0.3")])
    assert len(_said(shown)) == 3
    # Each extension has a paragraph of its own, and one text on the page is no HTML.
    more = [later, replace(later, commit="1234567", what="the rules were extended by <this>")]
    monkeypatch.setattr(site_module, "extended_by", lambda: more)
    assert "(commit&nbsp;<code>1234567</code>), the rules were extended by &lt;this&gt;. For" in (
        _fixed(shown).body
    )
    assert len(_said(shown)) == 5


def test_the_page_says_only_what_holds_for_its_own_logs(tmp_path: Path, demo: Edition) -> None:
    named = "the questions of the guide"
    late, early = (_only(tmp_path, demo, time) for time in (AFTER, BEFORE))
    assert _order(late) == f"{EARLIER}{named}."
    assert _order(early) == f"{NOT_EARLIER}{named}{NOT_SHOWN}"
    # A run that began in the second of the commit did not begin after it.
    [commit] = [fixed for key, fixed in fixed_by().items() if key == ("guide", "0.1", "0.2")]
    report, _ = early
    assert _order((report, {"guide": commit.time})) == _order(early)
    assert _order((report, {"guide": commit.time + timedelta(seconds=1)})) == _order(late)
    [_, row] = _table(early)
    assert row == [
        "Questions of the guide",
        "21 December 2026, 10:56 (commit 2ff761d)",
        "None",
        "21 December 2026, 10:40",
    ]
    # Without a random value the page says nothing of a beacon, and without a gap nothing of it.
    body = _fixed(early).body
    assert "beacon" not in body and "Not recorded" not in body


def test_the_page_and_the_document_say_the_same_of_the_times(published: Shown) -> None:
    page, document = " ".join(_said(published)), _section(7)
    for said in (
        "The time of a run is its start, as its log gives it, not its first answer.",
        "The first run is the one with the earliest log",
        "that holds a scored answer, whether",
        "runs under another version of the method or of a test are left out.",
        "None means that no public random value was used to draw the questions.",
        "The time of a commit is set by the computer on which it is made, and it is not the time "
        "at which others could first read",
    ):
        assert said in page and said in document, said
    assert "For each of the guide\u2019s own sets of questions and tests that has results" in page
    assert "For each of the guide's own sets of questions and tests, the table" in document


def test_a_word_of_the_table_is_explained_only_where_a_cell_has_it(
    tmp_path: Path, demo: Edition, published: Shown
) -> None:
    none = "None means that no public random value was used to draw the questions."
    beacon = "The time of a random value is set by a public beacon, the NIST Randomness Beacon"
    gap = "Where the table says Not recorded, neither the program nor a log gives the time."

    def explained(shown: Shown) -> list[bool]:
        """Return which of the three the last paragraph has, after comparing it with the table."""
        cells = [cell for row in _table(shown)[1:] for cell in row]
        last = _said(shown)[-1]
        found = [said in last for said in (none, beacon, gap)]
        assert found == [
            "None" in cells,
            any("pulse" in cell for cell in cells),
            "Not recorded" in cells,
        ]
        return found

    assert explained(published) == [True, True, False]
    assert explained(_only(tmp_path, demo, AFTER)) == [True, False, False]
    # The second edition has the types of the first, and a random value of its own.
    assert explained(_only(tmp_path, load_edition("second-2026-12"), AFTER)) == [False, True, False]
    # An edition of the reader's own: the version of its types is known, its salt is not.
    own = _only(tmp_path, replace(demo, name="own", sha256="a" * 64), AFTER)
    assert explained(own) == [False, False, True] and _table(own)[1][2] == "Not recorded"
    # A set of a version without an entry, beside others that have one.
    report, began = published
    assert report.harder is not None
    condition = replace(report.harder.condition, generator_version="harder-9")
    newer = replace(report, harder=replace(report.harder, condition=condition)), began
    assert explained(newer) == [True, True, True]
    assert _table(newer)[2][:2] == ["Harder questions", "Not recorded"]
    assert "harder" not in _order(newer)
    # A set whose logs carry no time.
    unknown = report, {part: time for part, time in began.items() if part != "harder"}
    assert explained(unknown) == [True, True, True]
    assert _table(unknown)[2][3] == "Not recorded" and "harder" not in _order(unknown)


@pytest.mark.parametrize("why", ["another method", "another generator", "no time in the logs"])
def test_a_page_with_nothing_to_compare_leaves_the_part_out(
    why: str, tmp_path: Path, demo: Edition
) -> None:
    if why == "another method":
        log = _log(demo, method="9.9")
    elif why == "another generator":
        log = _log(replace(demo, generator_version="question-file-1"))
    else:
        log = _log(demo)
        log.created = ""
    report = _report(tmp_path, log)
    began = first_runs(report, [log], {})
    assert bool(began) == (why != "no time in the logs")
    assert site_module._fixed_before(report, began) == []
    page = site_module._method_page(report, began=began)
    assert 'id="fixed"' not in page.main and "#fixed" not in page.bar


def test_the_page_method_lists_the_part_and_its_bar_leads_to_it(
    tmp_path: Path, demo: Edition
) -> None:
    report, began = _only(tmp_path, demo, AFTER)
    page = render_site(report, None, site=Site(), began=began)["method/index.html"]
    assert page.count('<a href="#fixed">What came first</a>') == 1
    assert page.count('id="fixed"') == 1
    places = [page.index(f'id="{name}"') for name in ("versions", "fixed", "changes")]
    assert places == sorted(places)
    # Without the starts of the first runs the page has nothing to say of them.
    without = render_site(report, None, site=Site())["method/index.html"]
    assert 'id="fixed"' not in without and "#fixed" not in without


@pytest.mark.parametrize("code_link", [CODE, f"{CODE}/", f"{CODE}.git"])
def test_the_commits_and_the_document_are_links_into_the_code(
    code_link: str, published: Shown, tmp_path: Path, demo: Edition
) -> None:
    linked, plain = _fixed(published, code_link), _fixed(published)
    found = re.findall(r'<a href="([^"]+)">(.*?)</a>', linked.body + linked.wide)
    document = f"{CODE}/blob/HEAD/docs/METHOD.md#what-was-fixed-before-what"
    assert dict(found) == {
        document: "Section 7 of the method document",
        **{f"{CODE}/commit/{name}": f"<code>{name}</code>" for name in _named_commits()},
    }
    # The heading in the document has the name that the link gives, in the way of GitHub.
    [heading] = re.findall(r"^### (What was fixed.*)$", METHOD.read_text("utf-8"), re.MULTILINE)
    assert document.endswith(f"#{heading.lower().replace(' ', '-')}")
    # The words are the same without the links.
    assert _flat(linked.body) == _flat(plain.body) and _flat(linked.wide) == _flat(plain.wide)
    # The page Method gets the address of the code.
    report, began = one = _only(tmp_path, demo, AFTER)
    pages = render_site(report, None, site=Site(), code_link=code_link, began=began)
    assert _fixed(one, code_link).wide in pages["method/index.html"]


@pytest.mark.parametrize(
    "code_link",
    [
        None,
        "https://example.org/guide",
        "https://github.com/example",
        "https://github.com/example/guide/tree/main",
        "https://github.com.example.org/example/guide",
    ],
)
def test_without_an_address_on_github_the_part_has_no_link(
    code_link: str | None, published: Shown
) -> None:
    """Elsewhere the address of a commit does not follow from that of the code."""
    part = _fixed(published, code_link)
    assert "<a " not in part.body + part.wide
    assert "(commit&nbsp;<code>388863a</code>)" in part.body
    assert "Section 7 of the method document, which is kept with the program, says more." in (
        _flat(part.body)
    )
