# U-MATH

A port to Inspect of the evaluation of
[U-MATH: A University-Level Benchmark for Evaluating Mathematical Skills in LLMs](https://arxiv.org/abs/2412.03205)
(Chernyshev et al.). U-MATH has 1,100 open-ended problems taken from
university courses in six subjects; 200 of them come with an image. A
solution is graded by a judge model in two steps.

The official code is at <https://github.com/Toloka/u-math> (MIT licence,
copyright 2024 Toloka.ai; a copy of the licence is in
[UPSTREAM_LICENSE](UPSTREAM_LICENSE)). The dataset is
[`toloka/u-math`](https://huggingface.co/datasets/toloka/u-math) on the
Hugging Face Hub.

## Usage

From the root of the repository:

```bash
uv sync --extra dev
uv run inspect eval src/u_math/tasks.py --model <provider>/<model> --model-role grader=<provider>/<judge>
```

Every run names its judge. A run without one stops before the first
question is sent, so nothing is paid for answers that could not be scored.

For a model that cannot read images, and for a reasoning model, add:

```bash
  -T text_only=true
  -T reasoning=true
```

## Options

| Option | Default | Meaning |
|---|---|---|
| `-T subjects=a,b` | all six | subject keys to keep: `algebra`, `differential_calc`, `integral_calc`, `multivariable_calculus`, `precalculus_review`, `sequences_series` |
| `-T text_only=true` | `false` | leave out the 200 problems with an image |
| `-T reasoning=true` | `false` | the official settings for a reasoning model (see below) |
| `--model-role grader=MODEL` | none: it must be given | the judge |

## Dataset

The split `test` of `toloka/u-math` at revision
`7210f97b3f21122c3a90126935e966ca7d8951b6`: 1,100 problems.

| Subject | Problems | With an image |
|---|---:|---:|
| `differential_calc` | 220 | 70 |
| `integral_calc` | 208 | 58 |
| `algebra` | 180 | 30 |
| `multivariable_calculus` | 178 | 28 |
| `precalculus_review` | 160 | 10 |
| `sequences_series` | 154 | 4 |

The model receives the problem statement, a new line, and the sentence
"Please reason step by step, and put your final answer within \boxed{}", in
one user message, with the image when there is one.

## Scoring

The scorer `u_math_judge` follows the official script:

1. The judge receives the problem statement, the reference answer and the
   whole solution, and is asked to compare them step by step and to end with
   "Yes" or "No".
2. The judge receives its own judgment and is asked to reduce it to one
   label: "Yes", "No" or "Inconclusive".

A solution is correct only for the label "Yes". The metrics are the accuracy
for all problems, for each subject, and for problems with and without an
image.

The official script has two sets of generation settings, and so has the task:

| | Model under test | Judge |
|---|---|---|
| Usual model | temperature 0, at most 4,096 output tokens (the default) | temperature 0, at most 4,096 output tokens |
| Reasoning model | high reasoning effort, no temperature, no limit on the output (`-T reasoning=true`) | high reasoning effort (the default) |

The official script decides by a list of five model names. The task cannot
know which models reason, so the choice is an option. The judge is asked for
high reasoning effort by default, the setting the official script gives its
own judge. For a judge that is not a reasoning model, give the other settings
with the role:

```bash
uv run inspect eval src/u_math/tasks.py --model <provider>/<model> \
  --model-role 'grader={model: <provider>/<judge>, temperature: 0, max_tokens: 4096}'
```

## Differences from the official scripts

The prompts are identical to the official prompts, character for character
(a test pins their digests). The port differs in five places:

| Official script | This port | Why |
|---|---|---|
| The second call of the judge is limited to 10 output tokens. | No such limit. | With a reasoning model as the judge, 10 tokens leave no visible output, and the solution would be counted as incorrect. |
| A second reply that is not exactly "yes" after cleaning counts as incorrect. | Surrounding spaces, quotes and Markdown emphasis are removed first. A reply that then holds none of the three labels leaves the sample without a score. | A failure of the judge should not be counted against the model. Such samples are reported as unscored. |
| A reply of the judge without content is treated as an empty judgment, and the solution counts as incorrect. | An error of the judge is raised and the sample fails. An empty judgment leads to a reply without a label, which leaves the sample without a score. | The same reason. |
| An empty solution is sent to the judge. | An empty solution is incorrect without a call. | The outcome is the same, without the cost of two calls. |
| The judge is `o4-mini` unless another model is named. | There is no judge by default: every run names one, and the log records it. | OpenAI stopped serving `o4-mini` on 23 October 2026. A result of this port therefore always comes from another judge than the official one, and is to be read with the name of its judge. |

"Inconclusive" counts as incorrect, as in the official script; the label is
kept in the score metadata.

## Evaluation report

No real model has been run with this port yet. It has been run end to end on
the full dataset with mock models, which checks the data, the prompts and the
scoring logic, and says nothing about any model. The numbers of the paper
have not been reproduced. Until they are, treat results from this port as
unverified.

The official judge can no longer be used, so a comparison with the paper
also has to show that the new judge marks as the old one did. The official
repository has a set made for this, μ-MATH: solutions with labels given by
people, on which a judge model is itself marked. This port does not include
it yet.
