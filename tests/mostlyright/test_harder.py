"""The harder question types: checked like the first set, and solved from their printed text."""

from __future__ import annotations

import math
import re
from fractions import Fraction
from pathlib import Path

import pytest
import sympy as sp
from mpmath import mp

from mostlyright.answers.check import Outcome, browser_check, check_answer
from mostlyright.cli import main
from mostlyright.edition import build_edition, load_edition
from mostlyright.mathml import latex_to_mathml
from mostlyright.questions import (
    HARDER_GENERATOR_VERSION,
    HARDER_TEMPLATES,
    LEVELS,
    TEMPLATES,
    Question,
    make_question,
    subjects_of,
    wrong_answers,
)
from mostlyright.questions.harder import tools
from mostlyright.suggestion import suggestions

from .solver import solve

ALL_TEMPLATES = sorted(HARDER_TEMPLATES)
MATH = re.compile(r"\$(.+?)\$")


def _questions(subject: str, name: str, count: int) -> list[Question]:
    return [
        make_question(subject, name, index, edition="tests", generator=HARDER_GENERATOR_VERSION)
        for index in range(count)
    ]


def _values(question: Question, answer: str) -> list[float]:
    """Return the numbers of an answer, sorted when their order means nothing."""
    text = answer.strip("()") if question.kind == "tuple" else answer
    parts, depth = [""], 0
    for character in text:
        depth += {"(": 1, ")": -1}.get(character, 0)
        if character == "," and depth == 0:
            parts.append("")
        else:
            parts[-1] += character
    values = [float(sp.N(sp.sympify(part, locals={"e": sp.E}), 30)) for part in parts]
    return sorted(values) if question.kind == "set" else values


def _agrees(question: Question, found: list[float], answer: str) -> bool:
    if question.kind == "set":
        found = sorted(found)
    wanted = _values(question, answer)
    return len(found) == len(wanted) and all(
        math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-6) for a, b in zip(found, wanted, strict=True)
    )


def _check_questions(questions: list[Question]) -> None:
    for question in questions:
        spec = question.spec()
        assert question.verified
        assert question.level in LEVELS
        for reply in (f"ANSWER: {question.answer}", f"ANSWER: ${question.answer_latex}$"):
            verdict = check_answer(reply, spec)
            assert verdict.outcome is Outcome.CORRECT, (question.id, reply, verdict.detail)
        wrong = wrong_answers(question)
        assert wrong
        for answer in wrong:
            verdict = check_answer(f"ANSWER: {answer}", spec)
            assert verdict.outcome is Outcome.INCORRECT, (question.id, answer, verdict.detail)
        assert browser_check(spec) is not None
        for formula in [*MATH.findall(question.prompt), question.answer_latex]:
            assert latex_to_mathml(formula).startswith("<math")
        assert question.prompt.count("$") % 2 == 0


def _solve_questions(name: str, questions: list[Question]) -> None:
    for question in questions:
        found = solve(name, question.prompt)
        assert _agrees(question, found, question.answer), (question.prompt, question.answer, found)


def test_every_subject_has_five_harder_types_with_names_of_their_own() -> None:
    assert subjects_of(HARDER_GENERATOR_VERSION) == subjects_of()
    for subject in subjects_of(HARDER_GENERATOR_VERSION):
        assert sum(1 for key in HARDER_TEMPLATES if key[0] == subject) == 5
    assert len({name for _, name in HARDER_TEMPLATES}) == 30
    assert not {name for _, name in HARDER_TEMPLATES} & {name for _, name in TEMPLATES}


@pytest.mark.parametrize(("subject", "name"), ALL_TEMPLATES)
def test_answers_are_read_wrong_ones_rejected_and_formulas_drawn(subject: str, name: str) -> None:
    _check_questions(_questions(subject, name, 6))


@pytest.mark.parametrize(("subject", "name"), ALL_TEMPLATES)
def test_the_printed_question_alone_leads_to_the_stored_answer(subject: str, name: str) -> None:
    questions = _questions(subject, name, 6)
    _solve_questions(name, questions)
    # The comparison is strict enough to see a wrong answer.
    first = questions[0]
    changed = [part + 1e-4 * max(1, abs(part)) for part in _values(first, first.answer)]
    assert not _agrees(first, changed, first.answer)


@pytest.mark.slow
@pytest.mark.parametrize(("subject", "name"), ALL_TEMPLATES)
def test_sixty_harder_questions_per_type(subject: str, name: str) -> None:
    questions = _questions(subject, name, 60)
    _check_questions(questions)
    _solve_questions(name, questions)


def test_the_published_harder_edition_is_solved_again_from_its_text() -> None:
    questions = list(load_edition("harder-2026-12").questions)
    assert len(questions) == 600
    _check_questions(questions)
    for question in questions:
        _solve_questions(question.template, [question])


def test_a_harder_edition_is_built_written_and_verified(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "small.jsonl"
    arguments = ["build-edition", "small", "--harder", "--per-template", "1", "--out", str(path)]
    assert main(arguments) == 0
    edition = load_edition(str(path))
    assert edition.generator_version == HARDER_GENERATOR_VERSION
    assert {question.template for question in edition.questions} == {
        name for _, name in HARDER_TEMPLATES
    }
    assert main(["verify-edition", str(path)]) == 0
    assert "identical" in capsys.readouterr().out
    # A student's wrong answer can be written for questions of every subject.
    assert {question.subject for question, _ in suggestions(edition)} == set(
        subjects_of(HARDER_GENERATOR_VERSION)
    )


def test_an_unknown_set_of_question_types_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown generator version"):
        build_edition("small", per_template=1, generator="no-such-set")


# --------------------------------------------------------------------------
# The shared tools
# --------------------------------------------------------------------------


def test_power_series_against_known_expansions() -> None:
    x = tools.series([0, 1], 7)
    sine, cosine = tools.sine_and_cosine(x)
    tangent = tools.times(sine, tools.power(cosine, -1))
    assert tangent == [0, 1, 0, Fraction(1, 3), 0, Fraction(2, 15), 0, Fraction(17, 315)]
    assert tools.exponential(x)[:5] == [1, 1, Fraction(1, 2), Fraction(1, 6), Fraction(1, 24)]
    assert tools.logarithm(tools.exponential(x)) == x
    root = tools.power(tools.series([1, 1], 7), Fraction(1, 2))
    assert tools.times(root, root) == tools.series([1, 1], 7)
    for wrong in (tools.exponential, tools.sine_and_cosine):
        with pytest.raises(ValueError, match="constant term"):
            wrong(tools.series([1, 1], 3))
    for wrong in (tools.logarithm, lambda a: tools.power(a, 2)):
        with pytest.raises(ValueError, match="constant term"):
            wrong(tools.series([2, 1], 3))


def test_the_quadrature_rules_are_exact_for_polynomials() -> None:
    with mp.workdps(40):
        found = tools.gauss(lambda t: t**9 - 3 * t**4 + 1, -1, 2, 5)
        assert abs(found - (mp.mpf(1023) / 10 - mp.mpf(99) / 5 + 3)) < mp.mpf(10) ** -35
        around = tools.turn(lambda t: mp.cos(t) ** 4 * mp.sin(t) ** 2, 8)
        assert abs(around - mp.pi / 8) < mp.mpf(10) ** -35


def test_displayed_formulas_are_read_back() -> None:
    x, n = sp.symbols("x n", positive=True)
    assert tools.read_back(r"\frac{n}{\left(2 n + x\right)^{2}}", x, n) == n / (2 * n + x) ** 2
    assert tools.read_back(r"x e^{\frac{\pi x}{2}}", x) == x * sp.exp(sp.pi * x / 2)
    with pytest.raises(ValueError, match="no question shows"):
        tools.read_back("5!")


def test_a_power_of_a_logarithm_is_written_without_doubt() -> None:
    x = sp.Symbol("x")
    shown = tools.clear_latex(x * sp.log(x) ** 2)
    assert shown == r"x \left(\ln{\left(x \right)}\right)^{2}"
    assert tools.read_back(shown, x) == x * sp.log(x) ** 2


def test_logarithms_are_written_with_primes() -> None:
    assert tools.prime_logs(sp.log(18) - 2 * sp.log(6)) == -sp.log(2)
