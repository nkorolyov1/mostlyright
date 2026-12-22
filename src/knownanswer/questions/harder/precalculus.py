"""Harder question types for the subject "Precalculus review"."""

from __future__ import annotations

import math
from collections.abc import Callable
from fractions import Fraction
from itertools import pairwise
from typing import Any

import sympy as sp
from mpmath import mp

from ...prng import Rng
from ..base import (
    Draft,
    Retry,
    VerificationError,
    close,
    harder_template,
    latex,
    numeric,
    rational,
    x,
)

SUBJECT = "precalculus_review"

#: Functions that an exact value must not contain, by the names of the answer reader.
_CIRCULAR = ("sin", "cos", "tan", "cot", "sec", "csc", "asin", "acos", "atan")


# --------------------------------------------------------------------------
# Trigonometric equations
# --------------------------------------------------------------------------


def _progression(first: Fraction, multiple: int) -> set[Fraction]:
    """Return the solutions in [0, 2) of multiple * t = first + 2 k, for whole k."""
    return {(first + 2 * k) / multiple % 2 for k in range(abs(multiple))}


def _distinct_roots_on_the_circle(terms: dict[int, Any]) -> int:
    """Return how many different roots with |z| = 1 a polynomial in z has."""
    z = sp.Symbol("z")
    polynomial = sp.Poly(sum(value * z**k for k, value in terms.items()), z, domain=sp.QQ_I)
    simple = polynomial.quo(polynomial.gcd(polynomial.diff(z)))
    coefficients = [mp.mpc(*map(numeric, value.as_real_imag())) for value in simple.all_coeffs()]
    roots = mp.polyroots(coefficients, maxsteps=400, extraprec=400)
    return sum(1 for root in roots if abs(abs(root) - 1) < mp.mpf(10) ** -12)


@harder_template(SUBJECT, "trig_equation")
def trig_equation(rng: Rng, level: int) -> Draft:
    """The sum of all solutions of an equation between two waves in one full turn."""
    total = rng.randint(*{1: (4, 6), 2: (7, 9), 3: (10, 13)}[level])
    a = rng.randint(1, total - 1)
    b = total - a
    if a == b:
        raise Retry
    left, right = rng.choice((("sin", "sin"), ("sin", "cos"), ("cos", "cos"), ("cos", "sin")))
    negative = rng.chance(1, 3)
    # sin(t) = cos(t - pi/2) and -cos(t) = cos(t - pi); the unit of a phase is pi.
    half = Fraction(1, 2)
    first = half if left == "sin" else Fraction(0)
    second = (half if right == "sin" else Fraction(0)) + (1 if negative else 0)
    solutions = _progression(first - second, a - b) | _progression(first + second, a + b)
    answer = rational(sum(solutions, Fraction(0))) * sp.pi

    def verify() -> str:
        sides: tuple[Callable[[Any], Any], Callable[[Any], Any]] = (
            getattr(mp, left),
            getattr(mp, right),
        )
        sign = -1 if negative else 1
        for solution in solutions:
            t = mp.pi * solution.numerator / solution.denominator
            close(sides[0](a * t), sign * sides[1](b * t), 1e-30)
        # With z = e^(it), the equation is a polynomial equation in z.
        units = {Fraction(0): 1, half: -sp.I, Fraction(1): -1, 3 * half: sp.I}
        u, v, middle = units[first], units[second], max(a, b)
        terms: dict[int, Any] = {}
        for power, value in (
            (middle + a, u),
            (middle - a, sp.conjugate(u)),
            (middle + b, -v),
            (middle - b, -sp.conjugate(v)),
        ):
            terms[power] = terms.get(power, 0) + value
        if _distinct_roots_on_the_circle(terms) != len(solutions):
            raise VerificationError("the polynomial in e^(it) has another number of roots")
        return "general solution against the roots of the polynomial in e^(ix) on the unit circle"

    sign = "-" if negative else ""
    shown = f"\\{left}\\left({latex(a * x)}\\right) = {sign}\\{right}\\left({latex(b * x)}\\right)"
    prompt = (
        f"Find the sum of all solutions of the equation ${shown}$ in the interval "
        f"$[0, 2 \\pi)$. Count every solution once."
    )
    return Draft(prompt, "number", answer, verify)


# --------------------------------------------------------------------------
# Inverse trigonometric functions
# --------------------------------------------------------------------------

_TRIANGLES = ((3, 4, 5), (5, 12, 13), (8, 15, 17), (7, 24, 25), (20, 21, 29))


def _times(first: tuple[Any, Any], second: tuple[Any, Any]) -> tuple[Any, Any]:
    """Return the cosine and the sine of the sum of two angles."""
    (c, s), (d, t) = first, second
    return sp.expand(c * d - s * t), sp.expand(s * d + c * t)


def _angle(rng: Rng, kind: str) -> tuple[tuple[Any, Any], str, Callable[[], Any]]:
    """Return an inverse value: its cosine and sine, its LaTeX, and its numerical value."""
    if kind == "arctan":
        ratio = Fraction(rng.nonzero(-5, 5), rng.randint(1, 5))
        if abs(ratio) == 1:
            raise Retry
        p, q = ratio.numerator, ratio.denominator
        length = sp.sqrt(p * p + q * q)
        pair = (q * length / (p * p + q * q), p * length / (p * p + q * q))
    else:
        *legs, hypotenuse = rng.choice(_TRIANGLES)
        leg = rng.choice(legs)
        other = legs[0] + legs[1] - leg
        ratio = Fraction(leg * rng.choice((-1, 1, 1)), hypotenuse)
        rest = sp.Rational(other, hypotenuse)
        pair = (rest, rational(ratio)) if kind == "arcsin" else (rational(ratio), rest)

    def value() -> Any:
        inverse = {"arcsin": mp.asin, "arccos": mp.acos, "arctan": mp.atan}[kind]
        return inverse(mp.mpf(ratio.numerator) / ratio.denominator)

    return pair, f"\\{kind}\\left({latex(rational(ratio))}\\right)", value


@harder_template(SUBJECT, "inverse_trig_value")
def inverse_trig_value(rng: Rng, level: int) -> Draft:
    """The exact value of sin, cos or tan of a combination of inverse values."""
    outer = rng.choice(("sin", "cos", "tan"))
    if level == 1:
        parts = [(1, "arcsin"), (rng.choice((-1, 1)), "arccos")]
    elif level == 2:
        parts = [(2, "arctan"), (rng.choice((-1, 1)), rng.choice(("arcsin", "arccos")))]
    else:
        parts = rng.choice((
            [(2, "arctan"), (rng.choice((-2, 2)), "arccos")],
            [(3, "arctan"), (rng.choice((-1, 1)), "arcsin")],
            [(2, "arctan"), (1, "arccos"), (-1, "arcsin")],
        ))
    parts = rng.shuffled(parts)
    if parts[0][0] < 0:
        raise Retry
    pair: tuple[Any, Any] = (sp.Integer(1), sp.Integer(0))
    shown, angles = "", []
    for count, kind in parts:
        (cosine, sine), text, value = _angle(rng, kind)
        for _ in range(abs(count)):
            pair = _times(pair, (cosine, sine if count > 0 else -sine))
        factor = "" if abs(count) == 1 else f"{abs(count)} "
        joint = "" if not shown else (" + " if count > 0 else " - ")
        shown += f"{joint}{factor}{text}"
        angles.append((count, value))
    cosine, sine = pair
    if outer == "tan" and cosine == 0:
        raise Retry
    exact = {"sin": sine, "cos": cosine, "tan": sine / cosine if cosine != 0 else None}[outer]
    answer = sp.radsimp(sp.simplify(exact))
    if answer in (-1, 0, 1):
        raise Retry

    def verify() -> str:
        total = mp.fsum(count * value() for count, value in angles)
        close(getattr(mp, outer)(total), numeric(answer), 1e-30)
        return "addition formulas in exact numbers against a 40-digit numerical evaluation"

    prompt = f"Find the exact value of $\\{outer}\\left({shown}\\right)$."
    return Draft(prompt, "number", answer, verify, forbid=_CIRCULAR)


# --------------------------------------------------------------------------
# Complex numbers
# --------------------------------------------------------------------------


def _gauss_power(value: tuple[int, int], count: int) -> tuple[int, int]:
    a, b = 1, 0
    for _ in range(count):
        a, b = a * value[0] - b * value[1], a * value[1] + b * value[0]
    return a, b


def _complex_text(value: tuple[int, int]) -> str:
    a, b = value
    part = "i" if abs(b) == 1 else f"{abs(b)} i"
    return f"\\left({a} {'+' if b > 0 else '-'} {part}\\right)"


@harder_template(SUBJECT, "complex_power")
def complex_power(rng: Rng, level: int) -> Draft:
    """The real and the imaginary part of a power of a complex number."""
    size = 3 if level == 1 else 4
    first = (rng.nonzero(-size, size), rng.nonzero(-size, size))
    count = {1: 5, 2: 7, 3: 6}[level] + rng.randint(0, 1)
    if abs(first[0]) == abs(first[1]):
        raise Retry  # a multiple of 1 + i is a routine case
    shown = f"{_complex_text(first)}^{{{count}}}"
    result = _gauss_power(first, count)
    second, other = (1, 0), 0
    if level == 3:
        second, other = (rng.nonzero(-3, 3), rng.nonzero(-3, 3)), rng.randint(2, 4)
        if abs(second[0]) == abs(second[1]):
            raise Retry
        shown += f" {_complex_text(second)}^{{{other}}}"
        factor = _gauss_power(second, other)
        result = (
            result[0] * factor[0] - result[1] * factor[1],
            result[0] * factor[1] + result[1] * factor[0],
        )
    if 0 in result:
        raise Retry

    def verify() -> str:
        size_ = mp.hypot(*first) ** count * mp.hypot(*second) ** other
        angle = count * mp.atan2(first[1], first[0]) + other * mp.atan2(second[1], second[0])
        close(size_ * mp.cos(angle), mp.mpf(result[0]), 1e-30)
        close(size_ * mp.sin(angle), mp.mpf(result[1]), 1e-30)
        return "repeated multiplication in whole numbers against the polar form"

    prompt = (
        f"Write ${shown}$ in the form $a + b i$ with real numbers $a$ and $b$. "
        f"Give the values of $a$ and $b$ in this order."
    )
    values = [sp.Integer(value) for value in result]
    return Draft(prompt, "tuple", values, verify, names=("a", "b"))


# --------------------------------------------------------------------------
# Equations whose usual solution gives false roots
# --------------------------------------------------------------------------

Side = Callable[[Any], Any]


def _quadratic_roots(b: int, c: int) -> list[Any]:
    """Return the real roots of x^2 + b x + c."""
    inside = b * b - 4 * c
    if inside <= 0:
        raise Retry
    root = sp.sqrt(inside)
    return [sp.expand((-b - root) / 2), sp.expand((-b + root) / 2)]


def _root_equation(rng: Rng) -> tuple[str, Side, list[Any], list[Any]]:
    """sqrt(a x + b) = c x + d, with one or two true roots."""
    c = rng.choice((-2, -1, 1, 2))
    d = rng.randint(-9, 9)
    first, second = rng.sample(range(-9, 13), 2)
    a = 2 * c * d + c * c * (first + second)
    b = d * d - c * c * first * second
    if a == 0 or 0 in (c * first + d, c * second + d):
        raise Retry
    true = [root for root in (first, second) if c * root + d > 0]
    if not true or (len(true) == 2 and rng.chance(1, 2)):
        raise Retry
    shown = f"\\sqrt{{{latex(a * x + b)}}} = {latex(c * x + d)}"

    def gap(t: Any) -> Any:
        return mp.sqrt(a * t + b) - (c * t + d) if a * t + b >= 0 else None

    return shown, gap, [sp.Integer(root) for root in true], []


def _log_equation(rng: Rng) -> tuple[str, Side, list[Any], list[Any]]:
    """Equations between logarithms, which hold only where every logarithm is defined."""
    base = rng.choice((2, 3, 5))
    kind = rng.choice(("sum", "double", "square"))
    if kind == "sum":
        p, q = rng.sample(range(-9, 10), 2)
        k = rng.randint(1, 5 if base == 2 else 3)
        if 0 in (p, q):
            raise Retry
        roots = _quadratic_roots(p + q, p * q - base**k)
        shown = (
            f"\\log_{{{base}}}\\left({latex(x + p)}\\right) + "
            f"\\log_{{{base}}}\\left({latex(x + q)}\\right) = {k}"
        )

        def gap(t: Any) -> Any:
            if t + p <= 0 or t + q <= 0:
                return None
            return mp.log((t + p) * (t + q)) - k * mp.log(base)

        found = [root for root in roots if numeric(root) + p > 0 and numeric(root) + q > 0]
        return shown, gap, found, roots
    # (x + p)^2 = q x + r, once with 2 log(x + p) and once with log((x + p)^2).
    p = rng.nonzero(-9, 9)
    first, second = rng.sample(range(-12, 13), 2)
    if rng.chance(1, 2):
        q = first + second + 2 * p
        r = p * p - first * second
        roots = [sp.Integer(first), sp.Integer(second)]
    else:
        q, r = rng.nonzero(-9, 9), rng.randint(-9, 20)
        roots = _quadratic_roots(2 * p - q, p * p - r)
    if q == 0 or any(numeric(root) + p == 0 for root in roots):
        raise Retry
    left = (
        f"2 \\log_{{{base}}}\\left({latex(x + p)}\\right)"
        if kind == "double"
        else f"\\log_{{{base}}}\\left(\\left({latex(x + p)}\\right)^{{2}}\\right)"
    )
    shown = f"{left} = \\log_{{{base}}}\\left({latex(q * x + r)}\\right)"

    def gap_of_logs(t: Any) -> Any:
        if q * t + r <= 0 or t + p == 0 or (kind == "double" and t + p < 0):
            return None
        return 2 * mp.log(abs(t + p)) - mp.log(q * t + r)

    found = [root for root in roots if kind == "square" or numeric(root) + p > 0]
    return shown, gap_of_logs, found, roots


def _absolute_equation(rng: Rng) -> tuple[str, Side, list[Any], list[Any]]:
    """|x^2 + p x + q| = r x + s, with up to four roots and at least one false one."""
    p, q = rng.randint(-9, 9), rng.randint(-20, 20)
    r, s = rng.nonzero(-6, 6), rng.randint(-15, 15)
    if p * p - 4 * q <= 0:
        raise Retry  # the absolute value would do nothing
    roots = [*_quadratic_roots(p - r, q - s), *_quadratic_roots(p + r, q + s)]
    if len({str(root) for root in roots}) < 4:
        raise Retry
    values = [r * numeric(root) + s for root in roots]
    if any(abs(value) < mp.mpf(10) ** -9 for value in values):
        raise Retry
    found = [root for root, value in zip(roots, values, strict=True) if value > 0]
    if len(found) in (0, 4):
        raise Retry
    shown = f"\\left|{latex(x**2 + p * x + q)}\\right| = {latex(r * x + s)}"

    def gap(t: Any) -> Any:
        return abs(t * t + p * t + q) - (r * t + s)

    return shown, gap, found, roots


def _edge(gap: Side, inside: Any, outside: Any) -> Any:
    """Return the last point, on the way out, at which a function has a value."""
    for _ in range(120):
        middle = (inside + outside) / 2
        if gap(middle) is None:
            outside = middle
        else:
            inside = middle
    return inside


def _roots_by_search(gap: Side, low: int, high: int) -> list[Any]:
    """Return the points at which a function changes its sign.

    The function is None where it is not defined; the search goes on to the edge
    of the part on which it is defined.
    """
    grid = [low + mp.mpf(index) / 23 + mp.mpf(1) / 1009 for index in range((high - low) * 23)]
    found = []
    for a, b in pairwise(grid):
        first, second = gap(a), gap(b)
        if first is None and second is None:
            continue
        start = _edge(gap, b, a) if first is None else a
        end = _edge(gap, a, b) if second is None else b
        if gap(start) * gap(end) < 0:
            found.append(mp.findroot(gap, (start, end), solver="anderson", verify=False))
    return found


@harder_template(SUBJECT, "equation_with_false_roots")
def equation_with_false_roots(rng: Rng, level: int) -> Draft:
    """An equation with a root, logarithms or an absolute value: all real solutions."""
    make = {1: _root_equation, 2: _log_equation, 3: _absolute_equation}[level]
    shown, gap, found, _ = make(rng)
    if not found or any(abs(numeric(root)) > 40 for root in found):
        raise Retry
    found = sorted(found, key=lambda root: float(sp.N(root)))
    if any(numeric(b) - numeric(a) < mp.mpf(1) / 8 for a, b in pairwise(found)):
        raise Retry

    def verify() -> str:
        searched = _roots_by_search(gap, -45, 45)
        if len(searched) != len(found):
            raise VerificationError(f"the search found {len(searched)} roots, not {len(found)}")
        for a, b in zip(searched, found, strict=True):
            close(a, numeric(b), 1e-15)
        return "algebraic roots that satisfy the equation against a numerical search for all roots"

    return Draft(f"Find all real solutions of the equation ${shown}$.", "set", found, verify)


# --------------------------------------------------------------------------
# How many solutions an equation has
# --------------------------------------------------------------------------

Real = Callable[[float], float]


def _zero_between(f: Real, low: float, high: float) -> float:
    """Return the zero of a function that has different signs at two points."""
    first = f(low)
    for _ in range(80):
        middle = (low + high) / 2
        if f(middle) * first > 0:
            low = middle
        else:
            high = middle
    return low


def _count_by_turning_points(gap: Real, slope: Real, low: float, high: float) -> int:
    """Return how often a function changes its sign, from its values where it turns."""
    grid = [low + (high - low) * index / 20_000 for index in range(20_001)]
    slopes = [slope(point) for point in grid]
    turns = [
        _zero_between(slope, a, b)
        for (a, b), (c, d) in zip(pairwise(grid), pairwise(slopes), strict=True)
        if c * d < 0
    ]
    values = [gap(point) for point in (low, *turns, high)]
    # Where the curves nearly touch, a sketch could not decide the question.
    if min(map(abs, values)) < 0.02:
        raise Retry
    return sum(1 for a, b in pairwise(values) if a * b < 0)


def _count_with_proof(
    gap: Real, slope: Real, limits: tuple[float, float], low: float, high: float
) -> int:
    """Return how many zeros a function has, with a proof for each of many small cells.

    The limits bound the first and the second derivative.  A cell holds no zero
    when the value in its middle is too far from zero, and at most one when the
    function rises, or falls, in the whole cell.
    """
    steepest, most_bent = limits
    width = (high - low) / 40_000
    count = 0
    for index in range(40_000):
        left, right = low + width * index, low + width * (index + 1)
        middle = (left + right) / 2
        if abs(gap(middle)) > steepest * width / 2:
            continue
        if abs(slope(middle)) <= most_bent * width / 2:
            raise VerificationError("a cell might hold two solutions")
        # A zero on a border belongs to the cell on its right.
        count += gap(left) == 0 or gap(left) * gap(right) < 0
    return count


def _wave_against_a_line(rng: Rng) -> tuple[str, Real, Real, tuple[float, ...]]:
    """Return sin(ax) = x/c or cos(ax) = x/c: the text, the difference, its slope, the bounds."""
    a, c, shift = rng.randint(1, 4), rng.randint(5, 40), rng.choice((0.0, math.pi / 2))
    if not 12 <= a * c <= 90:
        raise Retry
    wave = sp.cos(a * x) if shift else sp.sin(a * x)
    # Beyond c the line has left the strip between -1 and 1.
    return (
        f"{latex(wave)} = {latex(x / c)}",
        lambda t: math.sin(a * t + shift) - t / c,
        lambda t: a * math.cos(a * t + shift) - 1 / c,
        (a + 1 / c, a * a, -c - 0.5, c + 0.5),
    )


def _wave_against_the_logarithm(rng: Rng) -> tuple[str, Real, Real, tuple[float, ...]]:
    """Return a sin(bx) = ln x + c or a cos(bx) = ln x + c in the same form."""
    a, b, shift = rng.randint(2, 3), rng.randint(1, 6), rng.choice((0.0, math.pi / 2))
    c = rng.randint(-1, 1)
    wave = a * (sp.cos(b * x) if shift else sp.sin(b * x))
    # Outside of these ends the right side is larger in size than the wave can be.
    low, high = math.exp(-a - c) * 0.99, math.exp(a - c) * 1.01
    if b * high > 160:
        raise Retry
    return (
        f"{latex(wave)} = {latex(sp.log(x) + c)}",
        lambda t: a * math.sin(b * t + shift) - math.log(t) - c,
        lambda t: a * b * math.cos(b * t + shift) - 1 / t,
        (a * b + 1 / low, a * b * b + 1 / low**2, low, high),
    )


def _cubic_of_a_cubic(rng: Rng) -> Draft:
    """How many solutions f(f(x)) = k has, for a cubic f."""
    p, q, goal = rng.randint(2, 9), rng.randint(-6, 6), rng.randint(-3, 3)
    f = x**3 - p * x + q
    # The cubic turns at -s and s, where its values are q + crest and q - crest.
    s = math.sqrt(p / 3)
    crest = 2 * s**3

    def solutions(value: float) -> list[float]:
        if abs(abs(value - q) - crest) < 0.02:
            raise Retry
        ends = (-3.0 - p - abs(value - q), -s, s, 3.0 + p + abs(value - q))
        return [
            _zero_between(lambda t: t**3 - p * t + q - value, a, b)
            for a, b in pairwise(ends)
            if (a**3 - p * a + q - value) * (b**3 - p * b + q - value) < 0
        ]

    first = solutions(goal)
    if len(first) != 3:
        raise Retry
    count = sum(len(solutions(value)) for value in first)

    def verify() -> str:
        whole = sp.Poly(sp.expand(f.subs(x, f) - goal), x)
        if whole.count_roots() != count:
            raise VerificationError("Sturm's theorem gives another number of solutions")
        return "solutions step by step against Sturm's theorem for the whole polynomial"

    prompt = (
        f"Let $f(x) = {latex(f)}$. How many real solutions does the equation "
        f"$f(f(x)) = {goal}$ have?"
    )
    return Draft(prompt, "number", sp.Integer(count), verify)


@harder_template(SUBJECT, "number_of_solutions")
def number_of_solutions(rng: Rng, level: int) -> Draft:
    """How many real solutions an equation has that cannot be solved for x."""
    if level == 2:
        return _cubic_of_a_cubic(rng)
    make = _wave_against_a_line if level == 1 else _wave_against_the_logarithm
    shown, gap, slope, (steepest, most_bent, low, high) = make(rng)
    count = _count_by_turning_points(gap, slope, low, high)

    def verify() -> str:
        if _count_with_proof(gap, slope, (steepest, most_bent), low, high) != count:
            raise VerificationError("the count on small cells gives another number")
        return "signs where the difference turns against a count with a proof for each small cell"

    prompt = f"How many real solutions does the equation ${shown}$ have?"
    return Draft(prompt, "number", sp.Integer(count), verify)
