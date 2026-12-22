"""What the harder question types share: quadrature and exact power series."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from fractions import Fraction
from functools import lru_cache
from typing import Any

import sympy as sp
from mpmath import mp

from ...answers.expr import Bin, Call, Const, Neg, Node, Num, Sym
from ...answers.parse import normalize, parse_expression
from ..base import latex

_POWER_OF_LOG = re.compile(r"\\ln\{\\left\((?P<inside>[^()]*?) *\\right\)\}\^\{(?P<power>\d+)\}")


def clear_latex(expr: Any) -> str:
    """Return LaTeX in which a power of a logarithm cannot be read as a logarithm of a power."""
    return _POWER_OF_LOG.sub(
        r"\\left(\\ln{\\left(\g<inside> \\right)}\\right)^{\g<power>}", latex(expr)
    )


def prime_logs(expr: Any) -> Any:
    """Return a sum in which each logarithm of a whole number is one of a prime number."""
    return sp.expand(sp.expand_log(sp.expand(expr), force=True, factor=True))


_CALLS: dict[str, Callable[..., Any]] = {
    "sqrt": sp.sqrt,
    "root": sp.root,
    "abs": sp.Abs,
    "ln": sp.log,
    "logb": lambda base, value: sp.log(value) / sp.log(base),
    "exp": sp.exp,
    "sin": sp.sin,
    "cos": sp.cos,
    "tan": sp.tan,
    "cot": sp.cot,
    "asin": sp.asin,
    "acos": sp.acos,
    "atan": sp.atan,
}
_OPERATIONS: dict[str, Callable[[Any, Any], Any]] = {
    "+": lambda left, right: left + right,
    "-": lambda left, right: left - right,
    "*": lambda left, right: left * right,
    "/": lambda left, right: left / right,
    "^": lambda left, right: left**right,
}


def read_back(shown: str, *symbols: Any) -> Any:
    """Return the expression that some LaTeX shows, as the reader of the answers reads it.

    A question whose LaTeX is written by hand is computed from what it shows,
    so that it cannot show one formula and be answered for another.
    """
    known = {str(symbol): symbol for symbol in symbols}

    def build(node: Node) -> Any:
        if isinstance(node, Num):
            return sp.Rational(node.value.numerator, node.value.denominator)
        if isinstance(node, Sym):
            return known[node.name]
        if isinstance(node, Const):
            return {"pi": sp.pi, "e": sp.E}[node.name]
        if isinstance(node, Neg):
            return -build(node.arg)
        if isinstance(node, Bin):
            return _OPERATIONS[node.op](build(node.left), build(node.right))
        if isinstance(node, Call):
            return _CALLS[node.name](*map(build, node.args))
        raise ValueError(f"{shown} holds something that no question shows")

    return build(parse_expression(normalize(shown), variables=tuple(known), strict=True)[0].node)


# --------------------------------------------------------------------------
# Quadrature, for the second computation of an answer
# --------------------------------------------------------------------------


@lru_cache(maxsize=16)
def _legendre(count: int, digits: int) -> tuple[tuple[Any, Any], ...]:
    """Return the nodes and the weights of the Gauss-Legendre rule on [-1, 1]."""
    rule = []
    with mp.workdps(digits + 10):
        for index in range(1, count + 1):
            node = mp.cos(mp.pi * (index - mp.mpf(1) / 4) / (count + mp.mpf(1) / 2))
            slope = mp.mpf(1)
            for _ in range(60):
                before, value = mp.mpf(1), node
                for degree in range(2, count + 1):
                    ahead = ((2 * degree - 1) * node * value - (degree - 1) * before) / degree
                    before, value = value, ahead
                slope = count * (node * value - before) / (node * node - 1)
                step = value / slope
                node -= step
                if abs(step) < mp.mpf(10) ** (-digits - 5):
                    break
            rule.append((node, 2 / ((1 - node * node) * slope * slope)))
    return tuple(rule)


def gauss(f: Callable[[Any], Any], low: Any, high: Any, count: int = 12) -> Any:
    """Return the integral of a smooth function by the Gauss-Legendre rule.

    With ``count`` nodes the rule is exact, up to rounding, for a polynomial of
    a degree below twice that number.
    """
    middle, half = (mp.mpf(high) + low) / 2, (mp.mpf(high) - low) / 2
    return half * mp.fsum(w * f(middle + half * t) for t, w in _legendre(count, mp.dps))


def turn(f: Callable[[Any], Any], count: int = 24) -> Any:
    """Return the integral of a trigonometric polynomial over one full turn.

    The sum at equally spaced angles is exact, up to rounding, for a degree
    below ``count``.
    """
    step = 2 * mp.pi / count
    return step * mp.fsum(f(step * index) for index in range(count))


# --------------------------------------------------------------------------
# Power series with exact fractions: the coefficients from the constant on
# --------------------------------------------------------------------------

Series = list[Fraction]


def series(values: Sequence[int | Fraction], order: int) -> Series:
    """Return the first coefficients, filled with zeros up to the given order."""
    found = [Fraction(value) for value in values[: order + 1]]
    return found + [Fraction(0)] * (order + 1 - len(found))


def times(a: Series, b: Series) -> Series:
    """Return the product of two series."""
    return [sum((a[k] * b[n - k] for k in range(n + 1)), Fraction(0)) for n in range(len(a))]


def exponential(a: Series) -> Series:
    """Return exp of a series without a constant term."""
    if a[0] != 0:
        raise ValueError("the series has a constant term")
    b = [Fraction(1)]
    for n in range(1, len(a)):
        b.append(sum((k * a[k] * b[n - k] for k in range(1, n + 1)), Fraction(0)) / n)
    return b


def logarithm(a: Series) -> Series:
    """Return ln of a series with the constant term 1."""
    if a[0] != 1:
        raise ValueError("the constant term is not 1")
    b = [Fraction(0)]
    for n in range(1, len(a)):
        rest = sum((k * b[k] * a[n - k] for k in range(1, n)), Fraction(0))
        b.append(a[n] - rest / n)
    return b


def power(a: Series, exponent: Fraction | int) -> Series:
    """Return a power, with a fraction as the exponent, of a series with the constant term 1."""
    if a[0] != 1:
        raise ValueError("the constant term is not 1")
    b = [Fraction(1)]
    for n in range(1, len(a)):
        total = sum(
            ((exponent * k - (n - k)) * a[k] * b[n - k] for k in range(1, n + 1)), Fraction(0)
        )
        b.append(total / n)
    return b


def sine_and_cosine(a: Series) -> tuple[Series, Series]:
    """Return sin and cos of a series without a constant term."""
    if a[0] != 0:
        raise ValueError("the series has a constant term")
    sine, cosine = [Fraction(0)], [Fraction(1)]
    for n in range(1, len(a)):
        up = sum((k * a[k] * cosine[n - k] for k in range(1, n + 1)), Fraction(0)) / n
        down = sum((k * a[k] * sine[n - k] for k in range(1, n + 1)), Fraction(0)) / n
        sine.append(up)
        cosine.append(-down)
    return sine, cosine
