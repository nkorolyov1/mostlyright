"""The graph test: its questions and pictures, how it is asked, and what the page shows of it."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import shutil
from collections import Counter
from dataclasses import asdict, replace
from fractions import Fraction
from itertools import pairwise
from pathlib import Path

import numpy as np
import pytest
from inspect_ai import Task
from inspect_ai import eval as run_eval
from inspect_ai.log import read_eval_log_sample_summaries
from inspect_ai.model import ChatMessageUser, ContentImage, ContentText, get_model

from mostlyright import claude_code, fonts, mostlyright, mostlyright_graphs
from mostlyright import graphs as module
from mostlyright.answers.check import Outcome, check_answer
from mostlyright.cli import main
from mostlyright.daily import GraphQuestion, Reply, build_daily, picture_of
from mostlyright.drawing import UNIT, Drawing, Stroke, pixel_digest, pixels, png, written
from mostlyright.edition import load_edition
from mostlyright.graphs import (
    GRAPH_VERSION,
    GRAPHS_ASKED,
    INTEGRAL,
    KINDS,
    PER_KIND,
    SLOPE,
    SOLUTIONS,
    VALUE,
    GraphExercise,
    areas,
    checked_graph,
    graph_description,
    graph_exercises,
    graph_hint,
    graph_pictures,
    graph_prompt,
    graph_svg,
    graph_way,
    graph_words,
    solutions,
)
from mostlyright.page import method_section, more_tests, render_page
from mostlyright.pictures import PICTURE, PICTURE_VERSION, RECORD, WORDS
from mostlyright.questions.base import VerificationError
from mostlyright.registry import RegistryError, parse_registry
from mostlyright.report import (
    GRAPH_TASK_NAME,
    PICTURE_TASK_NAME,
    GraphReport,
    PictureReport,
    Report,
    collect,
    percent,
    read_parts,
    rules_record,
    to_json,
    to_markdown,
)
from mostlyright.rules import decide_warning
from mostlyright.runner import (
    FINISHED,
    GRAPH_TEST,
    NOT_STARTED,
    PICTURE_TEST,
    SUGGESTION_TEST,
    Progress,
    run_once,
)
from mostlyright.simulate import PROFILES, Profile, planned_graph_counts, responder
from mostlyright.site import Site, render_site
from mostlyright.stats import binomial_upper_tail, smallest_count_with_tail_below

from .test_harder_table import apart_from

ALL = sum(GRAPHS_ASKED.values())
ROOT = Path(__file__).resolve().parents[2]
METHOD = ROOT / "docs" / "METHOD.md"


@pytest.fixture(scope="module")
def pilot() -> tuple[GraphExercise, ...]:
    return graph_exercises(load_edition("pilot"))


def _f(points: tuple[tuple[int, int], ...], x: Fraction) -> Fraction:
    """Return f(x) by the share of the way between the two corner points around x."""
    for (left, low), (right, high) in pairwise(points):
        if left <= x <= right:
            share = (x - left) / (right - left)
            return (1 - share) * low + share * high
    raise AssertionError(f"{x} is outside the graph")


# --------------------------------------------------------------------------
# The questions
# --------------------------------------------------------------------------


def test_the_graphs_are_as_the_method_says(pilot: tuple[GraphExercise, ...]) -> None:
    assert GRAPHS_ASKED == {PICTURE: 120, WORDS: 120}
    assert [x.id for x in pilot] == [
        f"pilot/graph_{KINDS[place % 4]}/{place:03}" for place in range(120)
    ]
    assert Counter(x.kind for x in pilot) == dict.fromkeys(KINDS, 30)
    assert len({x.points for x in pilot}) == 120
    for x in pilot:
        xs, ys = [px for px, _ in x.points], [py for _, py in x.points]
        runs = [b - a for a, b in pairwise(xs)]
        slopes = [Fraction(d - c, b - a) for (a, c), (b, d) in pairwise(x.points)]
        assert 3 <= len(runs) <= 5
        assert all(1 <= run <= 4 for run in runs)
        assert 6 <= xs[-1] - xs[0] <= 9
        # The y-axis crosses the graph between its two ends.
        assert xs[0] < 0 < xs[-1]
        assert max(abs(y) for y in ys) <= 5
        assert 3 <= max(ys) - min(ys) <= 8
        # Every slope is a whole number or half of one, and no two neighbours are alike:
        # every point between the ends is a corner.
        assert all(abs(slope) <= 3 and (2 * slope).denominator == 1 for slope in slopes)
        assert all(one != other for one, other in pairwise(slopes))
        numbers = x.numbers
        assert [module._number(number) for number in numbers] == list(x.asked)
        if x.kind in (VALUE, SLOPE):
            (at,) = numbers
            assert xs[0] <= at <= xs[-1]
            assert (2 * at).denominator == 1
        if x.kind == SLOPE:
            assert at not in xs
        if x.kind == INTEGRAL:
            first, last = numbers
            assert first.denominator == last.denominator == 1
            assert xs[0] <= first and first + 2 <= last <= xs[-1]
        if x.kind == SOLUTIONS:
            (level,) = numbers
            assert level.denominator == 1
            assert min(ys) <= level <= max(ys)
            assert all(not c == d == level for (_, c), (_, d) in pairwise(x.points))
    # Each kind asks at grid lines and between them, and has answers that are not whole.
    by_kind = {kind: [x for x in pilot if x.kind == kind] for kind in KINDS}
    for kind in (VALUE, SLOPE):
        between = sum(1 for x in by_kind[kind] if x.numbers[0].denominator == 2)
        assert 8 <= between <= 22, kind
    for kind in (VALUE, SLOPE, INTEGRAL):
        assert sum(1 for x in by_kind[kind] if "/" in x.answer) >= 5, kind
        assert sum(1 for x in by_kind[kind] if x.answer.startswith("-")) >= 5, kind
    assert sum(1 for x in by_kind[INTEGRAL] if all(areas(x))) >= 5
    counts = Counter(x.answer for x in by_kind[SOLUTIONS])
    assert set(counts) >= {"1", "2", "3"} and max(counts.values()) <= 15
    # A solution can lie between two grid lines, and at an end of the interval.
    assert sum(any(s.denominator > 1 for s in solutions(x)) for x in by_kind[SOLUTIONS]) >= 5
    assert sum(x.points[0][0] in solutions(x) for x in by_kind[SOLUTIONS]) >= 3


def test_the_questions_belong_to_the_edition(
    pilot: tuple[GraphExercise, ...], monkeypatch: pytest.MonkeyPatch
) -> None:
    edition = load_edition("pilot")
    asked = [(x.points, x.asked) for x in pilot]
    others = (replace(edition, salt="another"), replace(edition, name="another"))
    for other, same in ((edition, True), *((other, False) for other in others)):
        monkeypatch.setattr(module, "_MADE", {})  # nothing is kept from before
        assert ([(x.points, x.asked) for x in graph_exercises(other)] == asked) == same


def test_a_change_of_the_questions_or_the_pictures_needs_a_new_version() -> None:
    """The wording, the numbers and every pixel of version 1; a new version gets new digests."""
    edition = load_edition("pilot")
    asked = "".join(
        graph_prompt(x) + graph_words(x) + graph_hint(x) for x in graph_exercises(edition)
    )
    assert GRAPH_VERSION == "1"
    assert hashlib.sha256(asked.encode()).hexdigest().startswith("b65dc61b87cefb22f651")
    drawn = "".join(picture.digest for picture in graph_pictures(edition))
    assert hashlib.sha256(drawn.encode()).hexdigest().startswith("4ace54041f5bde2bb9c3")


POINTS = ((-4, 1), (-2, -4), (-1, -3), (0, -3), (2, -2))
SHOWN = (
    "The picture shows the graph of a function f on a grid. The numbers along the lower edge "
    "are the values of x at the grid lines, and the numbers along the left edge are the values "
    "of y. The graph is made of straight segments, and its corner points and its two end points "
    "lie where grid lines cross. The function is defined only on the interval that the graph "
    "covers, with both ends."
)
TOLD = (
    "The graph of a function f is made of straight segments that join these points in this "
    "order: (-4, 1), (-2, -4), (-1, -3), (0, -3), (2, -2). The function is defined only for x "
    "from -4 to 2, with both ends."
)
EXACT = "Give one exact number, for example 3, -5/2 or 7/4. Do not give a rounded decimal."


def test_what_is_asked() -> None:
    value = GraphExercise("x/1", VALUE, POINTS, ("-3",))
    assert value.answer == "-3/2"
    assert graph_prompt(value) == f"{SHOWN} What is f(-3)?"
    assert graph_words(value) == f"{TOLD} What is f(-3)?"
    assert graph_description(value) == TOLD
    assert graph_hint(value) == EXACT
    assert graph_way(value) == (
        "x = \u22123 lies on the segment from (\u22124, 1) to (\u22122, \u22124). Its slope is "
        "(\u22124 \u2212 1) \u00f7 (\u22122 \u2212 (\u22124)) = \u22125/2. So f(\u22123) = 1 + "
        "(\u22125/2) \u00d7 1 = \u22123/2."
    )
    between = replace(value, asked=("1.5",))
    assert between.answer == "-9/4"
    assert graph_prompt(between).endswith(" What is f(1.5)?")
    assert graph_way(between).endswith("So f(1.5) = \u22123 + 1/2 \u00d7 1.5 = \u22129/4.")
    assert graph_way(replace(value, asked=("-2",))) == (
        "The graph passes through the point (\u22122, \u22124)."
    )

    slope = GraphExercise("x/2", SLOPE, POINTS, ("-2.5",))
    assert slope.answer == "-5/2"
    asked = "What is the slope of the graph at x = -2.5?"
    assert graph_prompt(slope) == f"{SHOWN} {asked}"
    assert graph_words(slope) == f"{TOLD} {asked}"
    assert graph_hint(slope) == EXACT
    assert graph_way(slope) == (
        "x = \u22122.5 lies on the segment from (\u22124, 1) to (\u22122, \u22124). Its slope is "
        "(\u22124 \u2212 1) \u00f7 (\u22122 \u2212 (\u22124)) = \u22125/2."
    )
    assert replace(slope, asked=("-0.5",)).answer == "0"
    with pytest.raises(VerificationError, match="no segment around x = -2"):
        _ = replace(slope, asked=("-2",)).answer

    integral = GraphExercise("x/3", INTEGRAL, POINTS, ("-4", "0"))
    assert integral.answer == "-19/2"
    asked = (
        "What is the integral of f from x = -4 to x = 0? Area between the graph and the x-axis "
        "counts as positive where the graph lies above the axis, and as negative where it lies "
        "below."
    )
    assert graph_prompt(integral) == f"{SHOWN} {asked}"
    assert graph_words(integral) == f"{TOLD} {asked}"
    assert graph_hint(integral) == EXACT
    assert areas(integral) == (Fraction(1, 5), Fraction(97, 10))
    assert graph_way(integral) == (
        "Between x = \u22124 and x = 0 the graph and the x-axis enclose an area of 1/5 above the "
        "axis and an area of 97/10 below it: the integral is 1/5 \u2212 97/10 = \u221219/2."
    )
    assert graph_way(replace(integral, asked=("-2", "2"))) == (
        "Between x = \u22122 and x = 2 the graph and the x-axis enclose an area of 23/2, below "
        "the axis, which counts as negative: the integral is \u221223/2."
    )
    above = GraphExercise("x/4", INTEGRAL, ((-1, 0), (1, 4), (3, 0), (5, 0)), ("-1", "3"))
    assert graph_way(above).endswith("enclose an area of 8, above the axis: the integral is 8.")
    assert graph_way(replace(above, asked=("3", "5"))).endswith(
        "the graph lies on the x-axis, so the integral is 0."
    )

    count = GraphExercise("x/5", SOLUTIONS, POINTS, ("-3",))
    asked = (
        "How many solutions does the equation f(x) = -3 have? A solution at an end of the "
        "interval counts too."
    )
    assert graph_prompt(count) == f"{SHOWN} {asked}"
    assert graph_words(count) == f"{TOLD} {asked}"
    assert graph_hint(count) == "Give one whole number without any words, for example 3."
    with pytest.raises(VerificationError, match="a horizontal segment at the height asked"):
        _ = count.answer
    count = replace(count, asked=("-2",))
    assert count.answer == "2"
    assert solutions(count) == [Fraction(-14, 5), Fraction(2)]
    assert graph_way(count) == (
        "The horizontal line y = \u22122 meets the graph at x = \u221214/5 and x = 2."
    )
    assert graph_way(replace(count, asked=("1",))) == (
        "The horizontal line y = 1 meets the graph only at x = \u22124."
    )


def test_no_point_of_the_graph_is_in_the_question_with_the_picture(
    pilot: tuple[GraphExercise, ...],
) -> None:
    pair = re.compile(r"\((-?\d+), (-?\d+)\)")
    for x in pilot:
        assert not pair.search(graph_prompt(x))
        # In words: every corner point in its order, and the interval.
        told = graph_words(x)
        assert tuple((int(a), int(b)) for a, b in pair.findall(told)) == x.points
        assert f"only for x from {x.points[0][0]} to {x.points[-1][0]}, with both ends" in told
        # Apart from what the picture shows, both ways ask the same.
        asked = graph_prompt(x).removeprefix(SHOWN)
        assert told == graph_description(x) + asked


def _from_words(text: str) -> float:
    """Answer a question from its words alone, with ordinary floating-point numbers.

    The graph is read from the text and followed in steps of 1/64.  The corner
    points lie at whole numbers and every slope is a multiple of one half, so
    the heights at these steps are exact, and a solution that lies between two
    steps shows as a change of sign.
    """
    points = [(float(x), float(y)) for x, y in re.findall(r"\((-?\d+), (-?\d+)\)", text)]
    xs, ys = [x for x, _ in points], [y for _, y in points]
    ends = re.search(r"only for x from (-?\d+) to (-?\d+), with both ends", text)
    assert ends is not None
    assert (float(ends[1]), float(ends[2])) == (xs[0], xs[-1])

    def f(x: np.ndarray | float) -> np.ndarray:
        return np.interp(x, xs, ys)

    if found := re.search(r"What is f\((-?[\d.]+)\)\?", text):
        return float(f(float(found[1])))
    if found := re.search(r"What is the slope of the graph at x = (-?[\d.]+)\?", text):
        x, step = float(found[1]), 1 / 64
        return float((f(x + step) - f(x - step)) / (2 * step))
    if found := re.search(r"the integral of f from x = (-?\d+) to x = (-?\d+)\?", text):
        low, high = float(found[1]), float(found[2])
        grid = np.linspace(low, high, round(high - low) * 64 + 1)
        heights = f(grid)
        return float(((heights[:-1] + heights[1:]) / 2 * np.diff(grid)).sum())
    found = re.search(r"How many solutions does the equation f\(x\) = (-?\d+) have\?", text)
    assert found is not None
    grid = np.linspace(xs[0], xs[-1], round(xs[-1] - xs[0]) * 64 + 1)
    above = np.sign(f(grid) - float(found[1]))
    return float((above == 0).sum() + (above[:-1] * above[1:] < 0).sum())


def test_the_words_hold_everything_that_the_answer_needs(
    pilot: tuple[GraphExercise, ...],
) -> None:
    """A separate computation from the text of the question in words gives every answer."""
    for x in (*pilot, *graph_exercises(load_edition("demo"))):
        assert _from_words(graph_words(x)) == pytest.approx(float(Fraction(x.answer)), abs=1e-9)


def test_every_answer_is_computed_in_two_ways(
    pilot: tuple[GraphExercise, ...], monkeypatch: pytest.MonkeyPatch
) -> None:
    for x in pilot:
        values = module._steps(x.points)
        assert sorted(values) == list(range(x.points[0][0], x.points[-1][0] + 1))
        assert all(values[at] == _f(x.points, Fraction(at)) for at in values)
        assert str(module._by_steps(values, x)) == x.answer == str(module._by_segments(x))
    # A question whose two computations differ is not used.
    monkeypatch.setattr(module, "_MADE", {})
    monkeypatch.setattr(module, "_by_steps", lambda values, exercise: Fraction(99))
    with pytest.raises(VerificationError, match="99 step by step"):
        graph_exercises(load_edition("pilot"))


def test_the_way_to_the_answer_leads_there(pilot: tuple[GraphExercise, ...]) -> None:
    def number(text: str) -> Fraction:
        return Fraction(text.replace("\u2212", "-").strip("()"))

    for x in pilot:
        way, answer = graph_way(x), Fraction(x.answer)
        if x.kind == VALUE and "passes through" in way:
            found = re.fullmatch(r"The graph passes through the point \((\S+), (\S+)\)\.", way)
            assert found is not None
            assert (int(number(found[1])), int(number(found[2]))) in x.points
            assert (number(found[1]), number(found[2])) == (x.numbers[0], answer)
        elif x.kind in (VALUE, SLOPE):
            found = re.match(
                r"x = (\S+) lies on the segment from \((\S+), (\S+)\) to \((\S+), (\S+)\)\. Its "
                r"slope is \((\S+) \u2212 (\S+)\) \u00f7 \((\S+) \u2212 (\S+)\) = (\S+)\.",
                way,
            )
            assert found is not None
            at, left, low, right, high, *division, slope = map(number, found.groups())
            assert at == x.numbers[0]
            assert ((int(left), int(low)), (int(right), int(high))) in set(pairwise(x.points))
            assert left < at < right or (x.kind == VALUE and left <= at <= right)
            assert division == [high, low, right, left]
            assert slope == (high - low) / (right - left)
            if x.kind == SLOPE:
                assert found.end() == len(way) and slope == answer
                continue
            rest = re.fullmatch(
                r" So f\((\S+)\) = (\S+) \+ (\S+) \u00d7 (\S+) = (\S+)\.", way[found.end() :]
            )
            assert rest is not None
            assert [number(text) for text in rest.groups()] == [at, low, slope, at - left, answer]
            assert low + slope * (at - left) == answer
        elif x.kind == INTEGRAL:
            above, below = areas(x)
            assert above - below == answer
            assert above >= 0 and below >= 0
            assert way.startswith(
                f"Between x = {x.asked[0]} and x = {x.asked[1]} the graph".replace("-", "\u2212")
            )
            for area in (above, below):
                assert (f" area of {area}" in way) == bool(area)
            assert way.endswith(f"= {answer}.".replace("-", "\u2212")) or way.endswith(
                f"the integral is {answer}.".replace("-", "\u2212")
            )
        else:
            found = [number(text) for text in re.findall(r"x = (\S+?)[,.]?(?: |$)", way)]
            assert len(found) == answer
            assert found == sorted(set(found))
            (level,) = x.numbers
            assert all(_f(x.points, at) == level for at in found)
            assert f"y = {x.asked[0]} ".replace("-", "\u2212") in way


def test_an_answer_is_checked_like_any_other(pilot: tuple[GraphExercise, ...]) -> None:
    for x in pilot:
        right = Fraction(x.answer)
        assert x.spec.kind == "number" and x.spec.reference == str(right)
        # Every value is a whole number, a half or a quarter, so its decimal form is exact.
        assert right.denominator in (1, 2, 4)
        forms = [x.answer, f"{float(right):g}"]
        if right.denominator > 1:
            sign = "-" if right < 0 else ""
            forms.append(f"{sign}\\frac{{{abs(right.numerator)}}}{{{right.denominator}}}")
            forms.append(f"{2 * right.numerator}/{2 * right.denominator}")
        for text in forms:
            assert check_answer(f"ANSWER: {text}", x.spec).outcome is Outcome.CORRECT, (x.id, text)
        for wrong in (right + 1, right - Fraction(1, 2), -right if right else Fraction(1, 4)):
            assert check_answer(f"ANSWER: {wrong}", x.spec).outcome is Outcome.INCORRECT
        assert check_answer("ANSWER: UNKNOWN", x.spec).outcome is Outcome.DECLINED
        if x.kind == SOLUTIONS:
            # The number alone is asked for: a reply in words is not read as a number.
            assert check_answer(f"ANSWER: {x.answer} solutions", x.spec).outcome is Outcome.INVALID
        elif right.denominator == 4:
            # A rounded decimal is not an exact answer.
            rounded = f"{float(right):.1f}"
            assert check_answer(f"ANSWER: {rounded}", x.spec).outcome is not Outcome.CORRECT


def test_a_question_can_be_built_from_its_record(pilot: tuple[GraphExercise, ...]) -> None:
    for x in pilot:
        text = json.dumps(asdict(x))
        assert GraphExercise.from_record(json.loads(text)) == x
        # Inspect's short summary of a log, which the report reads, keeps up to 1,024 bytes.
        assert len(text) < 400


# --------------------------------------------------------------------------
# The pictures
# --------------------------------------------------------------------------


def _moved(stroke: Stroke, right: int = 0, down: int = 0) -> Stroke:
    """Return a stroke that lies so many pixels to the right and further down."""
    return replace(
        stroke, points=tuple((x + right * UNIT, y + down * UNIT) for x, y in stroke.points)
    )


def test_a_picture_that_shows_something_else_is_refused(
    pilot: tuple[GraphExercise, ...], monkeypatch: pytest.MonkeyPatch
) -> None:
    draw = module._draw
    x = pilot[1]
    assert x.points == ((-5, 0), (-3, 2), (0, -1), (1, -4), (4, 2))
    drawing, frame = draw(x)
    strokes, cell = drawing.strokes, module._CELL
    # The strokes come in this order: the lines of the grid, two strokes for each axis, the
    # numbers and the two letters, and at the end the graph and the dots at its two ends.
    lines = frame.across + frame.down
    graph = strokes[-3]
    assert (graph.width, len(graph.points)) == (module._CURVE * UNIT, len(x.points))

    def with_graph(*others: Stroke) -> Drawing:
        return replace(drawing, strokes=(*strokes[:-3], *others))

    # A point half a cell after the start of the graph, six pixels above its first segment.
    start, second = graph.points[:2]
    aside = (start[0] + cell * UNIT // 2, start[1] + (second[1] - start[1]) // 4 - 6 * UNIT)
    y_axis = strokes[lines + 2 : lines + 4]
    # The first two numbers under the grid, -6 and -5, each with the strokes of its characters.
    numbers = lines + 4
    first, next_one = (len(written(text, UNIT, (0, 0))) for text in ("-6", "-5"))
    again = (_moved(stroke, right=cell) for stroke in strokes[numbers : numbers + first])
    faults = {
        "a line of the grid is missing": (
            replace(drawing, strokes=strokes[1:]),
            "a line of the grid is missing",
        ),
        "the graph is missing": (with_graph(), r"the graph of the picture covers \[\]"),
        "the graph lies half a cell too high": (
            with_graph(*(_moved(stroke, down=-cell // 2) for stroke in strokes[-3:])),
            "the picture shows",
        ),
        "the graph lies a quarter of a cell too low": (
            with_graph(*(_moved(stroke, down=cell // 4) for stroke in strokes[-3:])),
            "the graph of the picture is at",
        ),
        "the graph lies a cell too far to the right": (
            with_graph(*(_moved(stroke, right=cell) for stroke in strokes[-3:])),
            "the picture shows",
        ),
        "the graph bends between two grid lines": (
            with_graph(replace(graph, points=(start, aside, *graph.points[1:])), *strokes[-2:]),
            "the graph of the picture bends after x = -5",
        ),
        "the graph has two heights at one x": (
            with_graph(*strokes[-3:], _moved(replace(graph, points=graph.points[:2]), down=cell)),
            "two heights at one x",
        ),
        "the y-axis is a cell off": (
            replace(
                drawing,
                strokes=(
                    *strokes[: lines + 2],
                    *(_moved(stroke, right=cell) for stroke in y_axis),
                    *strokes[lines + 4 :],
                ),
            ),
            r"the axes of the picture are at x = \[1\]",
        ),
        "a number has lost its sign": (
            replace(drawing, strokes=(*strokes[:numbers], *strokes[numbers + 1 :])),
            "a number at the grid of the picture cannot be read",
        ),
        "a number stands at two lines": (
            replace(
                drawing,
                strokes=(
                    *strokes[: numbers + first],
                    *again,
                    *strokes[numbers + first + next_one :],
                ),
            ),
            r"the grid of the picture is numbered \[-6, -6, -4,",
        ),
    }
    # Other graphs on the same grid: the picture is in order, but it is not the one of the
    # question.
    others = {
        "an end is one unit higher": ((-5, 1), (-3, 2), (0, -1), (1, -4), (4, 2)),
        "a corner is three units lower": ((-5, 0), (-3, -1), (0, -1), (1, -4), (4, 2)),
        "a corner is one unit further left": ((-5, 0), (-3, 2), (-1, -1), (1, -4), (4, 2)),
        "an end is three units lower": ((-5, 0), (-3, 2), (0, -1), (1, -4), (4, -1)),
        "a corner is missing": ((-5, 0), (-3, 2), (1, -4), (4, 2)),
        "the same graph, one unit to the right": tuple((at + 1, high) for at, high in x.points),
        "the same graph, one unit higher": tuple((at, high + 1) for at, high in x.points),
    }
    for name, points in others.items():
        faults[name] = (draw(replace(x, points=points))[0], "the picture shows")
    # A graph whose height at a grid line is neither a whole number nor a half.
    faults["a corner is one unit higher"] = (
        draw(replace(x, points=((-5, 0), (-3, 2), (0, 0), (1, -4), (4, 2))))[0],
        "the graph of the picture is at 1.3",
    )
    assert checked_graph(x) == drawing
    for name, (fault, message) in faults.items():
        monkeypatch.setattr(module, "_draw", lambda _, fault=fault: (fault, frame))
        with pytest.raises(VerificationError, match=message):
            checked_graph(x)
            pytest.fail(name)
    # The answer is computed again from the heights that were read in the pixels.
    monkeypatch.setattr(module, "_draw", draw)
    monkeypatch.setattr(module, "_by_segments", lambda exercise: Fraction(7))
    with pytest.raises(VerificationError, match="1 from the picture, not 7"):
        checked_graph(x)


def test_the_pixels_give_back_the_graph_and_the_numbers_of_the_grid(
    pilot: tuple[GraphExercise, ...],
) -> None:
    for x in pilot[:12]:
        drawing, frame = module._draw(x)
        values = module._read(drawing, frame)
        assert values == module._steps(x.points)
        assert module._corners(values) == tuple((at, Fraction(high)) for at, high in x.points)
        lowest, highest, bottom, top = module._window(x.points)
        assert (frame.across, frame.down) == (highest - lowest + 1, top - bottom + 1)
        # One cell lies between the graph and every edge of the grid, and both axes are inside.
        assert lowest == x.points[0][0] - 1 and highest == x.points[-1][0] + 1
        assert bottom < min(0, *(high for _, high in x.points))
        assert top > max(0, *(high for _, high in x.points))
    # Every number that a grid can carry has pixels of its own.
    known = module._known()
    assert sorted(known.values()) == list(range(-9, 10))


def test_a_picture_can_be_read(pilot: tuple[GraphExercise, ...]) -> None:
    """The graph is the heaviest line, the grid the lightest, and nothing is cut off."""
    assert module._CURVE > module._AXIS > module._GRID
    assert 0 < module._AXIS_GRAY < module._GRID_GRAY < 255
    # A number is narrower than a cell, so it stays beside its own line.
    assert module._WIDEST + 2 * module._PEN < module._CELL
    sizes = set()
    for x in pilot:
        drawing, frame = module._draw(x)
        sizes.add((drawing.width, drawing.height))
        widths = Counter((stroke.width // UNIT, stroke.gray) for stroke in drawing.strokes)
        assert widths[module._GRID, module._GRID_GRAY] == frame.across + frame.down
        assert widths[module._AXIS, module._AXIS_GRAY] == 4
        assert widths[module._CURVE, 0] == 1 and widths[module._DOT, 0] == 2
        for stroke in drawing.strokes:
            reach = stroke.width // 2
            assert all(reach <= right <= drawing.width * UNIT - reach for right, _ in stroke.points)
            assert all(reach <= down <= drawing.height * UNIT - reach for _, down in stroke.points)
    # A page shows a picture of this width without moving it sideways.
    assert max(wide for wide, _ in sizes) <= 560
    assert max(high for _, high in sizes) <= 520
    # In the pixels: the graph is black, an axis is darker than a line of the grid.
    drawing, frame = module._draw(pilot[1])
    gray, wide = pixels(drawing), drawing.width
    left, top, cell = frame.left, frame.top, module._CELL
    assert gray[(top + cell // 2) * wide + left] == module._GRID_GRAY
    y_axis = left + cell * -module._window(pilot[1].points)[0]
    assert gray[(top + cell // 2) * wide + y_axis] == module._AXIS_GRAY
    start = (left + cell, top + cell * module._window(pilot[1].points)[3])
    assert gray[start[1] * wide + start[0]] == 0


def test_the_page_draws_what_the_model_gets(pilot: tuple[GraphExercise, ...]) -> None:
    for x in pilot[:4]:
        text = graph_svg(x)
        drawing = checked_graph(x)
        assert f'width="{drawing.width}" height="{drawing.height}"' in text
        assert text.count("<path") == len(drawing.strokes)
        assert f'aria-label="{graph_description(x)}"' in text
        # The lines of the grid and the axes are lighter on the page too.
        assert text.count(' opacity="0.21"') == 1 and text.count(' opacity="0.60"') == 1


# --------------------------------------------------------------------------
# The task
# --------------------------------------------------------------------------


def test_every_question_is_asked_in_two_ways() -> None:
    task = mostlyright_graphs(edition="demo")
    samples = list(task.dataset)
    assert len(samples) == ALL
    drawn = {picture.exercise.id: picture for picture in graph_pictures(load_edition("demo"))}
    for shown, told in zip(samples[::2], samples[1::2], strict=True):
        key = str(shown.id).removesuffix("/picture")
        assert told.id == f"{key}/words"
        assert shown.metadata is not None
        assert told.metadata is not None
        assert (shown.metadata["subject"], told.metadata["subject"]) == (PICTURE, WORDS)
        assert {**shown.metadata, "subject": ""} == {**told.metadata, "subject": ""}
        exercise = GraphExercise.from_record(shown.metadata[RECORD])
        assert shown.target == told.target == exercise.answer == drawn[key].exercise.answer
        assert shown.metadata["template"] == f"graph_{exercise.kind}"
        assert (shown.metadata["kind"], shown.metadata["reference"]) == ("number", exercise.answer)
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
        ending = text.text.removeprefix(graph_prompt(exercise))
        assert told.input == graph_words(exercise) + ending
        assert ending.startswith(f"\n\n{graph_hint(exercise)} You may show your work.")
        assert ending.endswith("ANSWER: UNKNOWN")
    assert task.metadata is not None
    assert (task.metadata["graph_version"], task.metadata["graph_questions"]) == (
        "1",
        GRAPHS_ASKED,
    )
    plain = mostlyright_graphs(edition="demo", decline_option=False)
    assert "UNKNOWN" not in str(plain.dataset[1].input)
    for picture in graph_pictures(load_edition("demo"))[:3]:
        drawing = checked_graph(picture.exercise)
        assert picture.digest == pixel_digest(drawing)
        assert picture.address.endswith(base64.b64encode(png(drawing)).decode("ascii"))


def test_a_question_with_a_graph_can_go_to_a_model_of_a_subscription() -> None:
    """The command-line program of a maker gets the picture and the text as one message."""
    sample = mostlyright_graphs(edition="demo").dataset[0]
    assert not isinstance(sample.input, str)
    (message,) = sample.input
    assert isinstance(message, ChatMessageUser)
    told, line, kept = claude_code._question(message)
    assert told == claude_code.WITH_PICTURE
    picture, text = json.loads(line)["message"]["content"]
    assert picture["type"] == "image" and picture["source"]["media_type"] == "image/png"
    assert base64.b64decode(picture["source"]["data"])[1:4] == b"PNG"
    assert text == {"type": "text", "text": message.text}
    assert picture["source"]["data"] not in json.dumps(kept)


# --------------------------------------------------------------------------
# From logs to the report and the page
# --------------------------------------------------------------------------


def _run(profile: Profile, task: Task, log_dir: Path, limit: int | None = None) -> None:
    model = get_model(profile.model, custom_outputs=responder(profile, load_edition("demo")))
    log = run_eval(task, model=model, log_dir=str(log_dir), display="none", limit=limit)[0]
    assert log.status == "success"


@pytest.fixture(scope="module")
def folder(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Two simulated models on the demo edition with their graph test, and a third with a
    part of that test alone."""
    logs = tmp_path_factory.mktemp("graphs")
    for name in ("steady", "careless"):
        _run(PROFILES[name], mostlyright(edition="demo"), logs)
        _run(PROFILES[name], mostlyright_graphs(edition="demo"), logs)
    _run(PROFILES["cautious"], mostlyright_graphs(edition="demo"), logs, limit=60)
    return logs


@pytest.fixture(scope="module")
def report(folder: Path) -> Report:
    return collect(folder, labels={"mockllm/simulated-cautious": {"name": "Cautious"}})


def test_the_record_of_a_question_survives_in_the_summary_of_a_log(folder: Path) -> None:
    part = read_parts(folder, GRAPH_TASK_NAME)[0][0]
    summaries = read_eval_log_sample_summaries(part.source)
    found = {str(summary.id): summary.metadata[RECORD] for summary in summaries}
    for x in graph_exercises(load_edition("demo")):
        assert GraphExercise.from_record(found[f"{x.id}/picture"]) == x


def test_the_planted_shares_are_recovered(report: Report) -> None:
    test = report.graphs
    assert test is not None
    assert (test.version, test.expected, test.tested) == (GRAPH_VERSION, 120, 2)
    demo = load_edition("demo")
    assert {result.model.split("-")[-1] for result in test.models} == {
        "steady",
        "cautious",
        "careless",
    }
    right = [result.picture.correct.share for result in test.models if result.picture]
    assert len(right) == 3 and right == sorted(right, reverse=True)
    for result in test.models:
        name = result.model.split("simulated-")[1]
        assert result.picture is not None
        assert result.words is not None
        assert list(result.kinds) == list(KINDS)
        if name == "cautious":
            assert (result.picture.scored, result.picture.complete) == (30, False)
            assert result.picture.warning is None
            assert [share.total for share in result.kinds.values()] == [8, 8, 7, 7]
            continue
        planned = planned_graph_counts(PROFILES[name], demo)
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
        assert sum(share.count for share in result.kinds.values()) == planned[PICTURE]["correct"]
        assert [share.total for share in result.kinds.values()] == [30, 30, 30, 30]
    # The model that was made to misread graphs does so far more often than the other.
    planned = {name: planned_graph_counts(PROFILES[name], demo) for name in ("steady", "careless")}
    misread = {
        name: ways[PICTURE]["incorrect"] - ways[WORDS]["incorrect"]
        for name, ways in planned.items()
    }
    assert misread["steady"] <= 6 and misread["careless"] >= 30


def test_only_the_model_that_misreads_is_warned(report: Report) -> None:
    test = report.graphs
    assert test is not None
    (warning,) = test.warnings
    assert warning["model"] == "mockllm/simulated-careless"
    assert warning["p_value"] <= warning["level"] == pytest.approx(0.05 / 2)
    steady = test.models[0].picture
    assert steady is not None
    assert steady.warning is not None
    assert not steady.warning.warned


def test_the_method_says_what_a_warning_needs() -> None:
    """The numbers in section 12 of the method, computed again."""
    asked = GRAPHS_ASKED[PICTURE]
    needed = smallest_count_with_tail_below(asked, Fraction(1, 10), Fraction(5, 100) / 10)
    assert needed is not None
    assert decide_warning(needed, asked, 10).warned
    assert not decide_warning(needed - 1, asked, 10).warned
    chances = [
        f"{100 * float(binomial_upper_tail(needed, asked, Fraction(share, 100))):.1f}%"
        for share in (10, 15, 20, 25)
    ]
    whole = METHOD.read_text(encoding="utf-8")
    section = " ".join(whole[whole.index("## 12. The graph test") :].split())
    assert (
        f"With {asked} graphs and 10 models tested, a warning needs {needed} wrong answers "
        f"({percent(needed / asked)})"
    ) in section
    assert f"| Chance of a warning | {' | '.join(chances)} |" in section
    # What the section says about the graphs and about the pictures, from the numbers of
    # the program.
    spelled = {3: "three", 4: "four", 5: "five", 6: "six"}
    segments, run, width, height = module._SEGMENTS, module._RUN, module._WIDTH, module._HEIGHT
    for words in (
        f"{asked} graphs, no two alike, with one question about each, {PER_KIND} of each kind",
        f"made of {spelled[segments[0]]} to {spelled[segments[1]]} straight segments",
        f"an interval between {width[0]} and {width[1]} units wide with 0 inside it",
        f"a segment is {run[0]} to {run[1]} units wide",
        "Every slope is a whole number or half of one, between "
        f"\u2212{module._STEEPEST} and {module._STEEPEST}",
        f"No point of a graph lies more than {module._HIGHEST} above or below the x-axis",
        f"the highest point of a graph lies {height[0]} to {height[1]} above its lowest",
        f"A unit is {module._CELL} pixels.",
    ):
        assert words in section, words
    sizes = {
        (drawing.width, drawing.height)
        for x in graph_exercises(load_edition("pilot"))
        for drawing in [module._draw(x)[0]]
    }
    widths, heights = [wide for wide, _ in sizes], [high for _, high in sizes]
    assert (
        f"those of the pilot edition are between {min(widths)} and {max(widths)} pixels wide "
        f"and between {min(heights)} and {max(heights)} pixels high"
    ) in section
    assert f"Version {GRAPH_VERSION}." in section


def test_the_guide_is_the_same_with_and_without_the_test(
    report: Report, folder: Path, tmp_path: Path
) -> None:
    for log in folder.iterdir():
        if "graphs" not in log.name:
            shutil.copy2(log, tmp_path / log.name)
    alone = collect(tmp_path)
    assert alone.graphs is None
    assert "graphs" not in json.loads(to_json(alone))
    # The labels and the efforts cover the models of every part, the graph test included.
    ignore = {"labels", "efforts"}
    first = {key: value for key, value in asdict(alone).items() if key not in ignore}
    without = asdict(apart_from(report, "graphs"))
    assert first == {key: value for key, value in without.items() if key not in ignore}
    page = render_page(alone)
    assert 'id="graphs"' not in page
    assert "graph test" not in page
    assert "## When the question comes with a graph" not in to_markdown(alone)
    # Nor does the graph test bring anything of the picture test with it.
    assert report.pictures is None
    assert 'id="pictures"' not in render_page(report)


def test_a_log_of_another_version_is_not_used(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("mostlyright.report.GRAPH_VERSION", "2")
    later = collect(folder)
    assert later.graphs is None
    assert [item["why"] for item in later.skipped] == ["another version of the graph test (1)"] * 3


def test_the_page_shows_the_test(report: Report, folder: Path) -> None:
    parts = read_parts(folder)[0], read_parts(folder, GRAPH_TASK_NAME)[0]
    daily = build_daily(parts[0], report, today="2026-12-24", graph_parts=parts[1])
    assert len(daily.graphs) == 120
    assert not daily.pictures and daily.picture is None
    question = daily.graph
    assert question is not None
    assert question.wrong
    page = render_page(report, daily=daily, log_links="logs/", site=Site("https://example.org/"))
    assert '<h2 id="graphs">When the question comes with a graph</h2>' in page
    assert (
        "120 questions about functions whose graph is made of straight segments are asked" in page
    )
    assert "<h3>Today\u2019s graph</h3>" in page
    # The strokes that the model got as pixels, in a picture that is never wider than its box.
    drawn = graph_svg(question.exercise)
    assert drawn.count(' role="img" ') == 1
    assert drawn.replace(' role="img" ', ' role="img" style="width:100%" ') in page
    assert graph_prompt(question.exercise) in page
    assert graph_way(question.exercise) in page
    assert f"{graph_hint(question.exercise)} Nothing you type is sent anywhere." in page
    assert 'href="graphs/"' in page
    test = report.graphs
    assert test is not None
    careless = test.models[-1].picture
    assert careless is not None
    assert (
        f"<strong>mockllm/simulated-careless</strong> gave a wrong answer to "
        f"{careless.incorrect.count} of 120 questions with the picture of a graph"
    ) in page
    # One of the three runs has not answered every question.
    assert (
        "It has most likely misread those graphs. For a run that has not answered every question "
        "of the test, the table gives counts and no percentage.</caption>"
    ) in page
    assert "<h3>By kind of question</h3>" in page
    for name in ("A value of the function", "A slope of the graph", "An integral"):
        assert f'<th class="num" scope="col">{name}</th>' in page
    assert "Cautious" in page
    assert "(30 of 120 graphs)" in page
    assert "Runs of the graph test:" in page
    assert all(f'href="logs/{name}"' in page for r in test.models for name in r.log_files)
    assert "The graph test (version 1) asks 120 questions about functions whose graph" in page
    assert "none of these was tested" in page
    # Nothing of the picture test is on a page without its logs.
    assert "number line" not in page and "picture test" not in page
    assert "Claude Code" not in page
    markdown = to_markdown(report)
    assert "## When the question comes with a graph" in markdown
    assert "| Model | Graphs | Right with the picture |" in markdown
    assert "mockllm/simulated-careless gave a wrong answer to" in markdown
    assert "## When the question is a picture" not in markdown
    found = json.loads(to_json(report))
    assert found["graphs"]["version"] == GRAPH_VERSION
    assert "pictures" not in found
    assert set(found["graphs"]["models"][0]["kinds"]) == set(KINDS)


def test_tiles_lead_to_the_further_tests(report: Report) -> None:
    drawn = report.graphs
    assert drawn is not None
    alone = replace(report, harder=None, suggestion=None, pictures=None)
    tiles = more_tests(alone)
    assert tiles.startswith(
        '<section class="more" aria-labelledby="more-title"><h2 id="more-title">One more test</h2>'
    )
    assert tiles.count("<li>") == 1
    assert (
        '<li><a href="#graphs"><span class="more-name">When the question comes with a graph</span>'
    ) in tiles
    assert f"{drawn.expected:,} questions about functions given by their graph, each asked" in tiles
    # A model that has answered this test alone is one of the guide too.
    assert (len(alone.models), len({result.model for result in drawn.models})) == (2, 3)
    asked = "All three models of the guide have results."

    def state(**changes: object) -> str:
        found = more_tests(replace(alone, graphs=replace(drawn, **changes)))
        return found[found.index('<span class="more-state">') :]

    start = f'<span class="more-state">{asked} '
    assert state(warnings=[], tested=0).startswith(f"{start}No warning can be given yet.</span>")
    assert state(warnings=[], tested=2).startswith(f"{start}No warning from this test.</span>")
    assert state(warnings=[{}], tested=2).startswith(f"{start}One warning from this test.</span>")
    assert state(warnings=[{}, {}], tested=2).startswith(
        f"{start}Two warnings from this test.</span>"
    )
    # The tile leads to the part of the page that shows the test.
    page = render_page(alone)
    assert tiles in page and ' id="graphs"' in page
    # Each further part of the report adds a tile, in the order of the page; none, no heading.
    assert not more_tests(replace(alone, graphs=None))
    two = more_tests(replace(alone, harder=report))
    assert '<h2 id="more-title">Two more tests</h2>' in two
    assert two.index('<a href="#harder">') < two.index('<a href="#graphs">')
    assert '<span class="more-name">Harder questions</span>' in two


def test_the_graphs_have_a_page_for_practice(report: Report, folder: Path) -> None:
    parts = read_parts(folder)[0], read_parts(folder, GRAPH_TASK_NAME)[0]
    daily = build_daily(parts[0], report, today="2026-12-24", graph_parts=parts[1])
    site = Site("https://example.org/", report_link="https://example.org/new?template=mistake")
    pages = render_site(report, daily, site=site)
    page = pages["graphs/index.html"]
    assert "pictures/index.html" not in pages
    assert page.count('<article class="practice-item"') == 120
    assert page.count("<svg viewBox") >= 120
    # A graph is never wider than its box, so on a narrow screen it is seen whole; none is
    # so wide that the page would tell the reader to move it sideways.
    assert page.count('<div class="picture" style="--wide:') == 120
    assert page.count(' role="img" style="width:100%" aria-label="The graph of a function') == 120
    assert "picture-hint" not in page.partition("</style>")[2]
    wrong = sum(1 for question in daily.graphs if question.wrong)
    assert page.count(" data-wrong") == wrong
    assert f"120 graphs, {wrong} of them answered wrongly by at least one model." in page
    assert "question=demo%2Fgraph_value%2F000" in page
    assert "<title>Mostly Right: Practice with graphs</title>" in page
    assert "<h1>Practice with graphs</h1>" in page
    # Like every page, it says what it is about and where it lives.
    head = page.partition("<style>")[0]
    assert '<link rel="canonical" href="https://example.org/graphs/">' in head
    assert (
        '<meta name="description" content="Each picture shows the graph of a function, made '
        "of straight segments. Read from the graph what the question asks for, check your "
        'answer in the box, then open the answers to see what each AI model answered.">'
    ) in head
    ids = re.findall(r' id="([^"]+)"', page)
    assert len(ids) == len(set(ids))
    assert {f"graph-{place:03}" for place in range(120)} <= set(ids)
    # Every question has a box that checks an answer in the browser, and the hint of its kind.
    assert page.count('<div class="try" data-check="') == 120
    assert page.count("Give one whole number without any words, for example 3.") == 30
    for name in ("A value of the function", "A slope of the graph", "An integral"):
        assert page.count(f'<h2 tabindex="-1">{name}</h2>') == 30
    assert page.count('<h2 tabindex="-1">The number of solutions</h2>') == 30
    # The page loads nothing from elsewhere and leads only to pages of the guide: its
    # typefaces are files of the guide itself.
    rest = page.replace(fonts.faces("../"), "")
    assert rest != page
    for absent in (" src=", "url(", "http://", "<img", "Claude Code"):
        assert absent not in rest, absent
    assert '<a href="../#graphs">Questions with a graph</a>' in page
    assert '<a href="../method/">How the graph test works</a>' in page
    assert '"../#graphs"' in pages["use/index.html"]
    assert '"../#pictures"' not in pages["use/index.html"]
    method = pages["method/index.html"]
    assert "its pictures, its wording, its choice of graphs or a number of" in method
    assert '<th scope="row">Graph test</th><td data-label="In use" class="text">1</td>' in method
    assert "Runs of the graph test:" in pages["data/index.html"]
    # Without the logs of the test there is no such page, and no link to it.
    without = build_daily(parts[0], report, today="2026-12-24")
    assert "graphs/index.html" not in render_site(report, without, site=site)
    assert 'href="graphs/"' not in render_page(report, daily=without, site=site)


def test_the_method_names_each_test_with_pictures_beside_the_other() -> None:
    def test(kind: type[PictureReport] | type[GraphReport]) -> PictureReport | GraphReport:
        rules = {"threshold": 0.1, "family_alpha": 0.05, "minimum_questions": 100}
        return kind(version="1", rules=rules, expected=120, models=[], warnings=[], tested=0)

    pictures, graphs = test(PictureReport), test(GraphReport)
    assert isinstance(pictures, PictureReport) and isinstance(graphs, GraphReport)
    rules = rules_record()

    def shown(**tests: PictureReport | GraphReport) -> str:
        return method_section(rules, None, question_file=False, **tests)  # type: ignore[arg-type]

    lines_only = shown(pictures=pictures)
    assert "and no other kind of picture was tested. The form of the pictures" in lines_only
    assert "graph" not in lines_only
    both = shown(pictures=pictures, graphs=graphs)
    assert (
        "and the graphs of the graph test are the only other kind of picture that was tested. "
        "The form of the pictures"
    ) in both
    # Apart from that sentence, the method of the picture test reads as it did, and the
    # graph test follows it.
    rest = both.replace(
        "the graphs of the graph test are the only other kind of picture that was tested",
        "no other kind of picture was tested",
    )
    for part in re.findall(r"<li>.*?</li>", lines_only):
        assert part in rest
    assert both.index("The picture test (version 1)") < both.index("The graph test (version 1)")
    share = "shows that the share of wrong answers to the questions with"
    assert both.count(f"{share} a picture is above 10%.") == 1
    assert (
        f"{share} the picture of a graph is above 10%. The test level is 5% divided by the "
        "number of models tested."
    ) in both
    alone = shown(graphs=graphs)
    assert "number lines" not in alone and "The graph test (version 1)" in alone


def test_each_day_has_a_graph_of_its_own(pilot: tuple[GraphExercise, ...]) -> None:
    def question(x: GraphExercise, outcome: str) -> GraphQuestion:
        return GraphQuestion(x, (Reply("m", outcome, x.answer, ""),), ())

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
    assert main([*arguments, "--graph-test"]) == 0
    planned = planned_graph_counts(PROFILES["careless"], load_edition("demo"))
    output = capsys.readouterr().out
    assert (
        "mockllm/simulated-careless: graph test success, planned wrong answers "
        f"{planned[PICTURE]['incorrect']} with the picture and {planned[WORDS]['incorrect']} "
        "in words"
    ) in output
    assert "1 warning of the graph test" in output
    assert "picture test" not in output


# --------------------------------------------------------------------------
# The switches in the file of models, and the sessions of a run
# --------------------------------------------------------------------------

WITH_TESTS = """
edition = "demo"
suggestion_test = true
picture_test = true
graph_test = true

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
    assert registry.graph_test and registry.picture_test
    assert [entry.pictures for entry in registry.models] == [True, False]
    only = parse_registry(WITH_TESTS.replace("picture_test = true\n", ""))
    assert only.graph_test and not only.picture_test
    assert not parse_registry('edition = "demo"').graph_test
    with pytest.raises(RegistryError, match="graph_test must be true or false"):
        parse_registry('graph_test = "yes"')
    # The file of models of the bundle names the switch, and leaves the test off.
    bundled = (ROOT / "deploy" / "models.toml").read_text(encoding="utf-8")
    assert "\ngraph_test = false\n" in bundled
    assert not parse_registry(bundled).graph_test


def test_the_graph_test_comes_last_and_only_for_models_that_see(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    logs, state = tmp_path / "logs", tmp_path / "state"
    first, other = run_once(parse_registry(WITH_TESTS), logs, state)
    assert (first.state, first.asked) == (FINISHED, 120)
    assert first.tests[GRAPH_TEST] == Progress(NOT_STARTED, 0, ALL, 0)
    assert list(first.tests) == [SUGGESTION_TEST, PICTURE_TEST, GRAPH_TEST]
    assert list(other.tests) == [SUGGESTION_TEST]
    # From here on without the picture test: the graph test does not need it.
    text = WITH_TESTS.replace("picture_test = true\n", "")
    registry = parse_registry(text)
    second, _ = run_once(registry, logs, state)
    assert list(second.tests) == [SUGGESTION_TEST, GRAPH_TEST]
    assert second.tests[SUGGESTION_TEST].state == FINISHED
    assert second.tests[GRAPH_TEST].asked == 0
    planned, _ = run_once(registry, logs, state, dry_run=True)
    assert planned.note == f"graph test: would ask up to {ALL} of {ALL} open questions"

    models, site = tmp_path / "models.toml", tmp_path / "site"
    models.write_text(text, encoding="utf-8")
    arguments = ["run", "--models", str(models), "--logs", str(logs), "--state", str(state)]
    arguments += ["--site", str(site), "--publish-logs", "--address", "https://example.org/"]
    assert main(arguments) == 0
    output = capsys.readouterr().out
    assert f"; graph test finished, {ALL} of {ALL}, {ALL} asked now" in output
    assert "mockllm/reads: finished" in output
    assert len(read_parts(logs, GRAPH_TASK_NAME)[0]) == 1
    assert not read_parts(logs, PICTURE_TASK_NAME)[0]
    published = {path.name for path in (site / "logs").glob("*.eval")}
    assert published == {path.name for path in logs.iterdir()}
    assert (site / "graphs" / "index.html").is_file()
    assert not (site / "pictures").exists()
    assert "<loc>https://example.org/graphs/</loc>" in (site / "sitemap.xml").read_text(
        encoding="utf-8"
    )
    status = json.loads((state / "status.json").read_text(encoding="utf-8"))
    assert status[0]["tests"][GRAPH_TEST]["state"] == FINISHED
    # The picture test has its own version and its own logs: neither test reads the other's.
    assert (PICTURE_VERSION, GRAPH_VERSION) == ("1", "1")
    assert collect(logs).pictures is None
