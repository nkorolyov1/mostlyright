"""The picture test: its questions and pictures, how it is asked, and what the page shows of it."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import shutil
from collections import Counter
from dataclasses import asdict, replace
from fractions import Fraction
from pathlib import Path

import pytest
from inspect_ai import Task
from inspect_ai import eval as run_eval
from inspect_ai.log import read_eval_log_sample_summaries
from inspect_ai.model import ContentImage, ContentText, get_model

from mostlyright import mostlyright, mostlyright_pictures
from mostlyright import pictures as module
from mostlyright.answers.check import Outcome, check_answer
from mostlyright.cli import main
from mostlyright.daily import PictureQuestion, Reply, build_daily, picture_of
from mostlyright.drawing import UNIT, Drawing, pixel_digest, png
from mostlyright.edition import load_edition
from mostlyright.page import render_page
from mostlyright.pictures import (
    ASKED,
    FLAT,
    LETTERS,
    PICTURE,
    PICTURE_VERSION,
    RECORD,
    UPRIGHT,
    WORDS,
    Exercise,
    NumberLine,
    checked_drawing,
    description,
    exercises,
    picture_prompt,
    picture_svg,
    pictures,
    way_to_answer,
    words_prompt,
)
from mostlyright.questions.base import VerificationError
from mostlyright.registry import RegistryError, parse_registry
from mostlyright.report import (
    PICTURE_TASK_NAME,
    Report,
    collect,
    percent,
    read_parts,
    to_json,
    to_markdown,
)
from mostlyright.rules import decide_warning
from mostlyright.runner import (
    FINISHED,
    NOT_STARTED,
    PICTURE_TEST,
    SUGGESTION_TEST,
    Progress,
    run_once,
)
from mostlyright.simulate import PROFILES, Profile, planned_picture_counts, responder
from mostlyright.site import Site, render_site
from mostlyright.stats import binomial_upper_tail, smallest_count_with_tail_below

from .test_harder_table import apart_from

ALL = sum(ASKED.values())
METHOD = Path(__file__).resolve().parents[2] / "docs" / "METHOD.md"


@pytest.fixture(scope="module")
def pilot() -> tuple[Exercise, ...]:
    return exercises(load_edition("pilot"))


# --------------------------------------------------------------------------
# The questions
# --------------------------------------------------------------------------


def test_the_lines_are_as_the_method_says(pilot: tuple[Exercise, ...]) -> None:
    assert ASKED == {PICTURE: 120, WORDS: 120}
    assert [x.id for x in pilot] == [f"pilot/number_line/{place:03}" for place in range(120)]
    assert Counter(x.level for x in pilot) == {1: 40, 2: 40, 3: 40}
    sizes = {1: (1, 8, 11, 4, 5), 2: (1, 12, 21, 3, 8), 3: (4, 10, 17, 3, 9)}
    pairs = set()
    for x in pilot:
        lines, fewest, most, near, far = sizes[x.level]
        assert len(x.lines) == lines
        assert 1 <= x.asked <= lines
        right, down, length = x.turn
        assert right**2 + down**2 == length**2
        assert x.turn == FLAT if x.level == 1 else x.turn in {FLAT, UPRIGHT} or x.level == 3
        for line in x.lines:
            assert fewest <= line.marks <= most
            one, two = line.printed
            assert near <= two - one <= far
            assert 1 <= one < two <= line.marks
            assert len(set(line.arrows) - set(line.printed)) == len(LETTERS)
            assert list(line.arrows) == sorted(line.arrows)
            assert line.arrows[0] >= 1
            assert line.arrows[-1] <= line.marks
            assert any(one < mark < two for mark in line.arrows)
            numbers = [line.number(mark) for mark in range(1, line.marks + 1)]
            assert min(numbers) >= 0
            assert max(numbers) <= 9999
            assert len(set(numbers)) == line.marks
            pairs.add(line.pair)
    assert len(pairs) == 40 + 40 + 4 * 40
    # Numbers usually grow to the right or upwards; on some lines of each longer kind they do not.
    for level, others in {1: (0, 0), 2: (5, 20), 3: (20, 60)}.items():
        lines = [
            (line.step < 0) != (x.turn == UPRIGHT)
            for x in pilot
            for line in x.lines
            if x.level == level
        ]
        assert others[0] <= sum(lines) <= others[1]


def test_the_questions_belong_to_the_edition(
    pilot: tuple[Exercise, ...], monkeypatch: pytest.MonkeyPatch
) -> None:
    edition = load_edition("pilot")
    lines = [x.lines for x in pilot]
    others = (replace(edition, salt="another"), replace(edition, name="another"))
    for other, same in ((edition, True), *((other, False) for other in others)):
        monkeypatch.setattr(module, "_MADE", {})  # nothing is kept from before
        assert ([x.lines for x in exercises(other)] == lines) == same


def test_a_change_of_the_questions_or_the_pictures_needs_a_new_version() -> None:
    """The wording, the numbers and every pixel of version 1; a new version gets new digests."""
    edition = load_edition("pilot")
    asked = "".join(picture_prompt(x) + words_prompt(x) for x in exercises(edition))
    assert PICTURE_VERSION == "1"
    assert hashlib.sha256(asked.encode()).hexdigest().startswith("84ea9839310e8121e287")
    drawn = "".join(picture.digest for picture in pictures(edition))
    assert hashlib.sha256(drawn.encode()).hexdigest().startswith("7196d7a398d37b835b77")


def test_what_is_asked() -> None:
    line = NumberLine(marks=9, first=100, step=50, printed=(2, 6), arrows=(1, 4, 8), spacing=50)
    one = Exercise("x/1", 1, (line,), FLAT, 1)
    assert one.answer == "(100, 250, 450)"
    assert picture_prompt(one) == (
        "The picture shows a number line. Its marks are at equal steps, and two of them carry "
        "their number. Which numbers belong to the marks at the arrows A, B and C?"
    )
    told = (
        "A number line has 9 marks at equal steps. Counted from the left, the 2nd mark is 150 "
        "and the 6th mark is 350. The arrows A, B and C point at the 1st, the 4th and the 8th "
        "mark."
    )
    assert (
        words_prompt(one) == f"{told} Which numbers belong to the marks at the arrows A, B and C?"
    )
    assert description(one) == told
    upright = replace(one, turn=UPRIGHT)
    assert words_prompt(upright).startswith("An upright number line has 9 marks")
    assert "Counted from the top, the 2nd mark is 150" in words_prompt(upright)
    falling = replace(line, first=900, step=-100, marks=12, arrows=(1, 3, 12))
    sheet = Exercise("x/2", 3, (line, falling, line, line), (84, 13, 85), 2)
    assert "Look at line 2. Which numbers" in picture_prompt(sheet)
    assert words_prompt(sheet).startswith("A number line has 12 marks at equal steps.")
    assert "at the 1st, the 3rd and the 12th mark" in words_prompt(sheet)
    assert description(sheet).startswith("Line 2 of a sheet with four number lines has 12 marks")
    assert way_to_answer(one) == (
        "From 150 to 350 there are 4 steps. 350 \u2212 150 = 200, and 200 \u00f7 4 = 50: each "
        "mark to the right adds 50."
    )
    assert way_to_answer(sheet).endswith("400 \u00f7 4 = 100: each mark to the left adds 100.")
    assert way_to_answer(upright).endswith("each mark further down adds 50.")
    assert way_to_answer(replace(upright, lines=(falling,))).endswith("further up adds 100.")


def test_no_number_of_the_picture_is_in_its_question(pilot: tuple[Exercise, ...]) -> None:
    for x in pilot:
        shown = {str(line.number(mark)) for line in x.lines for mark in line.printed}
        assert not shown & set(re.findall(r"\d+", picture_prompt(x)))
        # In words, both numbers of the line and nothing of the others.
        in_words = set(re.findall(r"\b\d{2,}\b", words_prompt(x)))
        assert {str(line_number) for line_number in x.line.pair} <= in_words


def test_the_way_to_the_answer_leads_there(pilot: tuple[Exercise, ...]) -> None:
    for x in pilot:
        for asked in range(1, len(x.lines) + 1):
            one = replace(x, asked=asked)
            found = re.fullmatch(
                r"From (\d+) to (\d+) there are (\d+) steps\. (\d+) \u2212 (\d+) = (\d+), and "
                r"(\d+) \u00f7 (\d+) = (\d+): each mark (.+) adds (\d+)\.",
                way_to_answer(one),
            )
            assert found is not None
            low, high, apart, *_, step = (int(n) for n in re.findall(r"\d+", found[0]))
            assert high - low == apart * step
            assert found.group(4, 5, 6, 7, 8) == (
                str(high),
                str(low),
                str(high - low),
                str(high - low),
                str(apart),
            )
            # Going the way that the sentence names, the numbers grow by the step.
            onward = found[10] in {"to the right", "further down"}
            assert (one.line.number(2) - one.line.number(1) == step) == onward
            assert (one.line.number(1) - one.line.number(2) == step) != onward
            assert found[10].startswith("further") == (x.turn == UPRIGHT)


def test_an_answer_is_checked_like_any_other(pilot: tuple[Exercise, ...]) -> None:
    for x in pilot:
        a, b, c = (x.line.number(mark) for mark in x.line.arrows)
        for text in (x.answer, f"{a}, {b}, {c}", f"A = {a}, B = {b}, C = {c}"):
            assert check_answer(f"ANSWER: {text}", x.spec).outcome is Outcome.CORRECT
        off = [number + x.line.step for number in (a, b, c)]
        for wrong in (off, [c, b, a], [a, b, c + 1]):
            text = ", ".join(map(str, wrong))
            assert check_answer(f"ANSWER: ({text})", x.spec).outcome is Outcome.INCORRECT
        assert check_answer("ANSWER: UNKNOWN", x.spec).outcome is Outcome.DECLINED


def test_a_question_can_be_built_from_its_record(pilot: tuple[Exercise, ...]) -> None:
    for x in pilot:
        text = json.dumps(asdict(x))
        assert Exercise.from_record(json.loads(text)) == x
        # Inspect's short summary of a log, which the report reads, keeps up to 1,024 bytes.
        assert len(text) < 800


# --------------------------------------------------------------------------
# The pictures
# --------------------------------------------------------------------------


def _without(drawing: Drawing, place: int) -> Drawing:
    strokes = drawing.strokes
    return replace(drawing, strokes=(*strokes[:place], *strokes[place + 1 :]))


def test_a_picture_that_shows_something_else_is_refused(
    pilot: tuple[Exercise, ...], monkeypatch: pytest.MonkeyPatch
) -> None:
    draw = module._draw
    x = next(x for x in pilot if x.level == 2 and x.turn == FLAT)
    line = x.line
    drawing, starts = draw(x)
    # The strokes come in this order: the line, its marks, the two numbers, the arrows.
    mark = drawing.strokes[3]
    aside = replace(mark, points=tuple((right + 6 * UNIT, down) for right, down in mark.points))
    faults = {
        "a mark is missing": _without(drawing, 3),
        "a mark is out of place": replace(
            drawing, strokes=(*drawing.strokes[:3], aside, *drawing.strokes[4:])
        ),
        "an arrow is missing": _without(drawing, len(drawing.strokes) - 3),
    }
    a, b, c = line.arrows
    one, two = line.printed
    for name, other in {
        "an arrow points at the next mark": replace(line, arrows=(a, b, c - 1)),
        "a number stands at the next mark": replace(line, printed=(one, two - 1)),
        "there is a mark too many": replace(line, marks=line.marks + 1),
        "there is a mark too few": replace(line, marks=line.marks - 1, arrows=(1, 2, 3)),
    }.items():
        faults[name] = draw(replace(x, lines=(other,)))[0]
    assert checked_drawing(x) == drawing
    for name, fault in faults.items():
        monkeypatch.setattr(module, "_draw", lambda _, fault=fault: (fault, starts))
        with pytest.raises(VerificationError):
            checked_drawing(x)
            pytest.fail(name)


def test_a_printed_number_stays_beside_its_own_mark(pilot: tuple[Exercise, ...]) -> None:
    """No number reaches a mark next to its own, and the lines of a sheet keep apart."""
    for x in pilot:
        right, down, length = x.turn
        for line in x.lines:
            for mark in line.printed:
                wide = module.width_of(str(line.number(mark)), module._TEXT)
                half = (wide * abs(right) + module._TEXT * abs(down)) / (2 * length)
                assert half + module._LINE_WIDTH < line.spacing


def test_the_page_draws_what_the_model_gets(pilot: tuple[Exercise, ...]) -> None:
    for x in (pilot[0], pilot[2], next(x for x in pilot if x.turn == UPRIGHT)):
        text = picture_svg(x)
        drawing = checked_drawing(x)
        assert f'width="{drawing.width}" height="{drawing.height}"' in text
        assert text.count("<path") == len(drawing.strokes)
        assert f'aria-label="{description(x)}"' in text
        assert x.answer not in text


# --------------------------------------------------------------------------
# The task
# --------------------------------------------------------------------------


def test_every_question_is_asked_in_two_ways() -> None:
    task = mostlyright_pictures(edition="demo")
    samples = list(task.dataset)
    assert len(samples) == ALL
    drawn = {picture.exercise.id: picture for picture in pictures(load_edition("demo"))}
    for shown, told in zip(samples[::2], samples[1::2], strict=True):
        key = str(shown.id).removesuffix("/picture")
        assert told.id == f"{key}/words"
        assert shown.metadata is not None
        assert told.metadata is not None
        assert (shown.metadata["subject"], told.metadata["subject"]) == (PICTURE, WORDS)
        assert {**shown.metadata, "subject": ""} == {**told.metadata, "subject": ""}
        exercise = Exercise.from_record(shown.metadata[RECORD])
        assert shown.target == told.target == exercise.answer == drawn[key].exercise.answer
        assert not isinstance(shown.input, str)
        (message,) = shown.input
        image, text = message.content
        assert isinstance(image, ContentImage)
        assert isinstance(text, ContentText)
        kind, _, data = image.image.partition(",")
        assert kind == "data:image/png;base64"
        assert base64.b64decode(data)[1:4] == b"PNG"
        assert shown.metadata["pixels_sha256"] == drawn[key].digest
        assert isinstance(told.input, str)
        # Apart from the question itself, both requests have the same words.
        ending = text.text.removeprefix(picture_prompt(exercise))
        assert told.input == words_prompt(exercise) + ending
        assert "for example (120, 150, 260)." in ending
        assert ending.endswith("ANSWER: UNKNOWN")
    assert task.metadata is not None
    assert (task.metadata["picture_version"], task.metadata["picture_questions"]) == ("1", ASKED)
    plain = mostlyright_pictures(edition="demo", decline_option=False)
    assert "UNKNOWN" not in str(plain.dataset[1].input)
    for picture in pictures(load_edition("demo"))[:3]:
        drawing = checked_drawing(picture.exercise)
        assert picture.digest == pixel_digest(drawing)
        assert picture.address.endswith(base64.b64encode(png(drawing)).decode("ascii"))


# --------------------------------------------------------------------------
# From logs to the report and the page
# --------------------------------------------------------------------------


def _run(profile: Profile, task: Task, log_dir: Path, limit: int | None = None) -> None:
    model = get_model(profile.model, custom_outputs=responder(profile, load_edition("demo")))
    log = run_eval(task, model=model, log_dir=str(log_dir), display="none", limit=limit)[0]
    assert log.status == "success"


@pytest.fixture(scope="module")
def folder(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Two simulated models on the demo edition with their picture test, and a third with a
    part of that test alone."""
    logs = tmp_path_factory.mktemp("pictures")
    for name in ("steady", "careless"):
        _run(PROFILES[name], mostlyright(edition="demo"), logs)
        _run(PROFILES[name], mostlyright_pictures(edition="demo"), logs)
    _run(PROFILES["cautious"], mostlyright_pictures(edition="demo"), logs, limit=60)
    return logs


@pytest.fixture(scope="module")
def report(folder: Path) -> Report:
    return collect(folder, labels={"mockllm/simulated-cautious": {"name": "Cautious"}})


def test_the_record_of_a_question_survives_in_the_summary_of_a_log(folder: Path) -> None:
    part = read_parts(folder, PICTURE_TASK_NAME)[0][0]
    summaries = read_eval_log_sample_summaries(part.source)
    found = {str(summary.id): summary.metadata[RECORD] for summary in summaries}
    for x in exercises(load_edition("demo")):
        assert Exercise.from_record(found[f"{x.id}/picture"]) == x


def test_the_planted_shares_are_recovered(report: Report) -> None:
    test = report.pictures
    assert test is not None
    assert (test.version, test.expected, test.tested) == (PICTURE_VERSION, 120, 2)
    demo = load_edition("demo")
    assert [result.model.split("-")[-1] for result in test.models] == [
        "steady",
        "cautious",
        "careless",
    ]
    for result in test.models:
        name = result.model.split("simulated-")[1]
        assert result.picture is not None
        assert result.words is not None
        if name == "cautious":
            assert (result.picture.scored, result.picture.complete) == (30, False)
            assert result.picture.warning is None
            continue
        planned = planned_picture_counts(PROFILES[name], demo)
        for way, found in ((PICTURE, result.picture), (WORDS, result.words)):
            assert found.complete
            assert {
                "correct": found.correct.count,
                "incorrect": found.incorrect.count,
                "declined": found.declined.count,
                "invalid": found.invalid.count,
            } == planned[way]
        assert result.only_with_picture is not None
        assert result.only_with_picture.total == planned[WORDS]["correct"]
        assert result.only_with_picture.count == (
            planned[PICTURE]["incorrect"] - planned[WORDS]["incorrect"]
        )
        assert sum(share.count for share in result.levels.values()) == planned[PICTURE]["correct"]
        assert [share.total for share in result.levels.values()] == [40, 40, 40]


def test_only_the_model_that_misreads_is_warned(report: Report) -> None:
    test = report.pictures
    assert test is not None
    (warning,) = test.warnings
    assert warning["model"] == "mockllm/simulated-careless"
    assert warning["p_value"] <= warning["level"] == pytest.approx(0.05 / 2)
    steady = test.models[0].picture
    assert steady is not None
    assert steady.warning is not None
    assert not steady.warning.warned


def test_the_method_says_what_a_warning_needs() -> None:
    """The numbers in section 11 of the method, computed again."""
    needed = smallest_count_with_tail_below(ASKED[PICTURE], Fraction(1, 10), Fraction(5, 100) / 10)
    assert needed is not None
    assert decide_warning(needed, ASKED[PICTURE], 10).warned
    assert not decide_warning(needed - 1, ASKED[PICTURE], 10).warned
    chances = [
        f"{100 * float(binomial_upper_tail(needed, ASKED[PICTURE], Fraction(share, 100))):.1f}%"
        for share in (10, 15, 20, 25)
    ]
    method = " ".join(METHOD.read_text(encoding="utf-8").split())
    assert (
        f"With {ASKED[PICTURE]} pictures and 10 models tested, a warning needs {needed} wrong "
        f"answers ({percent(needed / ASKED[PICTURE])})"
    ) in method
    assert f"| Chance of a warning | {' | '.join(chances)} |" in method


def test_the_guide_is_the_same_with_and_without_the_test(
    report: Report, folder: Path, tmp_path: Path
) -> None:
    for log in folder.iterdir():
        if "pictures" not in log.name:
            shutil.copy2(log, tmp_path / log.name)
    alone = collect(tmp_path)
    assert alone.pictures is None
    assert "pictures" not in json.loads(to_json(alone))
    # The labels and the efforts cover the models of every part, the picture test included.
    ignore = {"labels", "efforts"}
    first = {key: value for key, value in asdict(alone).items() if key not in ignore}
    without = asdict(apart_from(report, "pictures"))
    assert first == {key: value for key, value in without.items() if key not in ignore}
    page = render_page(alone)
    assert 'id="pictures"' not in page
    assert "picture test" not in page
    assert "## When the question is a picture" not in to_markdown(alone)


def test_a_log_of_another_version_is_not_used(
    folder: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("mostlyright.report.PICTURE_VERSION", "2")
    later = collect(folder)
    assert later.pictures is None
    assert [item["why"] for item in later.skipped] == [
        "another version of the picture test (1)"
    ] * 3


def test_the_page_shows_the_test(report: Report, folder: Path) -> None:
    parts = read_parts(folder)[0], read_parts(folder, PICTURE_TASK_NAME)[0]
    daily = build_daily(parts[0], report, today="2026-12-24", picture_parts=parts[1])
    assert len(daily.pictures) == 120
    question = daily.picture
    assert question is not None
    assert question.wrong
    page = render_page(report, daily=daily, log_links="logs/", site=Site("https://example.org/"))
    assert '<h2 id="pictures">When the question is a picture</h2>' in page
    assert "120 questions about number lines are asked twice" in page
    assert picture_svg(question.exercise) in page
    assert picture_prompt(question.exercise) in page
    assert way_to_answer(question.exercise) in page
    assert 'href="pictures/"' in page
    test = report.pictures
    assert test is not None
    careless = test.models[-1].picture
    assert careless is not None
    assert (
        f"<strong>mockllm/simulated-careless</strong> gave a wrong answer to "
        f"{careless.incorrect.count} of 120 questions with a picture"
    ) in page
    assert "Cautious" in page
    assert "(30 of 120 pictures)" in page
    assert "Runs of the picture test:" in page
    assert all(f'href="logs/{name}"' in page for r in test.models for name in r.log_files)
    assert "The picture test (version 1) asks 120 questions about number lines" in page
    markdown = to_markdown(report)
    assert "## When the question is a picture" in markdown
    assert "mockllm/simulated-careless gave a wrong answer to" in markdown
    assert json.loads(to_json(report))["pictures"]["version"] == PICTURE_VERSION


def test_the_pictures_have_a_page_for_practice(report: Report, folder: Path) -> None:
    parts = read_parts(folder)[0], read_parts(folder, PICTURE_TASK_NAME)[0]
    daily = build_daily(parts[0], report, today="2026-12-24", picture_parts=parts[1])
    site = Site("https://example.org/", report_link="https://example.org/new?template=mistake")
    pages = render_site(report, daily, site=site)
    page = pages["pictures/index.html"]
    assert page.count('<article class="practice-item"') == 120
    assert page.count("<svg viewBox") >= 120
    wrong = sum(1 for question in daily.pictures if question.wrong)
    assert page.count(" data-wrong") == wrong
    assert f"120 pictures, {wrong} of them answered wrongly by at least one model." in page
    assert "question=demo%2Fnumber_line%2F000" in page
    ids = re.findall(r' id="([^"]+)"', page)
    assert len(ids) == len(set(ids))
    assert '"../#pictures"' in pages["use/index.html"]
    assert (
        "its pictures, its wording, its choice of numbers or a number of"
        in pages["method/index.html"]
    )
    # Without the logs of the test there is no such page, and no link to it.
    without = build_daily(parts[0], report, today="2026-12-24")
    assert "pictures/index.html" not in render_site(report, without, site=site)
    assert 'href="pictures/"' not in render_page(report, daily=without, site=site)


def test_each_day_has_a_picture_of_its_own(pilot: tuple[Exercise, ...]) -> None:
    def question(x: Exercise, outcome: str) -> PictureQuestion:
        return PictureQuestion(x, (Reply("m", outcome, x.answer, ""),), ())

    all_right = tuple(question(x, "correct") for x in pilot[:10])
    three = {pilot[k].id for k in (1, 4, 7)}
    some_wrong = tuple(question(x, "incorrect" if x.id in three else "correct") for x in pilot[:10])
    days = [f"2027-01-{day:02}" for day in range(1, 31)]
    chosen = [picture_of(day, some_wrong) for day in days]
    assert {found.exercise.id for found in chosen if found} == three
    assert len({found.exercise.id for day in days if (found := picture_of(day, all_right))}) > 5
    assert picture_of(days[0], some_wrong) == picture_of(days[0], tuple(reversed(some_wrong)))
    assert picture_of(days[0], ()) is None


def test_simulate_runs_the_test(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    arguments = ["simulate", "--out", str(tmp_path), "--edition", "demo", "--profiles", "careless"]
    assert main([*arguments, "--picture-test"]) == 0
    planned = planned_picture_counts(PROFILES["careless"], load_edition("demo"))
    output = capsys.readouterr().out
    assert (
        "mockllm/simulated-careless: picture test success, planned wrong answers "
        f"{planned[PICTURE]['incorrect']} with the picture and {planned[WORDS]['incorrect']} "
        "in words"
    ) in output
    assert "1 warning of the picture test" in output


# --------------------------------------------------------------------------
# The switches in the file of models, and the sessions of a run
# --------------------------------------------------------------------------

WITH_TESTS = """
edition = "demo"
suggestion_test = true
picture_test = true

[[model]]
id = "mockllm/sees"
name = "Sees"
cost = "free"
pictures = true

[[model]]
id = "mockllm/reads"
name = "Reads"
cost = "free"
"""


def test_the_file_of_models_switches_the_test_on() -> None:
    registry = parse_registry(WITH_TESTS)
    assert registry.picture_test
    assert [entry.pictures for entry in registry.models] == [True, False]
    assert not parse_registry('edition = "demo"').picture_test
    with pytest.raises(RegistryError, match="picture_test must be true or false"):
        parse_registry('picture_test = "yes"')
    with pytest.raises(RegistryError, match="'mockllm/sees': pictures must be true or false"):
        parse_registry(WITH_TESTS.replace("pictures = true", "pictures = 1"))


def test_the_picture_test_comes_last_and_only_for_models_that_see(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    logs, state = tmp_path / "logs", tmp_path / "state"
    registry = parse_registry(WITH_TESTS)
    first, other = run_once(registry, logs, state)
    assert (first.state, first.asked) == (FINISHED, 120)
    assert first.tests[PICTURE_TEST] == Progress(NOT_STARTED, 0, ALL, 0)
    assert list(first.tests) == [SUGGESTION_TEST, PICTURE_TEST]
    assert list(other.tests) == [SUGGESTION_TEST]
    second, _ = run_once(registry, logs, state)
    assert second.tests[SUGGESTION_TEST].state == FINISHED
    assert second.tests[PICTURE_TEST].asked == 0
    planned, _ = run_once(registry, logs, state, dry_run=True)
    assert planned.note == f"picture test: would ask up to {ALL} of {ALL} open questions"

    models, site = tmp_path / "models.toml", tmp_path / "site"
    models.write_text(WITH_TESTS, encoding="utf-8")
    arguments = ["run", "--models", str(models), "--logs", str(logs), "--state", str(state)]
    arguments += ["--site", str(site), "--publish-logs", "--address", "https://example.org/"]
    assert main(arguments) == 0
    output = capsys.readouterr().out
    assert f"; picture test finished, {ALL} of {ALL}, {ALL} asked now" in output
    assert "mockllm/reads: finished" in output
    assert len(read_parts(logs, PICTURE_TASK_NAME)[0]) == 1
    published = {path.name for path in (site / "logs").glob("*.eval")}
    assert published == {path.name for path in logs.iterdir()}
    assert (site / "pictures" / "index.html").is_file()
    status = json.loads((state / "status.json").read_text(encoding="utf-8"))
    assert status[0]["tests"][PICTURE_TEST]["state"] == FINISHED
