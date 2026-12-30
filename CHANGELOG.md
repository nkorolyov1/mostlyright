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
