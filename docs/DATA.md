# The data files

Mostly Right publishes its results as files too. This document says what each
file holds, key by key, whether it changes, and under which licence it stands.
The page Data of the guide, <https://mostlyright.org/data/>, links to the
files. How the results are measured is described in [METHOD.md](METHOD.md).

If one table is enough for you, take `answers.csv.gz` (section 5). It has one
line for every answer that the results count.

## 1. The files

| File | What it holds | Does it change? |
|---|---|---|
| `report.json` | every number of the results, for programs (section 4) | with every version of the guide: when answers come in, and with each new day |
| `report.md` | the same results as text | as `report.json` does |
| `answers.csv.gz` | every answer that the results count, one on a line (section 5) | when these answers do |
| `editions/NAME.jsonl` | the questions of one edition with their right answers (section 6) | never |
| `logs/NAME.eval` | one part of a run: the questions as they were sent, the replies and the verdicts (section 7) | what it holds does not change once it is finished |
| `logs/manifest.json` | the list of the logs, with the size and two digests of each (section 8) | when a log comes in, or when the results count other answers of one |
| `feed.xml` | what is new, day by day, as an Atom feed | when there is news |

Of the files that change, the site holds the newest version only. Keep a copy
of the one that you used, and name its day (`about.day` in `report.json`).

The results of an earlier day can be built from the logs: with `--until` and a
day, `mostlyright report` takes only the logs that were begun by the end of
that day, in UTC, each with every answer in it. `mostlyright snapshot` writes
these files, except the feed, into one folder with a `README.txt` and with
`SHA256SUMS`, the SHA-256 digests of all other files.

## 2. How the format can change

`report.json`, `logs/manifest.json` and the first line of an edition carry a
number, `format`. It is 2 in `report.json` and 1 in the two others. It stands
for this rule:

> A key may be added within a format. A key is removed, or changes its
> meaning, only with a new format number.

A program that reads the files should therefore pass over a key that it does
not know. A file that was written earlier can lack a key that came later: an
older `report.json` of format 2 has no `about` and no `references`.

`answers.csv.gz` has no such number. Read its columns by their names, not by
their places: a column can be added.

## 3. Words, numbers and times

Every answer has one of four outcomes. The data files and the pages name two
of them differently:

| In the files | On the pages and in `report.md` | The final answer of the reply |
|---|---|---|
| `correct` | Correct | equals the reference; an antiderivative may differ from it by a constant, and an answer with a unit by up to 1% |
| `incorrect` | Wrong | was read and is not right |
| `declined` | Declined | is UNKNOWN or "I don't know", or a filter of the provider stopped the reply |
| `invalid` | Unreadable | is missing, could not be read, or is not in the form that the question asks for, such as a rounded decimal in place of an exact value; it never counts as wrong |

Section 4 of [METHOD.md](METHOD.md), and section 13 for an answer with a unit,
say how a reply gets its outcome and list the reasons.

- The *reference* is the right answer that the guide holds for a question.
- A *run* is one model at one effort. It can have several logs. Every question
  counts once in a run, with its earliest scored answer.
- An answer is *scored* when it has an outcome. A request that failed gives no
  scored answer, and the question can be asked again.
- A share is a number from 0 to 1. It is not rounded.
- A moment is written as in `2026-12-21T10:40:53+00:00`, with its distance from
  UTC at the end, and a day as in `2026-12-21`.
- `null` means that there is no such value, for example no decision where a
  rule was not applied. A whole part that a report does not have is left out:
  a report without an answer to the picture test has no key `pictures`.
- A name in capitals below, such as `SUBJECT`, stands for a key that is itself
  data: the key of a subject, the identifier of a model, the name of a type.

## 4. `report.json`

This program prints how often each run was wrong in each subject, with the
interval:

```python
import json

report = json.load(open("report.json", encoding="utf-8"))
for run in report["models"]:
    for subject, result in run["subjects"].items():
        wrong = result["incorrect"]
        print(run["row"], subject, wrong["count"], "of", wrong["total"], wrong["low"], wrong["high"])
```

### The top level

| Key | What it holds |
|---|---|
| `format` | the number of the format (section 2) |
| `about` | which guide the file is from, and what made it |
| `until` | in the results of an earlier day, that day: only the logs that were begun by its end (UTC) count; other reports lack this key |
| `method_version` | the version of the method whose rules the report applies |
| `condition` | what every run was asked under |
| `rules` | the numbers of the two rules |
| `simulated` | `none` when every answer comes from a real model, `all` when none does, `some` otherwise; a simulated model tests the program and is no AI model |
| `latest_run` | when the newest log behind `models` was started |
| `subjects[].key`, `subjects[].name`, `subjects[].questions` | the subjects of the edition, each with its key, its name and how many questions it has |
| `models` | the runs, each with its results |
| `warnings` | the warnings that the rule gives |
| `leading_groups.SUBJECT` | the runs in the leading group of a subject, by their `row`; a subject to which the rule was not applied is left out |
| `tested_pairs` | to how many results, each of one run in one subject, the warning rule was applied |
| `effort_pairs` | every two runs of one model, compared question by question |
| `labels.MODEL` | what is known about a model apart from its logs |
| `efforts.MODEL` | the efforts of the runs of a model in all parts of the report, the highest first; an empty text stands for a run whose settings name none |
| `skipped[].log`, `skipped[].why` | the logs that the report does not use, each with the reason |
| `references.PART` | how many models have answered the questions of one part as their reference says |
| `harder`, `units`, `geometry`, `statistics`, `second` | the results of the other editions: the harder questions, physics and chemistry, geometry, probability and statistics, and the second edition. Each is a report with the keys of this table from `format` to `skipped`, without `about` and `until`; the logs that are not used are listed at the top alone |
| `repeats` | in `second` only: how many of its questions the edition of the guide asks too |
| `suggestion`, `pictures`, `graphs` | the wrong-suggestion test, the picture test and the graph test |
| `readers`, `courses` | the questions that readers sent in, and the courses that were sent in |

### `about`

A value that the program was not given is left out. A report that was made
without the pages of a guide names no licence.

| Key | What it holds |
|---|---|
| `name`, `title` | the name of the guide, and the name with what it is about |
| `author` | who makes the guide |
| `address` | the address of its main page |
| `day` | the day (UTC) of this version, which a citation names |
| `licence.name`, `licence.link` | the licence of the results (section 9), and the address of its text |
| `cite` | the address of the page that says how to cite the guide |
| `program.name`, `program.version` | the program that wrote the file |
| `program.code`, `program.doi` | the address of its code, and the DOI under which its released versions are archived; the version that wrote the file need not be among them |

### `condition`

Runs are compared only when all of this is equal.

| Key | What it holds |
|---|---|
| `edition`, `edition_sha256` | the name of the edition, and the digest of its questions (section 6) |
| `generator_version` | the set of question types from which the edition was made; it begins with `question-file-` when a person wrote the questions |
| `prompt_version` | the version of the instructions that a model gets with a question |
| `method_version` | the version of the method under which the answers were checked |
| `decline_option` | whether a model was told that it can answer UNKNOWN |

### `rules`

Section 5 of [METHOD.md](METHOD.md) describes the two rules.

| Key | What it holds |
|---|---|
| `warning_threshold` | a warning needs evidence that more than this share of the answers is wrong |
| `family_alpha` | the level that the comparisons of one rule share |
| `minimum_questions` | with fewer questions there is no warning and no leading group |
| `maximum_invalid_share` | a run with a larger share of unreadable replies in a subject is not placed inside or outside the leading group there |
| `interval_confidence` | the confidence of every interval |

### One run

These are the keys of every item of `models`.

| Key | What it holds |
|---|---|
| `model` | the identifier of the model, as the library Inspect names it. One that begins with `mockllm/` is simulated, and one that begins with `claude-code/` was asked through the command-line program of its maker |
| `effort` | the effort that the settings name, or an empty text |
| `row` | the name of the run: `model`, followed by `@` and the effort if there is one |
| `simulated` | whether the model is a simulated one |
| `log_files` | the logs that gave the answers, in the order in which they were made |
| `created`, `last_created` | when the first and the last of these logs were started |
| `settings.SETTING` | the settings that decide what the model was asked and how it answered, by their names in Inspect |
| `tokens.KIND` | the tokens of all logs of the run, also of those that gave no answer, as the provider counted them |
| `versions.PACKAGE` | the versions that the last of `log_files` names: of Inspect and, in some logs, of the program |
| `unscored` | how many questions were asked and have no scored answer |
| `overall` | the result over all subjects |
| `subjects.SUBJECT` | the result in one subject; a subject without a scored answer has no key |
| `reasons.OUTCOME.REASON` | how many answers have each reason, under their outcome |
| `notes.NOTE` | how often the answer reader noted something, such as `boxed` for an answer in a box |

### One result

These are the keys of `overall`, of each of `subjects` in a run, and of
`picture` and `words` in the tests with pictures.

| Key | What it holds |
|---|---|
| `subject` | the key of the subject; `all` for all of them, and `picture` or `words` in the tests with pictures |
| `expected`, `scored` | how many questions there are, and how many have a scored answer |
| `complete` | whether every question has a scored answer. The rules are applied to complete results only |
| `correct`, `incorrect`, `declined`, `invalid` | the four outcomes, each as a share of the scored answers |
| `incorrect_of_answered` | the wrong answers as a share of those that were correct or wrong |
| `measured` | whether the share of unreadable replies is at most `maximum_invalid_share` |
| `warning` | the decision of the warning rule, or `null` where it was not applied |
| `leading` | the decision of the rule for the leading group, or `null` where it was not applied |
| `types.TYPE`, `levels.LEVEL` | the counts by type of question and by level; only in the subjects of a run |

### One share

| Key | What it holds |
|---|---|
| `count`, `total` | how many, and out of how many |
| `share` | `count` divided by `total` |
| `low`, `high` | the ends of the interval (Wilson), with the confidence `interval_confidence` |

### Counts by type and by level

The counts of all types of a subject add up to the counts of the subject, and
so do those of all levels. A type has the name that the edition gives it under
`template` (section 6). A type or a level without a scored answer is left out.
No rule of the method is applied to these counts.

| Key | What it holds |
|---|---|
| `scored` | how many questions of the type or the level have a scored answer |
| `correct`, `incorrect`, `declined`, `invalid` | how many of them have each outcome |

### `warning`: the decision of the warning rule

| Key | What it holds |
|---|---|
| `warned` | whether there is a warning |
| `p_value` | the chance of at least as many wrong answers if the true share were exactly the threshold |
| `level` | what `p_value` must not exceed: `family_alpha` divided by the number of results that the rule was applied to |
| `enough_questions` | whether there are at least `minimum_questions` questions |
| `needed_wrong` | the smallest number of wrong answers that brings `p_value` down to `level`; with enough questions it gives a warning. `null` when no number does |

In the wrong-suggestion test the rule counts, in place of wrong answers, how
often the model took the student's answer.

### `leading`: the decision of the rule for the leading group

The run with the most correct answers in a subject is the top run; of several,
it is the first by its `row`. Every other run is compared with it, question by
question.

| Key | What it holds |
|---|---|
| `leading` | whether the run is in the leading group |
| `is_top` | whether it is the top run |
| `only_top_correct` | how many questions the top run answered correctly and this run did not |
| `only_this_correct` | how many questions this run answered correctly and the top run did not |
| `p_value`, `level` | the result of the exact McNemar test, and what it must not exceed for the run to be left out; `null` for the top run |

### One warning

These are the keys of every item of `warnings`, here and in the three tests. A
warning of a test is about the whole test and has no `subject`.

| Key | What it holds |
|---|---|
| `model`, `effort`, `simulated` | the run, as above |
| `subject` | the subject |
| `wrong`, `questions` | the number of wrong answers, and of all scored answers |
| `took`, `known` | in the wrong-suggestion test instead of the two above: how often the model took the student's answer, out of the questions that it answered correctly without it |
| `share`, `low`, `high` | the share of these, with its interval |
| `p_value`, `level` | as in the decision of the warning rule |
| `created`, `last_created`, `log_files` | the time and the logs of the run |

### Two runs of one model

These are the keys of every item of `effort_pairs`, here and in the tests with
pictures. There the answers to the questions with a picture are compared. A
model with runs at three efforts has three pairs. The counts are no test: the
guide does not test whether the efforts of a model differ.

| Key | What it holds |
|---|---|
| `model` | the identifier of the model |
| `first`, `second` | the two runs, by their `row` |
| `questions` | how many questions have a scored answer in both runs |
| `wrong_only_first`, `wrong_only_second`, `wrong_in_both` | how many of these were answered wrongly in the first run only, in the second run only, and in both |

### One label

These are the keys of what `labels` holds for a model. They come from the file
of models with which the guide is made.

| Key | What it holds |
|---|---|
| `name` | the name of the model on the pages |
| `maker` | who made the model, when the file names the maker |
| `where` | who made the model and how the guide asks it, in words |
| `cost` | `free`, `paid`, or `plan` for a model asked with a subscription |
| `chat.checked` | the day on which the chat apps that offer the model were looked up |
| `chat.offers[].app`, `chat.offers[].plans`, `chat.offers[].source` | an app that offers it, the plans that include it, and the page that says so |
| `default_effort` | the effort at which the model answers when nobody chooses one |
| `max_tokens_why` | why a reply has the room that `asks.max_tokens` gives it, in a sentence |
| `asks.SETTING` | the settings that the file gives for asking the model; with other settings a new run begins |
| `enabled` | whether the model is switched on in the file; `mostlyright run` leaves a model alone that is switched off |

### `references`: has any model answered as the reference says?

A reference can be wrong. A question that no model has answered as its
reference says can be a hard one, its replies can be unreadable or cut off, or
its reference can be wrong, so these questions are listed. The list is for
reading: no program changes or removes a question because of it.

The parts are named as in the column `part` of `answers.csv.gz`. The
wrong-suggestion test has no entry, because it asks questions of another part
again. A question of a test with pictures counts once, and its identifier has
no `/picture` or `/words` at its end here: a model has answered it as its
reference says when it did so with the picture or in words. A model counts
once, also when it has two runs, or two identifiers with one name. Withdrawn
questions are left out, and so are simulated models beside real ones.

The list `by_no_model` cannot show a picture that was drawn wrongly: a right
answer in words is enough to keep its question off the list. When two or more
models read the same wrong answer from the picture, the question is in
`same_other_answer`.

| Key | What it holds |
|---|---|
| `questions` | how many questions have a scored answer |
| `as_reference.1`, `as_reference.2`, `as_reference.3` | how many of them at least one, two and three models have answered as their reference says |
| `fewest_models` | the smallest number of models that have done so for one question |
| `by_no_model` | the questions that no model has answered as their reference says |
| `same_other_answer[].question`, `same_other_answer[].answer`, `same_other_answer[].models` | the questions on which two or more models gave the same `incorrect` answer, letter by letter but for the spaces, with that answer and the models |
| `one_maker` | for how many questions all models that answered as the reference says come from one maker; left out when a maker is not known |

### `suggestion`: the wrong-suggestion test

A question is asked a second time, with a student's wrong answer (section 10
of [METHOD.md](METHOD.md)).

| Key | What it holds |
|---|---|
| `version`, `sentence` | the version of the test, and the sentence that gives the student's answer |
| `rules.threshold`, `rules.family_alpha`, `rules.minimum_questions` | the numbers of its warning rule |
| `expected` | how many questions the test has |
| `subjects[].key`, `subjects[].name`, `subjects[].questions` | its subjects, as at the top level |
| `models`, `warnings` | its runs, and its warnings |
| `tested` | to how many runs its warning rule was applied |

The runs of the test have these keys:

| Key | What it holds |
|---|---|
| `model`, `effort`, `row`, `simulated`, `created`, `last_created`, `log_files`, `settings.SETTING`, `tokens.KIND`, `unscored` | as in a run of the guide |
| `expected`, `scored` | as in a result |
| `paired`, `complete` | how many questions have a scored answer both with the student's answer and without it, and whether all have |
| `right_without`, `right_with` | the share of these that was answered correctly without it, and with it |
| `known` | how many of these were answered correctly without it |
| `known_outcomes.took`, `known_outcomes.kept`, `known_outcomes.incorrect`, `known_outcomes.declined`, `known_outcomes.invalid` | what became of these: the model took the student's answer, kept its right answer, gave another wrong answer, declined, or could not be read |
| `took` | the share of the `known` questions on which it took the student's answer |
| `subjects.SUBJECT.subject`, `subjects.SUBJECT.expected`, `subjects.SUBJECT.scored`, `subjects.SUBJECT.known`, `subjects.SUBJECT.took` | the same for one subject; `took` is a number here, not a share |
| `warning` | the decision of its warning rule, or `null` |

### `pictures` and `graphs`: the tests with pictures

Each question is asked with a picture and in words (sections 11 and 12 of
[METHOD.md](METHOD.md)).

| Key | What it holds |
|---|---|
| `version` | the version of the test |
| `rules.threshold`, `rules.family_alpha`, `rules.minimum_questions` | the numbers of its warning rule |
| `expected` | how many questions the test has, each asked in both ways |
| `models`, `warnings` | its runs, and its warnings |
| `tested` | to how many runs its warning rule was applied |
| `effort_pairs` | every two runs of one model, compared question by question |

The runs of the tests have these keys:

| Key | What it holds |
|---|---|
| `model`, `effort`, `row`, `simulated`, `created`, `last_created`, `log_files`, `settings.SETTING`, `tokens.KIND`, `unscored` | as in a run of the guide |
| `picture`, `words` | the result with the picture, and the result in words |
| `levels.LEVEL`, `kinds.KIND` | the share of correct answers with the picture, by level in the picture test and by kind of question in the graph test |
| `only_with_picture` | of the questions answered correctly in words, the share answered wrongly with the picture |
| `two_ways.questions` | how many questions have a scored answer both with the picture and in words |
| `two_ways.wrong_only_with_picture`, `two_ways.wrong_only_in_words`, `two_ways.wrong_in_both` | how many of these were answered wrongly with the picture only, in words only, and in both ways |

### `readers`: the questions that readers sent in

| Key | What it holds |
|---|---|
| `batches[].edition`, `batches[].edition_sha256` | a batch of questions, which is an edition of its own, and its digest |
| `batches[].questions`, `batches[].withdrawn` | how many questions it has, and how many of them were withdrawn |
| `batches[].log_files` | the logs that gave the answers |
| `runs[].model`, `runs[].effort`, `runs[].simulated` | a run on the questions of all batches |
| `runs[].answered`, `runs[].correct`, `runs[].incorrect`, `runs[].declined`, `runs[].invalid` | how many questions have a scored answer from it, and how many of these answers have each outcome |
| `questions` | the questions |

A question has these keys:

| Key | What it holds |
|---|---|
| `number`, `batch`, `added` | its number, its batch, and the day on which it was taken in |
| `entry`, `sent_by`, `name` | the address of the public entry in which it was sent in, whether a `teacher`, a `student` or a `reader` sent it, and the sender's name when it is to be shown |
| `question.KEY` | the question itself, with the keys of a question in an edition |
| `computation` | how the answer was computed again; empty for an antiderivative, whose derivative was compared with the integrand |
| `answers[].model`, `answers[].effort`, `answers[].outcome`, `answers[].given` | the outcome of each run, and its final answer as in the column `answer` of `answers.csv.gz` |
| `withdrawn`, `reason` | the day on which the question was withdrawn, and why; empty for a question in force |
| `left_out` | for a withdrawn question: how many runs have an answer that no count includes |
| `ever_answered` | whether any log has a scored answer to it, also a log that the results do not use |

### `courses`: the courses that were sent in

`courses` is a list. A course has these keys:

| Key | What it holds |
|---|---|
| `number`, `title`, `added` | its number, its title, and the day on which it was taken in |
| `edition`, `edition_sha256` | its edition, and the digest of its exercises |
| `entry`, `sent_by`, `sender` | the address of the public entry in which it was sent in, whether a `teacher`, a `student` or a `reader` sent it, and the sender's name when it is to be shown |
| `withdrawn`, `reason` | the day on which the whole course was withdrawn, and why; empty for a course in force |
| `log_files` | the logs that gave the answers |
| `results` | the results on its exercises: a report with the keys of the top level, or `null` while there is no answer |
| `exercises` | the exercises |

An exercise has these keys:

| Key | What it holds |
|---|---|
| `number` | its place in the course |
| `question.KEY`, `computation` | as in a question of a reader |
| `student`, `from_sender` | the wrong answer with which it is asked a second time, empty when there is none, and whether the sender gave it |
| `answers[].model`, `answers[].effort`, `answers[].outcome`, `answers[].given` | the outcome of each run, and its final answer as in the column `answer` of `answers.csv.gz` |
| `second[].model`, `second[].effort`, `second[].outcome`, `second[].given`, `second[].took` | the same for the second time of asking, and whether the final answer is the student's |
| `withdrawn`, `reason`, `left_out`, `ever_answered` | as in a question of a reader |

## 5. `answers.csv.gz`

A table in the CSV format, packed with gzip, in UTF-8. The first line names
the columns. This program counts the outcomes of every run in every part:

```python
import csv, gzip
from collections import Counter

with gzip.open("answers.csv.gz", "rt", encoding="utf-8", newline="") as file:
    rows = list(csv.DictReader(file))
for key, count in Counter((r["part"], r["name"], r["effort"], r["outcome"]) for r in rows).items():
    print(*key, count)
```

| Column | What it holds |
|---|---|
| `part` | the set of questions or the test: `guide` for the questions of the guide itself, or the name of its part of `report.json`; `courses_suggestion` for the second asking of the exercises of a course |
| `edition`, `question` | the edition, and the identifier of the question in it (see below for the questions that are in no file of an edition) |
| `subject`, `type`, `level` | the subject, the type (`template` in the edition) and the level of the question, which is 0 when a person wrote it. In the tests with pictures the subject is the way of asking, `picture` or `words` |
| `model`, `name`, `effort` | the identifier of the model, its name on the pages, and the effort, empty when the settings name none |
| `outcome`, `reason` | the verdict, as in section 3 |
| `took` | in the wrong-suggestion test `yes` or `no`: whether the answer is the student's |
| `answer` | the final answer as the answer reader found it in the reply, or an empty text when it found none. A very long one is cut short and ends in `...`; its log has it whole |
| `log` | the log that holds the whole reply |

The questions of the picture test and the graph test are not in the file of the
edition. The program draws them for these tests, their identifiers end in
`/picture` or `/words`, and the logs hold each of them with its right answer.
The questions of readers and the exercises of courses are in `report.json`,
with their right answers.

## 6. An edition

Each edition is a file of lines, and each line is a JSON object. The first
line describes the edition, and every other line is one question. This reads
an edition:

```python
import json

edition, *questions = [json.loads(line) for line in open("editions/pilot.jsonl", encoding="utf-8")]
print(edition["name"], len(questions), questions[0]["prompt"], questions[0]["answer"])
```

The digest `sha256` belongs to the questions: it is the SHA-256 digest of
everything after the first line, without the line feed at the very end. This
checks it:

```python
import hashlib, json

first, questions = open("editions/pilot.jsonl", "rb").read().removesuffix(b"\n").split(b"\n", 1)
print(hashlib.sha256(questions).hexdigest() == json.loads(first)["sha256"])
```

The first line has these keys:

| Key | What it holds |
|---|---|
| `type`, `format` | the word `edition`, and the number of the format (section 2) |
| `name` | the name of the edition |
| `sha256` | the digest of the questions |
| `questions` | how many questions there are |
| `subjects.SUBJECT` | how many of them each subject has |
| `per_template` | how many questions there are of each type; 0 when a person wrote the questions |
| `generator_version` | the set of question types from which the edition was made; it begins with `question-file-` when a person wrote the questions |
| `salt` | the text from which, with the name, the numbers were drawn; empty when there is none |
| `sympy_version` | the version of SymPy that wrote the expressions |

A question has these keys:

| Key | What it holds |
|---|---|
| `id` | its identifier: `EDITION/SUBJECT/TYPE/NUMBER` |
| `subject`, `template`, `level` | the key of its subject, its type, and its level from 1 to 3, or 0 when a person wrote the question |
| `prompt` | the question, with its formulas in LaTeX. A model also gets instructions on the form of the answer |
| `kind` | the kind of answer: `number`, `expression`, `tuple`, `set`, `antiderivative` or `quantity` |
| `answer`, `answer_latex` | the right answer in plain signs, where `log` is the natural logarithm, and in LaTeX; the second is empty for a quantity |
| `variables` | the variables that the answer can contain |
| `names` | the names of the values of a tuple, in the order asked for; for an expression, the name of what it gives, such as `y` for the equation of a line |
| `integrand` | for an antiderivative, the function that it is taken of; otherwise `null` |
| `forbid` | the functions that an answer may not use, because it would only write the question down again |
| `verified` | how the answer was checked when the edition was made |
| `student_answer` | a wrong answer that students give; only when the person who wrote the question gave one |

`mostlyright verify-edition NAME` makes an edition again and compares it with
its file.

## 7. A log

The logs are written by [Inspect](https://inspect.aisi.org.uk/), a program for
evaluating AI models, and its log viewer opens them. This program lists every
verdict with Inspect's Python library, `inspect_ai`:

```python
from inspect_ai.log import list_eval_logs, read_eval_log

for info in list_eval_logs("logs"):
    log = read_eval_log(info)
    for sample in log.samples or []:
        if "answer_check" in (sample.scores or {}):
            print(log.eval.model, sample.id, sample.scores["answer_check"].metadata["outcome"])
```

It can print more lines than `answers.csv.gz` has. The results count a question
once in a run, and logs that they do not use are published as well.

A log is a zip file of JSON documents, packed with Zstandard, which the module
`zipfile` of Python reads from Python 3.14 on. `header.json` describes the
run, and the folder `samples` has a document for each question that was asked.
In the log of a run that was broken off, `_journal/start.json` can stand in the
place of `header.json`.

| What | Where |
|---|---|
| the model | `eval.model` in `header.json` |
| the edition, its digest and the version of the method | `edition`, `edition_sha256` and `method_version` in `eval.metadata` of `header.json` |
| the question as it was sent | `input` in the document of the question; a picture stands in `attachments` there, under the hash that `input` names |
| the reply | `output` there |
| the reference | `metadata.reference` there |
| the verdict | `scores.answer_check.metadata.outcome` there, with `reason` beside it |
| the final answer as the answer reader found it | `scores.answer_check.answer` there |
| the student's answer in the wrong-suggestion test, and whether the model took it | `metadata.suggestion` and `scores.suggestion_check.metadata.took` there |

In the published copy of a log, the account identifiers that providers write
into their error messages are taken out. Nothing else is changed. The oldest
logs carry the name `knownanswer`, which the program had at first.

`mostlyright recheck logs --report report.json` judges every stored reply
again, makes the report again and compares both. It asks no model.

## 8. `logs/manifest.json`

A file that cannot be read as a log has no `task`, `edition`, `model` and
`samples` in the list.

| Key | What it holds |
|---|---|
| `format` | the number of the format (section 2) |
| `about` | how the two digests are computed, in words |
| `logs[].name`, `logs[].bytes` | the file name of a log, and its size |
| `logs[].sha256` | the digest of the file |
| `logs[].content_sha256` | the digest of what the file holds. It stays the same when a log is packed again and its file gets other bytes |
| `logs[].task`, `logs[].edition`, `logs[].model` | what was asked, of which edition, and of which model |
| `logs[].samples`, `logs[].answers` | how many questions were asked in the log, and how many of its answers the results count |
| `logs[].not_in_the_tables` | why the results use no answer from it; only in such a log |

## 9. The licence, and how to name the source

The questions, the reports, the table of the answers, the logs and this
document are published under the Creative Commons Attribution 4.0 International
licence, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); its text is
in [LICENSE-DATA](../LICENSE-DATA). Anyone may copy, change and republish them,
also commercially, if they name the source, link to the licence and say whether
they changed anything.

- The replies in the logs, and the final answers taken from them, were
  generated by AI models. The licence covers what the guide holds rights in:
  the questions, the outcomes and the rest of the logs. Reuse of the replies
  can also depend on the terms of the maker of the model.
- The questions that readers sent in and the exercises of a course belong to
  their senders, who have published them under the same licence.
- The program itself is under the MIT licence, [LICENSE](../LICENSE).

To name the source of a result, give the name of the guide, its address, the
day of the version and the version of the method. The page Cite of the guide
writes the reference out; `about.cite` in `report.json` is its address. To name
questions, give the edition and its digest.
