"""The questions are drawn as MathML: every formula of the packaged editions, and the rules."""

from __future__ import annotations

from xml.etree import ElementTree

import pytest

from mostlyright.edition import load_edition
from mostlyright.mathml import Unknown, latex_to_mathml, text_with_math


@pytest.mark.parametrize(
    "name",
    [
        "pilot",
        "demo",
        "harder-2026-12",
        "second-2026-12",
        "units-2026-12",
        "geometry-2026-12",
        "statistics-2026-12",
    ],
)
def test_every_question_and_answer_of_a_packaged_edition_is_drawn(name: str) -> None:
    for question in load_edition(name).questions:
        for text in (question.prompt, f"${question.answer_latex}$"):
            shown = text_with_math(text)
            assert "<code>" not in shown, (question.id, text)
            ElementTree.fromstring(f"<p>{shown}</p>")


def test_a_minus_after_an_operator_is_a_sign() -> None:
    assert "<mo>=</mo><mrow><mo>\u2212</mo><mn>40</mn></mrow>" in latex_to_mathml("x = -40")
    assert "<mi>x</mi><mo>\u2212</mo><mn>2</mn>" in latex_to_mathml("x - 2")
    nested = latex_to_mathml("-(-47)")
    assert nested.count("<mrow><mo>\u2212</mo>") == 2


def test_brackets_stretch_only_around_a_tall_part() -> None:
    assert latex_to_mathml(r"\left(3 x\right)").count('stretchy="false"') == 2
    assert "stretchy" not in latex_to_mathml(r"\left(\frac{1}{2}\right)")
    assert latex_to_mathml("f(x, y)").count('stretchy="false"') == 2


def test_a_matrix_is_a_table_between_brackets() -> None:
    shown = latex_to_mathml(r"\left[\begin{matrix}1 & 2\\3 & 4\end{matrix}\right]")
    assert shown.count("<mtr>") == 2
    assert shown.count("<mtd>") == 4
    assert "<mo>[</mo>" in shown


def test_limits_go_under_a_limit_and_beside_an_integral() -> None:
    assert "<munder><mi>lim</mi>" in latex_to_mathml(r"\lim_{x \to 0} x")
    assert "<msubsup><mo>\u222b</mo><mn>0</mn><mn>4</mn></msubsup>" in latex_to_mathml(
        r"\int_{0}^{4} x \, dx"
    )
    assert "<munderover><mo>\u2211</mo>" in latex_to_mathml(r"\sum_{n=0}^{\infty} n")
    assert "<msub><mo>\u222d</mo><mi>E</mi></msub>" in latex_to_mathml(r"\iiint_{E} z \, dV")
    assert "<msub><mo>\u222e</mo><mi>C</mi></msub>" in latex_to_mathml(r"\oint_{C} x \, dy")


def test_a_bar_and_a_hat_stand_over_their_letter() -> None:
    assert latex_to_mathml(r"\bar{x}") == (
        '<math><mover accent="true"><mi>x</mi><mo stretchy="false">\u203e</mo></mover></math>'
    )
    shown = latex_to_mathml(r"\hat{p}_1 - \hat{p}_2")
    hat = '<mover accent="true"><mi>p</mi><mo stretchy="false">\u02c6</mo></mover>'
    assert shown.count(f"<msub>{hat}<mn>") == 2
    # The fraction of a test statistic, with a mean of differences over a root.
    shown = latex_to_mathml(r"t = \frac{\bar{d}}{s / \sqrt{n}}")
    assert shown.count("<mover") == 1
    assert "<mfrac><mover" in shown
    assert "<code>" not in text_with_math(r"The mean is $\bar{x} = 4$.")
    with pytest.raises(Unknown):
        latex_to_mathml(r"\bar")
    with pytest.raises(Unknown):
        latex_to_mathml(r"\tilde{x}")


def test_a_function_name_gets_a_thin_space_after_a_value() -> None:
    shown = latex_to_mathml(r"5 \cos{\left(3 x \right)}")
    assert '<mn>5</mn><mspace width="0.1667em"></mspace><mi>cos</mi><mo>\u2061</mo>' in shown


def test_latex_that_is_not_read_is_shown_as_written() -> None:
    with pytest.raises(Unknown):
        latex_to_mathml(r"\mathbb{R}")
    with pytest.raises(Unknown):
        latex_to_mathml(r"\frac{1}{2")
    assert text_with_math(r"In $\mathbb{R}$, a < b.") == (
        r"In <code>$\mathbb{R}$</code>, a &lt; b."
    )
