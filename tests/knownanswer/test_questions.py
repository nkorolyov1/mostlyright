"""The question generators: every answer is computed twice and read back."""

from __future__ import annotations

import pytest

from knownanswer.answers.check import Outcome, check_answer
from knownanswer.questions import (
    LEVELS,
    SUBJECTS,
    TEMPLATES,
    Question,
    make_question,
    wrong_answers,
)

ALL_TEMPLATES = sorted(TEMPLATES)


def _questions(subject: str, name: str, count: int) -> list[Question]:
    return [make_question(subject, name, index, edition="tests") for index in range(count)]


def test_every_subject_has_four_templates() -> None:
    assert len(SUBJECTS) == 6
    for subject in SUBJECTS:
        assert sum(1 for key in TEMPLATES if key[0] == subject) == 4


def _check_questions(questions: list[Question]) -> None:
    assert len({question.prompt for question in questions}) > len(questions) // 2
    for question in questions:
        spec = question.spec()
        assert question.verified
        assert question.level in LEVELS
        for reply in (f"ANSWER: {question.answer}", f"ANSWER: ${question.answer_latex}$"):
            verdict = check_answer(reply, spec)
            assert verdict.outcome is Outcome.CORRECT, (question.id, reply, verdict.detail)
        for wrong in wrong_answers(question):
            verdict = check_answer(f"ANSWER: {wrong}", spec)
            assert verdict.outcome is Outcome.INCORRECT, (question.id, wrong, verdict.detail)
        declined = check_answer("ANSWER: UNKNOWN", spec)
        assert declined.outcome is Outcome.DECLINED


@pytest.mark.parametrize(("subject", "name"), ALL_TEMPLATES)
def test_reference_answers_are_accepted_and_wrong_answers_rejected(subject: str, name: str) -> None:
    _check_questions(_questions(subject, name, 6))


@pytest.mark.slow
@pytest.mark.parametrize(("subject", "name"), ALL_TEMPLATES)
def test_sixty_questions_per_template(subject: str, name: str) -> None:
    _check_questions(_questions(subject, name, 60))


def test_questions_do_not_depend_on_the_run() -> None:
    first = make_question("algebra", "determinant", 4, edition="tests")
    second = make_question("algebra", "determinant", 4, edition="tests")
    assert first == second
    other_edition = make_question("algebra", "determinant", 4, edition="other")
    salted = make_question("algebra", "determinant", 4, edition="tests", salt="beacon")
    assert first.prompt != other_edition.prompt
    assert first.prompt != salted.prompt


def test_levels_rotate_with_the_index() -> None:
    levels = [question.level for question in _questions("algebra", "determinant", 6)]
    assert levels == [1, 2, 3, 1, 2, 3]


def test_a_question_survives_its_record() -> None:
    for subject, name in (
        ("algebra", "linear_system"),
        ("integral_calc", "antiderivative"),
        ("precalculus_review", "trig_exact_value"),
    ):
        question = make_question(subject, name, 1, edition="tests")
        assert Question.from_record(question.to_record()) == question
