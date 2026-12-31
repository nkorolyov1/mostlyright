## What this changes, and why

<!-- One subject for each pull request.  A result, a verdict or a page that changes: show it
before and after. -->

## Checks

<!-- Tick what you have done; say why for a line that does not apply. -->

- [ ] `uv run ruff format src tests` changes nothing, and `uv run ruff check src tests` passes
- [ ] `uv run inspect-evals-lint --all` passes
- [ ] `uv run pytest` passes, and new code has a test that fails without it
- [ ] `uv run mostlyright verify-edition pilot` still says `identical`
- [ ] No published log and no published edition is changed
- [ ] A change to how answers are checked, to a rule or a number of the method, to the wording
      sent to a model or to how questions are made has the new version that
      [CONTRIBUTING.md](https://github.com/nkorolyov1/mostlyright/blob/main/CONTRIBUTING.md) asks for

For a new type of question, also:

- [ ] It follows
      [docs/ADDING-A-QUESTION-TYPE.md](https://github.com/nkorolyov1/mostlyright/blob/main/docs/ADDING-A-QUESTION-TYPE.md)
      and stands in a set of its own
- [ ] Two of its questions, with their answers, and the two ways of computing them are written above
- [ ] Its wording is my own, copied from no book and no website
