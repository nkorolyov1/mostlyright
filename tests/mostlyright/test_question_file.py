"""A question file: questions and answers written by a person, made into an edition."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest
from inspect_ai import eval as run_eval
from inspect_ai.model import get_model

from mostlyright import mostlyright
from mostlyright.answers.parse import normalize, parse_expression
from mostlyright.cli import main
from mostlyright.edition import (
    QUESTION_FILE_GENERATOR,
    digest,
    load_edition,
    made_from_question_file,
    write_edition,
)
from mostlyright.page import render_waiting_page
from mostlyright.question_file import (
    TEMPLATE,
    QuestionFileError,
    parse_question_file,
    plain_text,
    read_question_file,
    recheck,
)
from mostlyright.report import rules_record
from mostlyright.simulate import PROFILES, planned_counts, responder
from mostlyright.tasks import render_prompt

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
        ("1/2x", "1/2*x", r"\frac{x}{2}"),
        ("(1 - 1)*x + x", "(1 - 1)*x + x", "0 x + x"),
        ("-(x + 1)/3", "-(x + 1)/3", r"\frac{- x - 1}{3}"),
        ("x^(-2/3)", "x^(-2/3)", r"\frac{1}{x^{\frac{2}{3}}}"),
        ("-x*y", "-x*y", "- x y"),
        ("e^(x y)", "e^(x*y)", "e^{x y}"),
        ("asinh(x)", "asinh(x)", "asinh(x)"),
    ],
)
def test_an_expression_is_stored_as_it_was_read(written: str, stored: str, shown: str) -> None:
    """The LaTeX form is the plain one when the answer reader would not read it back."""
    question = parse_question_file(
        _file(
            f'prompt = "Q"\nkind = "expression"\nvariables = ["x", "y"]\n'
            f"answer = {json.dumps(written)}"
        )
    ).questions[0]
    assert (question.answer, question.answer_latex) == (stored, shown)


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
