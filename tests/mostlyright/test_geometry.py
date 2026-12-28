"""The questions of plane and solid geometry: every answer is one exact number."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path

import pytest
import sympy as sp
from mpmath import mp

from mostlyright.answers.check import Outcome, check_answer
from mostlyright.cli import main
from mostlyright.edition import (
    build_edition,
    load_edition,
    load_geometry_edition,
    template_order,
    write_edition,
)
from mostlyright.prng import Rng
from mostlyright.questions import (
    GEOMETRY_GENERATOR_VERSION,
    GEOMETRY_TEMPLATES,
    HARDER_TEMPLATES,
    TEMPLATES,
    UNIT_TEMPLATES,
    Question,
    make_question,
    subjects_of,
    wrong_answers,
)
from mostlyright.questions.base import Retry, VerificationError
from mostlyright.questions.geometry import plane, solid, tools
from mostlyright.simulate import PROFILES, planned_counts, planned_reply

from .geometry_solver import _is_simple, area, solve, value

ALL_TEMPLATES = sorted(GEOMETRY_TEMPLATES)
SUBJECTS = ["plane_geometry", "solid_geometry"]


def _questions(subject: str, name: str, count: int, edition: str = "tests") -> list[Question]:
    found: list[Question] = []
    for index in range(count):
        found.append(
            make_question(
                subject,
                name,
                index,
                edition=edition,
                avoid={question.prompt for question in found},
                generator=GEOMETRY_GENERATOR_VERSION,
            )
        )
    return found


def _check_questions(questions: list[Question]) -> None:
    for question in questions:
        key, prompt, spec = question.id, question.prompt, question.spec()
        assert question.kind == "number", key
        assert " against " in question.verified, key
        # One question, at the end, and no picture that a reader does not have.
        assert prompt.count("?") == 1 and prompt.endswith("?"), key
        assert not re.search(r"\b([Ff]igure|[Dd]iagram|[Pp]icture|shown|below:)", prompt), key
        # No unit of measurement, no decimal, no article before a number, no doubled space.
        assert not re.search(r"\d ?(cm|mm|km|m|metres?|units?)\b", prompt), key
        assert not re.search(r"\d\.\d|\b[Aa]n? [0-9]|  |\n", prompt), key
        assert prompt.count("$") % 2 == 0, key
        # The answer: rational numbers, square roots and pi, above zero, and nothing else.
        assert re.fullmatch(r"(sqrt|pi|[0-9]|[-+*/() ])+", question.answer), (key, question.answer)
        wanted = value(question.answer)
        assert wanted > 0, key
        # A third computation, from the text alone, which also refuses what cannot be drawn.
        assert solve(prompt) == pytest.approx(wanted, rel=1e-7), (key, prompt)
        for text in (question.answer, f"${question.answer_latex}$", f"x = {question.answer}"):
            verdict = check_answer(f"ANSWER: {text}", spec)
            assert (verdict.outcome, verdict.reason) == (Outcome.CORRECT, "equal"), (key, text)
        for wrong in wrong_answers(question):
            verdict = check_answer(f"ANSWER: {wrong}", spec)
            assert verdict.outcome is Outcome.INCORRECT, (key, wrong, verdict.detail)
        # A decimal is no exact answer, unless the answer is a short decimal itself.
        if "sqrt" in question.answer or "pi" in question.answer:
            verdict = check_answer(f"ANSWER: {wanted:.6f}", spec)
            assert (verdict.outcome, verdict.reason) == (Outcome.INVALID, "not_exact"), key
        assert check_answer("ANSWER: UNKNOWN", spec).outcome is Outcome.DECLINED


def test_geometry_has_two_subjects_with_six_types_each_with_names_of_their_own() -> None:
    assert subjects_of(GEOMETRY_GENERATOR_VERSION) == SUBJECTS
    names = [name for _, name in GEOMETRY_TEMPLATES]
    assert len(names) == len(set(names)) == 12
    assert not set(names) & {name for _, name in [*TEMPLATES, *HARDER_TEMPLATES, *UNIT_TEMPLATES]}
    order = template_order(GEOMETRY_GENERATOR_VERSION)
    assert [subject for subject, _ in order] == [SUBJECTS[0]] * 6 + [SUBJECTS[1]] * 6
    assert [name for _, name in order[:6]] == sorted(name for _, name in order[:6])


@pytest.mark.parametrize(("subject", "name"), ALL_TEMPLATES)
def test_every_type_gives_twenty_different_questions_at_each_level(subject: str, name: str) -> None:
    """Sixty questions of a type, as an edition draws them: each is checked in every way."""
    questions = _questions(subject, name, 60)
    assert len({question.prompt for question in questions}) == 60
    assert Counter(question.level for question in questions) == {1: 20, 2: 20, 3: 20}
    assert [question.level for question in questions[:6]] == [1, 2, 3, 1, 2, 3]
    assert len({question.answer for question in questions}) >= 50
    _check_questions(questions)


def test_the_published_edition_passes_every_check_and_is_solved_again_from_its_text() -> None:
    """The 360 questions of the first edition, as a model is asked them."""
    edition = load_geometry_edition("geometry-2026-12")
    assert len(edition.questions) == 360
    _check_questions(list(edition.questions))


def test_a_question_does_not_depend_on_the_run_but_on_the_edition_and_its_salt() -> None:
    def make(edition: str = "tests", salt: str = "") -> Question:
        return make_question(
            "plane_geometry",
            "triangle_measures",
            4,
            edition=edition,
            salt=salt,
            generator="geometry-0.1",
        )

    assert make() == make()
    assert make().id == "tests/plane_geometry/triangle_measures/004"
    assert len({make().prompt, make("other").prompt, make(salt="beacon").prompt}) == 3
    assert Question.from_record(make().to_record()) == make()
    assert set(make().to_record()) == set(load_edition("demo").questions[0].to_record())


def test_an_edition_of_the_set_is_built_written_read_and_verified(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    edition = build_edition(
        "geometry-test", per_template=3, salt="t", generator=GEOMETRY_GENERATOR_VERSION
    )
    assert (edition.name, edition.salt, edition.per_template) == ("geometry-test", "t", 3)
    assert edition.generator_version == GEOMETRY_GENERATOR_VERSION == "geometry-0.1"
    assert {key: len(found) for key, found in edition.by_subject().items()} == dict.fromkeys(
        SUBJECTS, 18
    )
    assert len({question.prompt for question in edition.questions}) == 36
    _check_questions(list(edition.questions))
    path = tmp_path / "geometry-test.jsonl"
    write_edition(edition, path)
    assert load_edition(str(path)) == edition
    assert main(["verify-edition", str(path)]) == 0
    assert "identical" in capsys.readouterr().out
    # The same name and salt give the same questions, and another salt gives others.
    again = build_edition("geometry-test", per_template=3, salt="t", generator="geometry-0.1")
    other = build_edition("geometry-test", per_template=3, salt="u", generator="geometry-0.1")
    assert again == edition
    assert other.sha256 != edition.sha256
    assert not {q.prompt for q in other.questions} & {q.prompt for q in edition.questions}


def test_simulated_models_answer_the_questions_as_planned() -> None:
    edition = build_edition("geometry-sim", per_template=6, salt="s", generator="geometry-0.1")
    for profile in PROFILES.values():
        counts: Counter[tuple[str, str]] = Counter()
        for question in edition.questions:
            planned, reply = planned_reply(profile, question)
            verdict = check_answer(reply, question.spec())
            assert verdict.outcome.value == planned, (profile.name, question.id, reply)
            counts[question.subject, planned] += 1
        assert counts == {
            (subject, outcome): count
            for subject, row in planned_counts(profile, edition).items()
            for outcome, count in row.items()
            if count
        }


# --------------------------------------------------------------------------
# What cannot be
# --------------------------------------------------------------------------

_CONE = (
    "A right circular cone has a base of radius {}, and the distance from its apex $S$ to each "
    "point on the circle of the base is {}. A path on the lateral surface starts at a point $A$ "
    "on the circle of the base, goes once around the cone and ends at $A$. What is the least "
    "possible length of such a path?"
)


@pytest.mark.parametrize(
    ("possible", "impossible"),
    [
        (  # a triangle needs each side shorter than the two others together
            "Triangle $ABC$ has sides $AB = 3$, $BC = 4$ and $CA = 5$. What is the area of the "
            "triangle?",
            "Triangle $ABC$ has sides $AB = 3$, $BC = 4$ and $CA = 8$. What is the area of the "
            "triangle?",
        ),
        (  # a tangent comes from a point outside the circle
            "A circle has radius 3. The point $P$ is at distance 5 from its centre. A tangent "
            "from $P$ touches the circle at $T$. What is the length of $PT$?",
            "A circle has radius 5. The point $P$ is at distance 3 from its centre. A tangent "
            "from $P$ touches the circle at $T$. What is the length of $PT$?",
        ),
        (  # a chord is shorter than the diameter
            "A circle has radius 5. A chord of it lies at distance 3 from the centre. What is "
            "the length of the chord?",
            "A circle has radius 5. A chord of it lies at distance 5 from the centre. What is "
            "the length of the chord?",
        ),
        (  # around a wide cone the shortest path goes over the apex
            _CONE.format(1, 4),
            _CONE.format(1, 2),
        ),
        (  # the edges of a pyramid are longer than the radius of its base
            "A regular square pyramid has a base with side 6, and each of its lateral edges has "
            "length 5. What is the volume of the pyramid?",
            "A regular square pyramid has a base with side 6, and each of its lateral edges has "
            "length 4. What is the volume of the pyramid?",
        ),
        (  # two balls have a common part only when neither holds the other
            "Two balls have radii 3 and 6, and their centres are 8 apart. What is the volume "
            "of the region that lies inside both balls?",
            "Two balls have radii 3 and 6, and their centres are 2 apart. What is the volume "
            "of the region that lies inside both balls?",
        ),
    ],
)
def test_the_program_that_solves_the_text_refuses_what_cannot_be_drawn(
    possible: str, impossible: str
) -> None:
    assert solve(possible) > 0
    with pytest.raises((AssertionError, ValueError)):
        solve(impossible)


def test_the_program_that_solves_the_text_knows_every_question_by_one_rule() -> None:
    with pytest.raises(LookupError, match="0 rules"):
        solve("What is the length of a side?")


def test_the_generator_refuses_what_makes_no_good_question() -> None:
    # A flat triangle cannot be told from a segment.
    assert tools.triangle_like(3, 4, 5) and tools.triangle_like(9, 5, 5)
    assert not tools.triangle_like(10, 5, 5) and not tools.triangle_like(19, 10, 10)
    assert all(tools.triangle_like(*sides) for sides in tools.HERONIAN)
    assert all(tools.heron(*sides).is_Integer for sides in tools.HERONIAN)
    # An answer is short, above zero, and has no root inside a root.
    root = sp.sqrt
    for good in (sp.pi, sp.Rational(7, 3), 6 * root(2), 4 * sp.pi - 4, root(2) + root(3)):
        assert tools.settled(good) == good
    assert tools.settled(root(3 + 2 * root(2))) == 1 + root(2)
    assert tools.settled(root(196 + sp.pi**2)) == root(196 + sp.pi**2)
    for bad in (
        sp.Integer(0),
        sp.Integer(-2),
        root(2) - 2,
        root(5 + root(2)),
        root(1501),
        sp.Integer(100001),
        sp.Rational(1, 501),
        sp.acos(sp.Rational(1, 3)),
        1 + root(2) + root(3) + root(5) + root(7),
        root(3 + sp.pi),
    ):
        with pytest.raises(Retry):
            tools.settled(bad)
    # A kind of exercise whose numbers never work out is given up, and another one is drawn.

    def never(rng: Rng) -> tools.Draft:
        raise Retry

    with pytest.raises(Retry):
        tools.drawn(Rng("tests"), (never,))


def test_known_shortest_paths_on_a_box_are_found() -> None:
    # The spider and the fly of Dudeney: a room of 30 by 12 by 12, and a path over five faces.
    spider, fly, room = (0, 6, 11), (30, 6, 1), (30, 12, 12)
    least, _ = solid._on_box(solid._whole(*spider), solid._whole(*fly), solid._whole(*room))
    assert least == 40**2
    # On a box of 1 by 1 by 2 the opposite corner is not the farthest point of the surface.
    box, corner = solid._whole(1, 1, 2), solid._whole(0, 0, 0)
    assert solid._on_box(corner, solid._whole(1, 1, 2), box)[0] == 8
    # The program of the tests, written apart, finds the same two.
    room_text = (
        "A room is a rectangular box, 30 long, 12 wide and 12 high. A spider sits on an end wall "
        "and 1 below the ceiling. A fly sits on the other and 1 above the floor. How far is it?"
    )
    assert solve(room_text) == pytest.approx(40)


def test_a_path_on_a_box_is_no_straight_strip() -> None:
    assert solid._bent(Fraction(193)) == sp.sqrt(193)
    # Over an edge, 6 + 1 along a line with one coordinate in common.
    box = solid._whole(12, 7, 9)
    least, _ = solid._on_box(solid._whole(6, 3, 0), solid._whole(12, 3, 1), box)
    assert least == 49
    for plain in (least, Fraction(225), Fraction(25, 4)):
        with pytest.raises(Retry):
            solid._bent(plain)
    found = 0
    for question in _questions("solid_geometry", "shortest_paths_on_surfaces", 180, "strips"):
        if "It may use all six faces" in question.prompt:
            assert "sqrt" in question.answer, question.id
            found += 1
    assert found > 40


#: The ends of the edges of a cube with edges of length 6 that the next test names.
_EDGE = {
    "AA_1": ((0, 0, 0), (0, 0, 6)),
    "BB_1": ((6, 0, 0), (6, 0, 6)),
    "DD_1": ((0, 6, 0), (0, 6, 6)),
    "BC": ((6, 0, 0), (6, 6, 0)),
    "B_1C_1": ((6, 0, 6), (6, 6, 6)),
}


def _section_through(*places: tuple[str, int]) -> None:
    """Put the plane through points of a cube, each on an edge, to the rules of the draws."""
    points = [tools.along(*_EDGE[name], Fraction(far, 6)) for name, far in places]
    solid._telling(solid._through(points), [_EDGE[name] for name, _ in places])


def test_a_section_never_holds_the_whole_edge_of_a_named_point() -> None:
    _section_through(("AA_1", 2), ("DD_1", 4), ("BC", 3))
    for places in (
        # Two points at one height: the plane holds BC, wherever the third point lies on it.
        (("AA_1", 3), ("DD_1", 3), ("BC", 2)),
        # Two points, one above the other: the plane holds AA_1.
        (("BC", 2), ("B_1C_1", 2), ("AA_1", 5)),
    ):
        with pytest.raises(Retry):
            _section_through(*places)


def test_every_number_of_a_section_of_a_box_decides_its_area() -> None:
    found = 0
    for question in _questions("solid_geometry", "sections_of_solids", 90, "every-number"):
        if "by the plane $KLM$" not in question.prompt:
            continue
        found += 1
        # Three times as large, so that there is room to move a point by one.
        large = re.sub(r"(length |= )(\d+)", lambda m: f"{m[1]}{3 * int(m[2])}", question.prompt)
        whole = solve(large)
        assert whole == pytest.approx(9 * value(question.answer)), question.id
        for name in "KLM":
            moved = re.sub(rf"({name} = )(\d+)", lambda m: f"{m[1]}{int(m[2]) + 1}", large)
            assert moved != large
            assert solve(moved) != pytest.approx(whole, rel=1e-9), (question.id, name)
    assert found > 30


def test_a_section_is_never_parallel_to_a_face() -> None:
    _section_through(("AA_1", 2), ("BB_1", 2), ("DD_1", 3))
    with pytest.raises(Retry):
        _section_through(("AA_1", 2), ("BB_1", 2), ("DD_1", 2))


def test_a_least_value_lies_inside_its_interval() -> None:
    with mp.workdps(40):
        assert abs(tools.extreme(lambda x: (x - 1) ** 2 + 3, 0, 5) - 3) < mp.mpf(10) ** -20
        assert abs(tools.extreme(lambda x: x * (4 - x), 0, 4, largest=True) - 4) < 1e-20
        with pytest.raises(VerificationError, match="end of the interval"):
            tools.extreme(lambda x: x, 0, 1)
        with pytest.raises(VerificationError, match="differ"):
            tools.nearly(1, mp.mpf("1.000000000001"))


def test_the_solver_allows_the_flattest_triangle_that_is_drawn() -> None:
    text = (
        "The three medians of a triangle have lengths 13, 7 and 18. "
        "What is the area of the triangle?"
    )
    # Heron with 19, 6, 12 and 1, and four thirds of it.
    assert solve(text) == pytest.approx(4 / 3 * math.sqrt(19 * 6 * 12 * 1))


def test_the_solver_tells_a_simple_polygon_from_a_crossed_one() -> None:
    # Two sides on one line that do not touch each other.
    notched = [-6 - 4j, -8 - 4j, -9 - 6j, 1 - 4j, -3 - 4j, -5 - 3j]
    assert _is_simple(notched)
    assert area(notched) == pytest.approx(10.5)
    # Two sides on one line that overlap, and two that cross.
    assert not _is_simple([0j, 4 + 0j, 4 + 2j, 6 + 0j, 2 + 0j, 2 - 2j])
    assert not _is_simple([0j, 2 + 2j, 2 + 0j, 2j])


# --------------------------------------------------------------------------
# What is too easy for its level
# --------------------------------------------------------------------------

_SIDES = re.compile(r"sides \$AB = (\d+)\$, \$BC = (\d+)\$ and \$CA = (\d+)\$")


def _drafts(kind: Callable[[Rng], tools.Draft], tries: int) -> list[tools.Draft]:
    """Return what one kind of exercise makes in a number of tries, without its check."""
    found = []
    for index in range(tries):
        try:
            found.append(kind(Rng("easy", kind.__name__, index)))
        except Retry:
            continue
    return found


def _numbers(draft: tools.Draft) -> list[int]:
    return [int(text) for text in re.findall(r"\d+", draft.prompt)]


def test_right_triangles_are_told_from_the_others() -> None:
    assert tools.has_right_angle(5, 3, 4) and tools.has_right_angle(12, 13, 5)
    assert not tools.has_right_angle(5, 5, 6) and not tools.has_right_angle(13, 14, 15)


def test_no_triangle_given_by_its_sides_has_a_right_angle_above_level_one() -> None:
    found: Counter[tuple[int, bool]] = Counter()
    for subject, name in ALL_TEMPLATES:
        template = GEOMETRY_TEMPLATES[subject, name]
        for level in (1, 2, 3):
            for index in range(150):
                try:
                    draft = template(Rng("sides", name, level, index), level)
                except Retry:
                    continue
                for three in _SIDES.findall(draft.prompt):
                    right = tools.has_right_angle(*map(int, three))
                    assert level == 1 or not right, draft.prompt
                    found[level, right] += 1
    # Level 1 keeps them, and the other levels have many triangles to look at.
    assert found[1, True] > 10
    assert found[2, False] > 50 and found[3, False] > 100


def test_a_parallelogram_is_no_rhombus_and_holds_no_right_triangle() -> None:
    drafts = _drafts(plane._parallelogram, 400)
    assert len(drafts) > 200
    for draft in drafts:
        one, two, diagonal = _numbers(draft)
        assert one != two, draft.prompt
        assert not tools.has_right_angle(one, two, diagonal), draft.prompt


def test_the_circle_in_a_square_corner_has_two_numbers_and_lies_in_the_square() -> None:
    drafts = [d for d in _drafts(plane._in_a_corner, 400) if "square" in d.prompt]
    assert len(drafts) > 80
    for draft in drafts:
        side, radius = _numbers(draft)
        assert side != radius and side <= 2 * radius and 4 * radius <= 5 * side, draft.prompt
        assert 0 < solve(draft.prompt) <= side / 2
        with mp.workdps(50):
            assert draft.verify()
    text = (
        "The square $ABCD$ has side 10. A circle inside the square touches the sides $BC$ and "
        "$CD$ and is externally tangent to the circle with centre $A$ and radius {}. What is the "
        "radius of the circle inside the square?"
    )
    assert solve(text.format(8)) == pytest.approx(28 - 18 * math.sqrt(2))
    with pytest.raises(AssertionError):
        solve(text.format(10))


def test_no_answer_on_hexagons_or_chords_is_a_number_of_the_question() -> None:
    hexagons = [d for d in _drafts(plane._regular, 1500) if "hexagon" in d.prompt]
    assert len(hexagons) > 60
    for draft in hexagons:
        both = "circumscribed" in draft.prompt and re.search(r"\bside\b", draft.prompt)
        assert not both, draft.prompt
    for kind in (plane._two_chords, plane._chord_of_known_length):
        drafts = _drafts(kind, 400)
        assert len(drafts) > 100
        for draft in drafts:
            answer = solve(draft.prompt)
            assert all(abs(answer - given) > 1e-6 for given in _numbers(draft)), draft.prompt


def test_the_plain_paths_between_neighbouring_faces_are_made_rare() -> None:
    plain: Counter[bool] = Counter()
    for draft in _drafts(solid._between_faces, 1200):
        box = tuple(Fraction(n) for n in re.findall(r"\\le [xyz] \\le (\d+)", draft.prompt))
        p, q = (
            tuple(Fraction(n) for n in found)
            for found in re.findall(r"\$[PQ]\((\d+), (\d+), (\d+)\)\$", draft.prompt)
        )
        if q[2] == box[2]:
            continue
        # Turn the side face down into the plane of the base, about the edge that they share.
        straight = (box[0] - p[0] + q[2]) ** 2 + (q[1] - p[1]) ** 2
        plain[draft.answer**2 == tools.exact(straight)] += 1
    # Without the rule there are more than four plain paths to one over a third face.
    assert plain[False] > 50
    assert 0 < plain[True] < 2 * plain[False]


def test_a_cube_that_is_cut_has_edges_of_length_four_at_least() -> None:
    drafts = _drafts(solid._box_cut_short, 400) + _drafts(solid._box_cut_long, 400)
    lengths = Counter(
        int(found[1])
        for draft in drafts
        if (found := re.search(r"edges of length (\d+)\.", draft.prompt))
    )
    assert set(lengths) == {4, 6, 8, 10, 12}


def test_a_quadrilateral_in_a_circle_is_called_convex() -> None:
    for kind in (plane._cyclic, plane._on_a_diameter):
        for draft in _drafts(kind, 40):
            start = "The convex quadrilateral $ABCD$ is inscribed in a circle"
            assert draft.prompt.startswith(start)
