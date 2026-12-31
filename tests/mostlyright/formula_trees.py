"""Formulas as trees, computed here with mpmath, for the tests of the page "Check an answer".

A tree is written out for the page with every bracket, and its value comes from
mpmath, strictly: a part without a real value leaves the whole without one.  The
derivative of a tree is made by the rules of differentiation, written out here a
second time.  Nothing of the page's own code is used, so the tests compare two
computations that share no line.
"""

from __future__ import annotations

import random
from fractions import Fraction
from typing import Any

import mpmath as mp

Tree = tuple[Any, ...]


class Undefined(Exception):
    """A formula has no real value at a point."""


FUNCTIONS = [
    "sin", "cos", "tan", "sec", "csc", "cot", "exp", "ln", "sqrt", "cbrt", "abs",
    "asin", "acos", "atan", "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
    "sech", "csch", "coth", "asec", "acsc", "log10", "log2",
]  # fmt: skip
COMMON = ["sin", "cos", "exp", "ln", "sqrt", "tan", "atan"]
DECIMALS = ["0.5", "1.25", "0.1", "2.7", "0.3", "1.5", "0.75", "3.14", "0.01"]
POWERS = [2, 3, 2, -1, -2, 4, 5, 0, 1]
ROOTS = [(1, 2), (3, 2), (-1, 2), (1, 3), (2, 3), (5, 2), (1, 4)]
ZERO, ONE, TWO, THREE = ("int", 0), ("int", 1), ("int", 2), ("int", 3)


def leaf(rng: random.Random, two: bool) -> Tree:
    """Return a letter or a number; with two, the second letter a can come."""
    pick = rng.random()
    if pick < 0.42:
        return ("x",)
    if pick < 0.50 and two:
        return ("a",)
    if pick < 0.74:
        return ("int", rng.randint(1, 9))
    if pick < 0.86:
        return ("dec", rng.choice(DECIMALS))
    if pick < 0.93:
        return ("rat", rng.randint(1, 7), rng.randint(2, 9))
    return rng.choice([("pi",), ("e",)])


def tree(rng: random.Random, depth: int, two: bool) -> Tree:
    """Return a random formula of at most this depth."""
    if depth == 0 or rng.random() < 0.12:
        return leaf(rng, two)
    pick = rng.random()
    if pick < 0.30:
        name = rng.choice(COMMON) if rng.random() < 0.6 else rng.choice(FUNCTIONS)
        return ("fn", name, tree(rng, depth - 1, two))
    if pick < 0.36:
        return ("neg", tree(rng, depth - 1, two))
    if pick < 0.50:
        base = tree(rng, depth - 1, two)
        if rng.random() < 0.7:
            return ("pow", base, ("int", rng.choice(POWERS)))
        if rng.random() < 0.7:
            return ("pow", base, ("rat", *rng.choice(ROOTS)))
        return ("pow", base, tree(rng, depth - 1, two))
    op = rng.choice(["add", "add", "sub", "sub", "mul", "mul", "mul", "div", "div"])
    return (op, tree(rng, depth - 1, two), tree(rng, depth - 1, two))


def text(t: Tree) -> str:
    """Return a tree as the page reads it, with every bracket and every sign."""
    kind = t[0]
    if kind in ("x", "a", "pi", "e"):
        return str(kind)
    if kind == "int":
        return str(t[1]) if t[1] >= 0 else f"(-{-t[1]})"
    if kind == "dec":
        return str(t[1])
    if kind == "rat":
        return f"({t[1]}/{t[2]})" if t[1] >= 0 else f"(-{-t[1]}/{t[2]})"
    if kind == "neg":
        return f"(-{text(t[1])})"
    if kind == "fn":
        return f"{t[1]}({text(t[2])})"
    if kind == "pow":
        return f"({text(t[1])})^({text(t[2])})"
    sign = {"add": " + ", "sub": " - ", "mul": "*", "div": "/"}[kind]
    return f"(({text(t[1])}){sign}({text(t[2])}))"


def has(t: Tree, kind: str) -> bool:
    """Say whether a tree has a part of this kind."""
    return t[0] == kind or any(isinstance(part, tuple) and has(part, kind) for part in t[1:])


def _exact(t: Tree) -> Fraction | None:
    """Return the value of a tree of whole numbers and decimals as a fraction, or None."""
    kind = t[0]
    if kind in ("int", "dec"):
        return Fraction(t[1])
    if kind == "rat":
        return Fraction(t[1], t[2])
    parts = [_exact(part) for part in t[1:] if isinstance(part, tuple)]
    if kind == "fn" or not parts or None in parts:
        return None
    a, b = (parts * 2)[:2]
    assert a is not None and b is not None
    if kind == "neg":
        return -a
    if kind == "add":
        return a + b
    if kind == "sub":
        return a - b
    if kind == "mul":
        return a * b
    if kind == "div":
        return a / b if b else None
    return a ** int(b) if b.denominator == 1 and (a or b >= 0) else None


def _power(a: Any, b: Any, exact: Fraction | None) -> Any:
    """Return a power; `exact` is the exponent as a fraction, when it is one.

    A negative number has a real power also when the exponent is a fraction in lowest
    terms with an odd bottom, as in the checker of the guide: (-8)^(2/3) is 4.
    """
    if b == mp.floor(b):
        if a == 0:
            if b >= 0:
                return mp.mpf(0 if b > 0 else 1)
            raise Undefined
        return mp.power(a, int(b))
    if a > 0:
        return mp.power(a, b)
    if a == 0 and b > 0:
        return mp.mpf(0)
    if a < 0 and exact is not None and exact.denominator % 2:
        return mp.power(-a, b) * (-1 if exact.numerator % 2 else 1)
    raise Undefined


def _function(name: str, v: Any) -> Any:  # ruff: ignore[too-many-return-statements, too-many-branches]
    if name == "sin":
        return mp.sin(v)
    if name == "cos":
        return mp.cos(v)
    if name in ("tan", "sec"):
        c = mp.cos(v)
        if c == 0:
            raise Undefined
        return mp.sin(v) / c if name == "tan" else 1 / c
    if name in ("csc", "cot"):
        s = mp.sin(v)
        if s == 0:
            raise Undefined
        return 1 / s if name == "csc" else mp.cos(v) / s
    if name == "exp":
        return mp.exp(v)
    if name in ("ln", "log10", "log2"):
        if v <= 0:
            raise Undefined
        return mp.log(v) / {"ln": 1, "log10": mp.log(10), "log2": mp.log(2)}[name]
    if name == "sqrt":
        if v < 0:
            raise Undefined
        return mp.sqrt(v)
    if name == "cbrt":
        return mp.sign(v) * mp.power(abs(v), mp.mpf(1) / 3) if v != 0 else mp.mpf(0)
    if name == "abs":
        return abs(v)
    if name in ("asin", "acos"):
        if abs(v) > 1:
            raise Undefined
        return mp.asin(v) if name == "asin" else mp.acos(v)
    if name == "atan":
        return mp.atan(v)
    if name == "sinh":
        return mp.sinh(v)
    if name == "cosh":
        return mp.cosh(v)
    if name == "tanh":
        return mp.tanh(v)
    if name == "sech":
        return 1 / mp.cosh(v)
    if name in ("csch", "coth"):
        if v == 0:
            raise Undefined
        return 1 / mp.sinh(v) if name == "csch" else mp.cosh(v) / mp.sinh(v)
    if name == "asinh":
        return mp.asinh(v)
    if name == "acosh":
        if v < 1:
            raise Undefined
        return mp.acosh(v)
    if name == "atanh":
        if abs(v) >= 1:
            raise Undefined
        return mp.atanh(v)
    if name in ("asec", "acsc"):
        if v == 0 or abs(1 / v) > 1:
            raise Undefined
        return mp.acos(1 / v) if name == "asec" else mp.asin(1 / v)
    raise KeyError(name)


def _value(t: Tree, env: dict[str, Any]) -> Any:
    kind = t[0]
    if kind in ("x", "a"):
        return env[kind]
    if kind in ("int", "dec"):
        return mp.mpf(t[1])
    if kind == "rat":
        return mp.mpf(t[1]) / t[2]
    if kind == "pi":
        return +mp.pi
    if kind == "e":
        return +mp.e
    if kind == "neg":
        return -_value(t[1], env)
    if kind == "fn":
        out = _function(t[1], _value(t[2], env))
    elif kind == "pow":
        out = _power(_value(t[1], env), _value(t[2], env), _exact(t[2]))
    else:
        a, b = _value(t[1], env), _value(t[2], env)
        if kind == "add":
            out = a + b
        elif kind == "sub":
            out = a - b
        elif kind == "mul":
            out = a * b
        else:
            if b == 0:
                raise Undefined
            out = a / b
    if not mp.isfinite(out) or mp.im(out) != 0:
        raise Undefined
    return out


def at(t: Tree, env: dict[str, Any]) -> Any:
    """Return the value of a tree at a point, or None where it has none.

    It is computed twice, to 60 and to 110 digits.  A value that is zero in exact
    arithmetic comes out as rounding noise that changes with the number of digits:
    it is returned as 0.  Noise that is not small, as after a division by such a
    zero, has no value.
    """
    found = []
    for digits in (60, 110):
        with mp.workdps(digits):
            try:
                found.append(_value(t, {name: mp.mpf(v) for name, v in env.items()}))
            except (Undefined, ZeroDivisionError, OverflowError, ValueError):
                found.append(None)
    low, high = found
    if low is None or high is None:
        return None
    if abs(low - high) <= mp.mpf("1e-25") * abs(high):
        return high
    tiny = mp.mpf("1e-40")
    return mp.mpf(0) if abs(low) < tiny and abs(high) < tiny else None


def slope(t: Tree, env: dict[str, Any]) -> Any:
    """Return the derivative for x at a point by numerical differentiation, or None."""

    with mp.workdps(60):
        fixed = {name: mp.mpf(v) for name, v in env.items()}

        def of(x: Any) -> Any:
            return _value(t, {**fixed, "x": x})

        try:
            out = mp.diff(of, fixed["x"])
        except (Undefined, ZeroDivisionError, OverflowError, ValueError):
            return None
        return out if mp.isfinite(out) and mp.im(out) == 0 else None


def _fn(name: str, u: Tree) -> Tree:
    return ("fn", name, u)


def _mul(a: Tree, b: Tree) -> Tree:
    return ("mul", a, b)


def _div(a: Tree, b: Tree) -> Tree:
    return ("div", a, b)


def _sq(a: Tree) -> Tree:
    return ("pow", a, TWO)


def derived(t: Tree) -> Tree:
    """Return the derivative of a tree for x, as a tree, by the rules of differentiation."""
    kind = t[0]
    if kind == "x":
        return ONE
    if not has(t, "x"):
        return ZERO
    if kind == "neg":
        return ("neg", derived(t[1]))
    if kind in ("add", "sub"):
        return (kind, derived(t[1]), derived(t[2]))
    if kind == "mul":
        return ("add", _mul(derived(t[1]), t[2]), _mul(t[1], derived(t[2])))
    if kind == "div":
        top = ("sub", _mul(derived(t[1]), t[2]), _mul(t[1], derived(t[2])))
        return _div(top, _sq(t[2]))
    if kind == "pow":
        a, b = t[1], t[2]
        if not has(b, "x"):
            if b == ZERO:
                return ZERO
            return _mul(_mul(b, ("pow", a, ("sub", b, ONE))), derived(a))
        return _mul(t, ("add", _mul(derived(b), _fn("ln", a)), _div(_mul(b, derived(a)), a)))
    name, u = t[1], t[2]
    du = derived(u)
    one_less = ("sub", ONE, _sq(u))
    one_more = ("sub", _sq(u), ONE)
    rules = {
        "sin": lambda: _mul(_fn("cos", u), du),
        "cos": lambda: ("neg", _mul(_fn("sin", u), du)),
        "tan": lambda: _div(du, _sq(_fn("cos", u))),
        "sec": lambda: _mul(_mul(_fn("sec", u), _fn("tan", u)), du),
        "csc": lambda: ("neg", _mul(_mul(_fn("csc", u), _fn("cot", u)), du)),
        "cot": lambda: ("neg", _div(du, _sq(_fn("sin", u)))),
        "exp": lambda: _mul(_fn("exp", u), du),
        "ln": lambda: _div(du, u),
        "sqrt": lambda: _div(du, _mul(TWO, _fn("sqrt", u))),
        "cbrt": lambda: _div(du, _mul(THREE, _sq(_fn("cbrt", u)))),
        "abs": lambda: _mul(_div(u, _fn("abs", u)), du),
        "asin": lambda: _div(du, _fn("sqrt", one_less)),
        "acos": lambda: ("neg", _div(du, _fn("sqrt", one_less))),
        "atan": lambda: _div(du, ("add", ONE, _sq(u))),
        "sinh": lambda: _mul(_fn("cosh", u), du),
        "cosh": lambda: _mul(_fn("sinh", u), du),
        "tanh": lambda: _div(du, _sq(_fn("cosh", u))),
        "sech": lambda: ("neg", _mul(_mul(_fn("sech", u), _fn("tanh", u)), du)),
        "csch": lambda: ("neg", _mul(_mul(_fn("csch", u), _fn("coth", u)), du)),
        "coth": lambda: ("neg", _div(du, _sq(_fn("sinh", u)))),
        "asinh": lambda: _div(du, _fn("sqrt", ("add", _sq(u), ONE))),
        "acosh": lambda: _div(du, _fn("sqrt", one_more)),
        "atanh": lambda: _div(du, one_less),
        "asec": lambda: _div(du, _mul(_fn("abs", u), _fn("sqrt", one_more))),
        "acsc": lambda: ("neg", _div(du, _mul(_fn("abs", u), _fn("sqrt", one_more)))),
        "log10": lambda: _div(du, _mul(u, _fn("ln", ("int", 10)))),
        "log2": lambda: _div(du, _mul(u, _fn("ln", TWO))),
    }
    return rules[name]()


def slips(rng: random.Random, t: Tree) -> list[Tree]:
    """Return trees that are meant to differ from a tree: the usual slips of an answer."""
    out = [
        ("add", t, ONE),
        _mul(TWO, t),
        ("neg", t),
        ("sub", t, ("dec", "0.001")),
        _mul(("dec", "1.01"), t),
    ]

    def other(node: Tree) -> Tree | None:
        if node[0] == "fn" and node[1] in ("sin", "cos"):
            return ("fn", "cos" if node[1] == "sin" else "sin", node[2])
        if node[0] == "int" and node[1] != 0:
            return ("int", node[1] + 1)
        return None

    places: list[tuple[int, ...]] = []

    def walk(node: Tree, path: tuple[int, ...]) -> None:
        if other(node) is not None:
            places.append(path)
        for k, part in enumerate(node[1:], 1):
            if isinstance(part, tuple):
                walk(part, (*path, k))

    def put(node: Tree, path: tuple[int, ...], new: Tree) -> Tree:
        if not path:
            return new
        parts = list(node)
        parts[path[0]] = put(node[path[0]], path[1:], new)
        return tuple(parts)

    def get(node: Tree, path: tuple[int, ...]) -> Tree:
        for k in path:
            node = node[k]
        return node

    walk(t, ())
    for path in rng.sample(places, min(2, len(places))):
        changed = other(get(t, path))
        assert changed is not None
        out.append(put(t, path, changed))
    if t[0] in ("add", "sub"):
        out.append(t[1])
    return out


TEST_POINTS = [
    "0.37", "1.91", "-0.73", "2.44", "0.58", "-1.62", "3.3", "0.12", "5.7", "-4.1", "0.83",
    "1.1", "7.3", "-0.21", "0.95", "12.6", "0.045", "-8.8",
]  # fmt: skip


def apart(v1: Any, v2: Any) -> Any:
    """Return how far two values are apart, as a share of the larger; 0 when they are the same."""
    size = max(abs(v1), abs(v2))
    if size == 0:
        return mp.mpf(0)
    gap = abs(v1 - v2) / size
    return gap if gap > mp.mpf("1e-30") else mp.mpf(0)


def compared(t1: Tree, t2: Tree) -> str:
    """Say how two trees compare at the test points where both have a value.

    "differ" when they are clearly apart at one, by more than 1e-9 of their size;
    "barely" when they are apart only by less than that; "same" when they agree at
    four or more; else "unknown".
    """
    most, agree = mp.mpf(0), 0
    for px in TEST_POINTS:
        env = {"x": px, "a": "2.3"}
        v1, v2 = at(t1, env), at(t2, env)
        if v1 is None or v2 is None:
            continue
        gap = apart(v1, v2)
        most = max(most, gap)
        if gap == 0:
            agree += 1
    if most > mp.mpf("1e-9"):
        return "differ"
    if most > 0:
        return "barely"
    return "same" if agree >= 4 else "unknown"
