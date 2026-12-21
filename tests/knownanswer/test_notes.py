"""The notes on wrong replies: each belongs to a question of its edition, and its numbers hold."""

from __future__ import annotations

import re
import tomllib
from importlib import resources

import pytest
import sympy as sp

from knownanswer.edition import load_edition
from knownanswer.mathml import text_with_math

NOTES = tomllib.loads(
    (resources.files("knownanswer") / "notes" / "pilot.toml").read_text(encoding="utf-8")
)
EDITION = load_edition("pilot")
QUESTIONS = {question.id: question for question in EDITION.questions}
lam, x, y, z = sp.symbols("lambda x y z")


def _matrix(key: str) -> sp.Matrix:
    """Return the matrix of a question, read from its LaTeX."""
    body = re.search(r"\\begin\{matrix\}(.*?)\\end\{matrix\}", QUESTIONS[key].prompt).group(1)
    return sp.Matrix([
        [sp.Integer(cell.strip()) for cell in row.split("&")] for row in body.split(r"\\")
    ])


def _answer(key: str) -> sp.Expr:
    return sp.sympify(QUESTIONS[key].answer)


def test_the_notes_belong_to_the_pilot_edition() -> None:
    assert NOTES["edition_sha256"] == EDITION.sha256
    keys = [(note["question"], note["model"]) for note in NOTES["note"]]
    assert len(keys) == len(set(keys))
    for note in NOTES["note"]:
        assert note["question"] in QUESTIONS
        assert re.fullmatch(r"[0-9a-f]{12,64}", note["reply_sha256"])
        assert str(note["checked"]) == "2026-12-21"
        assert "<code>" not in text_with_math(" ".join(note["text"].split()))


def _note(key: str) -> str:
    return next(note["text"] for note in NOTES["note"] if note["question"] == key)


def test_determinant_014() -> None:
    key = "pilot/algebra/determinant/014"
    reduced = sp.Matrix([[-9, -2, 0, 5], [-22, 10, 0, 10], [-4, 4, 1, 2], [0, 0, 5, -8]])
    assert _matrix(key).det() == reduced.det() == _answer(key) == 1412
    assert list(reduced[:, 2]) == [0, 0, 1, 5]
    assert reduced.cofactor(3, 2) == 68
    assert reduced[2, 2] * reduced.cofactor(2, 2) == 1072
    assert "$5 \\cdot 68 = 340$" in _note(key)


def test_determinant_017() -> None:
    key = "pilot/algebra/determinant/017"
    matrix = _matrix(key)
    assert (matrix.minor(1, 1), matrix.minor(1, 3)) == (-393, -178)
    assert matrix[1, 1] * matrix.cofactor(1, 1) + matrix[1, 3] * matrix.cofactor(1, 3) == 1357
    assert matrix.det() == _answer(key) == -3 * (-393) - (-178)


def test_determinant_020() -> None:
    key = "pilot/algebra/determinant/020"
    reduced = sp.Matrix([[0, 15, -17, 7], [1, -5, 4, -1], [0, -22, 25, -1], [0, -31, 23, -9]])
    assert reduced.det() == _matrix(key).det() == _answer(key) == -1692
    assert list(reduced[:, 0]) == [0, 1, 0, 0]
    assert reduced.minor(1, 0) == 1692


def test_determinant_032() -> None:
    key = "pilot/algebra/determinant/032"
    before = sp.Matrix([[8, -8, 0], [-16, 23, -7], [11, -6, 12]])
    after = sp.Matrix([[8, -8, 0], [0, 7, -7], [0, 5, 12]])
    assert before.det() == after.det() == 952 == 8 * 119
    assert sp.Matrix([[7, -7], [5, 12]]).det() == 119
    assert _matrix(key).det() == _answer(key) == -952
    # What the reply added up: the reduced minor with the entry 11 of row 3 as it was.
    assert 8 * 119 + 11 * sp.Matrix([[-8, 0], [7, -7]]).det() == 1568


def test_determinant_047() -> None:
    key = "pilot/algebra/determinant/047"
    matrix = _matrix(key)
    first, second = matrix.minor_submatrix(0, 0), matrix.minor_submatrix(0, 1)
    assert (first.det(), second.det()) == (-47, 138)
    assert (-2) * 33 - 1 * (-19) == -47
    assert sp.Matrix([[-6, 5], [-3, -3]]).det() == 33
    assert sp.Matrix([[3, 5], [2, -3]]).det() == -19
    assert matrix.det() == _answer(key) == 47 - 5 * 138


@pytest.mark.parametrize(
    ("key", "product", "polynomial", "values", "determinant"),
    [
        ("pilot/algebra/eigenvalues/006", 19 * 26, lam**2 + 7 * lam + 6, {-1, -6}, 6),
        ("pilot/algebra/eigenvalues/036", 15 * 23, lam**2 - 8 * lam + 15, {3, 5}, 15),
    ],
)
def test_eigenvalues(
    key: str, product: int, polynomial: sp.Expr, values: set[int], determinant: int
) -> None:
    matrix = _matrix(key)
    assert sp.expand((matrix - lam * sp.eye(2)).det()) == polynomial
    assert set(matrix.eigenvals()) == values == set(sp.sympify(QUESTIONS[key].answer.split(",")))
    assert matrix.det() == determinant
    assert str(product) in _note(key)


def test_eigenvalues_036_the_wrong_values_give_another_product() -> None:
    assert sp.expand((4 - sp.sqrt(7)) * (4 + sp.sqrt(7))) == 9
    assert (-2) * (-5) == 10


def test_linear_system_002() -> None:
    key = "pilot/algebra/linear_system/002"
    found = sp.solve([2 * x - 5 * y - 5 * z + 12, 5 * x - 2 * y - 6, -2 * x - 3 * y - 4 * z - 2])
    assert (found[x], found[y], found[z]) == tuple(_answer(key))
    assert sp.Rational(6, 5) == sp.Rational(66, 55)
    assert sp.Rational(-796, 55) + sp.Rational(66, 55) == sp.Rational(-146, 11)
    assert 5 * sp.Rational(-466, 55) - 2 * sp.Rational(-398, 11) == 30


def test_linear_system_011() -> None:
    key = "pilot/algebra/linear_system/011"
    first, seventh = -3 * x - y - 4 * z - 9, 4 * x - 8 * y + 4 * z - sp.Rational(4, 3)
    assert sp.expand(first - seventh).coeff(z) == -8
    assert sp.expand(first + seventh) == x - 9 * y - sp.Rational(31, 3)
    found = sp.solve([first, -6 * x - 6 * y - 3 * z - 12, -3 * x + 6 * y - 3 * z + 1])
    assert (found[x], found[y], found[z]) == tuple(_answer(key))
    assert tuple(_answer(key)) == (sp.Rational(7, 39), sp.Rational(-44, 39), sp.Rational(-82, 39))
