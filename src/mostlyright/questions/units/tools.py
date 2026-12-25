"""Helpers shared by the question types whose answer has a unit.

A question of this set gives every value with three significant figures and
states every constant that its answer depends on.  The reference is computed
from the values as they are printed, in exact arithmetic.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from fractions import Fraction
from typing import Any

import sympy as sp
from mpmath import mp

from ...prng import Rng
from ..base import Draft, VerificationError, numeric, rational

#: The acceleration of free fall, which every question that needs it states.
G = Fraction(981, 100)
GRAVITY = "Take g = 9.81 m/s²."
MINUS = "\u2212"
_SUPERSCRIPTS = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
_SUBSCRIPTS = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")


@dataclass(frozen=True, slots=True)
class Value:
    """A given value: the exact number, and the text that shows it in a question."""

    exact: Fraction
    text: str

    @property
    def sym(self) -> Any:
        """Return the value as an exact sympy number."""
        return rational(self.exact)


def three(exact: Fraction) -> str:
    """Return a number as text with three significant figures.

    A number below a thousandth is written with a power of ten.

    Raises:
        ValueError: the number has more than three significant figures, or is zero.
    """
    number = Decimal(exact.numerator) / Decimal(exact.denominator)
    if number == 0:
        raise ValueError("a given value is not zero")
    power = number.adjusted()
    rounded = number.quantize(Decimal(1).scaleb(power - 2))
    if rounded != number:
        raise ValueError(f"{exact} has more than three significant figures")
    sign = MINUS if number < 0 else ""
    if power < -3:
        return f"{sign}{abs(rounded).scaleb(-power):f} × {power_of_ten(power)}"
    return sign + format(abs(rounded), "f")


def value(exact: Fraction | int) -> Value:
    """Return a given value with its text of three significant figures."""
    return Value(Fraction(exact), three(Fraction(exact)))


def pick(rng: Rng, low: int, high: int, places: int, step: int = 1) -> Value:
    """Draw a whole number from ``low`` to ``high`` in steps, and move its point ``places`` left."""
    number = low + step * rng.below((high - low) // step + 1)
    return value(Fraction(number, 10**places) if places >= 0 else Fraction(number * 10**-places))


def rounded(number: Any) -> Value:
    """Return a number, exact or not, rounded to three significant figures, as a given value."""
    exact = Decimal(str(sp.N(sp.sympify(number), 25)))
    quantum = Decimal(1).scaleb(exact.adjusted() - 2)
    return value(Fraction(str(exact.quantize(quantum, ROUND_HALF_EVEN))))


def power_of_ten(exponent: int) -> str:
    """Return a power of ten as text: 10⁻⁵."""
    return "10" + str(exponent).translate(_SUPERSCRIPTS)


def scientific(mantissa: int, exponent: int) -> Value:
    """Return a value in powers of ten: the mantissa 180 and the exponent -5 give 1.80e-5."""
    if not 100 <= mantissa <= 999:
        raise ValueError("a mantissa has three digits")
    exact = Fraction(mantissa, 100) * Fraction(10) ** exponent
    return Value(exact, f"{three(Fraction(mantissa, 100))} × {power_of_ten(exponent)}")


def subscripts(text: str) -> str:
    """Return a text with its digits as subscripts."""
    return text.translate(_SUBSCRIPTS)


def degrees(angle: Value) -> Any:
    """Return an angle given in degrees as an exact sympy number of radians."""
    return angle.sym * sp.pi / 180


def mpf(number: Any) -> Any:
    """Return an exact or a floating-point number as a number of mpmath."""
    if isinstance(number, Fraction):
        return mp.mpf(number.numerator) / number.denominator
    if isinstance(number, (int, mp.mpf)):
        return mp.mpf(number)
    return numeric(number)


def agree(first: Any, second: Any, tolerance: float = 1e-25) -> None:
    """Require two numbers to agree to a relative tolerance.

    Raises:
        VerificationError: they differ.
    """
    one, other = mpf(first), mpf(second)
    if not abs(one - other) <= tolerance * max(abs(one), abs(other)):
        raise VerificationError(f"{mp.nstr(one, 25)} and {mp.nstr(other, 25)} differ")


def root(function: Callable[[Any], Any], guess: Any, end: Any = None) -> Any:
    """Return a root of a function, found numerically: near a guess, or between two ends.

    Near a guess the secant method is used, which is exact for a straight line: give two
    ends for any other function.  Between two ends the function must change its sign, and
    the root that is returned lies between them.

    Raises:
        VerificationError: the function has one sign at both ends, or the search did not
            end at a real number between them.
    """
    if end is None:
        found = mp.findroot(function, mpf(guess))
    else:
        low, high = mpf(guess), mpf(end)
        at_low, at_high = function(low), function(high)
        if at_low == 0 or at_high == 0:
            return low if at_low == 0 else high
        if (at_low > 0) == (at_high > 0):
            raise VerificationError("the function has one sign at both ends of the search")
        found = mp.findroot(function, (low, high), solver="anderson")
        if isinstance(found, mp.mpf) and not low <= found <= high:
            raise VerificationError("the search for a root left the two ends")
    if not isinstance(found, mp.mpf) or not mp.isfinite(found):
        raise VerificationError("the search for a root did not end at a real number")
    return found


def quantity(prompt: str, answer: Any, unit: str, verify: Callable[[], str]) -> Draft:
    """Return the draft of a question that asks for a number with a unit."""
    return Draft(prompt, "quantity", answer, verify, unit=unit)
