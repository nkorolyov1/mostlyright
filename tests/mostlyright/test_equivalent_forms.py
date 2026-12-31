"""The checker against forms of the reference written by SymPy.

For every question of an edition, SymPy rewrites the reference answer in
other forms (factored, expanded, over one denominator, with logarithms
combined, as LaTeX) and changes its value in several ways.  The checker,
which does not use SymPy, must judge every rewritten form correct and every
changed value incorrect.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
import sympy as sp

from mostlyright.answers.check import check_answer
from mostlyright.edition import load_edition
from mostlyright.questions.base import Question

ROOT = Path(__file__).resolve().parents[2]
X = sp.Symbol("x", real=True)
NAMES = {"x": X, "y": sp.Symbol("y", real=True), "z": sp.Symbol("z", real=True)}
REWRITES: tuple[Callable[[sp.Expr], sp.Expr], ...] = (
    lambda e: e,
    sp.factor,
    sp.expand,
    sp.together,
    sp.simplify,
    sp.radsimp,
    sp.cancel,
    lambda e: sp.expand_log(e, force=True),
    lambda e: sp.logcombine(e, force=True),
    sp.trigsimp,
    sp.expand_trig,
    sp.powsimp,
)


def spellings(expr: sp.Expr) -> list[str]:
    plain = str(expr)
    return [plain, plain.replace("**", "^"), sp.latex(expr), f"${sp.latex(expr)}$"]


def same_value(question: Question) -> Iterator[str]:
    """Other ways of writing the reference answer."""
    if question.kind in ("tuple", "set"):
        values = _values(question)
        plain = ", ".join(str(value) for value in values)
        yield plain
        yield f"({plain})"
        yield "\\left(" + ", ".join(sp.latex(value) for value in values) + "\\right)"
        if question.kind == "set":
            yield ", ".join(str(value) for value in reversed(values))
            yield " and ".join(sp.latex(value) for value in values)
        else:
            named = list(zip(question.names, values, strict=True))
            yield ", ".join(f"{name} = {sp.latex(value)}" for name, value in named)
            yield " and ".join(f"{name} = {value}" for name, value in reversed(named))
        return
    expr = sp.sympify(question.answer, locals=NAMES)
    for rewrite in REWRITES:
        yield from spellings(rewrite(expr))
    if question.kind == "antiderivative":
        yield sp.latex(expr) + " + C"
        yield str(expr + 5)


def other_value(question: Question) -> Iterator[str]:
    """Answers with a different value."""
    if question.kind in ("tuple", "set"):
        values = _values(question)
        yield ", ".join(str(value + int(index == 0)) for index, value in enumerate(values))
        if question.kind == "tuple" and values != values[::-1]:
            yield ", ".join(str(value) for value in reversed(values))
        if question.kind == "set":
            yield ", ".join(str(value) for value in [*values, max(values) + 1])
            if len(values) > 1:
                yield ", ".join(str(value) for value in values[:-1])
        return
    expr = sp.sympify(question.answer, locals=NAMES)
    changed = [2 * expr, -expr, expr * sp.Rational(21, 20)] if expr != 0 else []
    if question.kind == "antiderivative":
        changed += [expr + X, sp.sympify(question.integrand, locals=NAMES)]
    else:
        changed += [expr + 1, expr + sp.Rational(1, 1000)]
    if question.kind == "expression":
        changed.append(expr + X)
    for other in changed:
        yield from spellings(other)
    if question.kind == "number":
        yield str(sp.N(expr * sp.Rational(21, 20) + sp.Rational(1, 7), 7))


def _values(question: Question) -> list[sp.Expr]:
    if question.kind == "tuple":
        return list(sp.sympify(question.answer, locals=NAMES))
    return [sp.sympify(part, locals=NAMES) for part in question.answer.split(",")]


def check_edition(name: str) -> tuple[int, int]:
    """Return how many rewritten forms and how many changed values of an edition were judged."""
    forms = changed = decimals = 0
    for question in load_edition(name).questions:
        spec = question.spec()
        for reply in same_value(question):
            verdict = check_answer(f"ANSWER: {reply}", spec)
            assert verdict.outcome.value == "correct", (question.id, reply, verdict.detail)
            forms += 1
        for reply in other_value(question):
            verdict = check_answer(f"ANSWER: {reply}", spec)
            assert verdict.outcome.value == "incorrect", (question.id, reply, verdict.detail)
            changed += 1
        if question.kind == "number":
            # A decimal of the right value is never a wrong answer.
            decimal = str(sp.N(sp.sympify(question.answer), 7))
            verdict = check_answer(f"ANSWER: {decimal}", spec)
            assert verdict.outcome.value in ("correct", "invalid"), (question.id, decimal)
            decimals += 1
    assert forms + changed + decimals > 50 * len(load_edition(name).questions)
    return forms, changed


def test_forms_written_by_sympy_for_the_demo_edition() -> None:
    check_edition("demo")


@pytest.mark.slow
def test_forms_written_by_sympy_for_the_pilot_edition() -> None:
    """The counts are those that the readme states; `pytest -rP` prints them."""
    forms, changed = check_edition("pilot")
    print(f"{forms:,} rewritten forms judged correct, {changed:,} changed values judged incorrect")
    assert (forms, changed) == (51_250, 22_502)
    readme = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
    assert (
        f"of {forms + changed:,} such replies, the checker judged each of the {forms:,} rewritten "
        f"forms correct and each of the {changed:,} changed values incorrect." in readme
    )


@pytest.mark.slow
def test_forms_written_by_sympy_for_the_second_edition() -> None:
    check_edition("second-2026-12")
