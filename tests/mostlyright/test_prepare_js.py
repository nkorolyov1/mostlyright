"""The page "Prepare your exercises" reads, draws, judges and writes as the program does.

Its script (prepare.js) runs in the browser.  These tests run it with Node.js, when it is
installed, beside the program that takes a question file in: how a right answer is read, how
a text is drawn, whether an exercise is taken, and what a file holds.  The texts are those of
the packaged editions, a list of hard ones, and texts put together at random from a fixed
seed.  What the page itself shows is in test_prepare_page.py.
"""

from __future__ import annotations

import random
import re
import tomllib
import unicodedata
from collections.abc import Iterator
from itertools import product
from typing import Any

import pytest

from mostlyright import question_file
from mostlyright.answers.expr import Inf
from mostlyright.answers.parse import ParseError, normalize, parse_expression, split_items
from mostlyright.courses import MAX_EXERCISES
from mostlyright.edition import load_edition, packaged_editions
from mostlyright.mathml import shown_as_written, stray_dollar, text_with_math
from mostlyright.page import PREPARE_SCRIPT
from mostlyright.question_file import (
    FILE_KINDS,
    MAX_PROMPT,
    MAX_VALUES,
    QuestionFileError,
    latex_text,
    parse_question_file,
    plain_text,
)
from mostlyright.questions import Question, subjects_of
from mostlyright.site import COURSE_FILE

from .prepare_run import NODE, ask

pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")

LISTS = ("tuple", "set")
#: The letters that an antiderivative may carry as its constant.
CONSTANTS = question_file._INTEGRATION_CONSTANTS


def _questions(every: int) -> Iterator[Question]:
    """Yield every so many questions of each packaged edition, without those that have a unit."""
    for name in packaged_editions():
        found = [one for one in load_edition(name).questions if one.kind in FILE_KINDS]
        yield from found[::every]


# --------------------------------------------------------------------------
# Reading an answer and drawing a text
# --------------------------------------------------------------------------


def _listed(signs: str) -> list[str]:
    """Return signs and names that are written with spaces between them."""
    return signs.split()


#: Right answers as people type them, and texts that nobody can read.
TYPED = """
7/3¦-7/3¦2 1/3¦2½¦½¦x²¦x⁻¹¦x^-1¦x^(-1)¦−3¦– 3¦2·3¦2×3¦6÷2¦0.5¦.5¦3.¦1e3¦2e-3¦1,5¦1 000¦3!¦(2x+1)!¦3!!¦
sqrt(2)¦sqrt 2¦sqrt2¦√2¦√(2)¦√x+1¦cbrt(8)¦root(3, x)¦2sqrt(3)/2¦\\sqrt[3]{x}¦\\sqrt{x+1}¦\\sqrt2¦
pi¦π¦2pi¦\\pi/4¦e¦e^2¦e^2x¦e^{2x}¦e^(2x)¦exp(2x)¦E¦oo¦∞¦-\\infty¦infinity¦
sin x¦sin(x)¦sin 2x¦sin x cos x¦sin^2 x¦sin^2(x)¦sin^-1(x)¦sin^{-1} x¦arcsin(x)¦asin x¦Sin(x)¦sinx¦
ln x¦ln(x)¦LN(x)¦log x¦log(x)¦log2(x)¦log_2(x)¦log_2 8¦log10(x)¦log_{10}(x)¦log_x(2)¦ln|x|¦ln(|x|)¦
|x|¦2|x|¦|x||x|¦||x|-1|¦|x¦abs(x)¦\\left|x\\right|¦\\left(x+1\\right)¦[x+1]^2¦{x+1}¦((x)¦(x))¦()¦
1/2x¦1/(2x)¦x/2y¦2x sin(x)¦x(x+1)¦x y¦xy¦x2¦2x3¦x^2y¦x^2^3¦x^{2^3}¦2^-1¦-x^2¦(-x)^2¦--x¦+x¦x-¦*x¦x**2¦
\\frac{1}{2}¦\\frac12¦\\frac{x}{y}¦\\dfrac{3}{4}x¦\\frac{1}{¦\\tfrac{1}{2}¦2\\frac{1}{3}¦\\cdot¦2\\cdot 3¦2\\times 3¦
x + C¦x^2/2 + C¦C¦c x¦K¦y = 2x¦x = 5¦(1, 2)¦1, 2¦{1, 2}¦\\{1, 2\\}¦[1, 2]¦1; 2¦(1, (2, 3))¦1,,2¦,¦;¦
\\theta¦theta¦\\alpha x¦t¦t^2 + 1¦a b c¦x ± 1¦\\pm 2¦x ≈ 2¦5%¦$5$¦$x^2$¦$$x$$¦`x`¦'x'¦x'¦f(x)¦f'(x)¦
x < 3¦(0, 1]¦no¦DNE¦undefined¦¦  ¦...¦x_1¦x_{12}¦\\text{x}¦\\mathrm{e}^x¦e^{-x^2/2}¦1/0¦0/0¦0^0¦x?¦é¦😀
""".replace("\n", "").split("¦")
PIECES = _listed("""
1 2 3 10 0 12 1/2 0.5 .5 x y t e E C k pi π ∞ oo + - * / ^ ** ( ) [ ] { } | , ; ! _ = ² ⁻¹ ½ ¾ − · × ÷ ~
sin cos tan ln log log2 log_2 sqrt cbrt root exp abs arcsin asinh cosec Sin sin^2 sin^-1 % $ ` ' ± ≈ 2e3
\\frac{1}{2} \\frac{x}{y} \\frac12 \\frac \\sqrt{2} \\sqrt[3]{x} \\sqrt \\pi \\sin \\ln \\left( \\right) \\left
\\, \\cdot \\text{x} \\alpha \\foo \\{ \\} \\\\ \\infty \\pm xy 2x x2 e^2x 1/2x ... . 𝑥 ｘ # é θ √ √2 abc max 3! (2x+1)
""")
LEAVES = [
    "1",
    "2",
    "3",
    "7",
    "12",
    "x",
    "y",
    "pi",
    "e",
    "x^2",
    "2x",
    "1/2",
    "sqrt(2)",
    "ln 2",
    "x²",
    "-1",
]
CALLS = [
    "sin",
    "cos",
    "ln",
    "log",
    "sqrt",
    "exp",
    "arctan",
    "abs",
    "log_2",
    "\\sin",
    "\\ln",
    "tan^2",
]


def _pieces(rng: random.Random) -> str:
    """Return signs and names in any order: mostly nothing that can be read."""
    return "".join(rng.choice([*PIECES, " "]) for _ in range(rng.randint(1, 6)))


def _formula(rng: random.Random, depth: int, leaves: list[str]) -> str:
    """Return a formula with up to so many steps, typed in one of the usual ways."""
    if depth <= 0 or rng.random() < 0.3:
        return rng.choice(leaves)
    left, right = _formula(rng, depth - 1, leaves), _formula(rng, depth - 1, leaves)
    if rng.random() < 0.65:
        return left + rng.choice([" + ", " - ", "+", "-", "*", " ", "", "/", "^"]) + right
    held = rng.choice(["(%s)", "(%s)", " %s", "\\left(%s\\right)"]) % left
    return rng.choice(CALLS) + held + rng.choice(["", "", "!", "^2"])


def _read(text: str, letters: tuple[str, ...], constants: tuple[str, ...]) -> list[str]:
    """Return how the program reads a right answer: made plain, as text and as LaTeX.  For a
    text that it does not read, the reason."""
    plain = []
    try:
        plain.append(normalize(text))
        node = parse_expression(*plain, variables=letters, constants=constants, strict=True)[0].node
    except ParseError as problem:
        return ["unread", problem.reason.removesuffix("_notation"), *plain]
    if any(isinstance(part, Inf) for part in question_file._parts(node)):
        return ["read", *plain, "infinite"]
    return ["read", *plain, plain_text(node), latex_text(node)]


def test_an_answer_is_read_as_the_program_reads_it() -> None:
    rng = random.Random(2027)
    typed = [*TYPED, *(_pieces(rng) for _ in range(1500))]
    typed += [_formula(rng, rng.randint(0, 4), LEAVES) for _ in range(1500)]
    letters = [("x",), ("x", "y"), (), ("t",), ("x", "y", "t")]
    asked = [(text, rng.choice(letters), rng.choice([(), CONSTANTS])) for text in typed]
    asked += [(text, ("x",), ()) for text in TYPED]
    for question in _questions(9):
        constants = CONSTANTS if question.kind == "antiderivative" else ()
        texts = split_items(question.answer) if question.kind in LISTS else [question.answer]
        if question.kind not in LISTS:
            texts += [f"${question.answer_latex}$", question.integrand or ""]
        asked += [(text, question.variables, constants) for text in texts]
    answers = ask(*(("read", one) for one in asked))
    unlike = [
        (one, wanted, found)
        for one, found in zip(asked, answers, strict=True)
        if (wanted := _read(*one)) != found
    ]
    assert not unlike, (len(unlike), unlike[:5])
    # The lists hold enough of both: texts that are read, and texts that are not.
    assert 800 < sum(found[0] == "read" for found in answers) < len(answers) - 800


def test_the_values_of_a_list_are_told_apart_as_the_program_does() -> None:
    rng = random.Random(7)
    texts = [
        *TYPED,
        *(_pieces(rng) + rng.choice([",", ", ", ";"]) + _pieces(rng) for _ in range(900)),
    ]
    assert ask(*(("split", text) for text in texts)) == [split_items(text) for text in texts]


#: What stands in the texts of exercises: formulas in LaTeX, prices, and signs of a page.
WORDS = """
$x$¦$x^2$¦$¦$$¦$ x$¦$5¦$5$¦US$¦$20 and $30¦\\$20¦ the cost ¦ and ¦$]0, 1[$¦$[0,1)$¦\\(x\\)¦\\[x^2\\]¦$$x^2$$¦<b>¦&¦"¦'''¦
f'(x)¦$f''(x)$¦$\\frac{1}{2}$¦\\frac{1}{2}¦$\\int_0^1 x\\,dx$¦$\\sum_{n=0}^{\\infty} \\frac{1}{n!}$¦$x \\le 3$¦%¦\\%¦
$\\lim_{x \\to 0} \\frac{\\sin x}{x}$¦$\\begin{pmatrix}1&2\\\\3&4\\end{pmatrix}$¦$\\mathbb{R}$¦$\\text{ if } x$¦$\\bar x$¦
$\\left(\\frac{1}{2}\\right)^n$¦$-(-47)$¦$x^{2^{3}}$¦$x^2^3$¦$a_1^2$¦$\\log_2 8$¦$2\\sin x\\cos x$¦$\\{1,2\\}$¦$|x|$¦$é$¦
$\\binom{n}{k}$¦$\\sqrt[3]{x}$¦$\\sqrt x$¦$x^23$¦$0^+$¦$2 + 3 =$ ?¦/kg¦. Find ¦, ¦?¦é¦$x\\$y$¦😀¦$\\quad x$¦$x=$¦{¦}
""".replace("\n", "").split("¦")
TEX = _listed("""
x 2 { } ^ _ \\frac \\sqrt \\left \\right ( ) \\begin{matrix} \\end{matrix} & \\\\ + - = \\sin \\int \\sum \\lim \\to \\bar
\\mathbb R \\text{a} \\{ \\} | \\| . [ ] \\cdot ' 12 3.5 \\, \\infty \\langle ! \\text ~ \\foo
""")


def test_a_text_is_drawn_as_the_pages_of_the_guide_draw_it() -> None:
    rng = random.Random(11)
    texts = [*WORDS, *(question.prompt for question in _questions(3))]
    texts += [f"${question.answer_latex}$" for question in _questions(9)]
    texts += [
        "".join(rng.choice([*WORDS, "\n"]) for _ in range(rng.randint(2, 5))) for _ in range(1500)
    ]
    texts += [
        "$" + "".join(rng.choice([*TEX, " "]) for _ in range(rng.randint(1, 8))) + "$"
        for _ in range(1500)
    ]
    answers = ask(*(("draw", text) for text in texts))
    for text, found in zip(texts, answers, strict=True):
        # The drawing, the dollar sign that begins no formula, and what no page can draw.
        assert found == [text_with_math(text), stray_dollar(text), shown_as_written(text)], text


# --------------------------------------------------------------------------
# Whether an exercise is taken
# --------------------------------------------------------------------------


PROMPTS = (
    "Compute $\\sin(1) + \\sqrt{2}$.",
    "Solve $x^2 = 2$.",
    "It costs $5.",
    "Let $f(x)=x^2$. Find $f'(x)$.",
    "Ends with a prime f'",
    "Three ''' in it",
    "Two\nlines with \\alpha",
    "A \\$5 price",
    " spaced ",
    "Tab\there",
    '"quoted"',
    "A backslash at the end \\",
    "$x$5",
)
PRIMITIVES = (
    ("2x", "x^2"),
    ("1/x", "ln|x|"),
    ("1/x", "ln(x)"),
    ("e^(2x)", "e^(2x)/2"),
    ("tan x", "-ln|cos x|"),
    ("sqrt(x)", "2/3 x^(3/2)"),
    ("t^2", "t^3/3"),
    ("a x", "a x^2/2"),
    ("|x|", "x|x|/2"),
    ("5", "5x"),
)


def _exercise(rng: random.Random) -> dict[str, Any]:
    """Return an exercise as somebody may leave it on the page: right, wrong or half done."""
    numbers = [leaf for leaf in LEAVES if not re.search(r"[xy]", leaf)] + ["0.5", "0", "-2", "2½"]
    formulas = [*LEAVES, "e^2x", "1/2x", "log x", "|x|", "t"]
    kind = rng.choice(FILE_KINDS)
    item = {
        "subject": rng.choice(["algebra", "integral_calc"]),
        "kind": kind,
        "prompt": rng.choice(PROMPTS),
    }

    def answer() -> str:
        if kind == "number":
            return _formula(rng, rng.randint(0, 2), numbers)
        if kind in LISTS:
            values = (
                _formula(rng, rng.randint(0, 1), numbers) for _ in range(rng.choice([1, 2, 2, 3]))
            )
            return rng.choice(["%s", "%s", "(%s)", "{%s}"]) % rng.choice([", ", "; "]).join(values)
        return _formula(rng, rng.randint(0, 3), formulas)

    item["answer"] = answer()
    if kind == "antiderivative":
        item["integrand"], item["answer"] = rng.choice(PRIMITIVES)
        if rng.random() < 0.3:
            item[rng.choice(["integrand", "answer"])] = answer()
    if kind in ("tuple", "expression"):
        item["names"] = rng.choice(["", "", "x, y", "y", "1x, y", "x, x"])
    if kind in ("expression", "antiderivative") and rng.random() < 0.2:
        item["letters"] = rng.choice(["x", "x, y", "x y t", "e", "xy"])
    if rng.random() < 0.3:
        item["student"] = rng.choice([answer(), item["answer"], "x^2 + 1"])
    if rng.random() < 0.3:
        item["forbid"] = True
    return item


def _taken(file: str) -> Question | None:
    """Return the first question of a file, or None when the program refuses the file."""
    try:
        return parse_question_file(file).questions[0]
    except QuestionFileError:
        return None


def test_an_exercise_is_ready_only_when_the_program_takes_it() -> None:
    rng = random.Random(31)
    items = [_exercise(rng) for _ in range(900)]
    ready = 0
    for item, seen in zip(items, ask(*(("look", item) for item in items)), strict=True):
        question = _taken(seen["file"])
        if seen["state"] == "ready" and not seen["later"]:
            ready += 1
            assert question is not None, (item, seen)
            # The program has read the same: the text, the formula, its letters.
            assert question.prompt == item["prompt"].strip(), item
            if item["kind"] not in LISTS:
                assert question.answer == seen["texts"][0], item
        elif seen["state"] == "open":
            # The page asks for a change, and the program refuses the exercise without it.
            assert question is None, (item, seen["problems"])
            assert seen["problems"], item
    assert 200 < ready < 700


def test_the_exercises_of_the_guide_are_ready() -> None:
    items = [
        {
            "subject": question.subject,
            "prompt": question.prompt,
            "kind": question.kind,
            "answer": question.answer,
            "letters": ", ".join(question.variables),
            "names": ", ".join(question.names),
            "integrand": question.integrand or "",
            "forbid": bool(question.forbid),
        }
        for question in _questions(7)
        if question.subject in subjects_of()
    ]
    assert len(items) > 300
    for item, seen in zip(items, ask(*(("look", item) for item in items)), strict=True):
        assert (seen["state"], seen["later"]) == ("ready", []), (item, seen["problems"])
        assert _taken(seen["file"]) is not None, item
        assert not [note for note in seen["notes"] if "not name" in note["text"]], item


# --------------------------------------------------------------------------
# What the page says, and the changes that it offers
# --------------------------------------------------------------------------


ASK = "Find it."
WITH = "choose that."
EXACT = "The guide compares exact values and takes no decimals. Write a fraction, or use sqrt, pi, e or ln."
RIGHT_SIDE = "Type only what stands on the right, without the equals sign."
ALONE = "Type the values alone, without equals signs."
FORMULA = "A formula is drawn when it stands between dollar signs, as in $x^2 + 1$."
UNIT = "Leave out the unit here, and name it in the exercise."
IN_WORDS = "The guide cannot check an answer in words. Ask for a number or a formula."
ENDS = "The guide takes no interval and no inequality. Ask for the values at its ends instead."
FALL = "A stone falls $h(t) = t^3$. Find $h'(t)$."
#: An exercise, the box under which the page says something, how that begins, and the buttons.
SAID: list[tuple[dict[str, Any], str, str, list[str]]] = [
    ({"kind": "number", "answer": "0.5"}, "answer", EXACT, ["Use 1/2"]),
    ({"kind": "number", "answer": "0.333"}, "answer", EXACT, ["Use 1/3"]),
    ({"kind": "number", "answer": "0.866"}, "answer", EXACT, ["Use sqrt(3)/2"]),
    ({"kind": "number", "answer": "x = 5"}, "answer", RIGHT_SIDE, ["Use 5"]),
    (
        {"kind": "number", "answer": "x = 2 or x = -3"},
        "answer",
        RIGHT_SIDE,
        ["Make it a set of values: 2, -3"],
    ),
    (
        {"kind": "number", "answer": "2, 3"},
        "answer",
        "Here are 2 values with commas between them, and one number is asked for.",
        ["Make it a set of values", "Make it values in a fixed order"],
    ),
    (
        {"kind": "number", "answer": "1,000"},
        "answer",
        "Here are 2 values with commas between them",
        ["Use 1000", "Make it a set of values", "Make it values in a fixed order"],
    ),
    (
        {"kind": "number", "answer": "2x+1"},
        "answer",
        "A number holds no letters, and here is x.",
        ["Make it a formula"],
    ),
    ({"kind": "number", "answer": "5 cm"}, "answer", UNIT, ["Use 5"]),
    ({"kind": "number", "answer": "9 m/s^2"}, "answer", UNIT, ["Use 9"]),
    ({"kind": "number", "answer": "€20"}, "answer", UNIT, ["Use 20"]),
    # The Greek pi is no unknown letter.
    ({"kind": "number", "answer": "8π/3 cubic units"}, "answer", UNIT, ["Use 8*pi/3"]),
    (
        {"kind": "number", "answer": "8θ/3"},
        "answer",
        "The guide reads the letters a to z only. Take another letter than θ,",
        [],
    ),
    # One letter may be a unit or belong to a formula.
    (
        {"kind": "number", "answer": "5 m"},
        "answer",
        "A number holds no letters, and here is m.",
        ["Use 5", "Make it a formula"],
    ),
    (
        {"kind": "number", "answer": "30°"},
        "answer",
        "Type the number alone, and say in the exercise that the answer is in degrees.",
        ["Use 30"],
    ),
    (
        {"kind": "number", "answer": "25 percent"},
        "answer",
        "Type the number alone, and say in the exercise that the answer is in percent.",
        ["Use 25"],
    ),
    ({"kind": "set", "answer": "x = 30° or 150°"}, "answer", ALONE, ["Use 30, 150"]),
    ({"kind": "expression", "answer": "3t^2 cm"}, "answer", UNIT, ["Use 3t^2"]),
    (
        {"kind": "expression", "prompt": FALL, "answer": "3t^2 m/s"},
        "answer",
        "The exercise does not name m and s. If it is a unit, leave it out here",
        ["Use 3t^2"],
    ),
    (
        {"kind": "expression", "prompt": FALL, "answer": "3x^2"},
        "answer",
        "The exercise does not name the letter x, so a model may use another one.",
        [],
    ),
    ({"kind": "number", "answer": "3.5*10^3"}, "answer", EXACT, ["Use 3500"]),
    (
        {"kind": "number", "answer": "about 3.14"},
        "answer",
        "Type the exact value alone, without an approximate one.",
        ["Use pi", "Use 157/50"],
    ),
    (
        {"kind": "number", "answer": "2 1/3"},
        "answer",
        "The number 1 stands right after a value",
        ["Use 7/3"],
    ),
    ({"kind": "number", "answer": "no solution"}, "answer", IN_WORDS, []),
    # As a formula, "yes" would be y*e*s.
    ({"kind": "expression", "answer": "yes"}, "answer", IN_WORDS, []),
    ({"kind": "expression", "answer": "the series converges"}, "answer", IN_WORDS, []),
    ({"kind": "set", "answer": "∅"}, "answer", "The guide cannot compare an empty set.", []),
    ({"kind": "number", "answer": "x >= 1"}, "answer", ENDS, []),
    ({"kind": "tuple", "answer": "x <= 1, y >= 2"}, "answer", ENDS, []),
    (
        {"kind": "tuple", "answer": "<4, 1>"},
        "answer",
        "The guide reads a vector with round brackets, as in (2, -1/3).",
        ["Use (4, 1)"],
    ),
    (
        {"kind": "number", "answer": "⟨4, 1⟩"},
        "answer",
        "Here are 2 values with commas between them",
        ["Make it values in a fixed order: (4, 1)"],
    ),
    (
        {"kind": "tuple", "answer": "4i + j"},
        "answer",
        "Write a vector by its values with commas between them",
        [],
    ),
    (
        {"kind": "expression", "answer": "4i + j"},
        "answer",
        "i and j are read as letters. If the answer is a vector,",
        [],
    ),
    (
        {"kind": "expression", "answer": "2 + 3i"},
        "answer",
        "i is read as a letter. If it is the imaginary unit, ask for the answer in the form a + bi.",
        [],
    ),
    ({"kind": "set", "answer": "x = 2 or x = -3"}, "answer", ALONE, ["Use 2, -3"]),
    ({"kind": "set", "answer": "x = \\pm\\sqrt{2}"}, "answer", ALONE, ["Use -sqrt(2), sqrt(2)"]),
    (
        {"kind": "set", "answer": "(-1 ± √5)/2"},
        "answer",
        "± stands for two values. Type both, with a comma between them.",
        ["Use (-1 - sqrt(5))/2, (-1 + sqrt(5))/2"],
    ),
    (
        {"kind": "set", "answer": "sqrt(8), 2sqrt(2)"},
        "answer",
        "sqrt(8) and 2*sqrt(2) are the same value. A set lists every value once.",
        [],
    ),
    ({"kind": "tuple", "answer": "x = 2, y = 1"}, "answer", ALONE, ["Use (2, 1)"]),
    ({"kind": "expression", "answer": "y = 4x - 4"}, "answer", RIGHT_SIDE, ["Use 4x - 4"]),
    (
        {"kind": "expression", "answer": "1/2x"},
        "answer",
        f"This is read as 1/2*x. If you mean 1/(2*x), {WITH}",
        ["Use 1/(2*x)"],
    ),
    (
        {"kind": "expression", "answer": "log x"},
        "answer",
        "log is read as the natural logarithm ln. For the logarithm to base 10 write log10.",
        ["Use log10(x)"],
    ),
    (
        {"kind": "expression", "answer": "sin^-1(x)"},
        "answer",
        "sin^-1 can mean two things. Write arcsin for the inverse function, or 1/sin(…)",
        ["Use arcsin(x)"],
    ),
    (
        {"kind": "expression", "answer": "x2 + 1"},
        "answer",
        "The number 2 stands right after",
        ["Use x^2 + 1"],
    ),
    (
        {"kind": "expression", "answer": "\\theta + 1"},
        "answer",
        "“theta” would be read as a product",
        [],
    ),
    (
        {"kind": "expression", "answer": "(n+1)!"},
        "answer",
        "The guide compares formulas at numbers that are not whole, where a factorial",
        [],
    ),
    (
        {"kind": "expression", "answer": "ln(x - 5)"},
        "answer",
        "This formula has no real value between -3 and 3, where the guide compares answers.",
        [],
    ),
    (
        {"kind": "antiderivative", "integrand": "2x", "answer": "x^2 + C"},
        "answer",
        "Leave out the constant of integration.",
        ["Use x^2"],
    ),
    (
        {"kind": "antiderivative", "integrand": "2x", "answer": "x^3"},
        "answer",
        "This is not an antiderivative of the function. At x = 2 its derivative is 12, and the function is 4.",
        [],
    ),
    # The other reading is the antiderivative, so it is offered.
    (
        {"kind": "antiderivative", "integrand": "-1/(2x^2)", "answer": "1/2x"},
        "answer",
        f"This is read as 1/2*x. If you mean 1/(2*x), {WITH}",
        ["Use 1/(2*x)"],
    ),
    (
        {"kind": "antiderivative", "integrand": "\\int 2x dx", "answer": "x^2"},
        "integrand",
        "Type the function alone, without the integral sign and without dx.",
        ["Use 2x"],
    ),
    (
        {"kind": "number", "answer": "25", "prompt": "It costs $20 and the tax is $5."},
        "prompt",
        "A dollar sign belongs to no formula, at “$20 and the tax is $5”.",
        ["Write each price as \\$20"],
    ),
    (
        {"kind": "number", "answer": "12", "prompt": "Tickets cost $ 5 and $ 7. Add them."},
        "prompt",
        "A dollar sign belongs to no formula, at “$ 5 and $”.",
        ["Write each price as \\$20"],
    ),
    (
        {"kind": "number", "answer": "5", "prompt": "Compute $ \\frac{1}{2} $ of $ 10 $."},
        "prompt",
        "A dollar sign belongs to no formula, at “$ \\frac{1}{2} $”.",
        ["Take out the spaces inside the dollar signs"],
    ),
    (
        {"kind": "number", "answer": "7", "prompt": "Let $ x $ be 3. What is $2x+1 $?"},
        "prompt",
        "A dollar sign belongs to no formula, at “$ x $”.",
        ["Take out the spaces inside the dollar signs"],
    ),
    (
        {"kind": "number", "answer": "10", "prompt": "Find x^2 + 3x at x = 2."},
        "prompt",
        FORMULA,
        ["Put the formulas between dollar signs"],
    ),
]


def _whole(item: dict[str, Any]) -> dict[str, Any]:
    return {"subject": "algebra", "prompt": ASK, **item}


def test_what_the_page_says_of_a_common_slip() -> None:
    answers = ask(*(("look", _whole(item)) for item, *_ in SAID))
    for (item, field, words, labels), seen in zip(SAID, answers, strict=True):
        said = [
            (one, after)
            for one, after in zip([*seen["problems"], *seen["notes"]], seen["after"], strict=True)
            if one["field"] == field and one["text"].startswith(words)
        ]
        assert len(said) == 1, (item, seen["problems"], seen["notes"])
        [(one, after)] = said
        assert [fix["label"] for fix in one["fixes"]] == labels, item
        # With a click on a button, what the page said there is settled.
        for problems, notes in after:
            assert [field, one["text"]] not in [*problems, *notes], item


def test_the_page_names_a_letter_that_the_exercise_does_not() -> None:
    """A model cannot know that a teacher calls the radius r."""
    named = [
        ("Find dy/dx for y = sin(2x).", "2 cos(2x)"),
        ("Differentiate y = kx^2 + mx.", "2kx + m"),
        ("Compute $\\frac{d}{dt} \\sin t$.", "cos(t)"),
        ("A circle has the radius r. What is its area?", "pi r^2"),
        ("Let $f(x, y) = x^2 y$. Find $f_x$.", "2xy"),
    ]
    missing = [
        (
            "What is the area of a circle?",
            "pi r^2",
            "the letter r, so a model may use another one.",
        ),
        ("Is it so? Go on, as in $\\sin 1$.", "s^2 + n", "the letters s and n, so a model may use"),
        ("Find the slope of $y = m x$.", "m + b", "the letter b, so"),
    ]
    items = [{"subject": "algebra", "kind": "expression"} for _ in (*named, *missing)]
    for item, (prompt, answer, *_) in zip(items, [*named, *missing], strict=True):
        item |= {"prompt": prompt, "answer": answer}
    said = [
        [note["text"] for note in seen["notes"] if "does not name" in note["text"]]
        for seen in ask(*(("look", item) for item in items))
    ]
    assert said[: len(named)] == [[]] * len(named)
    for (_, _, words), found in zip(missing, said[len(named) :], strict=True):
        [text] = found
        assert text.startswith(f"The exercise does not name {words}"), text


def test_a_button_settles_what_it_stands_beside() -> None:
    """With what a button writes, nothing new has to be done in any box, but for one case: the
    students' answer has the kind of the right one, and may have to change with it."""
    rng = random.Random(5)
    items = [_exercise(rng) for _ in range(700)]
    pressed = 0
    for item, seen in zip(items, ask(*(("look", item) for item in items)), strict=True):
        fields = {one["field"] for one in seen["problems"]}
        said = [*seen["problems"], *seen["notes"]]
        for one, after in zip(said, seen["after"], strict=True):
            for fix, (problems, notes) in zip(one["fixes"], after, strict=True):
                pressed += 1
                left = {field for field, _ in problems}
                assert [one["field"], one["text"]] not in [*problems, *notes], (item, one, fix)
                assert one["field"] not in left, (item, one, fix)
                new = {"student"} if "kind" in fix["changes"] else set()
                assert left <= fields | new, (item, one, fix, problems)
    assert pressed > 150


def test_a_missing_part_is_named_once_and_nothing_else_is_said_of_it() -> None:
    empty = {"kind": "antiderivative"}
    [new, begun] = ask(("look", empty), ("look", {**empty, "prompt": ASK}))
    assert (new["state"], new["problems"], new["notes"]) == ("new", [], [])
    assert begun["state"] == "open"
    assert [(one["field"], one["fixes"]) for one in begun["problems"]] == [
        ("subject", []),
        ("integrand", []),
        ("answer", []),
    ]


def test_every_box_is_looked_at_even_when_another_needs_a_change() -> None:
    """A teacher sees at once what to change, not one thing after the other."""
    item = {
        "subject": "",
        "kind": "number",
        "prompt": "It costs $5. What is the sum?",
        "answer": "1/2",
        "student": "2/4",
    }
    [seen] = ask(("look", item))
    assert [(one["field"], one["text"][:27]) for one in seen["problems"]] == [
        ("subject", "Choose the subject."),
        ("prompt", "A dollar sign belongs to no"),
        ("student", "This is a right answer. Typ"),
    ]


# --------------------------------------------------------------------------
# The question file
# --------------------------------------------------------------------------


ITEMS = [
    {
        "subject": "differential_calc",
        "kind": "expression",
        "prompt": "Let $f(x) = x^2 \\sin x$.\nFind $f'(x)$.",
        "answer": "2x sin(x) + x^2 cos(x)",
        "student": "2x cos(x)",
    },
    {
        "subject": "integral_calc",
        "kind": "antiderivative",
        "prompt": "Find an antiderivative of $\\frac{1}{x}$: it's called a 'primitive' too",
        "integrand": "1/x",
        "answer": "ln|x|",
    },
    {
        "subject": "algebra",
        "kind": "tuple",
        "prompt": 'Solve $x + 3y = 1$, $x - 3y = 3$ for a price of \\$20. Say "x" first, then y\'',
        "answer": "(2, -1/3)",
        "names": "x, y",
    },
    {
        "subject": "algebra",
        "kind": "set",
        "prompt": "Solve ''' $x^2 = 2$ \\",
        "answer": "-sqrt(2), sqrt(2)",
    },
    {
        "subject": "algebra",
        "kind": "number",
        "prompt": "What is $\\sin(\\pi/3)$?",
        "answer": "sqrt(3)/2",
        "student": "1/2",
        "forbid": True,
    },
]
#: Exercises that are not finished: each stays in the file, with what is missing.
UNDONE = [
    {"subject": "algebra", "kind": "number", "prompt": "Compute $1/8$.", "answer": "0.125"},
    {"subject": "", "kind": "set", "prompt": "Half done", "answer": ""},
]


def _typed(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return exercises with every box, the empty ones too."""
    boxes = dict.fromkeys(
        ("subject", "prompt", "answer", "integrand", "letters", "names", "student"), ""
    )
    return [{**boxes, "forbid": False, **item} for item in items]


def test_the_file_holds_what_was_typed() -> None:
    [file] = ask(("write", ["Übung 1: Größe & Maß", ITEMS, []]))
    read = parse_question_file(file)
    assert (read.name, file.splitlines()[0]) == ("ubung-1-grosse-mass", "# Übung 1: Größe & Maß")
    for item, question in zip(ITEMS, read.questions, strict=True):
        assert (question.subject, question.kind) == (item["subject"], item["kind"])
        assert question.prompt == item["prompt"]
        assert bool(question.student_answer) == ("student" in item)
        assert question.names == tuple(filter(None, item.get("names", "").split(", ")))
        assert question.forbid == (("sin",) if item.get("forbid") else ())
    assert [question.variables for question in read.questions] == [("x",), ("x",), (), (), ()]
    # The same file, opened again, gives the same exercises, and they give the same file.
    [opened] = ask(("open", [file, subjects_of()]))
    letters = [
        {"letters": "x"} if item["kind"] in ("expression", "antiderivative") else {}
        for item in ITEMS
    ]
    assert (opened["title"], opened["left"]) == ("Übung 1: Größe & Maß", [])
    found = [{**item, **known} for item, known in zip(_typed(ITEMS), letters, strict=True)]
    assert [
        {**one, "letters": known.get("letters", one["letters"])}
        for one, known in zip(opened["items"], letters, strict=True)
    ] == found
    assert ask(("write", [opened["title"], opened["items"], []])) == [file]


def test_an_exercise_that_is_not_finished_is_kept_with_what_is_missing() -> None:
    [file] = ask(("write", ["", [ITEMS[0], *UNDONE], []]))
    raw = tomllib.loads(file)
    assert [entry["prompt"] for entry in raw["question"]] == [
        item["prompt"] for item in (ITEMS[0], *UNDONE)
    ]
    assert [line for line in file.splitlines() if line.startswith("#")] == [
        f"# Not ready: {EXACT}",
        "# Not ready: Choose the subject.",
    ]
    # The program refuses each of them: nothing half done is ever asked.
    with pytest.raises(QuestionFileError) as caught:
        parse_question_file(file)
    assert [problem[:11] for problem in caught.value.problems] == ["question 2:", "question 3:"]
    [opened] = ask(("open", [file, subjects_of()]))
    assert [(item["prompt"], item["answer"], item["subject"]) for item in opened["items"][1:]] == [
        (item["prompt"], item["answer"], item["subject"]) for item in UNDONE
    ]


def test_the_example_of_the_page_is_read_and_written_again_with_the_same_meaning() -> None:
    [opened] = ask(("open", [COURSE_FILE, subjects_of()]))
    [file] = ask(("write", ["", opened["items"], []]))
    before, after = parse_question_file(COURSE_FILE).questions, parse_question_file(file).questions
    for old, new in zip(before, after, strict=True):
        for part in (
            "subject",
            "kind",
            "prompt",
            "answer",
            "variables",
            "student_answer",
            "forbid",
        ):
            assert getattr(old, part) == getattr(new, part), part


BITS = """
Let $f(x) = x^2$.|Find $f'(x)$.| |\\frac{1}{2}|\\theta|\\times|\\beta|\\\\|"|'|''|é|–|\\$20|#|=|[x]|1/2|]]|😀|{|}
""".strip().split("|")


def _text_in_toml(rng: random.Random, value: str) -> str:
    """Write a text as TOML in one of the ways that hold it."""
    doubled = value.replace("\\", "\\\\").replace('"', '\\"')
    several = '"""' + rng.choice(["", "\n"]) + doubled + '"""'
    ways = ['"' + doubled.replace("\n", "\\n") + '"', several]
    if "'" not in value and "\n" not in value:
        ways.append(f"'{value}'")
    if "'''" not in value and not value.endswith("'"):
        ways.append(f"'''{value}'''")
    return rng.choice(ways)


def _file_in_toml(rng: random.Random) -> str:
    """Write a question file by hand, as somebody else may write one."""

    def text(lines: bool) -> str:
        found = "".join(rng.choice(BITS) for _ in range(rng.randint(1, 5))).strip() or "x"
        return found + rng.choice(["", "\nand more"]) if lines else found

    def key(name: str) -> str:
        return rng.choice([name, name, f'"{name}"', f"'{name}'"]) + rng.choice([" = ", "="])

    out = [rng.choice(["# Calculus 1", ""]), key("name") + _text_in_toml(rng, "calculus-1")]
    out.append(key("subject") + _text_in_toml(rng, "algebra") + rng.choice(["", "  # a remark"]))
    for _ in range(rng.randint(1, 3)):
        entry = [
            key("prompt") + _text_in_toml(rng, text(True)),
            key("kind") + _text_in_toml(rng, rng.choice(FILE_KINDS)),
            key("answer") + _text_in_toml(rng, text(False)),
        ]
        if rng.random() < 0.5:
            entry.append(
                key("variables") + rng.choice(['["x"]', "[ 'x', \"y\", ]", "['x',\n  'y'] # two"])
            )
        if rng.random() < 0.3:
            entry.append(key("student_answer") + _text_in_toml(rng, text(False)))
        rng.shuffle(entry)
        out += ["", rng.choice(["[[question]]", "[[ question ]]"]), *entry]
    whole = "\n".join(out) + "\n"
    return whole.replace("\n", "\r\n") if rng.random() < 0.15 else whole


def test_a_file_written_by_hand_is_opened_as_the_program_reads_it() -> None:
    rng = random.Random(3)
    files = [_file_in_toml(rng) for _ in range(400)]
    for file, opened in zip(files, ask(*(("open", [file, None]) for file in files)), strict=True):
        raw = tomllib.loads(file)
        assert isinstance(opened, dict), (file, opened)
        for entry, item in zip(raw["question"], opened["items"], strict=True):
            assert item["prompt"] == entry["prompt"].strip(), file
            assert item["kind"] == entry["kind"] and item["subject"] == raw["subject"], file
            assert item["answer"].split() == entry["answer"].split(), file
            assert item["student"].split() == entry.get("student_answer", "").split(), file


@pytest.mark.parametrize(
    ("file", "line"),
    [
        ('name = "a-b"\n[[question]]\nprompt = "one\nanswer = "2"\n', 3),
        ("name = 'a-b'\n[[question]]\nprompt = '''one\nanswer = 2\n", 3),
        ('name = "a-b"\n[[question]]\nprompt "one"\n', 3),
        ('name = "a-b"\nname = "c-d"\n', 2),
        ('name = "a-b"\n[question]\nprompt = "one"\n', 2),
        ("Dear guide, here are my exercises:\n1. Compute 2 + 2.\n", 1),
    ],
)
def test_a_broken_file_is_refused_with_its_line(file: str, line: int) -> None:
    [found] = ask(("open", [file, None]))
    assert found[0] == "bad" and found[2] == line, found
    with pytest.raises(QuestionFileError):
        parse_question_file(file)


def test_what_the_guide_does_not_know_is_left_out_and_named() -> None:
    file = (
        'name = "mine"\nsubject = "geometry"\nauthor = "A. Person"\n'
        '[[question]]\nprompt = "Q"\nkind = "matrix"\nanswer = "2"\npoints = 3\n'
        '[[question]]\nprompt = "R"\nkind = "number"\nanswer = "2"\nsubject = "algebra"\n'
    )
    with pytest.raises(QuestionFileError):
        parse_question_file(file)
    [opened] = ask(("open", [file, subjects_of()]))
    assert sorted(opened["left"]) == ["author", "kind matrix", "points", "subject geometry"]
    # The exercise then lacks its subject, and the page asks for it.
    assert [(item["subject"], item["kind"]) for item in opened["items"]] == [
        ("", "number"),
        ("algebra", "number"),
    ]


# --------------------------------------------------------------------------
# Names, prices and limits
# --------------------------------------------------------------------------


def test_the_name_of_the_file_is_one_that_the_program_takes() -> None:
    taken = packaged_editions()
    titles = [
        "",
        "x",
        "Calculus 1, week 3",
        "Übung für Anfänger",
        "Ça va?",
        "数学",
        "--",
        "a" * 90,
        *taken,
    ]
    titles += ["Readers 2026", "course-0001", "Course 3", "It's l’Hôpital", "a-" * 40, "😀 π"]
    names = ask(*(("slug", [title, taken]) for title in titles))
    for title, name in zip(titles, names, strict=True):
        file = f"name = '{name}'\nsubject = 'algebra'\n[[question]]\nprompt = 'Q'\nkind = 'number'\nanswer = '2'\n"
        assert parse_question_file(file).name == name, title
    assert dict(zip(titles, names, strict=True))["It's l’Hôpital"] == "its-lhopital"


#: Texts as people type them, and the same with their formulas between dollar signs.
DOLLARS = {
    "Find f'(x) for f(x) = x^2.": "Find $f'(x)$ for $f(x) = x^2$.",
    "Solve x^2 + 3x = 10 for x.": "Solve $x^2 + 3x = 10$ for x.",
    "Compute sin(pi/3) + 2.": "Compute $\\sin(\\pi/3) + 2$.",
    "What is 2^10?": "What is $2^{10}$?",
    "x^2 = 9": "$x^2 = 9$",
    "What is sqrt(3)?": "What is $\\sqrt{3}$?",
    "Compute $x^2$ at x = 2.": "Compute $x^2$ at $x = 2$.",
    "Solve 2sin(x) = 1 for 0 <= x <= 2pi.": "Solve $2\\sin(x) = 1$ for $0 \\le x \\le 2\\pi$.",
    "Differentiate y = xsinx + 2cosx.": "Differentiate $y = x \\sin x + 2\\cos x$.",
    "Differentiate y = x sin(x).": "Differentiate $y = x \\sin(x)$.",
    "Which k makes kx - 3 = 7 true?": "Which k makes $kx - 3 = 7$ true?",
    "Solve |2x - 3| = 5 and e^(2x) = 5.": "Solve $|2x - 3| = 5$ and $e^{2x} = 5$.",
    "Let a_1 = 2 and a_(n+1) = 3a_n.": "Let $a_1 = 2$ and $a_{n+1} = 3a_n$.",
    "Find log_2(8) and log10(100).": "Find $\\log_2(8)$ and $\\log_{10}(100)$.",
    "Find (f(x+h) - f(x))/h.": "Find $(f(x+h) - f(x))/h$.",
    "Solve y'' + y = 0 with y(0) = 3.": "Solve $y'' + y = 0$ with $y(0) = 3$.",
    "If AB^2 + BC^2 = AC^2, find AC.": "If $AB^2 + BC^2 = AC^2$, find AC.",
    # The signs that a word processor writes.
    "Factor x² − 5x + 6.": "Factor $x^2 - 5x + 6$.",
    "Find √3·√(x+1) + √π for x ≤ 2.": "Find $\\sqrt{3} \\cdot \\sqrt{x+1} + \\sqrt{\\pi}$ for $x \\le 2$.",
    # The words of the sentence stay outside, also where they look like a function or a unit.
    "Add part(s) 1 and 2 of a(n) item, x^2.": "Add part(s) 1 and 2 of a(n) item, $x^2$.",
    "It is 12 cm^2 and/or x = 3.": "It is 12 cm^2 and/or $x = 3$.",
    "Is it so?": "Is it so?",
    "The cost = 5 and the y-intercept = 3.": "The cost = 5 and the y-intercept = 3.",
}
#: Texts with a formula that the button would cut in two.  They get no button.
CUT = [
    "Find lim x->0 sin(x)/x.",
    "Evaluate ∫ x² dx.",
    "Let u = <1, 2> and v = <3, x^2>.",
    "Add 1/n^2 for n = 1..9.",
    "Find the max = x^2 of it.",
]


def test_the_button_puts_the_formulas_between_dollar_signs() -> None:
    assert ask(*(("dollars", typed) for typed in DOLLARS)) == list(DOLLARS.values())
    for written in DOLLARS.values():
        assert (stray_dollar(written), shown_as_written(written)) == ("", [])
        assert ("<math>" in text_with_math(written)) == ("$" in written)
    texts = [*DOLLARS, *CUT]
    looks = ask(
        *(("look", _whole({"kind": "number", "answer": "1", "prompt": text})) for text in texts)
    )
    for text, look in zip(texts, looks, strict=True):
        fixes = [fix["changes"]["prompt"] for note in look["notes"] for fix in note["fixes"]]
        written = DOLLARS.get(text, text)
        assert fixes == ([written] if written != text else [])


def test_the_button_changes_no_letter_and_no_number() -> None:
    """Whatever stands in a text, the button adds signs and names only what is there."""
    rng = random.Random(13)
    pieces = [*"xy2aI(){}^_|'!=<>-+*/ ", "10", "sin", "log", "sqrt(", "pi", "((", "))", "**", "<="]
    pieces += [*"√²³π≤·°", ". ", ", ", "the", "cost", "xsinx", "f(x)", "f'(x)", "a(n)", " = "]
    texts = []
    for _ in range(3000):
        some = rng.sample(pieces, rng.randint(2, 9))
        texts.append("".join(rng.choices(some, k=rng.randint(2, 20))))

    def read(text: str) -> str:
        """Return the letters and numbers of a text, without the names that stand for a sign."""
        plain = unicodedata.normalize("NFKC", text)
        plain = re.sub(r"\\(?:cdot|times|le|ge|ne)(?![A-Za-z])|sqrt|pi", "", plain)
        return re.sub(r"[^A-Za-z0-9]", "", plain).lower()

    written = ask(*(("dollars", text) for text in texts))
    changed = [(old, new) for old, new in zip(texts, written, strict=True) if old != new]
    assert len(changed) > 500
    for old, new in changed:
        assert read(old) == read(new), (old, new)


def test_the_limits_are_those_of_the_program() -> None:
    def number(name: str) -> int:
        [found] = re.findall(rf"^  var {name} = (\d+);$", PREPARE_SCRIPT, re.MULTILINE)
        return int(found)

    assert number("MAX_PROMPT") == MAX_PROMPT
    assert number("MAX_VALUES") == MAX_VALUES
    assert number("MAX_LETTERS") == question_file._MAX_VARIABLES
    assert number("MAX_ITEMS") == MAX_EXERCISES
    kinds, constants = (
        re.findall(rf"^  var {name} = \[(.*)\];$", PREPARE_SCRIPT, re.MULTILINE)
        for name in ("KINDS", "CONSTANTS")
    )
    assert set(re.findall(r'"(\w+)"', *kinds)) == set(FILE_KINDS)
    assert set(re.findall(r'"(\w+)"', *constants)) == set(CONSTANTS)
    # At each limit the page and the program say the same, on both sides of it.
    row = ", ".join(str(number) for number in range(MAX_VALUES))
    long = "x" * (MAX_PROMPT - 1)
    items = [
        {"subject": "algebra", "kind": "set", "prompt": prompt, "answer": answer}
        for prompt, answer in product((long + "x", long + "xx"), (row, f"{row}, 99"))
    ]
    for item, seen in zip(items, ask(*(("look", item) for item in items)), strict=True):
        assert (seen["state"] == "ready") == (_taken(seen["file"]) is not None)
        assert (seen["state"] == "ready") == (item is items[0])
