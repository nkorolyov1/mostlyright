"""The U-MATH port, with mock models and a small local dataset."""

from __future__ import annotations

import hashlib
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from inspect_ai import eval as run_eval
from inspect_ai.dataset import MemoryDataset
from inspect_ai.model import (
    ChatMessageUser,
    ContentImage,
    ContentText,
    ModelOutput,
    ModelUsage,
    get_model,
)

import u_math.tasks as port
from u_math import u_math, u_math_judge

SCORER = u_math_judge.__name__
PIXEL = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGBgAAAABQABh6FO1AAAAABJRU5ErkJggg=="
RECORDS: list[dict[str, Any]] = [
    {
        "uuid": "00000000-0000-0000-0000-000000000001",
        "subject": "algebra",
        "has_image": False,
        "image": None,
        "problem_statement": "Solve $2x + 1 = 7$ for $x$.",
        "golden_answer": "$x = 3$",
    },
    {
        "uuid": "00000000-0000-0000-0000-000000000002",
        "subject": "integral_calc",
        "has_image": False,
        "image": None,
        "problem_statement": "Compute $\\int_0^1 2x \\, dx$.",
        "golden_answer": "The final answer: $1$",
    },
    {
        "uuid": "00000000-0000-0000-0000-000000000003",
        "subject": "differential_calc",
        "has_image": True,
        "image": PIXEL,
        "problem_statement": "Find the slope of the line in the figure.",
        "golden_answer": "$2$",
    },
    {
        "uuid": "00000000-0000-0000-0000-000000000004",
        "subject": "algebra",
        "has_image": False,
        "image": None,
        "problem_statement": "Find the determinant of the identity matrix of size 2.",
        "golden_answer": "$1$",
    },
]
#: What the mock judge concludes for each problem, by a word in its statement.
JUDGMENTS = {
    "Solve": "The answers agree.\nYes",
    "Compute": "The answers differ.\nNo",
    "slope": "I cannot settle this.",
    "determinant": "Garbled judgment.",
}
EXTRACTIONS = {
    "The answers agree.\nYes": "Yes",
    "The answers differ.\nNo": "\\boxed{No}.",
    "I cannot settle this.": "Inconclusive",
    "Garbled judgment.": "The solution may or may not be correct",
}


@pytest.fixture
def local_dataset(monkeypatch: pytest.MonkeyPatch) -> None:
    """Serve the four records above in place of the download."""

    def fake_hf_dataset(path: str, **arguments: Any) -> MemoryDataset:
        assert path == port.DATASET_PATH
        assert arguments["revision"] == port.DATASET_REVISION
        assert arguments["split"] == "test"
        return MemoryDataset([arguments["sample_fields"](record) for record in RECORDS])

    monkeypatch.setattr(port, "hf_dataset", fake_hf_dataset)


def _output(model: str, reply: str) -> ModelOutput:
    """Return what a mock model gives back: the reply, with a stand-in for its number of tokens.

    Without that number Inspect counts the tokens with a file that it first downloads.
    """
    output = ModelOutput.from_content(model, reply)
    output.usage = ModelUsage(input_tokens=1, output_tokens=1, total_tokens=2)
    return output


def _solver(reply: str = "Step by step... \\boxed{3}") -> Any:
    def respond(input: list[Any], tools: Any, tool_choice: Any, config: Any) -> ModelOutput:
        return _output("mockllm/model", reply)

    return get_model("mockllm/model", custom_outputs=respond)


def _grader(calls: list[str]) -> Any:
    def respond(input: list[Any], tools: Any, tool_choice: Any, config: Any) -> ModelOutput:
        text = input[-1].text
        calls.append(text)
        if "Here goes your input:" in text:
            for judgment, label in EXTRACTIONS.items():
                if judgment in text:
                    return _output("mockllm/grader", label)
            raise AssertionError("an extraction prompt without a known judgment")
        for word, judgment in JUDGMENTS.items():
            if word in text:
                return _output("mockllm/grader", judgment)
        raise AssertionError("a judging prompt without a known problem")

    return get_model("mockllm/grader", custom_outputs=respond)


def test_the_prompts_are_the_official_prompts() -> None:
    """Digests of the texts in the official repository at the pinned commit."""
    digests = {
        "JUDGE_TEMPLATE": "6f71e846111b5429a073b97c101fe355dc95c81bb5698f56386b3378aa2999cc",
        "EXTRACT_TEMPLATE": "41933a26c8a485e6dfe7771e1047b2a579e2781e92133675405da3b6f2104f2d",
        "SOLVE_SUFFIX": "931f3060fe2e41b4366c2f369111980e66175ec7d5a8b5c84ae7b902e3eebeb9",
    }
    for name, digest in digests.items():
        assert hashlib.sha256(getattr(port, name).encode()).hexdigest() == digest, name


def test_record_to_sample_text_problem() -> None:
    sample = port.record_to_sample(RECORDS[0])
    assert sample.id == RECORDS[0]["uuid"]
    assert sample.input == (
        "Solve $2x + 1 = 7$ for $x$.\n"
        "Please reason step by step, and put your final answer within \\boxed{}"
    )
    assert sample.target == "$x = 3$"
    assert sample.metadata == {
        "subject": "algebra",
        "has_image": False,
        "problem_statement": "Solve $2x + 1 = 7$ for $x$.",
    }


def test_record_to_sample_problem_with_image() -> None:
    sample = port.record_to_sample(RECORDS[2])
    assert isinstance(sample.input, list)
    message = sample.input[0]
    assert isinstance(message, ChatMessageUser)
    text, image = message.content
    assert isinstance(text, ContentText)
    assert isinstance(image, ContentImage)
    assert text.text.endswith("within \\boxed{}")
    assert image.image == PIXEL
    assert sample.metadata is not None
    assert sample.metadata["has_image"] is True


@pytest.mark.parametrize(
    ("reply", "label"),
    [
        ("Yes", "yes"),
        ("yes.", "yes"),
        (" No\n", "no"),
        ("\\boxed{Yes}", "yes"),
        ("\\text{No}.", "no"),
        ("**Inconclusive**", "inconclusive"),
        ("Yes, the solution is correct", None),
        ("The verdict is No", None),
        ("yes no", None),
        ("", None),
    ],
)
def test_read_verdict(reply: str, label: str | None) -> None:
    assert port.read_verdict(reply) == label


def test_end_to_end_with_mock_models(local_dataset: None, tmp_path: Path) -> None:
    calls: list[str] = []
    log = run_eval(
        u_math(),
        model=_solver(),
        model_roles={"grader": _grader(calls)},
        log_dir=str(tmp_path),
        display="none",
    )[0]
    assert log.status == "success"
    assert log.samples is not None
    verdicts = {
        str(sample.id)[-1]: (sample.scores or {})[SCORER].metadata["verdict"]
        for sample in log.samples
    }
    assert verdicts == {"1": "yes", "2": "no", "3": "inconclusive", "4": None}
    values = Counter(str((sample.scores or {})[SCORER].value) for sample in log.samples)
    assert values == {"C": 1, "I": 2, "nan": 1}
    assert log.results is not None
    score = log.results.scores[0]
    assert (score.scored_samples, score.unscored_samples) == (3, 1)
    assert score.metrics["accuracy"].value == pytest.approx(1 / 3)
    assert score.metrics["algebra"].value == 1.0
    assert score.metrics["integral_calc"].value == 0.0
    assert score.metrics["has_image_True"].value == 0.0
    assert score.metrics["has_image_False"].value == 0.5
    # two calls of the judge for each of the four solutions
    assert len(calls) == 8
    judging = [call for call in calls if "SOLUTION TO EVALUATE:" in call]
    assert len(judging) == 4
    assert all("Step by step... \\boxed{3}" in call for call in judging)
    assert any("CORRECT ANSWER:\n$x = 3$" in call for call in judging)
    assert log.plan.config.temperature == 0.0
    assert log.plan.config.max_tokens == 4096
    assert log.eval.metadata == {
        "dataset_revision": port.DATASET_REVISION,
        "upstream_commit": port.UPSTREAM_COMMIT,
    }


def test_an_empty_reply_is_incorrect_without_asking_the_judge(
    local_dataset: None, tmp_path: Path
) -> None:
    calls: list[str] = []
    log = run_eval(
        u_math(subjects="integral_calc"),
        model=_solver("   "),
        model_roles={"grader": _grader(calls)},
        log_dir=str(tmp_path),
        display="none",
    )[0]
    assert log.status == "success"
    assert log.samples is not None
    score = (log.samples[0].scores or {})[SCORER]
    assert score.value == "I"
    assert score.metadata["verdict"] == "empty_reply"
    assert calls == []


def test_an_error_of_the_judge_is_not_scored(local_dataset: None, tmp_path: Path) -> None:
    def broken(input: list[Any], tools: Any, tool_choice: Any, config: Any) -> ModelOutput:
        raise RuntimeError("the judge is unavailable")

    log = run_eval(
        u_math(subjects="algebra"),
        model=_solver(),
        model_roles={"grader": get_model("mockllm/grader", custom_outputs=broken)},
        log_dir=str(tmp_path),
        display="none",
    )[0]
    assert log.status == "error"
    assert log.error is not None
    assert "the judge is unavailable" in log.error.message


def test_a_run_without_a_judge_stops_before_the_first_question(
    local_dataset: None, tmp_path: Path
) -> None:
    asked: list[int] = []

    def respond(input: list[Any], tools: Any, tool_choice: Any, config: Any) -> ModelOutput:
        asked.append(1)
        return ModelOutput.from_content("mockllm/model", "\\boxed{3}")

    log = run_eval(
        u_math(),
        model=get_model("mockllm/model", custom_outputs=respond),
        log_dir=str(tmp_path),
        display="none",
    )[0]
    # the first step of the task, judge_is_named(), refuses the run
    assert port.judge_is_named.__name__ == "judge_is_named"
    assert log.status == "error"
    assert log.error is not None
    assert "needs a judge model" in log.error.message
    assert port.NO_GRADER in log.error.message
    assert asked == []


def test_task_arguments(local_dataset: None) -> None:
    assert len(u_math().dataset) == 4
    assert len(u_math(subjects="algebra").dataset) == 2
    assert len(u_math(subjects=["algebra", "integral_calc"]).dataset) == 3
    assert len(u_math(text_only=True).dataset) == 3
    with pytest.raises(ValueError, match="unknown subjects"):
        u_math(subjects="astrology")


def test_the_two_official_sets_of_settings(local_dataset: None) -> None:
    usual = u_math().config
    assert (usual.temperature, usual.max_tokens, usual.reasoning_effort) == (0.0, 4096, None)
    reasoner = u_math(reasoning=True).config
    assert (reasoner.temperature, reasoner.max_tokens, reasoner.reasoning_effort) == (
        None,
        None,
        "high",
    )


@pytest.mark.network
def test_the_pinned_dataset() -> None:
    """The real dataset at the fixed revision (downloads about 8 MB)."""
    dataset = u_math().dataset
    assert len(dataset) == 1100
    subjects = Counter((sample.metadata or {})["subject"] for sample in dataset)
    assert subjects == {
        "differential_calc": 220,
        "integral_calc": 208,
        "algebra": 180,
        "multivariable_calculus": 178,
        "precalculus_review": 160,
        "sequences_series": 154,
    }
    assert sum(1 for sample in dataset if (sample.metadata or {})["has_image"]) == 200
    assert len({sample.id for sample in dataset}) == 1100
    assert len(u_math(text_only=True).dataset) == 900
