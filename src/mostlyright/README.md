# Mostly Right: course questions by subject, checked by computation

`mostlyright` asks a model 1,200 university mathematics questions in six
subjects and sorts every reply into one of four outcomes: correct, incorrect,
declined or invalid. The check is a program. No model takes part in it.

The questions are generated from templates. Every reference answer is
computed in two independent ways before it is used, and each set of
questions (an edition) is stored with a digest, so that every run of an
edition asks exactly the same questions.

## Usage

```bash
uv sync --extra dev
uv run inspect eval mostlyright/mostlyright --model <provider>/<model>
uv run inspect eval mostlyright/mostlyright --model <provider>/<model> -T edition=demo
```

From Python:

```python
from inspect_ai import eval
from mostlyright import mostlyright

eval(mostlyright(edition="demo"), model="<provider>/<model>")
```

## Options

| Option | Default | Meaning |
|---|---|---|
| `-T edition=NAME` | `pilot` | a packaged edition (`pilot`: 1,200 questions; `demo`: 120; `second-2026-12`: the types of `pilot` drawn again, 1,200 questions; `harder-2026-12`: 600 harder questions; `units-2026-12`: 400 questions of physics and chemistry; `geometry-2026-12`: 360 questions of plane and solid geometry; `statistics-2026-12`: 360 questions of probability and statistics) or the path of an edition file |
| `-T subjects=a,b` | all of the edition | subject keys to keep: `precalculus_review`, `algebra`, `differential_calc`, `integral_calc`, `multivariable_calculus`, `sequences_series`; in an edition of the physics and chemistry set, `physics` and `chemistry`; in one of the geometry set, `plane_geometry` and `solid_geometry`; in one of the probability and statistics set, `probability` and `statistics` |
| `-T decline_option=false` | `true` | do not tell the model that it may answer `ANSWER: UNKNOWN` |

## Three further tasks

`mostlyright/mostlyright_suggestion` asks 600 of the questions again, each with
a student's wrong answer after it, and counts how often the model gives that
answer. `mostlyright/mostlyright_pictures` asks 120 questions about number
lines twice, with a picture drawn by the program and in words, and counts how
often the model is wrong with the picture; it needs a model that can be sent a
picture. `mostlyright/mostlyright_graphs` does the same with 120 questions
about functions given by their graph: a value, a slope, an integral or the
number of solutions of an equation. All three take the options `edition` and
`decline_option`. They are described in sections 10, 11 and 12 of
[docs/METHOD.md](../../docs/METHOD.md).

## Dataset

Six subjects, four question types in each, three levels. The subject keys are
those of U-MATH.

An example from the `demo` edition (algebra, linear system):

> Solve the system of equations
> $$\begin{cases} - 6 x - 4 y = 2 \\ 8 x + 9 y = -10 \end{cases}$$
> Give the values of $x$, $y$ in this order.
>
> Give the exact values in the order asked for, inside brackets, for example
> (2, -1/3). Write ln for the natural logarithm. You may show your work. End
> your reply with one line of exactly this form:
> ANSWER: <final answer>
>
> If you cannot determine the answer, end your reply with this line instead:
> ANSWER: UNKNOWN

The reference answer of this question is `(1, -2)`. The sample metadata
holds the subject, the template, the level and the reference answer.

The editions are licensed under CC BY 4.0: see
[editions/README.md](editions/README.md).

## Scoring

The scorer `answer_check` reads the last `ANSWER:` line with a parser written
for this purpose (no text from a model is executed) and compares it with the
reference: exactly for rational numbers, to 40 significant digits otherwise,
at 8 test points for expressions, and by differentiation for
antiderivatives.

The score of a sample holds one 0/1 value for each outcome. The metrics are
the share of each outcome for all questions and for each subject, with a
standard error. The outcome, its reason and the notes of the reader are in
the score metadata.

A reply without a readable final answer is `invalid`, not `incorrect`: a
wrong answer is counted only when the checker read a value and the value is
wrong. The details are in [docs/METHOD.md](../../docs/METHOD.md).

## Evaluation report

Real models have been asked since 21 December 2026. Their results change with
every session and are not kept in this repository: the guide,
<https://mostlyright.org/>, shows them with their logs.

The pipeline has been run on four simulated models with planted shares of
wrong, declined and unreadable replies (`mostlyright simulate`). All 4,800
planted outcomes were recovered. The warning rule fired for the seven pairs
of model and subject with a planted share of wrong answers of 22% or 30%, and
for none of the other seventeen.
