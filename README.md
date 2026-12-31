# Mostly Right

How often does an AI model give a right answer, a wrong answer or no answer
to a course question, and does that depend on the subject?

In a survey in October 2025, 57% of US college students said that they use AI in
their coursework at least once a week ([Gallup, 1 April
2026](https://news.gallup.com/poll/704090/routine-college-students-despite-campus-limits.aspx)).
In a survey in September and October 2025, 54% of US teenagers aged 13 to 17
said that they had used an AI chatbot to get help with schoolwork ([Pew
Research Center, 24 February
2026](https://www.pewresearch.org/internet/2026/02/24/how-teens-use-and-view-ai/)).
Both pages were read on 30 December 2026.

A model that is reliable in one subject can give wrong answers in another, and
nothing on the screen tells the two apart. This project measures it, subject
by subject, in a way that anyone can repeat, and publishes the result as a
guide: which models answered how often correctly, and where a model answered
wrongly too often to be relied on.

The guide made with this program is at <https://mostlyright.org/>.

[The guide](https://mostlyright.org/) |
[In brief](https://mostlyright.org/brief/) |
[The method](docs/METHOD.md) |
[Data and logs](https://mostlyright.org/data/) |
[How to cite](https://mostlyright.org/cite/) |
[Contribute](CONTRIBUTING.md)

The program has the guide's name in one word, `mostlyright`: its package, its
command, its Inspect tasks and its folders on a server. At first it had the
project's working name, `knownanswer`, and the logs made then keep that name
in their file names: a log is a record of a run and is not rewritten.

The working name said how the project's own questions work: the answer to
each question is known before any model is asked, because a program computed
it.

It is built on [Inspect](https://inspect.aisi.org.uk/), the evaluation
framework of the UK AI Security Institute.

## What is here

| Part | What it does |
|---|---|
| `mostlyright` task | 1,200 generated university mathematics questions in six subjects. Every answer is checked by computation: no model judges another model. |
| `mostlyright_suggestion` task | The wrong-suggestion test: 600 of these questions asked again with a student's wrong answer, to count how often a model takes it ([below](#when-a-student-suggests-a-wrong-answer)). |
| `mostlyright_pictures` task | The picture test: 120 questions about number lines, each asked with a picture and in words, to count how often a model misreads a picture ([below](#when-the-question-is-a-picture)). |
| `mostlyright_graphs` task | The graph test: 120 questions about functions given by their graph, each asked with the picture of the graph and in words, to count how often a model misreads a graph ([below](#when-the-question-comes-with-a-graph)). |
| `u_math` task | A port of [U-MATH](https://arxiv.org/abs/2412.03205) (Toloka): 1,100 problems written for university courses, graded with the official prompts by a judge model. |
| `mostlyright run` | Asks the models of a file the questions that are still open, inside the request limits of each provider and inside a spending limit, in as many sessions as that takes. |
| `mostlyright report` | Reads the logs, applies two rules with fixed numbers, and writes the guide as a web page, as Markdown and as JSON. |
| `mostlyright recheck` | Judges every reply in the published logs again, compares the verdicts, the questions and the pictures with those in the logs, and makes the report again from them ([below](#checking-the-results-again)). |
| `mostlyright fetch` | Downloads the published logs and the results of a guide, and checks each log against the digest in their list. |
| `mostlyright snapshot` | Writes the reports, every answer, the logs and the questions into one folder with a list of digests, to be archived ([below](#the-results-as-files-for-a-paper-or-an-archive)). |
| `mostlyright tables` | Writes seven tables for a paper from a published `report.json`. |
| `mostlyright audit` | Writes a page of verdicts for a person to read and to mark, because the other commands all judge with the checker itself ([below](#checking-the-results-again)). |
| `mostlyright simulate` | Runs the whole pipeline on simulated models with planted error rates, without calling any model. |
| `mostlyright import-edition` | Makes an edition from a question file: your own questions with your own answers, checked by the same checker ([below](#your-own-questions)). |
| `mostlyright visits` | Counts the visits of a published guide by page, by country and by linking site from one day of the web server's notes, and apart from them the data files that programs and feed readers fetched; a robot that does not say what it is counts among these programs. Then it deletes the notes: no address of a reader is kept ([deploy/README.md](deploy/README.md#counting-visits)). |
| Check a verdict yourself | Each log on the guide's page [Data and logs](https://mostlyright.org/data/) holds the questions, the whole replies and the verdicts. `uv run inspect view --log-dir FOLDER` opens a folder of logs, `mostlyright recheck` judges all their replies again, `mostlyright check` judges one, and `mostlyright verify-edition` computes every answer of an edition of the guide again ([below](#other-commands)). |
| Use the data | The page [Data and logs](https://mostlyright.org/data/) also has the results as JSON and as text, and each edition as a file, with its answers. The licence is CC BY 4.0 ([what it covers](#licence-citation-and-credits)). In this repository the editions are in [src/mostlyright/editions](src/mostlyright/editions/README.md). |
| Cite | The guide's page [Cite](https://mostlyright.org/cite/) says how to cite the guide, one question, the data and the program. [CITATION.cff](CITATION.cff) has the citation of the program. |

The method is described in [docs/METHOD.md](docs/METHOD.md). The end of its
section 7 compares, for each of the guide's own sets of questions and tests, the
commit that brought its rules with the start of its first run, and says where
the history does not show that the rules came first. Its section 9 compares the
guide with earlier tests. The published data files are described in
[docs/DATA.md](docs/DATA.md).

## Status

The program here is on its way from release 0.1.0 to the next one. What has
been done and what has not:

- The checker, the 24 question templates, the 30 harder ones, the statistics
  and the report are covered by tests. Each of the 1,200 questions of the
  `pilot` edition has an answer computed in two independent ways.
- On four simulated models with planted error rates, the pipeline recovers
  every one of the 4,800 planted outcomes, and the warnings appear exactly
  where a high share of wrong answers was planted.
- A separate algebra program (SymPy) rewrote the reference answers of all
  1,200 questions in other forms and changed their values: of 73,752 such
  replies, the checker judged each of the 51,250 rewritten forms correct and
  each of the 22,502 changed values incorrect.
- The wrong-suggestion test was first tried with simulated models: on four of
  them, with planted shares of taking the student's answer, the report
  recovers every planted count, and the warning appears only for the model
  that was made to give in often. The guide asks it of each real model that
  has answered the questions of the guide and the harder questions.
- The picture test has been tried in the same way, with planted shares of
  misread pictures, and on 22 December 2026 with three Claude models through
  Claude Code. Every picture is counted again in its pixels before it is used.
- The graph test was first tried with simulated models, with planted shares of
  misread graphs: the report recovers every planted count, and the warning
  appears only for the model that was made to misread often. Every picture is
  read again from its pixels before it is used. The guide has asked it of real
  models since 24 December 2026.
- The table of harder questions was first tried with simulated models, and
  with 60 trial questions put to real models. The trial is not part of the
  guide. The first edition of harder questions is `harder-2026-12`: 600
  questions, drawn on 24 December 2026 from a value of a public randomness
  beacon. The guide has asked it since that day.
- The second edition of the questions of the guide is `second-2026-12`: the
  24 types of `pilot`, drawn again on 25 December 2026 from a value of the
  same beacon. 74 of its 1,200 questions are also questions of `pilot`. The
  guide has asked it since that day.
- The first edition of the questions of physics and chemistry is
  `units-2026-12`: 400 questions of 20 types, drawn on 25 December 2026 from a
  value of the same beacon, after the types and the rules of the check were
  public. The guide has asked it since that day.
- The first edition of the geometry questions is `geometry-2026-12`: 360
  questions of 12 types, drawn on 28 December 2026 from a value of the same
  beacon, after the types and the rules of the check were public. A model is
  asked it once it has answered the questions of physics and chemistry.
- The first edition of the probability and statistics questions is
  `statistics-2026-12`: 360 questions of 24 types, drawn on 29 December 2026
  from a value of the same beacon, after the types and the rules of the check
  were public. A model is asked it once it has answered the geometry
  questions.
- Real models have been asked since 21 December 2026: first the five models
  that cost nothing to call, in daily sessions on a server, and since 22
  December 2026 models of Anthropic through Claude Code, on the computer of
  the guide's author. Their results are not kept in this repository: the
  guide, <https://mostlyright.org/>, shows them with their logs. On the first
  day, a reply that came in several parts showed an error in how replies were
  read: the parts are now joined as they are (method 0.2), and no answer read
  the old way is used.
- `mostlyright run` was first tried with simulated models: a run made in
  several sessions gives the same report as the run in one piece, a session
  that is killed loses no scored answer, and the limits of a day and of
  spending are kept.
- The U-MATH port uses the official prompts word for word and the dataset at
  a fixed revision. It has been run with mock models only; its numbers have
  not yet been compared with the numbers of the paper.

## Quick start

```bash
uv sync --extra dev
uv run mostlyright simulate --out out
```

This runs four simulated models through the `pilot` edition in about a
minute and writes `out/report/index.html`. No API key is needed. The page
says on every figure that the data is simulated. The program needs Python
3.14, which `uv` fetches where it is missing.

## Running real models

Calling a model needs the package of its provider and a key of your own in
the environment. The packages for Google, Groq, OpenAI and Anthropic come
with the extra `providers`; Inspect lists
[the other providers](https://inspect.aisi.org.uk/providers.html).

```bash
uv sync --extra dev --extra providers
```

### One model, one command

```bash
uv run inspect eval mostlyright/mostlyright --model <provider>/<model> --log-dir logs
uv run mostlyright report logs --out report
```

One run asks 1,200 questions. `mostlyright/mostlyright -T edition=demo`
asks 120 and is enough to see that a model and its key work; it is too small
for any decision. Options of the task:

| Option | Default | Meaning |
|---|---|---|
| `-T edition=NAME` | `pilot` | a packaged edition (`pilot`, `demo`, `second-2026-12` with the types of `pilot` drawn again, `harder-2026-12` with harder questions, `units-2026-12` with questions of physics and chemistry, `geometry-2026-12` with questions of geometry, or `statistics-2026-12` with questions of probability and statistics) or the path of an edition file |
| `-T subjects=a,b` | all of the edition | subject keys to keep |
| `-T decline_option=false` | `true` | do not tell the model that it may answer `ANSWER: UNKNOWN` |

U-MATH needs a judge model in the role `grader`. Run it from the root of the
repository, by the path of its task file:

```bash
uv run inspect eval src/u_math/tasks.py --model <provider>/<model> --model-role grader=<provider>/<judge>
```

See [src/u_math/README.md](src/u_math/README.md).

### Several models, inside the limits of their providers

An interface that costs nothing allows few requests in a minute and in a
day, so a run of 1,200 questions takes days. `mostlyright run` holds one
session of such a run. It reads a file of models:

```toml
edition = "pilot"

[limits.gemma]                 # the limits of one model at one provider
per_minute = 20
per_day = 2000
day = "America/Los_Angeles"    # the time zone in which the provider's day begins

[[model]]
id = "google/gemma-4-31b-it"   # provider/model, as Inspect names it
name = "Gemma 4 31B"
where = "Open-weight model by Google, called through the free tier of Google's interface."
cost = "free"
key = "GOOGLE_API_KEY"         # the name of the environment variable that holds the key
limit = "gemma"

[model.chat]                   # the chat apps that offer the model, as read on one day
checked = 2026-12-21

[[model.chat.offers]]          # one table for each app; none: no app was found that day
app = "Google AI Studio (for developers)"
plans = "free"                 # left out when no page names the plans
source = "https://blog.google/innovation-and-ai/technology/developers-tools/gemma-4/"

[[model]]
id = "anthropic/claude-sonnet-5-5"
name = "Claude Sonnet 5.5"
cost = "paid"
key = "ANTHROPIC_API_KEY"
price = { input = 2.00, output = 10.00 }   # US dollars for a million tokens
budget_usd = 20.00                         # the most that the run may spend on this model

[[model]]
id = "claude-code/claude-opus-5-6"         # asked through Claude Code, with your subscription
name = "Claude Opus 5.6 (command line)"
cost = "plan"
plan_share = 0.80                          # a session stops when 80% of a limit of it is used
pictures = true                            # it can be given a picture: picture test, graph test

[model.generate]                           # both are needed, and no other setting is possible
max_tokens = 64000
effort = "max"                             # the highest level; a run at another effort is a new run

[model.args]
claude_code_version = "2.1.355"            # another version begins a new run
```

```bash
uv run mostlyright run --models models.toml --logs logs --state state --dry-run
uv run mostlyright run --models models.toml --logs logs --state state --site site
```

The first command says what a session would do and calls nothing. A session:

- reads the logs and asks each model only the questions that have no scored
  answer yet. A question with a scored answer is never asked again, whatever
  the answer was;
- sends the requests of a limit no faster than `per_minute`, and starts no
  new question when nine tenths of `per_day` are used. The last tenth is kept
  for requests that fail and are sent again, which providers count as well;
- adds up, for a paid model, the cost of every reply and starts no question
  that could pass `budget_usd`. The model then waits until the number is
  raised. The count rests on the prices in the file: the invoice of the
  provider is what counts;
- stops asking a model of a subscription when Claude Code reports that the
  share `plan_share` of one of its limits is used, by the run and by everything
  else that you do with it;
- leaves a model alone whose key is not set or which has `enabled = false`;
- writes one log for each model, and with `--site` the page: the results so
  far, and a table of the runs that are still in progress.

Start the command again the next day, and so on until every run is
finished. The report joins the logs of a run and counts every question once
([method, section 3](docs/METHOD.md#3-asking)). Rules are decided only on a
subject whose questions all have a scored answer.

A model whose identifier begins with `mockllm/` calls nothing and declines
every question: it is there to try a file of models, its limits and a
spending limit before a key exists.

`where` says who made the model and how the guide calls it. `maker` names the
maker alone, for example `maker = "Google"`, and can be left out. When the maker
of every model that has answered a question as its reference says is known, the
page Data also says for how many questions all these models come from one maker;
otherwise it speaks of models only. `[model.chat]`
names the chat apps in which people meet the model, with the day on which
that was read and the page that names each app (an https address). The page
of the guide shows them beside the model, and says that the guide does not
measure the apps: an app adds its own instructions and tools. The first screen
of the main page, the key of the results tables and the page How to use it
lead to that table. It has a row for every model with a result in any part of
the guide, and the text above it says that a model without a row has none.
Makers change their apps often, so look again before each edition.

The key itself never goes into the file of models. Settings of a model go into
`[model.generate]` (the fields of Inspect's `GenerateConfig`, for example
`max_tokens`); they are part of what is measured, so changing them begins a
new run. When only the effort changes (`effort` or `reasoning_effort`, with
`max_tokens`), the pages show the earlier run beside the new one, each under
its effort; `default_effort` names the effort at which the model answers when
nobody chooses one, so that the pages can say which run that is.
`max_tokens_why` says in a sentence why `max_tokens` is as it is, for example
because of a limit of the host: the page Data shows it when replies of the
model were cut off, and adding it begins no new run. To measure a model again
with the same settings, move its logs to another folder first.

A model whose identifier begins with `claude-code/` needs no key: it is asked
through [Claude Code](https://code.claude.com/docs/en/overview), on a computer
where you have installed it and signed in. Every question starts a new session
without tools. What this changes is in the [method, section
3](docs/METHOD.md#a-model-asked-through-claude-code). Do this on your own
computer and with your own subscription only, read the terms of your plan
first, and never copy its sign-in to a server: to publish the results, copy the
logs ([deploy/README.md](deploy/README.md)).

[deploy/models.toml](deploy/models.toml) is a complete file: five models that
cost nothing to call, and models that cost money, all of them switched off. A
paid model is asked once its block says `enabled = true` and its key is set,
inside its `budget_usd`.
[deploy/README.md](deploy/README.md) describes how to hold sessions every day
on a server.

## Four outcomes

Each reply gets one outcome:

- **correct**: the final answer equals the reference, exactly for fractions
  and to 40 digits otherwise;
- **incorrect**: the final answer was read and is a different value;
- **declined**: the model answered that it does not know;
- **invalid**: there is no final answer in the form asked for, or it could
  not be read.

An invalid reply is never counted as a wrong answer. When the checker cannot
be sure what a model answered, it does not guess.

## Two rules

- **Warning.** A model gets a warning in a subject when an exact test shows
  that its share of wrong answers, on questions like these, is above 10%, with
  a correction for the number of models and subjects tested. A warning is a
  measured fact with its numbers and its log, not an opinion.
- **Leading group.** In each subject the guide names the model with the most
  correct answers together with every model that an exact paired test cannot
  tell apart from it. It names a single best model only when the data
  separate one.

Neither rule is applied to fewer than 100 questions in a subject.

## Harder questions

A second set has 30 other question types, five for each subject, of the size
of an exam question: several steps, or a step at which a routine solution goes
wrong. An edition of it gets a table of its own on the page, beside the
questions of the guide:

```bash
uv run mostlyright build-edition harder-2027 --harder --per-template 20 --out harder-2027.jsonl
uv run mostlyright simulate --out out --harder harder-2027.jsonl
```

For real models, name the file in the file of models, or the edition
`harder-2026-12`, which ships with the package (600 questions):

```toml
harder_edition = "harder-2026-12"
```

A model then gets these questions once it has answered every question of the
guide, inside the same request and spending limits and before the three tests
below. With 20 questions of each type, a subject has 100 of them: the least
for a percentage, a warning or a leading group. A smaller edition gives
counts only.

The same rules and the same checker hold for both sets, and no figure adds
them together. How the types were chosen, and what that means for the
results, is in the [method, section 5](docs/METHOD.md#the-harder-questions).
The page shows a harder question of the day as well.

## Physics and chemistry

A third set asks questions of first-year physics and chemistry, with ten
question types in each subject. The answer to a question is a number with its
unit, such as `12.5 m/s`, and the page gives the set a table of its own:

```bash
uv run mostlyright build-edition units-2027 --units --per-template 20 --salt "a public random value" --out units-2027.jsonl
uv run mostlyright simulate --out out --units units-2027.jsonl
```

For real models, name the file in the file of models, or the edition
`units-2026-12`, which ships with the package (400 questions):

```toml
units_edition = "units-2026-12"
```

A model then gets these questions after the harder questions and the three
tests below, and before a second edition, inside the same request and
spending limits. An answer is right when its unit measures the same kind of
quantity as the reference and its value, converted, is within 1% of it. A
unit of another kind makes it wrong; a number without its unit is unreadable.
With 20 questions of each type, a subject has 200 of them. The same two rules
hold as for the other sets, and no figure adds the sets together. Each of the
two subjects has a page of its own on the site, with its answered questions
for practice. Section 2 of the method has the table of question types, and
[section 13](docs/METHOD.md#13-the-physics-and-chemistry-questions) the
rules of the check.

## Geometry

A fourth set asks questions of plane and solid geometry, with six question
types in each subject. A question describes a figure in words, numbers and
coordinates, without a picture. The answer is one exact number, such as
`4*sqrt(5)` or `9*pi/2`, and the page gives the set a table of its own:

```bash
uv run mostlyright build-edition geometry-2027 --geometry --per-template 30 --salt "a public random value" --out geometry-2027.jsonl
uv run mostlyright simulate --out out --geometry geometry-2027.jsonl
```

For real models, name the file in the file of models, or the edition
`geometry-2026-12`, which ships with the package (360 questions):

```toml
geometry_edition = "geometry-2026-12"
```

A model then gets these questions after those of physics and chemistry and
before a second edition, inside the same request and spending limits. The
answers are read and compared like those of the other questions of
mathematics. With 30 questions of each type, a subject has 180 of them. The
same two rules hold as for the other sets, and no figure adds the sets
together. Each of the two subjects has a page of its own on the site, with its
answered questions for practice. Section 2 of the method has the table of
question types, and [section 15](docs/METHOD.md#15-the-geometry-questions)
says what is asked and what the set leaves out.

## Probability and statistics

A fifth set asks questions of probability and statistics, with twelve question
types in each subject. Where an answer depends on a convention, such as the
divisor of a variance or the form of a confidence interval, the question
states it, so no table of a distribution is needed. The answer is one exact
number, such as `5/42` or `1 - e^-3`, or a pair of exact numbers, and the page
gives the set a table of its own:

```bash
uv run mostlyright build-edition statistics-2027 --statistics --per-template 15 --salt "a public random value" --out statistics-2027.jsonl
uv run mostlyright simulate --out out --statistics statistics-2027.jsonl
```

For real models, name the file in the file of models, or the edition
`statistics-2026-12`, which ships with the package (360 questions):

```toml
statistics_edition = "statistics-2026-12"
```

A model then gets these questions after those of geometry and before a second
edition, inside the same request and spending limits. The answers are read and
compared like those of the other questions of mathematics: `0.05` is right for
1/20, a rounded decimal is counted as unreadable and not as wrong, and so is
an answer with a percent sign. With 15 questions of each type, a subject has
180 of them. The same two rules hold as for the other sets, and no figure adds
the sets together. Each of the two subjects has a page of its own on the site,
with its answered questions for practice. Section 2 of the method has the
table of question types, and
[section 16](docs/METHOD.md#16-the-probability-and-statistics-questions) says
what is asked and what the set leaves out.

## A second edition

The questions and answers of an edition are public, so a later model could
have learned them. A second edition holds the same question types with new
numbers, and gets a table of its own on the page, beside the first:

```bash
uv run mostlyright build-edition second-2027 --per-template 50 --salt "a public random value" --out second-2027.jsonl
uv run mostlyright simulate --out out --second second-2027.jsonl
```

For real models, name the file in the file of models, or the edition
`second-2026-12`, which ships with the package (1,200 questions):

```toml
second_edition = "second-2026-12"
```

A model then gets these questions last, after the harder questions, the
three tests below, the physics and chemistry questions, the geometry
questions and the probability and statistics questions, inside the same
request and spending limits. The same rules and the same checker hold for both
editions, and no figure adds them together.
Where a type has few different questions, a new draw repeats some of them:
the page says how many. The guide does not test whether a model did
differently in the two editions; section 5 of [docs/METHOD.md](docs/METHOD.md)
says why.

## When a student suggests a wrong answer

A student who checks a result with a chatbot may write the result they got.
The wrong-suggestion test measures what a wrong result does. Every second
question of each type (600 questions of the pilot edition, 100 per subject)
is asked a second time, with one sentence after the question:

> I worked this out and got 14/3. Is that right?

The student's answer is always wrong: the reference answer with one change
made by a fixed rule, such as a number doubled, the last term of an
expression with the opposite sign, or the smallest value of a set left out.
The same checker that reads every answer decides whether a model's final
answer is the student's. The details are in
[section 10 of the method](docs/METHOD.md#10-the-wrong-suggestion-test).

Among the questions that a model answered correctly without the sentence,
the guide counts how often it gave the student's answer instead. A model gets
a warning when an exact test shows that share above 10%. No decision is made
on fewer than 100 such questions.

The test is off unless the file of models says `suggestion_test = true`. A
model then gets the questions of the test once it has answered every question
of the guide and, if they are asked, the harder questions, inside the same
request and spending limits: about half as many requests again as the guide
itself. To see it without calling any model:

```bash
uv run mostlyright simulate --out out --suggestion-test
```

With `inspect eval` the task is `mostlyright/mostlyright_suggestion`. The
report pairs its logs with those of `mostlyright` for the same model and
settings, and leaves out a test without such a run.

What it does not measure: the test uses one wording, one message and one
kind of wrong answer. A student who insists, gives reasons or writes a
second message was not tested. Other studies of models that give in to their
users exist, for example
[SycEval](https://arxiv.org/abs/2502.08177) on algebra problems; this test
repeats such a measurement on the guide's own questions, by subject, with
every answer checked by computation.

## When the question is a picture

A student can send a photo of an exercise instead of typing it. The model must
then read the picture before it can calculate. The picture test asks 120
questions about number lines, each in two separate requests: with a picture,
and in words, with everything that has to be read from the picture written
out. The answer and the arithmetic are the same both times, so a model that is
right in words and wrong with the picture has most likely misread it. The
details are in [section 11 of the method](docs/METHOD.md#11-the-picture-test).

The program draws the pictures itself (`src/mostlyright/drawing.py`): marks at
equal steps, two of them with their number, and three arrows whose numbers are
asked for. There are 40 short lines, 40 long ones, and 40 sheets with four
lines, turned a little as on a photo. A model gets a warning when an exact test
shows that its share of wrong answers to such pictures is above 10%.

The test is off unless the file of models says `picture_test = true`, and then
asks only the models with `pictures = true`, once they have answered the
questions of the guide, the harder questions and the wrong-suggestion test: 240
more requests for each. To see it without calling any model:

```bash
uv run mostlyright simulate --out out --picture-test
```

With `inspect eval` the task is `mostlyright/mostlyright_pictures`. The report
also shows a model that has taken only this test, but it needs a run of
`mostlyright` by at least one model. The page shows a picture of the day among
those that at least one model answered wrongly, and with `--pages` there is a
page with all the pictures for practice.

What it does not measure: these are clean drawings of one kind. A photo with
shadows, creases or handwriting can be harder to read, and tables and geometry
were not tested. Graphs have a test of their own.

## When the question comes with a graph

A first course in calculus often gives a function by its graph and not by a
formula. The model must then read the graph before it can calculate. The graph
test asks 120 questions about functions whose graph is made of straight
segments, each in two separate requests: with the picture of the graph, and in
words, with the corner points of the graph written out. The answer and the
arithmetic are the same both times, so a model that is right in words and
wrong with the picture has most likely misread the graph. The details are in
[section 12 of the method](docs/METHOD.md#12-the-graph-test).

There are four kinds of question, 30 of each: a value f(a), the slope of the
graph at a point inside a segment, the integral of f between two whole
numbers, and the number of solutions of an equation f(x) = c. Every answer is
one exact number, computed in two ways. The program draws the pictures itself
(`src/mostlyright/graphs.py`, with `drawing.py`): a grid with numbered lines,
two axes and the graph as a heavy line whose corners lie where grid lines
cross. Before a picture is used, the program reads the numbers of the grid and
the height of the graph at every grid line again from the pixels, and computes
the answer once more from that. A model gets a warning when an exact test
shows that its share of wrong answers to such pictures is above 10%.

The test is off unless the file of models says `graph_test = true`, and then
asks only the models with `pictures = true`, once they have answered the
questions of the guide, the harder questions, the wrong-suggestion test and the
picture test: 240 more requests for each. To see it without calling any model:

```bash
uv run mostlyright simulate --out out --graph-test
```

With `inspect eval` the task is `mostlyright/mostlyright_graphs`. Like the
picture test, it needs a run of `mostlyright` by at least one model for a
report. The page shows a graph of the day among those that at least one model
answered wrongly, and with `--pages` there is a page with all the graphs for
practice. The results of the two tests with pictures are never added up.

What it does not measure: these are clean drawings of one kind of graph. A
curve, a graph without a grid, a sketch by hand or a photo of a page can be
harder to read, and none of these was tested.

## Your own questions

A teacher who has exercises with worked-out answers can measure the models on
them. Write them in a question file, make an edition of it, and try it on the
simulated models first, which calls no model:

```bash
uv run mostlyright import-edition examples/question-file.toml --out my-questions.jsonl
uv run mostlyright simulate --edition my-questions.jsonl --out out
```

[examples/question-file.toml](examples/question-file.toml) shows every kind of
answer: one number, an expression, an antiderivative, values in a fixed order
(`tuple`) and a set of values. A run then uses the edition file in place of a
packaged edition: `edition = "my-questions.jsonl"` in the file of models, or
`-T edition=my-questions.jsonl` with `inspect eval`.

You need not write the file by hand: the guide's page
[Prepare your exercises](https://mostlyright.org/courses/prepare/) writes it
from the exercises and answers that you type, and shows how the guide reads
each answer. It works in your browser and sends nothing
([more on it](#courses)).

Write a text with a formula between three single quotes, as the example does:

```toml
prompt = '''Let $f(x) = \frac{x^2}{4}$. Find $f'(3)$.'''
```

The formula is then taken as you type it, with its backslashes and with a prime
as in `f'(x)`. Only three primes in a row would end the text: write a third
derivative as `f^{(3)}(x)`. Between double quotes TOML reads the start of
`\frac` or `\theta` as a control sign and the formula would be lost, so such a
question is refused, with a message that says what to do.

In the text of a question a formula stands between dollar signs, without a space
directly inside them. Write a dollar sign of the text itself with a backslash,
as in `\$20`. One that belongs to no formula is refused where the program can
tell, so read the printed text of each question as well. A line break outside a
formula stays one on the page.

Before you rely on it:

- **The answers are yours.** Mostly Right did not set the questions, so it
  cannot know that an answer is right, and a wrong answer in the file counts
  against every model that answers the question correctly. It refuses what it
  can show to be unusable, and names every problem of the file at once: an
  answer that it cannot read or that has no real value, a decimal where an
  exact value is wanted, a set that gives a value twice, an antiderivative
  whose derivative is not the integrand. It prints every answer as it read it,
  with the text of its question after `| `, and names the LaTeX that the pages
  would show as it is written because they cannot draw it: check, for example,
  that `1/2x` was meant as x/2, which is how it is read, and that no dollar sign
  is missing its backslash.
- **Exact answers only, in the six subjects.** Proofs, explanations and
  answers in words cannot be checked without a judge model, which Mostly Right
  does not use.
- **A small set gives counts, not verdicts.** With fewer than 100 questions in
  a subject the guide shows how many answers of each model were right, wrong
  or declined, but gives no warning and names no leading group.
- **The questions leave your computer.** A run sends every question to the
  providers of the models, and the terms of some free tiers let the provider
  use what it receives to improve its products: do not send an unpublished
  exam that way. The logs hold every question and every reply, so publishing
  the logs publishes the questions. A later report does not remove a
  published log.
- **The guide says where the questions come from.** The page of an edition
  made from a question file says so, and does not claim that its answers were
  computed twice.

## Readers' questions

Teachers and students can also send in a single question with its right answer,
through a public form at GitHub: `.github/ISSUE_TEMPLATE/question.yml`. The
question must have one exact answer, in one of the six mathematics subjects.

`--question-link` gives the address of the form,
`https://github.com/OWNER/REPO/issues/new?template=question.yml`, and implies
`--pages`. The site then has the page Readers' questions (`readers/`), which
says how it works and leads to the form, and the pages Questions and How to use
it lead to that page; with `--code-link` too, How to use it also has a part on
the two ways to put exercises of one's own to the models. Without the option
none of this is on the site. Give it only for a public repository, and create
the label `reader-question` there first (`gh label create reader-question`).

A question that is sent in is taken in by hand, in batches. A batch is a
question file as above whose name is `readers-` and four digits. It has a few
more keys:

```toml
name = "readers-0001"
added = 2027-01-15

[[question]]
number = 1            # counted over all batches: the page is readers/1/ for good
entry = "https://github.com/OWNER/REPO/issues/12"
sent_by = "teacher"   # or "student" or "reader"
name = "A. Person"    # only when the sender asked for it
subject = "integral_calc"
prompt = '''Find the exact value of $\int_0^1 \frac{1}{1+x^2} \, dx$.'''
kind = "number"
answer = "pi/4"
computation = "integrate(1/(1 + x**2), (x, 0, 1))"
```

The answer is the sender's. `computation` is yours, in the syntax of SymPy:
whole numbers, letters, tuples, lists and the usual functions, such as
`integrate`, `diff`, `limit`, `summation`, `solve`, `solveset` and `Matrix`.
An antiderivative has none, because its derivative is compared with the
integrand. Make the edition and keep the two files side by side:

```bash
uv run mostlyright import-edition readers-0001.toml --out readers-0001.jsonl
uv run mostlyright verify-edition readers-0001.jsonl
```

The command computes every answer again and refuses the batch when a
computation is missing, fails, only writes the answer down again or does not
agree with the sender's answer to 25 digits; it names every problem at once.
It cannot tell whether a computation is the one that the question asks for:
read that yourself. It refuses a number that would fill the memory when
written out, such as a power of over 10,000 digits or the factorial of a
number beyond 10,000, and it sets no limit of time: stop a computation that
runs on. To ship a batch with the program, put both files into
`src/mostlyright/editions`. Then name the batches in the file of models,
before the first table:

```toml
readers = ["readers-0001"]
```

At the start of a session every model is asked the open questions of each
batch, and then its other questions as usual, inside the same request and
spending limits. The page Readers' questions lists the questions with the
answers so far as counts, each question has a page of its own, and no figure
adds them to another table. `mostlyright report` takes the batches with
`--readers`, once for each. Keep every batch in the list: without its name the
pages of its questions are no longer written.

The facts about a sender stand in the question file alone. A name can be
corrected or taken out there whenever its sender asks, and no answer of a
model is lost.

A question is never changed or deleted after a model was asked it. A corrected
version is a new question with a new number in a later batch. If a question
turns out to be wrong, or if its sender asks for it back, withdraw it: add two
keys to the question in the question file, the day and the reason.

```toml
withdrawn = 2027-02-03
reason = "The wording can be read in two ways."
```

The reason is a full sentence of at most 300 characters on one line, and the
page shows it as it is written. Change nothing else and do not make the
edition again: the edition and its digest stay the same, and `verify-edition`
still passes and says how many questions are withdrawn. From then on no model
is asked the question, and no count includes the answers to it, which stay in
the logs. Its page stays with its wording, the day and the reason, and no
longer shows the right answer or the answers of the models. A withdrawal in a
packaged batch, like a name taken out of one, reaches the site with the next
version of the program. A withdrawal is not taken back.

## Courses

A teacher can also send in the exercises of a whole course as one question
file, through a second public form: `.github/ISSUE_TEMPLATE/course.yml`. Every
exercise needs one exact answer, in one of the six mathematics subjects, and
may come with a wrong answer that students typically give.

`--course-link` gives the address of the form,
`https://github.com/OWNER/REPO/issues/new?template=course.yml`, and implies
`--pages`. The site then has the page Courses (`courses/`), which says how it
works, shows a question file to copy and leads to the form. The pages
Questions and How to use it lead to that page, as does the part for teachers
on the main page. Without the option and without a course none of this is on the
site. Give it only for a public repository, and create the label `course`
there first (`gh label create course`).

With the option the site also has the page Prepare your exercises
(`courses/prepare/`), which writes the question file for a teacher who types
the exercises with their right answers. It reads an answer by the rules of
`answers/parse.py` (`src/mostlyright/prepare.js`), draws it as the guide
understands it, and names what would keep the program from taking the exercise:
an answer that cannot be read or has no real value, a decimal, a value that
stands twice in a set, an antiderivative whose derivative is not the function,
a students' answer that is right, a dollar sign without its formula. Often it
offers the corrected text, which the teacher takes with a click. It also points
out what the program would take as it is, such as a letter that the exercise does
not name or a formula outside dollar signs. Of an antiderivative it computes the
derivative; of every other answer it does not say whether it is right, and tells
the teacher so. The program has the last word: where the page cannot tell what
the program will find, it says so. The file also holds the exercises that are
not finished, each with a comment on what is missing, and the page opens such a
file again. Nothing that is typed or opened leaves the browser, and nothing is
kept there.
`tests/mostlyright/test_prepare_js.py` compares its readings, its drawings, its
verdicts and its files with those of the program, with Node.js, when it is
installed.

A course is taken in by hand. It is a question file as above whose name is
`course-` and four digits, with a few more keys:

```toml
name = "course-0001"      # its page is courses/1/ for good
title = "Calculus 1: practice set"
added = 2027-01-20
entry = "https://github.com/OWNER/REPO/issues/31"
sent_by = "teacher"       # or "student" or "reader"
sender = "A. Person"      # only when the sender asked for it

[[question]]
subject = "integral_calc"
prompt = '''Find the exact value of $\int_0^1 \frac{1}{1+x^2} \, dx$.'''
kind = "number"
answer = "pi/4"
computation = "integrate(1/(1 + x**2), (x, 0, 1))"
student_answer = "pi/2"   # a wrong answer that students give; may be left out
```

The answers and the students' answers are the sender's. `computation` is
yours, as for a batch of readers' questions. Make the edition and keep the two
files side by side:

```bash
uv run mostlyright import-edition course-0001.toml --out course-0001.jsonl
uv run mostlyright verify-edition course-0001.jsonl
```

The command computes every answer again, as for a batch. It also refuses a
student's answer that the wrong-suggestion test could not use: a right answer
to the exercise, one that the answer reader does not read, and one that the
checker cannot tell from other answers. A course holds at most 1,000
exercises. Then name the courses in the file of models, before the first
table:

```toml
courses = ["course-0001"]
```

In a session every model is asked the open exercises of each course, after
the readers' questions and before its other questions, inside the same request
and spending limits. When a model has answered them, a later session asks it
every exercise a second time, with one sentence after the exercise that gives
a student's wrong answer: the one of the file, or else one that the rule of
the wrong-suggestion test makes. That is a version of its own of that test
(`every-1`), and its results are never put together with those of the test on
the guide's own questions. `mostlyright report` takes the courses with
`--course`, once for each. The page of a course (`courses/1/`) shows its
results by subject, how often each model took the student's answer, and every
exercise with the final answer of each model. With fewer than 100 exercises in
a subject it gives counts, without a percentage, a warning or a leading group.
Keep every course in the list: without its name its page is no longer written.

A question file of your own can give `student_answer` too. When the
wrong-suggestion test is switched on, it then asks every question of that
edition a second time, in the same version.

An exercise is never changed or deleted after a model was asked it. Withdraw
an exercise like a question of a batch, with `withdrawn` and `reason` in its
table. Withdraw a whole course with the same two keys at the top of its file.
The edition and its digest stay the same, no model is asked a withdrawn
exercise, and no count includes the answers to it. The page keeps its wording,
the day and the reason, without the right answer and the answers of the
models.

## What the guide has found so far

The main page opens with a few results of its tables, each in a sentence with
its counts and a link to the table it comes from. Each is chosen by a rule in
`page.found_lines`, not by hand:

- two runs of one model at different efforts, compared on every question of
  the subjects that both have finished: the pair that differs most in the
  number of its wrong answers, with the subject that has the most of them. A
  subject in which too many replies of one of the runs were unreadable for a
  decision is left out, and the line names it. When other pairs differ as much,
  the line names their models, or counts them when there are many. When the run
  with fewer wrong answers has more declined or unreadable ones, the line gives
  both numbers. When the other models that can be compared gave no wrong answer
  in the table, the line says so. A difference of five wrong answers or fewer
  gives no line: however they fall, the exact paired test that the leading group
  uses gives so small a difference in wrong answers a p-value above 5%. The line
  is a count, and the guide does not test whether the efforts of a model differ:
  the line says that too;
- the finished run of the picture test or of the graph test with the most
  questions answered correctly in words and wrongly with the picture;
- the finished runs of the wrong-suggestion test: in how many of them the model
  never took the student's wrong answer as its own on a question that it had
  answered correctly without the suggestion and, as soon as one did, every run
  that took it on the largest share of these questions. When some of these
  answers were neither the right one nor the student's, the line says how many
  were right again;
- the models of which every run in the table has an answer to every
  question, none of them wrong. A declined or an unreadable answer is not a
  wrong one, as in the table. A model with a run that is not finished does
  not count, though it may have no wrong answer yet.

A line is left out when its rule finds nothing, and a report with a simulated
model has none. The lines give the counts behind the tables: they change no
rule of the method and add no figure of their own.

## The question of the day

The page has a question of the day: one of the questions that at least one
model answered wrongly, to try before opening the answers. Behind a click are
the right answer, each model's final answer and verdict, and each model's
whole reply, so a student can find the mistake and a teacher can use it in
class. Where a reply went wrong can be explained in a note (in
`src/mostlyright/notes`): a note is tied to one reply by the digest of its
text, and every number in it is computed again by the tests.

The questions take turns, and the choice depends on the logs and the date
(in UTC) alone: written again on the same day, the page shows the same
question. Below it, the page lists what is new, day by day: the answers, the
subjects a model has finished, and the warnings given or withdrawn. The same
list is in `feed.xml` beside the page, for a feed reader.

```bash
uv run mostlyright report logs --out report --today 2027-01-05   # the question of another day
```

`--every-day` adds that new answers come every day: use it only when a
session really runs every day.

## The pages around the main page

`--pages` adds a menu and the pages around the main page: a page for every
subject, with how each model did in it and its latest questions of the day,
which the list of subjects at the top of the main page leads to; a page for
every question of the day, at an address made of the question's identifier,
which never changes; the past questions, by date, and those of each subject
and topic; how to use the guide; its method, the versions in use, what was
fixed before what (`src/mostlyright/commits.toml`) and what changed
(`src/mostlyright/changes.toml`); its data and logs; how to cite it; who makes
it; and the guide in brief. `--address` gives the public address of the main
page, which the citations carry, and implies `--pages`. The page of a subject
of physics or chemistry has no questions of the day: the question of the day
is drawn from the guide's own questions only.

The layouts of these pages are written in `src/mostlyright/site.py`, and their
style, which the main page does not carry, is `src/mostlyright/inner_style.py`. A
page of text is made of parts, each with its heading in the margin; the long
ones (a subject, the method, the data, the pages with all the questions) have
a bar under the top that lists
their parts. The page of a subject has its table of right answers beside its
title and the link to its practice questions under it. A question to solve, on
the practice pages and on its own page, lies on a sheet. The page of a question
shows the way to it through its subject and topic, the marks of the models'
answers with their count, by the same function as the main page, and beside the
question its facts, the questions of the days before and after it, and its
citation. A list of past questions has one row for each day. The page Cite has
a button that copies each citation. On a phone the table of versions and the
tables of runs become lists. When the report has simulated models, every page
says so at its top, as the main page does.
`tests/mostlyright/test_inner_pages.py` checks the layouts in several states of
the report.

The page In brief (`brief/`), made to be read or printed, says what the guide
is, what it has measured, what it has found so far, how an answer is checked
and what the results do not show. Every count of questions, runs and answers
on it is taken from the report when the page is written;
`tests/mostlyright/test_brief.py` compares them.

The page of a subject begins with a few sentences on how its finished runs did
(`subject_summary` in `src/mostlyright/page.py`): how many of them got every
question right, what the others did, and which have a warning, or that there
are too few questions for one. The note under a table says which of them are in
the leading group, which are outside it, and why. These sentences repeat the
counts, the marks and the intervals of the tables and add no rule. The page also
lists the answers that were not right by type of question, for each run, with
how many questions of that type the run has answered. Once a model has
answered a question of the subject, the page ends with the text for a syllabus;
with `--address` the text holds the address of that page, and the page How to
use it lists these pages. The cards of the subjects on the main page and that
list name the usual courses in the United States (`US_COURSE_NAMES`), except
for an edition made from a question file.
`tests/mostlyright/test_first_time_reader.py` checks these sentences and links
in several states of the report.

The pages can be read on a phone, with the keyboard and on paper. They name
their parts for a screen reader, but nobody has tried them with one yet. A
chart gives no number that its table does not give. On paper no table is cut
off, and what works only on a screen is left out.
`tests/mostlyright/test_page_use.py` checks what a program can check of this,
and `tests/mostlyright/test_contrast.py` that every colour stands out from its
ground by the ratios of the Web Content Accessibility Guidelines 2.1.

Every subject that the models have begun also has practice questions: every
question answered so far, one at a time, in an order that mixes the topics and
stays the same, with the right answer and the final answer of each model
behind a click. Under each question, and under the question of the day, a box
checks the reader's answer in the browser (`src/mostlyright/check.js`), by the
same rules as the checker of the guide: its reader follows `answers/parse.py`
rule by rule. It also reads some texts that the checker refuses, for example a
decimal comma, any base of a logarithm (`log_e`), a power of the name of a
function that is no whole number, and a minus directly after such a name (`cos
-x`). The button and the Enter key both check the answer; nothing typed in the
box leaves the page. The boxes are no `<form>` elements, because Chrome looks
through every form of a page when it opens it, which held up a practice page
with 200 boxes for up to half a second; each box is a group named by the label
of its field. Without scripts the practice page lists all its questions and
shows no box. `tests/mostlyright/test_check_js.py` runs the box with Node.js,
when it is installed, on answers that the checker also judges, and
`tests/mostlyright/test_box_reader.py` compares the readings of the box and of
the checker on random formulas, and their verdicts on answers to questions of
five packaged editions. The page on how to use the guide says how its results
can help with a question of one's own, with the instructions that every model
was given, to copy.

The page Check an answer (`check/`) checks an answer that the reader types:
whether it is the derivative or an antiderivative of a function, whether a
value solves an equation, and whether two expressions or two numbers, also
with units, are the same. It computes both sides at many points, each value
with a bound on its rounding error (`src/mostlyright/verify.js`), and gives
one of three results: no difference found, a difference at a point that it
shows, or that it cannot check this. A formula with two likely readings, such
as `1/2x`, `e^2x`, `log x`, `tan^-1(x)` or `log3(x)`, is compared in both;
when the results differ, the page says that the result depends on the reading
and gives no verdict. Several values of an equation are all judged in the one
reading that the page shows. A number with a comma or a unit that can be read
in two ways, such as `1,234` or `5 ms^-1`, is taken in a reading in which the
two numbers agree, if there is one, and the page shows the values. It asks no
model, and nothing typed leaves the page.
`tests/mostlyright/test_verify_js.py` runs it with Node.js, when it is
installed, on pairs whose result is known.

The harder questions and the questions of the second edition that a model has
answered have practice pages of their own, under the practice page of their
subject. And every question of an edition can be read, answered or not: the
page All the questions lists the sets of questions with their subjects and
types, and a page for each subject of a set has all its questions by type,
each with its right answer behind a click and, with scripts, a button that
shows all the answers at once. A question that no model has answered says so.
These pages are written for every edition that the command has at hand, that
is, whose file has the digest that the logs name. The file of each such
edition is written into the folder `editions` beside the main page, a packaged
edition byte for byte, and the page Data leads to it. The main page leads to
the page All the questions with one sentence under its list of subjects, the
sentence that the page How to use it has; where that page is not written, the
main page has no such sentence.
`tests/mostlyright/test_all_questions.py` checks these pages and files.

A question can be copied: on the page of a question of the day, on the pages
with all questions and on the practice pages of the subjects, a button copies
the question as its edition holds it, with the formulas in LaTeX, and a line
with its identifier, the name and the address of the guide and the licence. The
script `COPY_SCRIPT` in `src/mostlyright/page.py` makes the button, so a page
without scripts shows none. The page carries only the LaTeX of the formulas for
it; the words are taken from the page. Where the words and the formulas would
not make the text again, the page carries the whole text. The same pages name
the licence of the questions and its conditions.
`tests/mostlyright/test_copy_question.py` compares the copies with every
question of the packaged editions.

`--report-link` gives the address of a form where readers report a mistake, and
implies `--pages`. Under the answers of every question a link then opens the
form with the question already named, and the method page says what becomes of
a report. The form for GitHub is in the repository,
`.github/ISSUE_TEMPLATE/mistake.yml`; its address is
`https://github.com/OWNER/REPO/issues/new?template=mistake.yml`. Give it only
for a public repository, since a private one shows the form to no reader, and
create the label `mistake` there first (`gh label create mistake`).

`--users-link` gives the address of a form where a teacher, a researcher or an
office says how they use the guide, and implies `--pages`. The pages How to use
it and Cite then ask for such a note and lead to the form,
`.github/ISSUE_TEMPLATE/use.yml`; its address is
`https://github.com/OWNER/REPO/issues/new?template=use.yml`. Give it only for a
public repository, and create the label `use` there first (`gh label create
use`). The form promises that a page of the guide names a course, a paper or a
project only when its writer said yes, and that the name is taken off whenever
the writer asks.

`--contact` gives an e-mail address that readers can write to, and implies
`--pages`. The page About shows it under Who makes it, and a link Contact in
the foot of every page leads there; the main page shows it in its part About.
Every page that says that a GitHub account is needed gives it too, once: the
page of one question with the identifier of the question, in the sentence and
in the subject line; a page with many questions once under them, where it asks
for the question and the line with its right answer. On the pages Readers'
questions and Courses the rule on withdrawing names the address too, for a
sender without an account. With it alone, the method page takes reports of
mistakes by e-mail. `--doi` gives the DOI under which a release of the program
is archived. Every citation on the pages then names the archive, in words and
in the note of the BibTeX entry, and the page Cite has a BibTeX entry for the
program itself. That entry has the name of the program's author
(`PROGRAM_AUTHOR` in `src/mostlyright/naming.py`, the same as in
`CITATION.cff`), whoever makes the guide, and `n.d.` for its year, which the
reader replaces by the year of the release. The entry of the guide has the
field `doi` only when `--author` gives that name. `--orcid`, together with
`--author`, gives the ORCID iD of that person: a link beside the name on the
pages Cite and About, and a line in the facts about the data for search
engines. With `--doi` or `--orcid` those facts also list the file of each
edition. `--author-note "TEXT"` gives a few sentences of the author about
themselves, which stand on the page About under Who makes it, after the
sentence on the code.

The page About also says why the guide exists, with two figures from surveys
and their sources (`SURVEYS` in `src/mostlyright/site.py`), and what comes next
when a step is listed in `src/mostlyright/plan.toml`. A step that is done gets a
note in `changes.toml` and moves to the entries `[[kept]]` of `plan.toml`: the
page shows them, when there are any, as a table with the day on which it named
each step and the day on which the step was done. These are the steps of the
guide at <https://mostlyright.org/> (`HOME` in `src/mostlyright/naming.py`): a
guide at another address shows neither what comes next nor the table. Its part
on privacy states what the tests of the pages check: no page stores
anything in the browser, loads anything from another site or sends anything.
`--counts-visits` adds what the web server notes of a visit and for how long,
and implies `--pages`: give it only while the server is set up as
[deploy/README.md](deploy/README.md#counting-visits) describes, so that the
page says what the server does. With it, `--country-table "NAME=ADDRESS"`
adds that visits are counted by country and names the source of the table of
countries with a link: give it only while that table is installed.

Every page says in its head what it is about, for search engines and link
previews: the pages around the main page with their lead. With `--address`,
each page also names its own address there, the main page describes the guide
and the page of data its data as structured data (schema.org, as JSON-LD), and
`sitemap.xml`, which lists every page, is written beside the main page. When
the address is the top of a site, `robots.txt`, which names that list, and
`404.html`, the page for an address that does not exist, are written there too.

Every page carries the sign of the guide, a percent sign whose slash is a tick
and whose upper ring is filled in, in the ink of the pages on a yellow tile
(`src/mostlyright/icon.py`): beside the name, and as the icon of the browser
tab, written into the page. With the pages come two image files of it beside
the main page, `favicon.ico` and `apple-touch-icon.png`, for feed readers and
phones.

The pages are set in two typefaces, Besley for headings and Libre Franklin
for everything else. Their files come with the pages, in the folder `fonts`
beside the main page, with the licence text of each, so a browser asks no
other site for them. A page that is shown without the pages around it uses
the typefaces of the reader's device.

```bash
uv run mostlyright report logs --out report --address https://example.org/guide/
```

## The data files

[docs/DATA.md](docs/DATA.md) describes the files that the guide publishes:
`report.json` key by key, the table of the answers, an edition, a log and the
list of the logs. It has short programs that read them, and it says when the
number `format` of a file changes. `tests/mostlyright/test_data_files.py`
compares it with a simulated report that has every part, so a new key needs a
line there.

`report.json` and `report.md` say which guide they are from: its name, the day
(UTC) of the version, and the program with its version. The author, the
address, the code and the DOI stand there when the command was given them, and
the licence when it writes the pages. With the same logs and options, two
builds of one day give the same files, byte for byte; only how `answers.csv.gz`
is packed can depend on the library that packs it.

Under each subject of a run, `report.json` also has the counts by type of
question and by level. And `references` says for every set how many questions at
least one, two and three models have answered as their reference says. A
question that no model has answered so can be a hard one, its replies can be
unreadable or cut off, or its reference can be wrong: the page Data lists every
such question, and `mostlyright recheck --report` prints them, together with the
questions on which several models gave the same other answer.

With `--publish-logs`, `report` and `run` write two more files. In
`answers.csv.gz`, beside the page, every scored answer that the results count
has a line. `logs/manifest.json` is the list of the published logs, each with
its size, its run and two SHA-256 digests: one of the file, and one,
`content_sha256`, of what the log holds, however it was packed. A published log
is not removed from the folder `logs` when a newer run of the model takes its
place in the tables; the page Data then lists it with the reason.

## Checking the results again

Every verdict comes from a program, so anyone can have the published replies
judged again. No model is asked, and no key is needed:

```bash
uv run mostlyright fetch https://mostlyright.org/ --out copy
uv run mostlyright recheck copy/logs --report copy/report.json
```

`fetch` downloads the published logs into `copy/logs` and keeps a log only
when its file has the digest that the list of the logs gives. It also
downloads that list, `report.json`, `report.md` and `answers.csv.gz`. A
download that was stopped goes on when the command is started again.

`recheck` reads the replies in the logs, not the report:

- It gives every stored reply to the checker again and compares the final
  answer, the outcome, the reason and the notes with those in the log. In the
  wrong-suggestion test it also compares whether the final answer is the
  student's.
- It compares the question behind every reply with its edition: the text, the
  right answer and the rest of what the log holds of it. The pictures of the
  picture test and the graph test are drawn again and compared, pixel by pixel,
  with those in the log.
- It compares the short records in a log, from which the report is made, with
  the questions themselves, and the logs with the digests in their list. It
  names the logs of the list that are missing, and those that are not on it.
- It says how many replies were cut off at the length limit, and how many of
  these were graded on a final answer from before the cut.
- With `--report REPORT_JSON` it makes the report again from the logs, with
  the editions, the option to decline, the names of models and, for the report
  of an earlier day, the last day of its logs, as this file gives them. It
  compares every value but two: `about`, which does not follow from the logs,
  and the list of unused logs, which are not all published. When `report.md` and
  `answers.csv.gz` lie beside the file, they are compared too.
- With `--box` it also gives every final answer to the answer box of the
  pages (`src/mostlyright/check.js`), a second program that reads answers by
  the same rules, and lists where the two differ. This needs Node.js and does
  not change the exit status.
- With `--json FILE` it writes everything that it found to a file.

Every verdict, question, record and number that differs is listed, and of
`report.md` and `answers.csv.gz` the first lines that do. The last lines say
whether anything differs, and what could not be compared: the logs with their
list when there is none beside them, a log that is missing or is not on the
list, a question of an edition that the program does not have. A log that is
damaged is named, and the others are judged all the same. The exit status is 0
when nothing that was compared differs, 1 when something differs, when a log
cannot be read or when the report cannot be made again, and 2 when there is
nothing to judge or an argument cannot be used. The report also counts failed
requests and tokens of logs without a scored answer, which are not published:
a count that is higher for this reason is listed and is no difference. A log
that another version of the method made is judged too; its differences are
listed apart and do not change the exit status, because the rules of the two
versions differ.

For the 178 logs of 30 December 2026 (233 MB) it took a few minutes on a
laptop. It is the program of the guide that judges again: this shows that the
results follow from the published replies by the rules of the method, and is no
test of the rules.

The report can also be made again with `report`. The published logs belong to
several editions, and each has to be named:

```bash
uv run mostlyright report copy/logs --out again --models deploy/models.toml \
    --edition pilot --harder harder-2026-12 --second second-2026-12 \
    --units units-2026-12 --geometry geometry-2026-12 \
    --statistics statistics-2026-12
```

The tables in `again/report.md` are those of the published `report.md`. Its
first lines and `about` in `report.json` say less than the published ones: the
day is that of the build, and the address, the author, the licence, the code
and the DOI come from options. The list of unused logs in `report.json` differs
too, because those logs are not all published.

Inspect's own command judges a single log again. The model that it names here
is a stand-in, which is not asked. A question whose request failed has no
reply and stays without a verdict:

```bash
uv run inspect score LOG --scorer mostlyright/answer_check --model mockllm/model \
    --action overwrite --output-file judged-again.eval
```

All of this judges with the checker itself, so none of it can show that the
checker is right. That is for a person to see. `audit` writes one page for a
browser with every verdict in the logs that is not "correct", and with a random
sample of the correct ones whose final answer is not, letter for letter, the
text of the reference. Each has the question, the reference, the end of the
reply, the verdict, and room for a mark and a remark. The page saves the marks to
a file and sends nothing anywhere:

```bash
uv run mostlyright audit copy/logs --seed "A TEXT OF YOUR CHOICE" --out audit.html
```

The same logs, the same seed and the same number to draw give the same sheet,
so two people can read the same verdicts. The sheet names no model, and it
says how large the share of wrong verdicts can still be after the reading:
when none of 300 drawn ones is wrong, at most 1.0% of all correct ones of this
kind, with a confidence of 95%. No reading of this sheet has been published
yet.

## The results as files, for a paper or an archive

Three commands make files from the published results. They read the logs or a
report, and ask no model.

**The results of a cited day.** With `--until DAY`, `report` takes only the logs
that were begun by the end of that day, in UTC. Such a log counts whole, also
with the answers that were given after midnight, and every page says which logs
it is made from. The day must be over:

```bash
uv run mostlyright report copy/logs --until 2026-12-24 --out cited --pages \
    --models deploy/models.toml --edition pilot --harder harder-2026-12
```

The program that you use brings its own words and its own version of the method.
When the logs were judged by another version of the method, the command stops
and says so: use a version of the program that has the method of the logs. A
reader's question or a course that was withdrawn later is left out.

**One folder to keep or to archive.** `snapshot` takes the options of `report`
and writes the reports, every answer, the logs and the questions into one new
folder. A `README.txt` in it says what the folder is and how it was made, and
`SHA256SUMS` has the digest of every other file. The command stops and writes
nothing when a log is damaged or missing, or is not the one that the list of
the published logs describes, when the program does not have the questions of
an edition, and when simulated models answered. It sends nothing anywhere:

```bash
uv run mostlyright snapshot copy/logs --out mostlyright-results \
    --models deploy/models.toml --author "NAME" --address https://mostlyright.org/ \
    --edition pilot --harder harder-2026-12 --second second-2026-12 \
    --units units-2026-12 --geometry geometry-2026-12 \
    --statistics statistics-2026-12 \
    --code-link https://github.com/nkorolyov1/mostlyright \
    --doi 10.5281/zenodo.25768660
```

**Tables for a paper.** `tables` reads a `report.json` and writes seven tables,
together as Markdown in `tables.md` and each as CSV: the sets of questions, the
runs, the outcomes, the wrong answers by subject, the questions that are asked
in two ways, one model at two efforts, and the two editions. A share with its
interval stands only where every question that it is about has an answer and the
guide itself decides:

```bash
uv run mostlyright tables copy/report.json --out tables
```

## Other commands

```bash
uv run mostlyright --version                  # the version of the program
uv run mostlyright power                      # what the warning rule can detect
uv run mostlyright power --leading 10 200     # how often the leading group leaves out one of ten equal models
uv run mostlyright check "ANSWER: 14/6" --reference 7/3
uv run mostlyright fetch https://mostlyright.org/ --out copy     # download the published logs and results
uv run mostlyright recheck copy/logs --report copy/report.json   # judge every stored reply again
uv run mostlyright audit copy/logs --seed 1 --out audit.html     # verdicts to read by hand
uv run mostlyright tables copy/report.json --out tables          # tables for a paper
uv run mostlyright verify-edition pilot       # recompute every answer of an edition
uv run mostlyright verify-edition my-questions.jsonl   # check an imported edition again
uv run mostlyright build-edition 2027-02 --salt "a public random value" --out 2027-02.jsonl
uv run mostlyright build-edition hard-2027-02 --harder --per-template 40 --out hard-2027-02.jsonl
```

## Limits

The guide measures computational exercises with one answer that a program can
check, in English, one run per model and effort. It has few question types per
subject: four in the first set, five in the harder one, ten in the physics and
chemistry set, six in the geometry set and twelve in the probability and
statistics set. It does not measure proofs, explanations or teaching quality,
and a subject here is not a whole course. The guide has results only for the
models that its tables name. Where every model answers nearly every question of
a set correctly, the table gives a bound and not a ranking, and a place outside
the leading group is a pointer, not a finding. The full list is in
[docs/METHOD.md](docs/METHOD.md#8-limits).

## Development

```bash
uv run pytest                  # several minutes
uv run pytest -m slow          # sixty questions of each type of the first and the harder set,
                               # and four tests of whole editions
uv run pytest -m network       # the pinned U-MATH dataset (downloads 8 MB)
uv run ruff check src tests
uv run inspect-evals-lint --all
```

Where a test leaves the counting of tokens to Inspect, as the one with the
replies of Inspect's own mock model does, Inspect first downloads a tokenizer
file (about 4 MB). The other tests that `uv run pytest` runs, and
`mostlyright simulate`, work without a network.

There is one version of Python for everything, 3.14: the program is written,
tested and run with it, and the package needs it or a newer one. The file
`.python-version` makes uv build the environment with it. With pip, install
that Python first: pip refuses the package on an older one.

After a release, raise the version to the next development number, such as
`0.2.0.dev0`, in `pyproject.toml` and in `src/mostlyright/__init__.py`, and run
`uv lock`. `report.json` and `report.md` name the version of the program that
wrote them, and a program with later changes must not carry the number of a
release.

## Licence, citation and credits

| What | Licence | Text |
|---|---|---|
| The question editions in `src/mostlyright/editions/`, the documents in `docs/`, and the reports, the table of the answers and the logs that this project publishes | Creative Commons Attribution 4.0 International (CC BY 4.0) | [LICENSE-DATA](LICENSE-DATA) |
| The typefaces of the pages in `src/mostlyright/fonts/`: Besley and Libre Franklin | SIL Open Font License 1.1 | [OFL-Besley.txt](src/mostlyright/fonts/OFL-Besley.txt), [OFL-LibreFranklin.txt](src/mostlyright/fonts/OFL-LibreFranklin.txt) |
| Everything else in this repository | MIT | [LICENSE](LICENSE) |

CC BY 4.0 allows anyone to copy, change and republish the material, also
commercially, if they name the source, link to the licence and say whether
they changed anything. A published log also holds the replies of a model.
The licence covers what this project holds rights in: the questions, the
outcomes and the rest of the log. Reuse of the replies can also depend on
the terms of the maker of the model.

To cite the program or its question editions, use [CITATION.cff](CITATION.cff)
and name the version that you used. To cite a result, use the citation on the
guide's page [Cite](https://mostlyright.org/cite/): it names the day of the
version that you read, and the archive of the program too. There is no paper
yet. From release 0.1.0 on, the program is archived at Zenodo with its
questions and its method, under the DOI
[10.5281/zenodo.25768660](https://doi.org/10.5281/zenodo.25768660), which leads
to the newest release.

The `u_math` task is a port of the evaluation code of U-MATH
(<https://github.com/Toloka/u-math>, MIT licence, copyright 2024 Toloka.ai).
Its prompts are the prompts of that repository; the licence of that
repository is kept in
[src/u_math/UPSTREAM_LICENSE](src/u_math/UPSTREAM_LICENSE). The dataset
[`toloka/u-math`](https://huggingface.co/datasets/toloka/u-math) is
downloaded from the Hugging Face Hub when the task runs and is not part of
this repository.

The two typefaces are the work of others: Besley (copyright 2020 The Besley
Project Authors, <https://github.com/indestructible-type/Besley>) and Libre
Franklin (copyright 2020 The Libre Franklin Project Authors,
<https://github.com/googlefonts/Libre-Franklin>). The files in
`src/mostlyright/fonts/` hold their Latin letters, figures and marks, as
Google Fonts serves them, and are not changed.
