"""A request that failed has no reply to judge: it gets no verdict, and it stops no program."""

from __future__ import annotations

from typing import Any

import anyio
import pytest
from inspect_ai import eval as run_eval
from inspect_ai import score as score_log
from inspect_ai.log import EvalLog, read_eval_log
from inspect_ai.model import ModelName, ModelOutput, get_model
from inspect_ai.scorer import Target
from inspect_ai.solver import TaskState

from mostlyright import answer_check, mostlyright
from mostlyright.edition import load_edition
from mostlyright.report import collect
from mostlyright.simulate import PROFILES, responder
from mostlyright.tasks import mostlyright_suggestion, suggestion_check

SCORER = answer_check.__name__


@pytest.mark.parametrize("scorer", [answer_check, suggestion_check])
def test_an_output_without_a_reply_gets_no_verdict(scorer: Any) -> None:
    sample = mostlyright_suggestion(edition="demo").dataset[0]
    assert sample.metadata is not None
    state = TaskState(
        model=ModelName("mockllm/model"),
        sample_id=str(sample.id),
        epoch=1,
        input=str(sample.input),
        messages=[],
        output=ModelOutput(model="mockllm/model", choices=[]),
        metadata=sample.metadata,
    )
    assert anyio.run(scorer(), state, Target(sample.target)) is None


def _run(tmp_path: Any, failing: Any) -> EvalLog:
    """Ask the 20 questions of a subject; `failing` stands for every fourth reply."""
    planned = responder(PROFILES["steady"], load_edition("demo"))
    asked = 0

    def reply(*given: Any) -> ModelOutput:
        nonlocal asked
        asked += 1
        return failing() if asked % 4 == 0 else planned(*given)

    return run_eval(
        mostlyright(edition="demo", subjects="algebra"),
        model=get_model("mockllm/model", custom_outputs=reply),
        log_dir=str(tmp_path),
        display="none",
        fail_on_error=False,
        retry_on_error=0,
        max_connections=1,
    )[0]


def _refused() -> ModelOutput:
    raise RuntimeError("the provider answered with an error")


def _empty() -> ModelOutput:
    return ModelOutput(model="mockllm/model", choices=[])


def test_inspect_judges_a_log_with_failed_requests_again(tmp_path: Any) -> None:
    """The command `inspect score` does the same: every reply again, and no failed request."""
    log = read_eval_log(_run(tmp_path, _refused).location)
    assert log.samples is not None
    failed = {sample.id for sample in log.samples if sample.error is not None}
    assert len(failed) == 5 and len(log.samples) == 20
    assert all(not sample.output.choices for sample in log.samples if sample.id in failed)
    before = {sample.id: sample.scores for sample in log.samples}
    again = score_log(log, answer_check(), action="overwrite", display="none")
    assert again.samples is not None
    for sample in again.samples:
        if sample.id in failed:
            assert not sample.scores
        else:
            old = before[sample.id]
            assert sample.scores is not None and old is not None
            assert sample.scores[SCORER].value == old[SCORER].value
            assert sample.scores[SCORER].metadata == old[SCORER].metadata


def test_an_empty_reply_is_not_counted_and_is_asked_again(tmp_path: Any) -> None:
    """Without an error, too, a question without a reply is one that has no answer yet."""
    log = _run(tmp_path, _empty)
    assert log.status == "success"
    [model] = collect(tmp_path).models
    assert model.subjects["algebra"].scored == 15
