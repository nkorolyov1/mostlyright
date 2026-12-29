"""Statistics questions, solved a second time from their printed text alone.

This file is for the tests. A program writes course questions and computes their answers; this
file reads only the text that a student sees and computes the answer again in its own way. It
shares nothing with the program that writes the questions: no code, no data, no names of types.

How a rule recognises a text: a rule is a template of one whole prompt. Everything outside the
marks must be there letter for letter; a mark stands for something that changes from question to
question:

    <<x>>          a number, as it is printed in a sentence or, between dollar signs, in a formula
    <<x:kind>>     something else that has a printed form of its own (see KINDS): a whole number,
                   a positive number, a list, the points of a diagram, the groups of an analysis
    <<x=one|two>>  one of a few fixed words

Two marks with the same name must have the same text. A rule gets what stands at its marks and
returns its answer twice, computed in two different ways: from first principles where that is
feasible (raw data, a data set built to have the given sums, all samples counted, one n tried
after another), and with a formula or a second principle.

What the file does not know it refuses. ``solve`` raises ``Unknown`` when no rule fits the whole
text, when more than one rule fits, when the given data cannot occur or do not lead to one
answer, and when the two ways do not agree. It never picks the nearest rule.
"""

from __future__ import annotations

import itertools
import math
import re
from collections.abc import Callable, Iterable, Sequence
from fractions import Fraction

import mpmath
import sympy as sp
from sympy import Integer, Rational, sqrt


class Unknown(ValueError):
    """The text is not one that this file can answer; the message says why."""


def need(condition: object, reason: str) -> None:
    """Refuse the question unless the condition holds."""
    if not bool(condition):
        raise Unknown(reason)


# ---------- reading: from printed text to numbers ----------

PLAIN = r"(?:0|[1-9]\d*)(?:\.\d+)?"
WHOLE = r"(?:0|[1-9]\d*)"
FRACTION = r"\\frac\{[1-9]\d*\}\{[1-9]\d*\}"
IN_TEXT = rf"(?:{PLAIN}|\$-{PLAIN}\$)"
IN_FORMULA = rf"-?(?:{PLAIN}|{FRACTION})"
LIST = rf"(?:{IN_TEXT}, )*{IN_TEXT} and {IN_TEXT}"
UNKNOWN_Y = sp.Symbol("k")
NUMBER_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5}
LETTERS = "ABCD"


def series(item: str) -> str:
    """The pattern of a printed series: "item, item and item"."""
    return rf"(?:{item}, )*{item} and {item}"


def read_number(text: str) -> sp.Rational:
    text = text.strip("$")
    found = re.fullmatch(r"(-?)\\frac\{(\d+)\}\{(\d+)\}", text)
    if found:
        return Rational(int(found[1] + found[2]), int(found[3]))
    return Rational(text)


def read_whole(text: str) -> sp.Integer:
    need(int(text) > 0, "a size that is not positive")
    return Integer(int(text))


def read_positive(text: str) -> sp.Rational:
    value = read_number(text)
    need(value > 0, "a value that must be positive is not")
    return value


def read_list(text: str) -> list[sp.Rational]:
    return [read_number(part) for part in re.split(r", | and ", text)]


def read_word(text: str) -> int:
    return NUMBER_WORDS[text]


def read_points(text: str) -> list[tuple[sp.Expr, sp.Expr]]:
    pairs = re.findall(r"\((-?\d+), (-?\d+|k)\)", text)
    return [(Rational(x), UNKNOWN_Y if y == "k" else Rational(y)) for x, y in pairs]


def in_order(labels: Iterable[str], expected: Iterable[str]) -> None:
    need(all(a == b for a, b in zip(labels, expected, strict=False)), "the labels are out of order")


def read_groups(text: str) -> list[list[sp.Rational]]:
    found = re.findall(r"[Gg]roup (\d+) has the values ([^;]*)", text)
    in_order([number for number, _ in found], map(str, itertools.count(1)))
    return [read_list(values) for _, values in found]


def read_group_facts(text: str) -> list[tuple[sp.Integer, sp.Rational, sp.Rational]]:
    """The size, the mean and the sample variance of each group."""
    found = re.findall(
        rf"[Gg]roup (\d+) has (\d+) values with a mean of ({IN_TEXT})"
        rf" and a sample variance of ({IN_TEXT})",
        text,
    )
    in_order([number for number, *_ in found], map(str, itertools.count(1)))
    return [(read_whole(n), read_number(m), read_number(v)) for _, n, m, v in found]


def read_labelled(text: str) -> list[sp.Integer]:
    """Observed numbers such as "9 of type A, 86 of type B and 75 of type C"."""
    found = re.findall(r"(\d+) (?:of type|in class) ([A-D])", text)
    in_order([letter for _, letter in found], LETTERS)
    return [Integer(int(number)) for number, _ in found]


def read_drinks(text: str) -> list[sp.Integer]:
    return [Integer(int(number)) for number in re.findall(r"\d+", text)]


def read_ratio(text: str) -> list[sp.Integer]:
    return [read_whole(part) for part in text.split(" : ")]


def read_occurrences(text: str) -> list[tuple[sp.Integer, sp.Integer]]:
    """Pairs (value, how often) from "2 for 4 days" or "the value 2 occurs 8 times"."""
    numbers = [Integer(int(number)) for number in re.findall(r"\d+", text)]
    pairs = list(zip(numbers[::2], numbers[1::2], strict=True))
    need(len({value for value, _ in pairs}) == len(pairs), "a value is listed twice")
    return pairs


def linear(variable: str) -> str:
    """The pattern of a linear expression in the variable: "5 - 4.5 x", "18 + x", "2 x_i - 1"."""
    size = rf"(?:{PLAIN}|{FRACTION})"
    term = rf"(?:{size} )?{variable}"
    return rf"(?:-?{size} [+-] {term}|-?{term}(?: [+-] {size})?)"


def read_linear(text: str) -> tuple[sp.Rational, sp.Rational]:
    """The constant and the factor of the variable."""
    constant, factor, sign, size = Integer(0), Integer(0), 1, None
    for token in re.sub(r"^-", "- ", text).split(" "):
        if token in {"+", "-"}:
            constant += sign * (size or 0)
            sign, size = (1 if token == "+" else -1), None
        elif token[0] in "xy":
            factor = sign * (Integer(1) if size is None else size)
            size = None
        else:
            size = read_number(token)
    constant += sign * (size or 0)
    need(factor != 0, "the variable has the factor 0")
    return constant, factor


POINT = r"\$\(-?\d+, (?:-?\d+|k)\)\$"
GROUP = rf"roup \d+ has the values {LIST}"
GROUP_FACTS = (
    rf"roup \d+ has {WHOLE} values with a mean of {IN_TEXT} and a sample variance of {IN_TEXT}"
)

# For each kind: the pattern of its printed form, and the function that reads it.
KINDS: dict[str, tuple[str, Callable]] = {
    "whole": (WHOLE, read_whole),
    "list": (LIST, read_list),
    "word": ("|".join(NUMBER_WORDS), read_word),
    "points": (series(POINT), read_points),
    "point": (POINT, read_points),
    "groups": (rf"G{GROUP}(?:; g{GROUP})+", read_groups),
    "group_facts": (rf"G{GROUP_FACTS}(?:; g{GROUP_FACTS})+", read_group_facts),
    "types": (series(rf"{WHOLE} of type [A-D]"), read_labelled),
    "classes": (series(rf"{WHOLE} in class [A-D]"), read_labelled),
    "drinks": (
        rf"{WHOLE} prefer tea and {WHOLE} prefer coffee"
        rf"|{WHOLE} prefer tea, {WHOLE} prefer coffee and {WHOLE} prefer water",
        read_drinks,
    ),
    "ratio": (rf"{WHOLE}(?: : {WHOLE})+", read_ratio),
    "children": (series(rf"{WHOLE} for {WHOLE} children"), read_occurrences),
    "days": (series(rf"{WHOLE} for {WHOLE} days"), read_occurrences),
    "matches": (series(rf"{WHOLE} for {WHOLE} matches"), read_occurrences),
    "occurrences": (series(rf"the value {WHOLE} occurs {WHOLE} times"), read_occurrences),
    "of_x": (linear("x"), read_linear),
    "of_xi": (linear("x_i"), read_linear),
    "of_yi": (linear("y_i"), read_linear),
}
NUMBERS = {"number": read_number, "positive": read_positive}
MARK = re.compile(r"<<(\w+)(?::(\w+)|=([^>]+))?>>")

Answer = sp.Expr | list[sp.Expr]
TwoWays = tuple[Answer, Answer]
RULES: list[tuple[re.Pattern[str], dict[str, Callable], Callable[..., TwoWays]]] = []


def pattern_of(template: str) -> tuple[re.Pattern[str], dict[str, Callable]]:
    """The regular expression of a template, and how to read what stands at each mark."""
    expression, readers, position = "", {}, 0
    for mark in MARK.finditer(template):
        expression += re.escape(template[position : mark.start()])
        position = mark.end()
        name, kind, words = mark[1], mark[2] or "number", mark[3]
        if name in readers:
            expression += f"(?P={name})"
            continue
        if words:
            form, readers[name] = "|".join(map(re.escape, words.split("|"))), str
        elif kind in NUMBERS:
            in_formula = template[: mark.start()].count("$") % 2 == 1
            form, readers[name] = IN_FORMULA if in_formula else IN_TEXT, NUMBERS[kind]
        else:
            form, readers[name] = KINDS[kind]
        expression += f"(?P<{name}>{form})"
    return re.compile(expression + re.escape(template[position:])), readers


def rule(template: str) -> Callable[[Callable[..., TwoWays]], Callable[..., TwoWays]]:
    """Register a function as the rule for the prompts of one template."""

    def register(function: Callable[..., TwoWays]) -> Callable[..., TwoWays]:
        RULES.append((*pattern_of(template), function))
        return function

    return register


# ---------- answering ----------


def tidy(value: sp.Expr) -> sp.Expr:
    """The same number in a short exact form."""
    value = sp.sympify(value)
    return value if value.is_Rational else sp.sqrtdenest(sp.radsimp(sp.expand(value)))


def same(first: sp.Expr, second: sp.Expr) -> bool:
    """Whether two exact numbers agree (to 40 digits when one of them is not rational)."""
    first, second = sp.sympify(first), sp.sympify(second)
    if first.is_Rational and second.is_Rational:
        return first == second
    x, y = sp.N(first, 50), sp.N(second, 50)
    return bool(abs(x - y) < sp.Float("1e-40", 50) * (1 + abs(x)))


def exact_text(first: sp.Expr, second: sp.Expr) -> str:
    """The text of the first answer, after the comparison with the second one."""
    value = tidy(first)
    need(value.is_number and value.is_finite and value.is_real, "the answer is not a real number")
    need(same(value, first) and same(value, second), "the two ways do not agree")
    text = str(value)
    need(sp.sympify(text) == value, "the answer cannot be written down exactly")
    return text


def solve(prompt: str) -> str | list[str]:
    """The exact answer to a printed question, as text for ``sympy.sympify``.

    For a question that asks for two values it is a list of two texts, in the order asked for.
    """
    fitting = [
        (found, readers, function)
        for pattern, readers, function in RULES
        if (found := pattern.fullmatch(prompt))
    ]
    need(fitting, "no rule fits the text")
    need(len(fitting) == 1, "more than one rule fits the text")
    found, readers, function = fitting[0]
    try:
        first, second = function(**{name: read(found[name]) for name, read in readers.items()})
    except ZeroDivisionError:
        raise Unknown("the data lead to a division by zero") from None
    if isinstance(first, list):
        return [exact_text(a, b) for a, b in zip(first, second, strict=True)]
    return exact_text(first, second)


# ---------- tools: everything from raw data ----------


def mean(values: Sequence[sp.Expr]) -> sp.Expr:
    return sum(values, Integer(0)) / len(values)


def squares(values: Sequence[sp.Expr]) -> sp.Expr:
    """The sum of the squared deviations from the mean."""
    centre = mean(values)
    return sp.expand(sum((x - centre) ** 2 for x in values))


def pair_squares(values: Sequence[sp.Expr]) -> sp.Expr:
    """The same sum from the differences of all pairs of values, without the mean."""
    pairs = itertools.combinations(values, 2)
    return sp.expand(sum(((a - b) ** 2 for a, b in pairs), Integer(0)) / len(values))


def median(values: Sequence[sp.Expr]) -> sp.Expr:
    ordered = sorted(values)
    half = len(ordered) // 2
    return ordered[half] if len(ordered) % 2 else (ordered[half - 1] + ordered[half]) / 2


def median_by_distance(values: Sequence[sp.Expr]) -> sp.Expr:
    """The middle of all points for which the sum of the distances to the values is least."""
    totals = {t: sum(abs(x - t) for x in values) for t in set(values)}
    best = [t for t, total in totals.items() if total == min(totals.values())]
    return (min(best) + max(best)) / 2


def written_out(pairs: Sequence[tuple[sp.Integer, sp.Integer]]) -> list[sp.Integer]:
    """The whole list of values, from pairs (value, how often)."""
    return [value for value, times in pairs for _ in range(int(times))]


def build(size: sp.Integer, centre: sp.Expr, total: sp.Expr) -> list[sp.Expr]:
    """A data set with this size, this mean and this sum of squared deviations."""
    need(size >= 2 and total >= 0, "no data set has these values")
    step = sqrt(total / 2)
    return [centre + step, centre - step] + [centre] * (int(size) - 2)


def build_points(sxx: sp.Expr, sxy: sp.Expr, syy: sp.Expr) -> list[tuple[sp.Expr, sp.Expr]]:
    """Four points with these sums of squares and products about the means."""
    need(sxx > 0 and syy > 0, "values without any spread")
    rest = syy - sxy**2 / sxx
    need(rest >= 0, "a correlation beyond 1")
    along = [1 / sqrt(2), -1 / sqrt(2), Integer(0), Integer(0)]
    across = [1 / sqrt(6), 1 / sqrt(6), -2 / sqrt(6), Integer(0)]
    return [
        (sqrt(sxx) * u, sxy / sqrt(sxx) * u + sqrt(rest) * w)
        for u, w in zip(along, across, strict=True)
    ]


def fit(points: Sequence[tuple[sp.Expr, sp.Expr]]) -> tuple[sp.Expr, sp.Expr]:
    """Intercept and slope: both derivatives of the sum of squared distances are set to 0."""
    a, b = sp.symbols("a b")
    total = sum((y - a - b * x) ** 2 for x, y in points)
    solutions = sp.solve([sp.diff(total, a), sp.diff(total, b)], [a, b], dict=True)
    need(len(solutions) == 1 and len(solutions[0]) == 2, "no single least-squares line")
    return solutions[0][a], solutions[0][b]


def residual_squares(points: Sequence[tuple[sp.Expr, sp.Expr]]) -> sp.Expr:
    a, b = fit(points)
    return sum((y - a - b * x) ** 2 for x, y in points)


def sums_about_means(
    points: Sequence[tuple[sp.Expr, sp.Expr]],
) -> tuple[sp.Expr, sp.Expr, sp.Expr]:
    """Sxx, Sxy and Syy, each value taken from its mean."""
    mx, my = mean([x for x, _ in points]), mean([y for _, y in points])
    return (
        sp.expand(sum((x - mx) ** 2 for x, _ in points)),
        sp.expand(sum((x - mx) * (y - my) for x, y in points)),
        sp.expand(sum((y - my) ** 2 for _, y in points)),
    )


def sums_from_pairs(
    points: Sequence[tuple[sp.Expr, sp.Expr]],
) -> tuple[sp.Expr, sp.Expr, sp.Expr]:
    """Sxx, Sxy and Syy from the differences of all pairs of points, without the means."""
    steps = [(p[0] - q[0], p[1] - q[1]) for p, q in itertools.combinations(points, 2)]
    size = len(points)
    return (
        sp.expand(sum(u * u for u, _ in steps) / size),
        sp.expand(sum(u * v for u, v in steps) / size),
        sp.expand(sum(v * v for _, v in steps) / size),
    )


def pearson(sxx: sp.Expr, sxy: sp.Expr, syy: sp.Expr) -> sp.Expr:
    need(sxx > 0 and syy > 0, "values without any spread")
    need(sxy**2 <= sxx * syy, "a correlation beyond 1")
    return sxy / sqrt(sxx * syy)


def pearson_from_slopes(points: Sequence[tuple[sp.Expr, sp.Expr]]) -> sp.Expr:
    """The root of the product of the slopes of y on x and of x on y, with their sign."""
    slope = fit(points)[1]
    other = fit([(y, x) for x, y in points])[1]
    return sp.sign(slope) * sqrt(sp.simplify(slope * other))


def fraction(value: sp.Rational) -> Fraction:
    return Fraction(int(value.p), int(value.q))


def least(fits: Callable[[int], bool], limit: int = 100_000) -> sp.Integer:
    """The least n from 1 on that fits, found by trying one n after another."""
    for n in range(1, limit):
        if fits(n):
            return Integer(n)
    raise Unknown("no n fits")


def least_size(variance: sp.Rational, bound: sp.Rational) -> tuple[sp.Integer, sp.Integer]:
    """The least n with sqrt(variance / n) at most the bound, in two ways."""
    need(variance > 0 and bound > 0, "a bound or a variance that is not positive")
    total, square = fraction(variance), fraction(bound**2)
    return sp.ceiling(variance / bound**2), least(lambda n: total <= square * n)


def variance_of_mean(deviation: sp.Expr, size: sp.Integer) -> sp.Expr:
    """The variance of the mean of independent observations, summed term by term.

    The observations here are plus or minus the standard deviation, each with probability 1/2,
    so the number of plus signs has a binomial distribution.
    """
    n = int(size)
    total = sum(math.comb(n, j) * (2 * j - n) ** 2 for j in range(n + 1))
    return Rational(total, 2**n * n**2) * deviation**2


def binomial_variance(size: sp.Integer, share: sp.Rational) -> sp.Rational:
    """The variance of a binomial number, summed term by term."""
    n, p, q = int(size), int(share.p), int(share.q)
    total = sum(
        math.comb(n, j) * p**j * (q - p) ** (n - j) * (j * q - n * p) ** 2 for j in range(n + 1)
    )
    return Rational(total, q ** (n + 2))


def whole(value: sp.Expr, what: str) -> sp.Expr:
    need(value.is_Integer and value > 0, f"{what} is not a whole number")
    return value


# ---------- analysis of variance ----------

MEAN_SQUARES = (
    "a mean square is a sum of squares divided by its degrees of freedom. "
    "Between the groups, these are the number of groups minus 1; within the groups, they are "
    "the number of all values minus the number of groups. "
)
F_MEANS = (
    "The F statistic of the one-way analysis of variance is the mean square between the groups "
    "divided by the mean square within the groups; " + MEAN_SQUARES
)
F_ASKED = "What is the F statistic?"
EQUAL_GROUPS = (
    "In a one-way analysis of variance there are <<k:whole>> groups with <<n:whole>> values each. "
)
TOTAL_SUM = (
    "The total sum of squares (the squared difference between each value and the mean of all "
    "values, added up over all values) is <<total>>, and "
)

Groups = list[list[sp.Expr]]


def sums_of_squares(groups: Groups) -> tuple[sp.Expr, sp.Expr]:
    """Between and within the groups, both straight from their definitions."""
    centre = mean([x for group in groups for x in group])
    between = sum(len(group) * (mean(group) - centre) ** 2 for group in groups)
    return sp.expand(between), sp.expand(sum(squares(group) for group in groups))


def sums_without_means(groups: Groups) -> tuple[sp.Expr, sp.Expr]:
    """The same two sums from differences of pairs: between is total minus within."""
    within = sum(pair_squares(group) for group in groups)
    return pair_squares([x for group in groups for x in group]) - within, within


def mean_squares(groups: Groups, sums: tuple[sp.Expr, sp.Expr]) -> list[sp.Expr]:
    size = sum(map(len, groups))
    need(len(groups) >= 2 and size > len(groups), "too few groups or values")
    return [sums[0] / (len(groups) - 1), sums[1] / (size - len(groups))]


def f_statistic(groups: Groups, sums: tuple[sp.Expr, sp.Expr]) -> sp.Expr:
    between, within = mean_squares(groups, sums)
    need(within > 0, "no spread within the groups")
    return between / within


def f_two_ways(groups: Groups) -> TwoWays:
    return (
        f_statistic(groups, sums_of_squares(groups)),
        f_statistic(groups, sums_without_means(groups)),
    )


def build_groups(k: sp.Integer, n: sp.Integer, between: sp.Expr, within: sp.Expr) -> Groups:
    """Groups of equal size that have these two sums of squares."""
    need(k >= 2 and n >= 2, "too few groups or values")
    need(between >= 0 and within > 0, "sums of squares that cannot occur")
    step = sqrt(between / (2 * n))
    centres = [step, -step] + [Integer(0)] * (int(k) - 2)
    return [build(n, centres[0], within)] + [[centre] * int(n) for centre in centres[1:]]


def f_from_sums(k: sp.Integer, n: sp.Integer, between: sp.Expr, within: sp.Expr) -> TwoWays:
    groups = build_groups(k, n, between, within)
    by_formula = (between / (k - 1)) / (within / (k * n - k))
    return by_formula, f_statistic(groups, sums_of_squares(groups))


@rule(
    "<<groups:groups>>. What is the sum of squares within the groups (the squared difference "
    "between each value and the mean of its own group, added up over all values)?"
)
def sum_within(groups):
    return sums_of_squares(groups)[1], sums_without_means(groups)[1]


@rule(
    "<<groups:groups>>. What is the sum of squares between the groups (for each group, its size "
    "times the squared difference between its mean and the mean of all values, added up over "
    "the groups)?"
)
def sum_between(groups):
    return sums_of_squares(groups)[0], sums_without_means(groups)[0]


@rule("<<groups:groups>>. " + F_MEANS + F_ASKED)
def f_of_raw_data(groups):
    return f_two_ways(groups)


@rule(
    "<<groups:groups>>. In the one-way analysis of variance of these groups, let $b$ be the mean "
    "square between the groups and $w$ the mean square within the groups; "
    + MEAN_SQUARES
    + "Give the values of $b$ and $w$ in this order."
)
def both_mean_squares(groups):
    return (
        mean_squares(groups, sums_of_squares(groups)),
        mean_squares(groups, sums_without_means(groups)),
    )


@rule(
    "<<groups:groups>>. Then each value of group <<which:whole>> is "
    "<<change=increased|decreased>> by <<step>>, and the other groups stay as they are. "
    + F_MEANS
    + "What is the F statistic of the <<count:word>> groups after this change?"
)
def f_after_a_shift(groups, which, change, step, count):
    need(count == len(groups) and which <= count, "the number of groups does not fit")
    shift = step if change == "increased" else -step
    changed = [
        [x + shift for x in group] if number == which else group
        for number, group in enumerate(groups, 1)
    ]
    return f_two_ways(changed)


@rule(
    "There are <<count:word>> groups. <<facts:group_facts>>. The divisor of each sample variance "
    "is the number of values in the group minus 1. " + F_MEANS + F_ASKED
)
def f_from_means_and_variances(count, facts):
    need(count == len(facts), "the number of groups does not fit")
    groups = [build(n, centre, (n - 1) * variance) for n, centre, variance in facts]
    size = sum(n for n, _, _ in facts)
    centre = sum(n * m for n, m, _ in facts) / size
    between = sum(n * (m - centre) ** 2 for n, m, _ in facts)
    within = sum((n - 1) * variance for n, _, variance in facts)
    return f_statistic(groups, (between, within)), f_statistic(groups, sums_without_means(groups))


@rule(
    EQUAL_GROUPS + "The sum of squares between the groups is <<between>>, and the sum of squares "
    "within the groups is <<within>>. " + F_MEANS + F_ASKED
)
def f_from_both_sums(k, n, between, within):
    return f_from_sums(k, n, between, within)


@rule(
    EQUAL_GROUPS
    + TOTAL_SUM
    + "the sum of squares between the groups is <<between>>. "
    + F_MEANS
    + F_ASKED
)
def f_from_total_and_between(k, n, total, between):
    return f_from_sums(k, n, between, total - between)


@rule(
    EQUAL_GROUPS
    + TOTAL_SUM
    + "the sum of squares within the groups is <<within>>. "
    + F_MEANS
    + F_ASKED
)
def f_from_total_and_within(k, n, total, within):
    return f_from_sums(k, n, total - within, within)


@rule(
    EQUAL_GROUPS
    + F_MEANS
    + "The F statistic is <<f:positive>>, and the sum of squares between the groups is "
    "<<between:positive>>. What is the sum of squares within the groups?"
)
def within_from_f(k, n, f, between):
    need(k >= 2 and n >= 2, "too few groups or values")
    within = between / (k - 1) / f * (k * n - k)
    groups = build_groups(k, n, between, within)
    need(f_statistic(groups, sums_of_squares(groups)) == f, "the F statistic does not come back")
    w = sp.Symbol("w", positive=True)
    return within, sp.solve(between * (k * n - k) - f * w * (k - 1), w)[0]


# ---------- chi-square statistics ----------

CHI_CLASSES = (
    r"The chi-square statistic is the sum of $\frac{(O - E)^2}{E}$ over all classes, where $O$ is "
    "the observed and $E$ the expected number. "
)
CHI_ASKED = "What is the value of the chi-square statistic"
CHI_AND_FREEDOM = (
    "let $q$ be the value of the chi-square statistic and $f$ its number of degrees of freedom. "
    "Give the values of $q$ and $f$ in this order."
)
THEORY = (
    "By a theory, the types <<names=A, B and C|A, B, C and D>> of a plant occur in the ratio "
    "<<ratio:ratio>>, in this order. "
)
PLANTS = THEORY + "Among <<n:whole>> plants there are <<seen:types>>. " + CHI_CLASSES
TWO_GROUPS = (
    "Of <<n:whole>> adults, <<adults:drinks>>. Of <<m:whole>> children, <<children:drinks>>. "
)
CHI_TABLE = (
    "The two features are the group and the preferred drink. "
    r"The chi-square statistic is the sum of $\frac{(O - E)^2}{E}$ over all cells of the table, "
    "without a correction for continuity, where $O$ is the observed number and $E$ the number "
    "expected if the two features are independent, with the row totals and column totals of the "
    "table. "
)


def check_types(names: str, ratio: list[sp.Integer]) -> None:
    need(len(re.findall(r"[A-D]", names)) == len(ratio), "the ratio does not fit the types")


def chi_classes(n: sp.Integer, seen: list[sp.Integer], ratio: list[sp.Integer]) -> TwoWays:
    need(len(seen) == len(ratio), "the number of classes does not fit")
    need(sum(seen) == n, "the observed numbers do not add up")
    expected = [n * part / sum(ratio) for part in ratio]
    pairs = list(zip(seen, expected, strict=True))
    return sum((o - e) ** 2 / e for o, e in pairs), sum(o**2 / e for o, e in pairs) - n


def chi_table(rows: list[list[sp.Integer]]) -> TwoWays:
    need(len({len(row) for row in rows}) == 1, "the rows have different lengths")
    row_totals, column_totals = (
        [sum(row) for row in rows],
        [sum(c) for c in zip(*rows, strict=True)],
    )
    size = sum(row_totals)
    need(all(row_totals) and all(column_totals), "an empty row or column")
    cells = [
        (seen, row_totals[i] * column_totals[j])
        for i, row in enumerate(rows)
        for j, seen in enumerate(row)
    ]
    by_definition = sum((o - product / size) ** 2 / (product / size) for o, product in cells)
    return by_definition, size * (sum(o**2 / product for o, product in cells) - 1)


def free_cells(rows: int, columns: int) -> sp.Integer:
    """Degrees of freedom of a table: the cells minus the independent conditions on the totals."""
    conditions = [
        [int(i == row) for i in range(rows) for _ in range(columns)] for row in range(rows)
    ] + [
        [int(j == column) for _ in range(rows) for j in range(columns)] for column in range(columns)
    ]
    return Integer(rows * columns - sp.Matrix(conditions).rank())


def drink_rows(n, adults, m, children) -> list[list[sp.Integer]]:
    need(sum(adults) == n and sum(children) == m, "the observed numbers do not add up")
    need(len(adults) == len(children), "the drinks of the two groups are not the same")
    return [adults, children]


@rule(
    "Each of <<n:whole>> observations falls into one of <<count:word>> classes. The observed "
    "numbers are <<seen:classes>>. The null hypothesis is that all <<count:word>> classes have "
    "the same probability. " + CHI_CLASSES + CHI_ASKED + "?"
)
def chi_equal_classes(n, count, seen):
    need(len(seen) == count, "the number of classes does not fit")
    return chi_classes(n, seen, [Integer(1)] * count)


@rule(PLANTS + CHI_ASKED + " for the test of the theory?")
def chi_theory(names, ratio, n, seen):
    check_types(names, ratio)
    return chi_classes(n, seen, ratio)


@rule(
    PLANTS
    + "For the test of the theory, in which no parameter is estimated from the data, "
    + CHI_AND_FREEDOM
)
def chi_theory_and_freedom(names, ratio, n, seen):
    check_types(names, ratio)
    first, second = chi_classes(n, seen, ratio)
    one_condition = sp.Matrix([[1] * len(ratio)]).rank()
    return [first, Integer(len(ratio) - 1)], [second, Integer(len(ratio) - one_condition)]


@rule(
    THEORY
    + "Among <<n:whole>> plants there are <<seen:whole>> of type <<letter=A|B|C|D>>. "
    + CHI_CLASSES
    + "What does the class of type <<letter=A|B|C|D>> alone add to the chi-square statistic?"
)
def chi_one_class(names, ratio, n, seen, letter):
    check_types(names, ratio)
    need(seen <= n and LETTERS.index(letter) < len(ratio), "the type or its number does not fit")
    expected = n * ratio[LETTERS.index(letter)] / sum(ratio)
    return (seen - expected) ** 2 / expected, seen**2 / expected - 2 * seen + expected


@rule(
    THEORY + "The theory is tested with <<n:whole>> plants. What is the expected number of plants "
    "of type <<letter=A|B|C|D>> among them, if the theory is right?"
)
def expected_plants(names, ratio, n, letter):
    check_types(names, ratio)
    need(LETTERS.index(letter) < len(ratio), "the type does not fit")
    share = ratio[LETTERS.index(letter)] / sum(ratio)
    p, q, size = int(share.p), int(share.q), int(n)
    total = sum(j * math.comb(size, j) * p**j * (q - p) ** (size - j) for j in range(size + 1))
    return n * share, Rational(total, q**size)


@rule(
    "A coin is tossed <<n:whole>> times, and it shows more heads than tails. The null hypothesis "
    "is that the coin is fair. There are two classes, heads and tails, and the chi-square "
    r"statistic is the sum of $\frac{(O - E)^2}{E}$ over both classes, where $O$ is the observed "
    "and $E$ the expected number. Its value is <<value:positive>>. How many heads are there?"
)
def heads_from_chi(n, value):
    half = n / 2
    fitting = [h for h in range(int(half) + 1, int(n) + 1) if 2 * (h - half) ** 2 / half == value]
    need(len(fitting) == 1, "no whole number of heads fits")
    return Integer(fitting[0]), half + sqrt(value * n) / 2


@rule(
    TWO_GROUPS + "The totals of the two groups and of the two drinks are kept. What is the "
    "expected number of <<group=adults|children>> who prefer <<drink=tea|coffee>>, if the "
    "preferred drink is independent of the group?"
)
def expected_cell(n, adults, m, children, group, drink):
    rows = drink_rows(n, adults, m, children)
    need(len(adults) == 2, "there are more than two drinks")
    row, column = int(group == "children"), int(drink == "coffee")
    size, group_size = int(n + m), int((n, m)[row])
    fans = int(rows[0][column] + rows[1][column])
    # The mean over all ways to choose who of all people makes up the group.
    ways = sum(
        j * math.comb(fans, j) * math.comb(size - fans, group_size - j)
        for j in range(min(fans, group_size) + 1)
    )
    return Rational(group_size * fans, size), Rational(ways, math.comb(size, group_size))


@rule(TWO_GROUPS + CHI_TABLE + CHI_ASKED + "?")
def chi_of_table(n, adults, m, children):
    return chi_table(drink_rows(n, adults, m, children))


@rule(TWO_GROUPS + CHI_TABLE + "For the test of independence, " + CHI_AND_FREEDOM)
def chi_of_table_and_freedom(n, adults, m, children):
    first, second = chi_table(drink_rows(n, adults, m, children))
    return [first, Integer(len(adults) - 1)], [second, free_cells(2, len(adults))]


# ---------- confidence intervals ----------

LEVELS = {90: "1.645", 95: "1.96", 99: "2.58"}
ENDS = "Let $a$ be the lower end and $b$ the upper end of the interval. "
ORDER_AB = "Give the values of $a$ and $b$ in this order"
MEAN_ENDS = (
    r"goes from $\bar{x} - z \frac{\sigma}{\sqrt{n}}$ to $\bar{x} + z \frac{\sigma}{\sqrt{n}}$"
)
SHARE_ENDS = (
    r"goes from $\hat{p} - z \sqrt{\frac{\hat{p} (1 - \hat{p})}{n}}$ "
    r"to $\hat{p} + z \sqrt{\frac{\hat{p} (1 - \hat{p})}{n}}$"
)
KNOWN_SIGMA = r"A population has known standard deviation $\sigma = <<sigma:positive>>$. "
LEVEL_MEAN = "With $z = <<z>>$, the <<level>>% confidence interval for the mean " + MEAN_ENDS
IN_FAVOUR = (
    r"In a random sample of $n = <<n:whole>>$ people, <<yes:whole>> are in favour of a plan; "
    r"$\hat{p}$ is their share in the sample. "
)
SYMBOLS = (
    r", where $\bar{x}$ is the sample mean, $\sigma$ is the known standard deviation of the "
    "population and $n$ is the number of independent observations. "
)


def check_level(level: sp.Rational, z: sp.Rational) -> None:
    need(
        level.is_Integer and int(level) in LEVELS and Rational(LEVELS[int(level)]) == z,
        "the value of z does not belong to the level",
    )


def ends(centre: sp.Expr, z: sp.Expr, variance: sp.Expr) -> list[sp.Expr]:
    """The ends of the interval: the centre plus or minus z standard deviations."""
    return [centre - z * sqrt(variance), centre + z * sqrt(variance)]


def ends_as_roots(centre: sp.Expr, z: sp.Expr, variance: sp.Expr) -> list[sp.Expr]:
    """The ends as the two numbers whose squared distance from the centre is z^2 variances."""
    t = sp.Symbol("t")
    roots = sp.solve((t - centre) ** 2 - z**2 * variance, t)
    need(len(roots) == 2, "the interval has no length")
    return sorted(roots, key=lambda root: sp.N(root, 30))


def half_length(low: sp.Rational, high: sp.Rational) -> sp.Rational:
    need(low < high, "the ends of the interval are in the wrong order")
    return (high - low) / 2


@rule(
    KNOWN_SIGMA + r"A sample of $n = <<n:whole>>$ independent observations has mean "
    r"$\bar{x} = <<centre>>$. " + LEVEL_MEAN + ". " + ENDS + ORDER_AB + "."
)
def interval_for_mean(sigma, n, centre, z, level):
    check_level(level, z)
    return ends(centre, z, sigma**2 / n), ends_as_roots(centre, z, variance_of_mean(sigma, n))


@rule(
    IN_FAVOUR + r"With $z = <<z>>$, the <<level>>% confidence interval for the share in the whole "
    "population " + SHARE_ENDS + ". " + ENDS + ORDER_AB + ", as numbers between 0 and 1."
)
def interval_for_share(n, yes, z, level):
    check_level(level, z)
    need(yes < n, "the share is 1 or more")
    share = yes / n
    answers = [Integer(1)] * int(yes) + [Integer(0)] * int(n - yes)
    first = ends(share, z, share * (1 - share) / n)
    need(first[0] >= 0 and first[1] <= 1, "the interval leaves the range from 0 to 1")
    return first, ends_as_roots(share, z, squares(answers) / n**2)


@rule(
    IN_FAVOUR + "The margin of error for the share in the whole population is "
    r"$z \sqrt{\frac{\hat{p} (1 - \hat{p})}{n}}$, with $z = <<z:positive>>$. "
    "What is this margin of error, as a number between 0 and 1?"
)
def margin_for_share(n, yes, z):
    need(yes < n, "the share is 1 or more")
    share = yes / n
    answers = [Integer(1)] * int(yes) + [Integer(0)] * int(n - yes)
    return z * sqrt(share * (1 - share) / n), z * sqrt(squares(answers)) / n


@rule(
    KNOWN_SIGMA + "For a sample of $n = <<n:whole>>$ independent observations, the <<level>>% "
    "confidence interval for the population mean is the sample mean plus or minus the margin of "
    r"error $z \frac{\sigma}{\sqrt{n}}$, with $z = <<z>>$. What is the margin of error?"
)
def margin_for_mean(sigma, n, level, z):
    check_level(level, z)
    return z * sigma / sqrt(n), z * sqrt(variance_of_mean(sigma, n))


@rule(
    LEVEL_MEAN + SYMBOLS + "For a sample of $n = <<n:whole>>$ independent observations this "
    r"interval goes from <<low>> to <<high>>. What is $\sigma$?"
)
def sigma_from_interval(z, level, n, low, high):
    check_level(level, z)
    s = sp.Symbol("s", positive=True)
    by_equation = sp.solve(low + 2 * z * s / sqrt(n) - high, s)
    need(len(by_equation) == 1, "no single standard deviation")
    return half_length(low, high) * sqrt(n) / z, by_equation[0]


@rule(
    LEVEL_MEAN + SYMBOLS + "For a sample of $n = <<n:whole>>$ independent observations this "
    "interval goes from <<low>> to <<high>>. A second sample from the same population has "
    "<<m:whole>> independent observations and the same sample mean. For it the <<other>>% "
    "confidence interval is calculated in the same way, with $z = <<w>>$. Let $a$ be the lower "
    "end and $b$ the upper end of this second interval. " + ORDER_AB + "."
)
def second_interval(z, level, n, low, high, m, other, w):
    check_level(level, z)
    check_level(other, w)
    half, centre = half_length(low, high), (low + high) / 2
    sigma = half * sqrt(n) / z
    scaled = half * (w / z) * sqrt(n / m)
    return ends(centre, w, sigma**2 / m), [centre - scaled, centre + scaled]


@rule(
    "A confidence interval for a population mean goes from <<low>> to <<high>>. It is the sample "
    "mean plus or minus the margin of error. Let $m$ be the sample mean and $e$ the margin of "
    "error. Give the values of $m$ and $e$ in this order."
)
def mean_and_margin(low, high):
    m, e = sp.symbols("m e")
    found = sp.solve([m - e - low, m + e - high], [m, e])
    return [(low + high) / 2, half_length(low, high)], [found[m], found[e]]


@rule(
    KNOWN_SIGMA + LEVEL_MEAN + r", where $\bar{x}$ is the sample mean and $n$ is the number of "
    "independent observations. For a sample this interval goes from <<low>> to <<high>>. "
    "What is $n$?"
)
def size_from_interval(sigma, z, level, low, high):
    check_level(level, z)
    half = half_length(low, high)
    size = whole((z * sigma / half) ** 2, "the size of the sample")
    target, square = fraction((z * sigma) ** 2), fraction(half**2)
    return size, least(lambda n: square * n == target)


@rule(
    "With $z = <<z>>$, the <<level>>% confidence interval for the share of a population "
    + SHARE_ENDS
    + r", where $\hat{p}$ is the share in a random sample of $n$ people. For a sample this "
    "interval goes from <<low>> to <<high>>. What is $n$?"
)
def size_from_share_interval(z, level, low, high):
    check_level(level, z)
    half, share = half_length(low, high), (low + high) / 2
    need(0 < share < 1, "the share is not between 0 and 1")
    size = whole(z**2 * share * (1 - share) / half**2, "the size of the sample")
    whole(size * share, "the number of people in favour")
    target, square = fraction(z**2 * share * (1 - share)), fraction(half**2)
    return size, least(lambda n: square * n == target)


@rule(
    KNOWN_SIGMA + r"For a sample of $n = <<n:whole>>$ independent observations with mean "
    r"$\bar{x}$, a confidence interval for the population mean " + MEAN_ENDS + ". This interval "
    "goes from <<low>> to <<high>>. Which value of $z$ was used?"
)
def z_from_interval(sigma, n, low, high):
    z = sp.Symbol("z")
    by_equation = sp.solve(low + 2 * z * sqrt(variance_of_mean(sigma, n)) - high, z)[0]
    return half_length(low, high) * sqrt(n) / sigma, by_equation


@rule(
    "Two independent samples come from two populations with known standard deviations. The first "
    "has <<n:whole>> independent observations with a sample mean of <<x>>, and its population has "
    "a standard deviation of <<s:positive>>. The second has <<m:whole>> independent observations "
    "with a sample mean of <<y>>, and its population has a standard deviation of <<t:positive>>. "
    "The <<level>>% confidence interval for the first population mean minus the second is the "
    "difference of the sample means plus or minus $z$ standard deviations of this difference, "
    "with $z = <<z>>$. " + ENDS + ORDER_AB + "."
)
def interval_for_difference(n, x, s, m, y, t, level, z):
    check_level(level, z)
    counted = variance_of_mean(s, n) + variance_of_mean(t, m)
    return ends(x - y, z, s**2 / n + t**2 / m), ends_as_roots(x - y, z, counted)


# ---------- correlation ----------

R_ASKED = "What is the correlation coefficient $r$ (Pearson)"
SOME_POINTS = r"Some points $(x_i, y_i)$ have means $\bar{x}$ and $\bar{y}$. "
SXX = r"$S_{xx} = \sum (x_i - \bar{x})^2$"
SYY = r"$S_{yy} = \sum (y_i - \bar{y})^2$"
SXY = r"$S_{xy} = \sum (x_i - \bar{x})(y_i - \bar{y})$"
THREE_SUMS = (
    SOME_POINTS + "The sums " + SXX + ", " + SYY + " and " + SXY + ", taken over all points, are "
    "$S_{xx} = <<sxx>>$, $S_{yy} = <<syy>>$ and $S_{xy} = <<sxy>>$. "
)
DATA = "The data are the points <<points:points>>. "
PAIRS = "In a sample of $n$ pairs $(x_i, y_i)$ the values $x_i$ have a "
SPREADS = (
    PAIRS + "standard deviation of <<s:positive>>, the values $y_i$ have a standard deviation of "
    "<<t:positive>>, and "
)
FIVE_SUMS = r"For <<n:whole>> points $(x_i, y_i)$ the sums over all points are "


@rule(THREE_SUMS + R_ASKED + "?")
def r_from_sums(sxx, syy, sxy):
    return pearson(sxx, sxy, syy), pearson_from_slopes(build_points(sxx, sxy, syy))


@rule(DATA + R_ASKED + "?")
def r_from_points(points):
    need(all(y != UNKNOWN_Y for _, y in points), "a point has an unknown value")
    return pearson(*sums_about_means(points)), pearson_from_slopes(points)


@rule(DATA + "What is the square $r^2$ of the correlation coefficient (Pearson)?")
def r_squared(points):
    need(all(y != UNKNOWN_Y for _, y in points), "a point has an unknown value")
    explained = 1 - residual_squares(points) / squares([y for _, y in points])
    return pearson(*sums_about_means(points)) ** 2, explained


@rule(
    SPREADS
    + "the covariance of the two is <<covariance>>, all with the divisor $n - 1$. "
    + R_ASKED
    + "?"
)
def r_from_covariance(s, t, covariance):
    sample = build_points(3 * s**2, 3 * covariance, 3 * t**2)
    return pearson(s**2, covariance, t**2), pearson_from_slopes(sample)


@rule(
    FIVE_SUMS + r"$\sum x_i = <<sx>>$, $\sum y_i = <<sy>>$, $\sum x_i^2 = <<sum_xx>>$, "
    r"$\sum y_i^2 = <<sum_yy>>$ and $\sum x_i y_i = <<sum_xy>>$. " + R_ASKED + "?"
)
def r_from_plain_sums(n, sx, sy, sum_xx, sum_yy, sum_xy):
    about = (sum_xx - sx**2 / n, sum_xy - sx * sy / n, sum_yy - sy**2 / n)
    return pearson(*about), pearson_from_slopes(build_points(*about))


@rule(
    "For some points $(x_i, y_i)$ two least-squares lines are calculated. The line $y = a + b x$, "
    "which predicts $y$ from $x$, has slope $b = <<b>>$. The line $x = c + d y$, which predicts "
    "$x$ from $y$, has slope $d = <<d>>$. " + R_ASKED + " of $x$ and $y$?"
)
def r_from_two_slopes(b, d):
    need(b * d > 0, "the two slopes must have the same sign")
    points = build_points(Integer(1), b, b / d)
    need(same(fit([(y, x) for x, y in points])[1], d), "the second slope does not come back")
    return sp.sign(b) * sqrt(b * d), pearson(*sums_about_means(points))


@rule(
    PAIRS + "variance of <<vx:positive>>, the values $y_i$ have a variance of <<vy:positive>>, and "
    "the values $x_i <<sign=+|->> y_i$ have a variance of <<both>>, all with the divisor $n - 1$. "
    + R_ASKED
    + " of the values $x_i$ and $y_i$?"
)
def r_from_variances(vx, vy, sign, both):
    factor = 1 if sign == "+" else -1
    covariance = factor * (both - vx - vy) / 2
    sample = build_points(3 * vx, 3 * covariance, 3 * vy)
    combined = squares([x + factor * y for x, y in sample]) / 3
    need(same(combined, both), "the third variance does not come back")
    return pearson(vx, covariance, vy), pearson_from_slopes(sample)


@rule(
    SPREADS + "their correlation coefficient is $r = <<r>>$. Each $x_i$ is replaced by "
    "$u_i = <<u:of_xi>>$, and each $y_i$ by $v_i = <<v:of_yi>>$. All standard deviations and "
    "covariances have the divisor $n - 1$. What is the covariance of the values $u_i$ and $v_i$?"
)
def covariance_after_change(s, t, r, u, v):
    sample = build_points(3 * s**2, 3 * r * s * t, 3 * t**2)
    changed = [(u[0] + u[1] * x, v[0] + v[1] * y) for x, y in sample]
    return u[1] * v[1] * r * s * t, sums_about_means(changed)[1] / 3


# ---------- lines of best fit ----------

LINE = (
    "Let $y = a + b x$ be the least-squares line, for which the sum of the squares of the vertical "
    "distances of the points from the line is as small as possible. "
)
RESIDUAL = (
    "The residual of a point is its value $y$ minus the value that the line predicts for its $x$. "
)
RESIDUALS_ASKED = RESIDUAL + "What is the sum of the squares of all residuals?"
TWO_MEANS = (
    "For some data the mean of the values $x$ is <<mx>> and the mean of the values $y$ is <<my>>. "
    + LINE
    + "Its slope is $b = <<b>>$. "
)


def known_points(points: list[tuple[sp.Expr, sp.Expr]]) -> None:
    need(all(y != UNKNOWN_Y for _, y in points), "a point has an unknown value")
    need(len({x for x, _ in points}) > 1, "all points have the same x")


def centred_line(points: Sequence[tuple[sp.Expr, sp.Expr]]) -> tuple[sp.Expr, sp.Expr]:
    """Intercept and slope from the differences of all pairs of points and the two means."""
    sxx, sxy, _ = sums_from_pairs(points)
    slope = sxy / sxx
    return mean([y for _, y in points]) - slope * mean([x for x, _ in points]), slope


def around(mx: sp.Expr, my: sp.Expr, slope: sp.Expr) -> list[tuple[sp.Expr, sp.Expr]]:
    """Points with these means and this least-squares slope that do not lie on the line."""
    shape = [(-1, 1), (0, -2), (1, 1)]
    return [(mx + step, my + slope * step + off) for step, off in shape]


@rule(THREE_SUMS + LINE + RESIDUALS_ASKED)
def residuals_from_sums(sxx, syy, sxy):
    return syy - sxy**2 / sxx, residual_squares(build_points(sxx, sxy, syy))


@rule(
    r"Some points $(x_i, y_i)$ have correlation coefficient $r = <<r>>$, and the mean of the "
    r"values $y_i$ is $\bar{y}$. The sum " + SYY + ", taken over all points, is "
    "$S_{yy} = <<syy:positive>>$. " + LINE + RESIDUALS_ASKED
)
def residuals_from_r(r, syy):
    return (1 - r**2) * syy, residual_squares(build_points(Integer(7), r * sqrt(7 * syy), syy))


@rule(DATA + LINE + RESIDUALS_ASKED)
def residuals_from_points(points):
    known_points(points)
    sxx, sxy, syy = sums_from_pairs(points)
    return residual_squares(points), syy - sxy**2 / sxx


@rule(DATA + LINE + RESIDUAL + "What is the residual of the point <<point:point>>?")
def one_residual(points, point):
    known_points(points)
    need(point[0] in points, "the point is not among the data")
    x, y = point[0]
    (a, b), (c, d) = fit(points), centred_line(points)
    return y - (a + b * x), y - (c + d * x)


@rule(DATA + LINE + "What is the slope $b$?")
def slope_from_points(points):
    known_points(points)
    return fit(points)[1], centred_line(points)[1]


@rule(DATA + LINE + "Which value of $y$ does this line predict for $x = <<x>>$?")
def prediction_from_points(points, x):
    known_points(points)
    (a, b), (c, d) = fit(points), centred_line(points)
    return a + b * x, c + d * x


@rule(DATA + LINE + ORDER_AB + ".")
def line_from_points(points):
    known_points(points)
    return list(fit(points)), list(centred_line(points))


@rule(
    "The data are the points <<points:points>>, where $k$ is an unknown number. "
    + LINE
    + "Its slope is $b = <<b>>$. What is the value of $k$?"
)
def unknown_value(points, b):
    known = [(x, y) for x, y in points if y != UNKNOWN_Y]
    need(len(known) == len(points) - 1, "the unknown number must occur exactly once")
    found = sp.solve(fit(points)[1] - b, UNKNOWN_Y)
    need(len(found) == 1, "no single value fits")
    centre = mean([x for x, _ in points])
    place = next(x for x, y in points if y == UNKNOWN_Y) - centre
    need(place != 0, "the slope does not depend on the unknown value")
    rest = sum((x - centre) * y for x, y in known)
    return found[0], (b * squares([x for x, _ in points]) - rest) / place


@rule(
    FIVE_SUMS + r"$\sum x_i = <<sx>>$, $\sum y_i = <<sy>>$, $\sum x_i^2 = <<sum_xx>>$ and "
    r"$\sum x_i y_i = <<sum_xy>>$. " + LINE + ORDER_AB + "."
)
def line_from_plain_sums(n, sx, sy, sum_xx, sum_xy):
    sxx = sum_xx - sx**2 / n
    need(n >= 2 and sxx > 0, "no points have these sums")
    a, b = sp.symbols("a b")
    found = sp.solve([n * a + b * sx - sy, a * sx + b * sum_xx - sum_xy], [a, b])
    slope = (sum_xy - sx * sy / n) / sxx
    return [found[a], found[b]], [(sy - slope * sx) / n, slope]


@rule(
    SOME_POINTS + "The sums " + SXX + " and " + SXY + ", taken over all points, are "
    "$S_{xx} = <<sxx:positive>>$ and $S_{xy} = <<sxy>>$. " + LINE + "What is the slope $b$?"
)
def slope_from_sums(sxx, sxy):
    return sxy / sxx, fit(build_points(sxx, sxy, sxy**2 / sxx + 1))[1]


@rule(
    "For some data the values $x$ have a standard deviation of <<s:positive>>, the values $y$ have "
    "a standard deviation of <<t:positive>>, and the correlation coefficient is $r = <<r>>$. "
    + LINE
    + "What is the slope $b$?"
)
def slope_from_r(s, t, r):
    return r * t / s, fit(build_points(s**2, r * s * t, t**2))[1]


@rule(TWO_MEANS + "Which value of $y$ does the line predict for $x = <<x>>$?")
def prediction_from_means(mx, my, b, x):
    points = around(mx, my, b)
    intercept, slope = fit(points)
    need(slope == b, "the slope does not come back")
    return my + b * (x - mx), intercept + slope * x


@rule(TWO_MEANS + "What is the intercept $a$?")
def intercept_from_means(mx, my, b):
    return my - b * mx, fit(around(mx, my, b))[0]


@rule(
    "For some points $(x_i, y_i)$ the least-squares line, for which the sum of the squares of the "
    "vertical distances is as small as possible, is $y = <<line:of_x>>$. Each $x_i$ is replaced by "
    "$u_i = <<u:of_xi>>$, and each $y_i$ by $v_i = <<v:of_yi>>$. The least-squares line of the new "
    "points $(u_i, v_i)$ is $v = c + d u$. Give the values of $c$ and $d$ in this order."
)
def line_after_change(line, u, v):
    # First way: v(y(x(u))). Second way: a new fit to points that have the given line.
    slope = v[1] * line[1] / u[1]
    points = around(Integer(2), line[0] + 2 * line[1], line[1])
    need(fit(points) == line, "the given line does not come back")
    changed = [(u[0] + u[1] * x, v[0] + v[1] * y) for x, y in points]
    return [v[0] + v[1] * line[0] - slope * u[0], slope], list(fit(changed))


# ---------- the rule of 68, 95 and 99.7 percent ----------

THREE_SHARES = (
    "Use this rule, with its three percentages taken as exact: 68%, 95% and 99.7% of the values "
    "lie within 1, 2 and 3 standard deviations of the mean, respectively. "
)
BELL = (
    "The <<what=daily sales, in euros|lengths of the rods, in millimetres"
    "|heights of the plants, in centimetres|weights of the apples, in grams>>, have a continuous "
    "distribution that is symmetric about its mean of <<centre>>, with a standard deviation of "
    "<<s:positive>>. " + THREE_SHARES
)
FROM_MANY = (
    "Of <<n:whole>> values chosen at random from this distribution, what is the expected number "
    "of values that are "
)
AS_SHARE = ", as a number between 0 and 1?"
CENTRAL = {0: "0", 1: "0.68", 2: "0.95", 3: "0.997", 4: "1"}
# The share of each band of one standard deviation, from the mean outwards; the last is open.
BANDS = ["0.34", "0.135", "0.0235", "0.0015"]

Region = tuple[int, int]


def steps_from_mean(x: sp.Rational, centre: sp.Rational, s: sp.Rational) -> int:
    steps = (x - centre) / s
    need(steps.is_Integer and abs(steps) <= 3, "the rule says nothing about this value")
    return int(steps)


def beyond(side: str, steps: int) -> Region:
    """The region above or below a value, in standard deviations from the mean."""
    return (steps, 4) if side == "greater than" else (-4, steps)


def between(low: int, high: int) -> Region:
    need(low < high, "the two values are in the wrong order")
    return low, high


def by_bands(region: Region) -> sp.Rational:
    """The share of a region: its bands added up."""
    bands = (step if step >= 0 else -step - 1 for step in range(*region))
    return sum((Rational(BANDS[band]) for band in bands), Integer(0))


def by_symmetry(region: Region) -> sp.Rational:
    """The share of a region from the central shares: half of each on either side."""
    low, high = (sp.sign(end) * Rational(CENTRAL[abs(end)]) / 2 for end in region)
    return high - low


@rule(BELL + "What share of the values are <<side=greater than|less than>> <<x>>" + AS_SHARE)
def share_beyond(what, centre, s, side, x):
    region = beyond(side, steps_from_mean(x, centre, s))
    return by_bands(region), by_symmetry(region)


@rule(BELL + "What share of the values <<lie=lie|do not lie>> between <<x>> and <<y>>" + AS_SHARE)
def share_between(what, centre, s, lie, x, y):
    region = between(steps_from_mean(x, centre, s), steps_from_mean(y, centre, s))
    inside, second = by_bands(region), by_symmetry(region)
    return (inside, second) if lie == "lie" else (1 - inside, 1 - second)


@rule(BELL + FROM_MANY + "<<side=greater than|less than>> <<x>>?")
def number_beyond(what, centre, s, n, side, x):
    region = beyond(side, steps_from_mean(x, centre, s))
    return n * by_bands(region), n * by_symmetry(region)


@rule(BELL + FROM_MANY + "<<lie=between|not between>> <<x>> and <<y>>?")
def number_between(what, centre, s, n, lie, x, y):
    region = between(steps_from_mean(x, centre, s), steps_from_mean(y, centre, s))
    inside, second = by_bands(region), by_symmetry(region)
    if lie == "not between":
        inside, second = 1 - inside, 1 - second
    return n * inside, n * second


@rule(
    BELL + "Two values are chosen at random and independently of each other. What is the "
    "probability, as a number between 0 and 1, that "
    "<<how=both are|at least one of them is|exactly one of them is>> "
    "<<side=greater than|less than>> <<x>>?"
)
def two_values(what, centre, s, how, side, x):
    region = beyond(side, steps_from_mean(x, centre, s))
    p, q = by_bands(region), 1 - by_symmetry(region)
    wanted = {"both are": {2}, "at least one of them is": {1, 2}, "exactly one of them is": {1}}
    # First way: the four cases yes/no for the two values. Second way: complements.
    cases = itertools.product((1, 0), repeat=2)
    counted = sum(
        (p if a else 1 - p) * (p if b else 1 - p) for a, b in cases if a + b in wanted[how]
    )
    both, neither = 1 - 2 * q + q**2, q**2
    short = {
        "both are": both,
        "at least one of them is": 1 - neither,
        "exactly one of them is": 1 - both - neither,
    }
    return counted, short[how]


@rule(
    BELL + "One value is chosen at random. Given that it is <<side=greater than|less than>> <<x>>, "
    "what is the probability, as a number between 0 and 1, that it is "
    "<<other=greater than|less than>> <<y>>?"
)
def one_value_given(what, centre, s, side, x, other, y):
    given = beyond(side, steps_from_mean(x, centre, s))
    wanted = beyond(other, steps_from_mean(y, centre, s))
    common = between(max(given[0], wanted[0]), min(given[1], wanted[1]))
    return by_bands(common) / by_bands(given), by_symmetry(common) / by_symmetry(given)


@rule(
    "The values of a population have a continuous distribution that is symmetric about its mean. "
    + THREE_SHARES
    + "By this rule, <<p>>% of the values are less than <<x>>, and <<q>>% of the values are less "
    "than <<y>>. Each of the numbers <<x>> and <<y>> differs from the mean by 1, 2 or 3 standard "
    "deviations. Let $m$ be the mean and $s$ the standard deviation. Give the values of $m$ and "
    "$s$ in this order."
)
def mean_and_deviation_from_shares(p, x, q, y):
    def steps(share: Callable[[Region], sp.Rational], percent: sp.Rational) -> int:
        places = [z for z in (-3, -2, -1, 1, 2, 3) if share((-4, z)) == percent / 100]
        need(len(places) == 1, "the percentage does not come from the rule")
        return places[0]

    i, j = steps(by_bands, p), steps(by_bands, q)
    need(i != j and (y - x) / (j - i) > 0, "the two percentages do not fit the values")
    s = (y - x) / (j - i)
    centre, spread = sp.symbols("centre spread")
    equations = [
        centre + steps(by_symmetry, p) * spread - x,
        centre + steps(by_symmetry, q) * spread - y,
    ]
    found = sp.solve(equations, [centre, spread])
    return [x - i * s, s], [found[centre], found[spread]]


# ---------- means and medians ----------

EVEN_MEDIAN = (
    "The median of an even number of values is the mean of the two middle values when the values "
    "are put in order. "
)


@rule("The values are <<values:list>>. " + EVEN_MEDIAN + "What is their median?")
def median_of_list(values):
    need(len(values) % 2 == 0, "the hint about an even number of values does not fit")
    return median(values), median_by_distance(values)


@rule("The values are <<values:list>>. What is their mean?")
def mean_of_list(values):
    start = values[0]
    return mean(values), start + sum(x - start for x in values) / len(values)


@rule(
    "A list has the values <<values:list>>, and one more value $x$. The median of all <<n:whole>> "
    "values is <<middle>>. " + EVEN_MEDIAN + "What is the value of $x$?"
)
def value_from_median(values, n, middle):
    need(n == len(values) + 1 and n % 2 == 0, "the number of values does not fit")
    ordered = sorted(values)
    centre = ordered[len(ordered) // 2]
    x = 2 * middle - centre
    need(median([*values, x]) == middle, "no value gives this median")
    # The median grows with x only while x lies strictly between the neighbours of the centre.
    low, high = ordered[len(ordered) // 2 - 1], ordered[len(ordered) // 2 + 1]
    need(low < x < high, "more than one value gives this median")
    t = sp.Symbol("t")
    return x, sp.solve((centre + t) / 2 - middle, t)[0]


def mean_number(n: sp.Integer, counts: list[tuple[sp.Integer, sp.Integer]]) -> TwoWays:
    need(sum(times for _, times in counts) == n, "the numbers do not add up")
    return sum(value * times for value, times in counts) / n, mean(written_out(counts))


@rule(
    "For each of <<n:whole>> children the number of books is counted. This number is "
    "<<counts:children>>. What is the mean number of books?"
)
def mean_number_of_books(n, counts):
    return mean_number(n, counts)


@rule(
    "For each of <<n:whole>> days the number of calls is counted. This number is "
    "<<counts:days>>. What is the mean number of calls?"
)
def mean_number_of_calls(n, counts):
    return mean_number(n, counts)


@rule(
    "For each of <<n:whole>> matches the number of goals is counted. This number is "
    "<<counts:matches>>. What is the mean number of goals?"
)
def mean_number_of_goals(n, counts):
    return mean_number(n, counts)


@rule(
    "In a list of <<n:whole>> values, <<counts:occurrences>>. " + EVEN_MEDIAN + "Let $m$ be the "
    "mean and $d$ the median of the list. Give the values of $m$ and $d$ in this order."
)
def mean_and_median(n, counts):
    need(n % 2 == 0, "the hint about an even number of values does not fit")
    first, second = mean_number(n, counts)
    values = written_out(counts)
    return [first, median(values)], [second, median_by_distance(values)]


@rule(
    "In a test, <<n:whole>> students of one class have a mean score of <<x>>, and <<k:whole>> "
    "students of another class have a mean score of <<y>>. What is the mean score of all these "
    "students together?"
)
def common_mean(n, x, k, y):
    return (n * x + k * y) / (n + k), mean([x] * int(n) + [y] * int(k))


@rule(
    "In a test, the <<n:whole>> students of class A have a mean score of <<x>>, and the students "
    "of class B have a mean score of <<y>>. The mean score of all students of the two classes "
    "together is <<both>>. How many students does class B have?"
)
def size_of_class(n, x, y, both):
    need(y != both, "no single size fits")
    size = whole(n * (both - x) / (y - both), "the size of the class")
    a, b, c = fraction(x), fraction(y), fraction(both)
    return size, least(lambda k: int(n) * a + k * b == (int(n) + k) * c)


@rule(
    "The mean of <<n:whole>> values was calculated as <<centre>>. Later it was found that one "
    "value had been entered as <<wrong>>, but its correct value is <<right>>. All other values "
    "were correct. What is the correct mean?"
)
def corrected_mean(n, centre, wrong, right):
    need(n >= 2, "too few values")
    others = [(n * centre - wrong) / (n - 1)] * int(n - 1)
    return centre + (right - wrong) / n, mean([*others, right])


@rule(
    "The mean of <<n:whole>> values is <<centre>>. All values but one are known: they are "
    "<<values:list>>. What is the unknown value?"
)
def missing_value(n, centre, values):
    need(len(values) == n - 1, "the number of values does not fit")
    return n * centre - sum(values), centre - sum(x - centre for x in values)


@rule(
    "The mean of the values in a list is <<before>>. After the value <<value>> is added to the "
    "list, the mean is <<after>>. How many values did the list have before?"
)
def length_of_list(before, value, after):
    need(before != after, "no single length fits")
    size = whole((value - after) / (after - before), "the length of the list")
    a, b, c = fraction(before), fraction(value), fraction(after)
    return size, least(lambda k: k * a + b == (k + 1) * c)


COURSE = (
    "The final score of a course is the weighted mean of three scores: homework counts <<p>>%, "
    "a project counts <<q>>%, and an exam counts <<r>>%. "
)


def check_weights(*weights: sp.Rational) -> None:
    need(sum(weights) == 100 and min(weights) > 0, "the weights do not add up to 100%")


@rule(
    COURSE + "A student has <<a>> for homework, <<b>> for the project and <<c>> for the exam. "
    "What is the final score of the student?"
)
def weighted_mean(p, q, r, a, b, c):
    check_weights(p, q, r)
    return (p * a + q * b + r * c) / 100, a + (q * (b - a) + r * (c - a)) / 100


@rule(
    COURSE + "A student has <<a>> for homework and <<b>> for the project. Which score in the exam "
    "gives this student a final score of <<final>>?"
)
def score_needed(p, q, r, a, b, final):
    check_weights(p, q, r)
    c = sp.Symbol("c")
    by_equation = sp.solve((p * a + q * b + r * c) / 100 - final, c)[0]
    return final + (p * (final - a) + q * (final - b)) / r, by_equation


# ---------- means of samples ----------

SAMPLE_OF = (
    "A population consists of the <<k:whole>> values <<values:list>>. A sample of "
    "<<size:word>> values is drawn from it at random "
)
SAMPLE_VARIANCE = (
    " replacement. What is the variance of the sample mean, that is the variance of its "
    "distribution over all possible samples?"
)
BELOW_NEGATIVE = " (negative if it lies below)?"
TAIL = (
    "A variable has a normal distribution with a mean of <<centre>> and a standard deviation of "
    "<<s:positive>>. A standard normal variable is greater than <<z:positive>> with probability "
    "<<p>>; use this value as exact. "
)


@rule(
    "In an experiment, <<n:whole>> independent observations are made of a variable with a "
    "standard deviation of <<s:positive>>. What is the standard deviation of their mean?"
)
def deviation_of_mean(n, s):
    return s / sqrt(n), sqrt(variance_of_mean(s, n))


@rule(
    "The mean of <<n:whole>> independent observations of a variable has a standard deviation of "
    "<<d:positive>>. What is the standard deviation of a single observation?"
)
def deviation_of_one(n, d):
    return d * sqrt(n), d / sqrt(variance_of_mean(Integer(1), n))


@rule(
    "The mean of <<n:whole>> independent observations of a variable has a standard deviation of "
    "<<d:positive>>. What is the standard deviation of the mean of <<m:whole>> independent "
    "observations of the same variable?"
)
def deviation_of_other_mean(n, d, m):
    ratio = variance_of_mean(Integer(1), m) / variance_of_mean(Integer(1), n)
    return d * sqrt(n) / sqrt(m), d * sqrt(ratio)


@rule(
    "Independent observations are made of a variable with a standard deviation of <<s:positive>>. "
    "The mean of $n$ such observations has a standard deviation of <<d:positive>>. What is $n$?"
)
def size_from_deviation(s, d):
    size = whole((s / d) ** 2, "the number of observations")
    a, b = fraction(s**2), fraction(d**2)
    return size, least(lambda n: a == b * n)


@rule(
    "A sample of <<n:whole>> independent observations is taken from a population with a standard "
    "deviation of <<s:positive>>, and a sample of <<m:whole>> independent observations from "
    "another population with a standard deviation of <<t:positive>>. The two samples are "
    "independent. What is the standard deviation of the difference of the two sample means?"
)
def deviation_of_difference(n, s, m, t):
    return sqrt(s**2 / n + t**2 / m), sqrt(variance_of_mean(s, n) + variance_of_mean(t, m))


def variance_over_samples(k, values, size, *, replace: bool) -> TwoWays:
    need(len(values) == k and len(set(values)) == k, "the number of values does not fit")
    need(replace or size < k, "the sample is as large as the population")
    samples = (
        itertools.product(values, repeat=size) if replace else itertools.combinations(values, size)
    )
    means = [mean(sample) for sample in samples]
    centre = mean(means)
    counted = sum((x - centre) ** 2 for x in means) / len(means)
    correction = 1 if replace else (k - size) / (k - 1)
    return counted, pair_squares(values) / k / size * correction


@rule(SAMPLE_OF + "with" + SAMPLE_VARIANCE)
def samples_with_replacement(k, values, size):
    return variance_over_samples(k, values, size, replace=True)


@rule(SAMPLE_OF + "without" + SAMPLE_VARIANCE)
def samples_without_replacement(k, values, size):
    return variance_over_samples(k, values, size, replace=False)


@rule(
    "A variable has a mean of <<centre>> and a standard deviation of <<s:positive>>. The mean of "
    "<<n:whole>> independent observations of it is <<x>>. What is the standard score of this "
    "sample mean, that is its distance above the expected value of the sample mean, measured in "
    "standard deviations of the sample mean" + BELOW_NEGATIVE
)
def score_of_sample_mean(centre, s, n, x):
    return (x - centre) * sqrt(n) / s, (x - centre) / sqrt(variance_of_mean(s, n))


@rule(
    "The weights of <<n:whole>> parcels, in kilograms, are independent random variables. Each has "
    "a mean of <<centre>> and a standard deviation of <<s:positive>>. The total weight of the "
    "parcels is <<total>> kilograms. What is the standard score of this total, that is its "
    "distance above the expected total, measured in standard deviations of the total"
    + BELOW_NEGATIVE
)
def score_of_total(n, centre, s, total):
    by_mean = (total / n - centre) / sqrt(variance_of_mean(s, n))
    return (total - n * centre) / (s * sqrt(n)), by_mean


@rule(
    "The time that a clerk needs for a customer, in minutes, has a mean of <<centre>> and a "
    "standard deviation of <<d:positive>>. The times for <<n:whole>> customers are independent. "
    "Let $m$ be the expected value and $s$ the standard deviation, in minutes, of the total time "
    "for these <<n:whole>> customers. Give the values of $m$ and $s$ in this order."
)
def total_time(centre, d, n):
    first = [n * centre, sqrt(n) * d]
    return first, [sum([centre] * int(n)), n * sqrt(variance_of_mean(d, n))]


def check_tail(z: sp.Rational, p: sp.Rational) -> None:
    tail = mpmath.erfc(mpmath.mpf(float(z)) / mpmath.sqrt(2)) / 2
    need(abs(tail - float(p)) < 0.001, "the probability does not belong to the value")


@rule(
    TAIL + "Below which number does the mean of <<n:whole>> independent observations fall with "
    "probability <<p>>?"
)
def low_mean(centre, s, z, p, n):
    check_tail(z, p)
    c = sp.Symbol("c")
    by_equation = sp.solve((c - centre) / sqrt(variance_of_mean(s, n)) + z, c)[0]
    return centre - z * s / sqrt(n), by_equation


@rule(
    TAIL + "Above which number does the mean of <<n:whole>> independent observations lie with "
    "probability <<p>>?"
)
def high_mean(centre, s, z, p, n):
    check_tail(z, p)
    c = sp.Symbol("c")
    by_equation = sp.solve((c - centre) / sqrt(variance_of_mean(s, n)) - z, c)[0]
    return centre + z * s / sqrt(n), by_equation


# ---------- sizes of samples ----------

SHARE_MARGIN = r"$z \sqrt{\frac{p (1 - p)}{n}}$"
ESTIMATED_MEAN = (
    "The mean of a population is estimated by the mean of $n$ independent observations. The known "
    r"standard deviation of the population is $\sigma = <<sigma:positive>>$. The margin of error "
    r"is $z \frac{\sigma}{\sqrt{n}}$, with $z = <<z:positive>>$. "
)
ESTIMATED_SHARE = (
    "The share of a population that is in favour of a plan is estimated from a random sample of "
    "$n$ people. The margin of error is " + SHARE_MARGIN + ", with $z = <<z:positive>>$ and "
)
LEAST_N = "What is the least $n$ for which the margin of error is at most <<bound:positive>>?"


def share_variance(z: sp.Rational, p: sp.Rational) -> sp.Rational:
    need(0 < p < 1, "the planning value is not between 0 and 1")
    return z**2 * p * (1 - p)


@rule(ESTIMATED_MEAN + LEAST_N)
def size_for_mean(sigma, z, bound):
    return least_size((z * sigma) ** 2, bound)


@rule(
    ESTIMATED_MEAN + "There are <<k:whole>> observations already. What is the least number of "
    "further observations for which the margin of error of all observations together is at most "
    "<<bound:positive>>?"
)
def further_observations(sigma, z, k, bound):
    first, second = least_size((z * sigma) ** 2, bound)
    need(first > k, "no further observations are needed")
    return first - k, second - k


@rule(ESTIMATED_SHARE + "the planning value $p = <<p>>$. " + LEAST_N)
def size_for_share(z, p, bound):
    return least_size(share_variance(z, p), bound)


@rule(
    ESTIMATED_SHARE + "a planning value $p$. The margin of error is to be at most "
    "<<bound:positive>>. By how much is the least possible $n$ for the planning value $p = <<p>>$ "
    "smaller than the least possible $n$ for $p = <<q>>$?"
)
def size_saved(z, bound, p, q):
    small, large = (least_size(share_variance(z, share), bound) for share in (p, q))
    need(small[0] < large[0], "the first size is not smaller")
    return large[0] - small[0], large[1] - small[1]


@rule(
    "In a first random sample of <<k:whole>> people, <<yes:whole>> are in favour of a plan. The "
    "share of the whole population in favour is to be estimated from this sample and further "
    "people together, $n$ people in all. The margin of error is " + SHARE_MARGIN + ", with "
    "$z = <<z:positive>>$ and with the share in the first sample as the planning value $p$. What "
    "is the least number of further people for which the margin of error is at most "
    "<<bound:positive>>?"
)
def further_people(k, yes, z, bound):
    first, second = least_size(share_variance(z, yes / k), bound)
    need(first > k, "no further people are needed")
    return first - k, second - k


@rule(
    "Independent observations are made of a variable with a standard deviation of <<s:positive>>. "
    "What is the least number of observations for which the standard deviation of their mean is at "
    "most <<bound:positive>>?"
)
def size_for_deviation(s, bound):
    return least_size(s**2, bound)


@rule(
    "The difference of the means of two populations is estimated by the difference of the means "
    "of two independent samples with $n$ independent observations each. The known standard "
    "deviations of the populations are <<s:positive>> and <<t:positive>>. The margin of error is "
    "$z$ times the standard deviation of the difference of the sample means, with "
    "$z = <<z:positive>>$. What is the least $n$, the size of each sample, for which the margin "
    "of error is at most <<bound:positive>>?"
)
def size_for_difference(s, t, z, bound):
    return least_size(z**2 * (s**2 + t**2), bound)


@rule(
    "The <<level>>% confidence interval for the mean of a population " + MEAN_ENDS + ", with "
    r"$z = <<z>>$, where $\bar{x}$ is the sample mean, $\sigma = <<sigma:positive>>$ is the known "
    "standard deviation of the population and $n$ is the number of independent observations. What "
    "is the least $n$ for which the length of the interval, from its lower end to its upper end, "
    "is at most <<bound:positive>>?"
)
def size_for_length(level, z, sigma, bound):
    check_level(level, z)
    return least_size((2 * z * sigma) ** 2, bound)


@rule(
    "A first small sample has the values <<values:list>>. Let $s$ be its sample standard deviation "
    "(the divisor of its variance is the number of values minus 1). In a new study with $n$ "
    r"independent observations, the margin of error for the mean is $z \frac{s}{\sqrt{n}}$, with "
    "$z = <<z:positive>>$ and this value of $s$ from the first sample. " + LEAST_N
)
def size_from_first_sample(values, z, bound):
    divisor = len(values) - 1
    by_formula, _ = least_size(z**2 * squares(values) / divisor, bound)
    _, tried = least_size(z**2 * pair_squares(values) / divisor, bound)
    return by_formula, tried


@rule(
    "In one survey, $n$ people are chosen independently and at random. The mean of a quantity with "
    r"known standard deviation $\sigma = <<sigma:positive>>$ is estimated with the margin of error "
    r"$z \frac{\sigma}{\sqrt{n}}$, and a share with the planning value $p = <<p>>$ is estimated "
    "with the margin of error " + SHARE_MARGIN + "; both times $z = <<z:positive>>$. What is the "
    "least $n$ for which the first margin of error is at most <<first:positive>> and the second "
    "is at most <<second:positive>>?"
)
def size_for_both(sigma, p, z, first, second):
    for_mean = least_size((z * sigma) ** 2, first)
    for_share = least_size(share_variance(z, p), second)
    return max(for_mean[0], for_share[0]), max(for_mean[1], for_share[1])


# ---------- standard scores ----------

SCORE = (
    "The standard score of a value is the number of standard deviations by which it lies above the "
    "mean; it is negative for a value below the mean. "
)
RODS = "The lengths of some rods, in centimetres, have a "
ONE_ROD = "A length of <<x>> centimetres has a standard score of <<z>>. "
TWO_RODS = (
    "Among some rods, a length of <<x>> centimetres has a standard score of <<p>>, and a length of "
    "<<y>> centimetres has a standard score of <<q>>. "
)
PLANT_SIZES = (
    "The heights of some plants, in centimetres, have a mean of <<mh>> and a standard deviation of "
    "<<sh:positive>>; their weights, in grams, have a mean of <<mw>> and a standard deviation of "
    "<<sw:positive>>. One of the plants has a height of <<h>> centimetres"
)
GREATEST = "What is the standard score of the greatest value, calculated with the mean and the "
VALUES = "The $n = <<n:whole>>$ values are <<values:list>>. "


def solve_for(equation: sp.Expr, unknown: sp.Symbol) -> sp.Expr:
    found = sp.solve(equation, unknown)
    need(len(found) == 1, "no single value fits")
    return found[0]


@rule(
    SCORE + RODS + "mean of <<centre>> and a standard deviation of <<s:positive>>. "
    "What is the standard score of a length of <<x>> centimetres?"
)
def score_of_length(centre, s, x):
    z = sp.Symbol("z")
    return (x - centre) / s, solve_for(centre + z * s - x, z)


@rule(
    SCORE + RODS + "mean of <<centre>> and a standard deviation of <<s:positive>>. "
    "Which length, in centimetres, has a standard score of <<z>>?"
)
def length_from_score(centre, s, z):
    x = sp.Symbol("x")
    return centre + z * s, solve_for((x - centre) / s - z, x)


@rule(
    SCORE
    + RODS
    + "standard deviation of <<s:positive>>. "
    + ONE_ROD
    + "What is the mean of the lengths, in centimetres?"
)
def mean_from_score(s, x, z):
    centre = sp.Symbol("centre")
    return x - z * s, solve_for((x - centre) / s - z, centre)


@rule(
    SCORE
    + RODS
    + "mean of <<centre>>. "
    + ONE_ROD
    + "What is the standard deviation of the lengths, in centimetres?"
)
def deviation_from_score(centre, x, z):
    need(z != 0 and (x - centre) / z > 0, "the standard deviation is not positive")
    s = sp.Symbol("s")
    return (x - centre) / z, solve_for(centre + z * s - x, s)


def from_two_scores(x, p, y, q) -> tuple[sp.Rational, sp.Rational, TwoWays]:
    """The mean and the standard deviation behind two values and their standard scores."""
    need(p != q and (y - x) / (q - p) > 0, "the standard deviation is not positive")
    s = (y - x) / (q - p)
    centre, spread = sp.symbols("centre spread")
    found = sp.solve([centre + p * spread - x, centre + q * spread - y], [centre, spread])
    return x - p * s, s, ([x - p * s, s], [found[centre], found[spread]])


@rule(
    SCORE + TWO_RODS + "Let $m$ be the mean and $s$ the standard deviation of the lengths of these "
    "rods, in centimetres. Give the values of $m$ and $s$ in this order."
)
def mean_and_deviation_of_rods(x, p, y, q):
    return from_two_scores(x, p, y, q)[2]


@rule(SCORE + TWO_RODS + "What is the standard score of a length of <<w>> centimetres?")
def score_from_two_scores(x, p, y, q, w):
    _, _, (_, (centre, spread)) = from_two_scores(x, p, y, q)
    return p + (q - p) * (w - x) / (y - x), (w - centre) / spread


@rule(
    SCORE + PLANT_SIZES + " and a weight of <<w>> grams. By how much is the standard score of its "
    "height greater than the standard score of its weight?"
)
def difference_of_scores(mh, sh, mw, sw, h, w):
    first = (h - mh) / sh - (w - mw) / sw
    need(first > 0, "the score of the height is not the greater one")
    return first, ((h - mh) * sw - (w - mw) * sh) / (sh * sw)


@rule(
    SCORE + PLANT_SIZES + ". For which weight of this plant, in grams, is the mean of its two "
    "standard scores equal to <<target>>?"
)
def weight_for_mean_score(mh, sh, mw, sw, h, target):
    w = sp.Symbol("w")
    by_equation = solve_for(((h - mh) / sh + (w - mw) / sw) / 2 - target, w)
    return mw + sw * (2 * target - (h - mh) / sh), by_equation


@rule(
    "The readings of an instrument have a mean of <<centre>> and a standard deviation of "
    "<<s:positive>>. They are changed to a new scale with a rule of the form $y = a x + b$ with "
    "$a > 0$, so that the new readings have a mean of <<new_centre>> and a standard deviation of "
    "<<new_s:positive>>. What is the new reading for the old reading <<x>>?"
)
def new_reading(centre, s, new_centre, new_s, x):
    # Second way: the readings centre - s and centre + s are carried over, which gives a and b.
    a, b = sp.symbols("a b")
    found = sp.solve(
        [
            a * (centre - s) + b - (new_centre - new_s),
            a * (centre + s) + b - (new_centre + new_s),
        ],
        [a, b],
    )
    return new_centre + new_s * (x - centre) / s, found[a] * x + found[b]


def score_of_greatest(n, values, divisor) -> TwoWays:
    need(len(values) == n and len(set(values)) > 1, "the number of values does not fit")
    top = max(values)
    first = (top - mean(values)) / sqrt(squares(values) / divisor)
    return first, sum(top - x for x in values) / n / sqrt(pair_squares(values) / divisor)


@rule(
    SCORE + VALUES + GREATEST + "sample standard deviation (the divisor of its variance is the "
    "number of values minus 1) of these values?"
)
def greatest_by_sample(n, values):
    return score_of_greatest(n, values, n - 1)


@rule(
    SCORE + VALUES + GREATEST + "population standard deviation (the divisor of its variance is "
    "the number of values) of these values?"
)
def greatest_by_population(n, values):
    return score_of_greatest(n, values, n)


# ---------- test statistics ----------

NULL_MEAN = r"The null hypothesis is that a population has mean $\mu_0 = <<centre>>$. "
SIGMA = r"The population has known standard deviation $\sigma = <<sigma:positive>>$"
Z_MEAN = r"$z = \frac{\bar{x} - \mu_0}{\sigma / \sqrt{n}}$"
T_MEAN = r"$t = \frac{\bar{x} - \mu_0}{s / \sqrt{n}}$"
T_PAIRS = r"$t = \frac{\bar{d}}{s / \sqrt{n}}$"
STATISTIC = "What is the value of the test statistic "
REJECTED = "The null hypothesis is rejected exactly when the test statistic "
SAMPLE_DEVIATION = (
    "sample standard deviation (the divisor of its variance is the number of values minus 1)"
)
TRAINING = "For $n = <<n:whole>>$ people a value is measured before and after a training course. "
NULL_SHARE = (
    "The null hypothesis is that a share of $p_0 = <<p>>$ of a population has a certain property. "
    "In a random sample of $n = <<n:whole>>$ people, "
)
Z_SHARE = r"$z = \frac{\hat{p} - p_0}{\sqrt{p_0 (1 - p_0) / n}}$"


def t_statistic(values: Sequence[sp.Expr], n: sp.Integer, centre: sp.Expr) -> TwoWays:
    need(len(values) == n and n >= 2, "the number of values does not fit")
    about_mean = squares(values)
    need(about_mean > 0, "the values have no spread")
    first = (mean(values) - centre) / (sqrt(about_mean / (n - 1)) / sqrt(n))
    # Second way: t^2 compares the sums of squares about the given and about the actual mean.
    about_centre = sum((x - centre) ** 2 for x in values)
    ratio = (about_centre - pair_squares(values)) / pair_squares(values)
    return first, sp.sign(sum(values) - n * centre) * sqrt((n - 1) * ratio)


@rule(
    NULL_MEAN + SIGMA + r". A sample of $n = <<n:whole>>$ independent observations has mean "
    r"$\bar{x} = <<x>>$. " + STATISTIC + Z_MEAN + "?"
)
def z_of_mean(centre, sigma, n, x):
    by_total = (n * x - n * centre) / (n * sqrt(variance_of_mean(sigma, n)))
    return (x - centre) * sqrt(n) / sigma, by_total


@rule(
    TRAINING + r"The differences, after minus before, are <<values:list>>. Let $\bar{d}$ be the "
    "mean of the differences and $s$ their " + SAMPLE_DEVIATION + ". " + STATISTIC + T_PAIRS + "?"
)
def t_of_differences(n, values):
    return t_statistic(values, n, Integer(0))


@rule(
    TRAINING + "The values before are <<before:list>>, and the values after, for the same people "
    "in the same order, are <<after:list>>. For each person let $d$ be the value after minus the "
    r"value before. Let $\bar{d}$ be the mean of these differences and $s$ their "
    + SAMPLE_DEVIATION
    + ". "
    + STATISTIC
    + T_PAIRS
    + "?"
)
def t_of_pairs(n, before, after):
    need(len(before) == len(after) == n, "the number of values does not fit")
    differences = [b - a for a, b in zip(before, after, strict=True)]
    return t_statistic(differences, n, Integer(0))


@rule(
    NULL_MEAN + "A sample of $n = <<n:whole>>$ independent observations has the values "
    r"<<values:list>>. Let $\bar{x}$ be its mean and $s$ its "
    + SAMPLE_DEVIATION
    + ". "
    + STATISTIC
    + T_MEAN
    + "?"
)
def t_of_values(centre, n, values):
    return t_statistic(values, n, centre)


@rule(
    NULL_MEAN + r"A sample of $n = <<n:whole>>$ independent observations has mean "
    r"$\bar{x} = <<x>>$ and sample standard deviation $s = <<s:positive>>$; the divisor of the "
    "sample variance is the number of values minus 1. " + STATISTIC + T_MEAN + "?"
)
def t_of_summary(centre, n, x, s):
    sample = build(n, x, (n - 1) * s**2)
    return (x - centre) * sqrt(n) / s, t_statistic(sample, n, centre)[0]


@rule(
    "Two independent samples are taken from two populations with equal variances. The first "
    "sample has the $m = <<m:whole>>$ values <<first:list>>; the second has the $n = <<n:whole>>$ "
    r"values <<second:list>>. Let $\bar{x}$ and $\bar{y}$ be their means. The pooled variance "
    "$s_p^2$ is the sum of the squared deviations of all values, each from the mean of its own "
    "sample, divided by $m + n - 2$. "
    + STATISTIC
    + r"$t = \frac{\bar{x} - \bar{y}}{\sqrt{s_p^2 (1 / m + 1 / n)}}$?"
)
def pooled_t(m, first, n, second):
    need(len(first) == m and len(second) == n, "the number of values does not fit")
    pooled = (squares(first) + squares(second)) / (m + n - 2)
    need(pooled > 0, "the values have no spread")
    difference = mean(first) - mean(second)
    # Second way: t^2 is the F statistic of the two samples.
    groups = [first, second]
    by_f = sp.sign(difference) * sqrt(f_statistic(groups, sums_without_means(groups)))
    return difference / sqrt(pooled * (1 / m + 1 / n)), by_f


@rule(
    NULL_MEAN + SIGMA + r", and the sample has $n = <<n:whole>>$ independent observations with "
    r"mean $\bar{x}$. " + REJECTED + Z_MEAN + r" is at <<side=least|most>> <<c>>. What is the "
    r"<<end=least|greatest>> sample mean $\bar{x}$ for which it is rejected?"
)
def border_of_rejection(centre, sigma, n, side, c, end):
    need((side == "least") == (end == "least"), "there is no such sample mean")
    need((c > 0) == (side == "least") and c != 0, "the bound has the wrong sign")
    x = sp.Symbol("x")
    by_equation = solve_for((x - centre) / sqrt(variance_of_mean(sigma, n)) - c, x)
    return centre + c * sigma / sqrt(n), by_equation


@rule(
    NULL_MEAN + SIGMA + ". " + REJECTED + Z_MEAN + r" of $n$ independent observations with mean "
    r"$\bar{x}$ is at least <<c:positive>>. What is the least $n$ for which a sample mean of "
    r"$\bar{x} = <<x>>$ leads to rejection?"
)
def size_for_rejection(centre, sigma, c, x):
    need(x > centre, "this sample mean never leads to rejection")
    return least_size((c * sigma) ** 2, x - centre)


@rule(
    NULL_SHARE
    + r"<<yes:whole>> have it; $\hat{p}$ is their share in the sample. "
    + STATISTIC
    + Z_SHARE
    + "?"
)
def z_of_share(p, n, yes):
    need(0 < p < 1 and yes <= n, "a share that cannot occur")
    by_count = (yes - n * p) / sqrt(binomial_variance(n, p))
    return (yes / n - p) / sqrt(p * (1 - p) / n), by_count


@rule(
    NULL_SHARE + r"$\hat{p}$ is the share of those who have it. " + REJECTED + Z_SHARE + " is at "
    "least <<c:positive>>. What is the least number of people with the property in the sample for "
    "which it is rejected?"
)
def people_for_rejection(p, n, c):
    need(0 < p < 1, "a share that cannot occur")
    variance = n * p * (1 - p)
    tried = [h for h in range(int(n) + 1) if h > n * p and (h - n * p) ** 2 >= c**2 * variance]
    need(tried, "the null hypothesis is never rejected")
    return sp.ceiling(n * p + c * sqrt(variance)), Integer(tried[0])


@rule(
    "Two independent samples are taken. The first has $m = <<m:whole>>$ independent observations "
    r"and mean $\bar{x} = <<x>>$, from a population with known standard deviation "
    r"$\sigma_1 = <<s:positive>>$. The second has $n = <<n:whole>>$ independent observations and "
    r"mean $\bar{y} = <<y>>$, from a population with known standard deviation "
    r"$\sigma_2 = <<t:positive>>$. "
    + STATISTIC
    + r"$z = \frac{\bar{x} - \bar{y}}{\sqrt{\sigma_1^2 / m + \sigma_2^2 / n}}$?"
)
def z_of_two_means(m, x, s, n, y, t):
    counted = variance_of_mean(s, m) + variance_of_mean(t, n)
    return (x - y) / sqrt(s**2 / m + t**2 / n), (x - y) / sqrt(counted)


@rule(
    "In a random sample of $m = <<m:whole>>$ people from one city, <<g:whole>> are in favour of a "
    "plan; in an independent random sample of $n = <<n:whole>>$ people from another city, "
    r"<<h:whole>> are in favour. Let $\hat{p}_1$ and $\hat{p}_2$ be the shares in the two samples, "
    r"and $\hat{p}$ the share in both samples together. "
    + STATISTIC
    + r"$z = \frac{\hat{p}_1 - \hat{p}_2}{\sqrt{\hat{p} (1 - \hat{p}) (1 / m + 1 / n)}}$?"
)
def z_of_two_shares(m, g, n, h):
    need(g <= m and h <= n and g + h < m + n, "a share that cannot occur")
    both, difference = (g + h) / (m + n), g / m - h / n
    # Second way: z^2 is the chi-square statistic of the table of the two samples.
    chi = chi_table([[g, m - g], [h, n - h]])[0]
    return difference / sqrt(both * (1 - both) * (1 / m + 1 / n)), sp.sign(difference) * sqrt(chi)


# ---------- variance and standard deviation ----------

BY_N = "(its divisor is the number of values)"
BY_N_MINUS_1 = "(its divisor is the number of values minus 1)"
DEVIATION_BY_N = "(the divisor of its variance is the number of values)"
TWO_SUMS = (
    "For $n = <<n:whole>>$ values, the sum of the values is <<total>> and the sum of their squares "
    "is <<total_squares>>. "
)
NEW_VALUES = "Each value $x$ is replaced by the new value $<<new:of_x>>$. "


def spread(n, values, divisor, *, root: bool) -> TwoWays:
    need(len(values) == n and n >= 2, "the number of values does not fit")
    first, second = squares(values) / divisor, pair_squares(values) / divisor
    return (sqrt(first), sqrt(second)) if root else (first, second)


@rule(VALUES + "What is their sample variance " + BY_N_MINUS_1 + "?")
def sample_variance(n, values):
    return spread(n, values, n - 1, root=False)


@rule(VALUES + "What is their population variance " + BY_N + "?")
def population_variance(n, values):
    return spread(n, values, n, root=False)


@rule(VALUES + "What is their " + SAMPLE_DEVIATION + "?")
def sample_deviation(n, values):
    return spread(n, values, n - 1, root=True)


@rule(VALUES + "What is their population standard deviation " + DEVIATION_BY_N + "?")
def population_deviation(n, values):
    return spread(n, values, n, root=True)


@rule(
    "In a population of <<n:whole>> values, <<counts:occurrences>>. What is the population "
    "variance " + BY_N + " of the values?"
)
def variance_of_counts(n, counts):
    need(sum(times for _, times in counts) == n, "the numbers do not add up")
    first = sum(t * v**2 for v, t in counts) / n - (sum(t * v for v, t in counts) / n) ** 2
    return first, squares(written_out(counts)) / n


def variance_from_sums(n, total, total_squares, divisor) -> TwoWays:
    about = total_squares - total**2 / n
    sample = build(n, total / n, about)
    need(same(sum(x**2 for x in sample), total_squares), "the sums do not come back")
    return about / divisor, pair_squares(sample) / divisor


@rule(TWO_SUMS + "What is the sample variance " + BY_N_MINUS_1 + " of the values?")
def sample_variance_from_sums(n, total, total_squares):
    return variance_from_sums(n, total, total_squares, n - 1)


@rule(TWO_SUMS + "What is the population variance " + BY_N + " of the values?")
def population_variance_from_sums(n, total, total_squares):
    return variance_from_sums(n, total, total_squares, n)


@rule(
    "The sample variance " + BY_N_MINUS_1 + " of $n = <<n:whole>>$ values is <<v>>. What is the "
    "population variance " + BY_N + " of the same values?"
)
def sample_to_population(n, v):
    return v * (n - 1) / n, squares(build(n, Integer(0), v * (n - 1))) / n


@rule(
    "The population variance " + BY_N + " of $n = <<n:whole>>$ values is <<v>>. What is the sample "
    "variance " + BY_N_MINUS_1 + " of the same values?"
)
def population_to_sample(n, v):
    need(n >= 2, "too few values")
    return v * n / (n - 1), squares(build(n, Integer(0), v * n)) / (n - 1)


@rule(
    "One group of <<n:whole>> values has a mean of <<x>> and a standard deviation of <<s>>. "
    "Another group of <<m:whole>> values has a mean of <<y>> and a standard deviation of <<t>>. "
    "Both standard deviations are population standard deviations (the divisor of the variance is "
    "the number of values in the group). The two groups are put together into one population of "
    "<<k:whole>> values. What is the population variance " + BY_N + " of this population?"
)
def variance_of_both_groups(n, x, s, m, y, t, k):
    need(n + m == k and s >= 0 and t >= 0, "the numbers do not fit")
    first = (n * s**2 + m * t**2) / k + n * m * (x - y) ** 2 / k**2
    return first, squares(build(n, x, n * s**2) + build(m, y, m * t**2)) / k


@rule(
    "The values $x$ of a population have a standard deviation of <<s:positive>>. "
    + NEW_VALUES
    + "What is the variance of the new values?"
)
def variance_after_change(s, new):
    changed = [new[0] + new[1] * x for x in (5 - s, 5 + s)]
    return new[1] ** 2 * s**2, squares(changed) / 2


@rule(
    "The values $x$ of a population have a variance of <<v:positive>>. "
    + NEW_VALUES
    + "What is the standard deviation of the new values?"
)
def deviation_after_change(v, new):
    changed = [new[0] + new[1] * x for x in (5 - sqrt(v), 5 + sqrt(v))]
    return abs(new[1]) * sqrt(v), sqrt(squares(changed) / 2)


@rule(
    "A population of <<n:whole>> values has a mean of <<centre>> and a population variance "
    + BY_N
    + " of <<v>>. One more value, <<x>>, is added, so that there are <<k:whole>> values. What is "
    "the population variance " + BY_N + " of the new population?"
)
def variance_with_one_more(n, centre, v, x, k):
    need(k == n + 1, "the number of values does not fit")
    first = (n * (v + centre**2) + x**2) / k - ((n * centre + x) / k) ** 2
    return first, squares([*build(n, centre, n * v), x]) / k


@rule(
    "For a population of <<n:whole>> values, the mean was calculated as <<centre>> and the "
    "population variance " + BY_N + " as <<v>>. Later it was found that one value had been entered "
    "as <<wrong>>, but its correct value is <<right>>. All other values were correct. What is the "
    "correct population variance " + BY_N + "?"
)
def corrected_variance(n, centre, v, wrong, right):
    need(n >= 3, "too few values")
    others, other_squares = n * centre - wrong, n * (v + centre**2) - wrong**2
    rest = build(n - 1, others / (n - 1), other_squares - others**2 / (n - 1))
    need(mean([*rest, wrong]) == centre, "the wrong mean does not come back")
    need(same(squares([*rest, wrong]) / n, v), "the wrong variance does not come back")
    first = (other_squares + right**2) / n - ((others + right) / n) ** 2
    return first, squares([*rest, right]) / n


@rule(
    "A sample has the $n = <<n:whole>>$ values <<f>>, <<g>>, <<h>>, $a$ and $b$, where $a < b$. "
    "Its mean is <<centre>>, and its sample variance "
    + BY_N_MINUS_1
    + " is <<v>>. "
    + ORDER_AB
    + "."
)
def two_missing_values(n, f, g, h, centre, v):
    known = [f, g, h]
    need(n == len(known) + 2, "the number of values does not fit")
    total = n * centre - sum(known)
    total_squares = (n - 1) * v + n * centre**2 - sum(x**2 for x in known)
    gap = 2 * total_squares - total**2
    need(gap > 0, "no two different values fit")
    a, b = (total - sqrt(gap)) / 2, (total + sqrt(gap)) / 2
    need(same(squares([*known, a, b]) / (n - 1), v), "the variance does not come back")
    t = sp.Symbol("t")
    roots = sp.solve(t**2 - total * t + (total**2 - total_squares) / 2, t)
    return [a, b], sorted(roots, key=lambda root: sp.N(root, 30))
