# Changes of the program

The versions of the package, the newest first. What changed in the guide's
method and pages, day by day, is listed in `src/mostlyright/changes.toml` and
on the guide's page Method.

## Not released yet

- The guide's page Cite names the DOI under which the program is archived at
  Zenodo: the two service files give it with `--doi`.
- A page Check an answer (`check/`), which checks a derivative, an
  antiderivative, a solution of an equation, two expressions or two numbers
  by computation in the reader's browser (`src/mostlyright/verify.js`). It
  asks no model and sends nothing.
- Courses: a teacher sends in the exercises of a whole course as one question
  file (`--course-link`, the form `.github/ISSUE_TEMPLATE/course.yml`, the key
  `courses` in the file of models). Every exercise is asked, and then asked a
  second time with a student's wrong answer, which the file may give with
  `student_answer` (version `every-1` of the wrong-suggestion test). Each
  course has a page of its own and is counted on its own.
- A page Prepare your exercises (`courses/prepare/`), which writes the question
  file of a course for a teacher who types the exercises. It shows how the
  guide reads each answer, names what is missing and opens a file again
  (`src/mostlyright/prepare.js`). It asks no model and sends nothing.
- Several values without brackets are read when the first one begins with the
  name of a sine, as in `sin(1), cos(1)` or `arcsin(1/3), 2`. Before, the end of
  the name was taken for the word "in" of `x in (1, 2)`, and the answer was
  judged different from the right one. No verdict in the published logs changes.
- A wrong answer to an antiderivative may hold an absolute value, as `ln|2x+1|`
  does. Before, a question file with such a `student_answer` was refused, and
  the rule of the wrong-suggestion test made no wrong answer for a function such
  as 1/x. The suggestions for the guide's own questions stay the same.
- `mostlyright recheck LOGS` judges every reply in a folder of logs again and
  compares the verdicts, the questions, the pictures and the short records
  with those in the logs. It says at its end what it could not compare.
  `--report report.json` makes a published report again from its logs with the
  settings that it names, `--box` compares the checker with the answer box of
  the pages, and `--json FILE` writes what was found.
- `mostlyright audit LOGS --seed TEXT --out FILE` writes a page for a browser
  with verdicts for a person to read: every one that is not "correct", and a
  random sample of the correct ones whose final answer is not the text of the
  reference. The page saves the marks and the remarks to a file. It says how
  large the share of wrong verdicts among the latter can still be.
- `inspect score LOG --scorer mostlyright/answer_check` works on a log with
  requests that failed: a question without a reply stays without a verdict.
  Before, it stopped with an error.
- `mostlyright fetch ADDRESS --out DIR` downloads the published logs of a guide
  and its results, and checks each log against its digest.
- `mostlyright report --until DAY` builds the results of an earlier day from the
  logs that were begun by its end, in UTC, and every page says so. `report`
  stops when the logs were judged by another version of the method than its own.
- What a report takes from a log is compared with the checksums inside the file.
  A damaged log is left out and named among the unused logs of `report.json`.
  Before, a changed bit could pass unnoticed.
- Logs are read from a folder with any name, such as `C#`; before, some signs in
  the name hid them. When there is no log to use, the command says why.
- `mostlyright run` leaves the pages as they are, and ends with an error, when a
  model was measured but the logs give no report. Before, it put the page of a
  new guide, without results, in their place.
- `mostlyright snapshot LOGS --out DIR` writes the reports, every answer, the
  logs and the questions into one new folder, with a `README.txt` and the
  SHA-256 digest of every other file. When a log is damaged or missing, or the
  program does not have the questions of an edition, it writes nothing. It sends
  nothing anywhere.
- `mostlyright tables REPORT_JSON --out DIR` writes seven tables for a paper from
  a published report, as Markdown and as CSV. `report.json` has two new keys for
  them, with counts only: `effort_pairs`, every two runs of one model compared
  question by question, and `two_ways`, the same for a question asked with its
  picture and in words.
- With `--publish-logs`, a page build also writes `answers.csv.gz`, one line for
  every scored answer behind the tables, and `logs/manifest.json`, the list of
  the published logs with two digests of each. A published log is no longer
  removed when the report stops using it: the page Data lists it with the
  reason. The page has a part Check it yourself with the commands.
- `report.json` says in `about` which guide it is from: its name, author,
  address, day, licence and program, the program with its version, its code and
  its DOI. `report.md` says the same at its top. What the command was not given
  is left out.
- `report.json` counts the answers of every run by type of question and by level
  under each subject (`types`, `levels`), and says in `references` for each set
  how many questions at least one, two and three models have answered as their
  reference says, which no model has, and where several models gave the same
  other answer. The page Data has a sentence on it and lists the questions that
  no model has answered so; `recheck --report` prints both lists.
- The file of models can name the `maker` of a model. When the maker of every
  model that has answered a question as its reference says is known, the page
  Data also says for how many questions all these models come from one maker. A
  set that only the models asked with a subscription have answered says whose they
  are.
- `docs/DATA.md` describes the published files key by key, and says when the
  number `format` of a file changes.
- The package needs Python 3.14 or newer, the one version that it is developed,
  tested and run with; release 0.1.0 took 3.11. `uv` fetches that Python where
  it is missing.
- `mostlyright --version` says the version of the program. Between two releases
  it is a development number, now 0.2.0.dev0, so that the data files do not name
  the archived release as the program that wrote them.
- A simulated model that took part in the picture test or the graph test alone
  is now marked as simulated, and the pages say at their top that some results
  are simulated.
- `mostlyright power --leading MODELS QUESTIONS` shows from which split on the
  leading group leaves a model out, and how often it leaves out one of so many
  equal models by chance; `--right` gives the chance of a right answer. Options
  that do not belong together stop the command with a message.
- `mostlyright verify-edition` says how a file differs from the edition that the
  program makes again: question types that were added to its set, questions that
  differ, questions that are missing, or only another order. Before, it named
  another version of the generator or of SymPy as the cause of every difference.
  When there is no edition of the name, when a file does not match its digest,
  or when the program does not have the file's set of question types, it says so
  and no longer ends with a Python traceback. `build-edition` explains its
  options `--out` and `--per-template`.
- A run that has not answered every question of a subject gets counts in the
  tables of results by subject, on the pages and in `report.md`, and neither a
  percentage nor an interval, as section 5 of the method says. The same holds for
  a run that has not answered every question of the wrong-suggestion test, the
  picture test or the graph test.
- The pages say of a further set of questions how many of the guide's models
  have answered it and in how many runs, and each set has the time of its own
  latest answers.
- The list of readers' questions and the pages of a course speak of the answers
  that are counted. The pages of questions and of subjects say so when the logs
  hold answers that are not counted, such as those of an earlier version of the
  method. A practice page says when no more questions are expected from the
  models asked so far.
- Replies that were cut off: the table of reasons gives the room for a reply
  that the guide set, and the page Data lists the runs with such replies. The
  new key `max_tokens_why` in the file of models says why a model has its room.
- What the guide has found so far: two efforts of a model are compared on all
  the questions of the subjects that both runs have finished, not on the
  subject in which they differ most. A subject in which too many replies of one
  run were unreadable for a decision is left out and named, and models with the
  same difference are named too. A difference of five wrong answers or fewer
  gives no line, and the line says that the guide does not test whether the
  efforts of a model differ. A new line gives the result of the finished runs of
  the wrong-suggestion test.
- A page In brief (`brief/`), made to be read or printed: what the guide is, what it
  has measured and found, how an answer is checked and what the results do not
  show.
- The page of a subject begins with what the guide found in it, computed from
  the report: how many of the runs that have answered every question got each one
  right, what the others did, and which have a warning. It lists the answers that
  were not right by type of question, and ends with the text for a syllabus, with
  its own address.
- A note under each table of results says which finished runs are in the leading
  group and which are outside it, and why; on the page of a subject also the 95%
  interval of a run without a wrong answer. Where every model of the group got
  nearly every question right, the first such note on a page says that the table
  does not show which of them is better.
- The cards of the subjects on the main page name the usual courses in the United
  States, and the state of a subject that goes on reads "In progress: answers
  from 7 of 9 models". The first screen, the key of the results tables and the
  page How to use it lead to the table of the models and their chat apps, which
  has a row for every model with a result in any part of the guide.
- The page Method and section 7 of the method document say what was fixed
  before what: for each of the guide's own sets of questions and tests, the
  commit that brought its rules, the public random value of its edition, where
  there is one, and the start of its first run. The commits, the later one
  that extended the rules, and the random values stand in
  `src/mostlyright/commits.toml`.
- The method document and the pages name more limits: who has answered a set,
  what a table without wrong answers can show, that the level of 5% holds for
  the warnings of one set or test in one report, that the leading group is no
  test of a ranking, and what failed requests can do. Section 9 of the document
  compares the guide with ten earlier tests.
- The pages no longer say that the two rules were fixed in advance: they are the
  same for every model, and the new part of the page Method says for each set
  what the record shows, also where the commit is later than the public random
  value: the harder questions and the second edition, whose question types were
  in the program before that value.
- A warning is worded as what its test shows, on the pages, in `report.md` and in
  the documents: a share of wrong answers to questions like these above 10%. The
  part Warnings of the main page also says what the further sets and tests have
  given, and from how many wrong answers on there is a warning.
- The pages say beside the right answer to an indefinite integral that a constant
  may be added to it, on the pages with all questions what the levels are, and
  of the main set that it is the main one where other sets stand beside it. The
  limits name the language of the questions.
- A table that is wider than its place has a shade at the side where it goes on.
- A button copies a question, with its formulas in LaTeX and a line on its
  source, on the pages of the questions of the day, the pages with all
  questions and the practice pages of the subjects. These pages name the
  licence of the questions and its conditions.
- The answer box under a question reads a text as the checker does: `e^2x` in
  both its readings, odd roots of negative numbers, and `log2` and `log10` as the
  name of a base only directly before a bracket. The page Check an answer
  compares `e^2x`, `tan^-1(x)` and `log3(x)` in both their readings, and gives no
  verdict when the results differ. It judges several values of an equation in the
  one reading that it shows, checks equations whose terms cancel, such as
  `e^(2x) - 5e^x + 6 = 0` with `ln(2)`, and no longer takes a value that is too
  small for the computer for 0.
- The answer boxes are no `<form>` elements any more: pages with 100 to 200 boxes
  no longer hold up Chrome for up to half a second when they open.
- With `--doi`, every citation on the guide's pages names the archive of the
  program, in words and in the BibTeX entry, and the page Cite has a BibTeX
  entry for the program itself. `CITATION.cff` says what to cite for a result.
- New options of a page build: `--users-link` for a public form in which those
  who use the guide say so (`.github/ISSUE_TEMPLATE/use.yml`), `--orcid` for the
  ORCID iD of the author, and `--author-note` for a few sentences of the author
  on the page About. `--contact` gives the address on every page that says that
  a GitHub account is needed, and the foot of every page leads to it.
- The page About gives two dated figures from surveys, each with its source. It
  can show a table of the steps that it had named and that are done (`[[kept]]`
  in `plan.toml`); no step stands in that list at present. What comes next and
  this table appear only on the guide at https://mostlyright.org/.
- A question file is refused when TOML read the start of a LaTeX command between
  double quotes as a control sign (`\frac`, `\theta`), and when the program can
  tell that a dollar sign belongs to no formula, as in `$20 and $15`: an amount
  of money is written `\$20`. No rule finds every such sign, so a person has to
  read the text that `import-edition` prints. Each message says what to write
  instead. `examples/question-file.toml` has its texts between three single
  quotes, where a formula is taken as it is typed, and the page Courses shows
  such a file.
- `import-edition` prints the text of each question under its answer, each line
  of it after `| `, and names the LaTeX that the pages show as it is written. A
  control character that a refused file has in one of its keys or texts is
  printed as its escape, such as `\x1b`.
- In the text of a question a line break outside a formula stays one on the
  page, `\(...\)` and `\[...\]` are read as formulas, and `\%`, `\&`, `\#`,
  `\_`, `\{` and `\}` are shown as the signs that they stand for. The pages also
  draw dots (`\dots`, `\ldots`, `\cdots`), `\in`, words in a formula
  (`\text{...}`) and the sets of numbers (`\mathbb` with N, Z, Q, R or C). A
  formula that is nested too deeply is shown as it is written.
- A question whose text holds a control character other than a tab or a line
  break, or one of the line separators U+2028 and U+2029, is refused. With one of
  these two or U+0085 in a text, `import-edition` wrote an edition file that
  could not be read again.
- The right answer to a question of a question file is drawn as it was typed:
  `-sqrt(3)/2` with the minus in front of the fraction, a sum in its own order. An
  edition made again from the same question file can therefore have another
  digest, and the generator versions are now `question-file-2`,
  `question-file-readers-2` and `question-file-course-2`. Editions, batches and
  courses made with version 1 keep their version and their digest and still pass
  `verify-edition`, which leaves the LaTeX form of the answers out when it
  compares such a batch or course with its file.
- `mostlyright visits` counts the data files that programs and feed readers fetch
  apart from other robots, by file, by kind of program or by the name of the
  feed reader, with the number of their networks by country and the largest
  number of subscribers that a feed reader states. Some phones and some pages
  shown inside an app are no longer taken for robots, and a program that only
  says that it is like another one is not counted under the name of that one.
  The page About says under Privacy what is noted and what is counted.
- The pages on paper: on an upright sheet no table is cut off, and what works on
  a screen only is left out. The heading in the margin no longer slides over a
  wide table, the rows of the charts take no stop of the tab key, the tables give
  the count behind each share, and the colours of the charts stay under a
  contrast theme. The marks of declined and of unreadable answers are darker on a
  white page: they had less than the 3 to 1 of the Web Content Accessibility
  Guidelines 2.1, and a test now holds every colour to those ratios. On a narrow
  phone the labels of a scale no longer touch, and the drawing beside the name of a
  subject is no longer cut.
- The feed gives whole addresses, and every page of the guide names its author
  and its day in its head and leads feed readers to the feed. A site at the
  top of its address has a page for an address that does not exist,
  `404.html`; `deploy/Caddyfile.example` shows how the web server gives it.
- `docs/ADDING-A-QUESTION-TYPE.md` shows how to add a type of question, with an
  example that the tests run. Pull requests have a template, and every push also
  runs the lint tool for Inspect evals, in two layouts, and the slow tests. The
  tests of a push have the whole history of the repository, so that they can
  compare the commits named in `src/mostlyright/commits.toml` with it.
- Sentences of the readme are corrected: when the wrong-suggestion test and the
  graph test are asked, how many question types each set has, what the slow tests
  are, and which tests need a network.
- `report.json`: `ever_answered` of a reader's question and of a course exercise
  says for every question whether any log has a scored answer to it, also one
  made under an earlier version of the method.

## 0.1.0 (29 December 2026)

The first release, archived at Zenodo: <https://doi.org/10.5281/zenodo.25768661>.

- Questions of six subjects of university mathematics, made from templates:
  the edition `pilot` (1,200 questions), its second edition `second-2026-12`
  (the same types, drawn again with new numbers) and the edition
  `harder-2026-12` (600 questions of the size of an exam question). Every
  reference answer is computed in two independent ways.
- Questions of first-year physics and chemistry, ten question types in each,
  whose answer is a number with its unit: the edition `units-2026-12` (400
  questions).
- Questions of plane and solid geometry, six question types in each, asked in
  words without a picture, whose answer is one exact number: the edition
  `geometry-2026-12` (360 questions).
- Questions of probability and statistics, twelve question types in each,
  whose answer is one exact number or a pair of exact numbers: the edition
  `statistics-2026-12` (360 questions).
- A checker that reads the final answer of a reply and compares it with the
  reference answer by computation, with four outcomes: right, wrong, declined
  and invalid. For an answer with a unit it knows a table of units: any unit
  of the right kind of quantity will do, and the value is right within 1%.
- Tasks for Inspect: the questions of the guide, the harder questions, the
  physics and chemistry questions, the geometry questions, the probability
  and statistics questions, a second edition, the wrong-suggestion test, the
  picture test and the graph test.
- A runner that asks several models inside the limits of their providers, in
  parts, and joins the parts.
- A report with two rules fixed in advance (a warning and a leading group),
  as JSON, as text and as a site of static pages: results by subject, a
  question of the day, practice questions with a box that checks an answer in
  the browser, the method, the data and the logs, and how to cite the guide.
  The pages are set in two open typefaces, Besley and Libre Franklin, whose
  files come with them, so a page loads nothing from other sites.
- The main page opens with what the guide has found so far: up to three
  results of its tables in a sentence each, chosen by fixed rules (the
  largest difference between efforts of one model, the run that most
  often got right in words what it got wrong with the picture, and the models
  without a wrong answer).
- The pages around the main page have layouts of their own: the table of a
  subject beside its title, a bar that leads to the parts of a long page, a
  question to solve on a sheet, the marks of the models' answers on the page
  of a question, one row for each day in the lists of past questions, buttons
  that copy a citation, and tables that become lists on a phone. With
  simulated models every page says so, as the main page does.
- Pages with all the questions: one that lists the sets of questions with
  their subjects and types, and one for each subject of a set with every
  question, answered or not, and its right answer behind a click. Practice
  pages for the harder questions and for the second edition. The file of
  every edition at hand comes with the pages, in the folder `editions`. The
  main page leads to the list of the sets.
- An importer for a teacher's own file of questions.
- A form at GitHub where teachers and students send in a question with its right
  answer, and the page Readers' questions that leads to it (`--question-link`).
- Batches of the questions that readers sent in (`readers` in the file of
  models): each answer is computed again before a question is used, the models
  are asked a batch at the start of a session, and every question has a page
  with the answers so far. They are counted on their own and get no verdict.
- A rule for withdrawing a reader's question (`withdrawn` and `reason` in the
  question file of its batch): the edition does not change, no model is asked
  the question again, no count includes its answers, and its page stays and
  says when and why.
- A count of the visits of a published guide, by page, by country and by
  linking site, that keeps no address of a reader. The page About names the
  source of the table of countries when the count has one.
- A port of the U-MATH benchmark to Inspect.
