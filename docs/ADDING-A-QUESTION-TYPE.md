# Adding a question type

This page shows how to add one type of exercise to the program, with an
example that you can copy. You need Python and
[uv](https://docs.astral.sh/uv/), and neither a key nor an AI model.

If you would rather describe a type than program it, open an issue: see
"Say what the guide should measure" in [CONTRIBUTING.md](../CONTRIBUTING.md).

## What a question type is

A question type is a Python function. It draws the numbers of one question,
computes the answer, and says how to compute the answer a second time in
another way. From one such function the program makes as many questions as
its numbers allow.

A type fits when the answer is exact and a program can compute it: a number,
a pair, a set of solutions, a formula or an antiderivative. An answer with a
unit, as in physics, may be rounded.

## The set of a published edition is closed

An edition is a fixed set of questions. Anyone can make it again from its
name and its salt, and compare:

```bash
uv run mostlyright verify-edition pilot
```

This works because an edition is drawn from every type of one set, and the
file of the edition names that set by its generator version. The sets are in
`TEMPLATE_SETS` in `src/mostlyright/questions/base.py`. Every set that the
guide asks has a published edition, so it is closed: no type is added to it,
taken out of it or changed. With one more type in the first set, the command
above ends with an error:

```text
The program has a question type that this edition does not have:
precalculus_review/polynomial_remainder. A set of types is closed once an
edition of it is published: see docs/ADDING-A-QUESTION-TYPE.md.
```

So a new type goes into a new set, with a generator version of its own. The
sets that exist then stay as they are, and so do their editions.

## An example

The question: "Find the remainder when p(x) is divided by x - a." Put the
type and its set into a new file.

```python
# src/mostlyright/questions/remainders.py
"""Questions on the remainder of a polynomial."""

from __future__ import annotations

import sympy as sp

from ..prng import Rng
from .base import TEMPLATE_SETS, Draft, Retry, latex, same, template, x

#: The generator version of this set.  The file of an edition names it.
REMAINDERS_GENERATOR_VERSION = "remainders-0.1"
TEMPLATE_SETS[REMAINDERS_GENERATOR_VERSION] = {}


@template("precalculus_review", "polynomial_remainder", generator=REMAINDERS_GENERATOR_VERSION)
def polynomial_remainder(rng: Rng, level: int) -> Draft:
    """The remainder of a polynomial that is divided by x - a."""
    degree = level + 1
    a = rng.nonzero(-4, 4)
    numbers = [rng.nonzero(-5, 5), *(rng.randint(-9, 9) for _ in range(degree))]
    polynomial = sum(number * x ** (degree - place) for place, number in enumerate(numbers))
    answer = polynomial.subs(x, a)  # the remainder theorem
    if answer == 0:
        raise Retry  # a remainder of 0 is easy to guess

    def verify() -> str:
        same(sp.rem(polynomial, x - a, x), answer)
        return "remainder theorem against division of the polynomials"

    prompt = f"Find the remainder when ${latex(polynomial)}$ is divided by ${latex(x - a)}$."
    return Draft(prompt, "number", answer, verify)
```

Then add `remainders` to the modules that
`src/mostlyright/questions/__init__.py` imports at its top.

What the parts do:

- **`@template`** names the subject, the type and the set. The subject is a
  key of `SUBJECTS` in `base.py`; a new one goes at the end of that list, and
  into the test in `tests/mostlyright/test_questions.py` that holds the list.
  The name of a type is used once in all the sets.
- **`rng`** gives the random numbers (`src/mostlyright/prng.py`): `randint`,
  `nonzero`, `choice`, `chance`, `shuffled` and `sample`. Take no number from
  anywhere else, such as Python's `random` or the date: the edition could not
  be made again.
- **`level`** is 1, 2 or 3. The levels take turns, and level 3 is meant to be
  the hardest.
- **`raise Retry`** asks for new numbers when those drawn make a poor
  question. After 200 tries the program stops with an error.
- **`verify`** computes the answer in a second way and returns the names of
  both ways. The second way must be another method, not the same formula
  written again. `same` compares two exact values, and `close` two decimal
  numbers within a limit that you give; both stop the program when the values
  differ.
- **`prompt`** has its formulas in LaTeX between dollar signs. It must say
  everything that the answer depends on. The pages draw the part of LaTeX that
  the questions of the guide use (`src/mostlyright/mathml.py`), and show any
  other formula as it is written.

The second argument of `Draft` says what kind of answer the question has:

| Kind | The answer | Also give |
|---|---|---|
| `number` | one exact number, such as `7/3` or `2*sqrt(3)` | |
| `tuple` | several numbers in a fixed order | `names=("x", "y")` |
| `set` | several numbers in any order, such as the solutions of an equation | |
| `expression` | a formula | `variables=("x",)` |
| `antiderivative` | any antiderivative of a function | `variables=("x",)` and `integrand=f` |
| `quantity` | a number with its unit | `unit="m/s^2"` |

For `tuple` and `set` the answer is a list of its values.

Before a question is used, the program checks it: the two ways of computing
agree, the answer has no unsolved integral or limit in it, and the checker
that judges the models reads the right answer as correct, as plain text and
as LaTeX. `finish` in `base.py` does this for every type.

## Look at your questions

The command `build-edition` knows the sets of the guide. A set of your own is
drawn from Python. Any name and any text for the salt will do for a trial.

```python
# draw.py
from pathlib import Path

from mostlyright.edition import build_edition, write_edition

edition = build_edition("my-trial", per_template=30, salt="any text", generator="remainders-0.1")
write_edition(edition, Path("my-trial.jsonl"))
for question in edition.questions:
    print(question.level, question.prompt, "Answer:", question.answer)
```

```bash
uv run python draw.py
uv run mostlyright verify-edition my-trial.jsonl
uv run mostlyright simulate --edition my-trial.jsonl --out out
uv run mostlyright verify-edition pilot
```

Read all the questions, as a student would. Is each one clear? Is any answer
already in the question? Then see them on a page: `simulate` lets four
simulated models answer them, without calling any model, and writes
`out/report/index.html`. (Under a subject of the guide that page names the
topics of the guide's own types, not yours.) The last command must still say
`identical`.

## Test it

The tests of a type make sixty questions, twenty at each level, and check
that they are different, that the pages can draw their formulas, that wrong
answers are refused, and that the answer can be found once more **from the
printed question alone**. That last test finds the mistakes that the two
computations share, above all a question that shows other numbers than the
ones it was computed with.

```python
# tests/mostlyright/test_remainders.py
"""The questions on remainders are different, and their text gives their answer."""

from __future__ import annotations

import re
from fractions import Fraction

from mostlyright.answers.check import Outcome, check_answer
from mostlyright.answers.expr import evaluate
from mostlyright.answers.parse import normalize, parse_expression
from mostlyright.mathml import text_with_math
from mostlyright.questions import make_question, wrong_answers

TEXT = re.compile(r"Find the remainder when \$(.+)\$ is divided by \$x ([+-]) (\d)\$\.")


def solved(prompt: str) -> Fraction:
    """Return the remainder, computed from the printed question alone."""
    polynomial, sign, number = TEXT.fullmatch(prompt).groups()
    a = Fraction(number) if sign == "-" else -Fraction(number)
    formula = parse_expression(normalize(polynomial), variables=("x",), strict=True)[0].node
    return evaluate(formula, {"x": a})


def test_sixty_questions_are_different_and_solved_again_from_their_text() -> None:
    subject, name = "precalculus_review", "polynomial_remainder"
    questions = [
        make_question(subject, name, index, edition="tests", generator="remainders-0.1")
        for index in range(60)
    ]
    assert len({question.prompt for question in questions}) == 60
    for question in questions:
        assert solved(question.prompt) == Fraction(question.answer), question.id
        assert "<code>" not in text_with_math(question.prompt), question.id
        for wrong in wrong_answers(question):
            verdict = check_answer(f"ANSWER: {wrong}", question.spec())
            assert verdict.outcome is Outcome.INCORRECT, (question.id, wrong)
```

`tests/mostlyright/test_geometry.py`, with `geometry_solver.py` beside it, does
the same for the types of geometry. Then run all the checks that
[CONTRIBUTING.md](../CONTRIBUTING.md) lists.

## What to send

Open a pull request with the file of the type, its line in
`questions/__init__.py` and its tests. Say in it:

- which course asks such exercises;
- the two ways in which the answer is computed;
- how many different questions the type can make, roughly: a type with few of
  them repeats itself in every new edition;
- two or three of the questions, with their answers.

Write the wording of the question yourself: copy none from a book or a
website. Do not add the file of a trial edition: anyone can draw the same
questions again from its name and its salt. You need not write the note in
`src/mostlyright/changes.toml` that [CONTRIBUTING.md](../CONTRIBUTING.md) asks
for with a new generator version: the note on a new set is written when the
guide begins to ask it.

## From the program to the guide

A set in the program is not yet a part of the guide. For that it needs an
edition, whose questions are drawn after the types are public, with a public
random value as the salt, so that nobody could know them earlier
([docs/METHOD.md](METHOD.md#editions), "Editions"). The set then also needs
its topics in `src/mostlyright/daily.py`, a setting in the file of models, a
table on the pages, a section of the method and its note in
`src/mostlyright/changes.toml`. The set of geometry shows each of these steps:
the types came with commit `8af3d37`, the edition with commit `9e7665f`. A new
edition that comes with the program also needs an entry in
`src/mostlyright/commits.toml`: a test names the edition when the entry is
missing. None of this is needed to send in a type.
