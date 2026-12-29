"""Probability: counting, events, conditions, random variables and their distributions."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from fractions import Fraction
from functools import lru_cache
from itertools import combinations, permutations, product
from typing import Any, NamedTuple

import sympy as sp
from mpmath import mp

from ...prng import Rng
from ..base import Draft, Retry, displayed_equals, rational, statistics_template
from ..base import x as X
from ..geometry.tools import drawn, joined
from ..units.tools import mpf
from .tools import (
    Table,
    between,
    combined,
    copies,
    decimal,
    endless,
    equal,
    evenly,
    given,
    holds,
    integral,
    listed,
    moments,
    nearly,
    number,
    patterns,
    percent,
    probability,
    several,
    share,
    times,
    to_far,
    total,
    trials,
    two_valued,
    value_at,
    word,
)

SUBJECT = "probability"
_COLOURS = ("red", "blue", "green")
_HALF = Fraction(1, 2)


def _shows(low: int, high: int) -> str:
    """Return the numbers of a die from one to another, in words such as 4, 5 or 6."""
    *first, last = [str(number_) for number_ in range(low, high + 1)]
    return f"{', '.join(first)} or {last}" if first else last


def _parts(rng: Rng, low: int, high: int, step: int = 1) -> Fraction:
    """Draw a probability in hundredths."""
    return Fraction(rng.randint(low, high) * step, 100)


def _uneven(rng: Rng, count: int, size: int = 20) -> list[Fraction]:
    """Draw probabilities above zero that add up to 1, in parts of one over a size."""
    cuts = sorted(rng.sample(range(1, size), count - 1))
    return [Fraction(b - a, size) for a, b in zip([0, *cuts], [*cuts, size], strict=True)]


# --------------------------------------------------------------------------
# Arrangements and selections
# --------------------------------------------------------------------------

_LETTERS = (
    "BANANA", "PEPPER", "COFFEE", "LETTER", "BALLOON", "SUCCESS", "TOMORROW", "ADDRESS",
    "COMMITTEE", "CABBAGE", "GIGGLE", "POTATO", "PAPAYA", "SEVEN", "TOMATO", "ALPACA",
    "BUBBLE", "CANADA", "MEMBER", "DEEDED", "ENGINEER", "GOGGLES", "KAYAK", "MAMMAL",
    "NINETEEN", "PARALLEL", "SEASONS", "TATTOO", "UNUSUAL", "VOODOO", "BOBBIN", "MINIMUM",
)  # fmt: skip

#: Words in which one letter stands exactly twice, and that letter.
_DOUBLES = (
    ("BALLOON", "L"), ("BALLOON", "O"), ("LETTER", "T"), ("LETTER", "E"), ("COFFEE", "F"),
    ("COFFEE", "E"), ("CABBAGE", "A"), ("CABBAGE", "B"), ("POTATO", "T"), ("POTATO", "O"),
    ("TOMATO", "T"), ("TOMATO", "O"), ("ADDRESS", "D"), ("ADDRESS", "S"), ("SUCCESS", "C"),
    ("PEPPER", "E"), ("KAYAK", "K"), ("KAYAK", "A"), ("SEVEN", "E"), ("GRAMMAR", "M"),
    ("GRAMMAR", "R"), ("GRAMMAR", "A"), ("TERRACE", "R"), ("TERRACE", "E"),
    ("COLLEGE", "L"), ("COLLEGE", "E"), ("PUZZLE", "Z"), ("RABBIT", "B"),
)  # fmt: skip


@lru_cache(maxsize=4096)
def _orders(counts: tuple[int, ...], last: int = -1, apart: int = -1) -> int:
    """Count the orders of letters by their first letter; the letter ``apart`` never twice."""
    if not any(counts):
        return 1
    found = 0
    for k, count in enumerate(counts):
        if count and not (k == last == apart):
            rest = (*counts[:k], count - 1, *counts[k + 1 :])
            found += _orders(rest, k, apart)
    return found


def _of_letters(letters: str) -> int:
    found = math.factorial(len(letters))
    for count in Counter(letters).values():
        found //= math.factorial(count)
    return found


def _on_a_shelf(rng: Rng) -> Draft:
    """Given n different books; asked: the orders of k of them: n!/(n - k)!."""
    n = rng.randint(5, 9)
    k = rng.randint(3, 5 if n < 9 else 4)
    if k > n - 2:
        raise Retry
    answer = math.perm(n, k)

    def verify() -> str:
        equal(answer, sum(1 for _ in permutations(range(n), k)))
        return "the product of the numbers of choices against a list of all the rows"

    prompt = (
        f"From {n} different books, {k} are chosen and placed in a row on a shelf. Two rows are "
        "different if they hold different books or the same books in a different order. How many "
        "different rows are possible?"
    )
    return number(prompt, answer, verify)


def _one_committee(rng: Rng) -> Draft:
    """Given n people; asked: the committees of k of them: C(n, k)."""
    n, k = rng.randint(7, 16), rng.randint(3, 5)
    answer = math.comb(n, k)

    def verify() -> str:
        equal(answer, sum(1 for _ in combinations(range(n), k)))
        return "the binomial coefficient against a list of all the committees"

    prompt = (
        f"A committee of {k} people is chosen from {n} people. All members of the committee have "
        "the same role. How many different committees are possible?"
    )
    return number(prompt, answer, verify)


def _letters_of_a_word(rng: Rng) -> Draft:
    """Given a word with repeated letters; asked: the orders of its letters: n!/(a! b! ...)."""
    letters = rng.choice(_LETTERS)
    answer = _of_letters(letters)

    def verify() -> str:
        equal(answer, _orders(tuple(sorted(Counter(letters).values()))))
        return "the quotient of factorials against a count by the first letter, again and again"

    prompt = (
        f"All the letters of {letters} are written in a row, in any order. Equal letters cannot be "
        "told apart, and a row does not have to make a word. How many different rows are possible?"
    )
    return number(prompt, answer, verify)


def _codes(rng: Rng) -> Draft:
    """Given a code of letters and digits; asked: the number of codes: a product of choices."""
    m, letters, digits = rng.randint(3, 6), rng.randint(1, 3), rng.randint(2, 3)
    again = digits == 2 or rng.chance(1, 2)
    if m**letters * 10**digits > 30_000:
        raise Retry
    answer = m**letters * (10**digits if again else math.perm(10, digits))

    def verify() -> str:
        numbers = [
            1
            for code in product(range(m), repeat=letters)
            for number_ in product(range(10), repeat=digits)
            if again or len(set(number_)) == digits
        ]
        equal(answer, len(numbers))
        return "the product of the numbers of choices against a list of all the codes"

    named = ", ".join("ABCDEF"[: m - 1]) + f" and {'ABCDEF'[m - 1]}"
    rule = "The same digit may be used again." if again else "The digits must all be different."
    some = "1 letter" if letters == 1 else f"{letters} letters"
    each = "The letter" if letters == 1 else "Each letter"
    repeated = "" if letters == 1 else " The same letter may be used again."
    prompt = (
        f"A code consists of {some} followed by {digits} digits. {each} is one of {named}, and "
        f"each digit is one of the ten digits from 0 to 9.{repeated} {rule} How many different "
        "codes are possible?"
    )
    return number(prompt, answer, verify)


def _two_groups(rng: Rng) -> tuple[int, int, int, int]:
    first, second, k = rng.randint(4, 8), rng.randint(4, 9), rng.randint(3, 5)
    if math.comb(first + second, k) > 7000:
        raise Retry
    return first, second, k, rng.randint(1, k - 1)


def _mixed_committee(rng: Rng) -> Draft:
    """Given two groups; asked: committees with exactly j of the first: C(a, j) C(b, k - j)."""
    first, second, k, j = _two_groups(rng)
    answer = math.comb(first, j) * math.comb(second, k - j)

    def verify() -> str:
        people = [1] * first + [0] * second
        equal(answer, sum(1 for chosen in combinations(people, k) if sum(chosen) == j))
        return "the product of two binomial coefficients against a list of all the committees"

    prompt = (
        f"A committee of {k} people is chosen from {first} teachers and {second} students. All "
        "members of the committee have the same role. How many different committees have exactly "
        f"{j} {'teacher' if j == 1 else 'teachers'}?"
    )
    return number(prompt, answer, verify)


def _committee_at_least(rng: Rng) -> Draft:
    """Given two groups; asked: committees with at least j of the first: a sum of products."""
    first, second, k, j = _two_groups(rng)
    answer = sum(math.comb(first, i) * math.comb(second, k - i) for i in range(j, k + 1))

    def verify() -> str:
        people = [1] * first + [0] * second
        equal(answer, sum(1 for chosen in combinations(people, k) if sum(chosen) >= j))
        return "a sum of products of binomial coefficients against a list of all the committees"

    prompt = (
        f"A committee of {k} people is chosen from {first} teachers and {second} students. All "
        "members of the committee have the same role. How many different committees have at least "
        f"{j} {'teacher' if j == 1 else 'teachers'}?"
    )
    return number(prompt, answer, verify)


def _together(rng: Rng) -> Draft:
    """Given a line of n people; asked: orders with 2 or 3 side by side: k! (n - k + 1)!."""
    n, k = rng.randint(5, 9), rng.randint(2, 3)
    answer = math.factorial(k) * math.factorial(n - k + 1)

    def verify() -> str:
        places = sum(1 for p in permutations(range(n), k) if max(p) - min(p) == k - 1)
        equal(answer, places * math.factorial(n - k))
        return "one block of people against a list of the places that they can take"

    who = "Anna and Ben" if k == 2 else "Anna, Ben and Clara"
    where = "next to each other" if k == 2 else "in three neighbouring places"
    prompt = (
        f"{who.replace(' and', ',')} and {word(n - k)} other people stand in a line from left to "
        f"right. In how many different orders can the people stand if {who} must stand {where}, in "
        "any order among themselves?"
    )
    return number(prompt, answer, verify)


def _apart(rng: Rng) -> Draft:
    """Given a line of n people; asked: orders with two not side by side: n! - 2 (n - 1)!."""
    n = rng.randint(4, 9)
    others = rng.chance(1, 2)
    left = n - 2
    if others:
        # Three people, no two of them side by side.
        left = n - 3
        if left < 2:
            raise Retry
        answer = math.factorial(left) * math.perm(left + 1, 3)
    else:
        answer = math.factorial(n) - 2 * math.factorial(n - 1)

    def verify() -> str:
        places = sum(
            1
            for p in permutations(range(n), n - left)
            if all(abs(a - b) > 1 for a, b in combinations(p, 2))
        )
        equal(answer, places * math.factorial(left))
        way = "the places between the others" if others else "all orders less those side by side"
        return f"{way} against a list of the places that they can take"

    who = "Anna, Ben and Clara" if others else "Anna and Ben"
    rule = (
        f"no two of {who} may stand next to each other"
        if others
        else f"{who} must not stand next to each other"
    )
    prompt = (
        f"{who.replace(' and', ',')} and {word(left)} other people stand in a line from left to "
        f"right. In how many different orders can the people stand if {rule}?"
    )
    return number(prompt, answer, verify)


def _paths(right: int, up: int, closed: tuple[int, int] | None = None) -> int:
    """Count the shortest paths on a grid, point by point, never through a closed point."""
    ways = {(0, 0): 1}
    for i in range(right + 1):
        for j in range(up + 1):
            if (i, j) == closed:
                ways[i, j] = 0
            elif i or j:
                ways[i, j] = ways.get((i - 1, j), 0) + ways.get((i, j - 1), 0)
    return ways[right, up]


def _path_text(right: int, up: int) -> str:
    return (
        f"A path goes from the point $(0, 0)$ to the point $({right}, {up})$. Each step of the "
        "path goes 1 to the right or 1 up."
    )


def _grid_paths(rng: Rng) -> Draft:
    """Given two corners of a grid; asked: the shortest paths: C(a + b, a)."""
    right, up = rng.randint(3, 9), rng.randint(3, 8)
    answer = math.comb(right + up, up)

    def verify() -> str:
        equal(answer, _paths(right, up))
        return "the binomial coefficient against a count of the ways to each point of the grid"

    return number(f"{_path_text(right, up)} How many such paths are there?", answer, verify)


def _paths_and_a_point(rng: Rng) -> Draft:
    """Given a grid and a point; asked: paths through it, or around it: products of C(a + b, a)."""
    right, up = rng.randint(4, 9), rng.randint(4, 8)
    c, d = rng.randint(1, right - 1), rng.randint(1, up - 1)
    through = math.comb(c + d, d) * math.comb(right + up - c - d, up - d)
    around = rng.chance(1, 2)
    answer = math.comb(right + up, up) - through if around else through

    def verify() -> str:
        missed = _paths(right, up, (c, d))
        equal(answer, missed if around else _paths(right, up) - missed)
        return "products of binomial coefficients against a count point by point with a closed one"

    asked = "do not pass" if around else "pass"
    prompt = f"{_path_text(right, up)} How many such paths {asked} through the point $({c}, {d})$?"
    return number(prompt, answer, verify)


def _equal_letters_apart(rng: Rng) -> Draft:
    """Given a word with a letter twice; asked: orders with these two apart: all less together."""
    letters, twice = rng.choice(_DOUBLES)
    answer = _of_letters(letters) - _of_letters(letters.replace(twice, "", 1))

    def verify() -> str:
        found = Counter(letters)
        names = sorted(found)
        equal(answer, _orders(tuple(found[name] for name in names), -1, names.index(twice)))
        return "all rows less those with the two side by side against a count letter by letter"

    prompt = (
        f"All the letters of {letters} are written in a row, in any order. Equal letters cannot be "
        "told apart, and a row does not have to make a word. In how many different rows are the "
        f"two letters {twice} not next to each other?"
    )
    return number(prompt, answer, verify)


def _fillings(balls: int, limits: Sequence[tuple[int, int]]) -> int:
    """Count the ways to put equal balls into boxes with a least and a greatest number each."""
    ways = [1] + [0] * balls
    for low, high in limits:
        ways = [
            sum(ways[rest] for rest in range(all_ + 1) if low <= all_ - rest <= high)
            for all_ in range(balls + 1)
        ]
    return ways[balls]


def _balls_in_boxes(rng: Rng) -> Draft:
    """Given n equal balls, k boxes with at least m each; asked: ways: C(n - km + k - 1, k - 1)."""
    k, m, n = rng.randint(3, 5), rng.randint(1, 2), rng.randint(8, 18)
    if n - k * m < 3:
        raise Retry
    answer = math.comb(n - k * m + k - 1, k - 1)

    def verify() -> str:
        equal(answer, _fillings(n, [(m, n)] * k))
        return "the binomial coefficient of stars and bars against a count box by box"

    prompt = (
        f"{word(n).capitalize()} balls that cannot be told apart are put into {k} boxes that are "
        f"numbered from 1 to {k}. Each box must get at least {m} {'ball' if m == 1 else 'balls'}. "
        "In how many different ways can this be done?"
    )
    return number(prompt, answer, verify)


def _boxes_with_a_limit(rng: Rng) -> Draft:
    """Given n equal balls, k boxes with at most m each; asked: ways, by inclusion-exclusion."""
    k, m, n = rng.randint(3, 4), rng.randint(3, 7), rng.randint(6, 18)
    if n <= m or n > k * m - 3:
        raise Retry
    answer = sum(
        (-1) ** i * math.comb(k, i) * math.comb(n - i * (m + 1) + k - 1, k - 1)
        for i in range(k + 1)
        if n >= i * (m + 1)
    )

    def verify() -> str:
        equal(answer, _fillings(n, [(0, m)] * k))
        return "inclusion and exclusion of overfull boxes against a count box by box"

    prompt = (
        f"{word(n).capitalize()} balls that cannot be told apart are put into {k} boxes that are "
        f"numbered from 1 to {k}. A box may stay empty, but no box may hold more than {m} balls. "
        "In how many different ways can this be done?"
    )
    return number(prompt, answer, verify)


def _not_both(rng: Rng) -> Draft:
    """Given a pair that refuses to serve together; asked: committees: C(n, k) - C(n - 2, k - 2)."""
    n, k = rng.randint(8, 15), rng.randint(3, 5)
    only_together = rng.chance(1, 2)
    if only_together:
        answer = math.comb(n - 2, k) + math.comb(n - 2, k - 2)
    else:
        answer = math.comb(n, k) - math.comb(n - 2, k - 2)

    def verify() -> str:
        wanted = (0, 2) if only_together else (0, 1)
        chosen = combinations(range(n), k)
        equal(answer, sum(1 for one in chosen if (0 in one) + (1 in one) in wanted))
        return "binomial coefficients for the two cases against a list of all the committees"

    rule = (
        "Anna and Ben are either both on the committee or both not on it"
        if only_together
        else "Anna and Ben are not both on the committee"
    )
    prompt = (
        f"A committee of {k} people is chosen from {n} people, among them Anna and Ben. All "
        "members of the committee have the same role. In how many different committees is it true "
        f"that {rule}?"
    )
    return number(prompt, answer, verify)


def _whole_numbers(rng: Rng) -> Draft:
    """Given digits, each used once at most; asked: the even numbers, or the multiples of 5."""
    top, k = rng.randint(4, 9), rng.randint(3, 4)
    even = rng.chance(2, 3)
    if not even and top < 5:
        raise Retry
    # The last digit first: with 0 at the end the first digit is free among the others.
    last = [digit for digit in range(1, top + 1) if digit % (2 if even else 5) == 0]
    answer = math.perm(top, k - 1) + len(last) * (top - 1) * math.perm(top - 1, k - 2)

    def verify() -> str:
        found = 0
        for value in range(10 ** (k - 1), 10**k):
            if value % (2 if even else 5) == 0:
                digits = str(value)
                found += len(set(digits)) == k and max(digits) <= str(top)
        equal(answer, found)
        return "a product of choices for the last digit first against a search of all the numbers"

    kind = "even" if even else "divisible by 5"
    prompt = (
        f"A whole number with {k} digits is written with digits from 0 to {top}. The first digit "
        "is not 0, and no digit is used twice in the number. How many such whole numbers are "
        f"{kind}?"
    )
    return number(prompt, answer, verify)


@statistics_template(SUBJECT, "counting_arrangements")
def counting_arrangements(rng: Rng, level: int) -> Draft:
    """Numbers of ways to arrange, to choose, to fill boxes and to walk on a grid."""
    return drawn(
        rng,
        {
            1: (_on_a_shelf, _one_committee, _letters_of_a_word, _codes),
            2: (_mixed_committee, _committee_at_least, _together, _apart, _grid_paths),
            3: (
                _paths_and_a_point,
                _equal_letters_apart,
                _balls_in_boxes,
                _boxes_with_a_limit,
                _not_both,
                _whole_numbers,
            ),
        }[level],
    )


# --------------------------------------------------------------------------
# Draws without replacement
# --------------------------------------------------------------------------


def _urn(counts: Sequence[int], name: str = "An urn") -> str:
    balls = [
        f"{n} {colour} {'ball' if n == 1 else 'balls'}"
        for n, colour in zip(counts, _COLOURS, strict=False)
    ]
    return f"{name} holds {joined(balls)}, and no other balls."


def _from_it(draws: int) -> str:
    return f"From it, {word(draws)} balls are drawn at random without replacement."


def _balls(counts: Sequence[int]) -> list[int]:
    """Return the balls of an urn, each as the number of its colour."""
    return [colour for colour, count in enumerate(counts) for _ in range(count)]


def _hands(counts: Sequence[int], draws: int) -> Table:
    """Return the probability of each number of cards by kind, one draw after another."""
    found: Table = {(0,) * len(counts): Fraction(1)}
    for before in range(draws):
        after: Table = {}
        for hand, chance in found.items():
            for kind, count in enumerate(counts):
                if count > hand[kind]:
                    more = (*hand[:kind], hand[kind] + 1, *hand[kind + 1 :])
                    step = Fraction(count - hand[kind], sum(counts) - before)
                    after[more] = after.get(more, Fraction(0)) + chance * step
        found = after
    return found


def _small_urn(rng: Rng) -> tuple[int, int, int]:
    """Draw the numbers of red and blue balls and the number of draws."""
    red, blue, draws = rng.randint(3, 8), rng.randint(3, 8), rng.randint(2, 5)
    if draws > min(red, blue) or red == blue:
        raise Retry
    return red, blue, draws


def _choose(n: int, k: int, among: int, draws: int) -> Fraction:
    """Return the probability of exactly k balls of one colour with n balls, of all in the urn."""
    return Fraction(math.comb(n, k) * math.comb(among - n, draws - k), math.comb(among, draws))


def _exactly_red(rng: Rng) -> Draft:
    """Given an urn; asked: exactly k red ones: C(r, k) C(b, n - k)/C(r + b, n)."""
    red, blue, draws = _small_urn(rng)
    k = rng.randint(1, draws - 1)
    answer = _choose(red, k, red + blue, draws)

    def verify() -> str:
        drawn_ = combinations(_balls((red, blue)), draws)
        equal(answer, share(drawn_, lambda balls: balls.count(0) == k))
        return "binomial coefficients against a list of all the selections"

    prompt = (
        f"{_urn((red, blue))} {_from_it(draws)} What is the probability that exactly {word(k)} of "
        f"them {'is' if k == 1 else 'are'} red?"
    )
    return probability(prompt, answer, verify)


def _all_red(rng: Rng) -> Draft:
    """Given an urn; asked: only red balls are drawn: a product of fractions."""
    red, blue, draws = _small_urn(rng)
    answer = Fraction(1)
    for k in range(draws):
        answer *= Fraction(red - k, red + blue - k)

    def verify() -> str:
        balls = combinations(_balls((red, blue)), draws)
        equal(answer, share(balls, lambda found: set(found) == {0}))
        return "a product over the draws against a list of all the selections"

    many = "both" if draws == 2 else f"all {word(draws)}"
    prompt = (
        f"{_urn((red, blue))} {_from_it(draws)} What is the probability that {many} of them are "
        "red?"
    )
    return probability(prompt, answer, verify)


def _some_red(rng: Rng) -> Draft:
    """Given an urn; asked: at least one red ball: 1 - C(b, n)/C(r + b, n)."""
    red, blue, draws = _small_urn(rng)
    answer = 1 - Fraction(math.comb(blue, draws), math.comb(red + blue, draws))

    def verify() -> str:
        balls = combinations(_balls((red, blue)), draws)
        equal(answer, share(balls, lambda found: 0 in found))
        return "one minus the probability of none against a list of all the selections"

    prompt = (
        f"{_urn((red, blue))} {_from_it(draws)} What is the probability that at least one of them "
        "is red?"
    )
    return probability(prompt, answer, verify)


def _in_this_order(rng: Rng) -> Draft:
    """Given an urn; asked: a given order of colours: a product of fractions."""
    red, blue = rng.randint(3, 8), rng.randint(3, 8)
    draws = rng.randint(2, 3)
    wanted = tuple(rng.below(2) for _ in range(draws))
    if len(set(wanted)) == 1:
        raise Retry
    left, answer = [red, blue], Fraction(1)
    for colour in wanted:
        answer *= Fraction(left[colour], sum(left))
        left[colour] -= 1

    def verify() -> str:
        equal(answer, share(permutations(_balls((red, blue)), draws), lambda b: b == wanted))
        return "a product over the draws against a list of all the ordered draws"

    names = ("first", "second", "third")
    colours = joined([f"the {names[k]} is {_COLOURS[colour]}" for k, colour in enumerate(wanted)])
    prompt = (
        f"{_urn((red, blue))} From it, {word(draws)} balls are drawn at random, one after another "
        f"and without replacement. What is the probability that {colours}?"
    )
    return probability(prompt, answer, verify)


def _three_colours(rng: Rng) -> tuple[int, int, int]:
    counts = tuple(rng.randint(2, 6) for _ in range(3))
    if len(set(counts)) == 1:
        raise Retry
    return counts  # type: ignore[return-value]


def _all_alike(rng: Rng) -> Draft:
    """Given balls of three colours; asked: all drawn have one colour: a sum over the colours."""
    counts, draws = _three_colours(rng), rng.randint(2, 3)
    if sum(count >= draws for count in counts) < 2:
        raise Retry
    answer = Fraction(sum(math.comb(n, draws) for n in counts), math.comb(sum(counts), draws))

    def verify() -> str:
        balls = combinations(_balls(counts), draws)
        equal(answer, share(balls, lambda found: len(set(found)) == 1))
        return "a sum over the colours against a list of all the selections"

    prompt = (
        f"{_urn(counts)} {_from_it(draws)} What is the probability that "
        f"{'both drawn balls' if draws == 2 else 'all the drawn balls'} have the same colour?"
    )
    return probability(prompt, answer, verify)


def _by_colour(rng: Rng) -> Draft:
    """Given balls of three colours; asked: so many of each: a product of C over C."""
    counts = _three_colours(rng)
    wanted = tuple(rng.randint(1, 2) for _ in range(3))
    draws = sum(wanted)
    if draws > 5:
        raise Retry
    ways = math.prod(math.comb(n, k) for n, k in zip(counts, wanted, strict=True))
    answer = Fraction(ways, math.comb(sum(counts), draws))

    def verify() -> str:
        equal(answer, _hands(counts, draws)[wanted])
        return "a product of binomial coefficients against the tree of the draws, step by step"

    named = joined([
        f"{word(k)} {'is' if k == 1 else 'are'} {colour}"
        for k, colour in zip(wanted, _COLOURS, strict=True)
    ])
    prompt = (
        f"{_urn(counts)} {_from_it(draws)} What is the probability that, of the drawn balls, "
        f"{named}?"
    )
    return probability(prompt, answer, verify)


def _red_range(rng: Rng) -> Draft:
    """Given an urn; asked: at least, or at most, k red balls: a sum of probabilities."""
    red, blue, draws = _small_urn(rng)
    if draws < 3:
        raise Retry
    least = rng.chance(1, 2)
    k = rng.randint(2, draws - 1) if least else rng.randint(1, draws - 2)
    wanted = range(k, draws + 1) if least else range(k + 1)
    answer = sum((_choose(red, i, red + blue, draws) for i in wanted), Fraction(0))

    def verify() -> str:
        balls = combinations(_balls((red, blue)), draws)
        equal(answer, share(balls, lambda found: found.count(0) in wanted))
        return "a sum of quotients of binomial coefficients against a list of all the selections"

    prompt = (
        f"{_urn((red, blue))} {_from_it(draws)} What is the probability that at "
        f"{'least' if least else 'most'} {word(k)} of them {'is' if k == 1 else 'are'} red?"
    )
    return probability(prompt, answer, verify)


def _cards(rng: Rng) -> Draft:
    """Given a deck of 52 cards; asked: exactly k cards of a kind in a hand: C C over C."""
    kind, size, many = rng.choice((
        ("aces", 4, "4 aces"),
        ("hearts", 13, "13 hearts"),
        ("picture cards", 12, "12 picture cards"),
        ("red cards", 26, "26 red cards"),
    ))
    draws = rng.randint(2, 5)
    k = rng.randint(1, min(draws, 3))
    answer = _choose(size, k, 52, draws)

    def verify() -> str:
        equal(answer, _hands((size, 52 - size), draws)[k, draws - k])
        return "binomial coefficients against the tree of the draws, step by step"

    one = kind[:-1] if k == 1 else kind
    prompt = (
        f"A deck of 52 cards has exactly {many}. From the deck, {word(draws)} cards are drawn at "
        f"random without replacement. What is the probability that exactly {word(k)} of the drawn "
        f"cards {'is' if k == 1 else 'are'} "
        f"{('an ' if one[0] in 'aeiou' else 'a ') if k == 1 else ''}{one}?"
    )
    return probability(prompt, answer, verify)


def _first_and_last(rng: Rng) -> Draft:
    """Given three colours and draws in a row; asked: first and last alike: a sum of products."""
    counts, draws = _three_colours(rng), rng.randint(3, 4)
    size = sum(counts)
    if size > 11:
        raise Retry
    alike = Fraction(sum(n * (n - 1) for n in counts), size * (size - 1))
    different = rng.chance(1, 2)
    answer = 1 - alike if different else alike

    def verify() -> str:
        rows = permutations(_balls(counts), draws)
        equal(answer, share(rows, lambda found: (found[0] != found[-1]) == different))
        return "the symmetry of the draws against a list of all the ordered draws"

    prompt = (
        f"{_urn(counts)} From it, {word(draws)} balls are drawn at random, one after another and "
        "without replacement. What is the probability that the first ball and the last of the "
        f"{word(draws)} balls have {'different colours' if different else 'the same colour'}?"
    )
    return probability(prompt, answer, verify)


def _nth_red_at(rng: Rng) -> Draft:
    """Given an urn emptied ball by ball; asked: the j-th red ball at draw k: C C/C and a share."""
    red, blue = rng.randint(3, 6), rng.randint(3, 7)
    j, k = rng.randint(1, 3), rng.randint(3, 6)
    if not j < k <= j + blue:
        raise Retry
    size = red + blue
    answer = _choose(red, j - 1, size, k - 1) * Fraction(red - j + 1, size - k + 1)

    def verify() -> str:
        places = combinations(range(1, size + 1), red)
        equal(answer, share(places, lambda found: found[j - 1] == k))
        return "the draws before and the draw itself against a list of the places of the red balls"

    order = ("first", "second", "third", "fourth", "fifth", "sixth")
    prompt = (
        f"{_urn((red, blue))} The balls are drawn at random, one after another and without "
        f"replacement, until the urn is empty. What is the probability that the {order[j - 1]} red "
        f"ball comes at the {order[k - 1]} draw?"
    )
    return probability(prompt, answer, verify)


def _every_colour(rng: Rng) -> Draft:
    """Given three colours; asked: each colour is drawn: inclusion and exclusion of a colour."""
    counts, draws = _three_colours(rng), rng.randint(4, 5)
    size = sum(counts)
    missed = sum(math.comb(size - n, draws) for n in counts)
    missed -= sum(math.comb(n, draws) for n in counts)
    answer = 1 - Fraction(missed, math.comb(size, draws))

    def verify() -> str:
        equal(answer, total(_hands(counts, draws), lambda hand: min(hand) > 0))
        return "inclusion and exclusion of the colours against the tree of the draws, step by step"

    prompt = (
        f"{_urn(counts)} {_from_it(draws)} What is the probability that there is at least one ball "
        "of each colour among the drawn balls?"
    )
    return probability(prompt, answer, verify)


def _more_red(rng: Rng) -> Draft:
    """Given an urn; asked: more red than blue balls are drawn: a sum of probabilities."""
    red, blue, draws = rng.randint(3, 8), rng.randint(3, 8), rng.randint(3, 6)
    if red == blue or red + blue > 14:
        raise Retry
    wanted = range(draws // 2 + 1, draws + 1)
    answer = sum((_choose(red, k, red + blue, draws) for k in wanted), Fraction(0))

    def verify() -> str:
        balls = combinations(_balls((red, blue)), draws)
        equal(answer, share(balls, lambda found: found.count(0) > found.count(1)))
        return "a sum of quotients of binomial coefficients against a list of all the selections"

    prompt = (
        f"{_urn((red, blue))} {_from_it(draws)} What is the probability that more red balls than "
        "blue balls are drawn?"
    )
    return probability(prompt, answer, verify)


def _pairs_of_gloves(rng: Rng) -> Draft:
    """Given n pairs; asked: no pair, or exactly one, among k gloves: C(n, k) 2^k/C(2n, k)."""
    n, k = rng.randint(4, 8), rng.randint(3, 5)
    none = rng.chance(1, 2)
    if k > n:
        raise Retry
    one = n * math.comb(n - 1, k - 2) * 2 ** (k - 2)
    ways = math.comb(n, k) * 2**k if none else one
    answer = Fraction(ways, math.comb(2 * n, k))

    def verify() -> str:
        gloves = combinations([colour for colour in range(n) for _ in range(2)], k)
        apart = k if none else k - 1
        equal(answer, share(gloves, lambda found: len(set(found)) == apart))
        return "a choice of pairs, then of gloves, against a list of all the selections"

    asked = "no two of them make a pair" if none else "exactly one pair is among them"
    prompt = (
        f"A drawer holds {n} pairs of gloves, each pair of a different colour, so that two gloves "
        f"make a pair only if they have the same colour. From the {2 * n} gloves, {word(k)} are "
        f"drawn at random without replacement. What is the probability that {asked}?"
    )
    return probability(prompt, answer, verify)


@statistics_template(SUBJECT, "draws_without_replacement")
def draws_without_replacement(rng: Rng, level: int) -> Draft:
    """Probabilities for balls, cards and gloves that are drawn and not put back."""
    return drawn(
        rng,
        {
            1: (_exactly_red, _all_red, _some_red, _in_this_order),
            2: (_all_alike, _by_colour, _red_range, _cards),
            3: (_first_and_last, _nth_red_at, _every_colour, _more_red, _pairs_of_gloves),
        }[level],
    )


# --------------------------------------------------------------------------
# Unions and independent events
# --------------------------------------------------------------------------

_DICE = "Two fair six-sided dice are rolled."
_ROLLS = tuple(product(range(1, 7), repeat=2))


def _overlap(rng: Rng) -> tuple[int, int, int]:
    """Draw the chances of two events and of both, in hundredths."""
    first, second = 5 * rng.randint(4, 14), 5 * rng.randint(4, 14)
    both = rng.randint(max(first + second - 95, 5), min(first, second) - 5)
    if first == second or 100 * both == first * second or first + second - both >= 100:
        raise Retry
    return first, second, both


def _in_hundredths(first: int, second: int, both: int) -> list[tuple[bool, bool]]:
    """Return a hundred equally likely cases in which two events have the given chances."""
    return [(k < first, first - both <= k < first - both + second) for k in range(100)]


def _two_events(first: int, second: int, both: int) -> str:
    values = [decimal(Fraction(value, 100)) for value in (first, second, both)]
    return (
        f"Two events $A$ and $B$ have probabilities $P(A) = {values[0]}$ and $P(B) = {values[1]}$. "
        f"The probability that both occur is {values[2]}."
    )


def _either(rng: Rng) -> Draft:
    """Given P(A), P(B), P(A and B); asked: at least one occurs: P(A) + P(B) - P(A and B)."""
    first, second, both = _overlap(rng)
    answer = Fraction(first + second - both, 100)

    def verify() -> str:
        equal(answer, share(_in_hundredths(first, second, both), any))
        return "the addition rule against a hundred equally likely cases"

    prompt = (
        f"{_two_events(first, second, both)} What is the probability that at least one of the two "
        "events occurs?"
    )
    return probability(prompt, answer, verify)


def _neither(rng: Rng) -> Draft:
    """Given P(A), P(B), P(A and B); asked: none occurs: 1 - P(A or B)."""
    first, second, both = _overlap(rng)
    answer = 1 - Fraction(first + second - both, 100)

    def verify() -> str:
        cases = _in_hundredths(first, second, both)
        equal(answer, share(cases, lambda case: not any(case)))
        return "the addition rule and the complement against a hundred equally likely cases"

    prompt = (
        f"{_two_events(first, second, both)} What is the probability that neither of the two "
        "events occurs?"
    )
    return probability(prompt, answer, verify)


def _one_of_two(rng: Rng) -> Draft:
    """Given two independent events; asked: at least one occurs: 1 - (1 - p)(1 - q)."""
    p, q = _parts(rng, 2, 18, 5), _parts(rng, 2, 18, 5)
    if p == q:
        raise Retry
    answer = 1 - (1 - p) * (1 - q)

    def verify() -> str:
        equal(answer, total(patterns((p, q)), any))
        return "one minus the probability of none against the sum over the other three cases"

    prompt = (
        f"The events $A$ and $B$ are independent, with $P(A) = {decimal(p)}$ and $P(B) = "
        f"{decimal(q)}$. What is the probability that at least one of the two events occurs?"
    )
    return probability(prompt, answer, verify)


def _sum_of_dice(rng: Rng) -> Draft:
    """Given two dice; asked: a sum in a range: a sum of 6 - |s - 7| over 36."""
    s = rng.randint(3, 11)
    low, high, text = rng.choice((
        (s, 12, f"at least {s}"),
        (2, s, f"at most {s}"),
        (s, min(s + 2, 12), f"at least {s} and at most {min(s + 2, 12)}"),
    ))
    answer = Fraction(sum(6 - abs(value - 7) for value in range(low, high + 1)), 36)

    def verify() -> str:
        equal(answer, share(_ROLLS, lambda roll: low <= sum(roll) <= high))
        return "the number of ways to each sum against a list of the 36 rolls"

    prompt = f"{_DICE} What is the probability that the sum of the two numbers is {text}?"
    return probability(prompt, answer, verify)


def _machines(chances: Sequence[Fraction]) -> str:
    named = joined([decimal(chance) for chance in chances])
    return (
        f"On a given day, {word(len(chances))} machines work with probabilities {named}, "
        "independently of one another."
    )


def _exactly_one(rng: Rng) -> Draft:
    """Given independent events; asked: exactly one occurs: a sum of products."""
    chances = [_parts(rng, 1, 9, 10) for _ in range(rng.randint(2, 3))]
    if len(set(chances)) < len(chances):
        raise Retry
    answer = Fraction(0)
    for k, chance in enumerate(chances):
        answer += chance * math.prod(1 - other for i, other in enumerate(chances) if i != k)

    def verify() -> str:
        equal(answer, trials(chances)[1])
        return "a sum of products against the distribution of the number of working machines"

    prompt = f"{_machines(chances)} What is the probability that exactly one of them works?"
    return probability(prompt, answer, verify)


def _one_of_three(rng: Rng) -> Draft:
    """Given three independent events; asked: at least one occurs: 1 - (1 - p)(1 - q)(1 - r)."""
    chances = [_parts(rng, 1, 9, 10) for _ in range(3)]
    if len(set(chances)) < 3:
        raise Retry
    answer = 1 - math.prod(1 - chance for chance in chances)

    def verify() -> str:
        equal(answer, sum(trials(chances)[1:]))
        return "one minus the probability of none against the sum for one, two and three"

    prompt = f"{_machines(chances)} What is the probability that at least one of them works?"
    return probability(prompt, answer, verify)


def _sum_or_face(rng: Rng) -> Draft:
    """Given two dice with n sides; asked: a sum or a number on a die: the addition rule."""
    n = rng.randint(4, 10)
    s, face = rng.randint(4, 2 * n - 2), rng.randint(1, n)
    ways = n - abs(s - n - 1)
    if not 1 <= s - face <= n:
        raise Retry
    both = 1 if s == 2 * face else 2
    answer = Fraction(ways + 2 * n - 1 - both, n * n)

    def verify() -> str:
        rolls = product(range(1, n + 1), repeat=2)
        equal(answer, share(rolls, lambda roll: sum(roll) == s or face in roll))
        return "the addition rule against a list of all the rolls"

    prompt = (
        f"Two fair dice are rolled. Each die has {n} sides with the numbers from 1 to {n}. What is "
        f"the probability that the sum of the two numbers is {s} or at least one die shows the "
        f"number {face}, or both?"
    )
    return probability(prompt, answer, verify)


def _other_event(rng: Rng) -> Draft:
    """Given P(A), P(A or B), independence; asked: P(B) = (P(A or B) - P(A))/(1 - P(A))."""
    p, q = _parts(rng, 2, 16, 5), _parts(rng, 2, 16, 5)
    either = p + q - p * q
    if p == q:
        raise Retry
    answer = (either - p) / (1 - p)

    def verify() -> str:
        equal(either, total(patterns((p, answer)), any))
        return "the solved equation against the sum over the cases with the found probability"

    prompt = (
        f"The events $A$ and $B$ are independent. The probability of $A$ is {decimal(p)}, and the "
        f"probability that at least one of the two events occurs is {decimal(either)}. What is the "
        "probability of $B$?"
    )
    return probability(prompt, answer, verify)


def _three_overlapping(rng: Rng) -> Draft:
    """Given the chances of three events, of each two and of all; asked: none, or exactly one."""
    only = [rng.randint(3, 20) for _ in range(3)]
    two = [rng.randint(2, 12) for _ in range(3)]  # A and B only, A and C only, B and C only
    all_ = rng.randint(1, 9)
    outside = 100 - sum(only) - sum(two) - all_
    if outside < 5:
        raise Retry
    single = [only[0] + two[0] + two[1] + all_, only[1] + two[0] + two[2] + all_]
    single.append(only[2] + two[1] + two[2] + all_)
    pairs = [value + all_ for value in two]
    exactly = rng.chance(1, 2)
    if exactly:
        answer = Fraction(sum(single) - 2 * sum(pairs) + 3 * all_, 100)
    else:
        answer = 1 - Fraction(sum(single) - sum(pairs) + all_, 100)

    def verify() -> str:
        equal(answer, Fraction(sum(only) if exactly else outside, 100))
        return "inclusion and exclusion against the eight separate parts of the events"

    texts = [decimal(Fraction(value, 100)) for value in (*single, *pairs, all_)]
    prompt = (
        f"Three events $A$, $B$ and $C$ have probabilities $P(A) = {texts[0]}$, $P(B) = "
        f"{texts[1]}$ and $P(C) = {texts[2]}$. The probability that $A$ and $B$ both occur is "
        f"{texts[3]}, that $A$ and $C$ "
        f"both occur is {texts[4]}, and that $B$ and $C$ both occur is {texts[5]}. The probability "
        f"that all three occur is {texts[6]}. What is the probability that "
        f"{'exactly one' if exactly else 'none'} of the three events occurs?"
    )
    return probability(prompt, answer, verify)


def _exactly_two(rng: Rng) -> Draft:
    """Given three independent events; asked: exactly two occur, or at least two."""
    chances = [_parts(rng, 1, 9, 10) for _ in range(3)]
    if len(set(chances)) < 3:
        raise Retry
    p, q, r = chances
    least = rng.chance(1, 2)
    answer = p * q * (1 - r) + p * (1 - q) * r + (1 - p) * q * r + (p * q * r if least else 0)

    def verify() -> str:
        found = trials(chances)
        equal(answer, found[2] + (found[3] if least else 0))
        return "a sum of products against the distribution of the number of working machines"

    prompt = (
        f"{_machines(chances)} What is the probability that {'at least' if least else 'exactly'} "
        "two of them work?"
    )
    return probability(prompt, answer, verify)


def _divisible(rng: Rng) -> Draft:
    """Given a random whole number up to N; asked: divisible by a or b, or by none of three."""
    top = rng.choice((60, 100, 120, 150, 180, 200, 240, 300))
    divisors = rng.choice(((2, 3), (4, 6), (3, 5), (6, 9), (4, 10), (6, 8), (2, 3, 5), (2, 5, 7),
                           (3, 4, 5), (2, 3, 7)))  # fmt: skip
    found = 0
    for size in range(1, len(divisors) + 1):
        for some in combinations(divisors, size):
            found += (-1) ** (size + 1) * (top // math.lcm(*some))
    three = len(divisors) == 3
    answer = Fraction(top - found if three else found, top)

    def verify() -> str:
        numbers = range(1, top + 1)
        good = share(numbers, lambda value: any(value % divisor == 0 for divisor in divisors))
        equal(answer, 1 - good if three else good)
        return "inclusion and exclusion against a list of all the numbers"

    asked = (
        f"divisible by none of the numbers {listed(divisors)}"
        if three
        else f"divisible by at least one of the numbers {listed(divisors)}"
    )
    prompt = (
        f"One of the whole numbers from 1 to {top} is chosen at random, each with the same "
        f"probability. What is the probability that the chosen number is {asked}?"
    )
    return probability(prompt, answer, verify)


def _system(rng: Rng) -> Draft:
    """Given a system of independent parts; asked: it works: products and complements."""
    a, b, c = (_parts(rng, 5, 9, 10) for _ in range(3))
    if len({a, b, c}) < 3:
        raise Retry
    series = rng.chance(1, 2)
    answer = a * (1 - (1 - b) * (1 - c)) if series else 1 - (1 - a) * (1 - b * c)

    def verify() -> str:
        def works(parts: tuple[bool, ...]) -> bool:
            one, two, three = parts
            return one and (two or three) if series else one or (two and three)

        equal(answer, total(patterns((a, b, c)), works))
        return "products and complements against the sum over the eight patterns of the parts"

    rule = (
        "part $A$ works and at least one of the parts $B$ and $C$ works"
        if series
        else "part $A$ works or both of the parts $B$ and $C$ work, or all three work"
    )
    prompt = (
        f"The parts $A$, $B$ and $C$ of a system work with probabilities {decimal(a)}, "
        f"{decimal(b)} and {decimal(c)}, independently of one another. The system works exactly "
        f"when {rule}. What is the probability that the system works?"
    )
    return probability(prompt, answer, verify)


def _both_and_neither(rng: Rng) -> Draft:
    """Given P(both), P(neither), independence; asked: the larger P: a quadratic equation."""
    p, q = _parts(rng, 3, 18, 5), _parts(rng, 2, 17, 5)
    if p <= q:
        raise Retry
    both, neither = p * q, (1 - p) * (1 - q)
    # P(A) and P(B) have the sum 1 + both - neither and the product both.
    add = 1 + both - neither
    answer = (rational(add) + sp.sqrt(rational(add**2 - 4 * both))) / 2

    def verify() -> str:
        equal(answer, p)
        found = patterns((p, q))
        equal(both, found[True, True])
        equal(neither, found[False, False])
        return "the solved quadratic equation against the four cases with the two probabilities"

    prompt = (
        "The events $A$ and $B$ are independent, and $A$ is more probable than $B$. The "
        f"probability that both occur is {decimal(both)}, and the probability that neither occurs "
        f"is {decimal(neither)}. What is the probability of $A$?"
    )
    return probability(prompt, answer, verify)


@statistics_template(SUBJECT, "events_and_unions")
def events_and_unions(rng: Rng, level: int) -> Draft:
    """Probabilities that at least one, exactly one or none of several events occurs."""
    return drawn(
        rng,
        {
            1: (_either, _neither, _one_of_two, _sum_of_dice),
            2: (_exactly_one, _one_of_three, _sum_or_face, _other_event),
            3: (_three_overlapping, _exactly_two, _divisible, _system, _both_and_neither),
        }[level],
    )


# --------------------------------------------------------------------------
# Conditional probability
# --------------------------------------------------------------------------


def _survey(rng: Rng) -> tuple[int, int, int, int]:
    """Draw a number of students, those of French, and those of Spanish in both parts."""
    size = 10 * rng.randint(8, 30)
    french = 5 * rng.randint(size // 20, size // 7)
    if not size // 4 < french < 3 * size // 4:
        raise Retry
    both, spanish = rng.randint(5, french - 5), rng.randint(5, size - french - 5)
    if both * (size - french) == spanish * french:
        raise Retry
    return size, french, both, spanish


def _survey_text(size: int, french: int, both: int, spanish: int) -> str:
    return (
        f"Of {size} students, {french} study French and the others do not. Of those who study "
        f"French, {both} also study Spanish; of those who do not study French, {spanish} study "
        "Spanish. One of all these students is chosen at random."
    )


def _surveyed(size: int, french: int, both: int, spanish: int) -> list[tuple[bool, bool]]:
    """Return the students, each with whether they study French and whether Spanish."""
    return [(k < french, k < both or french <= k < french + spanish) for k in range(size)]


def _from_counts(rng: Rng) -> Draft:
    """Given counts; asked: P(French, given Spanish) = P(both)/P(Spanish)."""
    size, french, both, spanish = _survey(rng)
    answer = Fraction(both, size) / Fraction(both + spanish, size)

    def verify() -> str:
        students = _surveyed(size, french, both, spanish)
        equal(answer, share(students, lambda one: one[0], lambda one: one[1]))
        return "the quotient of two probabilities against a list of the students"

    prompt = (
        f"{_survey_text(size, french, both, spanish)} Given that the chosen student studies "
        "Spanish, what is the probability that the student studies French?"
    )
    return probability(prompt, answer, verify)


def _from_chances(rng: Rng) -> Draft:
    """Given P(A), P(B), P(A and B); asked: P(A, given B) = P(A and B)/P(B)."""
    first, second, both = _overlap(rng)
    answer = Fraction(both, second)

    def verify() -> str:
        cases = _in_hundredths(first, second, both)
        equal(answer, share(cases, lambda case: case[0], lambda case: case[1]))
        return "the quotient of two probabilities against a hundred equally likely cases"

    prompt = (
        f"{_two_events(first, second, both)} What is the conditional probability of $A$, given "
        "that $B$ occurs?"
    )
    return probability(prompt, answer, verify)


def _dice_with_a_sum(rng: Rng) -> Draft:
    """Given the sum of two dice, or its least value; asked: a given number is on a die."""
    s, face = rng.randint(5, 10), rng.randint(1, 6)
    least = rng.chance(1, 2)
    sums = range(s, 13) if least else range(s, s + 1)
    ways = sum(6 - abs(value - 7) for value in sums)
    good = sum(1 if value == 2 * face else 2 for value in sums if 1 <= value - face <= 6)
    if good in {0, ways}:
        raise Retry
    answer = Fraction(good, ways)

    def verify() -> str:
        equal(answer, share(_ROLLS, lambda roll: face in roll, lambda roll: sum(roll) in sums))
        return "the number of ways to each sum against a list of the 36 rolls"

    prompt = (
        f"{_DICE} Given that the sum of the two numbers is {'at least ' if least else ''}{s}, what "
        f"is the probability that at least one die shows the number {face}?"
    )
    return probability(prompt, answer, verify)


def _two_urns(rng: Rng) -> tuple[int, int, int, int]:
    first = rng.randint(2, 7), rng.randint(2, 7)
    second = rng.randint(2, 7), rng.randint(2, 7)
    if first[0] * second[1] == first[1] * second[0]:
        raise Retry
    return (*first, *second)


def _urn_by_a_die(rng: Rng) -> Draft:
    """Given two urns and a die that chooses; asked: a red ball: the law of total probability."""
    a, b, c, d = _two_urns(rng)
    six = rng.randint(1, 5)
    answer = Fraction(six, 6) * Fraction(a, a + b) + Fraction(6 - six, 6) * Fraction(c, c + d)

    def verify() -> str:
        # Each face of the die, with a ball of a list that is equally long for both urns.
        long = math.lcm(a + b, c + d)
        urns = [_balls((a, b)) * (long // (a + b)), _balls((c, d)) * (long // (c + d))]
        cases = [ball for face in range(6) for ball in urns[face >= six]]
        equal(answer, share(cases, lambda ball: ball == 0))
        return "the law of total probability against a list of equally likely cases"

    prompt = (
        f"{_urn((a, b), 'Urn I')} {_urn((c, d), 'Urn II')} A fair six-sided die is rolled. If it "
        f"shows {_shows(1, six)}, a ball is drawn at random from urn I; otherwise a ball is drawn "
        "at random from urn II. What is the probability that the drawn ball is red?"
    )
    return probability(prompt, answer, verify)


def _one_ball_moved(rng: Rng) -> Draft:
    """Given two urns, one ball moved; asked: a red ball from the second: total probability."""
    a, b, c, d = _two_urns(rng)
    moved = Fraction(a, a + b)
    answer = moved * Fraction(c + 1, c + d + 1) + (1 - moved) * Fraction(c, c + d + 1)

    def verify() -> str:
        cases = [last for ball in _balls((a, b)) for last in [*_balls((c, d)), ball]]
        equal(answer, share(cases, lambda ball: ball == 0))
        return "the law of total probability against a list of all pairs of draws"

    prompt = (
        f"{_urn((a, b), 'Urn I')} {_urn((c, d), 'Urn II')} A ball is drawn at random from urn I "
        "and put into urn II. Then a ball is drawn at random from urn II. What is the probability "
        "that the ball drawn from urn II is red?"
    )
    return probability(prompt, answer, verify)


def _earlier_draw(rng: Rng) -> Draft:
    """Given the colour of the second ball; asked: the colour of the first: P(both)/P(second)."""
    red, blue = rng.randint(3, 12), rng.randint(3, 12)
    first = rng.below(2)
    size = red + blue
    both = Fraction(red, size) * Fraction(red - 1 if first == 0 else blue, size - 1)
    answer = both / Fraction(red, size)

    def verify() -> str:
        pairs = permutations(_balls((red, blue)), 2)
        equal(answer, share(pairs, lambda two: two[0] == first, lambda two: two[1] == 0))
        return "the quotient of two probabilities against a list of all pairs of draws"

    prompt = (
        f"{_urn((red, blue))} From it, two balls are drawn at random, one after another and "
        "without replacement. Given that the second ball is red, what is the probability that the "
        f"first ball is {_COLOURS[first]}?"
    )
    return probability(prompt, answer, verify)


def _both_given_one(rng: Rng) -> Draft:
    """Given that at least one of two balls is red; asked: both are red."""
    red, blue = rng.randint(3, 10), rng.randint(3, 10)
    pairs = math.comb(red + blue, 2)
    answer = Fraction(math.comb(red, 2), pairs) / (1 - Fraction(math.comb(blue, 2), pairs))

    def verify() -> str:
        cases = combinations(_balls((red, blue)), 2)
        equal(answer, share(cases, lambda two: two == (0, 0), lambda two: 0 in two))
        return "the quotient of two probabilities against a list of all the selections"

    prompt = (
        f"{_urn((red, blue))} {_from_it(2)} Given that at least one of the two balls is red, what "
        "is the probability that both are red?"
    )
    return probability(prompt, answer, verify)


def _without_spanish(rng: Rng) -> Draft:
    """Given counts; asked: P(French, given no Spanish), from the complements."""
    size, french, both, spanish = _survey(rng)
    answer = Fraction(french - both, size) / (1 - Fraction(both + spanish, size))

    def verify() -> str:
        students = _surveyed(size, french, both, spanish)
        equal(answer, share(students, lambda one: one[0], lambda one: not one[1]))
        return "the quotient of two probabilities against a list of the students"

    prompt = (
        f"{_survey_text(size, french, both, spanish)} Given that the chosen student does not study "
        "Spanish, what is the probability that the student studies French?"
    )
    return probability(prompt, answer, verify)


def _heads_given_heads(rng: Rng) -> Draft:
    """Given n tosses with at least k heads; asked: exactly j heads: C(n, j)/sum of C(n, i)."""
    n = rng.randint(4, 9)
    k = rng.randint(1, min(5, n - 2))
    j = rng.randint(k, n)
    answer = Fraction(math.comb(n, j), sum(math.comb(n, i) for i in range(k, n + 1)))

    def verify() -> str:
        tosses = product((0, 1), repeat=n)
        equal(answer, share(tosses, lambda one: sum(one) == j, lambda one: sum(one) >= k))
        return "binomial coefficients against a list of all the rows of tosses"

    prompt = (
        f"A fair coin is tossed {n} times. Given that the number of heads is at least {k}, what is "
        f"the probability that the number of heads is exactly {j}?"
    )
    return probability(prompt, answer, verify)


def _more_of_the_colour(rng: Rng) -> Draft:
    """Given a ball put back with c more of its colour; asked: first red, given second red."""
    red, blue, more = rng.randint(2, 9), rng.randint(2, 9), rng.randint(2, 5)
    size = red + blue
    both = Fraction(red, size) * Fraction(red + more, size + more)
    answer = both / (both + Fraction(blue, size) * Fraction(red, size + more))

    def verify() -> str:
        cases = [
            (one, two)
            for one in _balls((red, blue))
            for two in [*_balls((red, blue)), *[one] * more]
        ]
        equal(answer, share(cases, lambda two: two[0] == 0, lambda two: two[1] == 0))
        return "Bayes' rule against a list of all pairs of draws"

    prompt = (
        f"{_urn((red, blue))} A ball is drawn at random and put back, together with {more} more "
        "balls of the same colour. Then a second ball is drawn at random from the urn. Given that "
        "the second ball is red, what is the probability that the first ball was red?"
    )
    return probability(prompt, answer, verify)


def _colour_of_the_moved(rng: Rng) -> Draft:
    """Given a red ball from urn II after a move; asked: the moved ball was red: Bayes' rule."""
    a, b, c, d = _two_urns(rng)
    drawn_red = rng.chance(1, 2)
    red = Fraction(a, a + b) * Fraction(c + 1 if drawn_red else d, c + d + 1)
    blue = Fraction(b, a + b) * Fraction(c if drawn_red else d + 1, c + d + 1)
    answer = red / (red + blue)

    def verify() -> str:
        cases = [(ball, last) for ball in _balls((a, b)) for last in [*_balls((c, d)), ball]]
        colour = 0 if drawn_red else 1
        equal(answer, share(cases, lambda two: two[0] == 0, lambda two: two[1] == colour))
        return "Bayes' rule against a list of all pairs of draws"

    prompt = (
        f"{_urn((a, b), 'Urn I')} {_urn((c, d), 'Urn II')} A ball is drawn at random from urn I "
        "and put into urn II. Then a ball is drawn at random from urn II. Given that the ball "
        f"drawn from urn II is {'red' if drawn_red else 'blue'}, what is the probability that the "
        "ball moved from urn I was red?"
    )
    return probability(prompt, answer, verify)


def _more_given_some(rng: Rng) -> Draft:
    """Given at least one red among n balls; asked: exactly k red: a quotient of sums."""
    red, blue, draws = _small_urn(rng)
    if draws < 3:
        raise Retry
    k = rng.randint(1, draws)
    size = red + blue
    answer = _choose(red, k, size, draws) / (1 - _choose(red, 0, size, draws))

    def verify() -> str:
        cases = combinations(_balls((red, blue)), draws)
        equal(answer, share(cases, lambda found: found.count(0) == k, lambda found: 0 in found))
        return "a quotient of hypergeometric probabilities against a list of all the selections"

    prompt = (
        f"{_urn((red, blue))} {_from_it(draws)} Given that at least one of the drawn balls is red, "
        f"what is the probability that exactly {word(k)} of them {'is' if k == 1 else 'are'} red?"
    )
    return probability(prompt, answer, verify)


@statistics_template(SUBJECT, "conditional_probability")
def conditional_probability(rng: Rng, level: int) -> Draft:
    """Probabilities when something is known: from counts, dice, coins and draws in stages."""
    return drawn(
        rng,
        {
            1: (_from_counts, _from_chances, _dice_with_a_sum),
            2: (_urn_by_a_die, _one_ball_moved, _earlier_draw, _both_given_one, _without_spanish),
            3: (_heads_given_heads, _more_of_the_colour, _colour_of_the_moved, _more_given_some),
        }[level],
    )


# --------------------------------------------------------------------------
# Bayes' rule
# --------------------------------------------------------------------------


def _bayes(prior: Sequence[Fraction], likely: Sequence[Fraction]) -> Fraction:
    """Return the probability of the first cause, given what was seen: Bayes' rule."""
    return prior[0] * likely[0] / sum(p * q for p, q in zip(prior, likely, strict=True))


def _headcount(prior: Sequence[Fraction], *stages: Sequence[Fraction]) -> Fraction:
    """Return the same from whole numbers of cases in a large population, stage by stage."""
    size = math.lcm(*(p.denominator for p in prior))
    for stage in stages:
        size *= math.lcm(*(q.denominator for q in stage))
    groups = [p * size for p in prior]
    for stage in stages:
        groups = [group * q for group, q in zip(groups, stage, strict=True)]
    holds(all(group.denominator == 1 for group in groups), "each group is a whole number")
    whole = [int(group) for group in groups]
    return Fraction(whole[0], sum(whole))


_COUNTED = "Bayes' rule against the numbers of cases in a large population"


def _makers(rng: Rng, count: int) -> tuple[list[Fraction], list[Fraction]]:
    """Draw the shares of some machines in the production, and their rates of defects."""
    shares = _uneven(rng, count)
    rates = [_parts(rng, 1, 12) for _ in range(count)]
    if len(set(rates)) < count or min(shares) < Fraction(1, 10):
        raise Retry
    return shares, rates


def _factory(shares: Sequence[Fraction], rates: Sequence[Fraction]) -> str:
    names = "ABC"[: len(shares)]
    made = joined([f"machine {n} makes {percent(s)}" for n, s in zip(names, shares, strict=True)])
    bad = joined([
        f"{percent(r)} of the parts from machine {n}" for n, r in zip(names, rates, strict=True)
    ])
    return f"In a factory, {made} of all parts. It is known that {bad} are defective."


def _defect(rng: Rng, count: int) -> Draft:
    shares, rates = _makers(rng, count)
    answer = _bayes(shares, rates)

    def verify() -> str:
        equal(answer, _headcount(shares, rates))
        return _COUNTED

    prompt = (
        f"{_factory(shares, rates)} A part is chosen at random from all parts, and it is "
        "defective. What is the probability, as a number between 0 and 1, that it was made by "
        "machine A?"
    )
    return probability(prompt, answer, verify)


def _defect_of_two(rng: Rng) -> Draft:
    """Given the shares and rates of two machines; asked: the source of a defect: Bayes' rule."""
    return _defect(rng, 2)


def _defect_of_three(rng: Rng) -> Draft:
    """Given the shares and rates of three machines; asked: the source of a defect."""
    return _defect(rng, 3)


def _no_defect(rng: Rng) -> Draft:
    """Given the shares and rates of two or three machines; asked: the source of a good part."""
    shares, rates = _makers(rng, rng.randint(2, 3))
    good = [1 - rate for rate in rates]
    answer = _bayes(shares, good)

    def verify() -> str:
        equal(answer, _headcount(shares, good))
        return _COUNTED

    prompt = (
        f"{_factory(shares, rates)} A part is chosen at random from all parts, and it is not "
        "defective. What is the probability, as a number between 0 and 1, that it was made by "
        "machine A?"
    )
    return probability(prompt, answer, verify)


def _test(rng: Rng) -> tuple[Fraction, Fraction, Fraction]:
    """Draw how common a disease is, and the sensitivity and the specificity of a test."""
    common = rng.choice((1, 2, 3, 4, 5, 8, 10, 12, 15, 20))
    sensitive, specific = 80 + rng.randint(0, 19), 80 + rng.randint(0, 19)
    return Fraction(common, 100), Fraction(sensitive, 100), Fraction(specific, 100)


def _disease(common: Fraction, sensitive: Fraction, specific: Fraction) -> str:
    return (
        f"In a population, {percent(common)} of the people have a disease. A test for it is "
        f"positive for {percent(sensitive)} of the people who have the disease, and negative for "
        f"{percent(specific)} of the people who do not have it."
    )


def _tested(rng: Rng, seen: tuple[bool, ...]) -> Draft:
    """Return a question on a person whose tests were positive (True) or negative (False)."""
    common, sensitive, specific = _test(rng)
    stages = [
        (sensitive, 1 - specific) if positive else (1 - sensitive, specific) for positive in seen
    ]
    prior = (common, 1 - common)
    answer = _bayes(prior, [math.prod(column) for column in zip(*stages, strict=True)])

    def verify() -> str:
        equal(answer, _headcount(prior, *stages))
        return _COUNTED

    signs = ["positive" if positive else "negative" for positive in seen]
    if len(seen) == 1:
        event = (
            f"A person chosen at random from this population is tested, and the test is {signs[0]}."
        )
    else:
        both = (
            f"Both tests are {signs[0]}."
            if signs[0] == signs[1]
            else f"The first test is {signs[0]} and the second is {signs[1]}."
        )
        event = (
            "A person chosen at random from this population is tested twice. For people who have "
            "the disease, and also for people who do not have it, the results of the two tests "
            f"are independent. {both}"
        )
    prompt = (
        f"{_disease(common, sensitive, specific)} {event} What is the probability, as a number "
        "between 0 and 1, that the person has the disease?"
    )
    return probability(prompt, answer, verify)


def _positive_test(rng: Rng) -> Draft:
    """Given prevalence, sensitivity, specificity; asked: ill, given a positive test."""
    return _tested(rng, (True,))


def _negative_test(rng: Rng) -> Draft:
    """Given prevalence, sensitivity, specificity; asked: ill, given a negative test."""
    return _tested(rng, (False,))


def _two_tests(rng: Rng) -> Draft:
    """Given prevalence, sensitivity, specificity; asked: ill, given two results."""
    return _tested(rng, rng.choice(((True, True), (True, False), (False, True))))


def _which_urn(rng: Rng) -> Draft:
    """Given two urns and a fair coin; asked: the urn of a red ball: Bayes' rule."""
    a, b, c, d = _two_urns(rng)
    likely = (Fraction(a, a + b), Fraction(c, c + d))
    answer = _bayes((_HALF, _HALF), likely)

    def verify() -> str:
        equal(answer, _headcount((_HALF, _HALF), likely))
        return _COUNTED

    prompt = (
        f"{_urn((a, b), 'Urn I')} {_urn((c, d), 'Urn II')} One of the two urns is chosen by "
        "tossing a fair coin, and a ball is drawn at random from it. The ball is red. What is the "
        "probability that it comes from urn I?"
    )
    return probability(prompt, answer, verify)


def _urn_of_two_balls(rng: Rng) -> Draft:
    """Given two urns, two balls without replacement; asked: the urn of two red balls."""
    a, b, c, d = _two_urns(rng)
    likely = [Fraction(math.comb(r, 2), math.comb(r + s, 2)) for r, s in ((a, b), (c, d))]
    six = rng.randint(1, 5)
    prior = (Fraction(six, 6), Fraction(6 - six, 6))
    answer = _bayes(prior, likely)

    def verify() -> str:
        stages = [
            (Fraction(a, a + b), Fraction(c, c + d)),
            (Fraction(a - 1, a + b - 1), Fraction(c - 1, c + d - 1)),
        ]
        equal(answer, _headcount(prior, *stages))
        return "Bayes' rule against the numbers of cases in a large population, draw by draw"

    prompt = (
        f"{_urn((a, b), 'Urn I')} {_urn((c, d), 'Urn II')} A fair six-sided die is rolled. If it "
        f"shows {_shows(1, six)}, urn I is chosen; otherwise urn II is chosen. From the chosen "
        "urn, two balls are drawn at random without replacement. Both balls are red. What is the "
        "probability that urn I was chosen?"
    )
    return probability(prompt, answer, verify)


def _next_toss(rng: Rng) -> Draft:
    """Given a fair and a biased coin and n heads; asked: heads again: total after Bayes' rule."""
    biased = _parts(rng, 6, 9, 10)
    n = rng.randint(1, 3)
    after = _bayes((_HALF, _HALF), (biased**n, _HALF**n))
    answer = after * biased + (1 - after) * _HALF

    def verify() -> str:
        # The tosses alone: n + 1 heads in a row, among the rows that start with n heads.
        rows = [
            (coin, pattern, chance / 2)
            for coin in (biased, _HALF)
            for pattern, chance in patterns([coin] * (n + 1)).items()
        ]
        start = sum(chance for _, pattern, chance in rows if all(pattern[:n]))
        equal(answer, sum(chance for _, pattern, chance in rows if all(pattern)) / start)
        return "Bayes' rule and total probability against the sum over all rows of tosses"

    seen = f"{times(n)}, and it shows heads{'' if n == 1 else ' each time'}"
    prompt = (
        f"One coin is fair. Another coin shows heads with probability {decimal(biased)}. One of "
        f"the two coins is chosen at random, each with probability {decimal(_HALF)}. The chosen "
        f"coin is tossed {seen}. For each of the two coins, its tosses are independent of each "
        "other. What is the probability that the same coin shows heads at the next toss?"
    )
    return probability(prompt, answer, verify)


def _how_common(rng: Rng) -> Draft:
    """Given P(ill, given positive); asked: the prevalence: a linear equation."""
    common, sensitive, specific = _test(rng)
    after = _bayes((common, 1 - common), (sensitive, 1 - specific))
    if after.denominator > 60:
        raise Retry
    # The odds after a positive test are the odds before it times a ratio.
    odds = after / (1 - after) * (1 - specific) / sensitive
    answer = odds / (1 + odds)

    def verify() -> str:
        equal(after, _headcount((answer, 1 - answer), (sensitive, 1 - specific)))
        return "the odds before the test against the numbers of cases with the found share"

    text = f"$\\frac{{{after.numerator}}}{{{after.denominator}}}$"
    prompt = (
        f"A test for a disease is positive for {percent(sensitive)} of the people who have the "
        f"disease, and negative for {percent(specific)} of the people who do not have it. All "
        "people in a population are tested. Among those whose test is positive, the share of "
        f"people who have the disease is {text}. What share of the population has the disease, as "
        "a number between 0 and 1?"
    )
    return probability(prompt, answer, verify)


@statistics_template(SUBJECT, "bayes_rule")
def bayes_rule(rng: Rng, level: int) -> Draft:
    """The probability of a cause, given what was seen: machines, tests, urns and coins."""
    return drawn(
        rng,
        {
            1: (_defect_of_two, _positive_test, _which_urn),
            2: (_defect_of_three, _negative_test, _no_defect),
            3: (_two_tests, _urn_of_two_balls, _next_toss, _how_common),
        }[level],
    )


# --------------------------------------------------------------------------
# Repeated independent trials
# --------------------------------------------------------------------------


class _Trial(NamedTuple):
    """An experiment that is repeated: its text for n times and without an end, and a success."""

    chance: Fraction
    many: str
    endless: str
    noun: str
    one: str
    more: str


def _trial(rng: Rng, *, plain: bool = False) -> _Trial:
    """Draw an experiment with two outcomes; a plain one has a small denominator."""
    kind = rng.below(3 if plain else 5)
    if kind == 0:
        chance, one, more = rng.choice((
            (Fraction(1, 6), "shows the number 6", "show the number 6"),
            (Fraction(1, 3), "shows a number greater than 4", "show a number greater than 4"),
            (Fraction(2, 3), "shows a number less than 5", "show a number less than 5"),
            (Fraction(1, 3), "shows a multiple of 3", "show a multiple of 3"),
            (Fraction(1, 2), "shows an even number", "show an even number"),
        ))
        die = "A fair six-sided die is rolled"
        return _Trial(chance, f"{die} {{n}} times.", f"{die} again and again.", "roll", one, more)
    if kind in {1, 2}:
        red, blue = rng.randint(1, 5), rng.randint(1, 5)
        chance = Fraction(red, red + blue)
        if chance in {_HALF, Fraction(1, 3), Fraction(2, 3)}:
            raise Retry
        urn, draw = _urn((red, blue)), "A ball is drawn at random and put back"
        return _Trial(
            chance,
            f"{urn} {draw}, and this is done {{n}} times.",
            f"{urn} {draw}, and this is done again and again.",
            "draw",
            "gives a red ball",
            "give a red ball",
        )
    who, noun, one, more, low, high = rng.choice((
        ("A gardener plants", "seed", "germinates", "germinate", 5, 9),
        ("A player takes", "shot", "hits the target", "hit the target", 3, 9),
        ("A machine makes", "part", "is defective", "are defective", 1, 3),
        ("An office receives", "call", "is a complaint", "are complaints", 1, 4),
    ))
    chance = _parts(rng, low, high, 10)
    rest = f"Each {noun} {one} with probability {decimal(chance)}, independently of the others."
    return _Trial(
        chance,
        f"{who} {{n}} {noun}s. {rest}",
        f"{who} one {noun} after another. {rest}",
        noun,
        one,
        more,
    )


def _pmf(n: int, k: int, p: Fraction) -> Fraction:
    return math.comb(n, k) * p**k * (1 - p) ** (n - k)


_STEPWISE = "the binomial formula against the distribution built up one trial after another"


def _binomial(rng: Rng, low: int, high: int) -> tuple[_Trial, int]:
    trial, n = _trial(rng), rng.randint(low, high)
    if trial.chance.denominator**n > 10**7:
        raise Retry
    return trial, n


def _exactly_k(rng: Rng) -> Draft:
    """Given n trials with probability p; asked: exactly k: C(n, k) p^k (1 - p)^(n - k)."""
    trial, n = _binomial(rng, 3, 8)
    k = rng.randint(1, n - 1)
    answer = _pmf(n, k, trial.chance)

    def verify() -> str:
        equal(answer, trials([trial.chance] * n)[k])
        return _STEPWISE

    prompt = (
        f"{trial.many.format(n=n)} What is the probability that the number of {trial.noun}s that "
        f"{trial.more} is exactly {k}?"
    )
    return probability(prompt, answer, verify)


def _some_success(rng: Rng) -> Draft:
    """Given n trials with probability p; asked: at least one success: 1 - (1 - p)^n."""
    trial, n = _binomial(rng, 3, 7)
    answer = 1 - (1 - trial.chance) ** n

    def verify() -> str:
        equal(answer, sum(trials([trial.chance] * n)[1:]))
        return "one minus the probability of none against the sum over all other numbers"

    prompt = (
        f"{trial.many.format(n=n)} What is the probability that at least one {trial.noun} "
        f"{trial.one}?"
    )
    return probability(prompt, answer, verify)


def _one_at_most(rng: Rng) -> Draft:
    """Given n trials with probability p; asked: at most one success: two terms."""
    trial, n = _binomial(rng, 3, 7)
    answer = _pmf(n, 0, trial.chance) + _pmf(n, 1, trial.chance)

    def verify() -> str:
        equal(answer, sum(trials([trial.chance] * n)[:2]))
        return _STEPWISE

    prompt = (
        f"{trial.many.format(n=n)} What is the probability that the number of {trial.noun}s that "
        f"{trial.more} is at most 1?"
    )
    return probability(prompt, answer, verify)


def _in_a_range(rng: Rng, low: int, high: int, trial: _Trial, n: int, text: str) -> Draft:
    answer = sum((_pmf(n, k, trial.chance) for k in range(low, high + 1)), Fraction(0))

    def verify() -> str:
        equal(answer, sum(trials([trial.chance] * n)[low : high + 1]))
        return _STEPWISE

    prompt = (
        f"{trial.many.format(n=n)} What is the probability that the number of {trial.noun}s that "
        f"{trial.more} is {text}?"
    )
    return probability(prompt, answer, verify)


def _k_or_more(rng: Rng) -> Draft:
    """Given n trials with probability p; asked: at least k successes, k > 1: a sum of terms."""
    trial, n = _binomial(rng, 4, 8)
    k = rng.randint(2, n - 1)
    return _in_a_range(rng, k, n, trial, n, f"at least {k}")


def _from_j_to_k(rng: Rng) -> Draft:
    """Given n trials with probability p; asked: from j to k successes, both included: a sum."""
    trial, n = _binomial(rng, 5, 8)
    j = rng.randint(1, n - 2)
    k = rng.randint(j + 1, min(j + 2, n - 1))
    return _in_a_range(rng, j, k, trial, n, f"at least {j} and at most {k}")


def _most_likely(rng: Rng) -> Draft:
    """Given n trials with probability p; asked: the most likely count: floor((n + 1) p)."""
    trial, n = _trial(rng), rng.randint(7, 60)
    peak = (n + 1) * trial.chance
    if peak.denominator == 1 or peak < 1:
        raise Retry  # two counts would be equally likely, or none would be the most likely one
    answer = math.floor(peak)

    def verify() -> str:
        good, all_ = trial.chance.numerator, trial.chance.denominator
        weights = [math.comb(n, k) * good**k * (all_ - good) ** (n - k) for k in range(n + 1)]
        equal(sum(weights), all_**n)
        best = [k for k in range(n + 1) if weights[k] == max(weights)]
        holds(best == [answer], "one count alone is the most likely")
        return "the whole part of (n + 1)p against a comparison of all the probabilities"

    prompt = (
        f"{trial.many.format(n=n)} What is the most probable number of {trial.noun}s that "
        f"{trial.more}?"
    )
    return number(prompt, answer, verify)


def _from_mean_and_variance(rng: Rng) -> Draft:
    """Given np and np(1 - p); asked: n, or P(X = k): p = 1 - variance/mean, n = mean/p."""
    p = rng.choice([Fraction(a, b) for a, b in ((1, 3), (2, 3), (1, 4), (3, 4), (1, 5), (2, 5),
                                                (3, 5), (4, 5), (1, 2))])  # fmt: skip
    n = p.denominator * rng.randint(1, 12)
    mean, variance = n * p, n * p * (1 - p)
    few = 3 <= n <= 6
    if n < 3 or variance.denominator not in {1, 2, 4, 5, 25}:
        raise Retry
    k = rng.randint(1, n - 1)
    found = 1 - variance / mean
    answer = _pmf(n, k, found) if few else mean / found

    def verify() -> str:
        table = dict(enumerate(trials([p] * n)))
        equal(moments(table)[0], mean)
        equal(moments(table)[1], variance)
        equal(answer, table[k] if few else n)
        return "the equations for np and np(1 - p) against the moments summed over the counts"

    start = (
        "The number of successes in $n$ independent trials with the same probability of success "
        f"in each trial has a mean of {decimal(mean)} and a variance of {decimal(variance)}."
    )
    if few:
        prompt = f"{start} What is the probability of exactly {k} "
        prompt += "success?" if k == 1 else "successes?"
        return probability(prompt, answer, verify)
    return number(f"{start} What is the number $n$ of trials?", answer, verify)


def _least_trials(rng: Rng) -> Draft:
    """Given p and a goal; asked: the least n with 1 - (1 - p)^n at least the goal: logarithms."""
    trial = _trial(rng)
    goal = rng.choice((Fraction(4, 5), Fraction(9, 10), Fraction(19, 20), Fraction(99, 100)))
    bad = 1 - trial.chance
    ratio = math.log(1 - goal) / math.log(bad)
    answer = math.ceil(ratio)
    if answer < 3 or abs(ratio - round(ratio)) < 0.01:
        raise Retry

    def verify() -> str:
        n, missed = 0, Fraction(1)
        while 1 - missed < goal:
            n, missed = n + 1, missed * bad
        equal(answer, n)
        return "the inequality solved with logarithms against one trial more until it holds"

    text = trial.many.format(n="$n$")
    prompt = (
        f"{text} What is the least number $n$ for which the probability that at least one "
        f"{trial.noun} {trial.one} is at least {decimal(goal)}?"
    )
    return number(prompt, answer, verify)


def _series_of_games(rng: Rng) -> Draft:
    """Given the chance to win a game; asked: to win a series: sum of C(w - 1 + j, j) p^w q^j."""
    wins, p = rng.randint(2, 4), _parts(rng, 1, 9, 10)
    if p == _HALF:
        raise Retry
    if wins == 4:
        p = rng.choice((Fraction(1, 3), Fraction(2, 3), Fraction(2, 5), Fraction(3, 5)))
    answer = sum(
        (math.comb(wins - 1 + j, j) * p**wins * (1 - p) ** j for j in range(wins)), Fraction(0)
    )

    def verify() -> str:
        # As if all 2w - 1 games were played: the winner of the series has won most of them.
        equal(answer, sum(trials([p] * (2 * wins - 1))[wins:]))
        return "a sum over the length of the series against all games played to the end"

    chance = decimal(p) if p.denominator in {5, 10} else f"$\\frac{{{p.numerator}}}{{3}}$"
    prompt = (
        f"Anna and Ben play games against each other until one of them has won {word(wins)} games; "
        f"that player wins the match. Anna wins each game with probability {chance}, independently "
        "of the other games, and no game is a draw. What is the probability that Anna wins the "
        "match?"
    )
    return probability(prompt, answer, verify)


def _as_many_heads(rng: Rng) -> Draft:
    """Given tosses of two people; asked: equally many heads: C(m + n, n)/2^(m + n), or more."""
    m, n = rng.randint(2, 7), rng.randint(2, 7)
    more = rng.chance(1, 2)
    if more and m == n + 1:
        # Then it is always 1/2.
        raise Retry
    apart = range(1, m + 1) if more else range(1)
    ways = sum(math.comb(m + n, n + d) for d in apart)
    answer = Fraction(ways, 2 ** (m + n))

    def verify() -> str:
        first, second = trials([_HALF] * m), trials([_HALF] * n)
        pairs = product(enumerate(first), enumerate(second))
        good = [p * q for (i, p), (j, q) in pairs if (i > j if more else i == j)]
        equal(answer, sum(good))
        return "heads of one with tails of the other against a sum over both numbers of heads"

    asked = "more heads than Ben" if more else "exactly as many heads as Ben"
    prompt = (
        f"Anna tosses a fair coin {m} times, and Ben tosses a fair coin {n} times. All tosses are "
        f"independent. What is the probability that Anna gets {asked}?"
    )
    return probability(prompt, answer, verify)


def _rounds(rng: Rng) -> Draft:
    """Given rounds of tosses; asked: k rounds without tails: a binomial within a binomial."""
    tosses, rounds = rng.randint(2, 3), rng.randint(3, 6)
    k = rng.randint(1, rounds - 1)
    some = rng.chance(1, 2)
    p = 1 - _HALF**tosses if some else _HALF**tosses
    answer = _pmf(rounds, k, p)

    def verify() -> str:
        # All rounds as rows of equally likely results, one round after another.
        rows = list(product((0, 1), repeat=tosses))
        ways = [1] + [0] * rounds
        for _ in range(rounds):
            after = [0] * (rounds + 1)
            for before, count in enumerate(ways):
                for row in rows:
                    good = any(row) if some else all(row)
                    if count:
                        after[before + good] += count
            ways = after
        equal(answer, Fraction(ways[k], sum(ways)))
        return "the binomial formula used twice against a count of all rows of tosses"

    what = "at least one head" if some else "only heads"
    prompt = (
        f"In each round of a game, a fair coin is tossed {times(tosses)}. The game has "
        f"{rounds} rounds, and all tosses are independent. What is the probability that there "
        f"{'is' if k == 1 else 'are'} exactly {k} {'round' if k == 1 else 'rounds'} with {what}?"
    )
    return probability(prompt, answer, verify)


def _given_a_success(rng: Rng) -> Draft:
    """Given at least one success in n trials; asked: exactly k: a term over 1 - (1 - p)^n."""
    trial, n = _binomial(rng, 3, 6)
    k = rng.randint(1, n - 1)
    answer = _pmf(n, k, trial.chance) / (1 - (1 - trial.chance) ** n)

    def verify() -> str:
        found = trials([trial.chance] * n)
        equal(answer, found[k] / sum(found[1:]))
        return _STEPWISE

    prompt = (
        f"{trial.many.format(n=n)} Given that at least one {trial.noun} {trial.one}, what is the "
        f"probability that the number of {trial.noun}s that {trial.more} is exactly {k}?"
    )
    return probability(prompt, answer, verify)


@statistics_template(SUBJECT, "binomial_probabilities")
def binomial_probabilities(rng: Rng, level: int) -> Draft:
    """Probabilities for the number of successes in independent trials."""
    return drawn(
        rng,
        {
            1: (_exactly_k, _some_success, _one_at_most),
            2: (_k_or_more, _from_j_to_k, _most_likely, _from_mean_and_variance),
            3: (_least_trials, _series_of_games, _as_many_heads, _rounds, _given_a_success),
        }[level],
    )


# --------------------------------------------------------------------------
# Expected values
# --------------------------------------------------------------------------


def _variable(rng: Rng, count: int, low: int = -4, high: int = 12) -> Table:
    """Draw a variable with some whole values and probabilities in twentieths."""
    values = sorted(rng.sample(range(low, high + 1), count))
    return dict(zip(values, _uneven(rng, count), strict=True))


def _taken(table: Table, name: str = "X") -> str:
    return (
        f"The random variable ${name}$ takes the values {listed(table)} with probabilities "
        f"{listed(table.values())}, in this order."
    )


def _tickets(table: Table) -> list[Any]:
    """Return equally likely tickets with the values of a variable, for a count by hand."""
    size = math.lcm(*(chance.denominator for chance in table.values()))
    return [value for value, chance in table.items() for _ in range(int(chance * size))]


def _mean_of(tickets: Sequence[Any]) -> Fraction:
    return Fraction(sum(tickets)) / len(tickets)


_BY_TICKETS = "the sum of values times probabilities against the mean of equally likely tickets"


def _mean_of_a_table(rng: Rng) -> Draft:
    """Given values and probabilities; asked: the mean: the sum of x p(x)."""
    table = _variable(rng, rng.randint(3, 5))
    answer = moments(table)[0]

    def verify() -> str:
        equal(answer, _mean_of(_tickets(table)))
        return _BY_TICKETS

    return number(f"{_taken(table)} What is the expected value of $X$?", answer, verify)


def _mean_of_a_square(rng: Rng) -> Draft:
    """Given values and probabilities; asked: the mean of X^2, or of a X^2: the sum of g(x) p(x)."""
    table = _variable(rng, rng.randint(3, 4), -4, 8)
    if min(table) >= 0:
        raise Retry
    answer = sum((value**2 * chance for value, chance in table.items()), Fraction(0))

    def verify() -> str:
        equal(answer, _mean_of([value**2 for value in _tickets(table)]))
        return _BY_TICKETS

    return number(f"{_taken(table)} What is the expected value of $X^2$?", answer, verify)


def _points_of_a_die(rng: Rng) -> Draft:
    """Given the points for the numbers of a die; asked: the expected number of points."""
    six = rng.randint(1, 2)
    some = rng.randint(1, 4 - six)
    best, good = rng.randint(6, 20), rng.randint(2, 5)
    none = 6 - six - some
    answer = Fraction(best * six + good * some, 6)

    def verify() -> str:
        points = [best if face > 6 - six else good if face > none else 0 for face in range(1, 7)]
        equal(answer, _mean_of(points))
        return _BY_TICKETS

    prompt = (
        f"In a game a fair six-sided die is rolled once. The player gets {best} points if the die "
        f"shows {_shows(7 - six, 6)}, {good} points if it shows {_shows(none + 1, 6 - six)}, and 0 "
        "points otherwise. What is the expected number of points?"
    )
    return number(prompt, answer, verify)


def _variance_of_a_table(rng: Rng) -> Draft:
    """Given values and probabilities; asked: the variance: E(X^2) - E(X)^2."""
    table = _variable(rng, rng.randint(3, 4), -3, 9)
    first = sum((value * chance for value, chance in table.items()), Fraction(0))
    answer = sum((value**2 * chance for value, chance in table.items()), Fraction(0)) - first**2

    def verify() -> str:
        # Half the mean squared difference of two independent copies.
        pairs = combined(table, table, lambda one, other: Fraction((one - other) ** 2, 2))
        equal(answer, sum((value * chance for value, chance in pairs.items()), Fraction(0)))
        return "E(X²) − E(X)² against half the mean squared difference of two copies"

    return number(f"{_taken(table)} What is the variance of $X$?", answer, verify)


def _missing_chance(rng: Rng) -> Draft:
    """Given the mean and two unknown probabilities; asked: one of them: two linear equations."""
    table = _variable(rng, 4, 0, 12)
    (a, p), (b, q), (c, r), (d, s) = rng.shuffled(list(table.items()))
    mean = moments(table)[0]
    # p + q and a p + b q are known.
    left, weight = 1 - r - s, mean - c * r - d * s
    answer = (weight - b * left) / (a - b)
    if p == q:
        raise Retry

    def verify() -> str:
        found = {a: answer, b: left - answer, c: r, d: s}
        holds(min(found.values()) > 0, "each probability is above zero")
        equal(moments(found)[0], mean)
        return "two linear equations against the mean of the variable with the found probability"

    prompt = (
        f"The random variable $X$ takes only the values {listed(sorted(table))}. It is known that "
        f"$P(X = {c}) = {decimal(r)}$, that $P(X = {d}) = {decimal(s)}$ and that the expected "
        f"value of $X$ is {decimal(mean)}. What is $P(X = {a})$?"
    )
    return probability(prompt, answer, verify)


def _missing_value(rng: Rng) -> Draft:
    """Given the mean and one unknown value; asked: this value: a linear equation."""
    table = _variable(rng, rng.randint(3, 4), -3, 15)
    values = rng.shuffled(list(table))
    unknown, known = values[0], sorted(values[1:])
    mean = moments(table)[0]
    answer = (mean - sum((v * table[v] for v in known), Fraction(0))) / table[unknown]

    def verify() -> str:
        equal(moments({**{v: table[v] for v in known}, answer: table[unknown]})[0], mean)
        return "a linear equation against the mean of the variable with the found value"

    chances = [table[value] for value in (*known, unknown)]
    prompt = (
        f"The random variable $X$ takes the values {joined([*map(given, known), '$a$'])} with "
        f"probabilities {listed(chances)}, in this order. The expected value of $X$ is "
        f"{given(mean)}. What is the number $a$?"
    )
    return number(prompt, answer, verify)


def _fair_price(rng: Rng) -> Draft:
    """Given the prizes of a lottery; asked: the fair price of a ticket: the expected prize."""
    tickets = rng.choice((100, 200, 400, 500, 1000))
    first = tickets // rng.choice((2, 4, 5))
    second, third = first // rng.choice((2, 5)), rng.randint(2, 10)
    if third >= second:
        raise Retry  # the prize of the many tickets is the smallest one
    few, many = rng.randint(2, 5), tickets // rng.choice((10, 20, 25))
    answer = Fraction(first + few * second + many * third, tickets)

    def verify() -> str:
        prizes = [first] + [second] * few + [third] * many
        prizes += [0] * (tickets - len(prizes))
        equal(sum(prize - answer for prize in prizes), 0)
        return "the expected prize against a zero balance over all the tickets"

    prompt = (
        f"A lottery has {tickets} tickets. One ticket wins {first} points, {few} other tickets win "
        f"{second} points each, {many} further tickets win {third} points each, and the remaining "
        "tickets win nothing. A player buys one ticket, chosen at random, and pays for it in "
        "points. For which price, in points, is the expected net gain of the player equal to 0?"
    )
    return number(prompt, answer, verify)


def _mean_of_a_polynomial(rng: Rng) -> Draft:
    """Given values and probabilities; asked: the mean of a X^2 + b X, or of |X - c|."""
    table = _variable(rng, rng.randint(3, 4), -3, 8)
    first = sum((value * chance for value, chance in table.items()), Fraction(0))
    second = sum((value**2 * chance for value, chance in table.items()), Fraction(0))
    a, b = rng.randint(2, 4), rng.nonzero(-6, 6)
    answer = a * second + b * first

    def verify() -> str:
        equal(answer, _mean_of([a * value**2 + b * value for value in _tickets(table)]))
        return "a E(X²) + b E(X) against the mean of the function over equally likely tickets"

    sign = "-" if b < 0 else "+"
    factor = "" if abs(b) == 1 else str(abs(b))
    prompt = f"{_taken(table)} What is the expected value of ${a} X^2 {sign} {factor} X$?"
    return number(prompt.replace("  ", " "), answer, verify)


_LARGER = "the larger of the two numbers (their common value if they are equal)"
_SMALLER = "the smaller of the two numbers (their common value if they are equal)"
_GAP = "the absolute value of the difference of the two numbers"


def _two_dice_with_n(rng: Rng) -> Draft:
    """Given two fair dice with n sides; asked: the mean of the larger, smaller or difference."""
    n = rng.choice((4, 5, 6, 7, 8, 9, 10, 12, 16, 20))
    kind = rng.below(3)
    larger = Fraction((n + 1) * (4 * n - 1), 6 * n)
    answer = (larger, n + 1 - larger, Fraction(n * n - 1, 3 * n))[kind]

    def verify() -> str:
        rolls = list(product(range(1, n + 1), repeat=2))
        rule = (max, min, lambda roll: abs(roll[0] - roll[1]))[kind]
        equal(answer, _mean_of([rule(roll) for roll in rolls]))
        return "a closed formula against the mean over a list of all the rolls"

    prompt = (
        f"Two fair dice are rolled. Each die has {n} sides with the numbers from 1 to {n}. What is "
        f"the expected value of {(_LARGER, _SMALLER, _GAP)[kind]}?"
    )
    return number(prompt, answer, verify)


def _chances_from_moments(rng: Rng) -> Draft:
    """Given three values, the mean and the variance; asked: a probability: linear equations."""
    table = _variable(rng, 3, 0, 8)
    mean, variance = moments(table)
    if variance.denominator > 100 or len(set(table.values())) < 2:
        raise Retry
    a, b, c = rng.shuffled(list(table))
    second = variance + mean**2
    # The mean of (X - b)(X - c) holds only the probability of a.
    answer = (second - (b + c) * mean + b * c) / ((a - b) * (a - c))

    def verify() -> str:
        rows = sp.Matrix([[1, 1, 1], [a, b, c], [a * a, b * b, c * c]])
        right = sp.Matrix([1, rational(mean), rational(second)])
        solved = list(rows.LUsolve(right))
        equal(answer, solved[0])
        holds(min(solved) > 0, "each probability is above zero")
        return "the mean of (X − b)(X − c) against three linear equations"

    prompt = (
        f"The random variable $X$ takes only the values {listed(sorted(table))}. Its expected "
        f"value is {decimal(mean)}, and its variance is {decimal(variance)}. What is $P(X = {a})$?"
    )
    return probability(prompt, answer, verify)


def _empty_boxes(rng: Rng) -> Draft:
    """Given n balls thrown into k boxes; asked: the expected empty boxes: k(1 - 1/k)^n."""
    k, n = rng.randint(3, 6), rng.randint(3, 6)
    empty = rng.chance(1, 2)
    missed = k * Fraction(k - 1, k) ** n
    answer = missed if empty else k - missed

    def verify() -> str:
        # How many boxes hold a ball, after one ball more each time.
        held: Table = {0: Fraction(1)}
        for _ in range(n):
            after: Table = {}
            for full, chance in held.items():
                old = Fraction(full, k)
                after[full] = after.get(full, Fraction(0)) + chance * old
                after[full + 1] = after.get(full + 1, Fraction(0)) + chance * (1 - old)
            held = after
        found = sum((full * chance for full, chance in held.items()), Fraction(0))
        equal(answer, k - found if empty else found)
        return "the sum of the chances of each box against the distribution of the full boxes"

    prompt = (
        f"{word(n).capitalize()} balls are thrown into {k} boxes. Each ball lands in each box with "
        "the same probability, independently of the other balls, and a box can hold any number of "
        "balls. What is the expected number of boxes that "
        f"{'stay empty' if empty else 'hold at least one ball'}?"
    )
    return number(prompt, answer, verify)


def _draws_to_the_first(rng: Rng) -> Draft:
    """Given an urn; asked: expected draws without replacement to the first red: (N + 1)/(r + 1)."""
    red, blue = rng.randint(2, 5), rng.randint(3, 9)
    size = red + blue
    answer = Fraction(size + 1, red + 1)

    def verify() -> str:
        places = [found[0] for found in combinations(range(1, size + 1), red)]
        equal(answer, _mean_of(places))
        return "(N + 1)/(r + 1) against the mean over a list of the places of the red balls"

    prompt = (
        f"{_urn((red, blue))} Balls are drawn at random, one after another and without "
        "replacement, until a red ball is drawn. What is the expected number of draws, the draw "
        "of the red ball included?"
    )
    return number(prompt, answer, verify)


def _keep_or_roll(rng: Rng) -> Draft:
    """Given a die that may be rolled again; asked: the best expected score: keep above the mean."""
    n, rolls = rng.choice((4, 5, 6, 8, 10, 12, 16, 20)), rng.randint(2, 3)
    answer = Fraction(n + 1, 2)
    for _ in range(rolls - 1):
        answer = Fraction(sum(max(Fraction(face), answer) for face in range(1, n + 1)), n)

    def verify() -> str:
        # Every plan that keeps a number from a limit on, with a limit for each roll but the last.
        best = Fraction(0)
        for limits in product(range(1, n + 1), repeat=rolls - 1):
            value = Fraction(n + 1, 2)
            for limit in limits:
                kept = sum(range(limit, n + 1))
                value = (kept + (limit - 1) * value) / n
            best = max(best, value)
        equal(answer, best)
        return "a calculation back from the last roll against a search of all the plans"

    prompt = (
        f"A fair die has {n} sides with the numbers from 1 to {n}. A player rolls it at most "
        f"{times(rolls)}. After each roll but the {'second' if rolls == 2 else 'third'} the "
        "player sees the number and may stop or roll again. The score is the number shown by the "
        "last roll that was made. The player decides so that the expected score is as large as "
        "possible. What is this expected score?"
    )
    return number(prompt, answer, verify)


@statistics_template(SUBJECT, "expected_values")
def expected_values(rng: Rng, level: int) -> Draft:
    """Means and variances of variables with a few values, and the values of games."""
    return drawn(
        rng,
        {
            1: (_mean_of_a_table, _mean_of_a_square, _points_of_a_die),
            2: (
                _variance_of_a_table,
                _missing_chance,
                _missing_value,
                _fair_price,
                _mean_of_a_polynomial,
            ),
            3: (
                _two_dice_with_n,
                _chances_from_moments,
                _empty_boxes,
                _draws_to_the_first,
                _keep_or_roll,
            ),
        }[level],
    )


# --------------------------------------------------------------------------
# Waiting times
# --------------------------------------------------------------------------


def _waiting(chance: Fraction, count: int) -> list[Fraction]:
    """Return the probabilities that the first success comes at trial 1, 2, ..., by a tree."""
    found, open_ = [Fraction(0)], Fraction(1)
    for _ in range(count):
        found.append(open_ * chance)
        open_ -= found[-1]
    return found


_BY_TREE = "a power of 1 − p against the tree of the trials, one after another"


def _first_at(rng: Rng) -> Draft:
    """Given p; asked: the first success comes at trial k: (1 - p)^(k - 1) p."""
    trial, k = _trial(rng), rng.randint(2, 6)
    answer = (1 - trial.chance) ** (k - 1) * trial.chance

    def verify() -> str:
        equal(answer, _waiting(trial.chance, k)[k])
        return _BY_TREE

    prompt = (
        f"{trial.endless} What is the probability that {trial.noun} number {k} is the first "
        f"{trial.noun} that {trial.one}?"
    )
    return probability(prompt, answer, verify)


def _none_so_far(rng: Rng) -> Draft:
    """Given p; asked: no success in the first k trials: (1 - p)^k."""
    trial, k = _trial(rng), rng.randint(2, 6)
    answer = (1 - trial.chance) ** k

    def verify() -> str:
        equal(answer, 1 - sum(_waiting(trial.chance, k)))
        return _BY_TREE

    prompt = (
        f"{trial.endless} What is the probability that none of the first {k} {trial.noun}s "
        f"{trial.one}?"
    )
    return probability(prompt, answer, verify)


def _expected_wait(rng: Rng) -> Draft:
    """Given p; asked: the expected number of trials to the first success: 1/p."""
    trial = _trial(rng)
    answer = 1 / trial.chance

    def verify() -> str:
        bad = mpf(1 - trial.chance)
        nearly(answer, endless(lambda k: bad**k))
        return "1/p against the sum of the probabilities of more than 0, 1, 2, ... trials"

    prompt = (
        f"{trial.endless} What is the expected number of {trial.noun}s up to and including the "
        f"first {trial.noun} that {trial.one}?"
    )
    return number(prompt, answer, verify)


def _by_trial(rng: Rng) -> Draft:
    """Given p; asked: the first success comes at trial k or before: 1 - (1 - p)^k."""
    trial, k = _trial(rng), rng.randint(2, 5)
    answer = 1 - (1 - trial.chance) ** k

    def verify() -> str:
        equal(answer, sum(_waiting(trial.chance, k)))
        return _BY_TREE

    prompt = (
        f"{trial.endless} What is the probability that the first {trial.noun} that {trial.one} is "
        f"among the first {k} {trial.noun}s?"
    )
    return probability(prompt, answer, verify)


def _nth_at(rng: Rng) -> Draft:
    """Given p; asked: the r-th success comes at trial k: C(k - 1, r - 1) p^r (1 - p)^(k - r)."""
    trial, r = _trial(rng), rng.randint(2, 3)
    k = rng.randint(r + 1, r + 4)
    p = trial.chance
    answer = math.comb(k - 1, r - 1) * p**r * (1 - p) ** (k - r)

    def verify() -> str:
        equal(answer, trials([p] * (k - 1))[r - 1] * p)
        # The same from all rows of trials with a success at the end.
        rows = total(patterns([p] * k), lambda row: row[-1] and sum(row) == r)
        equal(answer, rows)
        return "the formula with a binomial coefficient against the sum over all rows of trials"

    prompt = (
        f"{trial.endless} What is the probability that {trial.noun} number {k} is the "
        f"{('second', 'third')[r - 2]} {trial.noun} that {trial.one}?"
    )
    return probability(prompt, answer, verify)


def _expected_nth(rng: Rng) -> Draft:
    """Given p; asked: the expected number of trials to the r-th success: r/p."""
    trial, r = _trial(rng), rng.randint(2, 6)
    p = trial.chance
    answer = r / p

    def verify() -> str:
        good, bad = mpf(p), mpf(1 - p)
        nearly(answer, endless(lambda k: k * math.comb(k - 1, r - 1) * good**r * bad ** (k - r), r))
        return "r/p against the sum over all numbers of trials"

    prompt = (
        f"{trial.endless} What is the expected number of {trial.noun}s until there have been "
        f"{word(r)} {trial.noun}s that {trial.more}, the last of these {word(r)} {trial.noun}s "
        "included?"
    )
    return number(prompt, answer, verify)


def _still_waiting(rng: Rng) -> Draft:
    """Given no success in j trials; asked: none in the first k > j: (1 - p)^(k - j)."""
    trial, j, more = _trial(rng), rng.randint(2, 6), rng.randint(2, 5)
    good = rng.chance(1, 2)
    none = (1 - trial.chance) ** more
    answer = 1 - none if good else none

    def verify() -> str:
        found = _waiting(trial.chance, j + more)
        still = 1 - sum(found[: j + 1])
        inside = sum(found[j + 1 :])
        equal(answer, inside / still if good else 1 - inside / still)
        return "independent trials against the quotient of two probabilities from the start"

    asked = (
        f"at least one of the first {j + more} {trial.noun}s {trial.one}"
        if good
        else f"none of the first {j + more} {trial.noun}s {trial.one}"
    )
    prompt = (
        f"{trial.endless} Given that none of the first {j} {trial.noun}s {trial.one}, what is the "
        f"probability that {asked}?"
    )
    return probability(prompt, answer, verify)


def _both_outcomes(rng: Rng) -> Draft:
    """Given two outcomes with p + q = 1; asked: expected trials until both: 1/p + 1/q - 1."""
    trial = _trial(rng)
    p = trial.chance
    if p == _HALF:
        raise Retry
    answer = 1 / p + 1 / (1 - p) - 1

    def verify() -> str:
        good, bad = mpf(p), mpf(1 - p)
        # After k > 0 trials an outcome is still missing if all of them went one way.
        nearly(answer, 1 + endless(lambda k: good**k + bad**k, 1))
        return "a first trial and a wait for the other outcome against a sum over the trials"

    rest = "is not" if trial.one.startswith("is ") else "does not"
    prompt = (
        f"{trial.endless} This goes on until there has been at least one {trial.noun} that "
        f"{trial.one} and at least one that {rest}. What is the expected number of {trial.noun}s?"
    )
    return number(prompt, answer, verify)


def _wait_for_all(chances: Sequence[Fraction]) -> Fraction:
    """Return the expected trials until each outcome has appeared, from the sets still missing."""

    def wait(missing: tuple[Fraction, ...]) -> Fraction:
        if not missing:
            return Fraction(0)
        found = Fraction(1)
        for k, chance in enumerate(missing):
            found += chance * wait(missing[:k] + missing[k + 1 :])
        return found / sum(missing)

    return wait(tuple(chances))


def _three_outcomes(rng: Rng) -> Draft:
    """Given a wheel with three outcomes; asked: expected spins until each: inclusion-exclusion."""
    size = rng.randint(4, 12)
    parts = [rng.randint(1, 6) for _ in range(3)]
    if sum(parts) != size or len(set(parts)) == 1:
        raise Retry
    chances = [Fraction(part, size) for part in parts]
    answer = sum((1 / p for p in chances), Fraction(0)) + 1
    answer -= sum((1 / (p + q) for p, q in combinations(chances, 2)), Fraction(0))

    def verify() -> str:
        equal(answer, _wait_for_all(chances))
        return "inclusion and exclusion against equations for the outcomes that are missing"

    named = joined([
        f"{word(part)} {'is' if part == 1 else 'are'} {colour}"
        for part, colour in zip(parts, _COLOURS, strict=True)
    ])
    prompt = (
        f"A wheel has {size} equal sectors, of which {named}. The wheel is spun again and again, "
        "and at each spin each sector comes up with the same probability, independently of the "
        "other spins. What is the expected number of spins until each of the three colours has "
        "come up at least once?"
    )
    return number(prompt, answer, verify)


def _every_number(rng: Rng) -> Draft:
    """Given a die with n sides; asked: expected rolls until k numbers: a sum of n/(n - j)."""
    n = rng.randint(3, 9)
    k = rng.randint(3, n)
    answer = sum((Fraction(n, n - seen) for seen in range(k)), Fraction(0))

    def verify() -> str:
        # The chance that fewer than k numbers have appeared, roll after roll.
        states = [mp.mpf(1)] + [mp.mpf(0)] * k

        def open_after(_: int) -> Any:
            still = mp.fsum(states[:k])
            after = [states[0] * 0] * (k + 1)
            for seen in range(k):
                after[seen] += states[seen] * seen / n
                after[seen + 1] += states[seen] * (n - seen) / n
            states[:] = after
            return still

        nearly(answer, endless(open_after))
        return "a sum of waiting times against the distribution of the numbers seen, roll by roll"

    what = f"all {n} numbers have" if k == n else f"{word(k)} different numbers have"
    prompt = (
        f"A fair die has {n} sides with the numbers from 1 to {n}. It is rolled again and again. "
        f"What is the expected number of rolls until {what} appeared?"
    )
    return number(prompt, answer, verify)


def _taking_turns(rng: Rng) -> Draft:
    """Given two players in turn; asked: the first to start wins: p/(1 - (1 - p)(1 - q))."""
    p, q = _parts(rng, 1, 9, 10), _parts(rng, 1, 9, 10)
    if p == q:
        raise Retry
    first = rng.chance(1, 2)
    round_ = 1 - (1 - p) * (1 - q)
    answer = p / round_ if first else (1 - p) * q / round_

    def verify() -> str:
        bad = mpf(1 - p) * mpf(1 - q)
        good = mpf(p) if first else mpf(1 - p) * mpf(q)
        nearly(answer, endless(lambda k: good * bad**k))
        return "an equation for the first round against the sum over all rounds"

    prompt = (
        "Anna and Ben shoot at a target in turn, and Anna shoots first. The first to hit the "
        f"target wins. Anna hits with probability {decimal(p)} at each shot, and Ben with "
        f"probability {decimal(q)}, and all shots are independent. What is the probability that "
        f"{'Anna' if first else 'Ben'} wins?"
    )
    return probability(prompt, answer, verify)


def _two_in_a_row(rng: Rng) -> Draft:
    """Given p; asked: expected trials until r successes in a row: 1/p + 1/p^2 + ..."""
    trial, r = _trial(rng), rng.randint(2, 3)
    p = trial.chance
    answer = sum((1 / p**k for k in range(1, r + 1)), Fraction(0))
    if answer > 300:
        raise Retry

    def verify() -> str:
        # E(k) = 1 + p E(k + 1) + (1 - p) E(0) after a run of k successes, and E(r) = 0.
        rows = sp.zeros(r, r)
        for k in range(r):
            rows[k, k] += 1
            rows[k, 0] -= rational(1 - p)
            if k + 1 < r:
                rows[k, k + 1] -= rational(p)
        equal(answer, rows.LUsolve(sp.ones(r, 1))[0])
        return "a sum of powers of 1/p against linear equations for the length of the run"

    prompt = (
        f"{trial.endless} What is the expected number of {trial.noun}s until, for the first time, "
        f"{word(r)} {trial.noun}s in a row {trial.more}, the last of these "
        f"{word(r)} {trial.noun}s included?"
    )
    return number(prompt, answer, verify)


def _even_trial(rng: Rng) -> Draft:
    """Given p; asked: the first success at an even, or an odd, trial: (1 - p)/(2 - p)."""
    trial = _trial(rng)
    p = trial.chance
    even = rng.chance(1, 2)
    answer = (1 - p) / (2 - p) if even else 1 / (2 - p)

    def verify() -> str:
        good, bad = mpf(p), mpf(1 - p)
        nearly(answer, endless(lambda k: good * bad ** (2 * k + (1 if even else 0))))
        return "a geometric series in closed form against the sum over the trials"

    prompt = (
        f"{trial.endless} The {trial.noun}s are numbered 1, 2, 3 and so on. What is the "
        f"probability that the first {trial.noun} that {trial.one} has an "
        f"{'even' if even else 'odd'} place in this numbering?"
    )
    return probability(prompt, answer, verify)


@statistics_template(SUBJECT, "waiting_times")
def waiting_times(rng: Rng, level: int) -> Draft:
    """How many independent trials it takes until something has happened."""
    return drawn(
        rng,
        {
            1: (_first_at, _none_so_far, _expected_wait, _by_trial),
            2: (_nth_at, _expected_nth, _still_waiting, _both_outcomes),
            3: (_three_outcomes, _every_number, _taking_turns, _two_in_a_row, _even_trial),
        }[level],
    )


# --------------------------------------------------------------------------
# Poisson probabilities
# --------------------------------------------------------------------------


def _weight(mean: Fraction, k: int) -> Any:
    """Return m^k/k!, the probability of k without the factor exp(-m)."""
    return rational(mean**k / math.factorial(k))


def _poisson(mean: Fraction, low: int, high: int) -> Any:
    """Return the exact probability of a count from low to high."""
    return sp.exp(-rational(mean)) * sum(_weight(mean, k) for k in range(low, high + 1))


def _arrived(mean: Any, count: int) -> Any:
    """Return the probability of at least a count: the last of them comes before the end.

    The time of arrival number k has the density t^(k - 1) exp(-t)/(k - 1)!.
    """
    if count == 0:
        return mp.mpf(1)
    below = mp.factorial(count - 1)
    middle = mpf(mean) / 2
    return integral(lambda t: t ** (count - 1) * mp.exp(-t) / below, 0, middle, mean)


_BY_ARRIVALS = "the Poisson formula against integrals over the time of an arrival"

_COUNTS = (
    ("calls", "The number of calls that an office receives in an hour"),
    ("goals", "The number of goals in a match"),
    ("errors", "The number of errors on a page"),
    ("cars", "The number of cars that pass a house in a minute"),
    ("storms", "The number of storms in a year"),
    ("flaws", "The number of flaws in a sheet of glass"),
)


def _rate(rng: Rng, top: int = 6, parts: int = 2) -> Fraction:
    """Draw the mean of a count: a whole number or a half, or a finer part, above zero."""
    return Fraction(rng.randint(1, parts * top), parts)


def _count_text(rng: Rng, mean: Fraction) -> tuple[str, str]:
    noun, what = rng.choice(_COUNTS)
    return noun, f"{what} has a Poisson distribution with mean {decimal(mean)}."


def _of_a_count(
    rng: Rng, low: int, high: int | None, asked: str, mean: Fraction | None = None
) -> Draft:
    """Return a question on a count from low to high, or from low on."""
    mean = _rate(rng) if mean is None else mean
    noun, text = _count_text(rng, mean)
    answer = 1 - _poisson(mean, 0, low - 1) if high is None else _poisson(mean, low, high)

    def verify() -> str:
        above = 0 if high is None else _arrived(mean, high + 1)
        nearly(answer, _arrived(mean, low) - above)
        return _BY_ARRIVALS

    prompt = f"{text} What is the probability that the number of {noun} is {asked}?"
    return probability(prompt, answer, verify)


def _exact_count(rng: Rng) -> Draft:
    """Given the mean m; asked: exactly k: m^k exp(-m)/k!."""
    k = rng.randint(1, 5)
    return _of_a_count(rng, k, k, f"exactly {k}")


def _any_count(rng: Rng) -> Draft:
    """Given the mean m; asked: at least one: 1 - exp(-m)."""
    # The answer stays short for any mean, so this kind takes its mean from more values.
    return _of_a_count(rng, 1, None, "at least 1", _rate(rng, 8, 5))


def _small_count(rng: Rng) -> Draft:
    """Given the mean m; asked: at most k: a sum of terms m^j exp(-m)/j!."""
    k = rng.randint(1, 3)
    return _of_a_count(rng, 0, k, f"at most {k}")


def _large_count(rng: Rng) -> Draft:
    """Given the mean m; asked: at least k, k > 1: one minus a sum of terms."""
    k = rng.randint(2, 4)
    return _of_a_count(rng, k, None, f"at least {k}")


def _other_time(rng: Rng) -> Draft:
    """Given a mean per hour; asked: exactly k, or none, in another time: the mean is m t."""
    rate, minutes = rng.randint(2, 12), rng.choice((10, 15, 20, 30, 40, 45, 90, 120))
    mean = Fraction(rate * minutes, 60)
    k = rng.randint(0, 4)
    if mean > 12 or mean.denominator > 3:
        raise Retry
    answer = _poisson(mean, k, k)

    def verify() -> str:
        nearly(answer, _arrived(mean, k) - _arrived(mean, k + 1))
        return "the Poisson formula with the mean of the new time against integrals over arrivals"

    asked = f"exactly {k} calls arrive" if k > 1 else "exactly 1 call arrives"
    if k == 0:
        asked = "no call arrives"
    prompt = (
        f"Calls arrive at an office as a Poisson process with a mean of {rate} calls per hour. "
        f"What is the probability that {asked} in a period of {minutes} minutes?"
    )
    return probability(prompt, answer, verify)


def _two_counts(rng: Rng) -> Draft:
    """Given two independent Poisson counts; asked: their sum is k: a Poisson count again."""
    first, second = _rate(rng, 4), _rate(rng, 4)
    k = rng.randint(1, 5)
    if first == second:
        raise Retry
    answer = _poisson(first + second, k, k)

    def verify() -> str:
        ways = sum(_weight(first, i) * _weight(second, k - i) for i in range(k + 1))
        nearly(answer, mpf(ways) * mp.exp(-mpf(first)) * mp.exp(-mpf(second)))
        return "the Poisson formula with the sum of the means against a sum over both counts"

    prompt = (
        "The random variables $X$ and $Y$ are independent. They have Poisson distributions with "
        f"means {decimal(first)} and {decimal(second)}, in this order. What is the probability "
        f"that $X + Y = {k}$?"
    )
    return probability(prompt, answer, verify)


def _mean_from_a_ratio(rng: Rng) -> Draft:
    """Given P(X = j) = c P(X = i); asked: the mean: a power of it is known."""
    mean = Fraction(rng.randint(2, 16), rng.choice((1, 2)))
    i = rng.randint(0, 3)
    j = i + rng.randint(1, 2)
    ratio = _weight(mean, j) / _weight(mean, i)
    if ratio == 1 or ratio.p > 200 or ratio.q > 12:
        raise Retry
    known = ratio * sp.Integer(math.factorial(j) // math.factorial(i))
    answer = known if j == i + 1 else sp.sqrt(known)

    def verify() -> str:
        found = [mpf(answer) ** k * mp.exp(-mpf(answer)) / mp.factorial(k) for k in (i, j)]
        nearly(found[1], mpf(ratio) * found[0])
        return "the solved equation for the mean against both probabilities with this mean"

    factor = f"{ratio.p}" if ratio.q == 1 else f"\\frac{{{ratio.p}}}{{{ratio.q}}}"
    prompt = (
        f"The random variable $X$ has a Poisson distribution with a mean above 0, and $P(X = {j}) "
        f"= {factor} \\cdot P(X = {i})$. What is the mean of $X$?"
    )
    return number(prompt, answer, verify)


def _part_of_a_total(rng: Rng) -> Draft:
    """Given two Poisson counts with a known sum; asked: one of them: a binomial probability."""
    first, second = Fraction(rng.randint(1, 6)), Fraction(rng.randint(1, 6))
    n = rng.randint(3, 6)
    k = rng.randint(1, n - 1)
    if first == second:
        raise Retry
    answer = _pmf(n, k, first / (first + second))

    def verify() -> str:
        ways = [_weight(first, i) * _weight(second, n - i) for i in range(n + 1)]
        equal(answer, ways[k] / sum(ways))
        return "a binomial probability against the quotient of Poisson probabilities"

    prompt = (
        "Two shops have independent numbers of customers in an hour, with Poisson distributions "
        f"with mean {decimal(first)} for shop A and mean {decimal(second)} for shop B. Given that "
        f"the two shops together have exactly {n} customers in an hour, what is the probability "
        f"that exactly {k} of them {'is' if k == 1 else 'are'} in shop A?"
    )
    return probability(prompt, answer, verify)


def _given_some(rng: Rng) -> Draft:
    """Given that a count is at least 1; asked: exactly k: a term over 1 - exp(-m)."""
    mean, k = _rate(rng, 5), rng.randint(1, 4)
    noun, text = _count_text(rng, mean)
    answer = _weight(mean, k) / (sp.exp(rational(mean)) - 1)

    def verify() -> str:
        one = _arrived(mean, k) - _arrived(mean, k + 1)
        nearly(answer, one / _arrived(mean, 1))
        return "the conditional probability in closed form against integrals over arrivals"

    prompt = (
        f"{text} Given that the number of {noun} is at least 1, what is the probability that it is "
        f"exactly {k}?"
    )
    return probability(prompt, answer, verify)


def _thinned(rng: Rng) -> Draft:
    """Given a Poisson count, each of it kept with probability p; asked: k kept: mean m p."""
    mean, p = Fraction(rng.randint(2, 20)), _parts(rng, 1, 9, 10)
    k = rng.randint(0, 3)
    kept = mean * p
    if kept > 8 or kept.denominator > 2:
        raise Retry
    answer = _poisson(kept, k, k)

    def verify() -> str:
        good, bad, centre = mpf(p), mpf(1 - p), mpf(mean)
        start = mp.exp(-centre) * good**k

        def term(n: int) -> Any:
            return start * centre**n / mp.factorial(n) * math.comb(n, k) * bad ** (n - k)

        nearly(answer, endless(term, k))
        return "a Poisson formula with the mean of the buyers against a sum over all visitors"

    asked = f"exactly {k} visitors buy" if k > 1 else "exactly 1 visitor buys"
    if k == 0:
        asked = "no visitor buys"
    prompt = (
        "The number of visitors of a shop in an hour has a Poisson distribution with mean "
        f"{decimal(mean)}. Each visitor buys something with probability {decimal(p)}, "
        "independently of the other visitors and of their number. What is the probability that "
        f"{asked} {'something' if k else 'anything'} in an hour?"
    )
    return probability(prompt, answer, verify)


def _hours_without(rng: Rng) -> Draft:
    """Given independent hours; asked: k of n hours without a call: a binomial of exp(-m)."""
    mean, n = Fraction(rng.randint(1, 6), 2), rng.randint(2, 4)
    k = rng.randint(1, n - 1)
    none = sp.exp(-rational(mean))
    answer = math.comb(n, k) * none**k * (1 - none) ** (n - k)

    def verify() -> str:
        some = _arrived(mean, 1)
        rows = [row for row in product((0, 1), repeat=n) if sum(row) == k]
        chances = [mp.fprod(1 - some if empty else some for empty in row) for row in rows]
        nearly(answer, mp.fsum(chances))
        return "a binomial formula with exp(−m) against a sum over the hours, with an integral"

    prompt = (
        "The numbers of calls that an office receives in different hours are independent, and "
        f"each has a Poisson distribution with mean {decimal(mean)}. What is the probability that "
        f"in exactly {k} of {n} given hours the office receives no call?"
    )
    return probability(prompt, answer, verify)


def _mean_square_of_count(rng: Rng) -> Draft:
    """Given the mean m; asked: the mean of X^2, or of X(X - 1): m^2 + m, or m^2."""
    mean = _rate(rng, 12)
    a = rng.randint(2, 5)
    m = rational(mean)
    answer = m**2 + m + a * m

    def verify() -> str:
        centre = mpf(mean)
        start = mp.exp(-centre)
        found = endless(lambda k: start * centre**k / mp.factorial(k) * (k * k + a * k), 1)
        nearly(answer, found)
        return "the variance plus the square of the mean against a sum over all values"

    prompt = (
        f"The random variable $X$ has a Poisson distribution with mean {decimal(mean)}. What is "
        f"the expected value of $X^2 + {a} X$?"
    )
    return number(prompt, answer, verify)


@statistics_template(SUBJECT, "poisson_probabilities")
def poisson_probabilities(rng: Rng, level: int) -> Draft:
    """Probabilities for a count with a Poisson distribution, alone or with another one."""
    return drawn(
        rng,
        {
            1: (_exact_count, _any_count, _small_count),
            2: (_large_count, _other_time, _two_counts, _mean_from_a_ratio),
            3: (
                _part_of_a_total,
                _given_some,
                _thinned,
                _hours_without,
                _mean_square_of_count,
            ),
        }[level],
    )


# --------------------------------------------------------------------------
# Probability densities
# --------------------------------------------------------------------------


class _Shape(NamedTuple):
    """A polynomial above zero on an interval: its text, its coefficients, and the interval."""

    text: str
    coefficients: tuple[Fraction, ...]
    low: int
    high: int

    @property
    def constant(self) -> Fraction:
        """Return the factor that makes the polynomial a density."""
        return 1 / between(self.coefficients, self.low, self.high)

    @property
    def density(self) -> list[Fraction]:
        """Return the coefficients of the density."""
        return [self.constant * value for value in self.coefficients]


def _shape(rng: Rng) -> _Shape:
    """Draw a polynomial of a simple kind on an interval."""
    b, a = rng.randint(2, 6), rng.randint(1, 5)
    kind = rng.below(6)
    if kind == 0:
        k = rng.randint(1, 3)
        power = "x" if k == 1 else f"x^{k}"
        return _Shape(power, (*[Fraction(0)] * k, Fraction(1)), 0, b)
    if kind == 1:
        return _Shape(f"x ({b} - x)", (Fraction(0), Fraction(b), Fraction(-1)), 0, b)
    if kind == 2:
        return _Shape(f"({b} - x)", (Fraction(b), Fraction(-1)), 0, b)
    if kind == 3:
        return _Shape(f"(x + {a})", (Fraction(a), Fraction(1)), 0, b)
    if kind == 4:
        return _Shape(f"({b * b} - x^2)", (Fraction(b * b), Fraction(0), Fraction(-1)), 0, b)
    k = rng.randint(1, 2)
    power = "x" if k == 1 else "x^2"
    return _Shape(power, (*[Fraction(0)] * k, Fraction(1)), a, a + rng.randint(1, 4))


def _on(low: int, high: int) -> str:
    return f"for ${low} \\le x \\le {high}$, and $f(x) = 0$ for all other $x$"


def _with_c(shape: _Shape) -> str:
    return (
        f"The random variable $X$ has the density $f(x) = c {shape.text}$ "
        f"{_on(shape.low, shape.high)}, where $c$ is a constant."
    )


def _known(shape: _Shape) -> str:
    c = shape.constant
    factor = "" if c == 1 else f"\\frac{{{c.numerator}}}{{{c.denominator}}} "
    if c.denominator == 1 and c != 1:
        factor = f"{c.numerator} "
    return (
        f"The random variable $X$ has the density $f(x) = {factor}{shape.text}$ "
        f"{_on(shape.low, shape.high)}."
    )


def _shown_right(shape: _Shape) -> None:
    """Require the text of the polynomial to show the coefficients of the calculation."""
    wanted = sum(rational(value) * X**k for k, value in enumerate(shape.coefficients))
    displayed_equals(shape.text, wanted, X, (-3, 1, 2, 7))


def _measured(shape: _Shape, low: Any, high: Any, power: int = 0) -> Any:
    """Return the integral of x^power times the density, numerically, from the text's polynomial."""
    raw = shape.coefficients
    whole = integral(lambda t: value_at(raw, t), shape.low, shape.high)
    return integral(lambda t: value_at(raw, t) * t**power, low, high) / whole


_BY_QUADRATURE = "an antiderivative against numerical integration"


def _constant(rng: Rng) -> Draft:
    """Given a density c g(x); asked: c: one over the integral of g."""
    shape = _shape(rng)
    answer = shape.constant

    def verify() -> str:
        _shown_right(shape)
        nearly(1, integral(lambda t: mpf(answer) * value_at(shape.coefficients, t),
                           shape.low, shape.high))  # fmt: skip
        return _BY_QUADRATURE

    return number(f"{_with_c(shape)} What is the value of $c$?", answer, verify)


def _inner(rng: Rng, shape: _Shape) -> Fraction:
    """Draw a place inside the interval of a density: a whole number or a half."""
    return Fraction(rng.randint(2 * shape.low + 1, 2 * shape.high - 1), 2)


def _below_a_place(rng: Rng, known: bool) -> Draft:
    shape = _shape(rng)
    place = _inner(rng, shape)
    above = rng.chance(1, 2)
    ends = (place, shape.high) if above else (shape.low, place)
    answer = between(shape.density, *ends)

    def verify() -> str:
        _shown_right(shape)
        nearly(answer, _measured(shape, *ends))
        return _BY_QUADRATURE

    sign = "\\ge" if above else "\\le"
    text = _known(shape) if known else _with_c(shape)
    prompt = f"{text} What is the probability that $X {sign} {decimal(place)}$?"
    return probability(prompt, answer, verify)


def _chance_of_a_density(rng: Rng) -> Draft:
    """Given a density; asked: P(X <= t) or P(X >= t): an integral."""
    return _below_a_place(rng, True)


def _chance_with_a_constant(rng: Rng) -> Draft:
    """Given a density with an unknown constant; asked: P(X <= t) or P(X >= t)."""
    return _below_a_place(rng, False)


def _mean_of_shape(rng: Rng, known: bool) -> Draft:
    shape = _shape(rng)
    answer = between(shape.density, shape.low, shape.high, 1)

    def verify() -> str:
        _shown_right(shape)
        nearly(answer, _measured(shape, shape.low, shape.high, 1))
        return _BY_QUADRATURE

    text = _known(shape) if known else _with_c(shape)
    return number(f"{text} What is the expected value of $X$?", answer, verify)


def _mean_of_a_density(rng: Rng) -> Draft:
    """Given a density; asked: the mean: the integral of x f(x)."""
    return _mean_of_shape(rng, True)


def _mean_with_a_constant(rng: Rng) -> Draft:
    """Given a density with an unknown constant; asked: the mean."""
    return _mean_of_shape(rng, False)


def _variance_of_shape(rng: Rng, known: bool) -> Draft:
    shape = _shape(rng)
    centre = between(shape.density, shape.low, shape.high, 1)
    answer = between(shape.density, shape.low, shape.high, 2) - centre**2
    if answer.denominator > 5000:
        raise Retry

    def verify() -> str:
        _shown_right(shape)
        raw, middle = shape.coefficients, _measured(shape, shape.low, shape.high, 1)
        whole = integral(lambda t: value_at(raw, t), shape.low, shape.high)
        off = integral(lambda t: value_at(raw, t) * (t - middle) ** 2, shape.low, shape.high)
        nearly(answer, off / whole)
        return "E(X²) − E(X)² against the numerical integral of the squared deviations"

    text = _known(shape) if known else _with_c(shape)
    return number(f"{text} What is the variance of $X$?", answer, verify)


def _variance_of_a_density(rng: Rng) -> Draft:
    """Given a density; asked: the variance: E(X^2) - E(X)^2."""
    return _variance_of_shape(rng, True)


def _variance_with_a_constant(rng: Rng) -> Draft:
    """Given a density with an unknown constant; asked: the variance."""
    return _variance_of_shape(rng, False)


def _median_of_a_density(rng: Rng) -> Draft:
    """Given c x^k, or c (b - x); asked: the median: half of the area lies below it."""
    shape = _shape(rng)
    k = len(shape.coefficients) - 1
    if shape.text in {"x", "x^2", "x^3"}:
        # The antiderivative is a power: x^(k + 1) is the mean of its values at both ends.
        half = sp.Rational(shape.low ** (k + 1) + shape.high ** (k + 1), 2)
        answer = half ** sp.Rational(1, k + 1)
    elif k == 1 and shape.coefficients[1] < 0:
        answer = shape.high * (1 - 1 / sp.sqrt(2))
    elif k == 1:
        a, b = shape.coefficients[0], shape.high
        inside = rational((a * a + (a + b) ** 2) / 2)
        answer = sp.sqrt(inside) - rational(a)
    else:
        raise Retry

    def verify() -> str:
        _shown_right(shape)
        nearly(_measured(shape, shape.low, answer), mp.mpf(1) / 2)
        return "a solved equation against a numerical integral up to the median"

    prompt = (
        f"{_with_c(shape)} What is the median of $X$, that is the number $m$ with $P(X \\le m) = "
        "\\frac{1}{2}$?"
    )
    return number(prompt, answer, verify)


def _line_from_its_mean(rng: Rng) -> Draft:
    """Given f(x) = a + b x on [0, h] and the mean; asked: a and b: two linear equations."""
    high = rng.randint(1, 4)
    mean = Fraction(rng.randint(35, 65), 100) * high
    if mean == Fraction(high, 2) or mean.denominator > 20:
        raise Retry
    # a h + b h^2/2 = 1 and a h^2/2 + b h^3/3 = mean.
    b = (mean - Fraction(high, 2)) * 12 / Fraction(high) ** 3
    a = (1 - b * high**2 / 2) / high
    if min(a, a + b * high) <= 0:
        raise Retry

    def verify() -> str:
        nearly(1, integral(lambda t: value_at((a, b), t), 0, high))
        nearly(mean, integral(lambda t: value_at((a, b), t) * t, 0, high))
        return "two linear equations against numerical integrals of the found density"

    prompt = (
        f"The random variable $X$ has the density $f(x) = a + b x$ {_on(0, high)}, where $a$ and "
        f"$b$ are constants. The expected value of $X$ is {decimal(mean)}."
    )
    return several(prompt, ("a", "b"), (a, b), verify)


def _beyond_a_place(rng: Rng) -> Draft:
    """Given a density with an unknown constant and X >= s; asked: X >= t: a quotient."""
    shape = _shape(rng)
    first, second = sorted((_inner(rng, shape), _inner(rng, shape)))
    if first == second:
        raise Retry
    tail = [between(shape.coefficients, place, shape.high) for place in (first, second)]
    answer = tail[1] / tail[0]

    def verify() -> str:
        _shown_right(shape)
        found = [_measured(shape, place, shape.high) for place in (first, second)]
        nearly(answer, found[1] / found[0])
        return _BY_QUADRATURE

    prompt = (
        f"{_with_c(shape)} Given that $X \\ge {decimal(first)}$, what is the probability that $X "
        f"\\ge {decimal(second)}$?"
    )
    return probability(prompt, answer, verify)


def _two_of_a_density(rng: Rng) -> Draft:
    """Given two independent variables with one density; asked: the larger, or smaller, one."""
    shape = _shape(rng)
    place = _inner(rng, shape)
    below = between(shape.density, shape.low, place)
    larger = rng.chance(1, 2)
    answer = below**2 if larger else 1 - (1 - below) ** 2
    if max(rational(answer).p, rational(answer).q) > 100_000:
        raise Retry

    def verify() -> str:
        _shown_right(shape)
        one, two = _measured(shape, shape.low, place), _measured(shape, place, shape.high)
        nearly(answer, one * one if larger else one * one + 2 * one * two)
        return "a square of a probability against numerical integrals for each case"

    prompt = (
        f"{_with_c(shape)} The random variable $Y$ is independent of $X$ and has the same density. "
        f"What is the probability that {'the larger' if larger else 'the smaller'} of $X$ and $Y$ "
        f"is at most {decimal(place)}?"
    )
    return probability(prompt, answer, verify)


@statistics_template(SUBJECT, "probability_densities")
def probability_densities(rng: Rng, level: int) -> Draft:
    """Constants, probabilities, means, variances and medians of polynomial densities."""
    return drawn(
        rng,
        {
            1: (_constant, _chance_of_a_density, _mean_of_a_density),
            2: (_chance_with_a_constant, _mean_with_a_constant, _variance_of_a_density),
            3: (
                _variance_with_a_constant,
                _median_of_a_density,
                _line_from_its_mean,
                _beyond_a_place,
                _two_of_a_density,
            ),
        }[level],
    )


# --------------------------------------------------------------------------
# Uniform and exponential distributions
# --------------------------------------------------------------------------


def _uniform(rng: Rng) -> tuple[int, int, str]:
    low = rng.randint(0, 12)
    high = low + rng.randint(4, 20)
    text = f"The random variable $X$ is uniformly distributed on the interval from {low} to {high}."
    return low, high, text


def _strip(rng: Rng) -> Draft:
    """Given a uniform variable; asked: a probability: length over length."""
    low, high, text = _uniform(rng)
    s, t = sorted(rng.sample(range(low + 1, high), 2))
    kind = rng.below(3)
    left, right = ((s, t), (low, t), (s, high))[kind]
    answer = Fraction(right - left, high - low)

    def verify() -> str:
        nearly(answer, integral(lambda _: 1 / mpf(high - low), left, right))
        return "a quotient of lengths against the integral of the density"

    asked = (f"${s} \\le X \\le {t}$", f"$X \\le {t}$", f"$X \\ge {s}$")[kind]
    return probability(f"{text} What is the probability that {asked}?", answer, verify)


def _uniform_variance(rng: Rng) -> Draft:
    """Given a uniform variable; asked: its variance: (b - a)^2/12."""
    low, high, text = _uniform(rng)
    answer = Fraction((high - low) ** 2, 12)

    def verify() -> str:
        middle = mpf(low + high) / 2
        off = integral(lambda t: (t - middle) ** 2, low, high)
        nearly(answer, off / (high - low))
        return "the formula (b − a)²/12 against the integral of the squared deviations"

    return number(f"{text} What is the variance of $X$?", answer, verify)


_LASTING = ("lamp", "battery", "pump", "fan")


def _lifetime(rng: Rng) -> tuple[Fraction, str, str]:
    """Draw a thing whose life has an exponential distribution: the mean, the noun, the text."""
    mean = Fraction(rng.choice((2, 3, 4, 5, 6, 8, 10, 12, 15, 20)))
    noun = rng.choice(_LASTING)
    text = (
        f"The lifetime of a {noun} in years has an exponential distribution with mean "
        f"{decimal(mean)}."
    )
    return mean, noun, text


def _tail(mean: Any, start: Any) -> Any:
    """Return P(X > start) for an exponential variable, by numerical integration."""
    long = mpf(mean)
    return to_far(lambda t: mp.exp(-t / long) / long, start, mean)


def _simple_exponent(time: Any, mean: Any) -> None:
    if (Fraction(time) / Fraction(mean)).denominator > 6 or Fraction(time) / Fraction(mean) > 5:
        raise Retry


_BY_DENSITY = "the formula for the exponential distribution against the integral of its density"


def _outlasts(rng: Rng) -> Draft:
    """Given an exponential lifetime with mean m; asked: P(X > t): exp(-t/m)."""
    mean, noun, text = _lifetime(rng)
    t = rng.randint(1, 30)
    _simple_exponent(t, mean)
    answer = sp.exp(-rational(t / mean))

    def verify() -> str:
        nearly(answer, _tail(mean, t))
        return _BY_DENSITY

    many = "1 year" if t == 1 else f"{t} years"
    prompt = f"{text} What is the probability that the {noun} lasts longer than {many}?"
    return probability(prompt, answer, verify)


def _fails_within(rng: Rng) -> Draft:
    """Given an exponential lifetime with mean m; asked: P(X <= t): 1 - exp(-t/m)."""
    mean, noun, text = _lifetime(rng)
    t = rng.randint(1, 30)
    _simple_exponent(t, mean)
    answer = 1 - sp.exp(-rational(t / mean))

    def verify() -> str:
        nearly(answer, integral(lambda s: mp.exp(-s / mpf(mean)) / mpf(mean), 0, t))
        return _BY_DENSITY

    many = "1 year" if t == 1 else f"{t} years"
    prompt = f"{text} What is the probability that the {noun} lasts at most {many}?"
    return probability(prompt, answer, verify)


def _half_life(rng: Rng) -> Draft:
    """Given an exponential mean m; asked: the time that a share q outlasts: m ln(1/q)."""
    mean, noun, text = _lifetime(rng)
    q = Fraction(rng.choice((1, 1, 1, 2, 3)), rng.choice((2, 3, 4, 5, 10)))
    if not 0 < q < 1:
        raise Retry
    answer = rational(mean) * (sp.log(q.denominator) - sp.log(q.numerator))

    def verify() -> str:
        nearly(_tail(mean, answer), q)
        return "a solved equation against the integral of the density from the found time on"

    prompt = (
        f"{text} For which number $t$ is the probability that the {noun} lasts longer than $t$ "
        f"years equal to $\\frac{{{q.numerator}}}{{{q.denominator}}}$?"
    )
    return number(prompt, answer, verify)


def _already_lasted(rng: Rng) -> Draft:
    """Given that a lifetime exceeds s; asked: that it exceeds t > s: exp(-(t - s)/m)."""
    mean, noun, text = _lifetime(rng)
    s, more = rng.randint(1, 12), rng.randint(1, 20)
    _simple_exponent(more, mean)
    answer = sp.exp(-rational(more / mean))

    def verify() -> str:
        nearly(answer, _tail(mean, s + more) / _tail(mean, s))
        return "the lack of memory against the quotient of two integrals of the density"

    many = "1 year" if s == 1 else f"{s} years"
    prompt = (
        f"{text} Given that the {noun} has lasted longer than {many}, what is the probability that "
        f"its whole lifetime is longer than {s + more} years?"
    )
    return probability(prompt, answer, verify)


def _between_times(rng: Rng) -> Draft:
    """Given an exponential lifetime; asked: P(s < X < t): exp(-s/m) - exp(-t/m)."""
    mean, noun, text = _lifetime(rng)
    s, t = sorted(rng.sample(range(1, 31), 2))
    _simple_exponent(s, mean)
    _simple_exponent(t, mean)
    answer = sp.exp(-rational(s / mean)) - sp.exp(-rational(t / mean))

    def verify() -> str:
        nearly(answer, integral(lambda u: mp.exp(-u / mpf(mean)) / mpf(mean), s, t))
        return _BY_DENSITY

    prompt = (
        f"{text} What is the probability that the lifetime of the {noun} is between {s} and {t} "
        "years?"
    )
    return probability(prompt, answer, verify)


def _strip_in_a_strip(rng: Rng) -> Draft:
    """Given a uniform variable above s; asked: X >= t: a quotient of lengths."""
    low, high, text = _uniform(rng)
    s, t = sorted(rng.sample(range(low + 1, high), 2))
    answer = Fraction(high - t, high - low) / Fraction(high - s, high - low)

    def verify() -> str:
        found = [integral(lambda _: 1 / mpf(high - low), place, high) for place in (t, s)]
        nearly(answer, found[0] / found[1])
        return "a quotient of lengths against the quotient of two integrals of the density"

    prompt = f"{text} Given that $X \\ge {s}$, what is the probability that $X \\ge {t}$?"
    return probability(prompt, answer, verify)


def _ends_of_a_uniform(rng: Rng) -> Draft:
    """Given the mean and the variance of a uniform variable; asked: its ends: two equations."""
    low, high, _ = _uniform(rng)
    mean, variance = Fraction(low + high, 2), Fraction((high - low) ** 2, 12)
    if variance.denominator != 1:
        raise Retry
    half = sp.sqrt(3 * rational(variance))
    ends = (rational(mean) - half, rational(mean) + half)

    def verify() -> str:
        density = 1 / mpf(ends[1] - ends[0])
        nearly(mean, integral(lambda t: t * density, *ends))
        nearly(variance, integral(lambda t: (t - mpf(mean)) ** 2 * density, *ends))
        return "two equations for the ends against the integrals for the mean and the variance"

    prompt = (
        "The random variable $X$ is uniformly distributed on the interval from $a$ to $b$, with "
        f"$a < b$. Its mean is {decimal(mean)}, and its variance is {decimal(variance)}."
    )
    return several(prompt, ("a", "b"), ends, verify)


def _two_lifetimes(rng: Rng) -> tuple[Fraction, Fraction, str]:
    first, second = _lifetime(rng)[0], _lifetime(rng)[0]
    if first == second:
        raise Retry
    text = (
        "The lifetimes of the parts A and B in years are independent. They have exponential "
        f"distributions with mean {decimal(first)} for part A and mean {decimal(second)} for part "
        "B."
    )
    return first, second, text


def _which_fails_first(rng: Rng) -> Draft:
    """Given two exponential lifetimes; asked: A fails before B: (1/m)/(1/m + 1/n)."""
    first, second, text = _two_lifetimes(rng)
    answer = (1 / first) / (1 / first + 1 / second)

    def verify() -> str:
        m, n = mpf(first), mpf(second)
        scale = min(first, second)
        nearly(answer, to_far(lambda t: mp.exp(-t / m) / m * mp.exp(-t / n), 0, scale))
        return "a quotient of rates against an integral over the time at which A fails"

    prompt = f"{text} What is the probability that part A fails before part B?"
    return probability(prompt, answer, verify)


def _both_or_either(rng: Rng) -> Draft:
    """Given two exponential lifetimes; asked: the mean of the shorter, or the longer, one."""
    first, second, text = _two_lifetimes(rng)
    shorter = 1 / (1 / first + 1 / second)
    longer = rng.chance(1, 2)
    answer = first + second - shorter if longer else shorter

    def verify() -> str:
        m, n = mpf(first), mpf(second)

        def lasts(t: Any) -> Any:
            one, two = mp.exp(-t / m), mp.exp(-t / n)
            return one + two - one * two if longer else one * two

        nearly(answer, to_far(lasts, 0, max(first, second)))
        return "the rule for the rates against the integral of the probability to last"

    prompt = (
        f"{text} What is the expected value, in years, of the {'longer' if longer else 'shorter'} "
        "of the two lifetimes?"
    )
    return number(prompt, answer, verify)


def _shorter_outlasts(rng: Rng) -> Draft:
    """Given two exponential lifetimes; asked: both last t years, or at least one does."""
    first, second, text = _two_lifetimes(rng)
    t = rng.randint(1, 12)
    _simple_exponent(t, first)
    _simple_exponent(t, second)
    both = rng.chance(1, 2)
    p, q = sp.exp(-rational(t / first)), sp.exp(-rational(t / second))
    answer = sp.exp(-rational(t / first + t / second))
    if not both:
        answer = p + q - answer

    def verify() -> str:
        one, two = _tail(first, t), _tail(second, t)
        nearly(answer, one * two if both else 1 - (1 - one) * (1 - two))
        return "the exponential formula against integrals of the two densities"

    many = "1 year" if t == 1 else f"{t} years"
    who = "both parts last" if both else "at least one of the two parts lasts"
    prompt = f"{text} What is the probability that {who} longer than {many}?"
    return probability(prompt, answer, verify)


def _meeting(rng: Rng) -> Draft:
    """Given two uniform arrivals and a waiting time; asked: they meet: 1 - (1 - w/T)^2."""
    whole, wait = rng.choice((30, 40, 60, 90, 120)), 5 * rng.randint(1, 9)
    if wait >= whole:
        raise Retry
    meet = rng.chance(2, 3)
    missed = (1 - Fraction(wait, whole)) ** 2
    answer = 1 - missed if meet else missed

    def verify() -> str:
        long, stay = mpf(whole), mpf(wait)

        def other(t: Any) -> Any:
            return min(t + stay, long) - max(t - stay, mp.mpf(0))

        places = sorted({Fraction(0), Fraction(wait), Fraction(whole - wait), Fraction(whole)})
        found = integral(other, *places) / long**2
        nearly(answer, found if meet else 1 - found)
        return "the area of two triangles in a square against an integral over the first arrival"

    prompt = (
        "Anna and Ben arrive at a place at two times that are independent and uniformly "
        f"distributed over the same period of {whole} minutes. What is the probability that the "
        f"times of their arrivals are {'at most' if meet else 'more than'} {wait} minutes apart?"
    )
    return probability(prompt, answer, verify)


def _largest_uniform(rng: Rng) -> Draft:
    """Given n uniform variables on [0, L]; asked: the mean of the largest, or smallest."""
    n, high = rng.randint(2, 6), rng.randint(2, 20)
    largest = rng.chance(1, 2)
    answer = Fraction(n * high if largest else high, n + 1)

    def verify() -> str:
        long = mpf(high)

        def above(t: Any) -> Any:
            return 1 - (t / long) ** n if largest else (1 - t / long) ** n

        nearly(answer, integral(above, 0, high))
        return "n L/(n + 1) or L/(n + 1) against the integral of the probability to be above"

    names = [f"$X_{i}$" for i in range(1, n + 1)]
    prompt = (
        f"The random variables {joined(names)} are independent, and each is uniformly distributed "
        f"on the interval from 0 to {high}. What is the expected value of the "
        f"{'largest' if largest else 'smallest'} of them?"
    )
    if n == 2:
        prompt = prompt.replace("largest of", "larger of").replace("smallest of", "smaller of")
    return number(prompt, answer, verify)


def _mean_from_a_chance(rng: Rng) -> Draft:
    """Given P(X > t) for an exponential lifetime; asked: the mean: t/ln(1/q)."""
    t, below = rng.randint(2, 24), rng.choice((2, 3, 4, 5, 8, 10))
    mean = rng.chance(1, 2)
    answer = t / sp.log(below) if mean else sp.log(2) * t / sp.log(below)
    if not mean and below in {2, 4, 8}:
        raise Retry

    def verify() -> str:
        centre = mpf(answer) if mean else mpf(answer) / mp.log(2)
        nearly(_tail(centre, t), mp.mpf(1) / below)
        if not mean:
            nearly(_tail(centre, answer), mp.mpf(1) / 2)
        return "a solved equation against the integral of the density with the found mean"

    asked = (
        "What is the mean lifetime in years?"
        if mean
        else "For which number $m$ is the probability that it lasts longer than $m$ years equal to "
        "$\\frac{1}{2}$?"
    )
    prompt = (
        "The lifetime of a pump in years has an exponential distribution. The probability that "
        f"the pump lasts longer than {t} years is $\\frac{{1}}{{{below}}}$. {asked}"
    )
    return number(prompt, answer, verify)


@statistics_template(SUBJECT, "uniform_and_exponential")
def uniform_and_exponential(rng: Rng, level: int) -> Draft:
    """Probabilities, means and variances for uniform and exponential variables."""
    return drawn(
        rng,
        {
            1: (_strip, _uniform_variance, _outlasts, _fails_within),
            2: (
                _half_life,
                _already_lasted,
                _between_times,
                _strip_in_a_strip,
                _ends_of_a_uniform,
            ),
            3: (
                _which_fails_first,
                _both_or_either,
                _shorter_outlasts,
                _meeting,
                _largest_uniform,
                _mean_from_a_chance,
            ),
        }[level],
    )


# --------------------------------------------------------------------------
# Sums of random variables
# --------------------------------------------------------------------------


def _scaled(factor: int, name: str) -> str:
    return f"{'' if factor == 1 else '-' if factor == -1 else factor} {name}".strip()


def _combination(a: int, b: int, c: int = 0) -> str:
    """Return the LaTeX of a X + b Y + c."""
    text = _scaled(a, "X")
    if b:
        text += f" {'-' if b < 0 else '+'} {_scaled(abs(b), 'Y')}"
    if c:
        text += f" {'-' if c < 0 else '+'} {abs(c)}"
    return text


_BY_VALUES = "the rules for means and variances against a sum over two-valued variables"


def _linear_change(rng: Rng) -> Draft:
    """Given E(X) and Var(X); asked: mean and variance of a X + b: a m + b and a^2 v."""
    mean, variance = rng.randint(-5, 12), rng.randint(2, 12)
    a, b = rng.choice((-5, -4, -3, -2, 2, 3, 4, 5)), rng.nonzero(-9, 9)
    answers = (Fraction(a * mean + b), Fraction(a * a * variance))

    def verify() -> str:
        table = {a * value + b: p for value, p in two_valued(mean, variance).items()}
        for one, other in zip(answers, moments(table), strict=True):
            equal(one, other)
        return _BY_VALUES

    prompt = (
        f"The random variable $X$ has an expected value of {given(mean)} and a variance of "
        f"{variance}. Let $m$ be the expected value and $v$ the variance of "
        f"${_combination(a, 0, b)}$."
    )
    return several(prompt, ("m", "v"), answers, verify)


def _deviation_after_change(rng: Rng) -> Draft:
    """Given the standard deviation of X; asked: that of b - a X: |a| s."""
    spread, a, b = rng.randint(2, 15), rng.randint(2, 9), rng.randint(1, 40)
    answer = Fraction(a * spread)

    def verify() -> str:
        table = {b - a * value: p for value, p in two_valued(0, spread**2).items()}
        equal(answer**2, moments(table)[1])
        return _BY_VALUES

    prompt = (
        f"The random variable $X$ has a standard deviation of {spread}. What is the standard "
        f"deviation of ${b} - {a} X$?"
    )
    return number(prompt, answer, verify)


def _spread_of_two(rng: Rng) -> Draft:
    """Given two independent variables and deviations; asked: that of X + Y, or X - Y: a root."""
    first, second = rng.randint(2, 15), rng.randint(2, 15)
    minus = rng.chance(1, 2)
    if first == second:
        raise Retry
    answer = sp.sqrt(first**2 + second**2)

    def verify() -> str:
        sign = -1 if minus else 1
        table = combined(
            two_valued(0, first**2), two_valued(0, second**2), lambda x, y: x + sign * y
        )
        equal(answer**2, moments(table)[1])
        return _BY_VALUES

    prompt = (
        f"The random variables $X$ and $Y$ are independent. Their standard deviations are {first} "
        f"and {second}, in this order. What is the standard deviation of $X "
        f"{'-' if minus else '+'} Y$?"
    )
    return number(prompt, answer, verify)


def _covariance_by_means(rng: Rng) -> Draft:
    """Given E(X), E(Y), E(XY); asked: the covariance: E(XY) - E(X) E(Y)."""
    first, second = rng.randint(2, 12), rng.randint(2, 12)
    answer = Fraction(rng.nonzero(-15, 15))
    mixed = first * second + answer

    def verify() -> str:
        # Two equally likely pairs around the means, with the given mean of the products.
        pairs = [(first + 1, second + answer), (first - 1, second - answer)]
        equal(mixed, _mean_of([x * y for x, y in pairs]))
        equal(answer, _mean_of([(x - first) * (y - second) for x, y in pairs]))
        return "E(XY) − E(X)E(Y) against the mean product of deviations of two pairs of values"

    prompt = (
        f"The random variables $X$ and $Y$ have expected values {first} and {second}, in this "
        f"order. The expected value of the product $X Y$ is {given(mixed)}. What is the covariance "
        "of $X$ and $Y$?"
    )
    return number(prompt, answer, verify)


def _mixed_moments(rng: Rng) -> Draft:
    """Given two independent variables; asked: mean and variance of a X + b Y + c."""
    means = rng.randint(1, 9), rng.randint(1, 9)
    spreads = rng.randint(1, 6), rng.randint(1, 6)
    a, b, c = rng.randint(2, 5), rng.choice((-4, -3, -2, 2, 3, 4)), rng.nonzero(-9, 9)
    answers = (
        Fraction(a * means[0] + b * means[1] + c),
        Fraction(a * a * spreads[0] + b * b * spreads[1]),
    )

    def verify() -> str:
        tables = [two_valued(mean, spread) for mean, spread in zip(means, spreads, strict=True)]
        found = moments(combined(tables[0], tables[1], lambda x, y: a * x + b * y + c))
        for one, other in zip(answers, found, strict=True):
            equal(one, other)
        return _BY_VALUES

    prompt = (
        "The random variables $X$ and $Y$ are independent. $X$ has an expected value of "
        f"{means[0]} and a variance of {spreads[0]}; $Y$ has an expected value of {means[1]} and a "
        f"variance of {spreads[1]}. Let $m$ be the expected value and $v$ the variance of "
        f"${_combination(a, b, c)}$."
    )
    return several(prompt, ("m", "v"), answers, verify)


def _total_of_copies(rng: Rng) -> Draft:
    """Given n independent copies; asked: mean and deviation of the total: n m, s sqrt(n)."""
    n, mean, spread = rng.randint(4, 36), rng.randint(5, 80), rng.randint(2, 12)
    answers = (sp.Integer(n * mean), spread * sp.sqrt(n))

    def verify() -> str:
        # Each copy lies one deviation above or below its mean, by a fair coin.
        ways = {n * mean + (2 * k - n) * spread: math.comb(n, k) for k in range(n + 1)}
        table = {value: Fraction(count, 2**n) for value, count in ways.items()}
        centre, variance = moments(table)
        equal(answers[0], centre)
        equal(answers[1] ** 2, variance)
        return "n m and s√n against a sum over the values of the total"

    prompt = (
        f"The weights of {n} parcels, in kilograms, are independent random variables. Each has an "
        f"expected value of {mean} and a standard deviation of {spread}. Let $m$ be the expected "
        "value and $s$ the standard deviation, in kilograms, of the total weight of the parcels."
    )
    return several(prompt, ("m", "s"), answers, verify)


def _with_covariance(rng: Rng) -> Draft:
    """Given variances and the covariance; asked: Var(a X + b Y): a^2 v + b^2 w + 2ab c."""
    first, second, shared = rng.randint(2, 16), rng.randint(2, 16), rng.nonzero(-9, 9)
    if shared**2 >= first * second or first == second:
        raise Retry
    a, b = rng.randint(1, 3), rng.choice((-3, -2, -1, 1, 2, 3))
    answer = Fraction(a * a * first + b * b * second + 2 * a * b * shared)

    def verify() -> str:
        # Y is a multiple of X and an independent rest.
        slope = Fraction(shared, first)
        pairs = combined(
            two_valued(0, first),
            two_valued(0, second - slope * shared),
            lambda x, rest: (x, slope * x + rest),
        )
        equal(moments({y: total(pairs, lambda two, y=y: two[1] == y) for _, y in pairs})[1], second)
        table: Table = {}
        for (x, y), chance in pairs.items():
            table[a * x + b * y] = table.get(a * x + b * y, Fraction(0)) + chance
        equal(answer, moments(table)[1])
        return "the rule with the covariance against a sum over pairs of values"

    prompt = (
        f"The random variables $X$ and $Y$ have variances {first} and {second}, in this order, and "
        f"a covariance of {given(shared)}. What is the variance of ${_combination(a, b)}$?"
    )
    return number(prompt, answer, verify)


def _sum_of_many_dice(rng: Rng) -> Draft:
    """Given n fair dice with d sides; asked: the variance of the sum: n(d^2 - 1)/12."""
    n, d = rng.randint(2, 10), rng.choice((4, 6, 8, 10, 12))
    answer = Fraction(n * (d * d - 1), 12)

    def verify() -> str:
        # The number of ways to each sum, one die after another.
        ways = [1]
        for _ in range(n):
            size = len(ways) + d - 1
            ways = [sum(ways[max(0, s - d + 1) : s + 1]) for s in range(size)]
        centre = Fraction(sum(s * count for s, count in enumerate(ways)), sum(ways))
        off = sum((s - centre) ** 2 * count for s, count in enumerate(ways))
        equal(answer, off / sum(ways))
        return "n(d² − 1)/12 against a sum over the distribution of the sum"

    prompt = (
        f"{word(n).capitalize()} fair dice are rolled independently. Each die has {d} sides with "
        f"the numbers from 1 to {d}. What is the variance of the sum of the {word(n)} numbers?"
    )
    return number(prompt, answer, verify)


def _joint(rng: Rng) -> tuple[dict[tuple[int, int], Fraction], str]:
    """Draw four pairs of values with probabilities, and their text."""
    grid = list(product(range(4), repeat=2))
    pairs = sorted(rng.sample(grid, 4))
    if len({x for x, _ in pairs}) < 2 or len({y for _, y in pairs}) < 2:
        raise Retry
    table = dict(zip(pairs, _uneven(rng, 4, 10), strict=True))
    named = joined([f"$({x}, {y})$" for x, y in pairs])
    text = (
        f"The pair $(X, Y)$ of random variables takes the values {named} with probabilities "
        f"{listed(table.values())}, in this order."
    )
    return table, text


def _covariance_of_pairs(rng: Rng) -> Draft:
    """Given a joint distribution; asked: the covariance: E(XY) - E(X) E(Y)."""
    table, text = _joint(rng)
    first, second, mixed = (
        sum((p * rule(x, y) for (x, y), p in table.items()), Fraction(0))
        for rule in (lambda x, _: x, lambda _, y: y, lambda x, y: x * y)
    )
    answer = mixed - first * second

    def verify() -> str:
        # Half the mean product of the differences of two independent pairs.
        off = combined(table, table, lambda p, q: Fraction((p[0] - q[0]) * (p[1] - q[1]), 2))
        equal(answer, sum((value * chance for value, chance in off.items()), Fraction(0)))
        return "E(XY) − E(X)E(Y) against the mean product of the differences of two pairs"

    return number(f"{text} What is the covariance of $X$ and $Y$?", answer, verify)


def _variance_of_a_pair_sum(rng: Rng) -> Draft:
    """Given a joint distribution; asked: Var(X + Y), or of X - Y: variances and the covariance."""
    table, text = _joint(rng)
    sign = rng.choice((-1, 1))

    def mean(rule: Any) -> Fraction:
        return sum((p * rule(x, y) for (x, y), p in table.items()), Fraction(0))

    first, second = mean(lambda x, _: x), mean(lambda _, y: y)
    answer = mean(lambda x, _: x * x) - first**2 + mean(lambda _, y: y * y) - second**2
    answer += 2 * sign * (mean(lambda x, y: x * y) - first * second)

    def verify() -> str:
        found: Table = {}
        for (x, y), p in table.items():
            found[x + sign * y] = found.get(x + sign * y, Fraction(0)) + p
        equal(answer, moments(found)[1])
        return "two variances and the covariance against the distribution of the sum itself"

    prompt = f"{text} What is the variance of $X {'+' if sign > 0 else '-'} Y$?"
    return number(prompt, answer, verify)


def _from_correlation(rng: Rng) -> Draft:
    """Given deviations and the correlation; asked: the deviation of a X + b Y."""
    first, second = rng.randint(2, 10), rng.randint(2, 10)
    r = Fraction(rng.choice((-8, -6, -5, -4, -2, 2, 4, 5, 6, 8)), 10)
    a, b = rng.randint(1, 3), rng.choice((-2, -1, 1, 2))
    variance = a**2 * first**2 + b**2 * second**2 + 2 * a * b * r * first * second
    answer = sp.sqrt(rational(variance))

    def verify() -> str:
        # Y/second is r times X/first and an independent rest with the variance 1 - r^2.
        table = combined(
            two_valued(0, 1),
            two_valued(0, 1 - r**2),
            lambda x, rest: a * first * x + b * second * (r * x + rest),
        )
        equal(answer**2, moments(table)[1])
        return "the rule with the correlation against a sum over pairs of values"

    prompt = (
        f"The random variables $X$ and $Y$ have standard deviations {first} and {second}, in this "
        f"order, and a correlation coefficient of {given(r)}. What is the standard deviation of "
        f"${_combination(a, b)}$?"
    )
    return number(prompt, answer, verify)


def _sum_without_replacement(rng: Rng) -> Draft:
    """Given n of the numbers 1 to N drawn without replacement; asked: Var of the sum."""
    size, n = rng.randint(5, 14), rng.randint(2, 5)
    if n >= size - 1 or math.comb(size, n) > 2500:
        raise Retry
    answer = Fraction(n * (size + 1) * (size - n), 12)

    def verify() -> str:
        found = evenly([sum(chosen) for chosen in combinations(range(1, size + 1), n)])
        equal(answer, moments(found)[1])
        return "variances and covariances of the draws against a list of all the selections"

    prompt = (
        f"An urn holds {size} balls with the numbers from 1 to {size}, one ball for each number. "
        f"From it, {word(n)} balls are drawn at random without replacement. What is the variance "
        f"of the sum of the {word(n)} numbers?"
    )
    return number(prompt, answer, verify)


def _copies_or_multiple(rng: Rng) -> Draft:
    """Given independent X_1, ..., X_n and Y; asked: the variance of X_1 + ... + X_n - k Y."""
    n, k = rng.randint(2, 5), rng.randint(2, 5)
    first, second = rng.randint(2, 9), rng.randint(2, 9)
    answer = Fraction(n * first + k * k * second)

    def verify() -> str:
        table = copies(two_valued(0, first), n)
        table = combined(table, two_valued(0, second), lambda x, y: x - k * y)
        equal(answer, moments(table)[1])
        return _BY_VALUES

    names = [f"$X_{i}$" for i in range(1, n + 1)]
    prompt = (
        f"The random variables {joined([*names, '$Y$'])} are independent. Each of {joined(names)} "
        f"has a variance of {first}, and $Y$ has a variance of {second}. What is the variance of "
        f"${' + '.join(f'X_{i}' for i in range(1, n + 1))} - {k} Y$?"
    )
    return number(prompt, answer, verify)


@statistics_template(SUBJECT, "sums_of_variables")
def sums_of_variables(rng: Rng, level: int) -> Draft:
    """Means, variances and covariances of sums and multiples of random variables."""
    return drawn(
        rng,
        {
            1: (_linear_change, _deviation_after_change, _spread_of_two, _covariance_by_means),
            2: (_mixed_moments, _total_of_copies, _with_covariance, _sum_of_many_dice),
            3: (
                _covariance_of_pairs,
                _variance_of_a_pair_sum,
                _from_correlation,
                _sum_without_replacement,
                _copies_or_multiple,
            ),
        }[level],
    )
