"""Harder question types for the subject "Algebra"."""

from __future__ import annotations

from fractions import Fraction
from typing import Any

import sympy as sp
from mpmath import mp

from ...prng import Rng
from ..base import Draft, Retry, VerificationError, close, harder_template, latex, rational, x

SUBJECT = "algebra"

Rows = list[list[int]]


def _product(first: Rows, second: Rows) -> Rows:
    """Return the product of two matrices of whole numbers."""
    return [
        [
            sum(a * b for a, b in zip(row, column, strict=True))
            for column in zip(*second, strict=True)
        ]
        for row in first
    ]


def _change_of_basis(rng: Rng, size: int, steps: int) -> Any:
    """Return a matrix of whole numbers with determinant 1, made by row operations."""
    basis = sp.eye(size)
    for _ in range(steps):
        i, j = rng.sample(range(size), 2)
        basis[i, :] += rng.nonzero(-2, 2) * basis[j, :]
    return basis


def _rows(matrix: Any) -> Rows:
    return [[int(entry) for entry in matrix.row(index)] for index in range(matrix.rows)]


def _plain(matrix: Any, largest: int) -> None:
    """Ask for new numbers when a matrix is triangular, has large numbers or many zeros."""
    if matrix.is_upper or matrix.is_lower or max(abs(entry) for entry in matrix) > largest:
        raise Retry
    if sum(1 for entry in matrix if entry == 0) > matrix.rows - 1:
        raise Retry


@harder_template(SUBJECT, "matrix_power_entry")
def matrix_power_entry(rng: Rng, level: int) -> Draft:
    """One entry of a high power of a matrix with whole eigenvalues."""
    size = 2 if level == 1 else 3
    exponent = {1: 7, 2: 5, 3: 8}[level] + rng.randint(0, 2)
    values = rng.sample((-3, -2, -1, 1, 2, 3), size)
    basis = _change_of_basis(rng, size, 3 if size == 2 else 4)
    back = basis.inv()
    matrix = basis * sp.diag(*values) * back
    _plain(matrix, 15)
    row, column = rng.randint(1, size), rng.randint(1, size)
    powers = sp.diag(*(value**exponent for value in values))
    answer = (basis * powers * back)[row - 1, column - 1]
    if abs(answer) < 20:
        raise Retry

    def verify() -> str:
        rows = _rows(matrix)
        total = rows
        for _ in range(exponent - 1):
            total = _product(total, rows)
        if total[row - 1][column - 1] != answer:
            raise VerificationError("repeated multiplication gives another entry")
        return "diagonal form against repeated multiplication in whole numbers"

    prompt = (
        f"Let $A = {latex(matrix)}$. Find the entry in row {row} and column {column} "
        f"of the matrix $A^{{{exponent}}}$."
    )
    return Draft(prompt, "number", answer, verify)


@harder_template(SUBJECT, "least_squares_fit")
def least_squares_fit(rng: Rng, level: int) -> Draft:
    """The line or the parabola that fits some points best in the sense of least squares."""
    count = {1: 4, 2: 6, 3: 5}[level]
    degree = 2 if level == 3 else 1
    places = sorted(rng.sample(range(-3, 5) if level < 3 else range(-3, 4), count))
    heights = [rng.randint(-9, 9) for _ in places]
    names = ("a", "b", "c")[: degree + 1]
    rows = [[Fraction(place) ** power for power in range(degree + 1)] for place in places]
    normal = sp.Matrix([
        [rational(sum(row[i] * row[j] for row in rows)) for j in range(degree + 1)]
        for i in range(degree + 1)
    ])
    right = sp.Matrix([
        rational(
            sum((row[i] * value for row, value in zip(rows, heights, strict=True)), Fraction(0))
        )
        for i in range(degree + 1)
    ])
    solution = list(normal.LUsolve(right))
    if any(value == 0 for value in solution) or max(value.q for value in solution) > 900:
        raise Retry

    def verify() -> str:
        found = [Fraction(int(value.p), int(value.q)) for value in solution]
        rest = [
            value - sum(a * b for a, b in zip(row, found, strict=True))
            for row, value in zip(rows, heights, strict=True)
        ]
        # The fit is the best one exactly when the errors are orthogonal to 1, x, x^2.
        for power in range(degree + 1):
            if sum(row[power] * error for row, error in zip(rows, rest, strict=True)) != 0:
                raise VerificationError("the errors of the fit are not orthogonal")
        return "normal equations against the orthogonality of the errors in exact fractions"

    curve = "line $y = a + b x$" if degree == 1 else "parabola $y = a + b x + c x^{2}$"
    points = ", ".join(f"$({a}, {b})$" for a, b in zip(places, heights, strict=True))
    order = "$a$ and $b$" if degree == 1 else "$a$, $b$ and $c$"
    prompt = (
        f"Find the {curve} that fits the points {points} best in the sense of least squares. "
        f"Give the values of {order} in this order."
    )
    return Draft(prompt, "tuple", solution, verify, names=names)


def _power_sums(coefficients: list[int] | list[Fraction], highest: int) -> list[Fraction]:
    """Return the sums of the powers of all roots, by Newton's identities.

    The polynomial is x^n + c1 x^(n-1) + ... + cn, given by c1, ..., cn.
    """
    size = len(coefficients)
    sums = [Fraction(size)]
    for power in range(1, highest + 1):
        total = Fraction(0)
        for index in range(1, min(power, size + 1)):
            total -= coefficients[index - 1] * sums[power - index]
        if power <= size:
            total -= power * coefficients[power - 1]
        sums.append(total)
    return sums


@harder_template(SUBJECT, "power_sum_of_roots")
def power_sum_of_roots(rng: Rng, level: int) -> Draft:
    """The sum of a power of all roots of a cubic or a quartic."""
    size = 3 if level == 1 else 4
    coefficients = [rng.randint(-5, 5) for _ in range(size - 1)] + [rng.nonzero(-5, 5)]
    if sum(1 for value in coefficients if value == 0) > 1:
        raise Retry
    polynomial = x**size + sum(
        value * x ** (size - 1 - index) for index, value in enumerate(coefficients)
    )
    if sp.discriminant(polynomial, x) == 0:
        raise Retry
    power = {1: 5, 2: 5, 3: rng.choice((7, -3))}[level]
    if power > 0:
        answer = _power_sums(coefficients, power)[power]
    else:
        # The reciprocals are the roots of the reversed polynomial.
        last = coefficients[-1]
        if abs(last) > 3:
            raise Retry
        turned = [Fraction(value, last) for value in reversed([1, *coefficients[:-1]])]
        answer = _power_sums(turned, -power)[-power]
    if answer == 0:
        raise Retry

    def verify() -> str:
        roots = mp.polyroots([1, *coefficients], maxsteps=400, extraprec=300)
        total = mp.fsum(root**power for root in roots)
        close(mp.im(total), mp.mpf(0), 1e-25)
        close(mp.re(total), mp.mpf(answer.numerator) / answer.denominator, 1e-25)
        return "Newton's identities against the numerically computed roots"

    names = [f"r_{index}" for index in range(1, size + 1)]
    listed = ", ".join(f"${name}$" for name in names[:-1]) + f" and ${names[-1]}$"
    target = " + ".join(
        f"{name}^{{{power}}}" if power > 0 else f"\\frac{{1}}{{{name}^{{{-power}}}}}"
        for name in names
    )
    prompt = (
        f"Let {listed} be the {'three' if size == 3 else 'four'} roots (real or complex) of the "
        f"polynomial ${latex(polynomial)}$. Find the value of ${target}$."
    )
    return Draft(prompt, "number", rational(answer), verify)


def _characteristic(rows: Rows) -> list[Fraction]:
    """Return the coefficients of det(t I - A), highest first (Faddeev and LeVerrier)."""
    size = len(rows)
    coefficients = [Fraction(1)]
    current = [[Fraction(0)] * size for _ in range(size)]
    for step in range(1, size + 1):
        for index in range(size):
            current[index][index] += coefficients[-1]
        current = [
            [sum(rows[i][k] * current[k][j] for k in range(size)) for j in range(size)]
            for i in range(size)
        ]
        coefficients.append(-sum(current[index][index] for index in range(size)) / step)
    return coefficients


@harder_template(SUBJECT, "eigenvalues_with_roots")
def eigenvalues_with_roots(rng: Rng, level: int) -> Draft:
    """All eigenvalues of a matrix, two of which are irrational."""
    middle = rng.randint(-4, 4)
    inside = rng.choice((2, 3, 5, 6, 7, 8, 10, 11, 12, 13))
    count = 2 if level == 3 else 1
    whole = rng.sample(range(-5, 6), count)
    # The block [[p, q], [1, p]] has the eigenvalues p - sqrt(q) and p + sqrt(q).
    size = count + 2
    blocks = sp.diag(sp.Matrix([[middle, inside], [1, middle]]), *whole)
    basis = _change_of_basis(rng, size, 4 if level < 3 else 6)
    matrix = basis * blocks * basis.inv()
    _plain(matrix, {1: 12, 2: 30, 3: 25}[level])
    if level == 2 and max(abs(entry) for entry in matrix) < 10:
        raise Retry
    root = sp.sqrt(inside)
    values = [middle - root, middle + root, *map(sp.Integer, whole)]

    def verify() -> str:
        t = sp.Symbol("t")
        coefficients = [rational(value) for value in _characteristic(_rows(matrix))]
        claimed = sp.Poly(sp.expand(sp.prod([t - value for value in values])), t)
        if claimed.all_coeffs() != coefficients:
            raise VerificationError("the characteristic polynomial has other roots")
        return "eigenvalues by construction against the characteristic polynomial of the matrix"

    prompt = f"Find all eigenvalues of the matrix ${latex(matrix)}$."
    return Draft(prompt, "set", values, verify)


def _determinant(rows: Rows) -> int:
    """Return the determinant of a matrix of whole numbers, without fractions (Bareiss)."""
    rows, sign, before = [row[:] for row in rows], 1, 1
    for step in range(len(rows) - 1):
        chosen = next((i for i in range(step, len(rows)) if rows[i][step] != 0), None)
        if chosen is None:
            return 0
        if chosen != step:
            rows[step], rows[chosen], sign = rows[chosen], rows[step], -sign
        for i in range(step + 1, len(rows)):
            for j in range(step + 1, len(rows)):
                cross = rows[i][j] * rows[step][step] - rows[i][step] * rows[step][j]
                rows[i][j] = cross // before
        before = rows[step][step]
    return sign * rows[-1][-1]


def _quadratic_with_plain_roots(at: list[int]) -> tuple[Fraction, list[Any]] | None:
    """Return the first coefficient and the roots of the quadratic with some values at 0, 1, -1.

    The roots must be real and different, and simple enough for an answer.
    """
    square = Fraction(at[1] + at[2], 2) - at[0]
    slope = Fraction(at[1] - at[2], 2)
    inside = slope * slope - 4 * square * at[0]
    if square == 0 or inside <= 0:
        return None
    root = sp.sqrt(rational(inside))
    rest = root.as_coeff_Mul()[1]
    if rest != 1 and rest.args[0] > 40:
        return None
    values = [
        sp.expand((-rational(slope) + sign * root) / rational(2 * square)) for sign in (-1, 1)
    ]
    if any(number.q > 12 for value in values for number in value.atoms(sp.Rational)):
        return None
    return square, values


@harder_template(SUBJECT, "singular_matrix_parameter")
def singular_matrix_parameter(rng: Rng, level: int) -> Draft:
    """All values of a letter for which a matrix is not invertible."""
    size = level + 2
    k = sp.Symbol("k", real=True)
    for _ in range(60):
        rows = [
            [rng.nonzero(-4, 4) if rng.chance(7 - level, 7) else 0 for _ in range(size)]
            for _ in range(size)
        ]
        places = list(zip(rng.sample(range(size), 2), rng.sample(range(size), 2), strict=True))

        def with_letter(value: Any, rows: Rows = rows, places: Any = places) -> list[list[Any]]:
            """Return the matrix with a value in the two places of the letter."""
            return [
                [value if (i, j) in places else entry for j, entry in enumerate(row)]
                for i, row in enumerate(rows)
            ]

        found = _quadratic_with_plain_roots([_determinant(with_letter(t)) for t in (0, 1, -1)])
        if found:
            break
    else:
        raise Retry
    square, values = found
    matrix = sp.Matrix(with_letter(k))

    def verify() -> str:
        claimed = rational(square) * sp.prod([k - value for value in values])
        if sp.expand(matrix.det(method="berkowitz") - claimed) != 0:
            raise VerificationError("the determinant with the letter has other roots")
        return "whole determinants at three values against the determinant with the letter in it"

    prompt = (
        f"Find all real values of $k$ for which the matrix ${latex(matrix)}$ is not invertible."
    )
    return Draft(prompt, "set", values, verify)
