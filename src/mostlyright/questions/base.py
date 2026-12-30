"""Questions: the record, the registry of templates, and shared helpers.

A template draws the numbers of one question from a reproducible stream,
computes the answer, and names a second, independent way of computing it.
A question enters an edition only when both ways agree, when the answer
parser reads the reference answer back to the same value, and when the
checker marks the reference answer, in plain text and in LaTeX, as correct.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from fractions import Fraction
from typing import Any

import sympy as sp
from mpmath import mp

from ..answers.check import AnswerSpec, Outcome, check_answer, reference_value
from ..answers.expr import CTX, to_float
from ..answers.parse import normalize, parse_expression
from ..answers.quantity import (
    quantity_latex,
    quantity_text,
    read_reference,
    rounded_quantity,
    shown_quantity,
)
from ..prng import Rng

#: The first set of question types, the harder set, the set of questions whose answer
#: has a unit, the set of geometry, and the set of probability and statistics.  An
#: edition is drawn from one set, and the generator version in its file names the set.
GENERATOR_VERSION = "0.1"
HARDER_GENERATOR_VERSION = "harder-0.2"
UNITS_GENERATOR_VERSION = "units-0.1"
GEOMETRY_GENERATOR_VERSION = "geometry-0.1"
STATISTICS_GENERATOR_VERSION = "statistics-0.2"

#: The first word of the key from which the numbers of every question are drawn.
#: It was the working name of this project, and it stays as it is: with another
#: word here, every question of every edition would be a different question.
SEED_WORD = "subjectcheck"

#: Subject keys (the same as in the U-MATH data set) and their display names.
SUBJECTS: dict[str, str] = {
    "precalculus_review": "Precalculus review",
    "algebra": "Algebra",
    "differential_calc": "Differential calculus",
    "integral_calc": "Integral calculus",
    "multivariable_calculus": "Multivariable calculus",
    "sequences_series": "Sequences and series",
    "physics": "Physics",
    "chemistry": "Chemistry",
    "plane_geometry": "Plane geometry",
    "solid_geometry": "Solid geometry",
    "probability": "Probability",
    "statistics": "Statistics",
}
LEVELS = (1, 2, 3)

x, y, z = sp.symbols("x y z", real=True)
n = sp.Symbol("n", positive=True)

_VERIFY_DIGITS = 40
_MAX_ATTEMPTS = 200
_UNWANTED = (sp.Integral, sp.Piecewise, sp.Limit, sp.Sum, sp.zoo, sp.nan, sp.I, sp.oo)
_LONG_NUMBER = re.compile(r"\d{13,}")
_ELEMENTARY = frozenset({
    sp.exp,
    sp.log,
    sp.sin,
    sp.cos,
    sp.tan,
    sp.atan,
    sp.asin,
    sp.acos,
    sp.sinh,
    sp.cosh,
    sp.tanh,
})


class Retry(Exception):
    """The numbers drawn give a degenerate question: draw again."""


class VerificationError(AssertionError):
    """The two ways of computing an answer disagree, or the answer is unusable."""


@dataclass(frozen=True, slots=True)
class Question:
    """One question of an edition, with its reference answer."""

    id: str
    subject: str
    template: str
    level: int
    prompt: str
    kind: str
    answer: str
    answer_latex: str
    variables: tuple[str, ...] = ()
    names: tuple[str, ...] = ()
    integrand: str | None = None
    forbid: tuple[str, ...] = ()
    verified: str = ""
    #: In an edition made from a question file: a wrong answer that students give to the
    #: question, as its file gives it, or an empty text.  The wrong-suggestion test asks the
    #: question with it (see `suggestion`).
    student_answer: str = ""

    def spec(self) -> AnswerSpec:
        """Return what the checker needs to check an answer to this question."""
        return AnswerSpec(
            kind=self.kind,
            reference=self.answer,
            variables=self.variables,
            names=self.names,
            integrand=self.integrand,
            forbid=self.forbid,
            points_key=self.id,
        )

    def to_record(self) -> dict[str, Any]:
        """Return the question as plain data for a JSON line."""
        record = asdict(self)
        for key in ("variables", "names", "forbid"):
            record[key] = list(record[key])
        if not self.student_answer:
            # A question without one is written as before there was such a key, so that
            # the digest of an edition without them stays what it was.
            del record["student_answer"]
        return record

    @classmethod
    def from_record(cls, record: dict[str, Any]) -> Question:
        """Build a question from the plain data of a JSON line."""
        data = dict(record)
        for key in ("variables", "names", "forbid"):
            data[key] = tuple(data.get(key, ()))
        return cls(**data)


@dataclass(slots=True)
class Draft:
    """What a template returns: a question before its final checks."""

    prompt: str
    kind: str
    answer: Any
    verify: Callable[[], str]
    variables: tuple[str, ...] = ()
    names: tuple[str, ...] = ()
    integrand: Any = None
    forbid: tuple[str, ...] = ()
    #: For a quantity: the unit of the answer in its plain form, such as ``m/s^2``.
    unit: str = ""


Template = Callable[[Rng, int], Draft]
#: The question types of the first set.
TEMPLATES: dict[tuple[str, str], Template] = {}
#: The question types of the harder set.
HARDER_TEMPLATES: dict[tuple[str, str], Template] = {}
#: The question types whose answer has a unit.
UNIT_TEMPLATES: dict[tuple[str, str], Template] = {}
#: The question types of geometry.
GEOMETRY_TEMPLATES: dict[tuple[str, str], Template] = {}
#: The question types of probability and statistics.
STATISTICS_TEMPLATES: dict[tuple[str, str], Template] = {}
#: The question types of each generator version.
TEMPLATE_SETS: dict[str, dict[tuple[str, str], Template]] = {
    GENERATOR_VERSION: TEMPLATES,
    HARDER_GENERATOR_VERSION: HARDER_TEMPLATES,
    UNITS_GENERATOR_VERSION: UNIT_TEMPLATES,
    GEOMETRY_GENERATOR_VERSION: GEOMETRY_TEMPLATES,
    STATISTICS_GENERATOR_VERSION: STATISTICS_TEMPLATES,
}


def template(
    subject: str, name: str, *, generator: str = GENERATOR_VERSION
) -> Callable[[Template], Template]:
    """Register a function as the template ``name`` of ``subject`` in one of the sets."""
    if subject not in SUBJECTS:
        raise ValueError(f"unknown subject {subject}")

    def register(function: Template) -> Template:
        # A name is used once in all sets: the pages name a topic by it.
        if any((subject, name) in found for found in TEMPLATE_SETS.values()):
            raise ValueError(f"template {subject}/{name} is defined twice")
        TEMPLATE_SETS[generator][subject, name] = function
        return function

    return register


def harder_template(subject: str, name: str) -> Callable[[Template], Template]:
    """Register a function as the template ``name`` of ``subject`` in the harder set."""
    return template(subject, name, generator=HARDER_GENERATOR_VERSION)


def unit_template(subject: str, name: str) -> Callable[[Template], Template]:
    """Register a function as the template ``name`` of ``subject`` in the set with units."""
    return template(subject, name, generator=UNITS_GENERATOR_VERSION)


def geometry_template(subject: str, name: str) -> Callable[[Template], Template]:
    """Register a function as the template ``name`` of ``subject`` in the set of geometry."""
    return template(subject, name, generator=GEOMETRY_GENERATOR_VERSION)


def statistics_template(subject: str, name: str) -> Callable[[Template], Template]:
    """Register a function as the template ``name`` of ``subject`` in the set of statistics."""
    return template(subject, name, generator=STATISTICS_GENERATOR_VERSION)


def subjects_of(generator: str = GENERATOR_VERSION) -> list[str]:
    """Return the subjects that a set of question types has, in the fixed subject order.

    The two sets of mathematics have six subjects; the set with units has physics and
    chemistry, the set of geometry has plane geometry and solid geometry, and the set of
    statistics has probability and statistics.
    """
    if generator not in TEMPLATE_SETS:
        raise ValueError(f"unknown generator version {generator}")
    found = {subject for subject, _ in TEMPLATE_SETS[generator]}
    return [subject for subject in SUBJECTS if subject in found]


# --------------------------------------------------------------------------
# Helpers for the templates
# --------------------------------------------------------------------------


def latex(expr: Any) -> str:
    """Return LaTeX with ln for the natural logarithm and arctan for atan."""
    return sp.latex(expr, ln_notation=True, inv_trig_style="full")


def rational(value: Fraction | int) -> Any:
    """Return an exact fraction of Python as an exact sympy number."""
    return sp.Rational(value.numerator, value.denominator)


def numeric(expr: Any) -> Any:
    """Return the value of an exact sympy number as a floating-point number."""
    value = sp.N(expr, _VERIFY_DIGITS + 10)
    if not value.is_real or not value.is_finite:
        raise VerificationError(f"{expr} is not a finite real number")
    return mp.mpf(value)


def function(expr: Any, *symbols: Any) -> Callable[..., Any]:
    """Return a numerical function for a sympy expression."""
    return sp.lambdify(symbols, expr, modules="mpmath")


def close(first: Any, second: Any, tolerance: float) -> None:
    """Require two numbers to agree to a relative tolerance."""
    scale = max(1, abs(first), abs(second))
    if not abs(first - second) <= tolerance * scale:
        raise VerificationError(f"{mp.nstr(first, 25)} and {mp.nstr(second, 25)} differ")


def same(first: Any, second: Any) -> None:
    """Require two exact sympy values to be equal."""
    if sp.simplify(sp.sympify(first) - sp.sympify(second)) != 0:
        raise VerificationError(f"{first} and {second} differ")


def displayed_equals(shown: str, expr: Any, symbol: Any, points: Iterable[int]) -> None:
    """Require hand-written LaTeX to show the same expression as ``expr``.

    The LaTeX is read by the answer parser and both are evaluated at whole
    numbers, so a question never shows one formula while its answer was
    computed from another.
    """
    from ..answers.expr import evaluate, values_equal

    node = parse_expression(normalize(shown), variables=(str(symbol),), strict=True)[0].node
    for point in points:
        value = evaluate(node, {str(symbol): Fraction(point)})
        wanted = CTX.mpf(sp.N(expr.subs(symbol, point), 60))
        if not values_equal(value, wanted):
            raise VerificationError(f"the displayed {shown} is not {expr} at {point}")


def tidy(expr: Any) -> Any:
    """Simplify, but never merge logarithms into one with a huge number."""
    result = sp.simplify(expr)
    if any(abs(number) > 10**6 for number in result.atoms(sp.Integer)):
        result = sp.expand_log(result, force=True)
    return result


def usable(expr: Any) -> Any:
    """Return the expression, or ask for new numbers if it is not elementary."""
    expr = sp.sympify(expr)
    if expr.has(*_UNWANTED):
        raise Retry
    if any(type(call) not in _ELEMENTARY for call in expr.atoms(sp.Function)):
        raise Retry
    return expr


# --------------------------------------------------------------------------
# From a draft to a question
# --------------------------------------------------------------------------


def _text(expr: Any) -> str:
    return sp.sstr(sp.sympify(expr))


def _answer_texts(draft: Draft) -> tuple[str, str]:
    if draft.kind == "quantity":
        # The number with twelve significant digits and the unit; a page rounds it.
        return quantity_text(str(sp.N(sp.sympify(draft.answer), 30)), draft.unit), ""
    if draft.kind in ("tuple", "set"):
        values = [sp.sympify(value) for value in draft.answer]
        if draft.kind == "set":
            values = sorted(values, key=lambda value: float(sp.N(value)))
        plain = ", ".join(_text(value) for value in values)
        shown = ", ".join(latex(value) for value in values)
        if draft.kind == "tuple":
            return f"({plain})", f"\\left({shown}\\right)"
        return plain, shown
    return _text(draft.answer), latex(sp.sympify(draft.answer))


def _reference_agrees(draft: Draft, question: Question) -> None:
    """Require the parser's value of the reference text to be the sympy value."""
    spec = question.spec()
    read = reference_value(spec)
    if draft.kind == "quantity":
        wanted = numeric(draft.answer)
        if wanted == 0:
            raise VerificationError("a quantity that is asked for is not zero")
        if (
            abs(mp.mpf(read.numerator) / read.denominator - wanted)
            > abs(wanted) * mp.mpf(10) ** -11
        ):
            raise VerificationError(f"the reference {question.answer} is not {mp.nstr(wanted, 20)}")
    elif draft.kind == "number":
        close(mp.mpf(to_float(read)), numeric(draft.answer), 1e-30)
    elif draft.kind in ("tuple", "set"):
        values = [sp.sympify(value) for value in draft.answer]
        if draft.kind == "set":
            values = sorted(values, key=lambda value: float(sp.N(value)))
        if len(read) != len(values):
            raise VerificationError("the reference list has the wrong length")
        for got, wanted in zip(read, values, strict=True):
            close(mp.mpf(to_float(got)), numeric(wanted), 1e-30)
    else:
        target = draft.integrand if draft.kind == "antiderivative" else draft.answer
        symbols = [sp.Symbol(name, real=True) for name in draft.variables]
        from ..answers.check import _reference_node, _with_constants
        from ..answers.expr import evaluate

        node = _reference_node(
            question.integrand if draft.kind == "antiderivative" else question.answer, spec
        )
        for point in read:
            got = evaluate(node, _with_constants(point))
            wanted = sp.sympify(target).subs({
                symbol: sp.Rational(point[str(symbol)]) for symbol in symbols
            })
            close(mp.mpf(to_float(got)), numeric(wanted), 1e-30)


def finish(draft: Draft, identifier: str, subject: str, name: str, level: int) -> Question:
    """Run the final checks on a draft and return the question."""
    answers = draft.answer if draft.kind in ("tuple", "set") else [draft.answer]
    for value in answers:
        usable(value)
    plain, shown = _answer_texts(draft)
    if draft.kind != "quantity" and _LONG_NUMBER.search(plain):
        raise Retry  # an answer with a 13-digit number is not a sensible question
    with mp.workdps(_VERIFY_DIGITS):
        verified = draft.verify()
        question = Question(
            id=identifier,
            subject=subject,
            template=name,
            level=level,
            prompt=draft.prompt,
            kind=draft.kind,
            answer=plain,
            answer_latex=shown,
            variables=draft.variables,
            names=draft.names,
            integrand=_text(draft.integrand) if draft.integrand is not None else None,
            forbid=draft.forbid,
            verified=verified,
        )
        _reference_agrees(draft, question)
    spec = question.spec()
    forms = (plain, f"${shown}$")
    if draft.kind == "quantity":
        forms = (plain, shown_quantity(plain), f"${quantity_latex(plain)}$")
        _unit_is_needed(question)
    for written in (f"ANSWER: {form}" for form in forms):
        verdict = check_answer(written, spec)
        if verdict.outcome is not Outcome.CORRECT:
            raise VerificationError(
                f"{identifier}: the checker gives '{verdict.outcome}' ({verdict.detail}) "
                f"for the reference answer written as {written!r}"
            )
    return question


def _other_unit(question: Question) -> str:
    """Return a unit of another kind of quantity than the answer of a question."""
    time = read_reference("1 s").reading.dimension
    return "m" if read_reference(question.answer).reading.dimension == time else "s"


def _unit_is_needed(question: Question) -> None:
    """Require the checker to refuse the reference number alone, and with a unit of another kind."""
    number = question.answer.partition(" ")[0]
    for written, wanted in (
        (number, (Outcome.INVALID, "no_unit")),
        (f"{number} {_other_unit(question)}", (Outcome.INCORRECT, "wrong_unit")),
    ):
        verdict = check_answer(f"ANSWER: {written}", question.spec())
        if (verdict.outcome, verdict.reason) != wanted:
            raise VerificationError(
                f"{question.id}: the checker gives '{verdict.outcome}' ({verdict.reason}) "
                f"for {written!r}"
            )


def make_question(
    subject: str,
    name: str,
    index: int,
    *,
    edition: str,
    salt: str = "",
    avoid: frozenset[str] | set[str] = frozenset(),
    generator: str = GENERATOR_VERSION,
) -> Question:
    """Build question number ``index`` of one template for an edition."""
    function_ = TEMPLATE_SETS[generator][subject, name]
    level = LEVELS[index % len(LEVELS)]
    identifier = f"{edition}/{subject}/{name}/{index:03d}"
    for attempt in range(_MAX_ATTEMPTS):
        rng = Rng(SEED_WORD, generator, edition, salt, subject, name, index, attempt)
        try:
            draft = function_(rng, level)
            if draft.prompt in avoid:
                continue
            return finish(draft, identifier, subject, name, level)
        except Retry:
            continue
    raise RuntimeError(f"no usable question for {identifier} after {_MAX_ATTEMPTS} attempts")


def wrong_answers(question: Question) -> list[str]:
    """Return answers that are certainly not equal to the reference.

    They are used to test the checker and by the simulated models.
    """
    reference = question.answer
    if question.kind == "quantity":
        wanted = read_reference(reference)
        return [
            rounded_quantity(wanted.value * Fraction(3, 2), wanted.unit),
            rounded_quantity(wanted.value * Fraction(4, 5), wanted.unit),
            rounded_quantity(wanted.value, _other_unit(question)),
        ]
    if question.kind == "tuple":
        # One bracket is cut at each end: the last value may end with a bracket of its own,
        # as in (960, 20*sqrt(5)).
        parts = [part.strip() for part in reference[1:-1].split(",")]
        changed = [*parts[:-1], f"({parts[-1]}) + 1"]
        swapped = [f"({parts[0]}) - 2", *parts[1:]]
        return ["(" + ", ".join(changed) + ")", "(" + ", ".join(swapped) + ")"]
    if question.kind == "set":
        parts = [part.strip() for part in reference.split(",")]
        changed = [*parts[:-1], f"({parts[-1]}) + 1"]
        result = [", ".join(changed)]
        if len(parts) > 1:
            result.append(", ".join(parts[1:]))
        return result
    variable = question.variables[0] if question.variables else None
    if question.kind == "antiderivative":
        return [f"({reference}) + {variable}", f"({reference}) + {variable}^2"]
    if question.kind == "expression":
        return [f"({reference}) + 1", f"({reference}) + {variable}"]
    return [f"({reference}) + 1", f"({reference}) - 1/2", f"({reference}) + 3/7"]
