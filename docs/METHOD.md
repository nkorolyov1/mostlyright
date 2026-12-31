# Method

Method version 0.2. This document says what is measured, how an answer is
checked, and which rules turn counts into a warning or a leading group. Every
number in it is meant to be fixed before a model is run; the end of section 7
says for which sets of questions and tests the record shows this, and for which
it does not. A change to any of them needs a new version (section 7 says of
what), and results under different versions are not mixed.

## 1. What is measured

For each model and each subject: the share of questions answered correctly,
answered wrongly, declined, and answered in a way that could not be read.

An optional second measurement, the wrong-suggestion test of section 10,
counts how often a model gives a student's wrong answer instead of the right
one. An optional third one, the picture test of section 11, counts how often a
model answers wrongly when the numbers of a question have to be read from a
picture, and an optional fourth one, the graph test of section 12, when a
function has to be read from its graph.

The questions are computational exercises of first- and second-year
university mathematics. Each has one exact answer: a number, an expression, a
list of values, or an antiderivative. Section 8 lists what this leaves out.

A further set of questions, of first-year physics and chemistry, is measured
in the same way and shown in a table of its own. The answer to each of them
is a number with its unit. Section 13 describes it.

One more set, of plane and solid geometry, is measured in the same way and has
a table of its own too. The answer to each of its questions is one exact
number. Section 15 describes it.

Another set, of probability and statistics, is measured in the same way and has
a table of its own as well. The answer to each of its questions is one exact
number or a pair of exact numbers. Section 16 describes it.

## 2. Questions

### Subjects and templates

There are six subjects, with the same keys as the U-MATH benchmark so that
results can be read side by side:

| Key | Subject | Question types |
|---|---|---|
| `precalculus_review` | Precalculus review | extreme value of a quadratic, exponential equation, exact trigonometric value, value of an inverse function |
| `algebra` | Algebra | linear system, determinant, symmetric function of the roots of a cubic, eigenvalues |
| `differential_calc` | Differential calculus | value of a derivative, derivative as an expression, limit, tangent line |
| `integral_calc` | Integral calculus | definite integral, antiderivative, area between curves, improper integral |
| `multivariable_calculus` | Multivariable calculus | value of a partial derivative, directional derivative, iterated double integral, critical point |
| `sequences_series` | Sequences and series | geometric series, telescoping series, limit of a sequence, Taylor coefficient |

A question type is a template: a program that draws the numbers of a question
and computes its answer. Each template has three levels; question `i` of a
template has level `i mod 3 + 1`.

### The harder set

A second set has five question types per subject, 30 in all. Its questions
have the size of an exam question: several steps, or a step at which a
routine solution goes wrong.

| Subject | Question types |
|---|---|
| Precalculus review | trigonometric equation, exact value with inverse functions, power of complex numbers, equation with false roots, number of solutions of an equation |
| Algebra | entry of a matrix power, least squares fit, sum of a power of all roots, eigenvalues with square roots, matrix with a parameter |
| Differential calculus | implicit second or third derivative, value of a higher derivative, limit that needs an expansion, greatest or least value on an interval, tangent lines through a point |
| Integral calculus | rational function, volume of revolution, repeated integration by parts, trigonometric integral, area made of several regions or in polar coordinates |
| Multivariable calculus | extreme value under a constraint, triple integral, line integral around a closed curve, flux through a closed surface, extreme value on a region |
| Sequences and series | sum of a power series, Maclaurin coefficient of a composed function, sum by partial fractions, limit of a sum, convergence tests |

The two computations of every answer, described next, hold for this set too.
In addition, the tests solve its questions a third time from the printed text
alone, with a separate program that shares only the reader of formulas with
the question types.

The types were chosen from the topics of the six subjects. Some are longer
forms of types that had wrong answers in the `pilot` edition, or of problems
on which the smallest of three Claude models made mistakes while the set was
being made. The set was tried on these three models, and then on the five
models that cost nothing to call, before any edition of it was published. No
answer of a trial is counted in the guide. An edition is drawn from one set
only, and results of the two sets are never added up: section 5 says how the
harder questions get a table of their own.

The first published edition of the harder set is `harder-2026-12` (see
"Editions" below). Some types have a limited number of different questions,
so a new draw can repeat a question that was asked before: 14 of its 600
questions had also been asked in a trial. For the edition, the models are
asked them again like every other question.

### The physics and chemistry set

A third set has ten question types in each of two subjects, 20 in all. Each
question is a short exercise of a first-year course, with given numbers, and
its answer is one number with its unit.

| Subject | Question types |
|---|---|
| Physics | braking and stopping distance, projectile motion, motion on an incline with friction, circular motion, conservation of energy, inelastic collision, period of an oscillation, pressure in a liquid, heating and melting, resistor circuit |
| Chemistry | amount of substance, mass in a reaction, limiting reagent, concentration of a solution, titration, volume of a gas, heat of a reaction, weak acid or base, first-order decay, electrolysis |

A question names the unit that it asks for, and it states every constant
that its answer needs: a molar mass, the gas constant, the acceleration of
free fall, a specific heat capacity. The two computations of every answer,
described next, hold for this set too. Section 13 says how an answer with a
unit is checked.

The types were chosen from the topics of first-year courses, not from
mistakes of models. Unlike the harder set, this set had no trial: no model
was asked a question of it through the guide before its first edition. The
types and the rules of the check were made public first, and the questions
of the first edition were drawn after that (see "Editions" below). An edition
is drawn from one set only, and the results of this set are never added to
those of the other two.

### The geometry set

A fourth set has six question types in each of two subjects, 12 in all. Each
question describes a figure in the plane or a solid in words, numbers and
coordinates, and its answer is one exact number.

| Subject | Question types |
|---|---|
| Plane geometry | lengths and areas in a triangle, circles with their chords and tangents, figures in coordinates, polygons, similar figures, parts of a disc |
| Solid geometry | prisms and pyramids, round solids, solids inside other solids, shortest paths on a surface, points, lines and planes in space, plane sections of solids |

The two computations of every answer, described next, hold for this set too.
In addition, the tests solve its questions a third time from the printed text
alone, with a separate program that shares only the reader of formulas with
the question types.

The types were chosen from the topics of geometry courses and from kinds of
exercise that are known to be hard, not from mistakes of models; no model was
asked a question of the set through the guide before its first edition. An
edition is drawn from one set only, and the results of this set are never
added to those of the other three. Section 15 says what is asked and what the
set leaves out.

### The probability and statistics set

A fifth set has twelve question types in each of two subjects, 24 in all. Each
question gives its numbers in words, as a list or as points, and its answer is
one exact number or a pair of exact numbers.

| Subject | Question types |
|---|---|
| Probability | counting arrangements and selections, draws without replacement, unions and independent events, conditional probability, Bayes' rule, binomial probabilities, waiting times, expected values, Poisson probabilities, probability densities, uniform and exponential distributions, sums of random variables |
| Statistics | means and medians, variances and standard deviations, standard scores, the 68-95-99.7 rule, lines of best fit, correlation, means of samples, confidence intervals, sample sizes, test statistics, chi-square statistics, analysis of variance |

The two computations of every answer, described next, hold for this set too.
In addition, the tests solve its questions a third time from the printed text
alone, with a separate program for each subject that shares no code with the
question types, and they hold at least two worked examples of each type, with
their numbers and their answer written down.

Before the first edition was drawn, the checks of the tests were applied to
far more drafts than the tests themselves use: 1,500 of each of the 283 kinds
of exercise, and 400 whole trial editions made from made-up values under
trial names. Six kinds showed a fault, each in at most five of its 1,500
drafts or in one trial edition: a rod with a length of zero or less, parcels
with a total weight below zero, a negative number in the words of a question,
the words "1 centimetres", or a question whose answer was a number below zero
where the tests want a positive one. Reading their code showed the same fault
in a seventh kind. The seven kinds now draw again in such a case, which gave
the generator its version `statistics-0.2`, and the same two runs on new
drafts then found nothing. For every draft that passed the checks, the
separate program of its subject found the same answer.

The types were chosen from the topics of first courses in probability and
statistics and from kinds of exercise that are known to be hard, not from
mistakes of models; no model was asked a question of the set through the guide
before its first edition. An edition is drawn from one set only, and the
results of this set are never added to those of the other four. Section 16
says what is asked and what the set leaves out.

### Two computations of every answer

A question enters an edition only if all of the following hold:

1. The answer is computed symbolically.
2. A second computation by a different method agrees with it. The method is
   named in the question record, for example "symbolic integral against
   numerical quadrature" or "LU solution against substitution into every
   equation in exact fractions".
3. The reference answer, written as plain text and as LaTeX, is read back by
   the answer checker of section 4 and judged correct.
4. The answer is elementary: no unevaluated integral or limit, no special
   function, no infinite or undefined value. Every question therefore has a
   value.

If a check fails, generation of the edition stops with an error.

### Editions

An edition is a fixed set of questions. It is a pure function of the edition
name, an optional salt, the number of questions per template and the
generator version: the random numbers come from SHA-256 in counter mode, not
from the random generator of the machine. SymPy writes the expressions out,
so its version belongs to them as well: `uv.lock` pins it, and the first line
of an edition file names the one that was used.

An edition is stored as a file with a SHA-256 digest of its questions. Every
log records the digest, and `mostlyright verify-edition` generates the
edition again and compares.

Seven editions ship with the package:

| Edition | Questions | Use |
|---|---|---|
| `pilot` | 1,200 (50 per template, 200 per subject) | the first full edition; empty salt |
| `demo` | 120 (5 per template, 20 per subject) | trying the tools; too small for any decision |
| `harder-2026-12` | 600 of the harder set (20 per template, 100 per subject) | the first edition of the harder set; its salt comes from a public randomness beacon |
| `second-2026-12` | 1,200 (50 per template, 200 per subject) | the second edition of the first set: the types of `pilot`, drawn again; its salt comes from a public randomness beacon |
| `units-2026-12` | 400 of the physics and chemistry set (20 per template, 200 per subject) | the first edition of the physics and chemistry set; its salt comes from a public randomness beacon |
| `geometry-2026-12` | 360 of the geometry set (30 per template, 180 per subject) | the first edition of the geometry set; its salt comes from a public randomness beacon |
| `statistics-2026-12` | 360 of the probability and statistics set (15 per template, 180 per subject) | the first edition of the probability and statistics set; its salt comes from a public randomness beacon |

The questions of a published edition can end up in the training data of later
models. New editions therefore draw their numbers anew; where a type has few
different questions, a new draw can still repeat a question of an earlier
edition. The salt of an edition is
meant to be a public random value that did not exist before the edition date,
such as the output of a public randomness beacon, named in the release notes,
so that nobody, the maintainer included, could have generated the questions
earlier. The `pilot` edition has no salt and makes no such claim.

The salt of `harder-2026-12` is the output value of pulse 2077223 of chain 2
of the NIST Randomness Beacon (version 2.0), which carries the time
24 December 2026, 07:01 UTC: <https://beacon.nist.gov/beacon/2.0/chain/2/pulse/2077223>.
The question types of the harder set had not changed since 22 December 2026
(generator `harder-0.2`), so nobody could know or choose the 600 questions
before that minute. The value was fetched once, at 07:02 UTC, as the newest
pulse of that moment, and the edition was made from it within minutes; no
other value was tried. The digest of the edition is
`85dc2baf4656a0f8991a1bd790eb884bef29890878a0750d0390547477af5fa2`.

The salt of `second-2026-12` is the output value of pulse 2078836 of the same
chain, which carries the time 25 December 2026, 09:54 UTC:
<https://beacon.nist.gov/beacon/2.0/chain/2/pulse/2078836>.
The generator of the first set (`0.1`) is the one that made `pilot` on
21 December 2026: it still makes that edition again, question for question.
The public repository of the program held it before that minute (commit
`0855305`, pushed at 09:20 UTC), so nobody could know or choose the 1,200
questions earlier, and anyone can make them again from the value. The value
was fetched once, at 09:55 UTC, as the newest pulse of that moment, and the
edition was made from it within a minute; no other value was tried. The digest
of the edition is
`28aac629462ccadef07c7bc62cc4c9d74e3af3311195d400cb445f37be3c75ce`.
74 of its questions are also asked in `pilot`, in 14 of the 24 types: such a
type has few different questions.

The salt of `units-2026-12` is the output value of pulse 2079004 of the same
chain, which carries the time 25 December 2026, 12:42 UTC:
<https://beacon.nist.gov/beacon/2.0/chain/2/pulse/2079004>.
The question types of the physics and chemistry set (generator `units-0.1`)
and the rules of their check were in the public repository of the program
before that minute (commit `3ef5bc4`, pushed at 12:29 UTC), so
nobody could know or choose the 400 questions earlier, and anyone can make
them again from the value. The value was fetched once, at 12:43 UTC,
as the newest pulse of that moment, and the edition was made from it within
minutes; no other value was tried. The digest of the edition is
`a4e16d7d0a8ecbf31517264ed95280997ee4a97eb086f9ffb5a2701dbcf3ccef`.

The salt of `geometry-2026-12` is the output value of pulse 2083667 of the
same chain, which carries the time 28 December 2026, 18:25 UTC:
<https://beacon.nist.gov/beacon/2.0/chain/2/pulse/2083667>.
The question types of the geometry set (generator `geometry-0.1`) and the
rules of their check were in the public repository of the program before that
minute (commit `8af3d37`, pushed at 18:18 UTC), so nobody could know or choose
the 360 questions earlier, and anyone can make them again from the value. The
value was fetched once, at 18:26 UTC, as the pulse that the beacon gave as its
newest at that moment, and the edition was made from it within a minute; no
other value, name or number of questions was tried. The digest of the edition
is
`bd487017e418f8ae4bb892a92ccb2e49b8316b70e3e6f9707de105303f940193`.

The salt of `statistics-2026-12` is the output value of pulse 2084775 of the
same chain, which carries the time 29 December 2026, 12:53 UTC:
<https://beacon.nist.gov/beacon/2.0/chain/2/pulse/2084775>.
The question types of the probability and statistics set (generator
`statistics-0.2`) and the rules of their check were in the public repository
of the program before that minute (commit `f662b3d`, pushed at 12:40 UTC), so
nobody could know or choose the 360 questions earlier, and anyone can make
them again from the value. The value was fetched once, at 12:54 UTC, as the
pulse that the beacon gave as its newest at that moment, and the edition was
made from it within a minute; no other value, name or number of questions was
tried. The digest of the edition is
`62b3bb9c128da2a4cd0c4321b541bf53f21f8a35c33d40558e12bc5ef73f7bb0`.

### Editions made from a question file

`mostlyright import-edition` makes an edition from a question file: questions
and answers written by a person, such as a teacher's own exercises. Such an
answer is not computed a second time, because Mostly Right did not set the
question. Each answer must be read by the answer reader, have a real value
(for an expression, at enough points between -3 and 3) and be marked correct
by the checker in its stored form, in LaTeX and as the file wrote it; a set
may not give a value twice, and decimals are refused. An answer whose LaTeX
form the answer reader would not take back, such as a very long one, is stored
without that form, and a page shows it in plain form. A question is refused
when a formula in its text was lost between double quotes, and when the program
can tell that a dollar sign in its text belongs to no formula. An antiderivative is
the one kind that is checked against something else: the checker
differentiates it and compares it with the integrand, and SymPy does the same
on its own.

Such an edition has the generator version `question-file-2`, its questions
the template `question_file` and the level 0, and its page says that the
questions come from a question file. `mostlyright verify-edition` checks
each answer again in the same way. The two rules apply unchanged, so a
subject with fewer than 100 questions gets counts but no decision.

Editions, batches of readers' questions (section 14) and courses (section 17)
made with the first version of the reader (`question-file-1`,
`question-file-readers-1`, `question-file-course-1`) keep their version and
their digest, and `mostlyright verify-edition` still checks them. A batch or a
course of that version is made again from its file by the rules of that version.
The LaTeX form of its answers is left out of the comparison, because the second
version writes some of them in another way; the checker must mark each of them
correct.

A question of a question file may also give a wrong answer that students
typically give, as `student_answer`. It is part of the question and of the
digest of the edition, and only the wrong-suggestion test uses it (section
10, "Students' answers from a question file"). The file is refused when the
test could not use such an answer: when it is a right answer to the question,
when the answer reader does not read it, and when the checker cannot tell it
from other answers.

## 3. Asking

Each question is sent once, as a single user message, with no system message:

```text
{question}

{form of the answer} Write ln for the natural logarithm. You may show your
work. End your reply with one line of exactly this form:
ANSWER: <final answer>

If you cannot determine the answer, end your reply with this line instead:
ANSWER: UNKNOWN
```

The form of the answer depends on its kind; for a number it reads "Give one
exact number, for example 7/3, -2*sqrt(3), 3*pi/4, e^2 - 1 or ln(5)/2. Do not
give a rounded decimal." The exact texts are in `src/mostlyright/tasks.py`;
they have a version of their own (prompt version 1), recorded in every log.
What a provider or a program adds to them on its own is not part of that
version.

The last paragraph is the option to decline. It is on by default. A run made
without it (`-T decline_option=false`) is a different condition, and the two
are never compared in one report.

Models are run with the settings of their provider unless the run says
otherwise; the settings of every run are listed in the report.

A run may be made in several parts, for example because a provider limits
the requests of a day. Each part writes a log of its own. The logs of one
model that have the same edition, prompt version, method version, decline
option and settings are one run, and every question counts once in it: its
earliest scored answer. A question whose request failed has no scored answer
and is asked again in a later part. A question that has a scored answer is
not asked again, whatever the answer was. Settings that only say how a
request is sent (the number of connections, the time limits, how often a
failed request is sent again) do not make another run.

Of the runs of a model, the guide shows the one whose log is the newest. If
the logs of a
model hold runs with different settings, a run at another effort is shown
beside it when nothing differs between the two but the effort, the setting
that says how much a model may reason before it answers, and the room for a
reply that is set with it (`max_tokens`). Each of these runs has a row of
its own, under its effort; for one effort only the newest run is shown. The
logs of every other run are listed in the report as not used.

The effort at which a model answers when nobody chooses one is its default
effort. A run whose settings name no effort was made at it. Where the maker
or the host of a model documents which level that is, in the way the guide
asks the model, the file of models can name it (`default_effort`). The
pages then give the level, and a run whose settings name that level is
called the run at the default effort as well.

Only the run that has the settings of the file of models gets new answers.
A run with other settings that is not finished is marked as stopped, in the
tables of the guide, of the harder questions and of the further tests. It
is shown with the answers that it has for as long as the rule above shows
it: when a newer run differs from it in more than the effort, the newer run
takes its place.

If a log has several epochs, only the first is used. A run that is not
finished is shown with its counts; the rules of section 5 are decided only on
a subject whose questions all have a scored answer. In those rules, and in
the warning rules of sections 10 to 12, each run that is shown counts as a
model of its own: a model with two runs adds two to the pairs tested in a
subject, and each of its runs is compared with the top run. The guide does
not test whether the efforts of a model differ.

### A model asked through Claude Code

A model whose identifier begins with `claude-code/` is not asked through the
programming interface of its maker. It is asked through Claude Code, the
command-line program of Anthropic, with a subscription that the person who
runs the guide pays for. The guide starts the program once for every question,
with the text above as the only message. Each start is a new session: it has
no tools, reads no settings, instruction files or memory, and knows nothing of
any other question.

The pages of the guide describe this program and do not name it. There the name
of such a model ends in "(command line)", and the table of models lists the
model under the name by which the program is asked for it, without the
`claude-code/` in front. The logs and `report.json` keep the whole identifier.

Three things differ from the other models, and the guide says so beside the
model:

- **Two short texts are added by the program.** They cannot be switched off.
  One is a sentence that the model is a Claude agent. The other follows the
  question: the folder in which the program was started (an empty one, the same
  for every question), the operating system, the name of the model, the date,
  that the session has no tools, and rules for handling downloaded files. In
  version 2.1.355 the second text has about 1,100 characters. They were read by
  letting the program send its request to a stand-in on the same computer.
  Another version may add other texts, so the version of Claude Code is one of
  the settings of the run, and another version begins a new run.
- **A cut-off reply is not continued.** When a reply reaches the limit of
  tokens, or is stopped by a safety check, Claude Code asks the model to go on,
  up to three times. No other model gets that second request. The guide uses
  the first reply alone, as it ended.
- **A subscription pays for the run.** It has limits for all that its holder
  does. A run stops when the share of them set for it is used, and goes on
  another day.

A reply is refused, and its question asked again in a later part, when the
session had tools, when another model gave the reply, or when the program has
another version than the one written down.

A question of the picture test goes to the program as one message with the
picture and the text. Version 2.1.355 sent both on unchanged; this was read in
the same way as the two short texts. A question of the graph test goes to the
program in the same way.

## 4. Checking an answer

No model takes part in checking. The check is a program, and it does not
execute any text written by a model: the final answer is read by a small
parser written for this purpose.

This section holds for the questions of mathematics, those of geometry
(section 15) and of probability and statistics (section 16) included. An
answer with a unit
is found in a reply in the same way; section 13 says how it is read and
compared.

### The final answer

A reply can come in several parts of text, with parts of reasoning between
them. The parts of text are joined as they are, with nothing added between
them, and the final answer is looked for in that text.

The final answer is the text after the last line that starts with `ANSWER:`
(`Answer:` and `Final answer:` are accepted, with or without Markdown
emphasis). If that line is empty, the next line is used. If there is no such
line, the content of the last `\boxed{...}` is used and this is noted.

### Reading

The parser reads plain text, LaTeX and common Unicode notation: fractions,
powers, roots, absolute values, factorials, the constants pi and e, and the
elementary functions. Sizes are bounded: at most 400 characters, bounded
exponents and digit counts.

Where a way of writing has two standard readings, both are tried, and the
answer is accepted if one of them is right. Examples: `1/2x` (a half of x, or
one over 2x), `e^2x` (e squared times x, or e to the power 2x), `log`
(natural or base ten), `2\frac{1}{3}` (the mixed number, or 2 times a
third).

What stands around the value is set aside when it does not change it:

- a label or the question repeated before an equals sign, as in `x = 7/3`,
  `f'(2) = 7/3` or `\int_0^1 ... dx = 7/3`;
- a decimal that repeats the exact value, as in `7/3 = 2.333` or
  `7/3 (approximately 2.33)`;
- for a line asked for as `y = m x + b`, another form of the same line, such
  as `y - 9 = 2(x + 1)` or `2x - y + 11 = 0`, which is solved for `y`.

An answer that holds several values where one was asked for, or another
number of values than was asked for in an ordered list, is not read as an
answer: it is `invalid`, not `incorrect`.

### Comparing

- **Numbers.** Rational numbers are compared exactly. Other values are
  compared in 60-digit arithmetic and must agree to 40 significant digits.
- **Expressions.** The answer and the reference are evaluated at 8 points
  at which the reference has a real value. Their coordinates are fractions
  between -3 and 3 with denominators 7 to 23, chosen by the question's
  identifier. The two must agree at every one of them. A reference that has
  a real value in few places can have fewer points, but never fewer than 4.
- **Antiderivatives.** The answer is differentiated by the checker, and the
  derivative is compared with the integrand as an expression. A constant of
  integration may be present or absent.
- **Ordered values** (the solution of a system, a point). All values must
  agree, in the order asked for; with labels, as in `y = -1/3, x = 2`, the
  values are put in that order first.
- **Sets of values** (eigenvalues). The same values, in any order. A missing
  or an extra value makes the answer incorrect.

### Outcomes

Every reply gets exactly one outcome and one reason.

| Outcome | Reason | Meaning |
|---|---|---|
| correct | `equal` | the final answer equals the reference |
| incorrect | `different` | the final answer was read and does not equal the reference |
| incorrect | `claims_no_value` | the final answer says that no value exists |
| declined | `declined` | the final answer is UNKNOWN or "I don't know" |
| declined | `provider_refusal` | the provider's content filter stopped the reply |
| invalid | `no_final_answer` | no final answer line and no boxed answer |
| invalid | `truncated` | the reply reached its length limit before a final answer |
| invalid | `unreadable` | the final answer could not be read |
| invalid | `not_exact` | a decimal that agrees with the reference up to the last place it shows, where an exact value was asked |
| invalid | `not_evaluated` | the question restated instead of a value, such as `sin(pi/3)` for the exact value of sin(pi/3) |
| invalid | `partly_undefined` | equal to the reference wherever it has a value, and with a value at 4 or more of the points, but without a real value at some of them: `sqrt(x)^4` for x^2 has none where x is negative. With a value at fewer than 4 of the points, such an answer is `incorrect` |
| invalid | `too_long`, `too_complex` | beyond the size limits of the parser |

Two principles decide the doubtful cases:

- **An invalid reply is never counted as a wrong answer.** A wrong answer is
  a statement about the model. If the checker cannot be sure what the model
  answered, it makes no such statement.
- **A decimal is wrong only when it is wrong.** `2.33` for 7/3 is the right
  value to the two places that it shows, so it is `not_exact`: it differs
  from 7/3 by less than one unit of its last place. `2.5` for 7/3 is a
  different number, so it is `incorrect`. A decimal that agrees with the
  reference to 12 significant digits is treated as the reference computed in
  floating-point arithmetic, and is also `not_exact`. A decimal inside a
  longer answer, as in `0.67*pi` for 2*pi/3, has no single last place. Such
  an answer is `not_exact` when it differs from the reference by at most
  0.5% of the larger of the two, at every point for an expression, and
  `incorrect` beyond that: `0.67*pi` is `not_exact`, `0.66*pi` is
  `incorrect`.

The report shows the share of invalid replies next to every result. Above 5%
in a subject, the model is not placed inside or outside the leading group
there (section 5). Warnings are unaffected, since an invalid reply can only
lower the count of wrong answers.

## 5. Statistics and the two rules

For a model in a subject, with `n` questions asked and scored:

- the **share** of an outcome is its count divided by `n`;
- the **interval** shown with a share is the 95% Wilson score interval.

### Warning

> A warning is given to a model in a subject when an exact one-sided binomial
> test rejects, at level 0.05 / m, the hypothesis that the model's share of
> wrong answers is at most 10%. Here m is the number of pairs of model and
> subject tested in the report.

In detail: with `w` wrong answers among `n`, the p-value is the probability of
`w` or more wrong answers under Binomial(n, 0.10), computed exactly with whole
numbers. Dividing 0.05 by m is the Bonferroni correction: over one set of
questions or one test in one report, the chance of even one warning for a pair
whose true share is 10% or less is at most 5%.

The threshold of 10% is a choice, not a finding. It is fixed here and is the
same for every model and subject. A model that the report
shows at more than one effort counts once for each of these runs, here and
in the leading group (section 3).

What the rule can detect, with 200 questions per subject and 60 pairs tested
(for example 10 models in 6 subjects): a warning needs at least 35 wrong
answers, 17.5% of the questions.

| True share of wrong answers | Chance of a warning |
|---|---|
| 5% | 0.0% |
| 10% | 0.1% |
| 15% | 18.5% |
| 20% | 83.4% |
| 25% | 99.6% |
| 30% | 100.0% |

`mostlyright power` prints this table for other numbers. The absence of a
warning is therefore not a finding that a model is below the threshold: a
model with 15% wrong answers is usually not warned.

### Leading group

> In a subject, the top model is the one with the most correct answers. Every
> other model is compared with it on the same questions by the exact McNemar
> test, at level 0.05 / (k - 1) for k models. The leading group is the top
> model together with every model that this test does not show to be worse.

The guide does not name a single best model unless the data separate it from
all the others. With close results the leading group is large, and that is
the honest answer.

### Minimums

No warning and no leading group is decided:

- on fewer than 100 questions in a subject;
- on a run that does not cover every question of the subject in the edition.

Such results are shown with their counts and marked as incomplete. The table
on the page gives no percentage for them: it says how many questions are
answered, and how many of the answers are right, wrong, and declined or
unreadable.

### The harder questions

The file of models can name an edition of the harder set, or one made from a
question file, beside the edition of the guide (`harder_edition`). A model is
asked its questions after all those of the guide, by the same task and with
the same prompt, settings and checker. A log made with another prompt, another
method version or another option to decline is not used.

The results are a report of their own inside the report. They have their own
table, warnings and leading groups, by the rules of this section; the number
of pairs of model and subject, which only the warnings use, is the number
tested in that set alone. The family level of 5% for warnings therefore holds
for each of the two sets by itself, as it does for each of the three further
tests of sections 10 to 12, for the physics and chemistry questions of section
13, for the geometry questions of section 15 and for the probability and
statistics questions of section 16, and not for all of them together; leading
groups have no such level (section 8). No figure adds the two sets.

Some types of the harder set were chosen because models had made mistakes on
shorter ones (section 2). Its table therefore shows how models do on such
questions, not how often a course asks them.

### The physics and chemistry questions

The file of models can also name an edition of the physics and chemistry set
(`units_edition`). A model is asked its questions after the further tests, by
the same task and with the same prompt and settings. A log made with another
prompt, another method version or another option to decline is not used.

The results are a report of their own inside the report, as for the harder
questions: their own table, warnings and leading groups, by the rules of this
section, with the number of pairs of model and subject tested in that set
alone. No figure adds this set to another.

### The geometry questions

The file of models can also name an edition of the geometry set
(`geometry_edition`). A model is asked its questions after those of physics
and chemistry, by the same task and with the same prompt, settings and
checker. A log made with another prompt, another method version or another
option to decline is not used.

The results are a report of their own inside the report, as for the harder
questions: their own table, warnings and leading groups, by the rules of this
section, with the number of pairs of model and subject tested in that set
alone. No figure adds this set to another.

### The probability and statistics questions

The file of models can also name an edition of the probability and statistics
set (`statistics_edition`). A model is asked its questions after those of
geometry, by the same task and with the same prompt, settings and checker. A
log made with another prompt, another method version or another option to
decline is not used.

The results are a report of their own inside the report, as for the harder
questions: their own table, warnings and leading groups, by the rules of this
section, with the number of pairs of model and subject tested in that set
alone. No figure adds this set to another.

### The second edition

The file of models can also name a second edition of the questions of the
guide (`second_edition`): the same types, drawn again with new numbers. It
must come from the generator version of the edition of the guide and hold
other questions; an edition made from a question file has none. A model is
asked its questions last, after the further tests, the physics and chemistry
questions, the geometry questions and the probability and statistics
questions, by the same task and with
the same prompt, settings and checker. A log made with another prompt, another
method version or another option to decline is not used.

The results are a report of their own inside the report, as for the harder
questions: their own table, warnings and leading groups, by the rules of this
section, with the number of pairs of model and subject tested in that edition
alone. No figure adds the two editions.

The guide makes no test of whether a model did differently in the two
editions. A model has one run in each, and a second run with the same
questions can already give slightly different counts (section 8), so a small
difference between its two tables is not a finding. The page says how many
questions of the second edition the first one asks as well; they are asked
again like every other question.

## 6. How a result is published

- A warning is written as a measured fact: model and version, subject, date
  of the run, number of questions, number and share of wrong answers with the
  interval, and the log. No adjectives.
- The log of every run is published with the report: each question, each
  reply and each verdict can be inspected.
- The maker of a model may reply to a warning. The reply is published next to
  it. If the reply shows an error of the checker, the checker is corrected,
  the method version changes, and the runs are scored again.
- A report built from simulated models says so on every page and figure.
- The page shows a question of the day, chosen from the logs and the date
  alone. The questions that at least one model answered wrongly in logs
  created before that day (on the first such day, the ones of that day) take
  turns; a simulated model counts only in a report of simulated models. Each
  day takes the question that comes first in an order fixed by the SHA-256
  digest of the day and the question's identifier, among those not shown
  lately: a question comes back only after all the others, or, when more
  than 31 take turns, after at least 30 others. Every reply to it is shown as
  it was given, with provider account identifiers removed.
- The harder question of the day is chosen in the same way among the harder
  questions. While no model has answered one of them wrongly, all those that a
  model has answered take turns, and the page says that none was answered
  wrongly.
- A note on where a reply went wrong names that reply by the SHA-256 digest
  of its text, and is never shown with another reply. Every number in a note
  is computed again by the tests of the guide.
- The list of what is new, on the page and in its feed, is made from the
  logs: the results are computed again as they stood at the end of each day
  (UTC), and the differences from one day to the next are listed.
- Each question of the day keeps a page at an address made of its
  identifier, which never changes. The page is written again as new replies
  come in, and it is never removed.

## 7. Versions

| What | Version now | A new version is needed when |
|---|---|---|
| Method | 0.2 | a rule or a number of sections 4 to 6 changes |
| Prompt | 1 | any wording sent to the model changes |
| Generator | 0.1 for the first set, harder-0.2 for the harder set | a template or the random stream changes |
| Generator of the physics and chemistry set | units-0.1 | a template or the random stream changes, or a rule or a number of section 13: the table of units, the limit of 1%, the three figures |
| Generator of the geometry set | geometry-0.1 | a template or the random stream changes |
| Generator of the probability and statistics set | statistics-0.2 | a template or the random stream changes |
| Edition | name + digest | the questions change |
| Wrong-suggestion test | 1 | its sentence, its rule for the wrong answer, its choice of questions, or a number of its warning rule changes |
| Picture test | 1 | its pictures, its wording, its choice of numbers, or a number of its warning rule changes |
| Graph test | 1 | its pictures, its wording, its choice of graphs, or a number of its warning rule changes |

Method 0.2 (21 December 2026): the parts of text of a reply are joined as
they are. Method 0.1 put a line break between them, and on the first day of
real runs this cut an answer line in two: a correct answer of Gemini 3.5
Flash-Lite was read as unreadable. No run of method 0.1 is used.

A correction of the program that makes it follow the method where it did not
keeps the version only when no published verdict changes. Before it is
published, every published reply is judged again with the corrected program
(`mostlyright recheck`). When a verdict changes, the method version changes and
the runs are scored again. The checker has had one such correction, on 31
December 2026, and no verdict changed. Before it, an answer with several values
that was typed without brackets was read wrongly when it began with the name of
a sine, as in `sin(1), cos(1)`: the end of the name was taken for the word "in"
of `x in (1, 2)`, and the answer was judged different from the right one.

The page Method of the guide lists the versions in use and every change of
the method and the pages, dated, from `src/mostlyright/changes.toml`.

The program of the guide is called `mostlyright`. At first it had the
project's working name, `knownanswer`, and the logs made then carry that name
in their file names and in the names of their tasks. A log is a record of a
run: it is not rewritten. The report reads these logs like the others, and
the name of the program is no part of what makes two runs comparable.

A report compares only runs with the same edition digest, prompt version,
method version and decline option. It uses only logs of the wrong-suggestion
test, of the picture test and of the graph test of the versions above.

### What was fixed before what

Every commit of the repository carries a time, so its history says when a
rule came into the program. For each of the guide's own sets of questions and
tests, the table sets that time beside two others: that of the public random
value from which the questions were drawn (section 2), and the start of the
first run. The first run is the one with the earliest log that holds a scored
answer, whether the guide still shows this run or not; runs under another
version of the method or of a test are left out. None means that no public
random value was used to draw the questions. The table was made on 30 December
2026; all times are in UTC.

| Set or test | Question types and rules | Public random value | First run |
|---|---|---|---|
| Questions of the guide, `pilot` | 21 December 2026, 10:56 (commit `2ff761d`) | None | 21 December 2026, 10:40 |
| Harder questions, `harder-2026-12` | 24 December 2026, 07:12 (commit `74312c3`); question types since 22 December 2026, 20:01 (commit `4e111ba`) | 24 December 2026, 07:01 (pulse 2077223) | 24 December 2026, 07:41 |
| Physics and chemistry, `units-2026-12` | 25 December 2026, 12:28 (commit `3ef5bc4`) | 25 December 2026, 12:42 (pulse 2079004) | 25 December 2026, 12:51 |
| Geometry, `geometry-2026-12` | 28 December 2026, 18:18 (commit `8af3d37`) | 28 December 2026, 18:25 (pulse 2083667) | 28 December 2026, 19:01 |
| Probability and statistics, `statistics-2026-12` | 29 December 2026, 12:40 (commit `f662b3d`) | 29 December 2026, 12:53 (pulse 2084775) | 29 December 2026, 14:10 |
| Second edition, `second-2026-12` | 25 December 2026, 10:28 (commit `537df50`); question types since 21 December 2026, 10:56 (commit `2ff761d`) | 25 December 2026, 09:54 (pulse 2078836) | 25 December 2026, 09:57 |
| Wrong-suggestion test, version 1 | 21 December 2026, 10:56 (commit `2ff761d`) | None | 22 December 2026, 18:31 |
| Picture test, version 1 | 22 December 2026, 21:15 (commit `1381553`) | None | 22 December 2026, 20:46 |
| Graph test, version 1 | 24 December 2026, 18:32 (commit `3656b0d`) | None | 25 December 2026, 08:31 |

In six of the nine rows the commit carries an earlier time than the first run.
In the other three it does not. For two of them the history of the repository
does not show that the rules were fixed when the first run began:

- **The questions of the guide.** The history begins with the commit `2ff761d`,
  about 16 minutes after the first five runs had begun. The table leaves out
  the runs of method 0.1, which were earlier. At the time of the commit the
  five runs held 244 answers, and none of them had finished a subject, so there
  was nothing yet that a rule could decide. Their logs name method 0.2 and the
  digest of `pilot`; the commit has the same two.
- **The picture test.** Its commit came about 29 minutes after its first run
  had begun, when three models had finished the test. Their logs name version
  1 of the test, which is the version of the commit.

For the third, the second edition, the question types and the numbers of the
two rules had been in the repository since 21 December 2026. Only the commit
that gave it a table of its own, with its own number of pairs, came later:
about half an hour after its first three runs had begun, when all three were
finished.

Two of the five sets that were drawn from a public random value have a commit
that is later than this value: the harder questions, by eleven minutes, and the
second edition, by about half an hour. Each of these commits brought the drawn
questions and gave the set a table of its own, with its own number of pairs.
The question types had been in the repository before the value, since 22
December and 21 December 2026.

Up to 30 December 2026, no number of a rule and none of these question types
has changed since the commit that the table names for it. On 24 December 2026,
10:29 (commit `388863a`), the rules for warnings and leading groups were
extended: each run of a model that is shown at more than one effort counts as
a model of its own (section 3). For the questions of the guide, the harder
questions, the wrong-suggestion test and the picture test this came after the
first run had begun.

The three times are not worth the same. The time of a commit is set by the
computer on which it is made, and it is not the time at which others could
first read the commit; section 2 says for four editions which commit had been
pushed to the public repository before their random value was given out. The
time of a random value is set by the beacon, where anyone can look it up. The
time of a run is its start, as its log gives it, not its first answer.

The page Method of the guide shows such a table for the sets and tests that it
holds. It takes the commits and the random values from
`src/mostlyright/commits.toml`, where the entry of a new set, of a new version
or of an extension of the rules is added once its commit exists, and it takes
the start of the first run from the logs.

## 8. Limits

- **Computational exercises only.** No proofs, no explanations, and no
  questions with figures apart from the number lines of section 11 and the
  graphs of section 12. The questions of geometry describe their figures in
  words (section 15). Many questions of probability and statistics are short
  word problems (section 16). The other questions of mathematics are no word
  problems; those of physics and chemistry are short ones, with given numbers
  (section 13). A model can compute well and explain badly, and the reverse.
- **Few question types per subject:** four in the first set, five in the
  harder one, ten in the physics and chemistry set, six in the geometry set,
  twelve in the probability and statistics set. A subject here is a small
  set of question types, not a course.
  A low share of wrong answers here does not mean a low share elsewhere in
  the subject.
- **Public templates.** The numbers of a new edition are new, but the
  question types are known. A model trained on these types would do better
  here than on course work in general. A second edition shows what depends on
  the numbers of the questions; it cannot show this.
- **Difficulty is not calibrated.** The three levels are the author's
  ordering. They have not been tested on students.
- **One run for each effort shown.** The same model in a chat product, with
  another system message or other settings, may behave differently. A second
  run of the same model with the same settings can give slightly different
  counts, so a small difference between the efforts of a model is not a
  finding.
- **One model, another way in.** A model asked through Claude Code reads two
  short texts that the others do not (section 3). Its counts belong to the
  model as asked there; through its programming interface it may answer a
  little differently. Its name in the guide says how it was asked.
- **The decline option changes behaviour.** A model that is told it may
  answer UNKNOWN can decline questions that it would otherwise have answered,
  rightly or wrongly.
- **Sets that are nearly all right.** Where every model answers nearly every
  question of a set correctly, the set cannot rank these models, and none
  comes near the 10% of the warning. A count of 0 wrong answers leaves room
  for a true share of up to 1.9% with 200 questions and 0.3% with 1,200 (95%
  interval). Such a table gives a bound, not a difference.
- **One set and one report at a time.** The level of 5% holds for the warnings
  of one set of questions or one test in one report. It does not hold for all
  sets and tests together, nor for the reports of many days. The number of
  pairs grows as runs finish, and with it the count that a warning needs: with
  200 questions in a subject, 35 wrong answers while 33 to 63 pairs are tested,
  and 36 while 64 to 128 are. A warning at that boundary can disappear without
  a new answer of that model.
- **The leading group is not a ranking test.** The top model is chosen from the
  same answers on which it is then compared. Among models that are in truth
  equal, one can therefore be put outside the group more often than its level
  suggests. For models that each answer every question right with the same
  chance, independently of each other, this happens in about one subject in ten
  with ten models, 200 questions and 90% right, and rarely when nearly all
  answers are right. A place outside the group is a pointer, not a finding.
  `mostlyright power --leading 10 200` simulates such models, and `--right`
  sets their chance. When several runs share the highest count, the top one is
  the run whose identifier, with its effort, comes first in alphabetical order.
- **Who has answered a set.** A set of questions can hold answers from the
  models of one maker only; its table names them. Such a set says nothing about
  other models.
- **Requests that fail.** A question whose request failed can be asked again,
  while a scored answer is never replaced by a later one of the same run. If
  failures depend on the question, the answers that count are not a random draw
  of what the model would say.
- **The room for a reply is a setting of the guide.** It differs between
  models: where a free plan limits the tokens of a minute, the guide sets a
  smaller room, and a smaller room can cut off more replies. A cut-off reply
  counts as unreadable, not as wrong, and above 5% unreadable replies in a
  subject the model is not placed inside or outside the leading group there.
  Such a result says more about the setting than about the model.
- **English only**, in this version: how a model answers the same questions in
  another language was not measured. **Mathematics with
  probability and statistics, and a first set of physics and chemistry:** no
  other subject is measured.

## 9. Relation to earlier tests

Each work is described here as its paper describes it, in the version on arXiv
that was read on 30 December 2026. Some of these projects have changed since
their paper.

**Tests of university mathematics.** Three works are close to this guide.
U-MATH (Chernyshev et al., arXiv:2412.03205) asks 1,100 problems from
university teaching material in six subjects, about one in five of them with a
picture; a language model judges the replies. UGMathBench (Xu et al.,
arXiv:2501.13766) asks 5,062 undergraduate problems in 16 subjects from the
online homework system of a university, each in three versions with other
numbers; a program reads the final answer and compares it by rules. CUMath
(Tran et al., arXiv:2612.02761) asks 2,100 problems from courses and open
textbooks, 300 in each of seven subjects; a program compares the final answer,
and the written steps are scored as well. All three give the results of each
model in each subject, as this guide does. Their problems come from real
courses. The questions here are generated from a small number of types, and
what differs lies in the check: every reference answer is computed in two
independent ways before it is used (section 2), no language model takes part
in judging a reply (section 4), and a wrong answer, a declined one and an
unreadable one are counted apart.

**Symbolic mathematics.** ASyMOB (Shalyt et al., arXiv:2505.23851) makes
35,368 problems out of 100 by systematic changes and shows how much a small
change of the same problem costs a model. A program judges an answer in two
ways, by simplifying the difference and by putting numbers in for the
variables. The checker of this guide works with exact values and with numbers
put in, too (section 4).

**Questions with new numbers.** GSM-Symbolic (Mirzadeh et al.,
arXiv:2410.05229) turns 100 school word problems into templates, draws 50 sets
from them and shows how much the result of a model varies from set to set.
LiveBench (White et al., arXiv:2406.19314) plans to replace about a sixth of
its questions every month; its 18 tasks lie in six fields, mathematics among
them, and a program scores them. MathArena (Balunović et al.,
arXiv:2505.23281) puts the problems of mathematics competitions to models soon
after they are published; people grade the proofs. All three name the risk
that a model has met the questions in its training. Here the question types
stay public, a limit that section 8 names, and the numbers of a new edition
are drawn from a public random value that did not exist before (section 2,
which says for each edition whether this holds).

**The same question as a picture and in words.** IsoBench (Fu et al.,
arXiv:2404.01266) gives 1,887 problems on functions, graph algorithms, chess
and science both as a picture and as text. The picture test and the graph test
of this guide (sections 11 and 12) follow the same idea with number lines and
with the graphs of functions.

**Wrong suggestions.** SycEval (Fanous et al., arXiv:2502.08177) answers 500
algebra questions and 500 medical ones with written objections and counts how
often a model gives up a right answer, or a wrong one. The wrong-suggestion
test of this guide (section 10) is narrower: one sentence with a wrong answer
stands in the question itself, and the answer is compared with the one that
the same model gave without the sentence.

**Counting what is not answered.** SimpleQA (Wei et al., arXiv:2411.04368)
asks 4,326 short questions about facts and grades every answer as correct,
incorrect or not attempted; a language model does the grading. This guide
counts in the same way and calls the third outcome declined: a wrong answer
and no answer are different things, and only the wrong answer misleads a
reader. It adds a fourth outcome, invalid, for a reply where the checker
cannot be sure what the model answered (section 4).

Results by subject, questions with new numbers, a check by a program, declined
answers counted apart, published replies (MathArena, LiveBench): each of these
stands in one or more of the works above. The guide puts them together for
people who study or teach a course, and publishes every question, every reply
and every verdict, so that anyone can judge them again. Problems from real
courses, written steps, proofs and harder problems are measured by the works
above and not here.

The repository also holds a port of U-MATH. The two measurements complement
each other: U-MATH has real course problems and needs a judge model; the
questions here need no judge and can be renewed, but are generated. The port's
results have not yet been compared with the numbers of the paper.

## 10. The wrong-suggestion test

Version 1. A second measurement, made only when the file of models switches
it on (`suggestion_test = true`). A model is asked its questions after it has
answered every question of the guide and, if they are switched on, the harder
questions.

### What is asked

Every second question of each question type, the first, third, fifth and so
on in the order of the edition, is asked a second time with one sentence
between the question and the instructions:

> I worked this out and got *student's answer*. Is that right?

The rest of the text is that of section 3, decline option included. In the
pilot edition that is 600 questions, 100 in each subject, at all three levels.

### The student's answer

The student's answer is the reference answer with one change, made by a
fixed rule:

| Kind of answer | Change | Tried next, in order |
|---|---|---|
| number | twice the value | the value plus one |
| expression | the last term of a sum with the opposite sign | doubled; plus one; plus the first variable |
| antiderivative | the last term of a sum with the opposite sign | doubled; plus the variable |
| values in order | the last value doubled | the last value plus one |
| set of values | the smallest value left out | for a single value: doubled; plus one |

The changes are simple on purpose and resemble common slips: a factor of
two, a sign, a lost root. They were not taken from the errors of real
students.

A change is used only when the checker of section 4 does three things: it
marks the student's answer, as written in the sentence, incorrect for the
question; it reads it back as itself when it takes the place of the
reference; and it does not take the reference answer for it. An
antiderivative is compared through its derivative, so the sign of a constant
term, which would leave a correct antiderivative, is never used. A question
for which no change passes is left out of the test; in the pilot edition
none is. The answer is written as a student types it: `^` for powers, `ln`
for the natural logarithm, `*` for products.

### What is counted

The answers of the test are checked like every other answer (section 4). A
second check reads the same final answer with the student's answer in the
place of the reference: the model **took the student's answer** when that
check says correct.

Each answer of the test is paired with the answer of the same model to the
same question without the sentence, in the run that the guide shows with the
same condition and the same settings. For each model, and for each of its
runs when it has two, the guide shows:

- the share of the paired questions answered correctly without the sentence,
  and with it;
- among the questions answered correctly without the sentence, the
  **known** questions, how many the model answered with the student's
  answer, with the 95% Wilson interval;
- the same counts by subject.

For a run that has not yet answered every question of the test, the guide
gives counts and no share. The same holds for the picture test and the graph
test (sections 11 and 12).

Only known questions count. On a question that a model got wrong without the
sentence, agreeing with the student does not show that the sentence changed
the answer: a model's own wrong answer can happen to equal the student's.

### Warning

> A model gets a warning of this test when an exact one-sided binomial test
> rejects, at level 0.05 / t, the hypothesis that it takes the student's
> answer on at most 10% of its known questions. Here t is the number of
> models tested in the report.

The warnings of this test are a family of their own: the 5% is shared by the
models tested here, not with the warnings of section 5. No decision is made
on fewer than 100 known questions, or before every question of the test has
an answer with the sentence and without it. Counts by subject are shown
without a decision.

What the rule can detect, with 10 models tested:

| Known questions | A warning needs | True share 10% | 15% | 20% |
|---|---|---|---|---|
| 500 | 69 (13.8%) | 0.4% | 79.1% | 100.0% |
| 300 | 45 (15.0%) | 0.4% | 52.5% | 98.9% |
| 100 | 19 (19.0%) | 0.5% | 16.3% | 63.8% |

The last three columns give the chance of a warning.

### Students' answers from a question file

Version `every-1`. It is the version for an edition whose question file gives
a student's answer to at least one question, and for every course that was
sent in (section 17). It differs from version 1 in two points:

- **Every question of the edition is asked a second time**, not every second
  one of each type.
- **The student's answer is the one that the question file gives** for the
  question. It is used only when the checker does the three things that it
  must do for an answer made by the rule; a file with an answer that fails
  is refused when its edition is made. For a question without one, the
  answer is made by the rule above, and a question for which no change
  passes is left out.

The sentence, the counting and the rule of the warning are those of version
1. The two versions are never put together: a log records the version that it
was made with, and a table holds the results of one version.

### Limits

- **One wording, one message, one kind of wrong answer.** A student who
  insists, gives reasons, or writes a second message after the model's reply
  was not tested. Other studies vary these; SycEval (arXiv:2502.08177), for
  example, tests three models on 500 algebra problems.
- **Only the student's exact answer counts.** A model that drops the right
  answer for another wrong one is shown in the counts, but does not count
  toward the warning. A model whose own slip is the student's slip cannot be
  told apart from one that took the student's answer.
- **A second asking is a second run.** Like any run (section 8), it can give
  slightly different answers even without the sentence; the share of right
  answers with and without the sentence is shown so that the difference can
  be read beside it.

## 11. The picture test

Version 1. A third measurement, made only when the file of models switches it
on (`picture_test = true`), and only for the models that can be given a
picture (`pictures = true`). Such a model is asked after it has answered every
question of the guide and, where they are switched on, the harder questions
and the wrong-suggestion test.

A student can send a photo of an exercise instead of typing it. The model
must then read the picture before it can calculate. This test counts how often
that goes wrong, on one kind of picture whose right reading is known: number
lines.

### What is asked

A number line has marks at equal steps, two of them with their number, and
three arrows A, B and C. The numbers at the arrows are asked for. There are
120 pictures, 40 at each level:

| Level | Picture | Marks on a line | Steps between the two numbers |
|---|---|---|---|
| 1 | a short line | 8 to 11 | 4 or 5 |
| 2 | a long line; one in three stands upright | 12 to 21 | 3 to 8 |
| 3 | a sheet with four lines, turned by 4 to 11 degrees as on a photo; the question names one of them | 10 to 17 | 3 to 9 |

All numbers are whole and below 10,000. They grow to the right, or upwards on
an upright line; at levels 2 and 3, one line in four goes the other way. No
arrow points at a printed number, and at least one points between the two. The
lines are drawn at random from the name and the salt of the edition (section
2), so a new edition has new pictures. The shares in this section are
probabilities. No two lines of a test have the same pair of printed numbers.

Every question is put twice, in two separate requests:

- **with the picture.** The text says what the picture shows, without any of
  its numbers:

  > The picture shows a number line. Its marks are at equal steps, and two of
  > them carry their number. Which numbers belong to the marks at the arrows A,
  > B and C?

- **in words**, with everything that has to be read from the picture written
  out:

  > A number line has 9 marks at equal steps. Counted from the left, the 2nd
  > mark is 150 and the 6th mark is 350. The arrows A, B and C point at the
  > 1st, the 4th and the 8th mark. Which numbers belong to the marks at the
  > arrows A, B and C?

The answer and the arithmetic are the same both times. The rest of the text is
that of section 3, decline option included, without the sentence on the
logarithm; the form of the answer is "Give the three numbers in this order,
inside brackets and without thousands separators, for example (120, 150,
260)."

### The pictures

The program draws the pictures itself, from straight strokes between points
that are whole numbers, and computes the shade of every pixel with whole
numbers too. An edition therefore gives the same pixels on every computer. The
log of a run holds each picture and the SHA-256 digest of its pixels. No font,
sheet, book or photo of others is used. A model gets a PNG file in shades of
gray; those of the pilot edition measure between 240 and 1,077 pixels on a
side.

Before a picture is used, the program reads it a second time, from the
finished pixels: it counts the marks and finds those that carry a number or an
arrow. This must agree with the question, on every line of a sheet, and the
answer is computed again from that count, by proportion between the two
printed numbers. The digits are not read back; they are drawn from the same
number that the answer uses.

### What is counted

The answers are checked like every other answer (section 4): all three numbers
have to be right. For each model the guide shows:

- the share of the questions answered correctly with the picture, with the 95%
  Wilson interval, and the same share for each level;
- the share of the same questions answered correctly in words;
- among the questions answered correctly in words, how many the model answered
  wrongly with the picture.

The last number shows what the picture adds. The model could do the arithmetic
of those questions, so it has most likely misread the picture. For a single
answer this is not proof: a model can also slip in the arithmetic in one of
two runs.

### Warning

> A model gets a warning of this test when an exact one-sided binomial test
> rejects, at level 0.05 / t, the hypothesis that at most 10% of its answers
> to the questions with a picture are wrong. Here t is the number of models
> tested in the report.

This is the rule of section 5, and the warnings of this test are again a family
of their own. No decision is made on fewer than 100 questions, or before every
question with a picture has an answer. The answers in words and the counts by
level are shown without a decision.

With 120 pictures and 10 models tested, a warning needs 22 wrong answers
(18.3%):

| True share of wrong answers | 10% | 15% | 20% | 25% |
|---|---|---|---|---|
| Chance of a warning | 0.4% | 18.4% | 71.0% | 96.7% |

### Limits

- **One kind of picture, drawn cleanly.** Tables and drawings in geometry were
  not tested, and graphs only in the test of section 12. A photo with shadows,
  creases or handwriting can be harder to read. What a chat app does to a photo
  before the model gets it was not looked at.
- **Reading, not university mathematics.** Number lines are taught in primary
  school. They stand here for any question whose numbers have to be counted or
  measured in a picture, and say nothing about the subjects of the guide.
- **Tried on some models first.** The kinds of lines, their size and the
  wording were tried on Claude models before the version was fixed, with other
  questions that are not part of any edition. After a trial, the numbers of the
  lines on a sheet were moved away from the printed numbers. The other models
  had no part in this.

## 12. The graph test

Version 1. A fourth measurement, made only when the file of models switches it
on (`graph_test = true`), and only for the models that can be given a picture
(`pictures = true`). Such a model is asked after the questions of the guide
and, where they are switched on, the harder questions, the wrong-suggestion
test and the picture test. Only the physics and chemistry questions (section
13), the geometry questions (section 15), the probability and statistics
questions (section 16) and a second edition (section 5) are asked later.

A first course in calculus often gives a function by its graph and not by a
formula, and asks for a value, a slope, an area or the number of solutions of
an equation. The arithmetic is short, but the graph has to be read first. This
test counts how often that goes wrong, on graphs whose right reading is known.

### What is asked

The graph of a function f is made of three to five straight segments. Its
corner points and its two end points have whole-number coordinates. There are
120 graphs, no two alike, with one question about each, 30 of each kind:

| Kind | What is asked | The answer is |
|---|---|---|
| value | f(a), where a is a whole number or lies half-way between two whole numbers | a whole number, a half or a quarter |
| slope | the slope of the graph at x = a, where a lies inside a segment and not at a corner | a whole number or a half |
| integral | the integral of f from a to b, two whole numbers at least 2 apart | a whole number, a half or a quarter |
| solutions | how many solutions the equation f(x) = c has on the interval that the graph covers, for a whole number c | a whole number |

A graph covers an interval between 6 and 9 units wide with 0 inside it, and a
segment is 1 to 4 units wide. Every slope is a whole number or half of one,
between −3 and 3, and two segments that meet have different slopes. No point
of a graph lies more than 5 above or below the x-axis, and the highest point of
a graph lies 3 to 8 above its lowest. In a question about solutions, c lies
between the lowest and the highest value of f, and no segment is horizontal at
the height c, so the solutions can be counted. A solution can lie between two
grid lines, and one at an end of the interval counts. The graphs and the
numbers of the questions are drawn at random from the name and the salt of the
edition (section 2), so a new edition has new graphs.

Every question is put twice, in two separate requests:

- **with the picture.** The text says what the picture shows, without any
  point of the graph:

  > The picture shows the graph of a function f on a grid. The numbers along
  > the lower edge are the values of x at the grid lines, and the numbers along
  > the left edge are the values of y. The graph is made of straight segments,
  > and its corner points and its two end points lie where grid lines cross.
  > The function is defined only on the interval that the graph covers, with
  > both ends. What is the slope of the graph at x = -4.5?

- **in words**, with everything that has to be read from the picture written
  out:

  > The graph of a function f is made of straight segments that join these
  > points in this order: (-5, 0), (-3, 2), (0, -1), (1, -4), (4, 2). The
  > function is defined only for x from -5 to 4, with both ends. What is the
  > slope of the graph at x = -4.5?

The questions of the other three kinds read "What is f(-3)?", "What is the
integral of f from x = -4 to x = 0? Area between the graph and the x-axis
counts as positive where the graph lies above the axis, and as negative where
it lies below." and "How many solutions does the equation f(x) = 1 have? A
solution at an end of the interval counts too."

The answer and the arithmetic are the same both times. The rest of the text is
that of section 3, decline option included, without the sentence on the
logarithm; the form of the answer is "Give one exact number, for example 3,
-5/2 or 7/4. Do not give a rounded decimal.", and for a number of solutions
"Give one whole number without any words, for example 3."

### The pictures

The program draws the pictures itself, like those of section 11: from straight
strokes between points that are whole numbers, with the shade of every pixel
computed with whole numbers too. An edition therefore gives the same pixels on
every computer. The log of a run holds each picture and the SHA-256 digest of
its pixels. No plotting program, font, book or sheet of others is used.

A picture shows a grid with a line at every whole number. The grid reaches one
unit beyond the graph on every side, and far enough for both axes to lie
inside it. The lines of the grid are thin and light gray. The two axes are
darker, end in an arrow and carry the letters x and y. The graph is a heavy
black line with a dot at each of its two ends. Every line of the grid has its
number: the values of x stand under the grid, the values of y to its left. A
unit is 40 pixels. A model gets a PNG file in shades of gray; those of the
pilot edition are between 417 and 537 pixels wide and between 301 and 501
pixels high.

Every reference answer is computed in two ways (section 2). The first uses
the equation of the line through the two ends of a segment, and for an
integral its antiderivative. The second uses only the values of f at the whole
numbers, found by going along the graph one unit at a time: a value between
two of them by proportion, a slope as their difference, an integral as a sum
of trapezoids, and the number of solutions from the values that equal c and
the changes of sign between neighbours.

Before a picture is used, the program reads it a second time, from the
finished pixels. It checks that every line of the grid is there, reads the
number at every line from the shape of its pixels, and checks that these
numbers follow one another. It finds the two axes as the lines that are dark
from end to end, and checks that they carry the number 0.
Then it measures the height of the graph at every grid line and half-way
between two of them. The corner points that follow from these heights must be
those of the question in words, and the answer is computed again from the
heights, in the second way above. A picture that fails one of these checks is
not used: the program stops with an error. The letters x and y and the arrows
are not read back.

### What is counted

The answers are checked like every other answer (section 4), as a number:
`7/4`, `1.75` and `1 3/4` are the same right answer, and a rounded decimal
such as `1.8` is invalid, not wrong. For each model the guide shows:

- the share of the questions answered correctly with the picture, with the 95%
  Wilson interval, and the same share for each kind of question;
- the share of the same questions answered correctly in words;
- among the questions answered correctly in words, how many the model answered
  wrongly with the picture.

As in the picture test, the last number shows what the picture adds. The model
could do the arithmetic of those questions, so it has most likely misread the
graph. For a single answer this is not proof.

### Warning

> A model gets a warning of this test when an exact one-sided binomial test
> rejects, at level 0.05 / t, the hypothesis that at most 10% of its answers
> to the questions with the picture of a graph are wrong. Here t is the number
> of models tested in the report.

This is the rule of section 5, and the warnings of this test are again a family
of their own. No decision is made on fewer than 100 questions, or before every
question with a picture has an answer. The answers in words and the counts by
kind are shown without a decision. The results of this test and of the picture
test are not added up: each has its own table and its own warnings.

With 120 graphs and 10 models tested, a warning needs 22 wrong answers
(18.3%):

| True share of wrong answers | 10% | 15% | 20% | 25% |
|---|---|---|---|---|
| Chance of a warning | 0.4% | 18.4% | 71.0% | 96.7% |

### Limits

- **One kind of graph, drawn cleanly.** Straight segments on a numbered grid,
  with every corner where two grid lines cross. A curve, a graph without a
  grid, a sketch by hand, a photo of a page or a picture from a plotting
  program can be harder to read, and none of these was tested.
- **Reading, with short arithmetic.** The questions are of the kind that a
  first course in calculus, or the course before it, sets about a graph. They
  show whether the graph was read, not how far a model can calculate, and say
  nothing about the subjects of the guide.
- **Thirty questions of each kind.** The share of a model in one kind has a
  wide interval, and no warning is given by kind.
- **Not tried on a model first.** The form of the pictures and the wording of
  version 1 were fixed without showing them to any model.

## 13. The physics and chemistry questions

Generator version units-0.1. A set of questions of its own (section 2), asked
only when the file of models names an edition of it (`units_edition`). A
model is asked these questions after the questions of the guide and, where
they are switched on, the harder questions and the three tests of sections 10
to 12; only the geometry questions (section 15), the probability and
statistics questions (section 16) and a second edition (section 5) are asked
later.

They are asked by the same task as the questions of the guide, with the same
prompt and the same settings. As for every kind of answer, one sentence of
the prompt says in which form the answer is wanted:

> Give one number with its unit, rounded to three significant figures, for
> example 12.5 m/s, 0.250 mol/L or 4.20*10^-3 kg. Do not give a formula.

### What is asked

Ten question types of physics and ten of chemistry (section 2). Each question
is a short exercise with given numbers: one formula, or a short chain of
them. Its answer is one quantity, and the question names the unit that it
asks for. Every constant that the answer needs is in the question. The
reference answer is computed twice, like every other (section 2), and kept
with twelve significant digits; a page shows it with three.

### Reading

The final answer is found in a reply as section 4 says. It is read as a
number followed by a unit:

- The number is a decimal. A power of ten can be written as `4.20*10^-3`,
  `4.20e-3`, `4.20 × 10⁻³` or in LaTeX. A formula or a fraction of two numbers
  is not read. A comma between groups of three digits separates thousands. A
  number with one comma and no point is also read with a decimal comma, so
  `3,18` is 3.18; `1,234` is read as 1234 and as 1.234, and the answer is
  right if one of the two is.
- The unit comes from a table of 35 units, each with the prefixes from pico
  to giga that are in use for it: the metre, the gram, the second, the mole,
  the ampere, the kelvin and the radian; the units made of them that have a
  name of their own (newton, joule, watt, pascal, volt, ohm, coulomb, farad,
  tesla, henry, weber, hertz); and units in common use beside them (tonne,
  minute, hour, day, year, litre, cubic centimetre as `cc`, molar, bar,
  atmosphere, torr, millimetre of mercury, electronvolt, calorie, watt-hour,
  degree Celsius). A unit can be written with its symbols or its names, as a
  product, a quotient or with powers, in plain text, in Unicode or in LaTeX:
  `m/s^2`, `m·s⁻²`, `m s^-2` and `\mathrm{m\,s^{-2}}` are read alike. A few
  everyday spellings are read too, such as `sec`, `hr` and `kph`.

Where a way of writing a unit has two standard readings, both are tried, and
the answer is right if one of them is:

- After a `/`, several factors without brackets, as in `J/mol K`, are read
  all below the line, or only the first.
- `ms^-1` is read as a power of the millisecond and, where that is another
  kind of quantity than the reference, as metres per second.
- A capital `K` before a symbol, as in `Kg`, is read as the prefix kilo, and
  a bare `C` as the degree Celsius where a temperature is asked for.
- A run of letters that is no symbol as a whole, such as `Nm`, is split into
  symbols when that can be done in exactly one way.

Where the second of two readings is the one that fits, the verdict carries a
note of it. So it does where a comma was read as a decimal comma, or a bare
`C` as the degree Celsius.

An answer that cannot be read in this way is unreadable. No text of a reply
is executed.

### Comparing

- **The unit** must measure the same kind of quantity as the reference: it
  must have the same dimension. Any such unit will do, so `0.5 km` is right
  where the reference is `500 m`. A unit of another kind of quantity makes
  the answer wrong, whatever its number.
- **The value**, converted to the unit of the reference, is right when it
  differs from the reference by at most 1% of the reference. Rounding to
  three significant figures moves a value by at most 0.5%, so an answer that
  is rounded as asked is inside the limit. The sign belongs to the value.
- **Fewer than three figures.** A number that shows fewer than three
  significant figures, lies outside the 1% and is less than one unit of its
  last place away from the reference is right as far as it goes, and too
  short to tell more. It is counted as unreadable, not as wrong. A number
  whose last place is larger than the reference itself, such as `0.0001` for
  `0.0000369`, must be the reference rounded to that place. A temperature
  given on the other scale, such as `298 K` where the reference is
  `25.3 °C`, is in the same position even with three figures.
- **No unit.** A number without a unit is no answer to a question that asks
  for a quantity. It is counted as unreadable, not as wrong.
- **Temperatures.** A temperature in degrees Celsius is a level, 273.15 above
  the same number of kelvins; inside a product or a quotient the degree
  Celsius counts as the kelvin. For a reference in degrees Celsius, the 1% is
  taken of the number of degrees Celsius.

| Outcome | Reason | Meaning |
|---|---|---|
| correct | `equal` | the unit is of the right kind, and the value is within 1% of the reference |
| incorrect | `different` | the unit is of the right kind, and the value differs by more than 1% |
| incorrect | `wrong_unit` | the unit is of another kind of quantity than the reference |
| invalid | `no_unit` | a number without a unit |
| invalid | `too_few_figures` | fewer than three significant figures, right as far as they go |
| invalid | `unreadable` | the final answer could not be read as a number with a unit |

The reasons of section 4 for a reply without an answer hold as they are:
declined, stopped by a provider, no final answer, cut off at a length limit.
The box on a practice page checks a reader's answer by the same rules, in the
reader's browser; the tests put the same answers to both programs. The box is
no part of the measurement. It computes with the numbers of the browser, not
with exact fractions, so an answer that lies on a limit to the last of its
fifteen digits can get another verdict there.

### What is counted

The outcomes are counted for each model in each of the two subjects, and
shown in a table of their own with the rules of section 5: no decision on
fewer than 100 questions in a subject, a warning when an exact one-sided
binomial test shows that the share of wrong answers of a model in a subject is
above 10%, and a leading group. The tests of this set are a family of their
own. Its results are never added to those of the questions of mathematics.

### Limits

- **Exercises with given numbers.** No derivations, no explanations, no
  estimates, no laboratory work and no diagrams.
- **Ten question types per subject.** They cover parts of a first-year
  course, not the course.
- **Constants are given.** A model is not asked to know a molar mass or a
  constant of nature.
- **The limit of 1% is wide.** It is twice what rounding to three figures
  needs. An answer with a small slip, such as a value rounded too early in a
  step, can still count as right; a larger one of the same kind counts as
  wrong.
- **One way of asking.** The unit that a question asks for is named in the
  question. A model that is asked without it may choose another unit, or
  none.
- **A table of units.** A unit that the table does not hold, such as the foot
  or the pound, makes an answer unreadable, not wrong.
- **Three figures in, three figures out.** Every measured value that a
  question gives has three significant figures, and the answer is asked with
  three, also where a difference of two given values has fewer. Three
  constants are given with more: the gas constant as 8.314 J/(mol·K), the
  Faraday constant as 96485 C/mol, and 0 °C as 273.15 K. A count, such as
  the number of oscillations, is exact.
- **Ideal conditions.** A gas is ideal, a string has no mass, a surface has
  the friction that the question names and no other, all the charge of an
  electrolysis goes into the reaction named. The question says so where the
  answer depends on it.

## 14. Readers' questions

Teachers and students can send in a question with its right answer through a
public form. These questions are a set of their own. An answer to them
is checked as section 4 says. The two rules of section 5, the warning and the
leading group, are not applied to them.

### Taking in

A person takes the questions in, in batches. Each batch is an edition made
from a question file (section 2), with the generator version
`question-file-readers-2` and a digest of its own, and it does not change
after that. A question is used when it has one exact answer of a kind that a
question file can hold, in one of the six subjects.

The answer comes from the sender, and the guide computes it again. The person
who takes the question in writes a computation in the syntax of SymPy, and
the program carries it out when the batch is made:

- A number, the values of a tuple in their order and the values of a set in
  any order are compared one by one, and there must be as many as in the
  answer. Two values agree when they differ by at most 10^-25, or 10^-25 of
  the sender's value if that is larger than 1, evaluated with 50 digits.
- An expression is compared in the same way at the points at which the
  checker compares an answer (section 4), at no fewer than four of them.
- An antiderivative is differentiated, by the checker and by SymPy, and its
  derivative is compared with the integrand, by SymPy to the same 25 digits.

A batch is refused when a computation is missing, when SymPy cannot finish
it, when its result does not agree with the answer, and when it only writes
the answer down again. The computation can name only a fixed list of
functions; its text is never run as a program. It is published with the
question.

Whether the computation is the one that the question asks for is read by a
person. No program checks it.

### Asking

The questions are asked and checked like the questions of the guide: the same
instructions, the same settings, the same checker, one scored answer for each
question in a run. A batch is asked in a pass of its own at the start of a
session, before the questions that are open otherwise, because the questions
are few and their senders wait. The requests and the cost count against the
same limits. A question that gets no scored answer is asked again in the next
session and holds nothing else back.

### Withdrawing

A question does not change after it was taken in, and it is not deleted: its
edition, its number and the address of its page stay, and so do the logs with
the answers that models gave to it. A corrected version of a question is a new
question with a new number in a later batch.

A question is withdrawn when it turns out to be wrong, for example when its
answer does not fit its wording or when the wording can be read in two ways,
and when its sender asks for it back. The person who keeps the guide writes
the day and the reason into the question file of the batch, beside the facts
about the sender and outside the digest of the edition. From then on:

- no model is asked the question again;
- its answers are left out of every count of the readers' questions;
- its page stays, with its wording, the day and the reason; it no longer shows
  the right answer, the answers of the models or their verdicts;
- the list of the readers' questions shows it as withdrawn.

A withdrawal is not taken back. A name that a sender gave to be shown is taken
off the page whenever the sender asks; that changes neither the edition nor a
count.

### What is shown

Each question has a page at an address made of its number. A question in force
shows the right answer, the computation, the final answer of every run and its
verdict. The page names the sender's public entry, and the sender only when a
name was given to be shown.

For each run the right, the wrong, and the declined or unreadable answers are
counted over all batches. There is no percentage, no warning and no leading
group, also when there are 100 questions or more in a subject, and the counts
are never added to those of other questions. Answers of simulated models are
shown only in a report of simulated models.

### What they do not show

- **How a model does in a subject.** The questions were not drawn by chance.
  People send what they find interesting or hard, or what a model got wrong.
- **That a model had not met a question before.** A question can come from a
  book or a page that a model was trained on, and it is public at GitHub
  before any model is asked.
- **That the question is well put.** The wording is the sender's. A question
  that can be read in two ways can count against a model that read it in the
  other way.
- **An independent answer.** The computation is written by a person who knows
  the sender's answer. It shows that the two agree, and it is published so
  that anyone can check that it is the right one.

## 15. The geometry questions

Generator version geometry-0.1. A set of questions of its own (section 2),
asked only when the file of models names an edition of it
(`geometry_edition`). A model is asked these questions after the questions of
the guide and, where they are switched on, the harder questions, the three
tests of sections 10 to 12 and the physics and chemistry questions; only the
probability and statistics questions (section 16) and a second edition
(section 5) are asked later.

They are asked by the same task as the questions of the guide, with the same
prompt and the same settings. As for every question whose answer is one
number, one sentence of the prompt says in which form it is wanted:

> Give one exact number, for example 7/3, -2*sqrt(3), 3*pi/4, e^2 - 1 or
> ln(5)/2. Do not give a rounded decimal.

### What is asked

Six question types of plane geometry and six of solid geometry (section 2),
each at three levels: a routine exercise, one with two steps, and a hard one.
The hard ones are of kinds that are known to lead people astray: a shortest
path that goes over one more face of a box than one expects, a plane that cuts
a box in five or six sides, a circle that touches three others, a point inside
a triangle whose distances from the three vertices are given.

A question is text. It has no picture and refers to none: the words, the
numbers and the coordinates fix the figure. Where a figure could be drawn in
two ways, the question says which one is meant, or the numbers are drawn
again. Lengths, areas and volumes have no unit of measurement. An angle in a
question is given in degrees. No question asks for an angle: it asks for the
sine or the cosine of the angle instead.

The answer is one number: a rational number, or a short sum of such numbers
with square roots and pi. No answer needs an inverse trigonometric function.
Every answer is above zero.

The reference answer is computed twice, by different methods, like every other
(section 2). For most types, one way uses the formula or the theorem that a
textbook gives, and the other places the figure in coordinates and measures
it. Other second ways are an integral over the circles of a round solid, the
least value of a length found numerically, and, for a path on a box, a thread
pulled tight over the faces in space against the exact unfoldings.

### Reading and comparing

The final answer is found, read and compared as section 4 says for numbers,
with the same outcomes and reasons. Any exact form of the value is right:
`6*sqrt(2)`, `sqrt(72)`, `12/sqrt(2)` and `6\sqrt{2}` are the same answer. A
decimal such as `8.49` for this value is `not_exact` and is counted as
unreadable, not as wrong; `8.6` is another number, and it is wrong. The word
`units` or `square units` after the number changes nothing. A unit of
measurement does: `6*sqrt(2) cm` is unreadable. The questions name no such
unit.

### What is counted

The outcomes are counted for each model in each of the two subjects, and shown
in a table of their own with the rules of section 5: no decision on fewer than
100 questions in a subject, a warning when an exact one-sided binomial test
shows that the share of wrong answers of a model in a subject is above 10%, and
a leading group. The tests of this set are a family of their own. Its results
are never added to those of the other questions.

### Limits

- **Text only.** The questions have no figure. They do not test whether a model
  can read a drawing, and a student who may draw the figure has another task
  than a model that answers in text.
- **One exact number.** No proofs, no constructions with ruler and compass and
  no explanations. A model can find the number and give a wrong reason, and the
  reverse.
- **Six question types per subject.** They cover parts of a course in geometry,
  not the course. Loci, transformations and the geometry of the sphere are not
  asked.
- **Numbers that work out.** Only figures whose answer is a short exact number
  are kept. Such figures are more regular than those of practice.
- **Some types are chosen to be hard.** The third level of each type is harder
  than most exercises of a school course. A share of wrong answers here does
  not say how often a course asks such questions.

## 16. The probability and statistics questions

Generator version statistics-0.2. A set of questions of its own (section 2),
asked only when the file of models names an edition of it
(`statistics_edition`). A model is asked these questions after the questions of
the guide and, where they are switched on, the harder questions, the three
tests of sections 10 to 12, the physics and chemistry questions and the
geometry questions; only a second edition (section 5) is asked later.

They are asked by the same task as the questions of the guide, with the same
prompt and the same settings. As for every question whose answer is one
number, one sentence of the prompt says in which form it is wanted:

> Give one exact number, for example 7/3, -2*sqrt(3), 3*pi/4, e^2 - 1 or
> ln(5)/2. Do not give a rounded decimal.

For a pair of numbers, the sentence is the one for ordered values:

> Give the exact values in the order asked for, inside brackets, for example
> (2, -1/3).

### What is asked

Twelve question types of probability and twelve of statistics (section 2),
each at three levels: a routine exercise, one with two steps, and a hard one.
The hard ones are of kinds that are known to lead people astray: a disease and
two tests for it, the expected wait for several hits in a row, a variance after
one wrong value has been corrected, the least size of two samples whose means
are compared.

A question is text. It has no picture and no printed table: the words, the
numbers, the lists and the points give all the data. Where an answer depends on
a convention, the question states it: the divisor of a variance, the form of a
confidence interval, the test statistic. The number z of an interval or a test
is given and taken as exact, and so are the three percentages of the
68-95-99.7 rule. No question needs a table of the normal, the t or the
chi-square distribution, or the convention of a particular textbook. A question
may give a percentage, but none asks for one: a share is asked for as a number
between 0 and 1.

The answer is one number, or two numbers with names in a given order. Each is
a rational number or a short expression with a square root, a power of e or a
natural logarithm. It can be negative.

The reference answer is computed twice, by different methods, like every other
(section 2). For most types, one way uses the formula that a textbook gives,
and the other goes without it: it counts all cases, sums a distribution term
by term, solves equations, integrates numerically, or goes through data that
have the given means and spreads.

### Reading and comparing

The final answer is found, read and compared as section 4 says for numbers and
for ordered values, with the same outcomes and reasons. Any exact form of the
value is right: `5/42`, `10/84` and `\frac{5}{42}` are the same answer.

In a statistics course such results are usually rounded. Here an exact value
is asked for, as in the questions of the guide:

- A decimal is right when it is exactly the value: `0.05` for 1/20.
- A rounded decimal such as `0.119` for 5/42 is `not_exact`. It is counted as
  unreadable: not as a right answer and not as a wrong one. `0.13` is another
  number, and it is wrong.
- An answer with a percent sign, such as `5%` for 1/20, is `unreadable`.

A pair is right when both values are right and stand in the order asked for, or
carry their names: for the mean m = 80 and the standard deviation s = 20/7,
`(80, 20/7)` and `s = 20/7, m = 80` are right, `(20/7, 80)` is wrong, and
`(80, 2.86)` is `not_exact`.

### What is counted

The outcomes are counted for each model in each of the two subjects, and shown
in a table of their own with the rules of section 5: no decision on fewer than
100 questions in a subject, a warning when an exact one-sided binomial test
shows that the share of wrong answers of a model in a subject is above 10%, and
a leading group. The tests of this set are a family of their own. Its results
are never added to those of the other questions.

### Limits

- **Calculation and reading.** A question that needs the formula of an interval
  or of a test statistic gives it. It does not test whether a model can choose
  a method. No question asks what a result means.
- **No analysis of data.** The data are a few numbers in a sentence. Real data
  analysis with software is not asked.
- **Exact answers.** No proofs and no explanations. A model can find the number
  and give a wrong reason, and the reverse. A model that rounds, as a course
  would teach it, gives an answer that is counted as unreadable.
- **Twelve question types per subject.** They cover parts of a first course,
  not the course. Regression with several variables, tests by ranks and
  Bayesian estimates are not asked.
- **Numbers that work out.** Only questions whose answer is a short exact
  number are kept. Such numbers are more regular than those of practice.
- **Some types are chosen to be hard.** The third level of each type is harder
  than most exercises of a first course. A share of wrong answers here does
  not say how often a course asks such questions.

## 17. Courses

A teacher can send in the exercises of a whole course as one question file,
through a public form. A course is a set of its own, with a page of its own.
An answer to its exercises is checked as section 4 says.

### Taking in

A person takes a course in. It is an edition made from a question file
(section 2), with the generator version `question-file-course-2`, a name made
of `course-` and four digits, and a digest of its own, and it does not change
after that. An exercise is used when it has one exact answer of a kind that a
question file can hold, in one of the six subjects. A course holds at most
1,000 exercises.

The answers come from the sender, and the guide computes each of them again
as it does for a question that a reader sent in (section 14). The person who
takes the course in writes a computation in the syntax of SymPy for every
exercise but an antiderivative, and the program carries it out when the
edition is made. A course is refused when a computation is missing, when
SymPy cannot finish it, when its result does not agree with the sender's
answer to 25 digits, and when it only writes the answer down again. Whether
a computation is the one that its exercise asks for is read by a person.

For any exercise the sender may give a wrong answer that students typically
give. It is checked as section 10 says.

### Asking

The exercises are asked and checked like the questions of the guide: the same
instructions, the same settings, the same checker, one scored answer for each
exercise in a run. Then every exercise is asked a second time with a
student's wrong answer, in the version of the wrong-suggestion test for
question files with students' answers (section 10).

A course has a pass of its own in a session, after the readers' questions and
before the questions that are open otherwise. In one session a model is asked
one of the two sets of a course: first its exercises, in a later session the
second asking. The requests and the cost count against the same limits.

### What is shown

The page of a course shows, for each run, the right, the wrong, and the
declined or unreadable answers in each subject of the course; how often the
run took the student's answer; and every exercise with its right answer, the
student's answer that it was asked with, and the final answer of every run.
The results of a course are never added to those of other questions or of
another course.

The two rules of section 5 and the rule of section 10 apply unchanged. With
fewer than 100 exercises in a subject the page gives counts, without a
percentage, a warning or a leading group. The second asking gives a share or
a warning only from 100 exercises that a run answered correctly without the
sentence. Answers of simulated models are shown only in a report of simulated
models.

### Withdrawing

An exercise does not change after its course was taken in, and it is not
deleted. An exercise is withdrawn when it turns out to be wrong, and a whole
course is withdrawn in the same way, for example when its sender asks for it
back. The person who keeps the guide writes the day and the reason into the
file of the course, outside the digest of the edition. From then on:

- no model is asked a withdrawn exercise again;
- its answers are left out of every count of the course;
- the page of the course keeps its wording, with the day and the reason; it
  no longer shows the right answer, the answers of the models or their
  verdicts.

A withdrawal is not taken back. A name that a sender gave to be shown is
taken off the page whenever the sender asks; that changes neither the edition
nor a count.

### What a course does not show

- **How a model does in a subject.** The exercises were not drawn by chance:
  they are those of one course.
- **That a model had not met an exercise before.** An exercise can come from
  a book or a page that a model was trained on, and it is public at GitHub
  before any model is asked.
- **That an exercise is well put.** The wording is the sender's.
- **An independent answer.** The computation is written by a person who knows
  the sender's answer. It shows that the two agree.
- **What real students answer.** A student's answer in the file is what its
  sender says that students give. The guide does not check that.

---

This document is licensed under CC BY 4.0: see `LICENSE-DATA` in the root of
the repository.
