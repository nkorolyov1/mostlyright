"""Course questions on probability, solved a second time from their printed text alone.

This file belongs to the tests. It shares nothing with the program that writes the questions: no
code, no numbers, no answers. It gets the words that a student gets, works out the answer in its
own way, and a test can then compare the two answers.

How a text is recognised. A rule is one whole wording: a template of plain text with a few marks
such as ``<n>`` (a number), ``<w>`` (a number written as a word) or ``<urn>`` (the contents of an
urn); ``TOKENS`` lists them all, and ``<this|that>`` stands for one of the given words. The
template must match the text from the first letter to the last. Wordings about repeated trials
(rolls, draws, shots, calls, parts, seeds) are put together from an opening, which says what one
trial is, and a question, which is a template too. Events about balls drawn from an urn are put
into the question in the same way.

What is refused. ``solve`` raises ``Unknown`` when no rule or more than one rule fits the text,
when the data cannot occur (shares that do not add up to 1, a density that is negative, ...), and
when the two ways of computing the answer disagree. It never guesses and never takes the nearest
wording.

How an answer is computed. Every rule returns the answer twice: an exact value, where feasible
from first principles (cases counted one by one, a distribution summed term by term, a density
integrated), and a second value found in another way, exact or with 45 digits.
"""

from __future__ import annotations

import itertools
import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import cache, partial
from typing import TYPE_CHECKING, Any

import mpmath as mp
import sympy as sp

if TYPE_CHECKING:
    from collections.abc import Callable, Hashable, Iterable, Iterator, Sequence

R = sp.Rational
DIGITS = 45
LARGEST_ENUMERATION = 3_000_000
x = sp.Symbol("x", real=True)

# An answer and the same answer found in a second way; both are lists when two values are asked for.
Answer = tuple[Any, Any]


class Unknown(ValueError):
    """The text is not recognised completely, or its data cannot occur."""


def need(condition: object, reason: str) -> None:
    """Refuse the text when a condition on its data does not hold."""
    if not condition:
        raise Unknown(reason)


# ---------------------------------------------------------------------------------------------
# Reading: templates, and the marks that may stand in them
# ---------------------------------------------------------------------------------------------

WORDS = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
    "twenty",
]
ORDINALS = [
    "zeroth",
    "first",
    "second",
    "third",
    "fourth",
    "fifth",
    "sixth",
    "seventh",
    "eighth",
    "ninth",
    "tenth",
]
COLOURS = ("red", "blue", "green")

WHOLE = r"(?:0|[1-9]\d*)"
NUMBER = rf"{WHOLE}(?:\.\d+)?"
SIGNED = rf"(?:{NUMBER}|\$-{NUMBER}\$)"
WORD = "(?:" + "|".join(sorted(WORDS, key=len, reverse=True)) + ")"
CAPITAL = "(?:" + "|".join(sorted((w.capitalize() for w in WORDS), key=len, reverse=True)) + ")"
BALLS = rf"[1-9]\d* (?:{'|'.join(COLOURS)}) balls?"


def split_list(text: str) -> list[str]:
    """Take 'a, b and c' or 'a, b or c' apart."""
    return re.split(r", | and | or ", text)


def signed(text: str) -> sp.Rational:
    return R(text.replace("$", ""))


def number_word(text: str) -> int:
    return WORDS.index(text.lower())


def fraction(text: str) -> sp.Rational:
    top, bottom = (int(part) for part in re.findall(r"\d+", text))
    need(bottom > 0, "a fraction with the denominator 0")
    return R(top, bottom)


def numbers(text: str) -> list[sp.Rational]:
    return [signed(part) for part in split_list(text)]


def ratio(text: str) -> sp.Rational:
    """Read a whole number, a decimal, or a fraction such as '\\frac{1}{3}'."""
    return fraction(text) if "frac" in text else signed(text)


def times(text: str) -> int:
    """Read 'once', 'twice' or 'three times'."""
    return {"once": 1, "twice": 2}.get(text) or number_word(text.split(" ", maxsplit=1)[0])


def years(text: str) -> sp.Rational:
    """Read '1 year' or '17 years'."""
    size, noun = text.split(" ")
    need((noun == "year") == (size == "1"), "singular or plural of the years")
    return R(size)


def die_faces(text: str) -> list[int]:
    """Read the faces in 'If it shows 1, 2 or 3': different faces of a six-sided die, in order."""
    faces = [int(part) for part in split_list(text)]
    need(faces == sorted(set(faces)) and faces[0] >= 1 and faces[-1] <= 6, "faces of a die")
    need(len(faces) < 6, "all faces of a die")
    return faces


def urn_contents(text: str) -> dict[str, int]:
    """Read '2 red balls, 1 blue ball and 3 green balls' as a number for each colour."""
    contents: dict[str, int] = {}
    for part in split_list(text):
        count, colour, noun = part.split(" ")
        need((noun == "ball") == (count == "1"), "singular or plural of the balls")
        need(colour not in contents, "a colour is named twice")
        contents[colour] = int(count)
    need(set(contents) in ({"red", "blue"}, set(COLOURS)), "colours of the balls")
    return contents


def expression(text: str) -> dict[str, sp.Rational]:
    """Read '4 X^2 - 5 X + 1' as {'X^2': 4, 'X': -5, '': 1}, with '' for the constant."""
    out: dict[str, sp.Rational] = {}
    pieces = re.split(r" ([+-]) ", text)
    first_sign, first = ("-", pieces[0][1:]) if pieces[0].startswith("-") else ("+", pieces[0])
    signs, terms = [first_sign, *pieces[1::2]], [first, *pieces[2::2]]
    for sign, term in zip(signs, terms, strict=True):
        match = re.fullmatch(rf"({NUMBER}) (X\^2|X|Y)|({NUMBER})|(X\^2|X|Y)", term)
        need(match, f"an expression that is not understood: {text}")
        size, name, constant, bare = match.groups()
        key = name or bare or ""
        value = R(size or constant or 1)
        need(key not in out and value != 0, "a term that stands twice or is 0")
        out[key] = value if sign == "+" else -value
    return out


def density_formula(text: str) -> tuple[sp.Rational | None, sp.Expr]:
    r"""Read 'c x^2', '\frac{1}{8} x (4 - x)' and so on: the factor (None for c) and the rest."""
    match = re.fullmatch(
        rf"(?:c|(\\frac\{{\d+\}}\{{\d+\}})) "
        rf"(?:x(?:\^([2-9]))?|(x )?\((?:x \+ ({WHOLE})|({WHOLE}) - x(?:\^([2-9]))?)\))",
        text,
    )
    need(match, f"a density that is not understood: {text}")
    factor, power, times_x, added, start, inner_power = match.groups()
    if added:
        body = x + int(added)
    elif start:
        body = int(start) - x ** int(inner_power or 1)
    else:
        body = x ** int(power or 1)
    if times_x:
        body *= x
    return (fraction(factor) if factor else None), body


# The marks: the regular expression for each, and what the matched text is turned into.
TOKENS: dict[str, tuple[str, Callable[[str], Any]]] = {
    "n": (NUMBER, R),
    "i": (WHOLE, int),
    "s": (SIGNED, signed),
    "w": (WORD, number_word),
    "W": (CAPITAL, number_word),
    "o": ("(?:" + "|".join(ORDINALS[1:]) + ")", ORDINALS.index),
    "f": (r"\\frac\{\d+\}\{\d+\}", fraction),
    "ratio": (rf"\\frac\{{\d+\}}\{{\d+\}}|{WHOLE}", ratio),
    "p": (rf"{NUMBER}|\$\\frac\{{\d+\}}\{{\d+\}}\$", ratio),
    "times": (rf"once|twice|(?!(?:zero|one|two) ){WORD} times", times),
    "years": (rf"{NUMBER} years?", years),
    "nums": (rf"{SIGNED}(?:, {SIGNED})* and {SIGNED}", numbers),
    "some": (rf"{SIGNED}(?:, {SIGNED})*", numbers),
    "faces": (r"[1-6](?:(?:, [1-6])* or [1-6])?", die_faces),
    "urn": (rf"{BALLS}(?:, {BALLS})* and {BALLS}", urn_contents),
    "colour": ("(?:" + "|".join(COLOURS) + ")", str),
    "expr": (r"[^$?]+", expression),
    "density": (r"[^$?]+", density_formula),
    "capitals": (r"[A-Z]{2,}", str),
    "letters": (r"[A-Z](?:, [A-Z])* and [A-Z]", split_list),
    "event": (r"[^?]+", str),
    "rest": (r".+", str),
}


@dataclass(frozen=True)
class Template:
    """A wording: its regular expression, and how each marked part is turned into data."""

    pattern: re.Pattern[str]
    readers: tuple[Callable[[str], Any], ...]

    def read(self, text: str) -> list[Any] | None:
        """Return the data of a text that fits completely, None for any other text."""
        match = self.pattern.fullmatch(text)
        if match is None:
            return None
        return [reader(part) for reader, part in zip(self.readers, match.groups(), strict=True)]


@cache
def template(text: str) -> Template:
    """Turn a wording with marks into a template; everything outside the marks is literal."""
    pattern, readers = "", []
    for position, piece in enumerate(re.split(r"<([^<>]+)>", text)):
        if position % 2 == 0:
            pattern += re.escape(piece)
        elif "|" in piece:
            pattern += "(" + "|".join(re.escape(choice) for choice in piece.split("|")) + ")"
            readers.append(str)
        else:
            token, reader = TOKENS[piece]
            pattern += f"({token})"
            readers.append(reader)
    return Template(re.compile(pattern), tuple(readers))


RULES: list[tuple[Template, Callable[..., Answer]]] = []


def rule(*parts: str) -> Callable[[Callable[..., Answer]], Callable[..., Answer]]:
    """Register a function for one whole wording; the marked parts become its arguments."""

    def register(function: Callable[..., Answer]) -> Callable[..., Answer]:
        RULES.append((template("".join(parts)), function))
        return function

    return register


# ---------------------------------------------------------------------------------------------
# Small helpers for data and numbers
# ---------------------------------------------------------------------------------------------


def chance(value: sp.Rational) -> sp.Rational:
    """A probability that a text gives must lie strictly between 0 and 1."""
    need(0 < value < 1, f"{value} is not a probability between 0 and 1")
    return value


def percent(value: sp.Rational) -> sp.Rational:
    return chance(value / 100)


def verb(count: int, singular: str, plural: str, found: str) -> None:
    """The verb or noun in the text must agree with the count: 'one is', 'two are'."""
    need(found == (singular if count == 1 else plural), "singular or plural")


def decimal(value: Any) -> mp.mpf:
    """Turn an exact number into a decimal with all the digits that are kept."""
    if isinstance(value, mp.mpf):
        return value
    return mp.mpf(sp.N(sp.sympify(value), DIGITS))


def total(values: Iterable[Any]) -> sp.Expr:
    return sum(values, R(0))


def share(hits: int, cases: int) -> sp.Rational:
    need(cases > 0, "the condition can never hold")
    return R(hits, cases)


def in_range(kind: str, limit: int) -> Callable[[int], bool]:
    """Turn 'at least', 'at most' or 'exactly' with a limit into a test for a number."""
    if kind == "at least":
        return lambda value: value >= limit
    if kind == "at most":
        return lambda value: value <= limit
    need(kind == "exactly", "a kind of limit that is not known")
    return lambda value: value == limit


def subsets(size: int, chosen: int) -> Iterator[tuple[int, ...]]:
    """All ways to choose from the things 0, 1, ..., size - 1, one after another."""
    need(chosen <= size, "more are chosen than there are")
    need(math.comb(size, chosen) <= LARGEST_ENUMERATION, "too many cases to list")
    return itertools.combinations(range(size), chosen)


def choose(size: int, chosen: int) -> int:
    """The binomial coefficient, 0 where nothing can be chosen."""
    return math.comb(size, chosen) if 0 <= chosen <= size else 0


def moments(distribution: Iterable[tuple[Any, Any]]) -> tuple[Any, Any]:
    """Mean and variance of a list of (probability, value)."""
    table = list(distribution)
    mean = total(p * value for p, value in table)
    return mean, total(p * (value - mean) ** 2 for p, value in table)


def expected_steps(
    start: Hashable,
    step: Callable[[Any], list[tuple[Any, Any]]],
    finished: Callable[[Any], bool],
) -> sp.Expr:
    """Expected number of steps to a finished state, from the linear equations of the states."""
    states: list[Hashable] = []
    waiting = [start]
    while waiting:
        state = waiting.pop()
        if state in states or finished(state):
            continue
        states.append(state)
        need(total(p for p, _ in step(state)) == 1, "the steps do not add up to 1")
        waiting += [after for p, after in step(state) if p > 0]
    matrix = sp.eye(len(states))
    for row, state in enumerate(states):
        for p, after in step(state):
            if after in states:
                matrix[row, states.index(after)] -= p
    return matrix.LUsolve(sp.ones(len(states), 1))[states.index(start)]


# ---------------------------------------------------------------------------------------------
# Repeated trials: an opening, then a question
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Trials:
    """What one trial is called, when it is a success, and with which probability."""

    noun: str
    does: str
    do: str
    does_not: str
    success: sp.Rational

    def fill(self, question: str) -> str:
        """Put the words of these trials into a question."""
        for mark, words in (
            ("NOUN", self.noun),
            ("DOES_NOT", self.does_not),
            ("DOES", self.does),
            ("DO", self.do),
        ):
            question = question.replace(mark, words)
        return question


# For each kind of trial: its noun, "it does", "they do", "it does not"; then the opening for a
# number of trials ('COUNT' is a whole number or $n$) and the opening for trials that go on.
EACH = " with probability <n>, independently of the others. <rest>"
SCENES = (
    (
        ("part", "is defective", "are defective", "is not"),
        "A machine makes COUNT parts. Each part is defective" + EACH,
        "A machine makes one part after another. Each part is defective" + EACH,
    ),
    (
        ("call", "is a complaint", "are complaints", "is not"),
        "An office receives COUNT calls. Each call is a complaint" + EACH,
        "An office receives one call after another. Each call is a complaint" + EACH,
    ),
    (
        ("shot", "hits the target", "hit the target", "does not"),
        "A player takes COUNT shots. Each shot hits the target" + EACH,
        "A player takes one shot after another. Each shot hits the target" + EACH,
    ),
    (
        ("seed", "germinates", "germinate", "does not"),
        "A gardener plants COUNT seeds. Each seed germinates" + EACH,
        "A gardener plants one seed after another. Each seed germinates" + EACH,
    ),
    (
        ("draw", "gives a red ball", "give a red ball", "does not"),
        "An urn holds <urn>, and no other balls. A ball is drawn at random and put back, and this "
        "is done COUNT times. <rest>",
        "An urn holds <urn>, and no other balls. A ball is drawn at random and put back, and this "
        "is done again and again. <rest>",
    ),
    (
        ("roll", "shows FACE", "show FACE", "does not"),
        "A fair six-sided die is rolled COUNT times. <rest>",
        "A fair six-sided die is rolled again and again. <rest>",
    ),
)

# Everything that a roll can be asked to show, with the faces for which it does.
FACES = range(1, 7)
FACE_EVENTS: dict[str, list[int]] = {
    "an even number": [face for face in FACES if face % 2 == 0],
    "an odd number": [face for face in FACES if face % 2 == 1],
    **{f"a multiple of {k}": [f for f in FACES if f % k == 0] for k in range(2, 7)},
    **{f"a number less than {k}": [f for f in FACES if f < k] for k in range(2, 7)},
    **{f"a number greater than {k}": [f for f in FACES if f > k] for k in range(1, 6)},
    **{f"the number {k}": [k] for k in FACES},
}

FINITE: list[tuple[str, Callable[..., Answer]]] = []
UNKNOWN_NUMBER: list[tuple[str, Callable[..., Answer]]] = []
ENDLESS: list[tuple[str, Callable[..., Answer]]] = []


def question(
    questions: list[tuple[str, Callable[..., Answer]]], *parts: str
) -> Callable[[Callable[..., Answer]], Callable[..., Answer]]:
    """Register a function for one question about repeated trials."""

    def register(function: Callable[..., Answer]) -> Callable[..., Answer]:
        questions.append(("".join(parts), function))
        return function

    return register


def trials_for(words: Sequence[str], opening_data: list[Any], rest: str) -> Trials:
    """Work out the probability of a success from the opening, for a die from the question."""
    noun, does, do, does_not = words
    if noun == "roll":
        named = [event for event in FACE_EVENTS if f" {event}" in rest]
        need(len(named) == 1, "what a roll must show")
        event = named[0]
        success = R(len(FACE_EVENTS[event]), 6)
        return Trials(noun, f"shows {event}", f"show {event}", does_not, success)
    given = opening_data[0]
    if noun == "draw":
        need(set(given) == {"red", "blue"}, "colours of the balls")
        given = R(given["red"], sum(given.values()))
    return Trials(noun, does, do, does_not, chance(given))


def trial_rules(prompt: str) -> Iterator[Callable[[], Answer]]:
    """All questions about repeated trials that fit the whole text, ready to be answered."""
    for words, counted, endless in SCENES:
        for opening, questions in (
            (counted.replace("COUNT", "<i>"), FINITE),
            (counted.replace("COUNT", "$n$"), UNKNOWN_NUMBER),
            (endless, ENDLESS),
        ):
            data = template(opening).read(prompt)
            if data is None:
                continue
            *known, rest = data
            count = [known.pop(1 if words[0] == "draw" else 0)] if questions is FINITE else []
            trials = trials_for(words, known, rest)
            for text, function in questions:
                asked = template(trials.fill(text)).read(rest)
                if asked is not None:
                    yield partial(function, trials.success, *count, *asked)


def successes(p: sp.Rational, count: int) -> list[sp.Rational]:
    """Distribution of the number of successes, one trial added after another."""
    need(count >= 1, "no trials")
    table = [R(1)]
    for _ in range(count):
        table = [
            (table[k] * (1 - p) if k < len(table) else 0) + (table[k - 1] * p if k else 0)
            for k in range(len(table) + 1)
        ]
    return table


def binomial(p: sp.Rational, count: int) -> list[sp.Rational]:
    """The same distribution from the binomial formula."""
    return [math.comb(count, k) * p**k * (1 - p) ** (count - k) for k in range(count + 1)]


@question(
    FINITE,
    "What is the probability that the number of NOUNs that DO is <at least|at most|exactly> <i>?",
)
def number_of_successes(p: sp.Rational, count: int, kind: str, limit: int) -> Answer:
    need(0 <= limit <= count, "a limit above the number of trials")
    inside = in_range(kind, limit)
    step_by_step, formula = successes(p, count), binomial(p, count)
    return (
        total(step_by_step[k] for k in range(count + 1) if inside(k)),
        1 - total(formula[k] for k in range(count + 1) if not inside(k)),
    )


@question(
    FINITE,
    "What is the probability that the number of NOUNs that DO is at least <i> and at most <i>?",
)
def successes_between(p: sp.Rational, count: int, low: int, high: int) -> Answer:
    need(low < high <= count, "limits in the wrong order or above the number of trials")
    step_by_step, formula = successes(p, count), binomial(p, count)
    return total(step_by_step[low : high + 1]), 1 - total(formula[:low] + formula[high + 1 :])


@question(FINITE, "What is the probability that at least one NOUN DOES?")
def at_least_one_success(p: sp.Rational, count: int) -> Answer:
    return total(successes(p, count)[1:]), 1 - (1 - p) ** count


@question(
    FINITE,
    "Given that at least one NOUN DOES, what is the probability that the number of NOUNs that DO "
    "is exactly <i>?",
)
def successes_given_one(p: sp.Rational, count: int, wanted: int) -> Answer:
    need(1 <= wanted <= count, "a number of successes that cannot occur")
    table = successes(p, count)
    return (
        table[wanted] / total(table[1:]),
        binomial(p, count)[wanted] / (1 - (1 - p) ** count),
    )


@question(FINITE, "What is the most probable number of NOUNs that DO?")
def most_probable_number(p: sp.Rational, count: int) -> Answer:
    table = successes(p, count)
    best = [k for k, value in enumerate(table) if value == max(table)]
    need(len(best) == 1, "two numbers are equally probable")
    return sp.Integer(best[0]), sp.floor((count + 1) * p)


@question(
    UNKNOWN_NUMBER,
    "What is the least number $n$ for which the probability that at least one NOUN DOES is at "
    "least <n>?",
)
def least_number_of_trials(p: sp.Rational, goal: sp.Rational) -> Answer:
    chance(goal)
    count, none_yet = 0, R(1)
    while 1 - none_yet < goal:
        none_yet *= 1 - p
        count += 1
        need(count <= 10_000, "too many trials")
    if 1 - none_yet == goal:
        return sp.Integer(count), mp.log(decimal(1 - goal)) / mp.log(decimal(1 - p))
    return sp.Integer(count), mp.ceil(mp.log(decimal(1 - goal)) / mp.log(decimal(1 - p)))


@question(ENDLESS, "What is the probability that none of the first <i> NOUNs DOES?")
def none_of_the_first(p: sp.Rational, count: int) -> Answer:
    need(count >= 2, "a plural for one trial")
    return successes(p, count)[0], 1 - total(p * (1 - p) ** k for k in range(count))


@question(ENDLESS, "What is the probability that NOUN number <i> is the <o> NOUN that DOES?")
def kth_success_at(p: sp.Rational, place: int, wanted: int) -> Answer:
    need(place >= wanted, "more successes than trials")
    before = successes(p, place - 1)[wanted - 1] if place > 1 else R(1)
    reached = [total(binomial(p, count)[wanted:]) for count in (place, place - 1)]
    return before * p, reached[0] - reached[1]


@question(
    ENDLESS,
    "What is the probability that the first NOUN that DOES is among the first <i> NOUNs?",
)
def first_success_among(p: sp.Rational, count: int) -> Answer:
    need(count >= 2, "a plural for one trial")
    return total(p * (1 - p) ** k for k in range(count)), 1 - successes(p, count)[0]


@question(
    ENDLESS,
    "Given that none of the first <i> NOUNs DOES, what is the probability that "
    "<none|at least one> of the first <i> NOUNs DOES?",
)
def no_memory(p: sp.Rational, known: int, kind: str, count: int) -> Answer:
    need(2 <= known < count, "the second number must be greater than the first")
    still_none = successes(p, count)[0] / successes(p, known)[0]
    later = total(p * (1 - p) ** k for k in range(count - known))
    return (still_none, 1 - later) if kind == "none" else (1 - still_none, later)


def waiting_time(p: sp.Rational, wanted: int) -> Answer:
    """Expected number of trials up to the success with a given number."""
    need(wanted >= 1, "no success to wait for")
    steps = expected_steps(0, lambda k: [(p, k + 1), (1 - p, k)], lambda k: k == wanted)
    return steps, wanted / p


@question(
    ENDLESS, "What is the expected number of NOUNs up to and including the <o> NOUN that DOES?"
)
def expected_up_to(p: sp.Rational, wanted: int) -> Answer:
    return waiting_time(p, wanted)


@question(
    ENDLESS,
    "What is the expected number of NOUNs until there have been <w> NOUNs that DO, the last of "
    "these <w> NOUNs included?",
)
def expected_until(p: sp.Rational, wanted: int, again: int) -> Answer:
    need(wanted == again >= 2, "the two numbers in the text differ")
    return waiting_time(p, wanted)


@question(
    ENDLESS,
    "This goes on until there has been at least one NOUN that DOES and at least one that "
    "DOES_NOT. What is the expected number of NOUNs?",
)
def expected_until_both(p: sp.Rational) -> Answer:
    steps = expected_steps(
        frozenset(),
        lambda seen: [(p, seen | {"yes"}), (1 - p, seen | {"no"})],
        lambda seen: len(seen) == 2,
    )
    return steps, 1 / p + 1 / (1 - p) - 1


@question(
    ENDLESS,
    "What is the expected number of NOUNs until, for the first time, <w> NOUNs in a row DO, "
    "the last of these <w> NOUNs included?",
)
def expected_until_run(p: sp.Rational, length: int, again: int) -> Answer:
    need(length == again >= 2, "the two numbers in the text differ")
    steps = expected_steps(0, lambda k: [(p, k + 1), (1 - p, 0)], lambda k: k == length)
    return steps, total(1 / p**k for k in range(1, length + 1))


@question(
    ENDLESS,
    "The NOUNs are numbered 1, 2, 3 and so on. What is the probability that the first NOUN that "
    "DOES has an <even|odd> place in this numbering?",
)
def parity_of_first(p: sp.Rational, parity: str) -> Answer:
    # Two trials without a success bring the game back to its start.
    in_one_pass = (1 - p) * p if parity == "even" else p
    series = mp.nsum(lambda k: decimal(in_one_pass) * decimal((1 - p) ** 2) ** k, [0, mp.inf])
    return in_one_pass / (1 - (1 - p) ** 2), series


# ---------------------------------------------------------------------------------------------
# Other questions about repeated trials
# ---------------------------------------------------------------------------------------------

UNNAMED_TRIALS = (
    "The number of successes in $n$ independent trials with the same probability of success in "
    "each trial has a mean of <n> and a variance of <n>. "
)


def trials_from_moments(mean: sp.Rational, variance: sp.Rational) -> tuple[int, sp.Rational]:
    """Number of trials and probability of success from mean and variance."""
    need(0 < variance < mean, "no such distribution")
    p = 1 - variance / mean
    count = mean / p
    need(count.is_integer, "the number of trials is not whole")
    return int(count), p


@rule(UNNAMED_TRIALS, "What is the number $n$ of trials?")
def number_of_trials(mean: sp.Rational, variance: sp.Rational) -> Answer:
    count, p = trials_from_moments(mean, variance)
    need(moments((q, k) for k, q in enumerate(successes(p, count))) == (mean, variance), "moments")
    return sp.Integer(count), mean**2 / (mean - variance)


@rule(UNNAMED_TRIALS, "What is the probability of exactly <i> <success|successes>?")
def successes_from_moments(
    mean: sp.Rational, variance: sp.Rational, wanted: int, noun: str
) -> Answer:
    verb(wanted, "success", "successes", noun)
    count, p = trials_from_moments(mean, variance)
    need(wanted <= count, "more successes than trials")
    return successes(p, count)[wanted], binomial(p, count)[wanted]


@rule(
    "Anna tosses a fair coin <i> times, and Ben tosses a fair coin <i> times. All tosses are "
    "independent. What is the probability that Anna gets <exactly as many heads as|more heads "
    "than> Ben?"
)
def heads_of_two(anna: int, ben: int, kind: str) -> Answer:
    one, two = successes(R(1, 2), anna), successes(R(1, 2), ben)
    equal = kind.startswith("exactly")
    table = total(
        p * q for a, p in enumerate(one) for b, q in enumerate(two) if (a == b if equal else a > b)
    )
    # The heads of Anna and the tails of Ben together: a sum of anna + ben fair tosses.
    together = range(ben, ben + 1) if equal else range(ben + 1, anna + ben + 1)
    return table, R(sum(choose(anna + ben, k) for k in together), 2 ** (anna + ben))


@rule(
    "Anna and Ben play games against each other until one of them has won <w> games; that player "
    "wins the match. Anna wins each game with probability <p>, independently of the other games, "
    "and no game is a draw. What is the probability that Anna wins the match?"
)
def match_of_games(goal: int, p: sp.Rational) -> Answer:
    chance(p)
    need(goal >= 2, "number of games")

    @cache
    def wins(anna: int, ben: int) -> sp.Rational:
        if goal in {anna, ben}:
            return R(anna == goal)
        return p * wins(anna + 1, ben) + (1 - p) * wins(anna, ben + 1)

    # As if all games were played: Anna wins the match when she wins most of 2 goal - 1 games.
    return wins(0, 0), total(binomial(p, 2 * goal - 1)[goal:])


@rule(
    "In each round of a game, a fair coin is tossed <times>. The game has <i> rounds, and all "
    "tosses are independent. What is the probability that there <is|are> exactly <i> "
    "<round|rounds> with <at least one head|only heads>?"
)
def rounds_of_tosses(
    tosses: int, rounds: int, is_are: str, wanted: int, noun: str, kind: str
) -> Answer:
    verb(wanted, "is", "are", is_are)
    verb(wanted, "round", "rounds", noun)
    need(tosses >= 2 and rounds >= 2 and wanted <= rounds, "numbers of tosses and rounds")
    results = list(itertools.product((True, False), repeat=tosses))
    good = sum(any(r) if kind == "at least one head" else all(r) for r in results)
    formula = R(1, 2**tosses) if kind == "only heads" else 1 - R(1, 2**tosses)
    return successes(R(good, len(results)), rounds)[wanted], binomial(formula, rounds)[wanted]


@rule(
    "A fair coin is tossed <i> times. Given that the number of heads is at least <i>, what is the "
    "probability that the number of heads is exactly <i>?"
)
def heads_given_at_least(tosses: int, least: int, wanted: int) -> Answer:
    need(1 <= least <= wanted <= tosses, "numbers of heads")
    table = successes(R(1, 2), tosses)
    ways = [math.comb(tosses, k) for k in range(least, tosses + 1)]
    return table[wanted] / total(table[least:]), R(math.comb(tosses, wanted), sum(ways))


@rule(
    "Anna and Ben shoot at a target in turn, and Anna shoots first. The first to hit the target "
    "wins. Anna hits with probability <n> at each shot, and Ben with probability <n>, and all "
    "shots are independent. What is the probability that <Anna|Ben> wins?"
)
def shooting_in_turn(anna: sp.Rational, ben: sp.Rational, winner: str) -> Answer:
    both_miss = (1 - chance(anna)) * (1 - chance(ben))
    in_one_round = anna if winner == "Anna" else (1 - anna) * ben
    series = mp.nsum(lambda k: decimal(in_one_round) * decimal(both_miss) ** k, [0, mp.inf])
    return in_one_round / (1 - both_miss), series


def new_numbers(sides: int, wanted: int) -> Answer:
    """Expected number of rolls until some number of different faces has been seen."""
    need(2 <= wanted <= sides, "numbers of a die")
    steps = expected_steps(
        0, lambda k: [(R(k, sides), k), (R(sides - k, sides), k + 1)], lambda k: k == wanted
    )
    return steps, total(R(sides, sides - k) for k in range(wanted))


ROLLED_AGAIN = (
    "A fair die has <i> sides with the numbers from 1 to <i>. It is rolled again and again. What "
    "is the expected number of rolls until "
)


@rule(ROLLED_AGAIN, "all <i> numbers have appeared?")
def all_numbers(sides: int, last: int, wanted: int) -> Answer:
    need(sides == last == wanted, "numbers of a die")
    return new_numbers(sides, wanted)


@rule(ROLLED_AGAIN, "<w> different numbers have appeared?")
def some_numbers(sides: int, last: int, wanted: int) -> Answer:
    need(sides == last, "numbers of a die")
    return new_numbers(sides, wanted)


@rule(
    "A wheel has <i> equal sectors, of which <w> <is|are> red, <w> <is|are> blue and <w> <is|are> "
    "green. The wheel is spun again and again, and at each spin each sector comes up with the "
    "same probability, independently of the other spins. What is the expected number of spins "
    "until each of the three colours has come up at least once?"
)
def wheel_of_colours(sectors: int, *named: Any) -> Answer:
    counts, verbs = named[::2], named[1::2]
    for count, found in zip(counts, verbs, strict=True):
        verb(count, "is", "are", found)
    need(sum(counts) == sectors and min(counts) > 0, "sectors of the wheel")
    steps = expected_steps(
        frozenset(),
        lambda seen: [(R(count, sectors), seen | {i}) for i, count in enumerate(counts)],
        lambda seen: len(seen) == 3,
    )
    # The longest of three waiting times, by inclusion and exclusion.
    second = total(
        (-1) ** (size + 1) * R(sectors, sum(group))
        for size in (1, 2, 3)
        for group in itertools.combinations(counts, size)
    )
    return steps, second


# ---------------------------------------------------------------------------------------------
# Balls drawn from an urn, cards, gloves
# ---------------------------------------------------------------------------------------------

Draws = tuple[str, ...]

URN = "An urn holds <urn>, and no other balls. "


def draws_in_order(contents: dict[str, int], count: int) -> dict[Draws, sp.Rational]:
    """All sequences of colours, drawn ball by ball without replacement, with probabilities."""
    need(1 <= count <= sum(contents.values()), "more draws than balls")
    states: dict[Draws, sp.Rational] = {(): R(1)}
    for _ in range(count):
        after: dict[Draws, sp.Rational] = {}
        for drawn, p in states.items():
            left = {colour: n - drawn.count(colour) for colour, n in contents.items()}
            for colour, n in left.items():
                if n > 0:
                    after[*drawn, colour] = p * R(n, sum(left.values()))
        states = after
    return states


def ways_for(contents: dict[str, int], drawn: Draws) -> int:
    """Number of ways to draw single, distinguishable balls that show this order of colours."""
    return math.prod(math.perm(n, drawn.count(colour)) for colour, n in contents.items())


def urn_probability(
    contents: dict[str, int], count: int, event: Any, given: Any = lambda _: True
) -> Answer:
    """P(event | given): from the draws one by one, and by counting ordered draws of balls."""
    table = draws_in_order(contents, count)
    condition = total(p for drawn, p in table.items() if given(drawn))
    need(condition > 0, "the condition can never hold")
    both = total(p for drawn, p in table.items() if given(drawn) and event(drawn))
    sequences = [s for s in itertools.product(contents, repeat=count) if given(s)]
    hits = sum(ways_for(contents, s) for s in sequences if event(s))
    return both / condition, share(hits, sum(ways_for(contents, s) for s in sequences))


@dataclass(frozen=True)
class DrawEvent:
    """An event about the drawn balls: its wording and the test that belongs to it."""

    wording: Template
    needs_order: bool
    build: Callable[..., Any]


EVENTS: list[DrawEvent] = []


def event(text: str, *, needs_order: bool = False) -> Callable[..., Any]:
    """Register the wording of an event; the function gets the number of draws and the data."""

    def register(function: Callable[..., Any]) -> Callable[..., Any]:
        EVENTS.append(DrawEvent(template(text), needs_order, function))
        return function

    return register


@event(" <exactly|at least|at most> <w> of them <is|are> red")
@event(" <exactly|at least|at most> <w> of the drawn balls <is|are> red")
def number_of_red(count: int, kind: str, limit: int, is_are: str) -> Any:
    verb(limit, "is", "are", is_are)
    need(1 <= limit <= count, "more red balls than draws")
    inside = in_range(kind, limit)
    return lambda drawn: inside(drawn.count("red"))


@event(" at least one of the two balls is red")
def one_of_two(count: int) -> Any:
    need(count == 2, "two balls")
    return lambda drawn: "red" in drawn


@event(" both are red")
@event(" both of them are red")
def both_red(count: int) -> Any:
    need(count == 2, "two balls")
    return lambda drawn: set(drawn) == {"red"}


@event(" all <w> of them are red")
def all_red(count: int, named: int) -> Any:
    need(count == named >= 3, "the number of drawn balls")
    return lambda drawn: set(drawn) == {"red"}


@event(" <both|all the> drawn balls have the same colour")
def one_colour(count: int, words: str) -> Any:
    verb(count - 1, "both", "all the", words)
    return lambda drawn: len(set(drawn)) == 1


@event(" there is at least one ball of each colour among the drawn balls")
def every_colour(_: int) -> Any:
    return lambda drawn: set(drawn) == {"red", "blue", "green"}


@event(" more red balls than blue balls are drawn")
def more_red(_: int) -> Any:
    return lambda drawn: drawn.count("red") > drawn.count("blue")


@event(", of the drawn balls, <w> <is|are> red, <w> <is|are> blue and <w> <is|are> green")
def composition(count: int, *named: Any) -> Any:
    counts, verbs = named[::2], named[1::2]
    for number, found in zip(counts, verbs, strict=True):
        verb(number, "is", "are", found)
    need(sum(counts) == count, "the number of drawn balls")
    return lambda drawn: tuple(drawn.count(colour) for colour in COLOURS) == counts


@event(" the first is <colour> and the second is <colour>", needs_order=True)
@event(" the first is <colour>, the second is <colour> and the third is <colour>", needs_order=True)
def order_of_colours(count: int, *wanted: str) -> Any:
    need(count == len(wanted), "the number of drawn balls")
    return lambda drawn: drawn == wanted


@event(" the <o> ball is <colour>", needs_order=True)
def colour_at(count: int, place: int, colour: str) -> Any:
    need(place <= count, "more balls than draws")
    return lambda drawn: drawn[place - 1] == colour


@event(
    " the first ball and the last of the <w> balls have <the same colour|different colours>",
    needs_order=True,
)
def first_and_last(count: int, named: int, kind: str) -> Any:
    need(count == named >= 3, "the number of drawn balls")
    return lambda drawn: (drawn[0] == drawn[-1]) == (kind == "the same colour")


def draw_event(text: str, contents: dict[str, int], count: int, ordered: bool) -> Any:
    """Find the one event with this wording."""
    found = [(known, known.wording.read(text)) for known in EVENTS]
    fitting = [(known, data) for known, data in found if data is not None]
    need(len(fitting) == 1, f"an event that is not known: {text.strip()}")
    known, data = fitting[0]
    need(ordered or not known.needs_order, "the text does not say that the balls have an order")
    need("each colour" not in text or len(contents) == 3, "colours of the balls")
    need(all(word not in COLOURS or word in contents for word in data), "colours of the balls")
    return known.build(count, *data)


DRAWN = (
    URN + "From it, <w> balls are drawn at random<, one after another and|> without replacement. "
)


@rule(DRAWN, "What is the probability that<event>?")
def balls_drawn(contents: dict[str, int], count: int, order: str, wanted: str) -> Answer:
    need(count >= 2, "a plural for one ball")
    return urn_probability(contents, count, draw_event(wanted, contents, count, bool(order)))


@rule(DRAWN, "Given that<event>, what is the probability that<event>?")
def balls_drawn_given(
    contents: dict[str, int], count: int, order: str, known: str, wanted: str
) -> Answer:
    need(count >= 2, "a plural for one ball")
    condition = draw_event(known, contents, count, bool(order))
    return urn_probability(
        contents, count, draw_event(wanted, contents, count, bool(order)), condition
    )


@rule(
    URN,
    "The balls are drawn at random, one after another and without replacement, until the urn is "
    "empty. What is the probability that the <o> red ball comes at the <o> draw?",
)
def red_ball_at_draw(contents: dict[str, int], wanted: int, place: int) -> Answer:
    need(set(contents) == {"red", "blue"}, "colours of the balls")
    red, size = contents["red"], sum(contents.values())
    need(wanted <= min(place, red) and place <= size, "a draw that cannot occur")
    table = draws_in_order(contents, place)
    first = total(p for s, p in table.items() if s[-1] == "red" and s.count("red") == wanted)
    ways = choose(place - 1, wanted - 1) * choose(size - place, red - wanted)
    return first, R(ways, choose(size, red))


@rule(
    URN,
    "Balls are drawn at random, one after another and without replacement, until a red ball is "
    "drawn. What is the expected number of draws, the draw of the red ball included?",
)
def draws_until_red(contents: dict[str, int]) -> Answer:
    need(set(contents) == {"red", "blue"}, "colours of the balls")
    red, blue = contents["red"], contents["blue"]
    none_yet, mean = R(1), R(0)
    for draw in range(1, blue + 2):
        p = R(red, red + blue - draw + 1)
        mean += draw * none_yet * p
        none_yet *= 1 - p
    # The red balls cut the blue ones into red + 1 parts of the same expected length.
    return mean, 1 + R(blue, red + 1)


# The kinds of cards: how many a deck has, and the words for one and for several of them.
CARDS = (
    (26, "a red card", "red cards"),
    (13, "a heart", "hearts"),
    (12, "a picture card", "picture cards"),
    (4, "an ace", "aces"),
)


def cards_drawn(
    good: int, one: str, several: str, count: int, wanted: int, is_are: str, words: str
) -> Answer:
    verb(wanted, "is", "are", is_are)
    verb(wanted, one, several, words)
    need(count >= 2 and 1 <= wanted <= min(count, good), "numbers of cards")
    table = draws_in_order({"red": good, "blue": 52 - good}, count)
    ways = choose(good, wanted) * choose(52 - good, count - wanted)
    return (
        total(p for drawn, p in table.items() if drawn.count("red") == wanted),
        R(ways, choose(52, count)),
    )


for in_deck, one_card, cards in CARDS:
    rule(
        f"A deck of 52 cards has exactly {in_deck} {cards}. From the deck, <w> cards are drawn at "
        "random without replacement. What is the probability that exactly <w> of the drawn cards "
        f"<is|are> <{one_card}|{cards}>?"
    )(partial(cards_drawn, in_deck, one_card, cards))


@rule(
    "A drawer holds <i> pairs of gloves, each pair of a different colour, so that two gloves make a "
    "pair only if they have the same colour. From the <i> gloves, <w> are drawn at random without "
    "replacement. What is the probability that <exactly one pair is among them|no two of them make "
    "a pair>?"
)
def gloves(pairs: int, size: int, count: int, kind: str) -> Answer:
    need(size == 2 * pairs and 2 <= count <= size, "numbers of gloves")
    wanted = 1 if kind.startswith("exactly") else 0
    hits = cases = 0
    for drawn in subsets(size, count):
        colours = {glove // 2 for glove in drawn}
        cases += 1
        hits += count - len(colours) == wanted
    single = count - 2 * wanted
    ways = choose(pairs, wanted) * choose(pairs - wanted, single) * 2**single if single >= 0 else 0
    return share(hits, cases), R(ways, choose(size, count))


# ---------------------------------------------------------------------------------------------
# Conditional probability and Bayes
# ---------------------------------------------------------------------------------------------


def cause(joint: Sequence[sp.Rational], wanted: int) -> Answer:
    """P(cause | observation) from the probabilities of each cause together with the observation.

    The second way counts whole cases in a population that is large enough.
    """
    need(sum(joint) > 0, "the observation cannot occur")
    size = math.lcm(*(int(p.q) for p in joint))
    counts = [int(p * size) for p in joint]
    return joint[wanted] / total(joint), share(counts[wanted], sum(counts))


DISEASE_TEST = (
    "In a population, <n>% of the people have a disease. A test for it is positive for <n>% of the "
    "people who have the disease, and negative for <n>% of the people who do not have it. A person "
    "chosen at random from this population is tested"
)
HAS_DISEASE = (
    " What is the probability, as a number between 0 and 1, that the person has the disease?"
)


def after_tests(
    sick: sp.Rational, positive_if_sick: sp.Rational, negative_if_well: sp.Rational, *results: bool
) -> Answer:
    """Probability of the disease after some independent test results (True for positive)."""
    sick, hit, miss = percent(sick), percent(positive_if_sick), 1 - percent(negative_if_well)
    ill, well = sick, 1 - sick
    for positive in results:
        ill *= hit if positive else 1 - hit
        well *= miss if positive else 1 - miss
    return cause([ill, well], 0)


@rule(DISEASE_TEST, ", and the test is <positive|negative>.", HAS_DISEASE)
def one_test(sick: sp.Rational, hit: sp.Rational, clear: sp.Rational, result: str) -> Answer:
    return after_tests(sick, hit, clear, result == "positive")


TWO_TESTS = (
    " twice. For people who have the disease, and also for people who do not have it, the results of "
    "the two tests are independent. "
)


@rule(DISEASE_TEST, TWO_TESTS, "Both tests are <positive|negative>.", HAS_DISEASE)
def two_equal_tests(sick: sp.Rational, hit: sp.Rational, clear: sp.Rational, result: str) -> Answer:
    return after_tests(sick, hit, clear, result == "positive", result == "positive")


@rule(
    DISEASE_TEST,
    TWO_TESTS,
    "The first test is <positive|negative> and the second is <positive|negative>.",
    HAS_DISEASE,
)
def two_different_tests(
    sick: sp.Rational, hit: sp.Rational, clear: sp.Rational, first: str, second: str
) -> Answer:
    need(first != second, "two equal results are worded in another way")
    return after_tests(sick, hit, clear, first == "positive", second == "positive")


@rule(
    "A test for a disease is positive for <n>% of the people who have the disease, and negative for "
    "<n>% of the people who do not have it. All people in a population are tested. Among those whose "
    "test is positive, the share of people who have the disease is $<f>$. What share of the "
    "population has the disease, as a number between 0 and 1?"
)
def share_of_the_sick(hit: sp.Rational, clear: sp.Rational, found: sp.Rational) -> Answer:
    hit, false_alarm = percent(hit), 1 - percent(clear)
    chance(found)
    p = sp.Symbol("p")
    solutions = sp.solve(p * hit - found * (p * hit + (1 - p) * false_alarm), p)
    need(len(solutions) == 1 and 0 < solutions[0] < 1, "no single share")
    odds = found / (1 - found) * false_alarm / hit
    return solutions[0], odds / (1 + odds)


TWO_MACHINES = (
    "In a factory, machine A makes <n>% and machine B makes <n>% of all parts. It is known that "
    "<n>% of the parts from machine A and <n>% of the parts from machine B are defective. "
)
THREE_MACHINES = (
    "In a factory, machine A makes <n>%, machine B makes <n>% and machine C makes <n>% of all parts. "
    "It is known that <n>% of the parts from machine A, <n>% of the parts from machine B and <n>% of "
    "the parts from machine C are defective. "
)


def machine_of_a_part(*data: Any) -> Answer:
    *values, result, machine = data
    half = len(values) // 2
    need(sum(values[:half]) == 100, "the shares of the machines do not add up to 100%")
    rates = [percent(value) for value in values[half:]]
    if result == "not defective":
        rates = [1 - rate for rate in rates]
    joint = [percent(made) * rate for made, rate in zip(values[:half], rates, strict=True)]
    return cause(joint, "ABC".index(machine))


PART_CHOSEN = (
    "A part is chosen at random from all parts, and it is <defective|not defective>. What is the "
    "probability, as a number between 0 and 1, that it was made by machine "
)
rule(TWO_MACHINES, PART_CHOSEN, "<A|B>?")(machine_of_a_part)
rule(THREE_MACHINES, PART_CHOSEN, "<A|B|C>?")(machine_of_a_part)


URNS = "Urn I holds <urn>, and no other balls. Urn II holds <urn>, and no other balls. "


@rule(
    URNS,
    "One of the two urns is chosen by tossing a fair coin, and a ball is drawn at random from it. "
    "The ball is red. What is the probability that it comes from urn I?",
)
def urn_by_coin(one: dict[str, int], two: dict[str, int]) -> Answer:
    return cause([draws_in_order(urn, 1)["red",] / 2 for urn in (one, two)], 0)


@rule(
    URNS,
    "A fair six-sided die is rolled. If it shows <faces>, urn I is chosen; otherwise urn II is "
    "chosen. From the chosen urn, two balls are drawn at random without replacement. Both balls are "
    "red. What is the probability that urn I was chosen?",
)
def urn_by_die(one: dict[str, int], two: dict[str, int], faces: list[int]) -> Answer:
    p = R(len(faces), 6)
    both = [draws_in_order(urn, 2).get(("red", "red"), R(0)) for urn in (one, two)]
    return cause([p * both[0], (1 - p) * both[1]], 0)


@rule(
    URNS,
    "A fair six-sided die is rolled. If it shows <faces>, a ball is drawn at random from urn I; "
    "otherwise a ball is drawn at random from urn II. What is the probability that the drawn ball is "
    "<red|blue>?",
)
def ball_by_die(one: dict[str, int], two: dict[str, int], faces: list[int], colour: str) -> Answer:
    p = R(len(faces), 6)
    sizes = sum(one.values()), sum(two.values())
    # Each face with each ball, every pair equally likely once both urns have the same size.
    hits = len(faces) * one[colour] * sizes[1] + (6 - len(faces)) * two[colour] * sizes[0]
    first = p * draws_in_order(one, 1)[colour,] + (1 - p) * draws_in_order(two, 1)[colour,]
    return first, R(hits, 6 * sizes[0] * sizes[1])


MOVED = (
    URNS
    + "A ball is drawn at random from urn I and put into urn II. Then a ball is drawn at random "
    "from urn II. "
)


def moved_ball(one: dict[str, int], two: dict[str, int]) -> tuple[dict[Any, Any], Counter[Any]]:
    """(Colour moved, colour drawn): probabilities, and counts over pairs of single balls."""
    need(set(one) == set(two), "colours of the balls")
    table = {}
    for moved, n in one.items():
        after = {colour: k + (colour == moved) for colour, k in two.items()}
        for drawn, k in after.items():
            table[moved, drawn] = R(n, sum(one.values())) * R(k, sum(after.values()))
    first, second = (list(Counter(urn).elements()) for urn in (one, two))
    return table, Counter((moved, drawn) for moved in first for drawn in [*second, moved])


@rule(MOVED, "What is the probability that the ball drawn from urn II is <red|blue>?")
def ball_after_moving(one: dict[str, int], two: dict[str, int], colour: str) -> Answer:
    table, counts = moved_ball(one, two)
    return (
        total(p for (_, drawn), p in table.items() if drawn == colour),
        share(sum(n for (_, drawn), n in counts.items() if drawn == colour), counts.total()),
    )


@rule(
    MOVED,
    "Given that the ball drawn from urn II is <red|blue>, what is the probability that the ball "
    "moved from urn I was <red|blue>?",
)
def ball_that_was_moved(one: dict[str, int], two: dict[str, int], drawn: str, moved: str) -> Answer:
    table, counts = moved_ball(one, two)
    return (
        table[moved, drawn] / total(table[colour, drawn] for colour in one),
        share(counts[moved, drawn], sum(counts[colour, drawn] for colour in one)),
    )


@rule(
    URN,
    "A ball is drawn at random and put back, together with <i> more balls of the same colour. Then a "
    "second ball is drawn at random from the urn. Given that the second ball is red, what is the "
    "probability that the first ball was red?",
)
def ball_put_back_with_more(contents: dict[str, int], added: int) -> Answer:
    need(added >= 2, "a plural for one ball")
    size = sum(contents.values())
    joint = {
        colour: R(n, size) * R(contents["red"] + added * (colour == "red"), size + added)
        for colour, n in contents.items()
    }
    balls = list(Counter(contents).elements())
    pairs = Counter(
        first for first in balls for second in balls + [first] * added if second == "red"
    )
    return joint["red"] / total(joint.values()), share(pairs["red"], pairs.total())


@rule(
    "One coin is fair. Another coin shows heads with probability <n>. One of the two coins is chosen "
    "at random, each with probability 0.5. The chosen coin is tossed <once, and it shows heads|"
    "twice, and it shows heads each time|three times, and it shows heads each time|four times, and "
    "it shows heads each time|five times, and it shows heads each time>. For each of the two coins, "
    "its tosses are independent of each other. What is the probability that the same coin shows "
    "heads at the next toss?"
)
def next_toss(p: sp.Rational, seen: str) -> Answer:
    chance(p)
    first = seen.split(" ", maxsplit=1)[0]
    count = {"once,": 1, "twice,": 2}.get(first) or number_word(first)
    fair = cause([R(1, 2) ** count / 2, p**count / 2], 0)[0]
    ratio = (R(1, 2) ** (count + 1) + p ** (count + 1)) / (R(1, 2) ** count + p**count)
    return fair / 2 + (1 - fair) * p, ratio


@rule(
    "Of <i> students, <i> study French and the others do not. Of those who study French, <i> also "
    "study Spanish; of those who do not study French, <i> study Spanish. One of all these students "
    "is chosen at random. Given that the chosen student <studies|does not study> Spanish, what is "
    "the probability that the student studies French?"
)
def students(size: int, french: int, both: int, only_spanish: int, kind: str) -> Answer:
    others = size - french
    need(0 < french < size, "a table that is not possible")
    need(both <= french and only_spanish <= others, "a table that is not possible")
    if kind != "studies":
        both, only_spanish = french - both, others - only_spanish
    joint = [R(french, size) * R(both, french), R(others, size) * R(only_spanish, others)]
    return share(both, both + only_spanish), cause(joint, 0)[0]


# ---------------------------------------------------------------------------------------------
# Events, unions, dice
# ---------------------------------------------------------------------------------------------

TWO_EVENTS = (
    "Two events $A$ and $B$ have probabilities $P(A) = <n>$ and $P(B) = <n>$. The probability that "
    "both occur is <n>. "
)


def two_event_table(
    a: sp.Rational, b: sp.Rational, both: sp.Rational
) -> tuple[sp.Rational, sp.Rational, sp.Rational, sp.Rational]:
    """Probabilities of both, only A, only B and neither."""
    table = both, a - both, b - both, 1 - a - b + both
    need(all(p >= 0 for p in table), "probabilities that cannot occur together")
    return table


@rule(TWO_EVENTS, "What is the conditional probability of $A$, given that $B$ occurs?")
def conditional(a: sp.Rational, b: sp.Rational, both: sp.Rational) -> Answer:
    table = two_event_table(a, b, both)
    return both / chance(b), table[0] / (table[0] + table[2])


@rule(TWO_EVENTS, "What is the probability that neither of the two events occurs?")
def neither(a: sp.Rational, b: sp.Rational, both: sp.Rational) -> Answer:
    _, only_a, only_b, none = two_event_table(a, b, both)
    return none, 1 - (only_a + only_b + both)


@rule(TWO_EVENTS, "What is the probability that <at least|exactly> one of the two events occurs?")
def one_of_two_events(a: sp.Rational, b: sp.Rational, both: sp.Rational, kind: str) -> Answer:
    _, only_a, only_b, none = two_event_table(a, b, both)
    if kind == "exactly":
        return only_a + only_b, a + b - 2 * both
    return only_a + only_b + both, 1 - none


@rule(
    "Three events $A$, $B$ and $C$ have probabilities $P(A) = <n>$, $P(B) = <n>$ and $P(C) = <n>$. The probability "
    "that $A$ and $B$ both occur is <n>, that $A$ and $C$ both occur is <n>, and that $B$ and $C$ "
    "both occur is <n>. The probability that all three occur is <n>. What is the probability that "
    "<none|exactly one|at least one> of the three events occurs?"
)
def three_events(*data: Any) -> Answer:
    *given, kind = data
    a, b, c, ab, ac, bc, every = given
    only = a - ab - ac + every, b - ab - bc + every, c - ac - bc + every
    pairs = ab - every, ac - every, bc - every
    none = 1 - sum(only) - sum(pairs) - every
    need(all(p >= 0 for p in (*only, *pairs, every, none)), "probabilities that cannot occur")
    singles, doubles = a + b + c, ab + ac + bc
    if kind == "none":
        return none, 1 - (singles - doubles + every)
    if kind == "exactly one":
        return total(only), singles - 2 * doubles + 3 * every
    return total(only) + total(pairs) + every, singles - doubles + every


def independent_cases(
    chances: Sequence[sp.Rational], holds: Callable[[tuple[bool, ...]], bool]
) -> sp.Rational:
    """Add up the probabilities of all cases (happens or not, for each) in which a test holds."""
    return total(
        math.prod(
            (p if case else 1 - p for p, case in zip(chances, cases, strict=True)), start=R(1)
        )
        for cases in itertools.product((True, False), repeat=len(chances))
        if holds(cases)
    )


@rule(
    "The events $A$ and $B$ are independent, with $P(A) = <n>$ and $P(B) = <n>$. What is the "
    "probability that <at least one|exactly one|neither> of the two events occurs?"
)
def independent_events(a: sp.Rational, b: sp.Rational, kind: str) -> Answer:
    chance(a)
    chance(b)
    if kind == "neither":
        return independent_cases([a, b], lambda c: not any(c)), (1 - a) * (1 - b)
    if kind == "exactly one":
        return independent_cases([a, b], lambda c: sum(c) == 1), a + b - 2 * a * b
    return independent_cases([a, b], any), a + b - a * b


@rule(
    "On a given day, <w> machines work with probabilities <nums>, independently of one another. What "
    "is the probability that <at least|exactly|at most> <w> of them <works|work>?"
)
def machines_that_work(
    named: int, chances: list[sp.Rational], kind: str, limit: int, found: str
) -> Answer:
    verb(limit, "works", "work", found)
    need(len(chances) == named, "the number of machines")
    need(1 <= limit <= named, "more working machines than there are")
    inside = in_range(kind, limit)
    # Second way: the distribution of the number of working machines, machine by machine.
    table = [R(1)]
    for p in map(chance, chances):
        table = [
            low * (1 - p) + high * p for low, high in zip([*table, 0], [0, *table], strict=True)
        ]
    return (
        independent_cases(chances, lambda cases: inside(sum(cases))),
        total(p for k, p in enumerate(table) if inside(k)),
    )


SYSTEM = (
    "The parts $A$, $B$ and $C$ of a system work with probabilities <n>, <n> and <n>, independently "
    "of one another. The system works exactly when part $A$ works "
)
SYSTEM_WORKS = " What is the probability that the system works?"


@rule(SYSTEM, "and at least one of the parts $B$ and $C$ works.", SYSTEM_WORKS)
def system_in_series(a: sp.Rational, b: sp.Rational, c: sp.Rational) -> Answer:
    chances = [chance(p) for p in (a, b, c)]
    return (
        independent_cases(chances, lambda works: works[0] and (works[1] or works[2])),
        a * (1 - (1 - b) * (1 - c)),
    )


@rule(SYSTEM, "or both of the parts $B$ and $C$ work, or all three work.", SYSTEM_WORKS)
def system_in_parallel(a: sp.Rational, b: sp.Rational, c: sp.Rational) -> Answer:
    chances = [chance(p) for p in (a, b, c)]
    return (
        independent_cases(chances, lambda works: works[0] or (works[1] and works[2])),
        1 - (1 - a) * (1 - b * c),
    )


@rule(
    "The events $A$ and $B$ are independent. The probability of $A$ is <n>, and the probability that "
    "at least one of the two events occurs is <n>. What is the probability of $B$?"
)
def second_event(a: sp.Rational, union: sp.Rational) -> Answer:
    need(0 < a < union < 1, "probabilities that cannot occur together")
    b = sp.Symbol("b")
    (solution,) = sp.solve(a + b - a * b - union, b)
    return solution, 1 - (1 - union) / (1 - a)


@rule(
    "The events $A$ and $B$ are independent, and $A$ is more probable than $B$. The probability that "
    "both occur is <n>, and the probability that neither occurs is <n>. What is the probability of "
    "$A$?"
)
def more_probable_event(both: sp.Rational, none: sp.Rational) -> Answer:
    chance(both)
    chance(none)
    a, b = sp.symbols("a b")
    solutions = [
        (p, q)
        for p, q in sp.solve([a * b - both, (1 - a) * (1 - b) - none], [a, b])
        if p.is_real and q.is_real and 0 <= q < p <= 1
    ]
    need(len(solutions) == 1, "no single answer")
    sum_of_both = 1 - none + both
    return solutions[0][0], (sum_of_both + sp.sqrt(sum_of_both**2 - 4 * both)) / 2


@rule(
    "One of the whole numbers from 1 to <i> is chosen at random, each with the same probability. What "
    "is the probability that the chosen number is divisible by <at least one|none> of the numbers "
    "<nums>?"
)
def divisible(size: int, kind: str, divisors: list[sp.Rational]) -> Answer:
    need(all(d.is_integer and 1 < d <= size for d in divisors), "divisors")
    need(len(set(divisors)) == len(divisors) and size <= LARGEST_ENUMERATION, "divisors")
    chosen = [int(d) for d in divisors]
    hits = sum(any(k % d == 0 for d in chosen) for k in range(1, size + 1))
    by_exclusion = sum(
        (-1) ** (count + 1) * (size // math.lcm(*group))
        for count in range(1, len(chosen) + 1)
        for group in itertools.combinations(chosen, count)
    )
    if kind == "none":
        return R(size - hits, size), 1 - R(by_exclusion, size)
    return R(hits, size), R(by_exclusion, size)


def two_dice(sides: int = 6) -> list[tuple[int, int]]:
    return list(itertools.product(range(1, sides + 1), repeat=2))


def ways_to_sum(value: int, sides: int = 6) -> int:
    """Number of ways to get a sum with two dice."""
    return max(0, sides - abs(value - sides - 1))


def dice_sum(low: int, high: int) -> Answer:
    need(2 <= low <= high <= 12, "sums of two dice")
    hits = sum(low <= a + b <= high for a, b in two_dice())
    return R(hits, 36), R(sum(ways_to_sum(value) for value in range(low, high + 1)), 36)


SUM_OF_TWO = "Two fair six-sided dice are rolled. What is the probability that the sum of the two numbers is "


@rule(SUM_OF_TWO, "<at least|at most|exactly> <i>?")
def sum_of_dice(kind: str, limit: int) -> Answer:
    need(2 <= limit <= 12, "sums of two dice")
    return dice_sum(*{"at least": (limit, 12), "at most": (2, limit)}.get(kind, (limit, limit)))


@rule(SUM_OF_TWO, "at least <i> and at most <i>?")
def sum_of_dice_between(low: int, high: int) -> Answer:
    need(low < high, "limits in the wrong order")
    return dice_sum(low, high)


@rule(
    "Two fair six-sided dice are rolled. Given that the sum of the two numbers is <at least |><i>, "
    "what is the probability that at least one die shows the number <i>?"
)
def die_given_sum(kind: str, value: int, face: int) -> Answer:
    need(2 <= value <= 12 and 1 <= face <= 6, "numbers of a die")
    sums = range(value, 13) if kind else range(value, value + 1)
    given = [dice for dice in two_dice() if sum(dice) in sums]
    first = share(sum(face in dice for dice in given), len(given))
    # One die shows the face: twice the number of partners, but the double only once.
    hits = 2 * sum(face + other in sums for other in range(1, 7)) - (2 * face in sums)
    return first, share(hits, sum(ways_to_sum(s) for s in sums))


DICE = "<W> fair dice are rolled. Each die has <i> sides with the numbers from 1 to <i>. "


@rule(
    DICE,
    "What is the probability that the sum of the two numbers is <i> or at least one die shows the "
    "number <i>, or both?",
)
def sum_or_face(dice: int, sides: int, last: int, value: int, face: int) -> Answer:
    need(dice == 2 and sides == last, "numbers of a die")
    need(2 <= value <= 2 * sides and 1 <= face <= sides, "numbers of a die")
    hits = sum(a + b == value or face in {a, b} for a, b in two_dice(sides))
    partner = value - face
    both = 0 if not 1 <= partner <= sides else 1 if partner == face else 2
    return R(hits, sides**2), R(ways_to_sum(value, sides) + 2 * sides - 1 - both, sides**2)


# ---------------------------------------------------------------------------------------------
# Counting
# ---------------------------------------------------------------------------------------------

SAME_ROLE = "All members of the committee have the same role. "


@rule(
    "A committee of <i> people is chosen from <i> people. ",
    SAME_ROLE,
    "How many different committees are possible?",
)
def committees(chosen: int, size: int) -> Answer:
    need(2 <= chosen < size, "size of the committee")
    return sp.Integer(sum(1 for _ in subsets(size, chosen))), sp.binomial(size, chosen)


@rule(
    "A committee of <i> people is chosen from <i> teachers and <i> students. ",
    SAME_ROLE,
    "How many different committees have <at least|at most|exactly> <i> <teacher|teachers>?",
)
def committees_with_teachers(
    chosen: int, teachers: int, pupils: int, kind: str, limit: int, noun: str
) -> Answer:
    verb(limit, "teacher", "teachers", noun)
    need(2 <= chosen < teachers + pupils and limit <= min(chosen, teachers), "the committee")
    inside = in_range(kind, limit)
    listed = subsets(teachers + pupils, chosen)
    return (
        sp.Integer(sum(inside(sum(person < teachers for person in group)) for group in listed)),
        sp.Integer(
            sum(
                choose(teachers, k) * choose(pupils, chosen - k)
                for k in range(chosen + 1)
                if inside(k)
            )
        ),
    )


@rule(
    "A committee of <i> people is chosen from <i> people, among them Anna and Ben. ",
    SAME_ROLE,
    "In how many different committees is it true that Anna and Ben are <not both on the committee|"
    "either both on the committee or both not on it>?",
)
def committees_with_two_friends(chosen: int, size: int, kind: str) -> Answer:
    need(2 <= chosen < size, "size of the committee")
    wanted = {0, 1} if kind.startswith("not") else {0, 2}
    counted = sum(sum(person < 2 for person in group) in wanted for group in subsets(size, chosen))
    both, none = choose(size - 2, chosen - 2), choose(size - 2, chosen)
    formula = choose(size, chosen) - both if kind.startswith("not") else both + none
    return sp.Integer(counted), sp.Integer(formula)


@rule(
    "A whole number with <i> digits is written with digits from 0 to <i>. The first digit is not 0, "
    "and no digit is used twice in the number. How many such whole numbers are <even|odd|divisible by 5>?"
)
def whole_numbers(length: int, largest: int, kind: str) -> Answer:
    need(2 <= length <= largest + 1 <= 10, "digits")
    divisor, rest = {"even": (2, 0), "odd": (2, 1), "divisible by 5": (5, 0)}[kind]
    need(math.perm(largest + 1, length) <= LARGEST_ENUMERATION, "too many cases to list")
    listed = sum(
        digits[0] != 0
        and sum(digit * 10**place for place, digit in enumerate(reversed(digits))) % divisor == rest
        for digits in itertools.permutations(range(largest + 1), length)
    )
    last_digits = {"even": "02468", "odd": "13579", "divisible by 5": "05"}[kind]
    by_last_digit = sum(
        math.perm(largest, length - 1)
        if last == 0
        else (largest - 1) * math.perm(largest - 1, length - 2)
        for last in map(int, last_digits)
        if last <= largest
    )
    return sp.Integer(listed), sp.Integer(by_last_digit)


@rule(
    "From <i> different books, <i> are chosen and placed in a row on a shelf. Two rows are different "
    "if they hold different books or the same books in a different order. How many different rows are "
    "possible?"
)
def rows_of_books(books: int, chosen: int) -> Answer:
    need(2 <= chosen <= books, "numbers of books")
    place_by_place = math.prod(books - place for place in range(chosen))
    return sp.Integer(place_by_place), sp.binomial(books, chosen) * sp.factorial(chosen)


LINE = (
    " other people stand in a line from left to right. In how many different orders can the people "
    "stand if "
)


def orders_in_line(friends: int, others: int, allowed: Callable[[list[int]], bool]) -> int:
    """Count the orders: every choice of places for the friends, then the others in any order."""
    places = itertools.permutations(range(friends + others), friends)
    return sum(allowed(sorted(chosen)) for chosen in places) * math.factorial(others)


@rule("Anna, Ben and <w>", LINE, "Anna and Ben must not stand next to each other?")
def two_apart(others: int) -> Answer:
    need(others >= 2, "other people")
    listed = orders_in_line(2, others, lambda places: places[1] - places[0] > 1)
    return sp.Integer(listed), sp.factorial(others + 2) - 2 * sp.factorial(others + 1)


@rule(
    "Anna, Ben and <w>",
    LINE,
    "Anna and Ben must stand next to each other, in any order among themselves?",
)
def two_together(others: int) -> Answer:
    need(others >= 2, "other people")
    listed = orders_in_line(2, others, lambda places: places[1] - places[0] == 1)
    return sp.Integer(listed), 2 * sp.factorial(others + 1)


@rule(
    "Anna, Ben, Clara and <w>",
    LINE,
    "no two of Anna, Ben and Clara may stand next to each other?",
)
def three_apart(others: int) -> Answer:
    need(others >= 2, "other people")
    listed = orders_in_line(3, others, lambda p: p[1] - p[0] > 1 and p[2] - p[1] > 1)
    return sp.Integer(listed), sp.factorial(others) * math.perm(others + 1, 3)


@rule(
    "Anna, Ben, Clara and <w>",
    LINE,
    "Anna, Ben and Clara must stand in three neighbouring places, in any order among themselves?",
)
def three_together(others: int) -> Answer:
    need(others >= 2, "other people")
    listed = orders_in_line(3, others, lambda places: places[2] - places[0] == 2)
    return sp.Integer(listed), 6 * sp.factorial(others + 1)


BOXES = (
    "<W> balls that cannot be told apart are put into <i> boxes that are numbered from 1 to <i>. "
)


def ways_to_fill(balls: int, boxes: int, low: int, high: int) -> int:
    """Count the ways box by box."""
    ways = Counter({0: 1})
    for _ in range(boxes):
        after: Counter[int] = Counter()
        for used, count in ways.items():
            for content in range(low, min(high, balls - used) + 1):
                after[used + content] += count
        ways = after
    return ways[balls]


@rule(
    BOXES,
    "Each box must get at least <i> <ball|balls>. In how many different ways can this be done?",
)
def boxes_with_a_least(balls: int, boxes: int, last: int, least: int, noun: str) -> Answer:
    verb(least, "ball", "balls", noun)
    need(boxes == last >= 2 and least >= 1 and balls >= least * boxes, "numbers of balls or boxes")
    left = balls - least * boxes
    return sp.Integer(ways_to_fill(balls, boxes, least, balls)), sp.binomial(
        left + boxes - 1, boxes - 1
    )


@rule(
    BOXES,
    "A box may stay empty, but no box may hold more than <i> <ball|balls>. In how many different ways "
    "can this be done?",
)
def boxes_with_a_most(balls: int, boxes: int, last: int, most: int, noun: str) -> Answer:
    verb(most, "ball", "balls", noun)
    need(boxes == last >= 2 and most >= 1 and balls <= most * boxes, "numbers of balls or boxes")
    formula = sum(
        (-1) ** full
        * choose(boxes, full)
        * choose(balls - full * (most + 1) + boxes - 1, boxes - 1)
        for full in range(boxes + 1)
        if balls >= full * (most + 1)
    )
    return sp.Integer(ways_to_fill(balls, boxes, 0, most)), sp.Integer(formula)


PATH = (
    "A path goes from the point $(0, 0)$ to the point $(<i>, <i>)$. Each step of the path goes 1 to "
    "the right or 1 up. How many such paths "
)


def paths(right: int, up: int, closed: tuple[int, int] | None = None) -> int:
    """Count the paths point by point; a closed point cannot be used."""
    ways: Counter[tuple[int, int]] = Counter()
    for point in itertools.product(range(right + 1), range(up + 1)):
        i, j = point
        ways[point] = 1 if point == (0, 0) else ways[i - 1, j] + ways[i, j - 1]
        if point == closed:
            ways[point] = 0
    return ways[right, up]


@rule(PATH, "are there?")
def all_paths(right: int, up: int) -> Answer:
    need(right >= 1 and up >= 1, "the end of the path")
    return sp.Integer(paths(right, up)), sp.binomial(right + up, up)


@rule(PATH, "<pass|do not pass> through the point $(<i>, <i>)$?")
def paths_and_a_point(right: int, up: int, kind: str, i: int, j: int) -> Answer:
    need(i <= right and j <= up and (i, j) not in {(0, 0), (right, up)}, "the point")
    avoiding = paths(right, up, closed=(i, j))
    through = choose(i + j, i) * choose(right + up - i - j, right - i)
    if kind == "pass":
        return sp.Integer(paths(right, up) - avoiding), sp.Integer(through)
    return sp.Integer(avoiding), choose(right + up, up) - sp.Integer(through)


@rule(
    "A code consists of <i> <letter|letters> followed by <i> digits. <The letter|Each letter> is one "
    "of <letters>, and each digit is one of the ten digits from 0 to 9.<| The same letter may be used "
    "again.| The letters must all be different.><| The same digit may be used again.| The digits must "
    "all be different.> How many different codes are possible?"
)
def codes(
    letters: int, noun: str, digits: int, each: str, alphabet: list[str], first: str, second: str
) -> Answer:
    verb(letters, "letter", "letters", noun)
    verb(letters, "The letter", "Each letter", each)
    need(alphabet == list("ABCDEFGHIJ"[: len(alphabet)]), "the letters of the code")
    need(letters >= 1 and digits >= 2, "length of the code")
    need((letters == 1) == (not first), "nothing is said about equal letters")
    need(second, "nothing is said about equal digits")
    new_letters, new_digits = "different" in first, "different" in second
    need(len(alphabet) ** letters * 10**digits <= LARGEST_ENUMERATION, "too many cases to list")
    parts = []
    for signs, length, all_new in (
        (alphabet, letters, new_letters),
        (range(10), digits, new_digits),
    ):
        listed = itertools.product(signs, repeat=length)
        parts.append(sum(not all_new or len(set(chosen)) == length for chosen in listed))
    size = len(alphabet)
    formula = (math.perm(size, letters) if new_letters else size**letters) * (
        math.perm(10, digits) if new_digits else 10**digits
    )
    return sp.Integer(math.prod(parts)), sp.Integer(formula)


ROWS_OF_LETTERS = (
    "All the letters of <capitals> are written in a row, in any order. Equal letters cannot be told "
    "apart, and a row does not have to make a word. "
)


def letter_rows(word: str, apart: str = "") -> int:
    """Count the different rows letter by letter; two letters ``apart`` never stand together."""

    @cache
    def rows(left: str, last: str) -> int:
        if not left:
            return 1
        return sum(
            rows(left.replace(letter, "", 1), letter)
            for letter in sorted(set(left))
            if not letter == last == apart
        )

    return rows("".join(sorted(word)), "")


def multinomial(word: str) -> int:
    return math.factorial(len(word)) // math.prod(
        math.factorial(count) for count in Counter(word).values()
    )


@rule(ROWS_OF_LETTERS, "How many different rows are possible?")
def rows_of_letters(word: str) -> Answer:
    return sp.Integer(letter_rows(word)), sp.Integer(multinomial(word))


@rule(
    ROWS_OF_LETTERS,
    "In how many different rows are the two letters <A|B|C|D|E|F|G|H|I|J|K|L|M|N|O|P|Q|R|S|T|U|V|W|X|"
    "Y|Z> not next to each other?",
)
def rows_with_two_apart(word: str, letter: str) -> Answer:
    need(word.count(letter) == 2, "the word does not have this letter twice")
    joined = word.replace(letter, "", 1)
    return sp.Integer(letter_rows(word, letter)), sp.Integer(
        multinomial(word) - multinomial(joined)
    )


# ---------------------------------------------------------------------------------------------
# Expected values
# ---------------------------------------------------------------------------------------------


def probability_table(
    values: Sequence[Any], chances: Sequence[sp.Rational]
) -> list[tuple[sp.Rational, Any]]:
    need(len(values) == len(chances) == len(set(values)), "values and probabilities do not match")
    need(sum(map(chance, chances)) == 1, "the probabilities do not add up to 1")
    return list(zip(chances, values, strict=True))


def equal_cases(table: Iterable[tuple[sp.Rational, Any]]) -> list[Any]:
    """The same distribution as a list of equally likely cases."""
    rows = list(table)
    size = math.lcm(*(int(p.q) for p, _ in rows))
    return [value for p, value in rows for _ in range(int(p * size))]


VALUES = (
    "The random variable $X$ takes the values <nums> with probabilities <nums>, in this order. What "
    "is the <expected value|variance> of $<expr>$?"
)


@rule(VALUES)
def table_of_values(
    values: list[sp.Rational], chances: list[sp.Rational], kind: str, asked: dict[str, sp.Rational]
) -> Answer:
    need(set(asked) <= {"X", "X^2", ""} and set(asked) != {""}, "an expression in X")
    table = [
        (p, asked.get("X^2", 0) * v**2 + asked.get("X", 0) * v + asked.get("", 0))
        for p, v in probability_table(values, chances)
    ]
    mean, variance = moments(table)
    cases = equal_cases(table)
    if kind == "expected value":
        return mean, R(sum(cases), len(cases))
    squares = R(sum(v * v for v in cases), len(cases))
    return variance, squares - R(sum(cases), len(cases)) ** 2


@rule(
    "The random variable $X$ takes the values <some> and $a$ with probabilities <nums>, in this order. "
    "The expected value of $X$ is <s>. What is the number $a$?"
)
def unknown_value(
    values: list[sp.Rational], chances: list[sp.Rational], mean: sp.Rational
) -> Answer:
    need(len(chances) == len(values) + 1, "values and probabilities do not match")
    need(sum(map(chance, chances)) == 1, "the probabilities do not add up to 1")
    a = sp.Symbol("a")
    (solution,) = sp.solve(
        total(p * v for p, v in zip(chances, [*values, a], strict=True)) - mean, a
    )
    probability_table([*values, solution], chances)
    # Each other value lies off the mean; the last one has to balance them.
    balance = total(p * (mean - v) for p, v in zip(chances, values, strict=False))
    return solution, mean + balance / chances[-1]


@rule(
    "The random variable $X$ takes only the values <nums>. Its expected value is <s>, and its "
    "variance is <n>. What is $P(X = <s>)$?"
)
def three_values(
    values: list[sp.Rational], mean: sp.Rational, variance: sp.Rational, wanted: sp.Rational
) -> Answer:
    need(len(set(values)) == len(values) == 3 and wanted in values, "the values of X")
    matrix = sp.Matrix([[1, 1, 1], values, [v**2 for v in values]])
    solution = matrix.LUsolve(sp.Matrix([1, mean, variance + mean**2]))
    need(all(0 <= p <= 1 for p in solution), "the probabilities lie outside 0 to 1")
    b, c = (v for v in values if v != wanted)
    # E[(X - b)(X - c)] has only one term that is not 0.
    product = variance + (mean - b) * (mean - c)
    return solution[values.index(wanted)], product / ((wanted - b) * (wanted - c))


@rule(
    "The random variable $X$ takes only the values <nums>. It is known that $P(X = <s>) = <n>$, that "
    "$P(X = <s>) = <n>$ and that the expected value of $X$ is <s>. What is $P(X = <s>)$?"
)
def four_values(values: list[sp.Rational], *data: sp.Rational) -> Answer:
    a, p_a, b, p_b, mean, wanted = data
    need(len(set(values)) == len(values) == 4, "the values of X")
    others = set(values) - {a, b, wanted}
    need(len(others) == 1, "the values of X")
    other = others.pop()
    p, q = sp.symbols("p q")
    solution = sp.solve(
        [p_a + p_b + p + q - 1, a * p_a + b * p_b + wanted * p + other * q - mean], [p, q]
    )
    need(all(0 <= found <= 1 for found in solution.values()), "probabilities outside 0 to 1")
    chance(p_a)
    chance(p_b)
    rest = mean - other - (a - other) * p_a - (b - other) * p_b
    return solution[p], rest / (wanted - other)


@rule(
    "<W> balls are thrown into <i> boxes. Each ball lands in each box with the same probability, "
    "independently of the other balls, and a box can hold any number of balls. What is the expected "
    "number of boxes that <stay empty|hold at least one ball>?"
)
def balls_in_boxes(balls: int, boxes: int, kind: str) -> Answer:
    need(balls >= 2 and boxes >= 2, "numbers of balls and boxes")
    used = {0: R(1)}
    for _ in range(balls):
        after: dict[int, sp.Rational] = {}
        for k, p in used.items():
            after[k] = after.get(k, R(0)) + p * R(k, boxes)
            after[k + 1] = after.get(k + 1, R(0)) + p * R(boxes - k, boxes)
        used = after
    mean_used = total(k * p for k, p in used.items())
    mean_empty = boxes * R(boxes - 1, boxes) ** balls
    if kind == "stay empty":
        return boxes - mean_used, mean_empty
    return mean_used, boxes - mean_empty


@rule(
    "In a game a fair six-sided die is rolled once. The player gets <i> points if the die shows "
    "<faces>, <i> points if it shows <faces>, and <i> points otherwise. What is the expected number "
    "of points?"
)
def game_with_a_die(
    high: int, first: list[int], low: int, second: list[int], otherwise: int
) -> Answer:
    need(not set(first) & set(second), "a face with two prizes")
    need(1 not in {high, low, otherwise}, "a plural for one point")
    prizes = [high if f in first else low if f in second else otherwise for f in range(1, 7)]
    weights = len(first), len(second), 6 - len(first) - len(second)
    formula = total(R(n, 6) * v for n, v in zip(weights, (high, low, otherwise), strict=True))
    return R(sum(prizes), 6), formula


@rule(
    "A lottery has <i> tickets. One ticket wins <i> points, <i> other tickets win <i> points each, "
    "<i> further tickets win <i> points each, and the remaining tickets win nothing. A player buys "
    "one ticket, chosen at random, and pays for it in points. For which price, in points, is the "
    "expected net gain of the player equal to 0?"
)
def lottery(size: int, first: int, *others: int) -> Answer:
    n_two, second, n_three, third = others
    need(1 + n_two + n_three < size, "more prizes than tickets")
    tickets = [first] + [second] * n_two + [third] * n_three
    tickets += [0] * (size - len(tickets))
    price = sp.Symbol("price")
    gain = total(R(n, size) * (win - price) for win, n in Counter(tickets).items())
    (solution,) = sp.solve(gain, price)
    return solution, R(sum(tickets), size)


@rule(
    DICE,
    "What is the expected value of the <smaller|larger> of the two numbers (their common value if "
    "they are equal)?",
)
def smaller_or_larger(dice: int, sides: int, last: int, kind: str) -> Answer:
    need(dice == 2 and sides == last >= 2, "numbers of a die")
    pick = min if kind == "smaller" else max
    formula = R((sides + 1) * (2 * sides + 1), 6 * sides)
    if kind == "larger":
        formula = sides + 1 - formula
    return R(sum(map(pick, two_dice(sides))), sides**2), formula


@rule(
    DICE, "What is the expected value of the absolute value of the difference of the two numbers?"
)
def difference_of_dice(dice: int, sides: int, last: int) -> Answer:
    need(dice == 2 and sides == last >= 2, "numbers of a die")
    listed = sum(abs(a - b) for a, b in two_dice(sides))
    return R(listed, sides**2), R(sides**2 - 1, 3 * sides)


@rule(
    "A fair die has <i> sides with the numbers from 1 to <i>. A player rolls it at most <times>. "
    "After each roll but the <o> the player sees the number and may stop or roll again. The score is "
    "the number shown by the last roll that was made. The player decides so that the expected score "
    "is as large as possible. What is this expected score?"
)
def best_time_to_stop(sides: int, last: int, rolls: int, final: int) -> Answer:
    need(sides == last >= 2 and rolls == final >= 2, "numbers of a die or of rolls")
    faces = range(1, sides + 1)
    value = best = R(sides + 1, 2)
    for _ in range(rolls - 1):
        # Stop when the number is better than what the next rolls bring on average.
        value = total(max(R(face), value) for face in faces) / sides
        # Second way: try every plan "stop at this number or a higher one". No other plan can be
        # better, because swapping a number to stop at for a higher one never lowers the score.
        best = max(
            R(sum(range(least, sides + 1)), sides) + R(least - 1, sides) * best
            for least in range(1, sides + 2)
        )
    return value, best


# ---------------------------------------------------------------------------------------------
# Poisson distribution
# ---------------------------------------------------------------------------------------------


def poisson(mean: sp.Rational, k: int) -> sp.Expr:
    return sp.exp(-mean) * mean**k / sp.factorial(k)


def poisson_up_to(mean: sp.Rational, k: int) -> mp.mpf:
    """P(N <= k) in a second way: an incomplete gamma integral."""
    if k < 0:
        return mp.mpf(0)
    return mp.gammainc(k + 1, decimal(mean), mp.inf) / mp.factorial(k)


def poisson_limit(mean: sp.Rational, kind: str, limit: int) -> Answer:
    need(mean > 0, "the mean must be greater than 0")
    if kind == "exactly":
        second = poisson_up_to(mean, limit) - poisson_up_to(mean, limit - 1)
        return poisson(mean, limit), second
    if kind == "at most":
        return total(poisson(mean, k) for k in range(limit + 1)), poisson_up_to(mean, limit)
    need(limit >= 1, "a limit that says nothing")
    return 1 - total(poisson(mean, k) for k in range(limit)), 1 - poisson_up_to(mean, limit - 1)


COUNTED = (
    ("cars that pass a house in a minute", "cars"),
    ("errors on a page", "errors"),
    ("storms in a year", "storms"),
    ("calls that an office receives in an hour", "calls"),
    ("goals in a match", "goals"),
    ("flaws in a sheet of glass", "flaws"),
)


def poisson_given_least(mean: sp.Rational, least: int, wanted: int) -> Answer:
    need(mean > 0 and 1 <= least <= wanted, "numbers that do not fit together")
    first = poisson(mean, wanted) / (1 - total(poisson(mean, k) for k in range(least)))
    exactly = poisson_up_to(mean, wanted) - poisson_up_to(mean, wanted - 1)
    return first, exactly / (1 - poisson_up_to(mean, least - 1))


for full_name, short_name in COUNTED:
    known_mean = f"The number of {full_name} has a Poisson distribution with mean <n>. "
    rule(
        known_mean,
        f"What is the probability that the number of {short_name} is <at least|at most|exactly> <i>?",
    )(poisson_limit)
    rule(
        known_mean,
        f"Given that the number of {short_name} is at least <i>, what is the probability that it is "
        "exactly <i>?",
    )(poisson_given_least)


CALLS = "Calls arrive at an office as a Poisson process with a mean of <n> calls per hour. "


@rule(
    CALLS,
    "What is the probability that exactly <i> <call arrives|calls arrive> in a period of <i> minutes?",
)
def calls_in_a_period(rate: sp.Rational, count: int, words: str, minutes: int) -> Answer:
    verb(count, "call arrives", "calls arrive", words)
    need(minutes >= 2, "a plural for one minute")
    return poisson_limit(rate * R(minutes, 60), "exactly", count)


@rule(CALLS, "What is the probability that no call arrives in a period of <i> minutes?")
def no_call_in_a_period(rate: sp.Rational, minutes: int) -> Answer:
    need(minutes >= 2, "a plural for one minute")
    return poisson_limit(rate * R(minutes, 60), "exactly", 0)


@rule(
    "The numbers of calls that an office receives in different hours are independent, and each has a "
    "Poisson distribution with mean <n>. What is the probability that in exactly <i> of <i> given "
    "hours the office receives no call?"
)
def hours_without_a_call(mean: sp.Rational, wanted: int, hours: int) -> Answer:
    need(mean > 0 and 0 <= wanted <= hours and hours >= 2, "numbers of hours")
    empty = sp.Symbol("empty")
    table = [sp.Integer(1)]
    for _ in range(hours):
        table = [
            low * (1 - empty) + high * empty
            for low, high in zip([*table, 0], [0, *table], strict=True)
        ]
    # Expand in the probability of an empty hour first, then put exp(-mean) in.
    polynomial = sp.Poly(table[wanted], empty)
    first = total(c * sp.exp(-mean * power) for (power,), c in polynomial.terms())
    p = mp.exp(-decimal(mean))
    return first, math.comb(hours, wanted) * p**wanted * (1 - p) ** (hours - wanted)


@rule(
    "The random variables $X$ and $Y$ are independent. They have Poisson distributions with means <n> "
    "and <n>, in this order. What is the probability that $X + Y = <i>$?"
)
def sum_of_poissons(one: sp.Rational, two: sp.Rational, value: int) -> Answer:
    need(one > 0 and two > 0, "the means must be greater than 0")
    weights = [
        one**k / sp.factorial(k) * two ** (value - k) / sp.factorial(value - k)
        for k in range(value + 1)
    ]
    return total(weights) * sp.exp(-(one + two)), poisson_limit(one + two, "exactly", value)[1]


@rule(
    "The random variable $X$ has a Poisson distribution with a mean above 0, and $P(X = <i>) = <ratio> "
    "\\cdot P(X = <i>)$. What is the mean of $X$?"
)
def mean_from_ratio(upper: int, ratio: sp.Rational, lower: int) -> Answer:
    need(upper != lower and ratio > 0, "numbers that give no single mean")
    power = ratio * sp.factorial(upper) / sp.factorial(lower)
    mean = power ** R(1, upper - lower)
    log_mean = (mp.log(decimal(ratio)) + mp.loggamma(upper + 1) - mp.loggamma(lower + 1)) / (
        upper - lower
    )
    return mean, mp.exp(log_mean)


@rule(
    "Two shops have independent numbers of customers in an hour, with Poisson distributions with mean "
    "<n> for shop A and mean <n> for shop B. Given that the two shops together have exactly <i> "
    "customers in an hour, what is the probability that exactly <i> of them <is|are> in shop A?"
)
def customers_of_two_shops(
    one: sp.Rational, two: sp.Rational, together: int, wanted: int, is_are: str
) -> Answer:
    verb(wanted, "is", "are", is_are)
    need(one > 0 and two > 0 and 0 <= wanted <= together >= 2, "numbers of customers")
    # The factor exp(-one - two) stands in every term and cancels.
    weights = [
        one**k / sp.factorial(k) * two ** (together - k) / sp.factorial(together - k)
        for k in range(together + 1)
    ]
    return weights[wanted] / total(weights), binomial(one / (one + two), together)[wanted]


VISITORS = (
    "The number of visitors of a shop in an hour has a Poisson distribution with mean <n>. Each "
    "visitor buys something with probability <n>, independently of the other visitors and of their "
    "number. What is the probability that "
)


def buyers(mean: sp.Rational, p: sp.Rational, wanted: int) -> Answer:
    """P(a given number of visitors buy): Poisson again; second way over all numbers of visitors."""
    chance(p)
    need(mean > 0, "the mean must be greater than 0")
    m, q = decimal(mean), decimal(p)
    # With k + wanted visitors: P(so many come) times the binomial probability of the buyers.
    term = mp.exp(-m) * (m * q) ** wanted / mp.factorial(wanted)
    series = mp.mpf(0)
    k = 0
    while k <= m or term > mp.mpf(10) ** -DIGITS:
        series += term
        k += 1
        term *= m * (1 - q) / k
    return poisson(mean * p, wanted), series


@rule(VISITORS, "no visitor buys anything in an hour?")
def nobody_buys(mean: sp.Rational, p: sp.Rational) -> Answer:
    return buyers(mean, p, 0)


@rule(VISITORS, "exactly <i> <visitor buys|visitors buy> something in an hour?")
def some_buy(mean: sp.Rational, p: sp.Rational, wanted: int, words: str) -> Answer:
    verb(wanted, "visitor buys", "visitors buy", words)
    need(wanted >= 1, "nobody is worded in another way")
    return buyers(mean, p, wanted)


@rule(
    "The random variable $X$ has a Poisson distribution with mean <n>. What is the expected value of "
    "$<expr>$?"
)
def poisson_expectation(mean: sp.Rational, asked: dict[str, sp.Rational]) -> Answer:
    need(set(asked) <= {"X", "X^2", ""} and "X^2" in asked and mean > 0, "an expression in X")
    t = sp.Symbol("t")
    generating = sp.exp(mean * (t - 1))
    first = sp.diff(generating, t).subs(t, 1)
    square = sp.diff(generating, t, 2).subs(t, 1) + first
    a, b, c = (asked.get(name, R(0)) for name in ("X^2", "X", ""))
    series = mp.nsum(
        lambda k: (
            mp.exp(-decimal(mean))
            * decimal(mean) ** k
            / mp.factorial(k)
            * (decimal(a) * k * k + decimal(b) * k + decimal(c))
        ),
        [0, mp.inf],
    )
    return a * square + b * first + c, series


# ---------------------------------------------------------------------------------------------
# Densities
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Density:
    """A density on an interval, with its integrals: exact, and by numbers for the second way."""

    body: sp.Expr
    factor: sp.Rational
    low: sp.Rational
    high: sp.Rational

    def exact(self, weight: Any = 1, low: Any = None, high: Any = None) -> sp.Expr:
        ends = self.low if low is None else low, self.high if high is None else high
        return sp.integrate(sp.expand(self.factor * self.body * weight), (x, *ends))

    def numeric(self, power: int = 0, low: Any = None, high: Any = None) -> mp.mpf:
        """The integral of x to a power times the density, without the exact factor."""
        body = sp.lambdify(x, self.body, "mpmath")
        ends = self.low if low is None else low, self.high if high is None else high
        whole = mp.quad(body, [decimal(self.low), decimal(self.high)])
        return mp.quad(lambda t: body(t) * t**power, [decimal(end) for end in ends]) / whole

    def inside(self, *values: sp.Rational) -> None:
        need(all(self.low < v < self.high for v in values), "a number outside the interval")


DENSITY = (
    "The random variable $X$ has the density $f(x) = <density>$ for $<n> \\le x \\le <n>$, and $f(x) = "
    "0$ for all other $x$<, where $c$ is a constant|>. "
)


def read_density(
    formula: tuple[sp.Rational | None, sp.Expr], low: sp.Rational, high: sp.Rational, constant: str
) -> Density:
    """Check that the text describes a density, and find c when it is not given."""
    factor, body = formula
    need(low < high, "the interval is empty")
    need(
        (factor is None) == bool(constant), "c is used but not explained, or explained but not used"
    )
    turning = [t for t in sp.solve(sp.diff(body, x), x) if t.is_real and low <= t <= high]
    need(all(body.subs(x, t) >= 0 for t in (low, high, *turning)), "the density is negative")
    area = sp.integrate(sp.expand(body), (x, low, high))
    if factor is None:
        factor = 1 / area
    need(factor * area == 1, "the density does not integrate to 1")
    return Density(body, factor, low, high)


@rule(DENSITY, "What is the value of $c$?")
def constant_of_density(*data: Any) -> Answer:
    density = read_density(*data)
    need(data[3], "there is no c in the density")
    body = sp.lambdify(x, density.body, "mpmath")
    return density.factor, 1 / mp.quad(body, [decimal(density.low), decimal(density.high)])


@rule(DENSITY, "What is the <expected value|variance> of $X$?")
def moment_of_density(*data: Any) -> Answer:
    density, kind = read_density(*data[:4]), data[4]
    mean = density.exact(x)
    if kind == "expected value":
        return mean, density.numeric(1)
    return density.exact((x - mean) ** 2), density.numeric(2) - density.numeric(1) ** 2


@rule(DENSITY, "What is the probability that $X <\\ge|\\le> <n>$?")
def density_beyond(*data: Any) -> Answer:
    density, sign, limit = read_density(*data[:4]), data[4], data[5]
    density.inside(limit)
    ends = (limit, density.high) if sign == "\\ge" else (density.low, limit)
    return density.exact(1, *ends), density.numeric(0, *ends)


@rule(DENSITY, "Given that $X \\ge <n>$, what is the probability that $X \\ge <n>$?")
def density_beyond_given(*data: Any) -> Answer:
    density, known, limit = read_density(*data[:4]), data[4], data[5]
    density.inside(known, limit)
    need(known < limit, "the condition says more than the question")
    first = density.exact(1, limit) / density.exact(1, known)
    return first, density.numeric(0, limit) / density.numeric(0, known)


@rule(
    DENSITY,
    "What is the median of $X$, that is the number $m$ with $P(X \\le m) = \\frac{1}{2}$?",
)
def median_of_density(*data: Any) -> Answer:
    density = read_density(*data)
    m = sp.Symbol("m", real=True)
    reached = density.exact(1, density.low, m) - R(1, 2)
    solutions = {
        root for root in sp.solve(reached, m) if root.is_real and density.low < root < density.high
    }
    need(len(solutions) == 1, "no single median")
    low, high = decimal(density.low), decimal(density.high)
    # Second way: halve the interval until the median is known to 45 digits.
    body = sp.lambdify(x, density.body, "mpmath")
    whole = mp.quad(body, [low, high])
    start = low
    while high - low > mp.mpf(10) ** (3 - DIGITS):
        middle = (low + high) / 2
        if 2 * mp.quad(body, [start, middle]) < whole:
            low = middle
        else:
            high = middle
    return solutions.pop(), (low + high) / 2


@rule(
    DENSITY,
    "The random variable $Y$ is independent of $X$ and has the same density. What is the probability "
    "that the <smaller|larger> of $X$ and $Y$ is <at most|at least> <n>?",
)
def two_copies(*data: Any) -> Answer:
    density, which, kind, limit = read_density(*data[:4]), *data[4:]
    density.inside(limit)
    below, above = density.exact(1, density.low, limit), density.numeric(0, limit)
    # First way: go through the cases "X <= limit" and "Y <= limit". The smaller number is at most
    # the limit when any of the two is; the larger one only when both are.
    at_most = independent_cases([below, below], {"smaller": any, "larger": all}[which])
    first = {"at most": at_most, "at least": 1 - at_most}[kind]
    # Second way, from the other side: both numbers lie above the limit, or both lie below it.
    second = {
        ("smaller", "at least"): above**2,
        ("smaller", "at most"): 1 - above**2,
        ("larger", "at least"): 1 - (1 - above) ** 2,
        ("larger", "at most"): (1 - above) ** 2,
    }[which, kind]
    return first, second


@rule(
    "The random variable $X$ has the density $f(x) = a + b x$ for $0 \\le x \\le <n>$, and $f(x) = 0$ "
    "for all other $x$, where $a$ and $b$ are constants. The expected value of $X$ is <n>. Give the "
    "values of $a$ and $b$ in this order."
)
def straight_line_density(high: sp.Rational, mean: sp.Rational) -> Answer:
    need(high > 0, "the interval is empty")
    a, b = sp.symbols("a b")
    solution = sp.solve(
        [
            sp.integrate(a + b * x, (x, 0, high)) - 1,
            sp.integrate(a * x + b * x**2, (x, 0, high)) - mean,
        ],
        [a, b],
    )
    start, slope = solution[a], solution[b]
    need(start >= 0 and start + slope * high >= 0, "the density is negative")
    by_shift = 12 * (mean - high / 2) / high**3
    return [start, slope], [1 / high - by_shift * high / 2, by_shift]


# ---------------------------------------------------------------------------------------------
# Sums of random variables
# ---------------------------------------------------------------------------------------------

M_AND_V = (
    " Let $m$ be the expected value and $v$ the variance of $<expr>$. Give the values of $m$ and $v$ "
    "in this order."
)
HALF = R(1, 2)


def linear_in_x(asked: dict[str, sp.Rational]) -> tuple[sp.Rational, sp.Rational]:
    need("X" in asked and set(asked) <= {"X", ""}, "an expression a X + b")
    return asked["X"], asked.get("", R(0))


@rule(
    "The random variable $X$ has an expected value of <s> and a variance of <n>.",
    M_AND_V,
)
def linear_moments(mean: sp.Rational, variance: sp.Rational, asked: dict[str, Any]) -> Answer:
    a, b = linear_in_x(asked)
    need(variance > 0, "the variance must be greater than 0")
    # Second way: a variable with two equally likely values that has these moments.
    spread = sp.sqrt(variance)
    copy = moments((HALF, a * value + b) for value in (mean - spread, mean + spread))
    return [a * mean + b, a**2 * variance], list(copy)


@rule(
    "The random variable $X$ has a standard deviation of <n>. What is the standard deviation of "
    "$<expr>$?"
)
def linear_deviation(deviation: sp.Rational, asked: dict[str, Any]) -> Answer:
    a, b = linear_in_x(asked)
    need(deviation > 0, "the standard deviation must be greater than 0")
    copy = moments((HALF, a * value + b) for value in (-deviation, deviation))
    return abs(a) * deviation, sp.sqrt(copy[1])


def pair_moments(
    asked: dict[str, sp.Rational],
    means: tuple[Any, Any],
    variances: tuple[Any, Any],
    covariance: sp.Rational,
) -> tuple[Answer, Answer]:
    """Mean and variance of a X + b Y + c: by the rules, and for a pair with four equal cases."""
    need({"X", "Y"} <= set(asked) <= {"X", "Y", ""}, "an expression in X and Y")
    need(min(variances) > 0, "the variances must be greater than 0")
    need(covariance**2 <= variances[0] * variances[1], "a covariance that cannot occur")
    a, b, c = asked["X"], asked["Y"], asked.get("", R(0))
    rules = (
        a * means[0] + b * means[1] + c,
        a**2 * variances[0] + b**2 * variances[1] + 2 * a * b * covariance,
    )
    spread = sp.sqrt(variances[0]), sp.sqrt(variances[1])
    common = covariance / (spread[0] * spread[1])
    own = sp.sqrt(1 - common**2)
    copy = moments(
        (
            R(1, 4),
            a * (means[0] + spread[0] * u)
            + b * (means[1] + spread[1] * (common * u + own * w))
            + c,
        )
        for u in (-1, 1)
        for w in (-1, 1)
    )
    return rules, copy


CENTRED = (R(0), R(0))


@rule(
    "The random variables $X$ and $Y$ have variances <n> and <n>, in this order, and a covariance of "
    "<s>. What is the variance of $<expr>$?"
)
def variance_with_covariance(
    one: sp.Rational, two: sp.Rational, covariance: sp.Rational, asked: dict[str, Any]
) -> Answer:
    rules, copy = pair_moments(asked, CENTRED, (one, two), covariance)
    return rules[1], copy[1]


@rule(
    "The random variables $X$ and $Y$ have standard deviations <n> and <n>, in this order, and a "
    "correlation coefficient of <s>. What is the standard deviation of $<expr>$?"
)
def deviation_with_correlation(
    one: sp.Rational, two: sp.Rational, correlation: sp.Rational, asked: dict[str, Any]
) -> Answer:
    need(-1 <= correlation <= 1, "a correlation coefficient that cannot occur")
    rules, copy = pair_moments(asked, CENTRED, (one**2, two**2), correlation * one * two)
    return sp.sqrt(rules[1]), sp.sqrt(copy[1])


INDEPENDENT_PAIR = "The random variables $X$ and $Y$ are independent. "


@rule(
    INDEPENDENT_PAIR,
    "Their standard deviations are <n> and <n>, in this order. What is the standard deviation of "
    "$<expr>$?",
)
def deviation_of_independent(one: sp.Rational, two: sp.Rational, asked: dict[str, Any]) -> Answer:
    rules, copy = pair_moments(asked, CENTRED, (one**2, two**2), R(0))
    return sp.sqrt(rules[1]), sp.sqrt(copy[1])


@rule(
    INDEPENDENT_PAIR,
    "$X$ has an expected value of <s> and a variance of <n>; $Y$ has an expected value of <s> and a "
    "variance of <n>.",
    M_AND_V,
)
def moments_of_independent(*data: Any) -> Answer:
    mean_x, var_x, mean_y, var_y, asked = data
    rules, copy = pair_moments(asked, (mean_x, mean_y), (var_x, var_y), R(0))
    return list(rules), list(copy)


@rule(
    "The random variables $X$ and $Y$ have expected values <s> and <s>, in this order. The expected "
    "value of the product $X Y$ is <s>. What is the covariance of $X$ and $Y$?"
)
def covariance_from_product(
    mean_x: sp.Rational, mean_y: sp.Rational, product: sp.Rational
) -> Answer:
    # Second way: a pair with two equally likely values, (mean_x - 1, ...) and (mean_x + 1, ...).
    covariance = product - mean_x * mean_y
    pairs = [(mean_x + u, mean_y + u * covariance) for u in (-1, 1)]
    need(total(a * b for a, b in pairs) / 2 == product, "the pair of the second way")
    return covariance, total((a - mean_x) * (b - mean_y) for a, b in pairs) / 2


PAIR_TABLE = (
    "The pair $(X, Y)$ of random variables takes the values $(<i>, <i>)$, $(<i>, <i>)$, $(<i>, <i>)$ "
    "and $(<i>, <i>)$ with probabilities <nums>, in this order. "
)


def pair_table(data: Sequence[int], chances: Sequence[sp.Rational]) -> list[Any]:
    return probability_table(list(zip(data[::2], data[1::2], strict=True)), chances)


def covariance_of(table: Sequence[Any]) -> sp.Rational:
    mean_x = total(p * a for p, (a, _) in table)
    mean_y = total(p * b for p, (_, b) in table)
    return total(p * (a - mean_x) * (b - mean_y) for p, (a, b) in table)


@rule(PAIR_TABLE, "What is the covariance of $X$ and $Y$?")
def covariance_of_table(*data: Any) -> Answer:
    table = pair_table(data[:8], data[8])
    product = total(p * a * b for p, (a, b) in table)
    mean_x = total(p * a for p, (a, _) in table)
    mean_y = total(p * b for p, (_, b) in table)
    return covariance_of(table), product - mean_x * mean_y


@rule(PAIR_TABLE, "What is the variance of $X <+|-> Y$?")
def variance_of_table(*data: Any) -> Answer:
    table = pair_table(data[:8], data[8])
    sign = 1 if data[9] == "+" else -1
    first = moments((p, a + sign * b) for p, (a, b) in table)[1]
    var_x = moments((p, a) for p, (a, _) in table)[1]
    var_y = moments((p, b) for p, (_, b) in table)[1]
    return first, var_x + var_y + 2 * sign * covariance_of(table)


def sum_and_multiple(
    count: int, var_x: sp.Rational, var_y: sp.Rational, sign: str, factor: int
) -> Answer:
    """Variance of X_1 + ... + X_count plus or minus factor times Y, all independent."""
    need(var_x > 0 and var_y > 0 and factor >= 2, "numbers that do not fit")
    signs = [1] * count + [factor if sign == "+" else -factor]
    spreads = [sp.sqrt(var_x)] * count + [sp.sqrt(var_y)]
    # Second way: every variable takes the values -spread and +spread, all cases equally likely.
    cases = itertools.product((-1, 1), repeat=count + 1)
    values = [
        total(u * k * s for u, k, s in zip(case, signs, spreads, strict=True)) for case in cases
    ]
    squares = total(sp.expand(value**2) for value in values) / len(values)
    return count * var_x + factor**2 * var_y, squares


for how_many in range(2, 7):
    names = [f"$X_{index}$" for index in range(1, how_many + 1)]
    all_but_last = ", ".join(names[:-1])
    rule(
        f"The random variables {', '.join(names)} and $Y$ are independent. Each of {all_but_last} "
        f"and {names[-1]} has a variance of <n>, and $Y$ has a variance of <n>. What is the variance "
        f"of ${' + '.join(name.strip('$') for name in names)} <+|-> <i> Y$?"
    )(partial(sum_and_multiple, how_many))


@rule(
    "The weights of <i> parcels, in kilograms, are independent random variables. Each has an expected "
    "value of <n> and a standard deviation of <n>. Let $m$ be the expected value and $s$ the standard "
    "deviation, in kilograms, of the total weight of the parcels. Give the values of $m$ and $s$ in "
    "this order."
)
def weight_of_parcels(count: int, mean: sp.Rational, deviation: sp.Rational) -> Answer:
    need(count >= 2 and mean > 0 and deviation > 0, "numbers that do not fit")
    # Second way: each weight is mean - deviation or mean + deviation, both equally likely.
    copy = moments(
        (p, count * mean + (2 * k - count) * deviation)
        for k, p in enumerate(successes(HALF, count))
    )
    return [count * mean, sp.sqrt(count) * deviation], [copy[0], sp.sqrt(copy[1])]


@rule(
    "<W> fair dice are rolled independently. Each die has <i> sides with the numbers from 1 to <i>. "
    "What is the variance of the sum of the <w> numbers?"
)
def variance_of_dice(dice: int, sides: int, last: int, named: int) -> Answer:
    need(dice == named >= 2 and sides == last >= 2, "numbers of the dice")
    sums = Counter({0: 1})
    for _ in range(dice):
        after: Counter[int] = Counter()
        for value, count in sums.items():
            for face in range(1, sides + 1):
                after[value + face] += count
        sums = after
    listed = moments((R(count, sides**dice), value) for value, count in sums.items())[1]
    return listed, R(dice * (sides**2 - 1), 12)


@rule(
    "An urn holds <i> balls with the numbers from 1 to <i>, one ball for each number. From it, <w> "
    "balls are drawn at random without replacement. What is the variance of the sum of the <w> "
    "numbers?"
)
def variance_of_drawn_numbers(size: int, last: int, drawn: int, named: int) -> Answer:
    need(size == last and 2 <= drawn == named <= size, "numbers of balls")
    sums = Counter(sum(group) + drawn for group in subsets(size, drawn))
    cases = sums.total()
    listed = moments((R(count, cases), value) for value, count in sums.items())[1]
    return listed, R(drawn * (size - drawn) * (size + 1), 12)


# ---------------------------------------------------------------------------------------------
# Uniform and exponential distributions
# ---------------------------------------------------------------------------------------------

UNIFORM = "The random variable $X$ is uniformly distributed on the interval from <s> to <s>. "


def uniform_part(low: Any, high: Any, start: Any, end: Any) -> Answer:
    """P(start <= X <= end): an integral, and a ratio of lengths."""
    need(low <= start < end <= high, "limits outside the interval or in the wrong order")
    return sp.integrate(1 / (high - low), (x, start, end)), (end - start) / (high - low)


@rule(UNIFORM, "What is the probability that $X <\\ge|\\le> <n>$?")
def uniform_beyond(low: Any, high: Any, sign: str, limit: Any) -> Answer:
    need(low < limit < high, "a limit outside the interval")
    return uniform_part(low, high, *((limit, high) if sign == "\\ge" else (low, limit)))


@rule(UNIFORM, "What is the probability that $<n> \\le X \\le <n>$?")
def uniform_between(low: Any, high: Any, start: Any, end: Any) -> Answer:
    return uniform_part(low, high, start, end)


@rule(UNIFORM, "Given that $X \\ge <n>$, what is the probability that $X \\ge <n>$?")
def uniform_given(low: Any, high: Any, known: Any, limit: Any) -> Answer:
    need(low < known < limit < high, "limits outside the interval or in the wrong order")
    beyond = uniform_part(low, high, limit, high)[0] / uniform_part(low, high, known, high)[0]
    return beyond, (high - limit) / (high - known)


@rule(UNIFORM, "What is the <expected value|variance> of $X$?")
def uniform_moment(low: Any, high: Any, kind: str) -> Answer:
    need(low < high, "the interval is empty")
    density = 1 / (high - low)
    mean = sp.integrate(density * x, (x, low, high))
    if kind == "expected value":
        return mean, (low + high) / 2
    return sp.integrate(density * (x - mean) ** 2, (x, low, high)), (high - low) ** 2 / 12


@rule(
    "The random variable $X$ is uniformly distributed on the interval from $a$ to $b$, with $a < b$. "
    "Its mean is <s>, and its variance is <n>. Give the values of $a$ and $b$ in this order."
)
def ends_of_interval(mean: sp.Rational, variance: sp.Rational) -> Answer:
    need(variance > 0, "the variance must be greater than 0")
    half = sp.Symbol("half", positive=True)
    # E[(X - mean)^2] on the interval from mean - half to mean + half.
    (solution,) = sp.solve(sp.integrate(x**2, (x, 0, half)) / half - variance, half)
    reach = mp.sqrt(3 * decimal(variance))
    return [mean - solution, mean + solution], [decimal(mean) - reach, decimal(mean) + reach]


@rule(
    "Anna and Ben arrive at a place at two times that are independent and uniformly distributed over "
    "the same period of <i> minutes. What is the probability that the times of their arrivals are "
    "<more than|at most> <i> minutes apart?"
)
def two_arrivals(period: int, kind: str, gap: int) -> Answer:
    need(2 <= gap < period, "numbers of minutes")
    # The distance between the two times has the density 2 (period - x) / period^2.
    density = R(2, period**2) * (period - x)
    outside = R(period - gap, period) ** 2
    if kind == "more than":
        return sp.integrate(density, (x, gap, period)), outside
    return sp.integrate(density, (x, 0, gap)), 1 - outside


def extreme_value(count: int, low: Any, high: Any, kind: str) -> Answer:
    """Expected value of the smallest or largest of some uniform variables.

    Each way reads the word in the text for itself, and a word that is not listed is an error:
    two ways that share one wrong reading would agree on a wrong answer.
    """
    need(low < high, "the interval is empty")
    below = (x - low) / (high - low)
    lowest, highest = 1 - (1 - below) ** count, below**count
    # First way: the density of the smallest or largest value, from its distribution function.
    reached = {"smaller": lowest, "smallest": lowest, "larger": highest, "largest": highest}[kind]
    first = sp.integrate(sp.expand(x * sp.diff(reached, x)), (x, low, high))
    # Second way: the points cut the interval into count + 1 parts of the same expected length.
    parts = {"smaller": 1, "smallest": 1, "larger": count, "largest": count}[kind]
    middle = R(low + high) / 2
    need((first > middle) == kind.startswith("larg"), "the side of the middle")
    return first, low + (high - low) * R(parts, count + 1)


for how_many in range(2, 8):
    names = [f"$X_{index}$" for index in range(1, how_many + 1)]
    rule(
        f"The random variables {', '.join(names[:-1])} and {names[-1]} are independent, and each is "
        "uniformly distributed on the interval from <s> to <s>. What is the expected value of the "
        f"<{'smaller|larger' if how_many == 2 else 'smallest|largest'}> of them?"
    )(partial(extreme_value, how_many))


def exponential_between(mean: Any, low: Any, high: Any) -> mp.mpf:
    """Second way for the exponential distribution: its density integrated by numbers."""
    rate = 1 / decimal(mean)
    return mp.quad(lambda t: rate * mp.exp(-rate * t), mp.linspace(decimal(low), decimal(high), 5))


def lasts_longer(mean: sp.Rational, years: sp.Rational) -> Answer:
    need(mean > 0 and years > 0, "numbers of years")
    return sp.exp(-years / mean), 1 - exponential_between(mean, 0, years)


def lasts_at_most(mean: sp.Rational, years: sp.Rational) -> Answer:
    need(mean > 0 and years > 0, "numbers of years")
    return 1 - sp.exp(-years / mean), exponential_between(mean, 0, years)


def lasts_between(mean: sp.Rational, low: sp.Rational, high: sp.Rational) -> Answer:
    need(mean > 0 and 0 < low < high, "numbers of years")
    return (
        sp.exp(-low / mean) - sp.exp(-high / mean),
        exponential_between(mean, low, high),
    )


def lasts_longer_given(mean: sp.Rational, known: sp.Rational, years: sp.Rational) -> Answer:
    need(mean > 0 and 0 < known < years, "numbers of years")
    second = lasts_longer(mean, years)[1] / lasts_longer(mean, known)[1]
    return sp.exp(-(years - known) / mean), second


def years_for_probability(mean: sp.Rational, p: sp.Rational) -> Answer:
    chance(p)
    need(mean > 0, "numbers of years")
    years = -mean * sp.log(p)
    need(abs(lasts_longer(mean, years)[1] - decimal(p)) < mp.mpf(10) ** -30, "the check of t")
    return years, decimal(mean) * mp.log(1 / decimal(p))


def mean_from_probability(years: sp.Rational, p: sp.Rational) -> Answer:
    chance(p)
    need(years > 0, "numbers of years")
    mean = -years / sp.log(p)
    need(
        abs(lasts_longer(mean, years)[1] - decimal(p)) < mp.mpf(10) ** -30, "the check of the mean"
    )
    return mean, decimal(years) / mp.log(1 / decimal(p))


def years_from_probability(years: sp.Rational, known: sp.Rational, wanted: sp.Rational) -> Answer:
    """The time with a wanted probability, when the probability of another time is known."""
    chance(known)
    chance(wanted)
    need(years > 0 and known != wanted, "numbers of years")
    # Second way: find the mean first, then the time, by numbers only.
    mean = mean_from_probability(years, known)[1]
    second = mp.findroot(
        lambda t: mp.log(1 - exponential_between(1, 0, t / mean)) - mp.log(decimal(wanted)),
        (mean * mp.mpf("0.5"), mean),
    )
    return years * sp.log(wanted) / sp.log(known), second


for thing in ("pump", "battery", "lamp", "fan"):
    lifetime = f"The lifetime of a {thing} in years has an exponential distribution"
    mean_known = lifetime + " with mean <n>. "
    for asked_for, answer_rule in (
        (f"What is the probability that the {thing} lasts longer than <years>?", lasts_longer),
        (f"What is the probability that the {thing} lasts at most <years>?", lasts_at_most),
        (
            f"What is the probability that the lifetime of the {thing} is between <n> and <n> years?",
            lasts_between,
        ),
        (
            f"Given that the {thing} has lasted longer than <years>, what is the probability that "
            "its whole lifetime is longer than <years>?",
            lasts_longer_given,
        ),
        (
            f"For which number $t$ is the probability that the {thing} lasts longer than $t$ years "
            "equal to $<f>$?",
            years_for_probability,
        ),
    ):
        rule(mean_known, asked_for)(answer_rule)
    rule(
        lifetime,
        f". The probability that the {thing} lasts longer than <years> is $<f>$. What is the mean "
        "lifetime in years?",
    )(mean_from_probability)
    rule(
        lifetime,
        f". The probability that the {thing} lasts longer than <years> is $<f>$. For which number "
        "$m$ is the probability that it lasts longer than $m$ years equal to $<f>$?",
    )(years_from_probability)


TWO_PARTS = (
    "The lifetimes of the parts A and B in years are independent. They have exponential distributions "
    "with mean <n> for part A and mean <n> for part B. "
)


@rule(
    TWO_PARTS,
    "What is the expected value, in years, of the <longer|shorter> of the two lifetimes?",
)
def longer_or_shorter_life(one: sp.Rational, two: sp.Rational, kind: str) -> Answer:
    need(one > 0 and two > 0, "the means must be greater than 0")
    rates = 1 / one, 1 / two
    # Exact: the integral of P(both > t) is 1 / (sum of the rates); the two lives add up to
    # one + two. Second way: wait for the first failure, then for the other part.
    shorter = sp.integrate(sp.exp(-sum(rates) * x), (x, 0, sp.oo))
    first_is_one = rates[0] / sum(rates)
    if kind == "shorter":
        return shorter, one * two / (one + two)
    return one + two - shorter, 1 / sum(rates) + first_is_one * two + (1 - first_is_one) * one


@rule(TWO_PARTS, "What is the probability that part A fails before part B?")
def first_to_fail(one: sp.Rational, two: sp.Rational) -> Answer:
    need(one > 0 and two > 0, "the means must be greater than 0")
    integral = sp.integrate(sp.exp(-(1 / one + 1 / two) * x) / one, (x, 0, sp.oo))
    return integral, two / (one + two)


@rule(TWO_PARTS, "What is the probability that both parts last longer than <years>?")
def both_last(one: sp.Rational, two: sp.Rational, years: sp.Rational) -> Answer:
    parts = [lasts_longer(mean, years) for mean in (one, two)]
    return parts[0][0] * parts[1][0], parts[0][1] * parts[1][1]


@rule(
    TWO_PARTS,
    "What is the probability that at least one of the two parts lasts longer than <years>?",
)
def one_of_them_lasts(one: sp.Rational, two: sp.Rational, years: sp.Rational) -> Answer:
    parts = [lasts_longer(mean, years) for mean in (one, two)]
    first = parts[0][0] + parts[1][0] - sp.exp(-years / one - years / two)
    return first, 1 - (1 - parts[0][1]) * (1 - parts[1][1])


# ---------------------------------------------------------------------------------------------
# Solving
# ---------------------------------------------------------------------------------------------


def fitting_rules(prompt: str) -> Iterator[Callable[[], Answer]]:
    """Every rule whose wording is the whole text, ready to be answered."""
    for wording, function in RULES:
        data = wording.read(prompt)
        if data is not None:
            yield partial(function, *data)
    yield from trial_rules(prompt)


def exact_text(value: Any, second: Any, *, is_probability: bool) -> str:
    """Compare the two ways, and write the exact answer so that SymPy reads the same number."""
    answer = sp.sympify(value)
    need(answer.is_real and answer.is_finite and not answer.has(sp.Float), "no exact real number")
    tolerance = mp.mpf(10) ** -30 * max(1, abs(decimal(answer)))
    if answer.is_Rational and getattr(second, "is_Rational", False):
        agree = answer == second
    else:
        agree = abs(decimal(answer) - decimal(second)) < tolerance
    need(agree, "the two ways of computing the answer disagree")
    need(not is_probability or 0 <= answer <= 1, "a probability outside 0 to 1")
    text = str(answer)
    need(abs(decimal(sp.sympify(text)) - decimal(answer)) < tolerance, "the text of the answer")
    return text


def solve(prompt: str) -> str | list[str]:
    """Return the exact answer to a question, or two of them when the text asks for two values."""
    with mp.workdps(DIGITS):
        found = list(fitting_rules(prompt))
        need(found, "no rule fits this text")
        need(len(found) == 1, "more than one rule fits this text")
        answer, second = found[0]()
        is_probability = re.search(r"hat is the (?:conditional )?probability", prompt) is not None
        if isinstance(answer, list):
            return [
                exact_text(a, b, is_probability=False) for a, b in zip(answer, second, strict=True)
            ]
        return exact_text(answer, second, is_probability=is_probability)
