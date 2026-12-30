"""Questions written by a person: a question file made into an edition.

A teacher who has a set of exercises with worked-out answers can measure the
models on them.  The question file is TOML.  It names the edition and holds
one ``[[question]]`` table for each question::

    name = "calculus-midterm-2027"
    subject = "integral_calc"        # the subject of every question below

    [[question]]
    prompt = "Find the indefinite integral of $3x^2 + 2$ with respect to $x$."
    kind = "antiderivative"
    variables = ["x"]
    integrand = "3x^2 + 2"
    answer = "x^3 + 2x"

Mostly Right did not set these questions, so it cannot know that an answer is
right.  It refuses what it can show to be unusable, and names every problem of
the file at once: keys that it does not know, an answer that the answer reader
cannot read or that has no real value, a decimal where an exact value is
wanted, a set that gives a value twice, and an antiderivative whose derivative
is not the integrand.  Each answer is stored in the form in which the reader
read it, so that the person who wrote the file can see that it was read as
meant: ``1/2x`` is read as one half of x, not as 1/(2x).

An edition made from a question file has the generator version
`QUESTION_FILE_GENERATOR`, so that the guide says where its questions come
from.  Its questions have the template ``question_file`` and the level 0.

A question can also say what students answer when they go wrong::

    student_answer = "x^3 + 2"

The wrong-suggestion test then asks the question with that answer, not with one
that it makes by its own rule (see `suggestion`).  The answer is read as the
right answer is, and it is refused when the answer checker marks it correct, or
cannot tell it from the right answer.

A file whose name is ``readers-`` and four digits is a batch of questions that
readers sent in.  It has more keys, and every answer is computed again (see `readers`).
A file whose name is ``course-`` and four digits is a course that was sent in, in
the same way (see `courses`).
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import sympy as sp

from .answers.check import (
    _INTEGRATION_CONSTANTS,
    KINDS,
    Outcome,
    check_answer,
    reference_value,
)
from .answers.expr import (
    BINARY_FUNCTIONS,
    CTX,
    UNARY_FUNCTIONS,
    Bin,
    Call,
    Const,
    EvalError,
    Fact,
    Inf,
    Neg,
    Node,
    Num,
    Sym,
    TooComplex,
    depends_on,
    evaluate,
    function_names,
    has_decimal,
    to_float,
    values_equal,
)
from .answers.parse import ParseError, normalize, parse_expression, split_items
from .edition import (
    COURSE_NAME,
    QUESTION_FILE_GENERATOR,
    READERS_NAME,
    Edition,
    digest,
    packaged_editions,
)
from .naming import NAME
from .questions import Question, subjects_of
from .questions.base import latex

#: The template name of every question that comes from a question file.
TEMPLATE = "question_file"
#: The kinds of answer that a question file can hold: the exact ones.  A number with its
#: unit is an answer of the questions of physics and chemistry alone.
FILE_KINDS = tuple(kind for kind in KINDS if kind != "quantity")

MAX_QUESTIONS = 10_000
MAX_PROMPT = 5_000
MAX_ANSWER = 500
MAX_VALUES = 20
_MAX_VARIABLES = 3
MINIMUM_AGREEMENT = 4

_TOP_KEYS = frozenset({"name", "subject", "question"})
_QUESTION_KEYS = frozenset({
    "subject",
    "prompt",
    "kind",
    "answer",
    "variables",
    "names",
    "integrand",
    "forbid",
    "student_answer",
})
_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
_LETTER = re.compile(r"[A-Za-z]")
_LABEL = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,7}")
_FUNCTION_NAMES = frozenset(UNARY_FUNCTIONS | BINARY_FUNCTIONS)
_READ_ERRORS = (ParseError, EvalError, TooComplex, ValueError)


class QuestionFileError(ValueError):
    """The question file cannot be made into an edition; ``problems`` says why."""

    def __init__(self, problems: Sequence[str]) -> None:
        super().__init__("\n".join(problems))
        self.problems = tuple(problems)


class Problem(ValueError):
    """One thing wrong with one question."""


# --------------------------------------------------------------------------
# The file
# --------------------------------------------------------------------------


def read_question_file(path: Path) -> Edition:
    """Make an edition from a question file.

    Raises:
        QuestionFileError: the file cannot be read or has problems; all of them are named.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise QuestionFileError([f"{path} cannot be read: {error}"]) from error
    return parse_question_file(text, str(path))


def parse_question_file(text: str, source: str = "the question file") -> Edition:
    """Make an edition from the text of a question file (see `read_question_file`)."""
    from .courses import parse_course  # both need this module
    from .readers import parse_batch

    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise QuestionFileError([f"{source} is not valid TOML: {error}"]) from error
    name = raw.get("name")
    if isinstance(name, str) and READERS_NAME.fullmatch(name):
        return parse_batch(raw).edition
    if isinstance(name, str) and COURSE_NAME.fullmatch(name):
        return parse_course(raw).edition
    if name in packaged_editions():
        raise QuestionFileError([
            f"the name {name} belongs to an edition of {NAME}; choose another",
            *_file_problems(raw),
        ])
    return edition_of(raw, QUESTION_FILE_GENERATOR)


def edition_of(
    raw: Mapping[str, Any],
    generator_version: str,
    *,
    confirm: Callable[[Question, int], Question] | None = None,
    label: Callable[[int], str] = "question {}".format,
) -> Edition:
    """Make an edition from the content of a question file.

    Args:
        raw: the content, with the keys of every question file only.
        generator_version: the version that the edition gets.
        confirm: a further check of a question, given with its place in the file; it
            returns the question to store.
        label: how a problem names the question at a place.
    """
    problems = _file_problems(raw)
    if problems:
        raise QuestionFileError(problems)
    name: str = raw["name"]
    questions: list[Question] = []
    prompts: dict[str, int] = {}
    for position, entry in enumerate(raw["question"], start=1):
        prompt = entry.get("prompt") if isinstance(entry, dict) else None
        if isinstance(prompt, str) and prompt.strip():
            first = prompts.setdefault(prompt.strip(), position)
            if first != position:
                problems.append(f"{label(position)}: it has the same text as question {first}")
                continue
        try:
            question = _question(entry, position, name, raw.get("subject"))
            questions.append(confirm(question, position) if confirm is not None else question)
        except Problem as problem:
            problems.append(f"{label(position)}: {problem}")
    if problems:
        raise QuestionFileError(problems)
    return Edition(
        name=name,
        salt="",
        per_template=0,
        generator_version=generator_version,
        questions=tuple(questions),
        sha256=digest(questions),
    )


def _file_problems(raw: Mapping[str, Any]) -> list[str]:
    problems: list[str] = []
    unknown = sorted(set(raw) - _TOP_KEYS)
    if unknown:
        hint = " (write each question as a [[question]] table)" if "questions" in unknown else ""
        problems.append(
            f"unknown keys {', '.join(unknown)}{hint}; the file holds name, subject "
            "and [[question]] tables"
        )
    name = raw.get("name")
    if not isinstance(name, str) or not _NAME.fullmatch(name):
        problems.append(
            "name must be the name of the edition: up to 40 small letters, digits and "
            'hyphens, such as "calculus-midterm-2027"'
        )
    subject = raw.get("subject")
    if subject is not None and subject not in subjects_of():
        problems.append(f"unknown subject {subject!r}; choose from {', '.join(subjects_of())}")
    entries = raw.get("question")
    if not isinstance(entries, list) or not entries:
        problems.append("the file has no questions: write each as a [[question]] table")
    elif len(entries) > MAX_QUESTIONS:
        problems.append(f"the file has more than {MAX_QUESTIONS:,} questions")
    return problems


# --------------------------------------------------------------------------
# One question
# --------------------------------------------------------------------------


def _question(entry: Any, position: int, edition: str, default_subject: str | None) -> Question:
    if not isinstance(entry, dict):
        raise Problem("write each question as a [[question]] table")
    unknown = sorted(set(entry) - _QUESTION_KEYS)
    if unknown:
        raise Problem(
            f"unknown keys {', '.join(unknown)}; a question has {', '.join(sorted(_QUESTION_KEYS))}"
        )
    subject = entry.get("subject", default_subject)
    if subject is None:
        raise Problem("give its subject, or one subject for the whole file")
    if subject not in subjects_of():
        raise Problem(f"unknown subject {subject!r}; choose from {', '.join(subjects_of())}")
    prompt = _prompt(entry.get("prompt"))
    kind = entry.get("kind")
    if kind not in FILE_KINDS:
        raise Problem(f"kind must be one of {', '.join(FILE_KINDS)}")
    variables = _list(entry, "variables", _LETTER, "one letter other than e, such as x")
    if {"e", "E"} & set(variables):
        raise Problem("e is the number e and cannot be a variable")
    names = _list(entry, "names", _LABEL, "a short name such as x or y1")
    forbid = _forbidden(entry)
    _kind_rules(kind, variables, names, entry)
    if "answer" not in entry:
        raise Problem("it has no answer")
    constants = _INTEGRATION_CONSTANTS if kind == "antiderivative" else ()
    texts = _answer_texts(entry["answer"], kind)
    nodes = [_read(text, variables, constants, "answer") for text in texts]
    for node in nodes:
        used = function_names(node) & set(forbid)
        if used:
            raise Problem(f"the answer uses {', '.join(sorted(used))}, which forbid excludes")
        if any(depends_on(node, constant) for constant in constants):
            raise Problem("leave out the constant of integration")
    integrand = None
    if kind == "antiderivative":
        integrand = _read(_text(entry["integrand"], "integrand"), variables, (), "integrand")
    if kind in ("tuple", "set"):
        nodes = _values_in_order(nodes, kind)
        if names and len(names) != len(nodes):
            raise Problem(f"names has {len(names)} entries for {len(nodes)} values")
    elif kind == "number":
        _value(nodes[0])
    question = Question(
        id=f"{edition}/{subject}/{TEMPLATE}/{position:03d}",
        subject=subject,
        template=TEMPLATE,
        level=0,
        prompt=prompt,
        kind=kind,
        answer=_joined([plain_text(node) for node in nodes], kind),
        answer_latex="",
        variables=variables,
        names=names,
        integrand=plain_text(integrand) if integrand is not None else None,
        forbid=forbid,
    )
    reference_points(question)
    question = replace(question, answer_latex=_latex_form(question, nodes))
    question = replace(question, verified=_confirm(question, nodes, integrand, written=texts))
    if "student_answer" in entry:
        return replace(question, student_answer=_student_answer(entry["student_answer"], question))
    return question


def _student_answer(raw: Any, question: Question) -> str:
    """Read the wrong answer that students give; refuse one that the test cannot use."""
    from .suggestion import given_problem  # it needs this module

    kind, what = question.kind, "student_answer"
    constants = _INTEGRATION_CONSTANTS if kind == "antiderivative" else ()
    texts = _answer_texts(raw, kind, what)
    nodes = [_read(text, question.variables, constants, what) for text in texts]
    if any(depends_on(node, constant) for node in nodes for constant in constants):
        raise Problem("leave the constant of integration out of student_answer")
    if kind in ("tuple", "set"):
        nodes = _values_in_order(nodes, kind, what)
    elif kind == "number":
        _value(nodes[0], what)
    written = _joined([plain_text(node) for node in nodes], kind)
    problem = given_problem(replace(question, student_answer=written))
    if problem:
        raise Problem(problem)
    return written


def _prompt(raw: Any) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise Problem("it has no prompt: the text of the question")
    prompt = raw.strip()
    if len(prompt) > MAX_PROMPT:
        raise Problem(f"the prompt is longer than {MAX_PROMPT:,} characters")
    if "\x00" in prompt:
        raise Problem("the prompt holds a null character")
    return prompt


def _list(
    entry: Mapping[str, Any], key: str, pattern: re.Pattern[str], what: str
) -> tuple[str, ...]:
    raw = entry.get(key, [])
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        raise Problem(f'{key} must be a list of texts, such as ["x", "y"]')
    for item in raw:
        if not pattern.fullmatch(item):
            raise Problem(f"{item!r} in {key} is not {what}")
    if len(set(raw)) != len(raw):
        raise Problem(f"{key} lists a name twice")
    return tuple(raw)


def _forbidden(entry: Mapping[str, Any]) -> tuple[str, ...]:
    raw = entry.get("forbid", [])
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        raise Problem('forbid must be a list of function names, such as ["sin", "cos"]')
    unknown = sorted(set(raw) - _FUNCTION_NAMES)
    if unknown:
        raise Problem(
            f"forbid names unknown functions {', '.join(unknown)}; the names are "
            f"{', '.join(sorted(_FUNCTION_NAMES))}"
        )
    return tuple(sorted(set(raw)))


def _kind_rules(kind: str, variables: tuple[str, ...], names: tuple[str, ...], entry: Any) -> None:
    """Refuse settings that do not belong to the kind of answer."""
    if kind in ("expression", "antiderivative"):
        if not variables:
            raise Problem(f'an {kind} needs its variables, such as variables = ["x"]')
        if len(variables) > _MAX_VARIABLES:
            raise Problem(f"an {kind} has at most {_MAX_VARIABLES} variables")
    elif variables:
        raise Problem("variables belong only to an expression or an antiderivative")
    if kind == "antiderivative":
        if len(variables) != 1:
            raise Problem("an antiderivative has one variable")
        if variables[0] in _INTEGRATION_CONSTANTS:
            raise Problem(f"{variables[0]} is read as a constant of integration")
        if "integrand" not in entry:
            raise Problem("an antiderivative needs its integrand")
    elif "integrand" in entry:
        raise Problem("integrand belongs only to an antiderivative")
    if kind == "expression":
        if len(names) > 1:
            raise Problem("an expression has at most one name: the variable it gives, such as y")
        if set(names) & set(variables):
            raise Problem("the name of an expression cannot also be one of its variables")
    elif names and kind != "tuple":
        raise Problem("names belong only to a tuple or an expression")


def _text(raw: Any, what: str) -> str:
    if isinstance(raw, bool):
        raise Problem(f"the {what} must be a text or a whole number, not true or false")
    if isinstance(raw, float):
        raise Problem(f'write the {what} as an exact value in quotes, such as "1/2", not 0.5')
    if isinstance(raw, int):
        return str(raw)
    if not isinstance(raw, str):
        raise Problem(f'the {what} must be a text, such as "3/4"')
    return raw


def _answer_texts(raw: Any, kind: str, what: str = "answer") -> list[str]:
    if kind not in ("tuple", "set"):
        if isinstance(raw, list):
            raise Problem(f"the {what} of a {kind} is one value, not a list")
        return [_text(raw, what)]
    if isinstance(raw, list):
        texts = [_text(item, what) for item in raw]
    else:
        try:
            texts = split_items(normalize(_text(raw, what)))
        except ParseError as error:
            raise Problem(f"the {what} cannot be read: {_reason(error)}") from error
    if not texts:
        raise Problem(f"the {what} has no values")
    if len(texts) > MAX_VALUES:
        raise Problem(f"the {what} has more than {MAX_VALUES} values")
    if kind == "tuple" and len(texts) < 2:
        raise Problem('a tuple has two values or more; for one value use kind = "number"')
    return texts


def _read(text: str, variables: Sequence[str], constants: Sequence[str], what: str) -> Node:
    """Read one value or expression as the answer reader reads a reference answer."""
    shown = text.strip()
    if not shown:
        raise Problem(f"the {what} is empty")
    if len(shown) > MAX_ANSWER:
        raise Problem(f"the {what} is longer than {MAX_ANSWER} characters")
    try:
        node = parse_expression(
            normalize(shown), variables=variables, constants=constants, strict=True
        )[0].node
    except ParseError as error:
        hint = (
            "; write only the value, and list the letters of an expression in variables"
            if error.reason == "unknown_name"
            else ""
        )
        raise Problem(f"the {what} {shown!r} cannot be read: {_reason(error)}{hint}") from error
    if has_decimal(node):
        raise Problem(
            f"the {what} {shown!r} has a decimal; write exact values, such as 1/2 or sqrt(2)"
        )
    if any(isinstance(part, Inf) for part in _parts(node)):
        raise Problem(f"the {what} {shown!r} is infinite, which the guide does not ask for")
    return node


def _reason(error: ParseError) -> str:
    return error.detail or error.reason.replace("_", " ")


def _value(node: Node, what: str = "answer") -> Any:
    try:
        value = evaluate(node)
    except (EvalError, TooComplex) as error:
        raise Problem(f"the {what} {plain_text(node)} has no exact real value: {error}") from error
    if CTX.isinf(to_float(value)):
        raise Problem(f"the {what} {plain_text(node)} is infinite")
    return value


def _values_in_order(nodes: list[Node], kind: str, what: str = "answer") -> list[Node]:
    """Return the values of a tuple as given, and those of a set from the smallest."""
    values = [_value(node, what) for node in nodes]
    if kind == "tuple":
        return nodes
    for later, value in enumerate(values):
        for earlier in range(later):
            if values_equal(values[earlier], value):
                where = "the set" if what == "answer" else f"the set of {what}"
                raise Problem(
                    f"{where} gives the value {plain_text(nodes[later])} twice; "
                    "a set lists every value once"
                )
    order = sorted(range(len(nodes)), key=lambda index: to_float(values[index]))
    return [nodes[index] for index in order]


def _joined(texts: Sequence[str], kind: str) -> str:
    if kind == "tuple":
        return "(" + ", ".join(texts) + ")"
    return ", ".join(texts)


# --------------------------------------------------------------------------
# Checks, as the guide will check the answers of the models
# --------------------------------------------------------------------------


def _confirm(
    question: Question, nodes: Sequence[Node], integrand: Node | None, *, written: Sequence[str]
) -> str:
    """Check a question as its answers will be checked; return what was checked.

    The stored answer, its LaTeX form and the answer as the file wrote it must
    each be marked correct.  For an antiderivative that is a real test: the
    answer reader differentiates the answer and compares it with the integrand.
    SymPy then differentiates it a second time, on its own.
    """
    spec = question.spec()
    points = reference_points(question)
    forms = [question.answer, f"${question.answer_latex}$", _joined(written, question.kind)]
    for form in forms:
        verdict = check_answer(f"ANSWER: {form}", spec)
        if verdict.outcome is Outcome.CORRECT:
            continue
        if question.kind == "antiderivative" and verdict.reason == "different":
            raise Problem(
                f"the derivative of the answer {question.answer} is not the integrand "
                f"{question.integrand}"
            )
        raise Problem(f"the answer checker does not accept {form!r}: {verdict.detail}")
    if integrand is None:
        return "answer from the question file; not computed a second time"
    count = _derivative_agrees(nodes[0], integrand, question.variables[0], points)
    return (
        "answer from the question file; its derivative was compared with the integrand "
        f"at {count} points by SymPy and by the answer checker"
    )


def reference_points(question: Question) -> Any:
    """Read the stored answer as the checker will; for an expression, find its test points."""
    try:
        return reference_value(question.spec())
    except _READ_ERRORS as error:
        if question.kind not in ("expression", "antiderivative"):
            raise Problem(f"the answer {question.answer} cannot be checked: {error}") from error
        where = "the integrand" if question.kind == "antiderivative" else "the answer"
        raise Problem(
            f"{where} has a real value at too few points between -3 and 3, where "
            "answers are compared"
        ) from error


def _derivative_agrees(answer: Node, integrand: Node, variable: str, points: Any) -> int:
    """Differentiate the answer with SymPy and compare it with the integrand at the points."""
    symbol = sp.Symbol(variable, real=True)
    symbols = {variable: symbol}
    target = to_sympy(integrand, symbols)
    difference = sp.diff(to_sympy(answer, symbols), symbol) - target
    agreed = 0
    for point in points:
        gap, size = (sympy_at(expr, symbols, point) for expr in (difference, target))
        if gap is None or size is None:
            continue
        if abs(gap) > 1e-25 * max(1.0, abs(size)):
            raise Problem("SymPy finds that the derivative of the answer is not the integrand")
        agreed += 1
    if agreed < MINIMUM_AGREEMENT:
        raise Problem("SymPy could not compare the derivative of the answer with the integrand")
    return agreed


def sympy_at(expr: Any, symbols: Mapping[str, Any], point: Mapping[str, Any]) -> complex | None:
    """Return the value of a SymPy expression at a point of the answer checker."""
    at = {
        symbol: sp.Rational(point[name].numerator, point[name].denominator)
        for name, symbol in symbols.items()
    }
    return exact_number(expr.subs(at))


def exact_number(expr: Any) -> complex | None:
    """Return the value of a SymPy number to 50 digits, or None when it has none."""
    value = expr.evalf(50)
    if not value.is_number or value.has(sp.nan, sp.zoo, sp.oo, -sp.oo):
        return None
    try:
        return complex(value)
    except (TypeError, ValueError, OverflowError):
        return None


def _latex_form(question: Question, nodes: Sequence[Node]) -> str:
    """Return the answer in LaTeX, or its plain form when the reader would not take it back."""
    symbols = {name: sp.Symbol(name, real=True) for name in question.variables}
    try:
        shown = [latex(to_sympy(node, symbols)) for node in nodes]
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
        return question.answer
    text = ", ".join(shown)
    if question.kind == "tuple":
        text = r"\left(" + text + r"\right)"
    verdict = check_answer(f"ANSWER: ${text}$", question.spec())
    return text if verdict.outcome is Outcome.CORRECT else question.answer


def recheck(edition: Edition) -> list[str]:
    """Check every question of an edition made from a question file again.

    Returns a list of problems, empty when every question passes.
    """
    problems: list[str] = []
    for question in edition.questions:
        constants = _INTEGRATION_CONSTANTS if question.kind == "antiderivative" else ()
        try:
            texts = (
                split_items(question.answer)
                if question.kind in ("tuple", "set")
                else [question.answer]
            )
            nodes = [
                parse_expression(
                    text, variables=question.variables, constants=constants, strict=True
                )[0].node
                for text in texts
            ]
            integrand = (
                parse_expression(question.integrand, variables=question.variables, strict=True)[
                    0
                ].node
                if question.integrand is not None
                else None
            )
            verified = _confirm(question, nodes, integrand, written=texts)
        except (Problem, ParseError) as problem:
            problems.append(f"{question.id}: {problem}")
            continue
        if verified != question.verified:
            problems.append(f"{question.id}: the file says {question.verified!r}, not {verified!r}")
        if question.student_answer:
            problems += [f"{question.id}: {problem}" for problem in _student_again(question)]
    return problems


def _student_again(question: Question) -> list[str]:
    """Read the stored answer of a student again; return what is wrong with it."""
    try:
        again = _student_answer(question.student_answer, question)
    except Problem as problem:
        return [str(problem)]
    if again != question.student_answer:
        return [f"the file says student_answer {question.student_answer!r}, not {again!r}"]
    return []


# --------------------------------------------------------------------------
# Writing an expression in the reader's own syntax, and in SymPy
# --------------------------------------------------------------------------

_SUM, _PRODUCT, _NEGATION, _POWER, _ATOM = range(1, 6)
_LEVEL = {"+": _SUM, "-": _SUM, "*": _PRODUCT, "/": _PRODUCT, "^": _POWER}


def plain_text(node: Node) -> str:
    """Write an expression so that the answer reader reads back the same expression."""
    return _shown(node)[0]


def _wrapped(node: Node, needed: int) -> str:
    text, level = _shown(node)
    return f"({text})" if level < needed else text


def _shown(node: Node) -> tuple[str, int]:
    match node:
        case Num(value=value):
            if value.denominator == 1:
                return str(value.numerator), _ATOM
            return f"{value.numerator}/{value.denominator}", _PRODUCT
        case Sym(name=name) | Const(name=name):
            return name, _ATOM
        case Neg(arg=arg):
            return "-" + _wrapped(arg, _ATOM), _NEGATION
        case Fact(arg=arg):
            return _wrapped(arg, _ATOM) + "!", _POWER
        case Call(name="logb", args=(base, value)):
            return f"ln({plain_text(value)})/ln({plain_text(base)})", _PRODUCT
        case Call(name=name, args=args):
            return f"{name}({', '.join(plain_text(arg) for arg in args)})", _ATOM
        case Bin(op=op, left=left, right=right):
            level = _LEVEL[op]
            if op == "^":
                return f"{_wrapped(left, _ATOM)}^{_wrapped(right, _ATOM)}", _POWER
            # The reader binds a leading minus to the first factor, as in -x*y,
            # so only a later operand that is negated needs brackets; the right
            # operand of - and / is grouped as it was written.
            first = _wrapped(left, level)
            second = _wrapped(right, _ATOM if isinstance(right, Neg) else level + 1)
            spacing = " " if level == _SUM else ""
            return f"{first}{spacing}{op}{spacing}{second}", level
    raise Problem(f"{node} cannot be written as an answer")


def _parts(node: Node) -> Iterator[Node]:
    yield node
    if isinstance(node, (Neg, Fact)):
        yield from _parts(node.arg)
    elif isinstance(node, Bin):
        yield from _parts(node.left)
        yield from _parts(node.right)
    elif isinstance(node, Call):
        for arg in node.args:
            yield from _parts(arg)


_SYMPY_FUNCTIONS = {
    "abs": sp.Abs,
    "ln": sp.log,
    "exp": sp.exp,
    "sin": sp.sin,
    "cos": sp.cos,
    "tan": sp.tan,
    "cot": sp.cot,
    "sec": sp.sec,
    "csc": sp.csc,
    "asin": sp.asin,
    "acos": sp.acos,
    "atan": sp.atan,
    "sinh": sp.sinh,
    "cosh": sp.cosh,
    "tanh": sp.tanh,
    "asinh": sp.asinh,
    "acosh": sp.acosh,
    "atanh": sp.atanh,
}


def to_sympy(node: Node, symbols: Mapping[str, Any]) -> Any:
    """Return the SymPy form of an expression, unevaluated, as it was written.

    The tree comes from the answer reader, so no text is evaluated here.  It
    is used to write the answer in LaTeX and to differentiate it.
    """
    match node:
        case Num(value=value):
            return sp.Rational(value.numerator, value.denominator)
        case Sym(name=name):
            return symbols[name]
        case Const(name="pi"):
            return sp.pi
        case Const():
            return sp.E
        case Neg(arg=arg):
            # SymPy's own minus: -2 is one number, and -(x + 1) is -x - 1,
            # never (-1) (x + 1).
            return -to_sympy(arg, symbols)
        case Fact(arg=arg):
            return sp.factorial(to_sympy(arg, symbols), evaluate=False)
        case Bin(op=op, left=left, right=right):
            return _sympy_operation(op, to_sympy(left, symbols), to_sympy(right, symbols))
        case Call(name=name, args=args):
            values = [to_sympy(arg, symbols) for arg in args]
            return _sympy_call(name, values)
    raise ValueError(f"{node} has no SymPy form")


def _sympy_operation(op: str, left: Any, right: Any) -> Any:
    if isinstance(left, sp.Rational) and isinstance(right, sp.Rational):
        # Exact arithmetic on two numbers, so that 1/2 is one number in LaTeX.
        if op == "+":
            return left + right
        if op == "-":
            return left - right
        if op == "*":
            return left * right
        if op == "/" and right != 0:
            return left / right
    if op == "+":
        return sp.Add(left, right, evaluate=False)
    if op == "-":
        return sp.Add(left, sp.Mul(sp.Integer(-1), right, evaluate=False), evaluate=False)
    if op == "*":
        return sp.Mul(left, right, evaluate=False)
    if op == "/":
        return sp.Mul(left, sp.Pow(right, -1, evaluate=False), evaluate=False)
    return sp.Pow(left, right, evaluate=False)


def _sympy_call(name: str, values: list[Any]) -> Any:
    def quotient(top: Any, bottom: Any) -> Any:
        return sp.Mul(top, sp.Pow(bottom, -1, evaluate=False), evaluate=False)

    if name == "sqrt":
        return sp.Pow(values[0], sp.Rational(1, 2), evaluate=False)
    if name == "cbrt":
        return sp.Pow(values[0], sp.Rational(1, 3), evaluate=False)
    if name == "root":
        return sp.Pow(values[0], sp.Pow(values[1], -1, evaluate=False), evaluate=False)
    if name in ("log10", "log2"):
        base = sp.Integer(10 if name == "log10" else 2)
        return quotient(sp.log(values[0], evaluate=False), sp.log(base, evaluate=False))
    if name == "logb":
        return quotient(sp.log(values[1], evaluate=False), sp.log(values[0], evaluate=False))
    if name in _SYMPY_FUNCTIONS:
        return _SYMPY_FUNCTIONS[name](values[0], evaluate=False)
    raise ValueError(f"{name} has no SymPy form")
