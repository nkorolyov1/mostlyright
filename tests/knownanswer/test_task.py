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

from knownanswer import answer_check, knownanswer
from knownanswer.answers.check import AnswerSpec, Outcome, check_answer
from knownanswer.edition import load_edition
from knownanswer.simulate import PROFILES, planned_counts, planned_reply, responder
from knownanswer.tasks import PROMPT_VERSION, render_prompt, reply_text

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
        knownanswer(edition="demo", subjects="algebra"),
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
        knownanswer(edition="demo"),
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


def test_the_log_records_what_was_measured(tmp_path: Path) -> None:
    edition = load_edition("demo")
    log = run_eval(
        knownanswer(edition="demo", subjects=["algebra", "integral_calc"], decline_option=False),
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


def test_task_arguments() -> None:
    assert len(knownanswer(edition="demo").dataset) == 120
    assert len(knownanswer(edition="demo", subjects="algebra, integral_calc").dataset) == 40
    assert len(knownanswer().dataset) == 1200
    with pytest.raises(ValueError, match="unknown subjects"):
        knownanswer(edition="demo", subjects="astrology")
    with pytest.raises(FileNotFoundError):
        knownanswer(edition="missing")
