"""A question file: questions and answers written by a person, made into an edition."""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import pytest
from inspect_ai import eval as run_eval
from inspect_ai.model import get_model

from mostlyright import mostlyright
from mostlyright.answers.expr import evaluate, values_equal
from mostlyright.answers.parse import normalize, parse_expression
from mostlyright.cli import main
from mostlyright.edition import (
    QUESTION_FILE_GENERATOR,
    digest,
    load_edition,
    made_from_question_file,
    write_edition,
)
from mostlyright.mathml import latex_to_mathml, text_with_math
from mostlyright.page import render_waiting_page
from mostlyright.question_file import (
    TEMPLATE,
    QuestionFileError,
    latex_text,
    parse_question_file,
    plain_text,
    read_question_file,
    recheck,
)
from mostlyright.report import rules_record
from mostlyright.simulate import PROFILES, planned_counts, responder
from mostlyright.tasks import render_prompt

from .test_courses import COURSE
from .test_readers import FIRST as BATCH

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "question-file.toml"
HEAD = 'name = "my-set"\nsubject = "algebra"\n'


def _file(*questions: str) -> str:
    return HEAD + "".join(f"[[question]]\n{question}\n" for question in questions)


def _problems(*questions: str) -> tuple[str, ...]:
    with pytest.raises(QuestionFileError) as caught:
        parse_question_file(_file(*questions))
    return caught.value.problems


def test_the_example_file_becomes_an_edition() -> None:
    edition = read_question_file(EXAMPLE)
    assert edition.name == "example-questions"
    assert edition.generator_version == QUESTION_FILE_GENERATOR
    assert made_from_question_file(edition.generator_version)
    assert not made_from_question_file(load_edition("demo").generator_version)
    assert [question.answer for question in edition.questions] == [
        "sqrt(3)/2",
        "3*x^2*sin(x) + x^3*cos(x)",
        "4*x - 4",
        "x^3 + ln(x)",
        "(2, 1)",
        "2, 3",
        "3",
        "3*x^2*y^2 + x*e^(x*y)",
    ]
    first = edition.questions[0]
    assert first.id == "example-questions/precalculus_review/question_file/001"
    assert (first.template, first.level, first.forbid) == (TEMPLATE, 0, ("sin",))
    assert first.answer_latex == r"\frac{\sqrt{3}}{2}"
    assert first.verified == "answer from the question file; not computed a second time"
    integral = edition.questions[3]
    assert integral.integrand == "3*x^2 + 1/x"
    assert "compared with the integrand at 8 points by SymPy" in integral.verified
    assert recheck(edition) == []


def test_an_import_gives_the_same_edition_every_time(tmp_path: Path) -> None:
    first = read_question_file(EXAMPLE)
    assert read_question_file(EXAMPLE).sha256 == first.sha256
    path = tmp_path / "mine.jsonl"
    write_edition(first, path)
    assert load_edition(str(path)) == first


def test_every_text_that_is_taken_can_be_read_again(tmp_path: Path) -> None:
    """An edition has a line for each question: no text may hold a sign at which a line ends."""
    path = tmp_path / "mine.jsonl"
    codes = {*range(0x100), 0x200B, 0x2028, 0x2029, 0x202E, 0x3000, 0xFEFF}
    refused = set()
    for code in sorted(codes - {ord("$")}):
        text = _file(f'prompt = "Find \\u{code:04x} it."\nkind = "number"\nanswer = "1"')
        try:
            edition = parse_question_file(text)
        except QuestionFileError as error:
            assert error.problems == (
                f"question 1: the prompt holds a control character (U+{code:04X})",
            )
            refused.add(code)
            continue
        write_edition(edition, path)
        assert load_edition(str(path)) == edition, f"U+{code:04X}"
    assert refused == {*range(9), *range(0x0B, 0x20), *range(0x7F, 0xA0), 0x2028, 0x2029}


@pytest.mark.parametrize(
    ("kind", "written", "stored"),
    [
        ("number", r"\frac{3}{4}", "3/4"),
        ("number", "\u221a2/2", "sqrt(2)/2"),
        ("number", "\u22123/4", "-3/4"),
        ("number", "log_2(8)", "ln(8)/ln(2)"),
        ("number", "cbrt(-8)", "cbrt(-8)"),
        ("number", "5!", "5!"),
        ("number", "2^200", "2^200"),
        ("number", 7, "7"),
        ("set", "3, -1", "-1, 3"),
        ("set", ["sqrt(2)", "-sqrt(2)"], "-sqrt(2), sqrt(2)"),
        ("tuple", "(2, -1)", "(2, -1)"),
        ("tuple", [5, "1/2"], "(5, 1/2)"),
    ],
)
def test_an_answer_is_stored_as_it_was_read(kind: str, written: object, stored: str) -> None:
    edition = parse_question_file(
        _file(f'prompt = "Q"\nkind = "{kind}"\nanswer = {json.dumps(written)}')
    )
    assert edition.questions[0].answer == stored


@pytest.mark.parametrize(
    ("written", "stored", "shown"),
    [
        ("3x\u00b2 + 2x", "3*x^2 + 2*x", "3 x^{2} + 2 x"),
        (r"\frac{x^3}{3}", "x^3/3", r"\frac{x^{3}}{3}"),
        ("1/2x", "1/2*x", r"\frac{1}{2} x"),
        ("(1 - 1)*x + x", "(1 - 1)*x + x", r"\left(1 - 1\right) x + x"),
        ("-(x + 1)/3", "-(x + 1)/3", r"- \frac{x + 1}{3}"),
        ("x^(-2/3)", "x^(-2/3)", r"x^{- \frac{2}{3}}"),
        ("-x*y", "-x*y", "- x y"),
        ("e^(x y)", "e^(x*y)", "e^{x y}"),
        ("asinh(x)", "asinh(x)", r"\operatorname{arcsinh}{\left(x \right)}"),
    ],
)
def test_an_expression_is_stored_as_it_was_read(written: str, stored: str, shown: str) -> None:
    question = parse_question_file(
        _file(
            f'prompt = "Q"\nkind = "expression"\nvariables = ["x", "y"]\n'
            f"answer = {json.dumps(written)}"
        )
    ).questions[0]
    assert (question.answer, question.answer_latex) == (stored, shown)


#: Common answers, and the LaTeX that the page of the question draws.
COMMON = {
    "1/2": r"\frac{1}{2}",
    "-7/3": r"- \frac{7}{3}",
    "1/e": r"\frac{1}{e}",
    "1/sqrt(2)": r"\frac{1}{\sqrt{2}}",
    "-1/sqrt(2)": r"- \frac{1}{\sqrt{2}}",
    "2/sqrt(3)": r"\frac{2}{\sqrt{3}}",
    "3/(2*sqrt(2))": r"\frac{3}{2 \sqrt{2}}",
    "sqrt(3)/2": r"\frac{\sqrt{3}}{2}",
    "-sqrt(3)/2": r"- \frac{\sqrt{3}}{2}",
    "-5sqrt(3)/2": r"- \frac{5 \sqrt{3}}{2}",
    "(1 - sqrt(5))/2": r"\frac{1 - \sqrt{5}}{2}",
    "-(1 + sqrt(5))/2": r"- \frac{1 + \sqrt{5}}{2}",
    "sqrt(2) - 1": r"\sqrt{2} - 1",
    "2*pi/3": r"\frac{2 \pi}{3}",
    "-pi/4": r"- \frac{\pi}{4}",
    "-3pi/4": r"- \frac{3 \pi}{4}",
    "pi/4 - 1/2": r"\frac{\pi}{4} - \frac{1}{2}",
    "1 + 1/e": r"1 + \frac{1}{e}",
    "(e^2 - 1)/2": r"\frac{e^{2} - 1}{2}",
    "e^12 - 1": "e^{12} - 1",
    "-ln(2)/2": r"- \frac{\ln{\left(2 \right)}}{2}",
    "1/ln(2)": r"\frac{1}{\ln{\left(2 \right)}}",
    "log2(8)": r"\log_{2}{\left(8 \right)}",
    "log_3(5)": r"\log_{3}{\left(5 \right)}",
    "cbrt(2)": r"\sqrt[3]{2}",
    "root(2, 5)": r"\sqrt[5]{2}",
    "5!": "5!",
    "1/x": r"\frac{1}{x}",
    "-1/x": r"- \frac{1}{x}",
    "1/x^2": r"\frac{1}{x^{2}}",
    "-1/(x + 1)": r"- \frac{1}{x + 1}",
    "1/x - 1/x^2": r"\frac{1}{x} - \frac{1}{x^{2}}",
    "2*(1/x)": r"2 \cdot \frac{1}{x}",
    "x*2": r"x \cdot 2",
    "2(3x)": r"2 \left(3 x\right)",
    "-2x": "- 2 x",
    "-x/3": r"- \frac{x}{3}",
    "-x^2/2": r"- \frac{x^{2}}{2}",
    "-(x + 1)": r"- \left(x + 1\right)",
    "-(x + 1)/(x - 1)": r"- \frac{x + 1}{x - 1}",
    "x - (1 - x)": r"x - \left(1 - x\right)",
    "x^2 + 3x + 2": "x^{2} + 3 x + 2",
    "1 - x + x^2": "1 - x + x^{2}",
    "x^3/3 + x^2 + 2x": r"\frac{x^{3}}{3} + x^{2} + 2 x",
    "x e^x - e^x + 1": "x e^{x} - e^{x} + 1",
    "-e^(-x)*(x + 1)": r"- e^{- x} \left(x + 1\right)",
    "e^(-x^2/2)": r"e^{- \frac{x^{2}}{2}}",
    "-1/2*x^(-3/2)": r"- \frac{1}{2} x^{- \frac{3}{2}}",
    "1/(2*sqrt(x))": r"\frac{1}{2 \sqrt{x}}",
    "-sin(x)^2/2": r"- \frac{\sin^{2}{\left(x \right)}}{2}",
    "-csc(x)cot(x)": r"- \csc{\left(x \right)} \cot{\left(x \right)}",
    "arcsin(x)": r"\arcsin{\left(x \right)}",
    "arccos(x)": r"\arccos{\left(x \right)}",
    "arctan(x)^2": r"\arctan^{2}{\left(x \right)}",
    "exp(x)^2": r"\left(e^{x}\right)^{2}",
    "-|x|/x": r"- \frac{\left|{x}\right|}{x}",
    # The minus of an alternating series is a base, not a factor.
    "(-1)^n": r"\left(-1\right)^{n}",
    "(-1)^n/n": r"\frac{\left(-1\right)^{n}}{n}",
    "(-1)^(n + 1)/n^2": r"\frac{\left(-1\right)^{n + 1}}{n^{2}}",
    "(-1)^n x^(2n)": r"\left(-1\right)^{n} x^{2 n}",
    "-(-1)^n": r"- \left(-1\right)^{n}",
}


@pytest.mark.parametrize("written", COMMON)
def test_an_answer_is_drawn_as_it_was_written(written: str) -> None:
    letters = [name for name in "nx" if re.search(rf"(?<![a-z]){name}|{name}(?![a-z])", written)]
    kind = (
        f'kind = "expression"\nvariables = {json.dumps(letters)}' if letters else 'kind = "number"'
    )
    [question] = parse_question_file(
        _file(f'prompt = "Q"\n{kind}\nanswer = {json.dumps(written)}')
    ).questions
    assert question.answer_latex == COMMON[written]
    # A minus one as a factor, or a 1 before a fraction, reads as another number.
    assert not re.search(r"\\left\(-1\\right\)(?!\^)|(?<!\d)1 \\frac", question.answer_latex)
    assert latex_to_mathml(question.answer_latex)


def test_an_answer_without_a_latex_form_is_left_in_plain_form() -> None:
    """Drawn as LaTeX, the plain form would show other numbers: x^10 is x to the power 1, then 0."""
    long = " + ".join(f"x^{power}/{power}" for power in range(2, 30))
    edition = parse_question_file(
        _file(f'prompt = "Q"\nkind = "expression"\nvariables = ["x"]\nanswer = "{long}"')
    )
    assert (edition.questions[0].answer, edition.questions[0].answer_latex) == (long, "")
    assert recheck(edition) == []


@pytest.mark.parametrize(
    "text",
    [
        "a - (b - c)",
        "a/(b*c)",
        "(a*b)/c",
        "a*(b/c)",
        "-x^2",
        "(-x)^2",
        "x^y^z",
        "(x^y)^z",
        "2*-y",
        "-x*y",
        "-(x*y)",
        "(n+1)!",
        "-3!",
        "(3!)^2",
        "sin(x)^2",
        "cos(x)^(sin(x))",
        "x/2/3",
        "x*y/z*w",
        "-x/y",
        "-(x/y)",
        "-(-x)",
        "a + -b",
        "x^-1",
        "root(8, 3)",
        "log10(x)",
        "|x - 1|",
        "e^(2x)",
    ],
)
def test_a_stored_answer_reads_back_as_the_same_expression(text: str) -> None:
    variables = tuple("abcnwxyz")
    node = parse_expression(normalize(text), variables=variables, strict=True)[0].node
    assert parse_expression(plain_text(node), variables=variables, strict=True)[0].node == node
    # In LaTeX a minus can stand before the whole, so there the value is what stays the same.
    drawn = normalize(f"${latex_text(node)}$")
    again = parse_expression(drawn, variables=variables, strict=True)[0].node
    at = {name: Fraction(place, 11) for place, name in enumerate(variables, start=2)}
    at["n"] = Fraction(4)
    assert values_equal(evaluate(again, at), evaluate(node, at))


ANTIDERIVATIVE = 'prompt = "Q"\nkind = "antiderivative"\nvariables = ["x"]\n'


@pytest.mark.parametrize(
    ("question", "problem"),
    [
        (ANTIDERIVATIVE + 'integrand = "3x^2 + 2"\nanswer = "x^3 + x"', "is not the integrand"),
        (ANTIDERIVATIVE + 'integrand = "2x"\nanswer = "x^2 + C"', "constant of integration"),
        (ANTIDERIVATIVE + 'answer = "x^2"', "needs its integrand"),
        (
            'prompt = "Q"\nkind = "antiderivative"\nvariables = ["x", "y"]\n'
            'integrand = "2x"\nanswer = "x^2"',
            "an antiderivative has one variable",
        ),
        (
            'prompt = "Q"\nkind = "antiderivative"\nvariables = ["C"]\n'
            'integrand = "2C"\nanswer = "C^2"',
            "is read as a constant of integration",
        ),
        ('prompt = "Q"\nkind = "number"\nanswer = "0.25"', "has a decimal"),
        ('prompt = "Q"\nkind = "number"\nanswer = 0.5', "not 0.5"),
        ('prompt = "Q"\nkind = "number"\nanswer = true', "not true or false"),
        ('prompt = "Q"\nkind = "number"\nanswer = ""', "the answer is empty"),
        ('prompt = "Q"\nkind = "number"\nanswer = "' + "1+" * 300 + '1"', "longer than 500"),
        ('prompt = "Q"\nkind = "number"\nanswer = ["1", "2"]', "one value, not a list"),
        ('prompt = "Q"\nkind = "number"\nanswer = "infinity"', "is infinite"),
        ('prompt = "Q"\nkind = "number"\nanswer = "sqrt(-1)"', "no exact real value"),
        ('prompt = "Q"\nkind = "number"\nanswer = "1/0"', "no exact real value"),
        ('prompt = "Q"\nkind = "number"\nanswer = "2 +* 3"', "cannot be read: unexpected '*'"),
        ('prompt = "Q"\nkind = "number"\nanswer = "x = 3"', "write only the value"),
        ('prompt = "Q"\nkind = "number"', "it has no answer"),
        ('prompt = "Q"\nkind = "fraction"\nanswer = "1"', "kind must be one of"),
        ('prompt = "Q"\nkind = "number"\nanwser = "3"', "unknown keys anwser"),
        ('prompt = "Q"\nsubject = "history"\nkind = "number"\nanswer = "1"', "unknown subject"),
        # A question file holds questions of mathematics: an answer with a unit is not one.
        ('prompt = "Q"\nsubject = "physics"\nkind = "number"\nanswer = "1"', "unknown subject"),
        ('prompt = "Q"\nkind = "quantity"\nanswer = "1 m"', "kind must be one of"),
        ('kind = "number"\nanswer = "1"', "it has no prompt"),
        ('prompt = "' + "x" * 5_001 + '"\nkind = "number"\nanswer = "1"', "longer than 5,000"),
        ('prompt = "Q"\nkind = "number"\nvariables = ["x"]\nanswer = "1"', "variables belong"),
        ('prompt = "Q"\nkind = "number"\nintegrand = "x"\nanswer = "1"', "integrand belongs"),
        ('prompt = "Q"\nkind = "set"\nnames = ["x"]\nanswer = "1"', "names belong only"),
        ('prompt = "Q"\nkind = "number"\nforbid = ["log"]\nanswer = "1"', "unknown functions log"),
        (
            'prompt = "Q"\nkind = "number"\nforbid = ["sin"]\nanswer = "sin(pi/6)"',
            "the answer uses sin, which forbid excludes",
        ),
        ('prompt = "Q"\nkind = "expression"\nanswer = "x"', "needs its variables"),
        (
            'prompt = "Q"\nkind = "expression"\nvariables = ["x"]\nanswer = "sqrt(x - 10)"',
            "too few points between -3 and 3",
        ),
        (
            'prompt = "Q"\nkind = "expression"\nvariables = ["x"]\nnames = ["x"]\nanswer = "x"',
            "cannot also be one of its variables",
        ),
        ('prompt = "Q"\nkind = "expression"\nvariables = ["e"]\nanswer = "1"', "cannot be a var"),
        ('prompt = "Q"\nkind = "expression"\nvariables = ["xy"]\nanswer = "1"', "not one letter"),
        ('prompt = "Q"\nkind = "set"\nanswer = ["2", "4/2"]', "gives the value 4/2 twice"),
        (
            'prompt = "Q"\nkind = "set"\nanswer = "' + ", ".join("123456789" * 3) + '"',
            "more than 20",
        ),
        ('prompt = "Q"\nkind = "tuple"\nanswer = ["1"]', "two values or more"),
        (
            'prompt = "Q"\nkind = "tuple"\nnames = ["x", "y", "z"]\nanswer = "(1, 2)"',
            "names has 3 entries for 2 values",
        ),
    ],
)
def test_a_question_that_cannot_be_used_is_refused(question: str, problem: str) -> None:
    problems = _problems(question)
    assert len(problems) == 1
    assert problems[0].startswith("question 1: ")
    assert problem in problems[0]


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ('subject = "algebra"\n[[question]]\nprompt = "Q"', "name must be the name"),
        ('name = "Bad Name"\n[[question]]\nprompt = "Q"', "name must be the name"),
        ('name = "pilot"\n[[question]]\nprompt = "Q"', "belongs to an edition of Mostly Right"),
        ('name = "a"\n[[questions]]\nprompt = "Q"', "(write each question as a [[question]]"),
        ('name = "a"\n', "the file has no questions"),
        ('name = "a"\nsubject = "history"\n[[question]]\nprompt = "Q"', "unknown subject"),
        ('name = "a"\nsubject = "chemistry"\n[[question]]\nprompt = "Q"', "unknown subject"),
        ('name = "a"\nquestion = ["Q"]', "question 1: write each question as a [[question]]"),
        ('name = = "a"', "is not valid TOML"),
    ],
)
def test_a_file_that_cannot_be_used_is_refused(text: str, problem: str) -> None:
    with pytest.raises(QuestionFileError) as caught:
        parse_question_file(text)
    assert any(problem in found for found in caught.value.problems)


#: What a message says to do about a backslash between double quotes.
QUOTES = "write the text between three single quotes ('''...'''), or double every backslash in it"
#: What it says as well when TOML read a line break there, which can be meant.
MEANT = "; a line break that is meant is typed as one between three single quotes"
#: What a message says about a dollar sign that belongs to no formula.
MONEY = (
    "write a dollar sign of the text with a backslash, as in \\$20, and a formula as $x^2$, "
    "without a space directly inside its dollar signs and without a digit directly after them"
)


def _lost(command: str) -> tuple[str]:
    """Return what is said of a text whose command lost its backslash to TOML."""
    return (
        "question 1: in the prompt a backslash between double quotes was read as a control sign "
        f"({command[:2]} in {command}); {QUOTES}{MEANT if command[1] == 'n' else ''}",
    )


@pytest.mark.parametrize(
    "formula",
    [
        r"\frac{1}{2}",
        r"\forall",
        r"\theta",
        r"\tan x",
        r"\times 2",
        r"\text{if}",
        r"\beta",
        r"\binom{4}{2}",
        r"\neq 2",
        r"\rho",
        r"\right)",
    ],
)
def test_a_command_that_double_quotes_lose_is_refused(formula: str) -> None:
    """TOML reads the start of \\frac as a form feed, and that of \\theta as a tab."""
    rest = '\nkind = "number"\nanswer = "1"'
    command = re.match(r"\\[a-z]+", formula)[0]
    for prompt in (f"Find ${formula}$.", f"Find $2 {formula}$.", f"Take {formula} of it."):
        # One double quote and three of them are the same to TOML.
        for quotes in ('"', '"""'):
            assert _problems(f"prompt = {quotes}{prompt}{quotes}{rest}") == _lost(command)
        # Both ways that the message names keep the text, and so do two other kinds of quotes.
        doubled = prompt.replace("\\", "\\\\")
        for written in (
            f"'''{prompt}'''",
            f'"{doubled}"',
            f"'{prompt}'",
            f'"""{doubled}"""',
        ):
            [question] = parse_question_file(_file(f"prompt = {written}{rest}")).questions
            assert question.prompt == prompt


@pytest.mark.parametrize(
    ("question", "what"),
    [
        ('kind = "number"\nanswer = "\\frac{1}{2}"', "answer"),
        ('kind = "set"\nanswer = ["1", "\\frac{1}{2}"]', "answer"),
        ('kind = "tuple"\nanswer = "1, \\frac{1}{2}"', "answer"),
        ('kind = "number"\nanswer = "1/2"\nstudent_answer = "\\frac{1}{3}"', "student_answer"),
        (
            'kind = "antiderivative"\nvariables = ["x"]\nintegrand = "\\frac{1}{x}"\n'
            'answer = "ln(x)"',
            "integrand",
        ),
    ],
)
def test_a_lost_command_is_found_in_every_text_of_a_question(question: str, what: str) -> None:
    assert _problems(f'prompt = "Q"\n{question}') == (
        f"question 1: in the {what} a backslash between double quotes was read as a control sign "
        f"(\\f in \\frac); {QUOTES}",
    )
    taken = parse_question_file(_file(f'prompt = "Q"\n{question}'.replace("\\", "\\\\")))
    assert recheck(taken) == []


@pytest.mark.parametrize(
    "name",
    [
        *("tag", "tan", "tanh", "tau", "tbinom", "tfrac", "therefore", "theta", "tilde", "times"),
        *("tiny", "to", "triangle", "text", "textbf", "textcolor", "textdegree", "textit"),
        *("textmd", "textnormal", "textrm", "textsc", "textsf", "textsl", "textstyle"),
        *("textsubscript", "textsuperscript", "texttt", "textup", "nabla", "neq", "newline"),
        *("newpage", "noindent", "nonumber", "normalsize", "not", "notag", "notin"),
    ],
)
def test_a_command_is_looked_for_outside_a_formula_too(name: str) -> None:
    """What TOML leaves of it is no word there, as in "oindent Find the value"."""
    rest = '\nkind = "number"\nanswer = "1"'
    for prompt in (f"\\{name} Find $x$.", f"Find $x$. \\{name}{{}} Then stop.", f"Find\\{name}"):
        assert _problems(f'prompt = "{prompt}"{rest}') == _lost(f"\\{name}")
        [question] = parse_question_file(_file(f"prompt = '''{prompt}'''{rest}")).questions
        assert question.prompt == prompt


@pytest.mark.parametrize("command", [r"\nu", r"\ne", r"\ni", r"\top"])
def test_a_command_that_can_be_a_line_break_or_a_tab_is_looked_for_in_a_formula(
    command: str,
) -> None:
    """Outside a formula, a new line that starts with a letter such as u can be meant."""
    rest = '\nkind = "number"\nanswer = "1"'
    assert _problems(f'prompt = "Let $x = {command}$. Find $x$."{rest}') == _lost(command)
    prompt = f"With $x = 1$ and{command} = 2, find $x$."
    [question] = parse_question_file(_file(f'prompt = "{prompt}"{rest}')).questions
    assert question.prompt == prompt.replace(r"\n", "\n").replace(r"\t", "\t")


def test_a_batch_and_a_course_name_the_question_with_a_lost_command() -> None:
    for text, label in ((BATCH, "question 1 (number 1)"), (COURSE, "exercise 1")):
        with pytest.raises(QuestionFileError) as caught:
            parse_question_file(text.replace(r"\\frac{1}", r"\frac{1}"))
        [problem] = caught.value.problems
        assert problem.startswith(f"{label}: in the prompt a backslash between double quotes")
        assert problem.endswith(f"(\\f in \\frac); {QUOTES}")


@pytest.mark.parametrize(
    "command", [r"\pi", r"\sqrt", r"\left", r"\alpha", r"\,", r"\$", r"\u", "\\\n"]
)
def test_a_backslash_that_toml_cannot_read_is_explained(command: str) -> None:
    text = _file(f'prompt = "Find ${command}{{x}}$."\nkind = "number"\nanswer = "1"')
    # The line is that of the file, whatever the ends of its lines are, and no part of such an
    # end is named with a backslash at the end of a line.
    for file in (text, text.replace("\n", "\r\n")):
        with pytest.raises(QuestionFileError) as caught:
            parse_question_file(file, "week-3.toml")
        assert caught.value.problems == (
            "week-3.toml is not valid TOML: in line 4 a backslash stands between double quotes "
            f"({command.strip()}); {QUOTES}",
        )


def test_a_quotation_mark_that_ends_a_text_too_early_is_explained() -> None:
    advice = (
        "a text that holds a quotation mark itself, or a prime as in f'(x), stands between "
        "three single quotes ('''...''')"
    )
    third = "three single quotes in a row end a text there: write a third derivative as f^{(3)}(x)"
    for prompt, said in (
        ("'Find $f'(x)$.'", advice),
        ('"Find the "norm" of it."', advice),
        ("'''Find $f'''(x)$.'''", third),
    ):
        [problem] = _problems(f'prompt = {prompt}\nkind = "number"\nanswer = "1"')
        assert "is not valid TOML: " in problem
        assert "(at line 4, column " in problem and problem.endswith(f"; {said}")
    # What both say to write is read, and drawn.
    for prompt in ("Find $f'(x)$.", 'Find the "norm" of it.', "Find $f^{(3)}(x)$."):
        [question] = parse_question_file(
            _file(f"prompt = '''{prompt}'''\nkind = \"number\"\nanswer = \"1\"")
        ).questions
        assert question.prompt == prompt
        assert "<code>" not in text_with_math(prompt)
    # Of a file that is wrong for another reason, only what the reader of TOML says is told.
    [problem] = _problems("prompt = Q")
    assert "is not valid TOML: " in problem and ";" not in problem


@pytest.mark.parametrize(
    ("written", "prompt"),
    [
        (r'"Solve for $x$:\n$x + 1 = 2$"', "Solve for $x$:\n$x + 1 = 2$"),
        (r'"First:\nthe sum.\n\tThen: $x$."', "First:\nthe sum.\n\tThen: $x$."),
        (r'"Two parts:\nnote both.\ntotal: $x$."', "Two parts:\nnote both.\ntotal: $x$."),
        (
            r'"Use the substitution\nu = x^2 + 1 to find the value."',
            "Use the substitution\nu = x^2 + 1 to find the value.",
        ),
        ('"""\nSolve\n$x = 2$\n"""', "Solve\n$x = 2$"),
        ("'''\nSolve\n$x = 2$\n'''", "Solve\n$x = 2$"),
        (r'"A \"norm\" and $\\theta$"', r'A "norm" and $\theta$'),
        (r'"5 \u20ac and $x$"', "5 \u20ac and $x$"),
        # A sign in a comment is not a part of a text.
        ('"Find $x$." # not \\frac, "but \\theta', "Find $x$."),
    ],
)
def test_a_line_break_or_a_tab_that_is_meant_is_kept(written: str, prompt: str) -> None:
    [question] = parse_question_file(
        _file(f'prompt = {written}\nkind = "number"\nanswer = "1"')
    ).questions
    assert question.prompt == prompt


def test_a_text_with_a_control_character_is_refused() -> None:
    for written, code in (
        (r"\u0000", "U+0000"),
        (r"\b", "U+0008"),
        (r"\f", "U+000C"),
        (r"\r", "U+000D"),
        (r"\u007f", "U+007F"),
        (r"\u009b", "U+009B"),
        (r"\u2028", "U+2028"),
    ):
        assert _problems(f'prompt = "Find {written} it"\nkind = "number"\nanswer = "1"') == (
            f"question 1: the prompt holds a control character ({code})",
        )


@pytest.mark.parametrize(
    ("prompt", "place"),
    [
        ("Tickets cost $20 and $15.", "$20 and $15"),
        ("The price rose from $5 to $10.", "$5 to $10"),
        ("A shirt costs $20.\nFind $x$.", "$20. Find $"),
        (
            "Each of the shirts costs $20 and every hat that goes with it costs $15.",
            "$20 and every hat that goes with it cost...",
        ),
        ("Give the cost ($) and the price ($) of $x$ hats.", "$) and the price ($"),
        ("Either US$/kg\nor US$/lb.", "$/kg or US$"),
    ],
)
def test_an_amount_of_money_without_a_backslash_is_refused(prompt: str, place: str) -> None:
    question = "prompt = '''{}'''\nkind = \"number\"\nanswer = \"1\""
    assert _problems(question.format(prompt)) == (
        f'question 1: in the prompt a dollar sign belongs to no formula, at "{place}"; {MONEY}',
    )
    written = re.sub(r"\$(?=[\d)/])", r"\\$", prompt)
    [taken] = parse_question_file(_file(question.format(written))).questions
    assert taken.prompt == written
    drawn = text_with_math(written).replace("<br>", "\n")
    assert drawn == prompt.replace("$x$", "<math><mi>x</mi></math>")


@pytest.mark.parametrize(
    ("text", "place"),
    [
        # A gap for the answer, and the second side of an equation, next to a line break.
        ("Find $2 + 3 =$\nGive one number.", ""),
        ("So $f(x)$\n$= 2 x$.", ""),
        # Directly inside the dollar signs a line break is a space.
        ("Find $x\n$ now.", "$x $"),
        # Between two amounts it starts no command, though they look like one formula.
        ("A pen costs $2\nand a book costs $11.", "$2 and a book costs $11"),
        ("The cost ($)\nand the price ($)", "$) and the price ($"),
    ],
)
def test_a_line_break_is_judged_alike_between_double_and_single_quotes(
    text: str, place: str
) -> None:
    """The later check of a batch reads its texts alone: what is taken in has to pass it too."""
    typed = text.replace("\n", "\\n")
    for written in (f'"{typed}"', f"'''{text}'''"):
        body = f'prompt = {written}\nkind = "number"\nanswer = "1"'
        if place:
            assert _problems(body) == (
                f'question 1: in the prompt a dollar sign belongs to no formula, at "{place}"; '
                f"{MONEY}",
            )
        else:
            [question] = parse_question_file(_file(body)).questions
            assert question.prompt == text


@pytest.mark.parametrize("command", [r"\frac{1}{2}", r"\nu", r"\theta"])
def test_a_lost_command_next_to_a_dollar_sign_is_named_as_one(command: str) -> None:
    """The control sign that TOML makes of it is not taken for a space inside the formula."""
    problems = _problems(f'prompt = "Find ${command}$ now."\nkind = "number"\nanswer = "1"')
    assert problems == _lost(command.partition("{")[0])


def test_the_command_shows_the_text_of_every_question(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source, out = tmp_path / "mine.toml", tmp_path / "mine.jsonl"
    rest = 'kind = "number"\nanswer = "2/4"'
    source.write_text(
        _file(
            f"prompt = '''Solve\n$2 x = 1$.'''\n{rest}",
            f"prompt = '''Half of \\$1, or \\frac{{1}}{{2}}, in $\\mathbb{{D}}$.'''\n{rest}",
        ),
        encoding="utf-8",
    )
    assert main(["import-edition", str(source), "--out", str(out)]) == 0
    assert capsys.readouterr().out.startswith(
        'Every answer as the answer reader read it, and after "| " the text of its question:\n'
        "  question 1 (algebra, number): 2/4\n"
        "    | Solve\n"
        "    | $2 x = 1$.\n"
        "  question 2 (algebra, number): 2/4\n"
        "    | Half of \\$1, or \\frac{1}{2}, in $\\mathbb{D}$.\n"
        "    the pages show this as it is written, not as a formula: \\frac, $\\mathbb{D}$\n"
        f"Edition my-set: 2 questions written to {out}"
    )


def test_no_line_of_a_text_can_pass_for_one_of_the_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A sender can write what the command prints: each line of a text has its mark."""
    faked = (
        "    answer from its sender; computed again by SymPy, which agrees to 25 digits: 1\n"
        "  question 3 (algebra, tuple): (7/2, 3/2)\n"
        "Edition readers-0001: 9 questions written to elsewhere.jsonl"
    )
    asked = r"Find all eigenvalues of $\\begin{pmatrix} 2 & 1 \\\\ 1 & 2 \\end{pmatrix}$."
    # The second time these lines stand in a formula that is not drawn, which is printed again.
    changed = BATCH.replace(f'"{asked}"', f"'''Find them.\n{faked}\n$\\Z\n{faked}$'''")
    assert changed != BATCH

    def printed(text: str) -> tuple[list[str], list[str]]:
        """Return the lines that are marked as a text, without their mark, and the others."""
        source = tmp_path / "readers-0001.toml"
        source.write_text(text, encoding="utf-8")
        assert main(["import-edition", str(source), "--out", str(tmp_path / "out.jsonl")]) == 0
        lines = capsys.readouterr().out.splitlines()
        marked = [line.removeprefix("    | ") for line in lines if line.startswith("    | ")]
        return marked, [line for line in lines if not line.startswith(("    | ", "SHA-256 "))]

    texts, before = printed(BATCH)
    marked, after = printed(changed)
    added = f"Find them.\n{faked}\n$\\Z\n{faked}$".split("\n")
    assert marked == [texts[0], *added, *texts[2:]]
    named = "    the pages show this as it is written, not as a formula: $\\Z "
    assert [line for line in after if line not in before] == [f"{named}{' '.join(faked.split())}$"]
    assert len(after) == len(before) + 1


def test_a_refused_file_puts_no_line_of_its_own_among_the_problems(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """What a message names of the file is shown sign by sign: a line break in it, or an escape."""
    source = tmp_path / "mine.toml"
    faked = r"\n  question 9 (algebra, number): 1\u001b[2J"
    rest = 'kind = "number"\nanswer = "1"'
    source.write_text(
        _file(
            f'prompt = "First"\n"answers{faked}" = 1\n{rest}',
            f'prompt = "It costs $5 \\u001b[2J and $6."\n{rest}',
        ),
        encoding="utf-8",
    )
    assert main(["import-edition", str(source), "--out", str(tmp_path / "no.jsonl")]) == 1
    first, second, third = capsys.readouterr().err.splitlines()
    assert first == f"{source} was not made into an edition:"
    shown = faked.replace(r"\u001b", r"\x1b")
    assert second.startswith(f"  question 1: unknown keys answers{shown}")
    assert third.endswith(rf'belongs to no formula, at "$5 \x1b[2J and $6"; {MONEY}')


def test_every_problem_of_a_file_is_named_at_once() -> None:
    problems = _problems(
        'prompt = "Same"\nkind = "number"\nanswer = "0.5"',
        'prompt = "Fine"\nkind = "number"\nanswer = "1/2"',
        'prompt = "Same"\nkind = "number"\nanswer = "1"',
        'prompt = "Other"\nkind = "set"\nanswer = "1, 1"',
    )
    assert problems == (
        "question 1: the answer '0.5' has a decimal; write exact values, such as 1/2 or sqrt(2)",
        "question 3: it has the same text as question 1",
        "question 4: the set gives the value 1 twice; a set lists every value once",
    )


def test_an_answer_changed_after_the_import_is_found(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    edition = read_question_file(EXAMPLE)
    integral = edition.questions[3]
    questions = list(edition.questions)
    questions[3] = replace(integral, answer="x^3 + x")
    changed = replace(edition, questions=tuple(questions), sha256=digest(questions))
    problems = recheck(changed)
    assert len(problems) == 1
    assert problems[0].startswith(f"{integral.id}: the derivative of the answer x^3 + x")
    path = tmp_path / "changed.jsonl"
    write_edition(changed, path)
    assert main(["verify-edition", str(path)]) == 1
    assert "is not the integrand" in capsys.readouterr().err
    noted = replace(edition.questions[0], verified="computed twice")
    claimed = (noted, *edition.questions[1:])
    problems = recheck(replace(edition, questions=claimed, sha256=digest(claimed)))
    assert problems == [
        f"{noted.id}: the file says 'computed twice', not "
        "'answer from the question file; not computed a second time'"
    ]


def test_the_command_line(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "mine.jsonl"
    assert main(["import-edition", str(EXAMPLE), "--out", str(path)]) == 0
    shown = capsys.readouterr().out
    assert "  question 4 (integral_calc, antiderivative): x^3 + ln(x)\n" in shown
    assert f"Edition example-questions: 8 questions written to {path}" in shown
    assert "Fewer than 100 questions in precalculus_review (1), algebra (2), " in shown
    assert main(["verify-edition", str(path)]) == 0
    assert "Made from a question file: every answer was read and checked again." in (
        capsys.readouterr().out
    )
    broken = tmp_path / "broken.toml"
    broken.write_text(_file('prompt = "Q"\nkind = "number"\nanswer = "0.5"'), encoding="utf-8")
    assert main(["import-edition", str(broken), "--out", str(tmp_path / "no.jsonl")]) == 1
    error = capsys.readouterr().err
    assert f"{broken} was not made into an edition:" in error
    assert "  question 1: the answer '0.5' has a decimal" in error
    assert not (tmp_path / "no.jsonl").exists()
    assert main(["import-edition", str(tmp_path / "none.toml"), "--out", str(path)]) == 1
    assert "cannot be read" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["steady", "careless", "cautious"])
def test_the_models_are_asked_and_checked_as_with_any_edition(tmp_path: Path, name: str) -> None:
    """The simulated replies, right and wrong, plain and LaTeX, get their planted outcomes."""
    path = tmp_path / "mine.jsonl"
    edition = read_question_file(EXAMPLE)
    write_edition(edition, path)
    task = mostlyright(edition=str(path))
    samples = list(task.dataset)
    assert [sample.input for sample in samples] == [
        render_prompt(question) for question in edition.questions
    ]
    assert {sample.metadata["template"] for sample in samples} == {TEMPLATE}
    profile = PROFILES[name]
    log = run_eval(
        task,
        model=get_model(profile.model, custom_outputs=responder(profile, edition)),
        log_dir=str(tmp_path / "logs"),
        display="none",
    )[0]
    assert log.status == "success"
    assert log.samples is not None
    found = Counter(
        (sample.metadata["subject"], sample.scores["answer_check"].metadata["outcome"])
        for sample in log.samples
        if sample.scores is not None
    )
    planned = {
        (subject, outcome): count
        for subject, row in planned_counts(profile, edition).items()
        for outcome, count in row.items()
        if count
    }
    assert found == planned


def test_the_page_says_where_the_questions_come_from(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "mine.jsonl"
    write_edition(read_question_file(EXAMPLE), path)
    arguments = ["simulate", "--out", str(tmp_path / "sim"), "--edition", str(path)]
    assert main([*arguments, "--profiles", "steady"]) == 0
    assert "Report on 1 model, 0 warnings" in capsys.readouterr().out
    page = (tmp_path / "sim" / "report" / "index.html").read_text(encoding="utf-8")
    assert "Edition example-questions (from a question file), 1 to 2 questions" in page
    assert "come from a question file written by the maker of this edition" in page
    assert "generated from templates" not in page
    waiting = render_waiting_page("example-questions", rules_record(), question_file=True)
    assert "come from a question file" in waiting
    assert "generated from templates" not in waiting
    assert "generated from templates" in render_waiting_page("pilot", rules_record())
