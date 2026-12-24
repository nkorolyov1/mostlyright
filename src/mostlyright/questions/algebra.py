"""Templates for the subject "Algebra"."""

from __future__ import annotations

from fractions import Fraction

import sympy as sp
from mpmath import mp

from ..prng import Rng
from .base import Draft, Retry, VerificationError, close, latex, template, x, y, z

SUBJECT = "algebra"


def _matrix(rng: Rng, size: int, low: int, high: int) -> list[list[int]]:
    return [[rng.randint(low, high) for _ in range(size)] for _ in range(size)]


def determinant_by_expansion(rows: list[list[int]]) -> int:
    """Return the determinant by expansion along the first row (plain integers)."""
    if len(rows) == 1:
        return rows[0][0]
    total = 0
    for column, entry in enumerate(rows[0]):
        if entry == 0:
            continue
        minor = [row[:column] + row[column + 1 :] for row in rows[1:]]
        total += (-1) ** column * entry * determinant_by_expansion(minor)
    return total


@template(SUBJECT, "linear_system")
def linear_system(rng: Rng, level: int) -> Draft:
    """A system of linear equations with one solution."""
    size = 2 if level == 1 else 3
    symbols = (x, y, z)[:size]
    rows = _matrix(rng, size, -9 if level == 1 else -6, 9 if level == 1 else 6)
    if determinant_by_expansion(rows) == 0:
        raise Retry
    if any(sum(1 for entry in row if entry) < 2 for row in rows):
        raise Retry
    if level < 3:
        planned = [rng.randint(-9, 9) for _ in range(size)]
        right = [sum(a * v for a, v in zip(row, planned, strict=True)) for row in rows]
    else:
        right = [rng.randint(-12, 12) for _ in range(size)]
    solution = list(sp.Matrix(rows).LUsolve(sp.Matrix(right)))
    if level == 3 and (
        all(value.is_integer for value in solution) or any(value.q > 60 for value in solution)
    ):
        raise Retry
    equations = " \\\\ ".join(
        f"{latex(sum(a * s for a, s in zip(row, symbols, strict=True)))} = {b}"
        for row, b in zip(rows, right, strict=True)
    )
    names = ", ".join(f"${latex(symbol)}$" for symbol in symbols)

    def verify() -> str:
        values = [Fraction(int(value.p), int(value.q)) for value in solution]
        for row, b in zip(rows, right, strict=True):
            if sum(a * v for a, v in zip(row, values, strict=True)) != b:
                raise VerificationError("the solution does not satisfy an equation")
        return "LU solution against substitution into every equation in exact fractions"

    prompt = (
        f"Solve the system of equations $$\\begin{{cases}} {equations} \\end{{cases}}$$ "
        f"Give the values of {names} in this order."
    )
    return Draft(prompt, "tuple", solution, verify, names=tuple(str(symbol) for symbol in symbols))


@template(SUBJECT, "determinant")
def determinant(rng: Rng, level: int) -> Draft:
    """The determinant of a matrix of whole numbers."""
    if level == 1:
        rows = _matrix(rng, 3, -5, 5)
    elif level == 2:
        rows = _matrix(rng, 3, -12, 12)
    else:
        rows = _matrix(rng, 4, -6, 6)
    if sum(1 for row in rows for entry in row if entry == 0) > len(rows):
        raise Retry
    matrix = sp.Matrix(rows)
    answer = matrix.det()

    def verify() -> str:
        if determinant_by_expansion(rows) != answer:
            raise VerificationError("the two determinants differ")
        return "sympy determinant against expansion along the first row in plain integers"

    prompt = f"Compute the determinant of the matrix ${latex(matrix)}$."
    return Draft(prompt, "number", answer, verify)


@template(SUBJECT, "root_symmetric_function")
def root_symmetric_function(rng: Rng, level: int) -> Draft:
    """A symmetric expression of the roots of a cubic, found from its coefficients."""
    a = rng.randint(-7, 7)
    b = rng.randint(-7, 7)
    c = rng.nonzero(-7, 7)
    polynomial = x**3 + a * x**2 + b * x + c
    if sp.discriminant(polynomial, x) == 0:
        raise Retry
    if level == 1:
        target = "r_1^2 + r_2^2 + r_3^2"
        answer = sp.Integer(a * a - 2 * b)
        power = 2
    elif level == 2:
        target = "\\frac{1}{r_1} + \\frac{1}{r_2} + \\frac{1}{r_3}"
        answer = sp.Rational(-b, c)
        power = -1
    else:
        target = "r_1^3 + r_2^3 + r_3^3"
        answer = sp.Integer(-(a**3) + 3 * a * b - 3 * c)
        power = 3

    def verify() -> str:
        roots = mp.polyroots([1, a, b, c], maxsteps=200, extraprec=200)
        total = mp.fsum(root**power for root in roots)
        close(mp.im(total), mp.mpf(0), 1e-25)
        close(mp.re(total), mp.mpf(answer.p) / answer.q, 1e-25)
        return "Vieta's formulas against the numerically computed roots"

    prompt = (
        f"Let $r_1$, $r_2$ and $r_3$ be the three roots (real or complex) of the polynomial "
        f"${latex(polynomial)}$. Find the value of ${target}$."
    )
    return Draft(prompt, "number", answer, verify)


@template(SUBJECT, "eigenvalues")
def eigenvalues(rng: Rng, level: int) -> Draft:
    """All eigenvalues of a matrix of whole numbers."""
    size = 3 if level == 3 else 2
    spread = {1: 6, 2: 12, 3: 5}[level]
    values = rng.sample(range(-spread, spread + 1), size)
    basis = sp.eye(size)
    for _ in range(3 if size == 2 else 4):
        i, j = rng.sample(range(size), 2)
        basis[i, :] += rng.nonzero(-2, 2) * basis[j, :]
    matrix = basis * sp.diag(*values) * basis.inv()
    if matrix.is_upper or matrix.is_lower or max(abs(entry) for entry in matrix) > 60:
        raise Retry

    def verify() -> str:
        found = matrix.eigenvals()
        if set(found) != set(values) or any(count != 1 for count in found.values()):
            raise VerificationError("the characteristic polynomial has other roots")
        return "eigenvalues by construction against the roots of the characteristic polynomial"

    prompt = f"Find all eigenvalues of the matrix ${latex(matrix)}$."
    return Draft(prompt, "set", [sp.Integer(value) for value in values], verify)
