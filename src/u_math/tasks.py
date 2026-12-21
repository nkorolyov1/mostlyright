"""U-MATH: 1,100 university-level mathematics problems, graded by a model judge.

A port to Inspect of the official evaluation code of the benchmark

    Chernyshev et al., "U-MATH: A University-Level Benchmark for Evaluating
    Mathematical Skills in LLMs", arXiv:2412.03205
    https://github.com/Toloka/u-math  (MIT licence, (c) 2024 Toloka.ai)

The prompts below are the prompts of that repository, word for word.  The
dataset is read from the Hugging Face Hub at a fixed revision.  The README of
this package lists the places where the port differs from the official
scripts, and why.
"""

from __future__ import annotations

import re
from typing import Any

from inspect_ai import Task, task
from inspect_ai.dataset import Sample, hf_dataset
from inspect_ai.model import (
    ChatMessageUser,
    ContentImage,
    ContentText,
    GenerateConfig,
    get_model,
    model_roles,
)
from inspect_ai.scorer import (
    CORRECT,
    INCORRECT,
    Score,
    Scorer,
    Target,
    accuracy,
    grouped,
    scorer,
    stderr,
)
from inspect_ai.solver import Generate, Solver, TaskState, generate, solver

DATASET_PATH = "toloka/u-math"
DATASET_REVISION = "7210f97b3f21122c3a90126935e966ca7d8951b6"
UPSTREAM_COMMIT = "7c23fea9823f26aa3f8736d47fc339ebb3404fcc"
SUBJECTS = (
    "algebra",
    "differential_calc",
    "integral_calc",
    "multivariable_calculus",
    "precalculus_review",
    "sequences_series",
)

#: The role that names the judge model of a run: ``--model-role grader=...``.
GRADER_ROLE = "grader"
#: The official script names ``o4-mini`` as its judge.  OpenAI stopped serving
#: that model on 23 October 2026, so the port has no judge of its own choice:
#: every run names its judge, and the log records it.
OFFICIAL_GRADER = "o4-mini"
NO_GRADER = (
    "U-MATH needs a judge model. Name one with --model-role "
    f"{GRADER_ROLE}=<provider>/<model>. The official script used {OFFICIAL_GRADER}, "
    "which OpenAI stopped serving on 23 October 2026."
)
#: The setting the official script gives its judge.
DEFAULT_GRADER_CONFIG = GenerateConfig(reasoning_effort="high")
#: The two sets of generation settings of the official solving script.
SOLVER_CONFIG = GenerateConfig(temperature=0.0, max_tokens=4096)
REASONER_CONFIG = GenerateConfig(reasoning_effort="high")

SOLVE_SUFFIX = "Please reason step by step, and put your final answer within \\boxed{}"

JUDGE_TEMPLATE = (
    "You'll be provided with a math problem, a correct answer for it and a solution "
    "for evaluation.\n"
    "You have to answer whether the solution is correct or not.\n"
    "---\n"
    "PROBLEM STATEMENT:\n"
    "{}\n"
    "\n"
    "CORRECT ANSWER:\n"
    "{}\n"
    "\n"
    "SOLUTION TO EVALUATE:\n"
    "{}\n"
    "---\n"
    "Now please compare the answer obtained in the solution with the provided correct "
    "answer to evaluate whether the solution is correct or not.\n"
    "\n"
    "Think step-by-step, following these steps, don't skip any:\n"
    "1. Extract the answer from the provided solution\n"
    "2. Make any derivations or transformations that may be necessary to compare the "
    "provided correct answer with the extracted answer\n"
    "3. Perform the comparison\n"
    '4. Conclude with your final verdict \u2014 put either "Yes" or "No" on a separate line'
)

EXTRACT_TEMPLATE = (
    "You'll be given a result of an evaluation of some mathematical solution by a "
    "professional evaluator.\n"
    "You need to extract the final verdict of this evaluation in simple terms: is the "
    "solution graded as correct or not.\n"
    'Output only a single label \u2014 "Yes", "No" or "Inconclusive" \u2014 according to the '
    'provided evaluation ("Yes" if the solution is graded as correct, "No" if the solution '
    'is graded as incorrect, "Inconclusive" if the evaluation is incomplete or the final '
    "verdict is not settled upon).\n"
    'Only output "Inconclusive" for incomplete or unsettled evaluations. If the evaluation '
    'does contain a single final verdict like "Yes", "Correct", "True", "No", "Incorrect", '
    '"False" and so on, even if it is supplied with some additional disclaimers and '
    'remarks, output a "Yes" or "No" label accordingly. \n'
    "\n"
    "Here goes your input:\n"
    "```\n"
    "{}\n"
    "```\n"
    "\n"
    'Now please output exactly either "Yes", "No" or "Inconclusive".'
)

_LABELS = re.compile(r"yes|no|inconclusive")
_WRAPPING = " \t\r\n\"'`*"


def record_to_sample(record: dict[str, Any]) -> Sample:
    """Turn one row of the dataset into a sample with the official solving prompt."""
    text = record["problem_statement"] + "\n" + SOLVE_SUFFIX
    image = record.get("image")
    question: str | list[ChatMessageUser] = (
        [ChatMessageUser(content=[ContentText(text=text), ContentImage(image=image)])]
        if image
        else text
    )
    return Sample(
        id=record["uuid"],
        input=question,
        target=record["golden_answer"],
        metadata={
            "subject": record["subject"],
            "has_image": bool(record["has_image"]),
            "problem_statement": record["problem_statement"],
        },
    )


def read_verdict(reply: str) -> str | None:
    """Return the label in the judge's second reply, or None if it holds none.

    The reply is cleaned as in the official script (LaTeX ``\\boxed`` and
    ``\\text``, braces and full stops are removed).  It must then be exactly
    one of the three labels: a label inside a longer text does not count.
    """
    cleaned = re.sub(r"\\(boxed|text)\s*", "", reply.lower())
    cleaned = re.sub(r"[{}.]", "", cleaned).strip(_WRAPPING)
    return cleaned if _LABELS.fullmatch(cleaned) else None


@scorer(
    metrics=[
        accuracy(),
        stderr(),
        grouped(accuracy(), "subject", all=False),
        grouped(accuracy(), "has_image", all=False, name_template="has_image_{group_name}"),
    ]
)
def u_math_judge() -> Scorer:
    """Grade a solution with the two-step judge of the official evaluation.

    The model in the role ``grader`` first compares the solution with the
    reference answer, then reduces its own judgment to one label.  A solution
    is correct only for the label "Yes"; "No" and "Inconclusive" are
    incorrect, as in the official script.  If the second reply holds no label
    the sample is left without a score, and an error of the judge is raised,
    so that a failure of the judge is never counted against the model.
    """

    async def score(state: TaskState, target: Target) -> Score:
        solution = state.output.completion
        if not solution.strip():
            return Score(
                value=INCORRECT,
                explanation="The reply is empty; the judge was not asked.",
                metadata={"verdict": "empty_reply"},
            )
        grader = get_model(role=GRADER_ROLE, required=True, config=DEFAULT_GRADER_CONFIG)
        judgment = await grader.generate(
            JUDGE_TEMPLATE.format(state.metadata["problem_statement"], target.text, solution)
        )
        extraction = await grader.generate(EXTRACT_TEMPLATE.format(judgment.completion))
        verdict = read_verdict(extraction.completion)
        if verdict is None:
            return Score.unscored(
                reason="grader_failed",
                explanation=judgment.completion,
                metadata={"verdict": None, "extraction": extraction.completion},
            )
        return Score(
            value=CORRECT if verdict == "yes" else INCORRECT,
            explanation=judgment.completion,
            metadata={"verdict": verdict, "extraction": extraction.completion},
        )

    return score


@solver
def judge_is_named() -> Solver:
    """Stop a run that names no judge before its first question is sent.

    Without this step the missing judge would show only at scoring time,
    after the model under test had answered, and been paid for, in vain.
    """

    # Inspect awaits every solver, so this one is a coroutine with nothing to await.
    async def solve(state: TaskState, ask: Generate) -> TaskState:  # ruff: ignore[unused-async]
        if model_roles().get(GRADER_ROLE) is None:
            raise ValueError(NO_GRADER)
        return state

    return solve


def _wanted(subjects: str | list[str] | None) -> list[str]:
    if subjects is None:
        return list(SUBJECTS)
    names = subjects.split(",") if isinstance(subjects, str) else list(subjects)
    names = [name.strip() for name in names if name.strip()]
    unknown = [name for name in names if name not in SUBJECTS]
    if unknown:
        raise ValueError(f"unknown subjects {unknown}; choose from {list(SUBJECTS)}")
    return names


@task
def u_math(
    subjects: str | list[str] | None = None, text_only: bool = False, reasoning: bool = False
) -> Task:
    """U-MATH with the official prompts and the official two-step judge.

    Args:
        subjects: subject keys to keep (a list or a comma-separated text);
            all six subjects when left out.
        text_only: leave out the 200 problems that come with an image, for
            models that cannot read images.
        reasoning: use the settings of the official script for reasoning
            models (high reasoning effort, no temperature, no limit on the
            output) instead of temperature 0 and at most 4,096 output tokens.
    """
    wanted = _wanted(subjects)
    dataset = hf_dataset(
        DATASET_PATH,
        split="test",
        revision=DATASET_REVISION,
        sample_fields=record_to_sample,
    ).filter(
        lambda sample: (
            (sample.metadata or {})["subject"] in wanted
            and not (text_only and (sample.metadata or {})["has_image"])
        )
    )
    return Task(
        dataset=dataset,
        solver=[judge_is_named(), generate()],
        scorer=u_math_judge(),
        config=REASONER_CONFIG if reasoning else SOLVER_CONFIG,
        version="0.1.0",
        metadata={
            "dataset_revision": DATASET_REVISION,
            "upstream_commit": UPSTREAM_COMMIT,
        },
    )
