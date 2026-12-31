"""Questions that readers sent in: a batch of them made into an edition of its own.

A person takes questions that were sent in through the public form and writes
them into a question file (see `question_file`) whose name is ``readers-`` and
four digits.  Such a file is a batch.  It carries more keys than another
question file::

    name = "readers-0001"
    added = 2027-01-15

    [[question]]
    number = 1                  # the running number over all batches: its page is readers/1/
    entry = "https://github.com/OWNER/REPO/issues/12"   # the sender's public entry
    sent_by = "teacher"         # or "student" or "reader"
    name = "A. Person"          # only when the sender asked for it
    subject = "integral_calc"
    prompt = "Find the exact value of $\\int_0^1 \\frac{1}{1+x^2} \\, dx$."
    kind = "number"
    answer = "pi/4"
    computation = "integrate(1/(1 + x**2), (x, 0, 1))"

The answer is the sender's.  The computation is written by the person who
takes the question in; SymPy computes it when the edition is made, and the
batch is refused unless the result agrees with the answer.  An antiderivative
has no computation of its own: its derivative is compared with the integrand.
Whether the computation is the one that the question asks for is for that
person to read: no program can tell.

The edition is a file of its own beside the question file, with the questions
alone.  The facts about a sender stay in the question file, outside the digest
of the edition: a name can be corrected or taken out, and no answer of a model
is lost.

A question is never changed or deleted after a model was asked it.  One that
turns out to be wrong, or that its sender asks for back, is withdrawn by two
more facts of the same kind::

    withdrawn = 2027-02-03
    reason = "The wording can be read in two ways."
"""

from __future__ import annotations

import ast
import math
import re
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime
from importlib import resources
from pathlib import Path
from typing import Any

import sympy as sp
from sympy.calculus.util import maximum, minimum

from .answers.parse import ParseError, normalize, parse_expression, split_items
from .edition import (
    READERS_GENERATOR,
    READERS_NAME,
    Edition,
    is_readers_batch,
    load_edition,
    packaged_editions,
)
from .question_file import (
    MAX_ANSWER,
    MINIMUM_AGREEMENT,
    Problem,
    QuestionFileError,
    edition_of,
    exact_number,
    reference_points,
    same_edition,
    sympy_at,
    to_sympy,
)
from .questions import Question

#: The keys that a question of a batch has beside those of every question file.
SENT_KEYS = frozenset({
    "number",
    "entry",
    "sent_by",
    "name",
    "computation",
    "withdrawn",
    "reason",
})
SENDERS = ("teacher", "student", "reader")
MAX_NAME = 80
MAX_REASON = 300
_SENTENCE_END = re.compile(r"""[.!?][)"'’”]*$""")
_ENTRY = re.compile(r"https://github\.com/[A-Za-z0-9-]+/[A-Za-z0-9._-]+/issues/[1-9][0-9]*")


@dataclass(frozen=True, slots=True)
class Sent:
    """What a batch says about one question apart from the question itself."""

    #: The running number over all batches, which names the page of the question.
    number: int
    #: The address of the sender's public entry.
    entry: str
    sent_by: str
    #: The name of the sender, or an empty text: the page then names nobody.
    name: str
    #: What SymPy computed, or an empty text for an antiderivative.
    computation: str
    #: The day on which the question was withdrawn, as YYYY-MM-DD, and why, in a sentence that
    #: its page shows as it is written.  Both are empty for a question in force.
    withdrawn: str = ""
    reason: str = ""


@dataclass(frozen=True, slots=True)
class Batch:
    """A batch of readers' questions: its edition, and what is known of each question."""

    edition: Edition
    #: The day on which the batch was added, as YYYY-MM-DD.
    added: str
    #: One for each question of the edition, in the same order.
    sent: tuple[Sent, ...]
    #: By what a task finds the edition: its name, or the path of its file.
    source: str

    @property
    def withdrawn(self) -> frozenset[str]:
        """Return the ids of the questions that were withdrawn."""
        pairs = zip(self.edition.questions, self.sent, strict=True)
        return frozenset(question.id for question, sent in pairs if sent.withdrawn)


# --------------------------------------------------------------------------
# The file of a batch
# --------------------------------------------------------------------------


def parse_batch(
    raw: Mapping[str, Any], *, packaged: bool = False, version: str = READERS_GENERATOR
) -> Batch:
    """Make a batch from the content of its question file; every answer is computed again.

    A packaged batch does not change, so its name is refused unless `packaged` says that
    this is the file of the packaged batch itself.  `version` is the generator version of the
    edition: a batch that was taken in before is made again with its own.

    Raises:
        QuestionFileError: the file has problems; all of them are named.
    """
    added, sent, problems = _facts(raw)
    if not packaged and raw["name"] in packaged_editions():
        problems.append(
            f"the batch {raw['name']} belongs to the program and does not change; "
            "give the new batch the next number"
        )
    questions = raw.get("question")
    entries = questions if isinstance(questions, list) else []

    def confirm(question: Question, position: int) -> Question:
        found = entries[position - 1].get("computation")
        return replace(question, verified=computed_again(question, found))

    plain = {key: value for key, value in raw.items() if key not in ("added", "question")}
    if questions is not None:
        plain["question"] = [
            {key: value for key, value in entry.items() if key not in SENT_KEYS}
            if isinstance(entry, dict)
            else entry
            for entry in entries
        ]
    try:
        edition = edition_of(plain, version, confirm=confirm, label=lambda at: _label(entries, at))
    except QuestionFileError as error:
        raise QuestionFileError([*problems, *error.problems]) from error
    if problems:
        raise QuestionFileError(problems)
    return Batch(edition, added, sent, edition.name)


def _label(entries: Sequence[Any], position: int) -> str:
    """Return how a problem names a question: by its place, and by its number if it has one."""
    entry = entries[position - 1]
    number = entry.get("number") if isinstance(entry, dict) else None
    return f"question {position}" + (f" (number {number})" if isinstance(number, int) else "")


def _facts(raw: Mapping[str, Any]) -> tuple[str, tuple[Sent, ...], list[str]]:
    """Return the day of a batch, what it says of each question, and what is wrong with that."""
    problems: list[str] = []
    added = raw.get("added")
    if not isinstance(added, date) or isinstance(added, datetime):
        problems.append("added must be the day on which the batch is added, such as 2027-01-15")
        added = None
    entries = raw.get("question")
    sent: list[Sent] = []
    for position, entry in enumerate(entries if isinstance(entries, list) else [], start=1):
        if not isinstance(entry, dict):
            continue  # the question file names this problem itself
        try:
            found = _sent(entry)
            if any(found.number == other.number for other in sent):
                raise Problem("another question of the file has the same number")
            sent.append(found)
        except Problem as problem:
            problems.append(f"{_label(entries or [], position)}: {problem}")
        problems += [
            f"{_label(entries or [], position)}: {problem}" for problem in _withdrawal(entry, added)
        ]
    return added.isoformat() if added else "", tuple(sent), problems


def _sent(entry: Mapping[str, Any]) -> Sent:
    number = entry.get("number")
    if not isinstance(number, int) or isinstance(number, bool) or number < 1:
        raise Problem("number must be its running number over all batches: 1, 2, 3 and so on")
    link = entry.get("entry")
    if not isinstance(link, str) or not _ENTRY.fullmatch(link):
        raise Problem(
            "entry must be the address of the sender's entry, such as "
            "https://github.com/OWNER/REPO/issues/12"
        )
    if entry.get("sent_by") not in SENDERS:
        raise Problem(f"sent_by must be one of {', '.join(SENDERS)}")
    name = entry.get("name", "")
    if "name" in entry and (
        not isinstance(name, str)
        or not name.strip()
        or len(name) > MAX_NAME
        or not name.isprintable()
    ):
        raise Problem(
            f"name must be a name of at most {MAX_NAME} characters; leave the key out when the "
            "sender gave none"
        )
    computation = entry.get("computation", "")
    if not isinstance(computation, str):
        raise Problem("computation must be a text")
    return Sent(
        number,
        link,
        str(entry["sent_by"]),
        name.strip(),
        computation.strip(),
        # What is wrong with these two is named by `_withdrawal`.
        str(entry.get("withdrawn", "")),
        str(entry.get("reason", "")),
    )


def _withdrawal(entry: Mapping[str, Any], added: date | None) -> list[str]:
    """Return what is wrong with the day and the reason of a withdrawal."""
    if "withdrawn" not in entry:
        return ["reason belongs to a question with withdrawn"] if "reason" in entry else []
    problems = []
    day, reason = entry["withdrawn"], entry.get("reason")
    if not isinstance(day, date) or isinstance(day, datetime):
        problems.append("withdrawn must be the day of the withdrawal, such as 2027-02-03")
    elif added is not None and day < added:
        problems.append("withdrawn is a day before the batch was added")
    if (
        not isinstance(reason, str)
        or not 1 <= len(reason) <= MAX_REASON
        or not reason.isprintable()
        or reason != reason.strip()
        or not _SENTENCE_END.search(reason)
    ):
        problems.append(
            "a withdrawn question needs a reason: a full sentence on one line, of at most "
            f"{MAX_REASON} characters, which its page shows as it is written"
        )
    return problems


def _read_file(text: str, source: str) -> dict[str, Any]:
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise ValueError(f"{source} is not valid TOML: {error}") from error
    if not READERS_NAME.fullmatch(str(raw.get("name"))):
        raise ValueError(f"{source} is not the file of a batch of readers' questions")
    return raw


def _found(name_or_path: str) -> tuple[Edition, dict[str, Any], str]:
    """Return the edition of a batch, the content of its question file, and its source."""
    path = Path(name_or_path)
    if path.suffix == ".toml" and path.is_file():
        path = path.with_suffix(".jsonl")
    edition = load_edition(str(path))
    if not is_readers_batch(edition.generator_version):
        raise ValueError(f"edition '{edition.name}' is not a batch of readers' questions")
    beside = path.with_suffix(".toml")
    if path.suffix == ".jsonl":
        text, source = beside.read_text(encoding="utf-8"), str(path)
    else:
        packaged = resources.files("mostlyright") / "editions" / f"{edition.name}.toml"
        text, source = packaged.read_text(encoding="utf-8"), edition.name
    return edition, _read_file(text, f"the question file of {edition.name}"), source


def load_batch(name_or_path: str) -> Batch:
    """Load a batch by its name or by the path of one of its two files.

    Nothing is computed here: the edition was made when the batch was taken in.  The two
    files are compared, so that no question is shown with the facts of another one.
    """
    edition, raw, source = _found(name_or_path)
    added, sent, problems = _facts(raw)
    if problems:
        raise ValueError(f"the question file of {edition.name}: {'; '.join(problems)}")
    entries = raw.get("question") or []
    same = raw["name"] == edition.name and len(sent) == len(entries) == len(edition.questions)
    if not same or not all(
        str(entry.get("prompt")).strip() == question.prompt
        and entry.get("kind") == question.kind
        and entry.get("subject", raw.get("subject")) == question.subject
        and (question.kind == "antiderivative" or question.verified == _verified(facts.computation))
        for entry, facts, question in zip(entries, sent, edition.questions, strict=True)
    ):
        raise ValueError(
            f"the edition {edition.name} and its question file do not hold the same questions: "
            "make the edition again with mostlyright import-edition"
        )
    return Batch(edition, added, sent, source)


def load_batches(names: Sequence[str]) -> tuple[Batch, ...]:
    """Load the batches of a guide; a number names one question among all of them."""
    batches = tuple(load_batch(name) for name in names)
    homes: dict[int, str] = {}
    for batch in batches:
        for facts in batch.sent:
            if facts.number in homes:
                raise ValueError(
                    f"question number {facts.number} is in the batch {homes[facts.number]} and "
                    f"in the batch {batch.edition.name}"
                )
            homes[facts.number] = batch.edition.name
    return batches


def recheck_batch(name_or_path: str) -> list[str]:
    """Make the edition of a batch again from its question file, with every computation.

    Returns a list of problems, empty when the edition is what the file gives.
    """
    edition, raw, _ = _found(name_or_path)
    try:
        again = parse_batch(raw, packaged=True, version=edition.generator_version).edition
    except QuestionFileError as error:
        return list(error.problems)
    if not same_edition(again, edition):
        return [f"{edition.name}: its question file gives another edition than the one stored"]
    return []


# --------------------------------------------------------------------------
# The second computation
# --------------------------------------------------------------------------


def _verified(computation: str) -> str:
    return (
        f"answer from its sender; computed again by SymPy, which agrees to 25 digits: {computation}"
    )


def computed_again(question: Question, computation: Any) -> str:
    """Compute the answer to a question again; return what was done.

    Raises:
        Problem: there is no computation, it cannot be computed, it only writes the answer
            down again, or its result is not the answer.
    """
    if question.kind == "antiderivative":
        if computation is not None:
            raise Problem(
                "leave out computation: the answer to an antiderivative is checked by "
                "differentiating it"
            )
        return question.verified.replace("answer from the question file", "answer from its sender")
    if not isinstance(computation, str) or not computation.strip():
        raise Problem("it has no computation: write how SymPy computes the answer")
    text = computation.strip()
    if _restates(text, question):
        raise Problem("the computation only writes the answer down again")
    found = _values(computed(text), question)
    for value in found:
        _finished(value)
    if not _agree(found, question):
        gives = ", ".join(str(value) for value in found)
        raise Problem(
            f"the computation gives {gives[:MAX_ANSWER]}, the sender's answer is {question.answer}"
        )
    return _verified(text)


def _nodes(question: Question) -> list[Any]:
    """Return the values of the answer, as the answer reader reads them."""
    several = question.kind in ("tuple", "set")
    texts = split_items(question.answer) if several else [question.answer]
    return [
        parse_expression(text, variables=question.variables, strict=True)[0].node for text in texts
    ]


def _restates(text: str, question: Question) -> bool:
    """Tell whether a computation is the answer itself, in the syntax of SymPy."""
    plain = re.sub(r"\bRational\((-?\d+), *(\d+)\)", r"(\1/\2)", text).replace("**", "^")
    if question.kind in ("tuple", "set"):
        if plain[:1] + plain[-1:] not in ("()", "[]"):
            return False
        plain = plain[1:-1]
    try:
        items = split_items(normalize(plain)) if question.kind in ("tuple", "set") else [plain]
        nodes = [
            parse_expression(normalize(item), variables=question.variables, strict=True)[0].node
            for item in items
        ]
    except (ParseError, ValueError):
        return False
    return sorted(map(repr, nodes)) == sorted(map(repr, _nodes(question)))


def _values(result: Any, question: Question) -> list[Any]:
    """Return the values that a computation gives, as many as the kind of the answer has."""
    if isinstance(result, dict):
        # Eigenvalues come with their multiplicity, a solution with its variables.
        if question.kind == "set":
            return list(result)
        named = {str(key): value for key, value in result.items()}
        if question.kind == "tuple" and set(named) == set(question.names):
            return [named[name] for name in question.names]
        raise Problem("the computation gives several named values; write them in their order")
    if isinstance(result, (sp.MatrixBase, list, tuple, sp.Tuple, sp.FiniteSet)):
        values = list(result)
    elif isinstance(result, sp.Set):
        raise Problem(f"the computation gives no finite list of values: {str(result)[:MAX_ANSWER]}")
    else:
        values = [result]
    if question.kind == "tuple" and len(values) == 1 and isinstance(values[0], (tuple, sp.Tuple)):
        values = list(values[0])  # the one solution of a system
    if question.kind in ("number", "expression") and len(values) != 1:
        raise Problem(f"the computation gives {len(values)} values, not one")
    return values


def _finished(value: Any) -> None:
    """Refuse what is no value, or one that SymPy left as it was written."""
    if not isinstance(value, sp.Expr) or isinstance(value, sp.MatrixBase):
        raise Problem(f"the computation gives no number and no formula: {str(value)[:MAX_ANSWER]}")
    if value.has(sp.Integral, sp.Sum, sp.Product, sp.Limit, sp.Derivative):
        raise Problem(f"SymPy could not finish the computation: {str(value)[:MAX_ANSWER]}")


def _agree(found: Sequence[Any], question: Question) -> bool:
    """Tell whether the values of a computation are those of the answer, to 25 digits."""
    symbols = {name: sp.Symbol(name, real=True) for name in question.variables}
    answers = [to_sympy(node, symbols) for node in _nodes(question)]
    if len(found) != len(answers):
        return False
    if question.kind == "expression":
        return _agree_at_points(found[0], answers[0], question, symbols)
    if question.kind != "set":
        return all(_equal(ours, theirs) for ours, theirs in zip(found, answers, strict=True))
    left = list(found)
    for theirs in answers:
        match = next((at for at, ours in enumerate(left) if _equal(ours, theirs)), None)
        if match is None:
            return False
        del left[match]
    return True


def _equal(ours: Any, theirs: Any) -> bool:
    """Compare two numbers at 50 digits: they may differ by 1e-25 of their size."""
    if ours.free_symbols:
        raise Problem(f"the computation gives a formula, not a number: {str(ours)[:MAX_ANSWER]}")
    gap, value, size = exact_number(ours - theirs), exact_number(ours), exact_number(theirs)
    if gap is None or value is None or size is None:
        raise Problem(f"the computation has no value: {str(ours)[:MAX_ANSWER]}")
    return abs(gap) <= 1e-25 * max(1.0, abs(size))


def _agree_at_points(
    ours: Any, theirs: Any, question: Question, symbols: Mapping[str, Any]
) -> bool:
    """Compare two formulas at the points at which the checker compares an answer."""
    unknown = ours.free_symbols - set(symbols.values())
    if unknown:
        names = ", ".join(sorted(map(str, unknown)))
        raise Problem(f"the computation gives a formula in {names}, which variables does not list")
    agreed = 0
    for point in reference_points(question):
        gap, size = (sympy_at(expr, symbols, point) for expr in (ours - theirs, theirs))
        if gap is None or size is None:
            continue
        if abs(gap) > 1e-25 * max(1.0, abs(size)):
            return False
        agreed += 1
    if agreed < MINIMUM_AGREEMENT:
        raise Problem("the computation could not be compared with the answer at enough points")
    return True


# --------------------------------------------------------------------------
# Reading a computation
# --------------------------------------------------------------------------

#: What a computation can name.  Its text is read here and never given to Python: a part of
#: it may have been written by the person who sent the question.
_CONSTANTS: dict[str, Any] = {
    "pi": sp.pi,
    "E": sp.E,
    "oo": sp.oo,
    "Reals": sp.S.Reals,
}
_FUNCTIONS: dict[str, Any] = {
    function.__name__: function
    for function in (
        *(sp.sqrt, sp.cbrt, sp.root, sp.real_root, sp.exp, sp.log),
        *(sp.sin, sp.cos, sp.tan, sp.cot, sp.sec, sp.csc),
        *(sp.asin, sp.acos, sp.atan, sp.sinh, sp.cosh, sp.tanh, sp.asinh, sp.acosh, sp.atanh),
        *(sp.gcd, sp.lcm, sp.floor, sp.ceiling),
        *(sp.simplify, sp.expand, sp.factor, sp.integrate, sp.diff, sp.idiff, sp.limit),
        *(sp.summation, sp.product, sp.solve, sp.solveset, sp.linsolve, maximum, minimum),
    )
} | {
    "factorial": lambda *arguments: _counted(sp.factorial, arguments),
    "binomial": lambda *arguments: _counted(sp.binomial, arguments),
    "ln": sp.log,
    "Abs": sp.Abs,
    "Min": sp.Min,
    "Max": sp.Max,
    "Eq": sp.Eq,
    "Interval": sp.Interval,
    "Matrix": sp.Matrix,
    "Rational": sp.Rational,
}
_METHODS = frozenset({
    "cross",
    "det",
    "diff",
    "dot",
    "eigenvals",
    "inv",
    "norm",
    "rank",
    "simplify",
    "subs",
    "trace",
    "transpose",
})
#: Limits on numbers that would take hours to compute or fill the memory when written out: the
#: size of an exponent, the digits of a power, and what factorial and binomial are given.
_MAX_EXPONENT = 1000
_MAX_DIGITS = 10_000
_MAX_COUNTED = 10_000


def computed(text: str) -> Any:
    """Compute what a text in the syntax of SymPy says.

    A text can hold whole numbers, letters, tuples, lists and the functions named above.  Its
    letters are real variables.  1/2 is the exact fraction, not Python's 0.5.

    Raises:
        Problem: the text holds something else, or SymPy cannot compute it.
    """
    if len(text) > MAX_ANSWER:
        raise Problem(f"the computation is longer than {MAX_ANSWER} characters")
    try:
        tree = ast.parse(text, mode="eval")
    except (SyntaxError, ValueError, RecursionError, MemoryError) as error:
        raise Problem(f"the computation {text!r} cannot be read") from error
    try:
        return _value_of(tree.body)
    except Problem:
        raise
    except Exception as error:  # SymPy fails in many ways of its own
        raise Problem(
            f"SymPy cannot compute {text}: {type(error).__name__}: {str(error)[:MAX_ANSWER]}"
        ) from error


def _value_of(node: ast.expr) -> Any:
    match node:
        case ast.Constant(value=bool()):
            pass
        case ast.Constant(value=int() as value):
            return sp.Integer(value)
        case ast.Constant(value=float()):
            raise Problem("the computation has a decimal; write exact values, such as 1/2")
        case ast.Name(id=name):
            return _named(name)
        case ast.Tuple(elts=items):
            return tuple(_value_of(item) for item in items)
        case ast.List(elts=items):
            return [_value_of(item) for item in items]
        case ast.UnaryOp(op=ast.USub(), operand=operand):
            return -_operand(_value_of(operand))
        case ast.BinOp(left=left, op=op, right=right):
            return _operation(op, _operand(_value_of(left)), _operand(_value_of(right)))
        case ast.Subscript(value=value, slice=index):
            return _value_of(value)[_value_of(index)]
        case ast.Call(func=function, args=arguments, keywords=[]):
            return _called(function)(*(_value_of(argument) for argument in arguments))
    raise Problem(f"the computation cannot hold {ast.unparse(node)}")


def _named(name: str) -> Any:
    if name in _CONSTANTS:
        return _CONSTANTS[name]
    if len(name) == 1 and name.isascii() and name.isalpha() and name not in "eI":
        return sp.Symbol(name, real=True)
    hint = "; the number e is written E" if name == "e" else ""
    raise Problem(f"the computation names {name}, which it cannot use{hint}")


def _called(function: ast.expr) -> Any:
    match function:
        case ast.Name(id=name) if name in _FUNCTIONS:
            return _FUNCTIONS[name]
        case ast.Attribute(value=value, attr=name) if name in _METHODS:
            return getattr(_value_of(value), name)
    raise Problem(f"the computation calls {ast.unparse(function)}, which it cannot use")


def _operand(value: Any) -> Any:
    """Return a value to compute with: a list or a tuple would be repeated, not multiplied."""
    if isinstance(value, (sp.Expr, sp.MatrixBase)):
        return value
    raise Problem("the computation can use + - * / and ** between two values")


def _counted(function: Any, arguments: Sequence[Any]) -> Any:
    """Compute factorial or binomial, of numbers that are not too large."""
    for value in arguments:
        if getattr(value, "is_number", False) and abs(value) > _MAX_COUNTED:
            raise Problem(
                f"the computation gives {function.__name__} a number beyond {_MAX_COUNTED:,}"
            )
    return function(*arguments)


def _digits(value: Any) -> float:
    """Estimate the digits of the whole numbers and fractions in a value."""
    return sum(
        math.log10(max(1, abs(int(part))))
        for atom in value.atoms(sp.Rational)
        for part in atom.as_numer_denom()
    )


def _operation(op: ast.operator, left: Any, right: Any) -> Any:
    match op:
        case ast.Add():
            return left + right
        case ast.Sub():
            return left - right
        case ast.Mult():
            return left * right
        case ast.Div():
            return left / right
        case ast.Pow():
            if getattr(right, "is_number", False):
                if abs(right) > _MAX_EXPONENT:
                    raise Problem(f"the computation has an exponent beyond {_MAX_EXPONENT}")
                if _digits(left) * abs(right) > _MAX_DIGITS:
                    raise Problem(f"the computation has a power of over {_MAX_DIGITS:,} digits")
            return left**right
    raise Problem("the computation can use + - * / and ** between two values")
