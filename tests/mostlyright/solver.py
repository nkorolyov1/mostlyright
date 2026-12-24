"""Solve the harder questions from their printed text alone.

The generator computes every answer twice, but both computations start from
the numbers it drew.  This module starts from the prompt that a student or a
model sees: it reads the formulas and the words, and finds the value with
plain numerical methods in ordinary floating-point numbers.  It uses nothing
of the question types; the reader of the answers reads the formulas for it.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Sequence
from itertools import pairwise
from typing import Any

import numpy as np

from mostlyright.answers.expr import Bin, Call, Const, Neg, Num, Sym
from mostlyright.answers.parse import normalize, parse_expression

__all__ = ["solve"]

_CALLS = {
    "sqrt": "np.sqrt({})",
    "root": "({} ** (1 / {}))",
    "abs": "np.abs({})",
    "ln": "np.log({})",
    "logb": "(np.log({1}) / np.log({0}))",
    "exp": "np.exp({})",
    "sin": "np.sin({})",
    "cos": "np.cos({})",
    "tan": "np.tan({})",
    "cot": "(1 / np.tan({}))",
    "asin": "np.arcsin({})",
    "acos": "np.arccos({})",
    "atan": "np.arctan({})",
}


def _source(node: Any) -> str:
    """Return Python source for an expression that the answer reader has read."""
    if isinstance(node, Num):
        return f"({node.value.numerator} / {node.value.denominator})"
    if isinstance(node, Sym):
        return node.name
    if isinstance(node, Const):
        return {"pi": "np.pi", "e": "np.e"}[node.name]
    if isinstance(node, Neg):
        return f"(-{_source(node.arg)})"
    if isinstance(node, Bin):
        left, right = _source(node.left), _source(node.right)
        return f"({left} {'**' if node.op == '^' else node.op} {right})"
    if isinstance(node, Call):
        return _CALLS[node.name].format(*map(_source, node.args))
    raise ValueError(f"cannot read {node}")


def _read(shown: str, *names: str) -> Callable[..., Any]:
    """Return a numpy function for the formula that some LaTeX shows."""
    node = parse_expression(normalize(shown), variables=names, strict=True)[0].node
    code = compile(f"lambda {', '.join(names)}: {_source(node)}", "prompt", "eval")
    return eval(code, {"np": np})


def _find(pattern: str, text: str) -> tuple[str, ...]:
    found = re.search(pattern, text, re.S)
    if not found:
        raise ValueError(f"{pattern!r} is not in {text!r}")
    return found.groups()


def _group(text: str, start: int) -> tuple[str, int]:
    """Return what stands in the braces that open at a place, and the place after them."""
    depth = 0
    for place in range(start, len(text)):
        depth += {"{": 1, "}": -1}.get(text[place], 0)
        if depth == 0:
            return text[start + 1 : place], place + 1
    raise ValueError(f"no closing brace in {text!r}")


def _number(shown: str) -> float:
    return float(_read(shown)())


def _matrix(text: str) -> np.ndarray:
    (body,) = _find(r"\\begin\{matrix\}(.*?)\\end\{matrix\}", text)
    return np.array([[int(cell) for cell in row.split("&")] for row in body.split(r"\\")], object)


def _points(text: str) -> list[tuple[float, float]]:
    return [(float(a), float(b)) for a, b in re.findall(r"\((-?\d+), (-?\d+)\)", text)]


_NODES, _WEIGHTS = np.polynomial.legendre.leggauss(40)


def _integral(f: Callable[[Any], Any], low: float, high: float, parts: int = 8) -> float:
    """Return an integral by the Gauss-Legendre rule on some equal parts."""
    total = 0.0
    for a, b in pairwise(np.linspace(low, high, parts + 1)):
        t = (a + b) / 2 + (b - a) / 2 * _NODES
        total += (b - a) / 2 * float(np.sum(_WEIGHTS * (f(t) * np.ones_like(t))))
    return total


def _real_roots(f: Callable[[Any], Any], low: float, high: float) -> list[float]:
    """Return the points at which a function changes its sign, by bisection."""
    with np.errstate(all="ignore"):
        grid = np.linspace(low, high, 400_003)
        values = f(grid)
        inside = np.isfinite(values)
        found = []
        signs = np.sign(np.where(inside, values, 0))
        changes = (signs[:-1] * signs[1:] < 0) | (inside[:-1] != inside[1:])
        for index in np.nonzero(changes)[0]:
            a, b, first, second = grid[index], grid[index + 1], values[index], values[index + 1]
            if not inside[index]:
                a, first = _edge(f, b, a)
            if not inside[index + 1]:
                b, second = _edge(f, a, b)
            if first * second >= 0:
                continue
            for _ in range(80):
                middle = (a + b) / 2
                if f(middle) * first > 0:
                    a = middle
                else:
                    b = middle
            found.append(float(a))
    return found


def _edge(f: Callable[[Any], Any], inside: float, outside: float) -> tuple[float, float]:
    for _ in range(60):
        middle = (inside + outside) / 2
        if np.isfinite(f(middle)):
            inside = middle
        else:
            outside = middle
    return inside, float(f(inside))


def _turning(f: Callable[[Any], Any], low: float, high: float) -> tuple[float, float]:
    """Return the least and the greatest value of a function on an interval."""
    best = []
    for sign in (1, -1):
        a, b = low, high
        for _ in range(12):
            grid = np.linspace(a, b, 4001)
            values = sign * f(grid)
            place = int(np.argmin(values))
            a, b = grid[max(place - 1, 0)], grid[min(place + 1, 4000)]
        best.append(sign * float(np.min(values)))
    return best[0], best[1]


# --------------------------------------------------------------------------
# One solver for each type
# --------------------------------------------------------------------------


def _trig_equation(prompt: str) -> float:
    left, right = _find(r"equation \$(.*?) = (.*?)\$", prompt)
    f, g = _read(left, "x"), _read(right, "x")
    # All solutions are multiples of pi / 2 over one of the numbers up to 13.
    size = math.lcm(*range(1, 14))
    places = sorted({k * (size // d) for d in range(1, 14) for k in range(4 * d)})
    angles = np.array(places) * (np.pi / 2 / size)
    return float(np.sum(angles[np.abs(f(angles) - g(angles)) < 1e-9]))


def _value(prompt: str) -> float:
    return _number(_find(r"value of \$(.*?)\$", prompt)[0])


def _complex_power(prompt: str) -> list[float]:
    total = (1, 0)
    (shown,) = _find(r"Write \$(.*?)\$", prompt)
    factor = r"\\left\((-?\d+) ([+-]) (\d*) ?i\\right\)\^\{(\d+)\}"
    for a, sign, b, count in re.findall(factor, shown):
        c, d = int(a), int(b or 1) * (1 if sign == "+" else -1)
        for _ in range(int(count)):
            total = (total[0] * c - total[1] * d, total[0] * d + total[1] * c)
    return [float(total[0]), float(total[1])]


def _all_roots(prompt: str) -> list[float]:
    left, right = _find(r"equation \$(.*?) = (.*?)\$", prompt)
    f, g = _read(left, "x"), _read(right, "x")
    return _real_roots(lambda t: f(t) - g(t), -45.0123, 45.0171)


def _matrix_power(prompt: str) -> float:
    row, column, power = _find(r"row (\d+) and column (\d+) .*?A\^\{(\d+)\}", prompt)
    total = matrix = _matrix(prompt)
    for _ in range(int(power) - 1):
        total = total.dot(matrix)
    return float(total[int(row) - 1, int(column) - 1])


def _least_squares(prompt: str) -> list[float]:
    points = np.array(_points(prompt))
    degree = 2 if "x^{2}" in prompt else 1
    return [float(value) for value in np.polyfit(points[:, 0], points[:, 1], degree)[::-1]]


def _power_sum(prompt: str) -> float:
    (shown,) = _find(r"polynomial \$(.*?)\$", prompt)
    f = _read(shown, "x")
    size = 4 if "four roots" in prompt else 3
    grid = np.arange(-2.0, size - 1)
    roots = np.roots(np.round(np.polyfit(grid, f(grid), size)))
    turned = re.search(r"\\frac\{1\}\{r_1\^\{(\d+)\}\}", prompt)
    power = -int(turned[1]) if turned else int(_find(r"r_1\^\{(\d+)\}", prompt)[0])
    return float(np.real(np.sum(roots.astype(complex) ** power)))


def _eigenvalues(prompt: str) -> list[float]:
    values = np.linalg.eigvals(_matrix(prompt).astype(float))
    if np.max(np.abs(np.imag(values))) > 1e-6:
        raise ValueError("a complex eigenvalue")
    return sorted(float(value) for value in np.real(values))


def _implicit(prompt: str) -> float:
    left, right = _find(r"equation \$(.*?) = (.*?)\$ defines", prompt)
    f, level = _read(left, "x", "y"), _number(right)
    ((x0, y0),) = _points(prompt.split("near the point")[1])
    order = int(_find(r"d\^\{(\d)\} y", prompt)[0])

    def height(s: float) -> float:
        y = y0
        for _ in range(60):
            slope = (f(s, y + 1e-6) - f(s, y - 1e-6)) / 2e-6
            y -= (f(s, y) - level) / slope
        return y

    # A polynomial through nearby points of the curve gives the derivative at the middle.
    best = []
    for reach in (4e-2, 2e-2, 1e-2, 5e-3, 2.5e-3, 1e-3, 5e-4):
        nodes = np.cos(np.pi * (np.arange(13) + 0.5) / 13)
        heights = [height(x0 + reach * float(t)) for t in nodes]
        series = np.polynomial.chebyshev.chebfit(nodes, heights, 12)
        slope = np.polynomial.chebyshev.chebder(series, order)
        best.append(float(np.polynomial.chebyshev.chebval(0.0, slope)) / reach**order)
    return _steadiest(best)


def _steadiest(values: Sequence[float]) -> float:
    """Return the value that changes least from one step size to the next."""
    gaps = [abs(a - b) for a, b in pairwise(values)]
    return values[int(np.argmin(gaps)) + 1]


def _derivative(prompt: str) -> float:
    shown, mark, point = _find(r"f\(x\) = (.*?)\$\. Find \$f(.*?)\\left\((.*?)\\right\)\$", prompt)
    f, at = _read(shown, "x"), _number(point)
    order = 3 if mark == "'''" else int(_find(r"\((\d)\)", mark)[0])
    # Cauchy's formula on a small circle around the point.
    turns = np.exp(2j * np.pi * np.arange(64) / 64)
    found = [
        float(np.real(np.mean(f(at + radius * turns) / turns**order))) / radius**order
        for radius in (0.05, 0.08, 0.12, 0.16, 0.2)
    ]
    return _steadiest(found) * math.factorial(order)


def _limit(prompt: str) -> float:
    point, shown = _find(r"\\lim_\{x \\to (.*?)\} (.*)\$\.", prompt)
    f = _read(shown, "x")
    if "infty" in point:
        return _extrapolated(lambda h: f(1 / h), 0.02)
    # The mean over a small circle around the point is the value of the removed singularity.
    turns = np.exp(2j * np.pi * (np.arange(64) + 0.5) / 64)
    return float(np.real(np.mean(f(0.1 * turns))))


def _extrapolated(f: Callable[[float], float], start: float) -> float:
    row = [f(start / 2**step) for step in range(6)]
    for order in range(1, len(row)):
        row = [b + (b - a) / (2**order - 1) for a, b in pairwise(row)]
    return float(row[-1])


def _extremum(prompt: str) -> float:
    (shown,) = _find(r"f\(x\) = (.*?)\$ on", prompt)
    low, high = map(_number, _find(r"interval \$\[(.*?), (.*?)\]\$", prompt))
    least, greatest = _turning(_read(shown, "x"), low, high)
    if "M - m" in prompt:
        return greatest - least
    return greatest if "greatest value" in prompt else least


def _definite_integral(prompt: str) -> float:
    low, place = _group(prompt, prompt.index(r"\int_{") + 5)
    high, place = _group(prompt, place + 1)
    (shown,) = _find(r"^ (.*) \\, dx\$", prompt[place:])
    a, b = _number(low), _number(high)
    f = _read(shown, "x")
    # With x = a + (b - a) s^2 (3 - 2 s) the integrand is flat at both ends.
    return _integral(
        lambda s: f(a + (b - a) * s * s * (3 - 2 * s)) * (b - a) * 6 * s * (1 - s), 0, 1, 12
    )


def _volume(prompt: str) -> float:
    first, second = _find(r"curves \$y = (.*?)\$ and \$y = (.*?)\$", prompt)
    f, g = _read(first, "x"), _read(second, "x")
    grid = np.linspace(-6, 8, 5)
    ends = sorted(np.roots(np.polyfit(grid, (f(grid) - g(grid)) * np.ones(5), 2)).tolist())
    if "the $x$-axis" in prompt or "the $y$-axis" in prompt:
        letter, place = ("y" if "the $x$-axis" in prompt else "x"), 0.0
    else:
        letter, shown = _find(r"about the line \$([xy]) = (.*?)\$", prompt)
        place = _number(shown)
    if letter == "x":
        return _integral(
            lambda t: 2 * np.pi * np.abs(t - place) * np.abs(f(t) - g(t)), ends[0], ends[1]
        )
    return _integral(
        lambda t: np.pi * np.abs((f(t) - place) ** 2 - (g(t) - place) ** 2), ends[0], ends[1]
    )


def _constrained(prompt: str) -> float:
    letters, shown = _find(r"f\(([xyz, ]+)\) = (.*?)\$ subject", prompt)
    names = letters.split(", ")
    side, size = _find(r"constraint \$(.*?) = (\d+)\$", prompt)
    f, g = _read(shown, *names), _read(side, *names)
    sign = 1 if "maximum" in prompt else -1
    axes = [
        math.sqrt(float(size) / g(*[1.0 * (name == other) for other in names])) for name in names
    ]

    def value(s: Any, t: Any) -> Any:
        place = (
            [np.cos(t), np.sin(t)]
            if len(names) == 2
            else [
                np.sin(s) * np.cos(t),
                np.sin(s) * np.sin(t),
                np.cos(s),
            ]
        )
        return sign * f(*[axis * part for axis, part in zip(axes, place, strict=True)])

    centre, reach = (math.pi / 2, math.pi), (math.pi / 2, math.pi)
    for _ in range(14):
        s = centre[0] + reach[0] * np.linspace(-1, 1, 201 if len(names) == 3 else 1)[:, None]
        t = centre[1] + reach[1] * np.linspace(-1, 1, 201)[None, :]
        values = value(s, t) * np.ones((s.shape[0], 201))
        i, j = np.unravel_index(int(np.argmax(values)), values.shape)
        centre = (float(s[i, 0]), float(t[0, j]))
        reach = (reach[0] / 8, reach[1] / 8)
    return sign * float(np.max(values))


def _triple(prompt: str) -> float:
    (shown,) = _find(r"\\iiint_\{E\} (.*?) \\, dV\$", prompt)
    f = _read(shown, "x", "y", "z")
    nodes, weights = np.polynomial.legendre.leggauss(16)
    s, u = (nodes + 1) / 2, weights / 2
    a, b, c = np.meshgrid(s, s, s, indexing="ij")
    weight = u[:, None, None] * u[None, :, None] * u[None, None, :]
    if "tetrahedron" in prompt:
        plane, size = _find(r"the plane \$(.*?) = (\d+)\$", prompt)
        g = _read(plane, "x", "y", "z")
        lengths = [float(size) / g(*unit) for unit in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
        p, q, r = a, (1 - a) * b, (1 - a) * (1 - b) * c
        jacobian = (1 - a) ** 2 * (1 - b) * math.prod(lengths)
        x, y, z = lengths[0] * p, lengths[1] * q, lengths[2] * r
    elif "triangle" in prompt:
        (top,) = _find(r"surface \$z = (.*?)\$", prompt)
        points = _points(prompt.split("vertices")[1])
        (x0, y0), (x1, y1), (x2, y2) = points
        p, q = a, (1 - a) * b
        x, y = x0 + p * (x1 - x0) + q * (x2 - x0), y0 + p * (y1 - y0) + q * (y2 - y0)
        area = abs((x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0))
        height = _read(top, "x", "y")(x, y)
        z, jacobian = c * height, (1 - a) * area * height
    else:
        return _round_solid(prompt, f)
    return float(np.sum(weight * jacobian * f(x, y, z)))


def _round_solid(prompt: str, f: Callable[..., Any]) -> float:
    nodes, weights = np.polynomial.legendre.leggauss(30)
    s, u = (nodes + 1) / 2, weights / 2
    turn = 2 * np.pi * np.arange(16) / 16
    a, b, t = np.meshgrid(s, s, turn, indexing="ij")
    weight = u[:, None, None] * u[None, :, None] * (2 * np.pi / 16)
    if "paraboloid" in prompt:
        top = _number(_find(r"the plane \$z = (\d+)\$", prompt)[0])
        r = math.sqrt(top) * a
        z = r * r + b * (top - r * r)
        jacobian = math.sqrt(top) * r * (top - r * r)
    else:
        size = math.sqrt(_number(_find(r"z\^\{2\} (?:=|\\le) (\d+)\$", prompt)[0]))
        widest = np.pi / 4 if "cone" in prompt else np.pi / 2
        rho, angle = size * a, widest * b
        r, z = rho * np.sin(angle), rho * np.cos(angle)
        jacobian = size * widest * rho * r
    return float(np.sum(weight * jacobian * f(r * np.cos(t), r * np.sin(t), z)))


def _around(prompt: str) -> float:
    p, q = _find(r"\\oint_\{C\} (.*?) \\, dx \+ (.*?) \\, dy\$", prompt)
    f, g = _read(p, "x", "y"), _read(q, "x", "y")
    if "triangle" in prompt:
        points = _points(prompt.split("line integral", maxsplit=1)[0])
        total = 0.0
        for (a, b), (c, d) in pairwise(points):
            total += _integral(
                lambda t, a=a, b=b, c=c, d=d: (
                    f(a + t * (c - a), b + t * (d - b)) * (c - a)
                    + g(a + t * (c - a), b + t * (d - b)) * (d - b)
                ),
                0,
                1,
                20,
            )
        return total
    side, size = _find(r"circle \$(.*?) = (\d+)\$", prompt)
    radius, circle = math.sqrt(float(size)), _read(side, "x", "y")
    h = float(circle(-1.0, 0.0) - circle(1.0, 0.0)) / 4
    k = float(circle(0.0, -1.0) - circle(0.0, 1.0)) / 4
    sign = -1 if " clockwise" in prompt else 1
    t = 2 * np.pi * np.arange(4096) / 4096
    x, y = h + radius * np.cos(t), k + radius * np.sin(t)
    along = -f(x, y) * radius * np.sin(t) + g(x, y) * radius * np.cos(t)
    return sign * float(np.sum(along)) * 2 * np.pi / 4096


def _flux(prompt: str) -> float:
    (shown,) = _find(r"\\langle (.*?) \\rangle\$", prompt)
    field = [_read(part, "x", "y", "z") for part in _split(shown)]
    nodes, weights = np.polynomial.legendre.leggauss(30)
    s, u = (nodes + 1) / 2, weights / 2

    def patch(place: Callable[[Any, Any], Sequence[Any]]) -> float:
        """Return the flux through a patch given by a place and a normal over a unit square."""
        a, b = np.meshgrid(s, s, indexing="ij")
        x, y, z, *normal = place(a, b)
        total = sum(part(x, y, z) * n for part, n in zip(field, normal, strict=True))
        return float(np.sum(u[:, None] * u[None, :] * total))

    if "box" in prompt:
        a, b, c = (float(value) for value in re.findall(r"0 \\le [xyz] \\le (\d+)", prompt))
        total = 0.0
        for end in (0.0, 1.0):
            sign = 2 * end - 1
            total += patch(
                lambda p, q, e=end, n=sign: (a * e + 0 * p, b * p, c * q, n * b * c, 0, 0)
            )
            total += patch(
                lambda p, q, e=end, n=sign: (a * p, b * e + 0 * p, c * q, 0, n * a * c, 0)
            )
            total += patch(
                lambda p, q, e=end, n=sign: (a * p, b * q, c * e + 0 * p, 0, 0, n * a * b)
            )
        return total
    if "cylinder" in prompt:
        size, height = _find(r"y\^\{2\} \\le (\d+)\$, \$0 \\le z \\le (\d+)\$", prompt)
        r, h, w = math.sqrt(float(size)), float(height), 2 * np.pi

        def wall(p: Any, q: Any) -> Sequence[Any]:
            c, d = np.cos(w * p), np.sin(w * p)
            return r * c, r * d, h * q, w * h * r * c, w * h * r * d, 0

        def lid(p: Any, q: Any, z: float, sign: int) -> Sequence[Any]:
            c, d = np.cos(w * p), np.sin(w * p)
            return r * q * c, r * q * d, z + 0 * p, 0, 0, sign * w * r * r * q

        return (
            patch(wall)
            + patch(lambda p, q: lid(p, q, h, 1))
            + patch(lambda p, q: lid(p, q, 0.0, -1))
        )
    (surface,) = _find(r"paraboloid \$z = (.*?)\$", prompt)
    top = float(_read(surface, "x", "y")(0.0, 0.0))
    base = 0.0 if "the $xy$-plane" in prompt else float(_find(r"plane \$z = (\d+)\$", prompt)[0])
    edge, w = math.sqrt(top - base), 2 * np.pi

    def dome(p: Any, q: Any) -> Sequence[Any]:
        r = edge * q
        x, y = r * np.cos(w * p), r * np.sin(w * p)
        area = w * edge * r
        return x, y, top - r * r, 2 * x * area, 2 * y * area, area

    return patch(dome)


def _split(shown: str) -> list[str]:
    """Split the parts of a vector at the commas outside all brackets."""
    parts, depth = [""], 0
    for character in shown:
        depth += {"(": 1, "{": 1, ")": -1, "}": -1}.get(character, 0)
        if character == "," and depth == 0:
            parts.append("")
        else:
            parts[-1] += character
    return parts


def _series(prompt: str) -> float:
    start, shown = _find(r"\\sum_\{n=(\d)\}\^\{\\infty\} (.*)\$\.", prompt)
    # The reader knows powers of whole numbers: every term is an exact calculation there.
    f = _read(shown, "n")
    n = np.arange(int(start), 300)
    terms = f(n.astype(float))
    if abs(terms[-1]) < 1e-18:
        return math.fsum(terms.tolist())
    if terms[-1] * terms[-2] < 0:
        sums = np.cumsum(terms)[100:180]
        while len(sums) > 1:
            sums = (sums[1:] + sums[:-1]) / 2
        return float(sums[0])

    def partial(count: int) -> float:
        return math.fsum(f(np.arange(int(start), count + 1).astype(float)).tolist())

    return _doubled(partial, 64)


def _doubled(value: Callable[[int], float], start: int) -> float:
    """Return the limit of values whose error is a series in 1/n."""
    row = [value(start * 2**step) for step in range(6)]
    for order in range(1, len(row)):
        row = [b + (b - a) / (2**order - 1) for a, b in pairwise(row)]
    return float(row[-1])


def _coefficient(prompt: str) -> float:
    order, shown = _find(r"coefficient of \$x\^\{(\d+)\}\$ .*?f\(x\) = (.*?)\$\.", prompt)
    f = _read(shown, "x")
    turns = np.exp(2j * np.pi * np.arange(256) / 256)
    # Circles that hold no singular point give the same value.
    best = [
        float(np.real(np.mean(f(radius * turns) / turns ** int(order)))) / radius ** int(order)
        for radius in (0.05, 0.07, 0.09, 0.12, 0.15, 0.18)
    ]
    return _steadiest(best)


def _sum_limit(prompt: str) -> float:
    (shown,) = _find(r"\\lim_\{n \\to \\infty\} (.*)\$\.", prompt)
    if r"\prod" in shown:
        (inside,) = _find(r"\\prod_\{k=1\}\^\{n\} (.*)\\right\)\^\{\\frac\{1\}\{n\}\}", shown)
        f = _read(inside, "k", "n")
        return _doubled(
            lambda m: math.exp(math.fsum(np.log(f(np.arange(1.0, m + 1), m)).tolist()) / m), 16
        )
    factor, last, term = _find(r"^(.*?) ?\\sum_\{k=1\}\^\{(\d*) ?n\} (.*)$", shown)
    f, g = _read(term, "k", "n"), _read(factor or "1", "n")

    def value(m: int) -> float:
        k = np.arange(1.0, int(last or 1) * m + 1)
        return float(g(m)) * math.fsum((f(k, float(m)) * np.ones_like(k)).tolist())

    return _doubled(value, 16)


def _count_of_solutions(prompt: str) -> float:
    if "f(f(x))" in prompt:
        shown, goal = _find(r"f\(x\) = (.*?)\$\. .*?\$f\(f\(x\)\) = (-?\d+)\$", prompt)
        f = _read(shown, "x")
        return float(len(_real_roots(lambda t: f(f(t)) - float(goal), -14.0123, 14.0171)))
    left, right = _find(r"equation \$(.*?) = (.*?)\$", prompt)
    f, g = _read(left, "x"), _read(right, "x")
    return float(len(_real_roots(lambda t: f(t) - g(t), -45.0123, 60.0171)))


def _singular(prompt: str) -> list[float]:
    (body,) = _find(r"\\begin\{matrix\}(.*?)\\end\{matrix\}", prompt)

    def determinant(k: int) -> float:
        rows = [row.replace("k", str(k)).split("&") for row in body.split(r"\\")]
        return float(np.linalg.det(np.array(rows, float)))

    places = np.arange(-3, 4)
    curve = np.polyfit(places, [determinant(int(k)) for k in places], 4)
    # The letter stands in two rows: the determinant is a quadratic in it.
    if np.max(np.abs(curve[:2])) > 1e-6:
        raise ValueError("not a quadratic")
    return sorted(float(np.real(root)) for root in np.roots(curve[2:]))


def _tangents(prompt: str) -> list[float]:
    (shown,) = _find(r"the curve \$y = (.*?)\$", prompt)
    f = _read(shown, "x")
    ((p, q),) = _points(prompt.split("passes through")[1])

    def miss(t: Any) -> Any:
        # A step in the imaginary direction gives the slope without a loss of digits.
        slope = np.imag(f(t + 1e-30j)) / 1e-30
        return f(t) + slope * (p - t) - q

    return _real_roots(miss, -45.0123, 45.0171)


def _area(prompt: str) -> float:
    if "polar" in prompt:
        first, second = _find(r"inside the curve \$r = (.*?)\$ and outside .*?r = (.*?)\$", prompt)
        f, g = (_read(part.replace(r"\theta", "t"), "t") for part in (first, second))
        # The middles of many small angles over one turn.
        t = 2 * np.pi * (np.arange(400_000) + 0.5) / 400_000
        ring = np.maximum(f(t), 0) ** 2 - np.maximum(g(t) * np.ones_like(t), 0) ** 2
        return float(np.sum(np.maximum(ring, 0))) * np.pi / 400_000
    first, second = _find(r"curves \$y = (.*?)\$ and \$y = (.*?)\$", prompt)
    f, g = _read(first, "x"), _read(second, "x")
    ends = _real_roots(lambda t: f(t) - g(t), -9.0123, 9.0171)
    return sum(abs(_integral(lambda t: f(t) - g(t), a, b)) for a, b in pairwise(ends))


def _on_region(prompt: str) -> float:
    (shown,) = _find(r"f\(x, y\) = (.*?)\$ on", prompt)
    f, sign = _read(shown, "x", "y"), 1 if "greatest" in prompt else -1
    if "rectangle" in prompt:
        numbers = _find(r"\$(-?\d+) \\le x \\le (-?\d+)\$, \$(-?\d+) \\le y \\le (-?\d+)\$", prompt)
        left, right, low, high = map(float, numbers)
        corners = [(left, low), (right, low), (right, high), (left, high)]
    else:
        corners = _points(prompt.split("vertices")[1])
    # On each edge the function is searched alone; inside, the slopes vanish.
    values = []
    for (a, b), (c, d) in pairwise([*corners, corners[0]]):
        ends = _turning(lambda t, a=a, b=b, c=c, d=d: f(a + t * (c - a), b + t * (d - b)), 0.0, 1.0)
        values += ends
    middle = np.mean(corners, axis=0)
    for s in np.linspace(0.05, 0.95, 7):
        for corner in [*corners, *[(np.array(a) + b) / 2 for a, b in pairwise(corners)]]:
            place = middle + s * (np.array(corner) - middle)
            for _ in range(25):
                place -= _newton_step(f, place)
            if np.all(np.isfinite(place)) and _is_inside(place, corners):
                values.append(float(f(*place)))
    return sign * max(sign * value for value in values)


def _newton_step(f: Callable[..., Any], place: np.ndarray) -> np.ndarray:
    """Return the step to the point where the slopes of a cubic f(x, y) vanish."""
    x, y = place
    h = 1e-3
    slopes = np.array([f(x + h, y) - f(x - h, y), f(x, y + h) - f(x, y - h)]) / (2 * h)
    cross = (f(x + h, y + h) - f(x + h, y - h) - f(x - h, y + h) + f(x - h, y - h)) / (4 * h * h)
    across = (f(x + h, y) - 2 * f(x, y) + f(x - h, y)) / (h * h)
    along = (f(x, y + h) - 2 * f(x, y) + f(x, y - h)) / (h * h)
    if abs(across * along - cross * cross) < 1e-6:
        return np.zeros(2)
    return np.linalg.solve([[across, cross], [cross, along]], slopes)


def _is_inside(place: np.ndarray, corners: Sequence[tuple[float, float]]) -> bool:
    sides = [
        (c - a) * (place[1] - b) - (d - b) * (place[0] - a)
        for (a, b), (c, d) in pairwise([*corners, corners[0]])
    ]
    return min(sides) > 0 or max(sides) < 0


def _converging(prompt: str) -> float:
    pattern = r"\((\d+)\) \$\\sum_\{n=(\d+)\}\^\{\\infty\} (.*?)\$[;.]"
    wanted = ("conditional",) if "conditionally" in prompt else ("absolute", "conditional")
    return float(
        sum(int(label) for label, _, term in re.findall(pattern, prompt) if _kind(term) in wanted)
    )


def _kind(term: str) -> str:
    """Return how a series behaves, from the sizes of a few of its terms."""
    signs = "(-1)^{n}" in term
    # The sign and the factorial are taken out; the reader knows all the rest.
    plain = re.sub(r"\(-1\)\^\{n\} ?", "", term).replace("{}", "{1}").replace(" n!", "")
    f = _read(plain, "n")

    def size(m: int) -> float:
        value = float(np.log(np.abs(f(np.longdouble(m)))))
        return value + math.lgamma(m + 1) if "n!" in term else value

    step = size(1001) - size(1000)
    if abs(step) > 0.02:
        return "absolute" if step < 0 else "none"
    change = size(2000) - size(1000)
    fall = -change / math.log(2)
    if abs(fall - 1) < 0.15:
        # The terms are like 1/n: a power of ln n decides.
        fall = -(change + math.log(2)) / math.log(math.log(2000) / math.log(1000))
    if fall > 1.15:
        return "absolute"
    # Even 1/ln n falls by a tenth here; terms with a limit other than 0 stay as they are.
    return "conditional" if signs and change < -0.01 else "none"


_SOLVERS: dict[str, Callable[[str], Any]] = {
    "trig_equation": _trig_equation,
    "inverse_trig_value": _value,
    "complex_power": _complex_power,
    "equation_with_false_roots": _all_roots,
    "number_of_solutions": _count_of_solutions,
    "matrix_power_entry": _matrix_power,
    "least_squares_fit": _least_squares,
    "power_sum_of_roots": _power_sum,
    "eigenvalues_with_roots": _eigenvalues,
    "singular_matrix_parameter": _singular,
    "implicit_second_derivative": _implicit,
    "higher_derivative_value": _derivative,
    "limit_by_expansion": _limit,
    "absolute_extremum": _extremum,
    "tangents_through_point": _tangents,
    "rational_integral": _definite_integral,
    "volume_of_revolution": _volume,
    "repeated_parts": _definite_integral,
    "trig_integral": _definite_integral,
    "total_area": _area,
    "constrained_extremum": _constrained,
    "triple_integral": _triple,
    "closed_line_integral": _around,
    "surface_flux": _flux,
    "extremum_on_region": _on_region,
    "polynomial_series_sum": _series,
    "composed_coefficient": _coefficient,
    "partial_fraction_series": _series,
    "limit_of_sum": _sum_limit,
    "convergence_tests": _converging,
}


def solve(name: str, prompt: str) -> list[float]:
    """Return the value or the values that answer a question of a harder type."""
    found = _SOLVERS[name](prompt)
    return [float(value) for value in found] if isinstance(found, list) else [float(found)]
