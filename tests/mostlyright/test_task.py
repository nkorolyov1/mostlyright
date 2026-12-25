"""The task, end to end, with mock models only."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest
from inspect_ai import eval as run_eval
from inspect_ai.log import EvalLog
from inspect_ai.model import (
    ChatCompletionChoice,
    ChatMessageAssistant,
    ContentReasoning,
    ContentText,
    ModelOutput,
    get_model,
)

from mostlyright import answer_check, mostlyright
from mostlyright.answers.check import AnswerSpec, Outcome, check_answer
from mostlyright.edition import build_edition, load_edition, write_edition
from mostlyright.questions import UNITS_GENERATOR_VERSION
from mostlyright.simulate import PROFILES, planned_counts, planned_reply, responder
from mostlyright.tasks import PROMPT_VERSION, form_hint, question_of, render_prompt, reply_text

SCORER = answer_check.__name__


def _outcomes(log: EvalLog) -> Counter[tuple[str, str]]:
    assert log.samples is not None
    return Counter(
        (sample.metadata["subject"], sample.scores[SCORER].metadata["outcome"])
        for sample in log.samples
        if sample.scores is not None
    )


def test_end_to_end_with_the_default_mock_model(tmp_path: Path) -> None:
    """A model that never gives a final answer is unreadable, not wrong."""
    log = run_eval(
        mostlyright(edition="demo", subjects="algebra"),
        model="mockllm/model",
        log_dir=str(tmp_path),
        display="none",
    )[0]
    assert log.status == "success"
    assert _outcomes(log) == {("algebra", "invalid"): 20}
    assert log.results is not None
    metrics = {score.name: score.metrics for score in log.results.scores}
    assert metrics["invalid"]["grouped_all"].value == 1.0
    assert metrics["incorrect"]["grouped_all"].value == 0.0


@pytest.mark.parametrize("name", ["careless", "cautious"])
def test_planted_outcomes_are_recovered(tmp_path: Path, name: str) -> None:
    """Every reply of a simulated model gets the outcome that was planted."""
    edition = load_edition("demo")
    profile = PROFILES[name]
    log = run_eval(
        mostlyright(edition="demo"),
        model=get_model(profile.model, custom_outputs=responder(profile, edition)),
        log_dir=str(tmp_path),
        display="none",
    )[0]
    assert log.status == "success"
    assert log.samples is not None
    assert len(log.samples) == 120
    planned = {
        (subject, outcome): count
        for subject, row in planned_counts(profile, edition).items()
        for outcome, count in row.items()
        if count
    }
    assert _outcomes(log) == planned
    by_id = {question.id: question for question in edition.questions}
    for sample in log.samples:
        expected, _ = planned_reply(profile, by_id[str(sample.id)])
        assert sample.scores is not None
        score = sample.scores[SCORER]
        assert score.metadata["outcome"] == expected
        assert score.value[expected] == 1.0
        assert sum(score.value.values()) == 1.0


@pytest.mark.parametrize("name", ["careless", "cautious"])
def test_planted_outcomes_are_recovered_for_questions_with_a_unit(
    tmp_path: Path, name: str
) -> None:
    """An edition of physics and chemistry, from its file, answered by a simulated model."""
    edition = build_edition(
        "units-task", per_template=3, salt="k", generator=UNITS_GENERATOR_VERSION
    )
    path = tmp_path / "units-task.jsonl"
    write_edition(edition, path)
    profile = PROFILES[name]
    log = run_eval(
        mostlyright(edition=str(path)),
        model=get_model(profile.model, custom_outputs=responder(profile, edition)),
        log_dir=str(tmp_path / "logs"),
        display="none",
    )[0]
    assert log.status == "success"
    assert log.samples is not None
    assert len(log.samples) == 60
    planned = {
        (subject, outcome): count
        for subject, row in planned_counts(profile, edition).items()
        for outcome, count in row.items()
        if count
    }
    assert _outcomes(log) == planned
    assert {subject for subject, _ in planned} == {"physics", "chemistry"}
    by_id = {question.id: question for question in edition.questions}
    reasons = set()
    for sample in log.samples:
        question = by_id[str(sample.id)]
        expected, reply = planned_reply(profile, question)
        assert sample.scores is not None
        score = sample.scores[SCORER]
        assert score.metadata["outcome"] == expected
        assert score.value[expected] == 1.0
        assert sum(score.value.values()) == 1.0
        # The log holds what the checker needs: the kind and the reference with its unit.
        assert (sample.metadata["kind"], sample.metadata["reference"]) == (
            "quantity",
            question.answer,
        )
        assert sample.target == question.answer
        assert score.metadata["reason"] == check_answer(reply, question.spec()).reason
        reasons.add(score.metadata["reason"])
    wanted = {"careless": {"equal", "different", "wrong_unit"}, "cautious": {"equal", "declined"}}
    assert wanted[name] <= reasons
    metadata = log.eval.metadata
    assert metadata is not None
    assert metadata["edition"] == "units-task"
    assert metadata["edition_sha256"] == edition.sha256
    assert metadata["edition_subjects"] == {"physics": 30, "chemistry": 30}


def test_the_log_records_what_was_measured(tmp_path: Path) -> None:
    edition = load_edition("demo")
    log = run_eval(
        mostlyright(edition="demo", subjects=["algebra", "integral_calc"], decline_option=False),
        model="mockllm/model",
        log_dir=str(tmp_path),
        display="none",
        limit=3,
    )[0]
    metadata = log.eval.metadata
    assert metadata is not None
    assert metadata["edition"] == "demo"
    assert metadata["edition_sha256"] == edition.sha256
    assert metadata["edition_subjects"]["algebra"] == 20
    assert metadata["prompt_version"] == PROMPT_VERSION
    assert metadata["decline_option"] is False


def test_the_parts_of_a_reply_are_joined_as_they_are() -> None:
    # Gemini 3.5 Flash-Lite, 21 December 2026: a part of reasoning came in the
    # middle of the answer line.
    message = ChatMessageAssistant(
        content=[
            ContentText(text="Divide by ln(7) - ln(2).\n\nANSWER: (2*"),
            ContentReasoning(reasoning="The answer goes on."),
            ContentText(text="ln(7) + ln(2))/(ln(7) - ln(2))"),
        ]
    )
    output = ModelOutput(
        model="google/gemini-3.5-flash-lite",
        choices=[ChatCompletionChoice(message=message, stop_reason="stop")],
    )
    reply = reply_text(output)
    assert reply.endswith("\n\nANSWER: (2*ln(7) + ln(2))/(ln(7) - ln(2))")
    spec = AnswerSpec(kind="number", reference="(log(2) + 2*log(7))/(-log(2) + log(7))")
    assert check_answer(reply, spec).outcome is Outcome.CORRECT
    assert reply_text(ModelOutput.from_content("mockllm", "ANSWER: 2")) == "ANSWER: 2"


def test_prompt_wording() -> None:
    question = load_edition("demo").questions[0]
    with_option = render_prompt(question, decline_option=True)
    without = render_prompt(question, decline_option=False)
    assert with_option.startswith(question.prompt)
    assert "ANSWER: <final answer>" in with_option
    assert "ANSWER: UNKNOWN" in with_option
    assert "UNKNOWN" not in without
    assert "Write ln for the natural logarithm" in without


def test_the_wording_of_a_question_that_asks_for_a_number_with_a_unit() -> None:
    edition = build_edition(
        "units-task", per_template=1, salt="k", generator=UNITS_GENERATOR_VERSION
    )
    hint = (
        "Give one number with its unit, rounded to three significant figures, for example "
        "12.5 m/s, 0.250 mol/L or 4.20*10^-3 kg. Do not give a formula."
    )
    assert form_hint("quantity") == hint
    assert PROMPT_VERSION == "1"
    for question in edition.questions:
        with_option = render_prompt(question, decline_option=True)
        without = render_prompt(question, decline_option=False)
        assert with_option.startswith(f"{question.prompt}\n\n{hint} ")
        assert "ANSWER: <final answer>" in with_option
        assert with_option.endswith("ANSWER: UNKNOWN")
        assert "UNKNOWN" not in without
        # A page shows the question alone: the instructions on the form are cut off.
        for rendered in (with_option, without):
            assert question_of(rendered, "quantity") == question.prompt
            assert question_of(rendered, question.kind, question.variables) == question.prompt
    # The examples of the hint are themselves read as numbers with a unit.
    for example in ("12.5 m/s", "0.250 mol/L", "4.20*10^-3 kg"):
        spec = AnswerSpec(kind="quantity", reference=example.replace("4.20*10^-3", "0.0042"))
        assert check_answer(f"ANSWER: {example}", spec).outcome is Outcome.CORRECT


def test_task_arguments() -> None:
    assert len(mostlyright(edition="demo").dataset) == 120
    assert len(mostlyright(edition="demo", subjects="algebra, integral_calc").dataset) == 40
    assert len(mostlyright().dataset) == 1200
    with pytest.raises(ValueError, match="unknown subjects"):
        mostlyright(edition="demo", subjects="astrology")
    with pytest.raises(FileNotFoundError):
        mostlyright(edition="missing")
