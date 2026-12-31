# Contributing

Mostly Right measures how often AI models answer course questions right, wrong
or not at all. Help is welcome, above all of these kinds.

## Report a mistake

A question, its reference answer or a verdict can be wrong. Open an issue with
the form "Report a mistake" and name the question: its identifier stands on its
page and in the logs, for example `pilot/integral_calc/definite_integral/017`.
Say what you expected and why. Each report is read; a confirmed mistake is
corrected, and the correction is listed on the guide's page Method under "What
changed".

## Send in a question

A question of your course can be put to every AI model of the guide. Open an
issue with the form "Send in a question" and give its right answer, which must
be exact, so that a program can compute and check it.

## Say what the guide should measure

If you teach a course and find that a type of question, a subject or a
language is missing, open an issue and describe it: two or three example
exercises with their
answers help most. A question fits the guide when it has one exact answer that
a program can compute and check. If you can write some Python, you can program
the type yourself:
[docs/ADDING-A-QUESTION-TYPE.md](docs/ADDING-A-QUESTION-TYPE.md) shows how,
with an example to copy.

## Say that you use it

If you use the guide, its questions or its program in a course, a paper, an
office or a product, open an issue with the form "Tell the guide how you use
it". A few lines are enough. A page of the guide names your course, your paper
or your project only if you say in the form that it may.

## Change the program

```bash
uv sync --extra dev
uv run pytest                  # several minutes
uv run ruff format src tests
uv run ruff check src tests
uv run inspect-evals-lint --all
```

The same checks run on every pull request
([tests.yml](.github/workflows/tests.yml)), with the slow tests
(`uv run pytest -m slow`). `uv sync` also fetches Python 3.14, the version
that the project uses, where it is missing.

A few rules keep the results trustworthy:

- Every reference answer is computed in two independent ways before a model is
  asked, and a program checks each reply. No AI model judges an answer.
- A published log is a record of a run. It is never rewritten.
- A published edition is not changed either: a new question type goes into a
  new set ([docs/ADDING-A-QUESTION-TYPE.md](docs/ADDING-A-QUESTION-TYPE.md)).
- A change to how answers are checked, or to a rule or a number of the
  method, gets a new method version (`src/mostlyright/rules.py`). Only a
  correction that makes the program follow the method as it is written keeps
  the version, and only when `mostlyright recheck` finds every published
  verdict unchanged. A change to the wording sent to a model gets a new prompt
  version, and a change to how questions are made a new generator version
  (`docs/METHOD.md`, section 7). Each gets a note in
  `src/mostlyright/changes.toml`, and so does a change to the pages.
- New code comes with tests. The pages are written in plain words.

Keep a pull request to one subject, with a subject line of 72 characters at
most that says what changed.

## Licences

By contributing you agree that your code is published under the MIT licence
(`LICENSE`) and your questions and documents under the Creative Commons
Attribution 4.0 International licence (`LICENSE-DATA`).
