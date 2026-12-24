"""Arithmetic expressions: a small tree, bounded evaluation and derivatives.

A final answer is read into the tree defined here and then evaluated.  Whole
numbers and fractions stay exact; everything else is computed to 60
significant digits.  Nothing in this module runs Python code taken from an
answer, and every operation is bounded in size, so reading and comparing an
answer always ends.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

import mpmath

#: A private arithmetic context.  It never changes mpmath's global precision.
CTX = mpmath.MPContext()
CTX.dps = 60

#: Two values are taken as equal when they agree to this relative tolerance.
EQUAL_TOLERANCE = CTX.mpf(10) ** -40

_MAX_EXACT_BITS = 40_000
_MAX_DECIMAL_DIGITS = 5_000
_MAX_BINARY_MAGNITUDE = int(_MAX_DECIMAL_DIGITS * 3.33)
_MAX_EXACT_EXPONENT = 4_096
_MAX_ROOT_INDEX = 64
_MAX_FACTORIAL = 170

Number = Fraction | Any  # a Fraction, or an mpf of the private context


class EvalError(ValueError):
    """The expression has no real value (for example a division by zero)."""


class TooComplex(ValueError):
    """The expression is larger than the limits this checker works within."""


class UnsupportedDerivative(ValueError):
    """The expression cannot be differentiated by this module."""


@dataclass(frozen=True, slots=True)
class Num:
    """A number literal.  ``decimals`` is set when it was written as a decimal."""

    value: Fraction
    decimals: int | None = None


@dataclass(frozen=True, slots=True)
class Sym:
    """A variable such as ``x``."""

    name: str


@dataclass(frozen=True, slots=True)
class Const:
    """A named constant: ``pi`` or ``e``."""

    name: str


@dataclass(frozen=True, slots=True)
class Inf:
    """Positive infinity."""


@dataclass(frozen=True, slots=True)
class Neg:
    """A negated expression."""

    arg: Node


@dataclass(frozen=True, slots=True)
class Bin:
    """A binary operation: ``+``, ``-``, ``*``, ``/`` or ``^``."""

    op: str
    left: Node
    right: Node


@dataclass(frozen=True, slots=True)
class Call:
    """A function applied to its arguments."""

    name: str
    args: tuple[Node, ...]


@dataclass(frozen=True, slots=True)
class Fact:
    """A factorial."""

    arg: Node


Node = Num | Sym | Const | Inf | Neg | Bin | Call | Fact

ZERO = Num(Fraction(0))
ONE = Num(Fraction(1))
TWO = Num(Fraction(2))
THREE = Num(Fraction(3))

#: Functions of one argument that the evaluator knows.
UNARY_FUNCTIONS = frozenset({
    "sqrt",
    "cbrt",
    "abs",
    "sign",
    "ln",
    "log10",
    "log2",
    "exp",
    "sin",
    "cos",
    "tan",
    "cot",
    "sec",
    "csc",
    "asin",
    "acos",
    "atan",
    "sinh",
    "cosh",
    "tanh",
    "asinh",
    "acosh",
    "atanh",
})
#: Functions of two arguments: ``root(value, index)`` and ``logb(base, value)``.
BINARY_FUNCTIONS = frozenset({"root", "logb"})


def _is_float(value: Number) -> bool:
    return not isinstance(value, Fraction)


def to_float(value: Number) -> Any:
    """Return the value as a 60-digit floating-point number."""
    if isinstance(value, Fraction):
        return CTX.mpf(value.numerator) / CTX.mpf(value.denominator)
    return value


def _exact(value: Fraction) -> Fraction:
    if (
        value.numerator.bit_length() > _MAX_EXACT_BITS
        or value.denominator.bit_length() > _MAX_EXACT_BITS
    ):
        raise TooComplex("an exact number grew too large")
    return value


def _real(value: Any) -> Any:
    if CTX.isnan(value):
        raise EvalError("the value is not a number")
    if value != 0 and not CTX.isinf(value) and abs(CTX.mag(value)) > _MAX_BINARY_MAGNITUDE:
        raise TooComplex("a value is too large or too small to compare")
    return value


def _arithmetic(op: str, left: Number, right: Number) -> Number:
    if isinstance(left, Fraction) and isinstance(right, Fraction):
        if op == "+":
            return _exact(left + right)
        if op == "-":
            return _exact(left - right)
        if op == "*":
            return _exact(left * right)
        if right == 0:
            raise EvalError("division by zero")
        return _exact(left / right)
    a, b = to_float(left), to_float(right)
    if op == "+":
        return _real(a + b)
    if op == "-":
        return _real(a - b)
    if op == "*":
        return _real(a * b)
    if b == 0:
        raise EvalError("division by zero")
    return _real(a / b)


def arithmetic(op: str, left: Number, right: Number) -> Number:
    """Add, subtract, multiply or divide two values: exactly when both are rational.

    Raises:
        EvalError: division by zero.
    """
    return _arithmetic(op, left, right)


def _integer_root(value: int, index: int) -> int | None:
    """Return the exact ``index``-th root of a non-negative integer, if any."""
    if value < 0:
        return None
    if value < 2:
        return value
    guess = 1 << ((value.bit_length() + index - 1) // index)
    while True:
        better = ((index - 1) * guess + value // guess ** (index - 1)) // index
        if better >= guess:
            break
        guess = better
    return guess if guess**index == value else None


def _exact_rational_power(base: Fraction, exponent: Fraction) -> Fraction | None:
    """Return ``base ** exponent`` when the result is an exact fraction."""
    index = exponent.denominator
    if index > _MAX_ROOT_INDEX or abs(exponent.numerator) > 64:
        return None
    negative = base < 0
    if negative and index % 2 == 0:
        return None
    magnitude = -base if negative else base
    if max(magnitude.numerator.bit_length(), magnitude.denominator.bit_length()) > 4_000:
        return None
    top = _integer_root(magnitude.numerator, index)
    bottom = _integer_root(magnitude.denominator, index)
    if top is None or bottom is None or bottom == 0:
        return None
    root = Fraction(top, bottom)
    if negative:
        root = -root
    if root == 0 and exponent < 0:
        return None
    return _exact(root**exponent.numerator)


def _positive_power(base: Any, exponent: Any) -> Any:
    """Return ``base ** exponent`` for a positive floating-point base."""
    if CTX.isinf(base) or CTX.isinf(exponent):
        if CTX.isinf(base):
            if exponent > 0:
                return CTX.inf
            if exponent < 0:
                return CTX.zero
            raise EvalError("infinity to the power zero")
        if base == 1:
            raise EvalError("one to an infinite power")
        grows = (base > 1) == (exponent > 0)
        return CTX.inf if grows else CTX.zero
    if abs(exponent * CTX.log10(base)) > _MAX_DECIMAL_DIGITS:
        raise TooComplex("a power is too large or too small to compare")
    return _real(CTX.power(base, exponent))


def _float_power(base: Any, exponent: Number) -> Number:
    """Return a real power of a floating-point base, or raise ``EvalError``."""
    if base == 0:
        if exponent > 0:
            return Fraction(0)
        raise EvalError("zero to a non-positive power")
    if base > 0:
        return _positive_power(base, to_float(exponent))
    # A negative base has a real power only for some exponents.
    if _is_float(exponent):
        if CTX.isinf(exponent) or not CTX.isint(exponent):
            raise EvalError("a negative number to a non-integer power")
        if abs(exponent) > 10**9:
            raise TooComplex("a power is too large to compare")
        exponent = Fraction(int(exponent))
    if exponent.denominator % 2 == 0:
        raise EvalError("an even root of a negative number")
    sign = -1 if exponent.numerator % 2 else 1
    return sign * _positive_power(-base, to_float(exponent))


def _power(base: Number, exponent: Number) -> Number:
    if isinstance(exponent, Fraction) and isinstance(base, Fraction):
        if exponent == 0:
            return Fraction(1)
        if exponent.denominator == 1:
            count = exponent.numerator
            if base == 0:
                if count > 0:
                    return Fraction(0)
                raise EvalError("zero to a negative power")
            size = max(base.numerator.bit_length(), base.denominator.bit_length())
            if abs(count) <= _MAX_EXACT_EXPONENT and size * abs(count) <= _MAX_EXACT_BITS:
                return base**count
        else:
            exact = _exact_rational_power(base, exponent)
            if exact is not None:
                return exact
    return _float_power(to_float(base), exponent)


def _finite(value: Any, what: str) -> Any:
    if CTX.isinf(value):
        raise EvalError(f"{what} of an infinite value")
    return value


def _call(name: str, args: list[Number]) -> Number:  # ruff: ignore[too-many-return-statements, too-many-branches]
    if name in BINARY_FUNCTIONS:
        if len(args) != 2:
            raise EvalError(f"{name} takes two arguments")
        first, second = args
        if name == "root":
            if (
                not isinstance(second, Fraction)
                or second.denominator != 1
                or not 2 <= second.numerator <= _MAX_ROOT_INDEX
            ):
                raise EvalError("the index of a root must be a small whole number")
            return _power(first, Fraction(1, second.numerator))
        base, value = to_float(first), to_float(second)
        if base <= 0 or base == 1 or value <= 0:
            raise EvalError("a logarithm of a non-positive number or a bad base")
        if CTX.isinf(base):
            raise EvalError("a logarithm with an infinite base")
        if CTX.isinf(value):
            return CTX.inf if base > 1 else -CTX.inf
        return _real(CTX.log(value) / CTX.log(base))
    if name not in UNARY_FUNCTIONS or len(args) != 1:
        raise EvalError(f"unknown function {name}")
    arg = args[0]
    if name == "sqrt":
        return _power(arg, Fraction(1, 2))
    if name == "cbrt":
        return _power(arg, Fraction(1, 3))
    if name == "abs":
        return abs(arg)
    if name == "sign":
        return Fraction((arg > 0) - (arg < 0))
    x = to_float(arg)
    if name in ("ln", "log10", "log2"):
        if x <= 0:
            raise EvalError("a logarithm of a non-positive number")
        if CTX.isinf(x):
            return CTX.inf
        if isinstance(arg, Fraction) and arg == 1:
            return Fraction(0)
        natural = CTX.log(x)
        if name == "log10":
            return _real(natural / CTX.log(10))
        if name == "log2":
            return _real(natural / CTX.log(2))
        return _real(natural)
    if name == "exp":
        if isinstance(arg, Fraction) and arg == 0:
            return Fraction(1)
        if CTX.isinf(x):
            return CTX.inf if x > 0 else CTX.zero
        if abs(x) > 2.31 * _MAX_DECIMAL_DIGITS:
            raise TooComplex("an exponential is too large or too small to compare")
        return _real(CTX.exp(x))
    if name == "atan":
        return _real(CTX.atan(x))
    if name == "tanh":
        if CTX.isinf(x):
            return CTX.one if x > 0 else -CTX.one
        return _real(CTX.tanh(x))
    if name in ("sinh", "cosh"):
        if CTX.isinf(x):
            return CTX.inf if (name == "cosh" or x > 0) else -CTX.inf
        if abs(x) > 2.31 * _MAX_DECIMAL_DIGITS:
            raise TooComplex("a hyperbolic function is too large to compare")
        return _real(CTX.sinh(x) if name == "sinh" else CTX.cosh(x))
    if name == "asinh":
        return _real(CTX.asinh(_finite(x, "asinh")))
    if name == "acosh":
        if x < 1:
            raise EvalError("acosh of a number below one")
        return _real(CTX.acosh(_finite(x, "acosh")))
    if name == "atanh":
        if abs(x) >= 1:
            raise EvalError("atanh outside the open interval from -1 to 1")
        return _real(CTX.atanh(x))
    if name in ("asin", "acos"):
        if abs(x) > 1:
            raise EvalError(f"{name} of a number outside -1 to 1")
        return _real(CTX.asin(x) if name == "asin" else CTX.acos(x))
    # The remaining names are the circular functions.
    _finite(x, name)
    sine, cosine = CTX.sin(x), CTX.cos(x)
    if name == "sin":
        return _real(sine)
    if name == "cos":
        return _real(cosine)
    if name in ("tan", "sec"):
        if cosine == 0:
            raise EvalError(f"{name} is not defined here")
        return _real(sine / cosine if name == "tan" else 1 / cosine)
    if sine == 0:
        raise EvalError(f"{name} is not defined here")
    return _real(cosine / sine if name == "cot" else 1 / sine)


def evaluate(node: Node, env: Mapping[str, Number] | None = None) -> Number:
    """Return the value of an expression, exact when it is a fraction.

    Raises:
        EvalError: the expression has no real value.
        TooComplex: the expression is outside the size limits.
    """
    if isinstance(node, Num):
        return node.value
    if isinstance(node, Sym):
        if env is None or node.name not in env:
            raise EvalError(f"no value for {node.name}")
        return env[node.name]
    if isinstance(node, Const):
        return +CTX.pi if node.name == "pi" else +CTX.e
    if isinstance(node, Inf):
        return CTX.inf
    if isinstance(node, Neg):
        return -evaluate(node.arg, env)
    if isinstance(node, Bin):
        left = evaluate(node.left, env)
        right = evaluate(node.right, env)
        if node.op == "^":
            return _power(left, right)
        return _arithmetic(node.op, left, right)
    if isinstance(node, Call):
        return _call(node.name, [evaluate(arg, env) for arg in node.args])
    value = evaluate(node.arg, env)
    if not isinstance(value, Fraction) or value.denominator != 1 or value < 0:
        raise EvalError("a factorial of something that is not a whole number")
    if value > _MAX_FACTORIAL:
        raise TooComplex("a factorial is too large to compare")
    return Fraction(math.factorial(value.numerator))


def values_equal(left: Number, right: Number) -> bool:
    """Tell whether two values are equal: exactly, or to 40 significant digits."""
    if isinstance(left, Fraction) and isinstance(right, Fraction):
        return left == right
    a, b = to_float(left), to_float(right)
    if CTX.isinf(a) or CTX.isinf(b):
        return bool(a == b)
    scale = max(CTX.one, abs(a), abs(b))
    return bool(abs(a - b) <= EQUAL_TOLERANCE * scale)


def relative_difference(left: Number, right: Number) -> Any:
    """Return ``|left - right|`` divided by the larger size (at least 1e-30)."""
    a, b = to_float(left), to_float(right)
    if CTX.isinf(a) or CTX.isinf(b):
        return CTX.zero if a == b else CTX.inf
    scale = max(abs(a), abs(b), CTX.mpf(10) ** -30)
    return abs(a - b) / scale


def depends_on(node: Node, name: str) -> bool:
    """Tell whether the expression contains the variable ``name``."""
    if isinstance(node, Sym):
        return node.name == name
    if isinstance(node, (Num, Const, Inf)):
        return False
    if isinstance(node, (Neg, Fact)):
        return depends_on(node.arg, name)
    if isinstance(node, Bin):
        return depends_on(node.left, name) or depends_on(node.right, name)
    return any(depends_on(arg, name) for arg in node.args)


def symbols(node: Node) -> set[str]:
    """Return the names of all variables in the expression."""
    if isinstance(node, Sym):
        return {node.name}
    if isinstance(node, (Num, Const, Inf)):
        return set()
    if isinstance(node, (Neg, Fact)):
        return symbols(node.arg)
    if isinstance(node, Bin):
        return symbols(node.left) | symbols(node.right)
    found: set[str] = set()
    for arg in node.args:
        found |= symbols(arg)
    return found


def function_names(node: Node) -> set[str]:
    """Return the names of all functions used in the expression."""
    if isinstance(node, (Num, Sym, Const, Inf)):
        return set()
    if isinstance(node, (Neg, Fact)):
        return function_names(node.arg)
    if isinstance(node, Bin):
        return function_names(node.left) | function_names(node.right)
    found = {node.name}
    for arg in node.args:
        found |= function_names(arg)
    return found


def has_decimal(node: Node) -> bool:
    """Tell whether any number in the expression was written as a decimal."""
    if isinstance(node, Num):
        return node.decimals is not None and node.decimals > 0
    if isinstance(node, (Sym, Const, Inf)):
        return False
    if isinstance(node, (Neg, Fact)):
        return has_decimal(node.arg)
    if isinstance(node, Bin):
        return has_decimal(node.left) or has_decimal(node.right)
    return any(has_decimal(arg) for arg in node.args)


def pure_decimal(node: Node) -> tuple[Fraction, int] | None:
    """Return (value, decimals) when the expression is one decimal number."""
    sign = 1
    while isinstance(node, Neg):
        sign = -sign
        node = node.arg
    if isinstance(node, Num) and node.decimals is not None and node.decimals > 0:
        return sign * node.value, node.decimals
    return None


def _mul(left: Node, right: Node) -> Node:
    return Bin("*", left, right)


def _div(left: Node, right: Node) -> Node:
    return Bin("/", left, right)


def _square(node: Node) -> Node:
    return Bin("^", node, TWO)


def _call_derivative(node: Call, var: str) -> Node:  # ruff: ignore[too-many-return-statements, too-many-branches]
    name = node.name
    if name == "root":
        value, index = node.args
        if depends_on(index, var):
            raise UnsupportedDerivative("a root with a variable index")
        power = _div(ONE, index)
        inner = _mul(power, Bin("^", value, Bin("-", power, ONE)))
        return _mul(inner, derivative(value, var))
    if name == "logb":
        base, value = node.args
        if depends_on(base, var):
            raise UnsupportedDerivative("a logarithm with a variable base")
        return _div(derivative(value, var), _mul(value, Call("ln", (base,))))
    (u,) = node.args
    du = derivative(u, var)
    if name == "sqrt":
        return _div(du, _mul(TWO, node))
    if name == "cbrt":
        return _div(du, _mul(THREE, _square(node)))
    if name == "abs":
        return _mul(Call("sign", (u,)), du)
    if name == "sign":
        return ZERO
    if name == "ln":
        return _div(du, u)
    if name == "log10":
        return _div(du, _mul(u, Call("ln", (Num(Fraction(10)),))))
    if name == "log2":
        return _div(du, _mul(u, Call("ln", (TWO,))))
    if name == "exp":
        return _mul(node, du)
    if name == "sin":
        return _mul(Call("cos", (u,)), du)
    if name == "cos":
        return Neg(_mul(Call("sin", (u,)), du))
    if name == "tan":
        return _div(du, _square(Call("cos", (u,))))
    if name == "cot":
        return Neg(_div(du, _square(Call("sin", (u,)))))
    if name == "sec":
        return _mul(_mul(node, Call("tan", (u,))), du)
    if name == "csc":
        return Neg(_mul(_mul(node, Call("cot", (u,))), du))
    if name == "asin":
        return _div(du, Call("sqrt", (Bin("-", ONE, _square(u)),)))
    if name == "acos":
        return Neg(_div(du, Call("sqrt", (Bin("-", ONE, _square(u)),))))
    if name == "atan":
        return _div(du, Bin("+", ONE, _square(u)))
    if name == "sinh":
        return _mul(Call("cosh", (u,)), du)
    if name == "cosh":
        return _mul(Call("sinh", (u,)), du)
    if name == "tanh":
        return _div(du, _square(Call("cosh", (u,))))
    if name == "asinh":
        return _div(du, Call("sqrt", (Bin("+", _square(u), ONE),)))
    if name == "acosh":
        return _div(du, Call("sqrt", (Bin("-", _square(u), ONE),)))
    if name == "atanh":
        return _div(du, Bin("-", ONE, _square(u)))
    raise UnsupportedDerivative(f"no derivative rule for {name}")


def derivative(node: Node, var: str) -> Node:
    """Return the derivative of the expression with respect to ``var``.

    The result is not simplified; it is meant to be evaluated at points.
    """
    if not depends_on(node, var):
        return ZERO
    if isinstance(node, Sym):
        return ONE
    if isinstance(node, Neg):
        return Neg(derivative(node.arg, var))
    if isinstance(node, Fact):
        raise UnsupportedDerivative("a factorial of a variable")
    if isinstance(node, Call):
        return _call_derivative(node, var)
    if not isinstance(node, Bin):
        raise UnsupportedDerivative("an unexpected kind of expression")
    left, right = node.left, node.right
    d_left, d_right = derivative(left, var), derivative(right, var)
    if node.op in ("+", "-"):
        return Bin(node.op, d_left, d_right)
    # A constant factor is kept outside, so that the derivative of 6*ln(x) is
    # 6*(1/x): it has a value for negative x, where ln(x) itself has none.
    constant_left = not depends_on(left, var)
    constant_right = not depends_on(right, var)
    if node.op == "*":
        if constant_left:
            return _mul(left, d_right)
        if constant_right:
            return _mul(d_left, right)
        return Bin("+", _mul(d_left, right), _mul(left, d_right))
    if node.op == "/":
        if constant_right:
            return _div(d_left, right)
        if constant_left:
            return Neg(_div(_mul(left, d_right), _square(right)))
        top = Bin("-", _mul(d_left, right), _mul(left, d_right))
        return _div(top, _square(right))
    if not depends_on(right, var):
        return _mul(_mul(right, Bin("^", left, Bin("-", right, ONE))), d_left)
    if not depends_on(left, var):
        return _mul(_mul(node, Call("ln", (left,))), d_right)
    inner = Bin("+", _mul(d_right, Call("ln", (left,))), _div(_mul(right, d_left), left))
    return _mul(node, inner)
