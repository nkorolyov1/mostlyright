"""The questions are drawn as MathML: every formula of the packaged editions, and the rules."""

from __future__ import annotations

from xml.etree import ElementTree

import pytest

from mostlyright.edition import load_edition
from mostlyright.mathml import (
    Unknown,
    in_formula,
    latex_to_mathml,
    shown_as_written,
    stray_dollar,
    text_with_math,
)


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
        # The rule on the dollar signs of a question file holds for the guide's own questions.
        assert not stray_dollar(question.prompt), question.id
        assert not shown_as_written(question.prompt), question.id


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
        latex_to_mathml(r"\mathbb{D}")
    with pytest.raises(Unknown):
        latex_to_mathml(r"\frac{1}{2")
    assert text_with_math(r"In $\mathbb{D}$, a < b.") == (
        r"In <code>$\mathbb{D}$</code>, a &lt; b."
    )


@pytest.mark.parametrize(
    ("written", "shown"),
    [
        (r"1 + 2 + \dots + 4", "<mo>+</mo><mi>\u2026</mi><mo>+</mo><mn>4</mn>"),
        (r"a_1, \ldots, a_n", "<mo>,</mo><mi>\u2026</mi><mo>,</mo>"),
        (r"1 \cdots n", "<mrow><mn>1</mn><mi>\u22ef</mi><mi>n</mi></mrow>"),
        (r"x \in \mathbb{R}", "<mrow><mi>x</mi><mo>\u2208</mo><mi>\u211d</mi></mrow>"),
        # What follows the sign is one side of it, so a minus there is a sign as well.
        (r"x \in -A", "<mo>\u2208</mo><mrow><mo>\u2212</mo><mi>A</mi></mrow>"),
        (r"\mathbb{N} \mathbb{Z} \mathbb{Q}", "<mi>\u2115</mi><mi>\u2124</mi><mi>\u211a</mi>"),
        (r"\mathbb{C}^2 \mathbb R", "<msup><mi>\u2102</mi><mn>2</mn></msup><mi>\u211d</mi>"),
        (r"20\% - 5\%", "<mn>20</mn><mi>%</mi><mo>\u2212</mo><mn>5</mn><mi>%</mi>"),
        (r"\$5 \& \#3\_", "<mi>$</mi><mn>5</mn><mi>&amp;</mi><mi>#</mi><mn>3</mn><mi>_</mi>"),
        # Braces that stretch would be drawn with wide spaces, as other brackets would.
        (r"\{1\}", '<mo stretchy="false">{</mo><mn>1</mn><mo stretchy="false">}</mo>'),
    ],
)
def test_dots_sets_of_numbers_and_signs_are_drawn(written: str, shown: str) -> None:
    assert shown in latex_to_mathml(written)


def test_words_in_a_formula_keep_their_spaces() -> None:
    """A plain space at one of their ends would not be drawn, so each becomes a no-break one."""
    assert latex_to_mathml(r"5 \text{ cm}") == (
        "<math><mrow><mn>5</mn><mtext>\u00a0cm</mtext></mrow></math>"
    )
    assert "<msub><mi>x</mi><mtext>max</mtext></msub>" in latex_to_mathml(r"x_\text{max}")
    whole = latex_to_mathml(
        r"\begin{cases} 1 & \text{if } x > 0 \\ 0 & \text{in  all other cases} \end{cases}"
    )
    assert "<mtext>if\u00a0</mtext><mi>x</mi><mo>&gt;</mo><mn>0</mn>" in whole
    assert "<mtext>in\u00a0all\u00a0other\u00a0cases</mtext>" in whole
    # The signs with a backslash are those signs here too, and nothing is taken for HTML.
    assert (
        "<mtext>a\u00a0&lt;\u00a0b\u00a0&amp;\u00a020%\u00a0of\u00a0$5</mtext>"
        in latex_to_mathml(r"\text{a < b \& 20\% of \$5}")
    )


@pytest.mark.parametrize(
    "written",
    [
        # Words with a formula or with braces of their own, and words that end nowhere.
        r"\text{if $x$}",
        r"\text{a {b} c}",
        r"\text{a\\b}",
        r"\text{a",
        r"\text",
        # Another letter or none at all has no sign of its own here.
        r"\mathbb{RR}",
        r"\mathbb{}",
        r"\mathbb",
        r"\mathbb{r}",
        # Words in another type, and signs that are not read.
        r"\textbf{a}",
        r"\vdots",
        r"\notin",
    ],
)
def test_what_is_only_like_them_is_not_drawn(written: str) -> None:
    with pytest.raises(Unknown):
        latex_to_mathml(written)


#: A text of a stranger that would be an element and an entity, if a page took it for HTML.
HOSTILE = "<b onclick=x>&amp;"


@pytest.mark.parametrize(
    ("place", "shown"),
    [
        ("{}", "{}"),
        # After a backslash, outside a formula.
        ("\\{}", "\\{}"),
        # Formulas that are not drawn, each with its own signs around it.
        ("$\\Z{}$", "<code>$\\Z{}$</code>"),
        ("$$\\Z{}$$", "<code>$$\\Z{}$$</code>"),
        ("\\(\\Z{}\\)", "<code>\\(\\Z{}\\)</code>"),
        ("\\[\\Z{}\\]", "<code>\\[\\Z{}\\]</code>"),
        ("$\\{}$", "<code>$\\{}$</code>"),
        ("$\\begin{{{}}}$", "<code>$\\begin{{{}}}$</code>"),
        ("$\\operatorname{{{}}}$", "<code>$\\operatorname{{{}}}$</code>"),
        # Words in a formula that is drawn.
        ("$\\text{{{}}}$", "<math><mtext>{}</mtext></math>"),
    ],
)
def test_no_sign_of_a_text_is_taken_for_html(place: str, shown: str) -> None:
    """Texts come from strangers: only the drawing itself makes elements."""
    drawn = text_with_math(place.format(HOSTILE)).replace("\u00a0", " ")
    assert drawn == shown.format("&lt;b onclick=x&gt;&amp;amp;")
    ElementTree.fromstring(f"<p>{drawn}</p>")


X = "<math><mi>x</mi></math>"


@pytest.mark.parametrize(
    ("written", "shown"),
    [
        (r"A shirt costs \$20 and a hat \$15.", "A shirt costs $20 and a hat $15."),
        (r"It costs \$5. Find $x$.", f"It costs $5. Find {X}."),
        (r"$x$ shirts at \$20 cost \$$x$.", f"{X} shirts at $20 cost ${X}."),
        (r"\$x\$", "$x$"),
        (r"The sum is $\$20$.", "The sum is <math><mrow><mi>$</mi><mn>20</mn></mrow></math>."),
        # A dollar sign after a backslash does not end a formula.
        (r"$x\$", r"$x$"),
        # Two backslashes are a line break in LaTeX, not a backslash before the dollar sign.
        (r"\\$x$", rf"\\{X}"),
    ],
)
def test_a_dollar_sign_after_a_backslash_is_money(written: str, shown: str) -> None:
    assert text_with_math(written) == shown


def test_a_sign_that_latex_writes_with_a_backslash_is_that_sign() -> None:
    text = r"The tax is 5\% of \$20: \#1, a\_b, R\&D, \{1, 2\}."
    assert text_with_math(text) == "The tax is 5% of $20: #1, a_b, R&amp;D, {1, 2}."
    assert "<code>" not in text_with_math(r"It is $20\%$ of $\$5$ and of $\{1, 2\}$.")
    # Any other sign keeps its backslash, and so does the name of a command.
    assert text_with_math(r"\@ \. \, \alpha") == r"\@ \. \, \alpha"


def test_a_formula_can_stand_between_round_and_square_brackets() -> None:
    assert text_with_math(r"Find \(x\).") == f"Find {X}."
    assert text_with_math(r"Find \[x\]") == 'Find <math display="block"><mi>x</mi></math>'
    # The brackets need their backslashes, and both of them.
    for text in (r"f(x) and [x]", r"\(x", r"x\]", r"\(x\]", r"\\(x\\)"):
        assert text_with_math(text) == text


def test_a_line_break_stays_one() -> None:
    assert text_with_math("Solve\n$x$\n  < 2") == f"Solve<br>{X}<br>  &lt; 2"
    # Inside a formula it is a space, as in LaTeX.
    assert text_with_math("$x\n+ 2$") == text_with_math("$x + 2$")
    # A formula with a line of its own needs no second line break after it.
    block = '<math display="block"><mi>x</mi></math>'
    assert text_with_math("Find\n$$x$$ \nand\ny") == f"Find<br>{block}and<br>y"
    # One that cannot be read is shown in the line, and keeps it.
    assert text_with_math("$$\\Z$$\nand") == "<code>$$\\Z$$</code><br>and"


@pytest.mark.parametrize(
    ("start", "end"),
    [("{", "}"), ("x^{", "}"), (r"\sqrt{", "}"), (r"\left(", r"\right)"), (r"\sqrt", "")],
)
def test_a_formula_that_is_nested_too_deeply_is_shown_as_written(start: str, end: str) -> None:
    formula = start * 5 + " x " + end * 5
    assert latex_to_mathml(formula).count("<mi>x</mi>") in (1, 6)
    for depth in (100, 2_000):
        formula = start * depth + " x " + end * depth
        with pytest.raises(Unknown, match="nested too deeply"):
            latex_to_mathml(formula)
        assert text_with_math(f"Find ${formula}$.") == f"Find <code>${formula}$</code>."


@pytest.mark.parametrize(
    ("start", "end"),
    [("{", "}"), ("x^{", "}"), (r"\sqrt{", "}"), (r"\left(", r"\right)"), (r"\frac{1}{", "}")],
)
def test_a_formula_with_thirty_levels_is_drawn(start: str, end: str) -> None:
    """A continued fraction can go deep: the limit guards the program, not the writer."""
    formula = start * 30 + " y " + end * 30
    assert latex_to_mathml(formula).count("<mi>y</mi>") == 1
    assert "<code>" not in text_with_math(f"Find ${formula}$.")


def test_a_long_formula_is_not_a_deep_one() -> None:
    """Parts that stand side by side add nothing to the depth, with braces or without them."""
    shown = latex_to_mathml(" + ".join([r"\frac{x}{2} \sqrt 3"] * 100))
    assert shown.count("<mfrac>") == shown.count("<msqrt>") == 100


@pytest.mark.parametrize(
    ("text", "place"),
    [
        ("Tickets cost $20 and $15.", "$20 and $15"),
        ("The price rose from $5 to $10.", "$5 to $10"),
        ("Pay $20 or $15.", "$20 or $15"),
        ("Between $5 and $10 per unit, with $x$ units.", "$5 and $10"),
        ("A shirt costs $20 and a hat costs $15. Find $x$.", "$20 and a hat costs $15"),
        ("A shirt costs $20.", "$20."),
        ("It costs $20-$30.", "$20-$30"),
        ("Find $x$ if it costs $20.", "$20."),
        ("It costs $20 and we have $n$ shirts.", "$20 and we have $"),
        ("She has $a and he has $b.", "$a and he has $"),
        ("$ x $", "$ x $"),
        ("$x$2", "$x$2"),
        ("$$x$ is", "$$x$ is"),
        (r"\(x$\)", r"\(x$\)"),
    ],
)
def test_a_dollar_sign_that_belongs_to_no_formula_is_found(text: str, place: str) -> None:
    assert stray_dollar(text) == place


@pytest.mark.parametrize(
    ("text", "place"),
    [
        # A dollar sign between brackets, as at the head of a column.
        ("The cost ($) and the price ($) of a hat.", "$) and the price ($"),
        ("Revenue ($): 10, 12, 15\nCost ($): 4, 5, 7", "$): 10, 12, 15\nCost ($"),
        ("The price [$] and the cost [$]", "$] and the cost [$"),
        ("The price [$], the cost [$]", "$], the cost [$"),
        ("The price {$} and the cost {$}", "$} and the cost {$"),
        ("Its price ($)and its cost ($)", "$)and its cost ($"),
        # The same, where what follows the first sign, or stands before the second, is a word.
        ("In dollars ($)or in US$.", "$)or in US$"),
        ("In dollars [$]or in US$.", "$]or in US$"),
        ("In dollars {$}or in US$.", "$}or in US$"),
        ("In US$-dollars ($).", "$-dollars ($"),
        ("In US$-dollars [$].", "$-dollars [$"),
        ("In US$-dollars {$}.", "$-dollars {$"),
        # One in a unit.
        ("Either US$/kg or US$/lb", "$/kg or US$"),
        ("Either 5$/kg or 2$/lb", "$/kg or 2$"),
        ("The rates \u20ac/$ and \u00a3/$ of today", "$ and \u00a3/$"),
        # One after the letters of its currency, before an amount that is a letter.
        ("A hat costs US$x and a shirt US$y.", "$x and a shirt US$"),
        ("The rate is NZ$x/NZ$y.", "$x/NZ$"),
        ("Pay A$x, or A$y.", "$x, or A$"),
        # One after its amount.
        ("It costs 5$, and 6$.", "$, and 6$"),
        ("It costs 5$; the other 6$.", "$; the other 6$"),
        ("It costs 5$: the other 6$.", "$: the other 6$"),
        # One before an amount that is a letter, joined to the amount before it.
        ("It costs $5/$x for each.", "$5/$"),
        ("It costs $5-$a.", "$5-$"),
        ("It costs $5\u2013$a.", "$5\u2013$"),
        ("It costs $5\u2014$a.", "$5\u2014$"),
        ("It costs $5+$a.", "$5+$"),
        ("The odds are $5:$a.", "$5:$"),
        ("She has $a,$b and $c.", "$a,$"),
        ("She has $a;$b.", "$a;$"),
        ("1 hat=$a and 2 hats=$b", "$a and 2 hats=$"),
        ("With US$=5 and C$=4 it is right.", "$=5 and C$"),
    ],
)
def test_a_dollar_sign_in_brackets_or_in_a_unit_is_found(text: str, place: str) -> None:
    """What stands between two of them begins or ends as no formula does."""
    assert stray_dollar(text) == place
    # With the backslashes that the message asks for, the page shows the text as it is meant.
    written = text.replace("$", "\\$")
    assert not stray_dollar(written)
    assert text_with_math(written).replace("<br>", "\n") == text


@pytest.mark.parametrize(
    "text",
    [
        "",
        "No formula.",
        r"It costs \$20 or \$15.",
        r"$x$ of them cost $\$20$, not \$15.",
        "Let $f(x) = x^2$. Find $f'(2)$, ($x$) and $y$-axis.",
        "$$x$$",
        "$$ x + 2 $$ 3",
        "$x$$y$",
        r"\( x \) and \[ y \]",
        r"10$^{\circ}$C",
        # Brackets that close in the formula, or that a formula alone names.
        "($= 5$), ($x$), $(0, 1]$, $[0, 1)$, $|x|$, $x!$ and $n$th",
        r"$\{1, 2\}$, $\left(x\right)$ and $\left[0, 1\right]$",
        r"Write $($, $[$ or $\{$, and $)$, $]$ or $\}$.",
        # Intervals whose brackets point away from them.
        r"On $]0, 1[$, $[0, 1[$, $]-\infty, 0]$ and $]\frac{1}{2}, \pi[$.",
        r"Let $x \in ]0, 1[$, or $x$ in $]a; b[$ and in $[0, 1[ \cup ]2, 3]$.",
        # One side of a place, and a sign that is an index.
        r"As $x \to 0^+$, as $x \to 2^-$, on $\mathbb{R}^+$, with $a_+$ and $0^-$-values.",
        # A gap for the answer after the formula, and a list of formulas.
        "Find $2 + 3 =$ ?",
        "Find $2 + 3 =$ ___, and $x^2 + 6 x +$____.",
        "Let $x = 2,$ $y = 3;$ and $z = 4$.",
        r"Leave a space: $5\,$cm and $x\;$.",
        # Capital letters directly before a formula, and at its end.
        r"Of the points A$(1, 2)$, B$(3, 4)$ and C$(5, D)$, which is on the way A$\to B$?",
        "The matrix AB$x + CAB$ is given.",
        # A sign alone.
        "Which of $<$, $=$ and $>$ fits, $+$ or $-$, or $/$?",
        # The two sides of an equation, each in a formula of its own.
        "So $f'(x)$ $= 2 x$.",
        "$$x = 2,$$ and",
    ],
)
def test_a_formula_is_not_taken_for_money(text: str) -> None:
    assert not stray_dollar(text)


def test_a_place_in_a_text_is_inside_a_formula_or_not() -> None:
    text = r"It costs \$2, so $x = \frac{1}{2}$ and \(y\)."
    assert "".join(sign for at, sign in enumerate(text) if in_formula(text, at)) == (
        r"x = \frac{1}{2}$(y\)"
    )


def test_what_a_page_shows_as_written_is_named() -> None:
    text = r"In $\mathbb{D}$, \frac{1}{2} of \$20 is $x$, 5\% \& more. \[\Z\]"
    assert shown_as_written(text) == [r"$\mathbb{D}$", r"\frac", r"\[\Z\]"]
    assert "\\frac{1}{2}" in text_with_math(text)
