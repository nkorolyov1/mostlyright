"""What changes on the page from day to day: the question of the day and what is new.

With the picture test, every day has a picture of its own too; with the graph test, a
graph; and with the harder questions, one of these.  All of this comes from the logs
and the date alone, like the rest of the page: the page written again on the same day
shows the same question, and anyone with the logs can write the same page.  This
module finds the facts; the page puts them into words.
"""

from __future__ import annotations

import hashlib
import json
import tomllib
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from importlib import resources
from typing import Any, TypeVar

from .answers.check import AnswerSpec, browser_check
from .answers.quantity import shown_quantity
from .edition import Edition
from .graphs import GraphExercise
from .pictures import PICTURE, WORDS, Exercise
from .published import without_accounts
from .report import (
    SIMULATED_PREFIX,
    Condition,
    GraphReport,
    Part,
    PictureReport,
    Report,
    Run,
    Snapshot,
    SubjectResult,
    editions,
    history,
    join_runs,
    row_key,
    utc_day,
)
from .rules import DEFAULT_RULES, Rules

#: At most this many of the latest questions of the day are not chosen again.
MEMORY = 30

#: The topics of the templates, as a reader names them.
TOPICS = {
    "exponential_equation": "exponential equations",
    "inverse_function_value": "inverse functions",
    "quadratic_extreme_value": "the largest or smallest value of a quadratic",
    "trig_exact_value": "exact values of trigonometric functions",
    "determinant": "determinants",
    "eigenvalues": "eigenvalues",
    "linear_system": "systems of linear equations",
    "root_symmetric_function": "roots of polynomials",
    "derivative_expression": "derivatives",
    "derivative_value": "derivatives at a point",
    "limit_value": "limits",
    "tangent_line": "tangent lines",
    "antiderivative": "indefinite integrals",
    "area_between_curves": "the area between two curves",
    "definite_integral": "definite integrals",
    "improper_integral": "improper integrals",
    "critical_point": "critical points",
    "directional_derivative": "directional derivatives",
    "double_integral": "iterated integrals",
    "partial_derivative_value": "partial derivatives",
    "geometric_series": "geometric series",
    "sequence_limit": "limits of sequences",
    "taylor_coefficient": "Maclaurin series",
    "telescoping_series": "telescoping series",
    # The harder questions.
    "complex_power": "powers of complex numbers",
    "equation_with_false_roots": "equations with false roots",
    "inverse_trig_value": "exact values with inverse functions",
    "number_of_solutions": "the number of solutions of an equation",
    "trig_equation": "trigonometric equations",
    "eigenvalues_with_roots": "eigenvalues with square roots",
    "least_squares_fit": "least squares",
    "matrix_power_entry": "powers of a matrix",
    "power_sum_of_roots": "sums over the roots of a polynomial",
    "singular_matrix_parameter": "matrices with a parameter",
    "absolute_extremum": "the greatest or least value on an interval",
    "higher_derivative_value": "higher derivatives",
    "implicit_second_derivative": "higher derivatives of implicit functions",
    "limit_by_expansion": "limits that need several steps",
    "tangents_through_point": "tangent lines through a given point",
    "rational_integral": "integrals of rational functions",
    "repeated_parts": "repeated integration by parts",
    "total_area": "areas made of several regions",
    "trig_integral": "trigonometric integrals",
    "volume_of_revolution": "volumes of revolution",
    "closed_line_integral": "line integrals around closed curves",
    "constrained_extremum": "extreme values under a constraint",
    "extremum_on_region": "the greatest or least value on a region",
    "surface_flux": "flux through closed surfaces",
    "triple_integral": "triple integrals",
    "composed_coefficient": "Maclaurin series of composed functions",
    "convergence_tests": "tests of convergence",
    "limit_of_sum": "limits of sums",
    "partial_fraction_series": "sums by partial fractions",
    "polynomial_series_sum": "sums of power series",
    # The questions of physics and chemistry, where an answer has a unit.
    "circular_motion": "circular motion",
    "energy_conservation": "conservation of energy",
    "heating_and_melting": "heating and melting",
    "hydrostatic_pressure": "pressure in a liquid",
    "incline_with_friction": "motion on an incline with friction",
    "inelastic_collision": "inelastic collisions",
    "oscillation_period": "oscillations",
    "projectile_motion": "projectile motion",
    "resistor_circuit": "resistor circuits",
    "stopping_distance": "braking and stopping distances",
    "amount_of_substance": "amounts of substance",
    "electrolysis": "electrolysis",
    "first_order_decay": "first-order decay",
    "gas_volume": "volumes of gases",
    "limiting_reagent": "limiting reagents",
    "reaction_heat": "heats of reaction",
    "reaction_mass": "masses in reactions",
    "solution_concentration": "concentrations of solutions",
    "titration": "titrations",
    "weak_acid": "weak acids and bases",
    # The questions of plane and solid geometry.
    "circles_and_tangents": "circles with their chords and tangents",
    "coordinate_figures": "figures in coordinates",
    "quadrilaterals_and_polygons": "polygons",
    "sectors_and_segments": "parts of a disc",
    "similarity_and_ratios": "similar figures",
    "triangle_measures": "lengths and areas in a triangle",
    "inscribed_solids": "solids inside other solids",
    "prisms_and_pyramids": "prisms and pyramids",
    "sections_of_solids": "plane sections of solids",
    "shortest_paths_on_surfaces": "shortest paths on a surface",
    "spheres_cylinders_cones": "round solids",
    "vectors_in_space": "points, lines and planes in space",
    # The questions of probability and statistics.
    "bayes_rule": "Bayes\u2019 rule",
    "binomial_probabilities": "binomial probabilities",
    "conditional_probability": "conditional probability",
    "counting_arrangements": "counting arrangements and selections",
    "draws_without_replacement": "draws without replacement",
    "events_and_unions": "unions and independent events",
    "expected_values": "expected values",
    "poisson_probabilities": "Poisson probabilities",
    "probability_densities": "probability densities",
    "sums_of_variables": "sums of random variables",
    "uniform_and_exponential": "uniform and exponential distributions",
    "waiting_times": "waiting times",
    "analysis_of_variance": "analysis of variance",
    "chi_square_statistics": "chi-square statistics",
    "confidence_intervals": "confidence intervals",
    "correlation": "correlation",
    "empirical_rule": "the 68-95-99.7 rule",
    "lines_of_best_fit": "lines of best fit",
    "mean_and_median": "means and medians",
    "sample_means": "means of samples",
    "sample_sizes": "sample sizes",
    "standard_scores": "standard scores",
    "test_statistics": "test statistics",
    "variance_and_deviation": "variances and standard deviations",
}

#: The templates of each subject, in the order of `TOPICS`.  The page of a subject
#: names their topics; a test holds this list to the templates of the generator.
SUBJECT_TEMPLATES: dict[str, tuple[str, ...]] = {
    "precalculus_review": (
        "exponential_equation",
        "inverse_function_value",
        "quadratic_extreme_value",
        "trig_exact_value",
    ),
    "algebra": ("determinant", "eigenvalues", "linear_system", "root_symmetric_function"),
    "differential_calc": (
        "derivative_expression",
        "derivative_value",
        "limit_value",
        "tangent_line",
    ),
    "integral_calc": (
        "antiderivative",
        "area_between_curves",
        "definite_integral",
        "improper_integral",
    ),
    "multivariable_calculus": (
        "critical_point",
        "directional_derivative",
        "double_integral",
        "partial_derivative_value",
    ),
    "sequences_series": (
        "geometric_series",
        "sequence_limit",
        "taylor_coefficient",
        "telescoping_series",
    ),
}

#: The same for the harder question types.
HARDER_SUBJECT_TEMPLATES: dict[str, tuple[str, ...]] = {
    "precalculus_review": (
        "complex_power",
        "equation_with_false_roots",
        "inverse_trig_value",
        "number_of_solutions",
        "trig_equation",
    ),
    "algebra": (
        "eigenvalues_with_roots",
        "least_squares_fit",
        "matrix_power_entry",
        "power_sum_of_roots",
        "singular_matrix_parameter",
    ),
    "differential_calc": (
        "absolute_extremum",
        "higher_derivative_value",
        "implicit_second_derivative",
        "limit_by_expansion",
        "tangents_through_point",
    ),
    "integral_calc": (
        "rational_integral",
        "repeated_parts",
        "total_area",
        "trig_integral",
        "volume_of_revolution",
    ),
    "multivariable_calculus": (
        "closed_line_integral",
        "constrained_extremum",
        "extremum_on_region",
        "surface_flux",
        "triple_integral",
    ),
    "sequences_series": (
        "composed_coefficient",
        "convergence_tests",
        "limit_of_sum",
        "partial_fraction_series",
        "polynomial_series_sum",
    ),
}

#: The same for the question types of physics and chemistry, where an answer has a unit.
UNIT_SUBJECT_TEMPLATES: dict[str, tuple[str, ...]] = {
    "physics": (
        "circular_motion",
        "energy_conservation",
        "heating_and_melting",
        "hydrostatic_pressure",
        "incline_with_friction",
        "inelastic_collision",
        "oscillation_period",
        "projectile_motion",
        "resistor_circuit",
        "stopping_distance",
    ),
    "chemistry": (
        "amount_of_substance",
        "electrolysis",
        "first_order_decay",
        "gas_volume",
        "limiting_reagent",
        "reaction_heat",
        "reaction_mass",
        "solution_concentration",
        "titration",
        "weak_acid",
    ),
}


#: The same for the question types of geometry.
GEOMETRY_SUBJECT_TEMPLATES: dict[str, tuple[str, ...]] = {
    "plane_geometry": (
        "circles_and_tangents",
        "coordinate_figures",
        "quadrilaterals_and_polygons",
        "sectors_and_segments",
        "similarity_and_ratios",
        "triangle_measures",
    ),
    "solid_geometry": (
        "inscribed_solids",
        "prisms_and_pyramids",
        "sections_of_solids",
        "shortest_paths_on_surfaces",
        "spheres_cylinders_cones",
        "vectors_in_space",
    ),
}


#: The same for the question types of probability and statistics.
STATISTICS_SUBJECT_TEMPLATES: dict[str, tuple[str, ...]] = {
    "probability": (
        "bayes_rule",
        "binomial_probabilities",
        "conditional_probability",
        "counting_arrangements",
        "draws_without_replacement",
        "events_and_unions",
        "expected_values",
        "poisson_probabilities",
        "probability_densities",
        "sums_of_variables",
        "uniform_and_exponential",
        "waiting_times",
    ),
    "statistics": (
        "analysis_of_variance",
        "chi_square_statistics",
        "confidence_intervals",
        "correlation",
        "empirical_rule",
        "lines_of_best_fit",
        "mean_and_median",
        "sample_means",
        "sample_sizes",
        "standard_scores",
        "test_statistics",
        "variance_and_deviation",
    ),
}


@dataclass(frozen=True, slots=True)
class Note:
    """Where a reply went wrong, written for the guide; every number in it was computed again."""

    text: str
    checked: str


@dataclass(frozen=True, slots=True)
class Reply:
    """What one model answered to the question of the day."""

    model: str
    outcome: str
    #: The final answer as the answer reader found it.
    given: str
    #: The reply as the model wrote it, without the accounts of providers.
    text: str
    note: Note | None = None
    #: The effort of the run that gave the answer, or an empty text (see report.effort_of).
    effort: str = ""


@dataclass(frozen=True, slots=True)
class DailyQuestion:
    """The question of one day, with every answer that a model of the guide gave to it."""

    day: str
    id: str
    subject: str
    template: str
    #: The question as the models read it, without the instructions on the form of
    #: the answer.  Formulas stand between $ signs.
    prompt: str
    answer: str
    #: The right answer in LaTeX, or an empty text when only the plain form is known.
    answer_latex: str
    replies: tuple[Reply, ...]
    #: How many questions take turns: those that at least one model answered wrongly; 0 for
    #: a harder question shown while no model has answered one of them wrongly.
    turns: int
    #: Whether the questions and answers come from a question file.
    from_file: bool
    #: What a page needs to check an answer in the browser, as JSON, or an empty text.
    check: str = ""


@dataclass(frozen=True, slots=True)
class PracticeQuestion:
    """A question of an edition with the answers of the models of the guide, for practice.

    It holds what each model gave as its final answer, not the replies
    themselves, which stay in the logs: the text of each reply is empty.
    """

    id: str
    subject: str
    template: str
    #: The question as the models read it, without the instructions on the form of
    #: the answer.  Formulas stand between $ signs.
    prompt: str
    answer: str
    #: The right answer in LaTeX, or an empty text when only the plain form is known.
    answer_latex: str
    #: The final answer of each model that answered it, in the order of the report; none
    #: before the first, which only a question of `Daily.all_questions` can lack.
    replies: tuple[Reply, ...]
    #: What a page needs to check an answer in the browser, as JSON, or an empty text.
    check: str = ""
    #: The level of the question in its edition; 0 for a question without one.
    level: int = 0

    @property
    def wrong(self) -> bool:
        """Tell whether at least one model answered it wrongly."""
        return any(reply.outcome == "incorrect" for reply in self.replies)


@dataclass(frozen=True, slots=True)
class PictureQuestion:
    """A question of the picture test that a model has answered, for practice.

    Like `PracticeQuestion`, it holds the final answers and not the replies.
    """

    exercise: Exercise
    #: The final answers to the question with its picture, and to the question in
    #: words, in the order of the report.
    replies: tuple[Reply, ...]
    in_words: tuple[Reply, ...]
    #: What a page needs to check an answer in the browser, as JSON, or an empty text.
    check: str = ""

    @property
    def wrong(self) -> bool:
        """Tell whether at least one model answered it wrongly with the picture."""
        return any(reply.outcome == "incorrect" for reply in self.replies)


@dataclass(frozen=True, slots=True)
class GraphQuestion:
    """A question of the graph test that a model has answered, for practice.

    It holds the same as a `PictureQuestion`.
    """

    exercise: GraphExercise
    replies: tuple[Reply, ...]
    in_words: tuple[Reply, ...]
    check: str = ""

    @property
    def wrong(self) -> bool:
        """Tell whether at least one model answered it wrongly with the picture."""
        return any(reply.outcome == "incorrect" for reply in self.replies)


@dataclass(frozen=True, slots=True)
class Answered:
    """The answers that one model gave on one day."""

    model: str
    answers: int
    wrong: int
    #: Whether these are its first answers in the guide.
    first: bool
    #: The answers in each subject, in the order of the subjects.
    subjects: tuple[tuple[str, int], ...]
    #: The effort of the run that gave them, or an empty text.
    effort: str = ""
    #: Whether that run is the first one that the guide had of its model.
    original: bool = True


@dataclass(frozen=True, slots=True)
class Event:
    """One change of the results.

    The kind is answers (the answers of a day), finished (a model answered every
    question of one or more subjects that day), warning (a warning holds), or
    withdrawn (a warning no longer holds).
    """

    day: str
    #: When the latest answer of that day was given, as an ISO date and time.
    when: str
    kind: str
    model: str = ""
    subject: str = ""
    result: SubjectResult | None = None
    answered: tuple[Answered, ...] = ()
    #: For a withdrawn warning: how many pairs of model and subject were tested.
    pairs: int = 0
    #: For finished: each subject finished that day, with its result.
    finished: tuple[tuple[str, SubjectResult], ...] = ()
    #: The edition whose results changed, by the name of its part of the report: harder
    #: or second.  Empty for the edition of the guide.
    part: str = ""
    #: The effort of the run that the change is about, or an empty text.
    effort: str = ""
    #: Whether that run is the first one that the guide had of its model.  The key of
    #: such a change names the model alone, as it did before the model had a second run.
    original: bool = True
    #: For answers: whether these are the first answers of that part of the report, with
    #: none of an earlier day.
    opening: bool = False

    @property
    def key(self) -> str:
        """Return a text that names the event and stays the same in every new page."""
        who = self.model if self.original else row_key(self.model, self.effort)
        text = f"{self.day}/{self.kind}/{who}/{self.subject}"
        return f"{self.part}/{text}" if self.part else text


@dataclass(frozen=True, slots=True)
class Daily:
    """The parts of the page that change from day to day."""

    today: str
    #: When the latest answer was given, as an ISO date and time.
    latest: str
    question: DailyQuestion | None
    #: The changes of the results, the newest first.
    events: tuple[Event, ...]
    #: The question of every day so far, the newest first, as (day, question id).
    shown: tuple[tuple[str, str], ...] = ()
    #: Every question shown so far, by its id, with the answers given to it.  Its day
    #: is the latest day on which it was the question of the day.
    questions: dict[str, DailyQuestion] = field(default_factory=dict)
    #: Every question that a model has answered, in the order of the edition.
    practice: tuple[PracticeQuestion, ...] = ()
    #: Every question of the picture test that a model has answered with its picture,
    #: and the one shown today.
    pictures: tuple[PictureQuestion, ...] = ()
    picture: PictureQuestion | None = None
    #: The harder question of the day, when the report has harder questions.
    harder: DailyQuestion | None = None
    #: Every question of the graph test that a model has answered with its picture, and
    #: the one shown today.
    graphs: tuple[GraphQuestion, ...] = ()
    graph: GraphQuestion | None = None
    #: Every question of each edition at hand, answered or not, in the order of the edition.
    #: The key is the name of the edition's part of the report, such as harder or second;
    #: empty for the edition of the guide.
    all_questions: Mapping[str, tuple[PracticeQuestion, ...]] = field(default_factory=dict)
    #: When the latest answer to the questions of each edition was given, as `latest` has it,
    #: by the digest of the edition.  An edition without an answer is not in it.
    latest_by: Mapping[str, str] = field(default_factory=dict)
    #: The digest of every edition of the report to whose questions the logs hold scored answers
    #: that are not counted, such as those of an earlier version of the method; and in the same
    #: way "pictures" and "graphs" for the two tests with pictures.
    left_out: frozenset[str] = frozenset()


def _allowed(report: Report) -> Callable[[str], bool]:
    """Return whether the answers of a model count.

    Those of real models count; those of simulated models only when all are simulated.
    """
    if report.simulated == "all":
        return lambda model: True
    return lambda model: not model.startswith(SIMULATED_PREFIX)


def first_wrong(runs: list[Run], allowed: Callable[[str], bool]) -> dict[str, str]:
    """Return, for every question that a model answered wrongly, the first day of such an answer."""
    first: dict[str, str] = {}
    for run in runs:
        if not allowed(run.model):
            continue
        for key, answer in run.answers.items():
            if answer.outcome == "incorrect":
                day = utc_day(run.found[key].created)
                if key not in first or day < first[key]:
                    first[key] = day
    return first


def _order(day: str, key: str) -> str:
    return hashlib.sha256(f"{day}/{key}".encode()).hexdigest()


def schedule(wrong: dict[str, str], until: str) -> list[tuple[str, str, int]]:
    """Return the question of every day up to a day, the oldest first.

    Each item is the day, the id of its question, and how many questions took
    turns that day.  The questions that take turns on a day are those answered
    wrongly before that day; before the first such day, those answered wrongly
    on it.  Each day takes, of the questions not shown on the latest days, the
    first in an order drawn from the day: every question is shown once before
    any is shown again, or, with more than `MEMORY` questions, no question is
    shown twice within that many days.  The choice depends on the logs and the
    day alone, and a later log does not change the question of an earlier day.
    """
    found: list[tuple[str, str, int]] = []
    if not wrong:
        return found
    day = date.fromisoformat(min(wrong.values()))
    last = date.fromisoformat(until)
    shown: list[str] = []
    while day <= last:
        iso = day.isoformat()
        pool = sorted(key for key, first in wrong.items() if first < iso) or sorted(
            key for key, first in wrong.items() if first == iso
        )
        if pool:
            memory = min(len(pool) - 1, MEMORY)
            recent = set(shown[-memory:]) if memory else set()
            chosen = min((key for key in pool if key not in recent), key=lambda k: _order(iso, k))
            shown.append(chosen)
            found.append((iso, chosen, len(pool)))
        day += timedelta(days=1)
    return found


def choose_question(wrong: dict[str, str], today: str) -> tuple[str | None, int]:
    """Return the question of a day, and how many questions take turns (see `schedule`)."""
    found = schedule(wrong, today)
    if not found:
        return None, 0
    _, key, turns = found[-1]
    return key, turns


def _notes(condition: Condition) -> dict[tuple[str, str], list[tuple[str, Note]]]:
    """Return the notes on wrong replies that belong to the edition of a condition.

    The notes are TOML files in the folder `notes` of the package.  A note names
    the question, the model, and the start of the SHA-256 digest of the reply it
    explains, so that it is shown with that reply only.
    """
    found: dict[tuple[str, str], list[tuple[str, Note]]] = {}
    folder = resources.files("mostlyright") / "notes"
    if not folder.is_dir():
        return found
    for item in sorted(folder.iterdir(), key=lambda item: item.name):
        if not item.name.endswith(".toml"):
            continue
        data = tomllib.loads(item.read_text(encoding="utf-8"))
        if data.get("edition_sha256") != condition.edition_sha256:
            continue
        for note in data.get("note", []):
            found.setdefault((note["question"], note["model"]), []).append((
                str(note["reply_sha256"]),
                Note(text=" ".join(str(note["text"]).split()), checked=str(note["checked"])),
            ))
    return found


def _note(
    notes: dict[tuple[str, str], list[tuple[str, Note]]], key: str, model: str, text: str
) -> Note | None:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    for start, note in notes.get((key, model), []):
        if len(start) >= 12 and digest.startswith(start):
            return note
    return None


def _sample_text(part: Part, key: str) -> tuple[str, Any]:
    """Return the reply of a model to a question, and the sample that holds it."""
    from inspect_ai.log import read_eval_log_sample

    from .tasks import reply_text

    sample = read_eval_log_sample(part.source, id=key, epoch=1)
    return without_accounts(reply_text(sample.output)), sample


def daily_question(
    report: Report,
    runs: list[Run],
    today: str,
    edition: Edition | None = None,
) -> DailyQuestion | None:
    """Return the question of a day, or None when no model has answered a question wrongly."""
    allowed = _allowed(report)
    key, turns = choose_question(first_wrong(runs, allowed), today)
    if key is None:
        return None
    return _question(
        report, runs, key, day=today, turns=turns, edition=edition, notes=_notes(report.condition)
    )


def harder_question(
    report: Report,
    runs: list[Run],
    today: str,
    edition: Edition | None = None,
) -> DailyQuestion | None:
    """Return the harder question of a day, from the report on the harder questions.

    It is chosen as the question of the day is.  While no model has answered a harder
    question wrongly, any question that a model has answered can be shown, so that a reader
    always sees what a harder question looks like.
    """
    found = daily_question(report, runs, today, edition)
    if found is not None:
        return found
    allowed = _allowed(report)
    answered = {key for run in runs if allowed(run.model) for key in run.answers}
    key = min(answered, key=lambda item: _order(today, item), default=None)
    if key is None:
        return None
    return _question(
        report, runs, key, day=today, turns=0, edition=edition, notes=_notes(report.condition)
    )


def _question(
    report: Report,
    runs: list[Run],
    key: str,
    *,
    day: str,
    turns: int,
    edition: Edition | None,
    notes: dict[tuple[str, str], list[tuple[str, Note]]],
) -> DailyQuestion:
    """Return a question with every answer that a model of the guide gave to it."""
    from .edition import made_from_question_file
    from .tasks import question_of

    allowed = _allowed(report)
    replies, sample = [], None
    for model in report.models:
        run = next((run for run in runs if run.row == model.row), None)
        if run is None or key not in run.answers or not allowed(run.model):
            continue
        answer = run.answers[key]
        text, sample = _sample_text(run.found[key], key)
        replies.append(
            Reply(
                run.model,
                answer.outcome,
                answer.given,
                text,
                _note(notes, key, run.model, text),
                effort=run.effort,
            )
        )
    question = None
    if edition is not None and edition.sha256 == report.condition.edition_sha256:
        question = next((item for item in edition.questions if item.id == key), None)
    if question is not None:
        prompt, latex = question.prompt, question.answer_latex
        plain = shown_answer(question.kind, question.answer)
        spec: AnswerSpec | None = question.spec()
    else:
        metadata = (sample.metadata or {}) if sample is not None else {}
        rendered = sample.input if sample is not None and isinstance(sample.input, str) else ""
        prompt = question_of(rendered, str(metadata.get("kind", "")), metadata.get("variables"))
        plain = shown_answer(str(metadata.get("kind", "")), str(metadata.get("reference", "")))
        latex = ""
        spec = _spec_of(metadata, key)
    answer = next(iter(run.answers[key] for run in runs if key in run.answers))
    return DailyQuestion(
        day=day,
        id=key,
        subject=answer.subject,
        template=answer.template,
        prompt=prompt,
        answer=plain,
        answer_latex=latex,
        replies=tuple(replies),
        turns=turns,
        from_file=made_from_question_file(report.condition.generator_version),
        check=check_text(spec),
    )


def shown_answer(kind: str, answer: str) -> str:
    """Return the right answer to a question as a page shows it, in plain form.

    A number with its unit is shown as the question asks for it, with three significant
    figures and the usual signs; its reference has more digits than a reader needs.
    """
    return shown_quantity(answer) if kind == "quantity" else answer


def _spec_of(metadata: dict[str, Any], key: str) -> AnswerSpec | None:
    """Return what the checker knows about a question, from the metadata of its sample."""
    try:
        return AnswerSpec(
            kind=str(metadata["kind"]),
            reference=str(metadata["reference"]),
            variables=tuple(metadata.get("variables") or ()),
            names=tuple(metadata.get("names") or ()),
            integrand=metadata.get("integrand"),
            forbid=tuple(metadata.get("forbid") or ()),
            points_key=key,
        )
    except (KeyError, ValueError):
        return None


def check_text(spec: AnswerSpec | None) -> str:
    """Return what a page needs to check an answer in the browser, as JSON, or an empty text."""
    found = browser_check(spec) if spec is not None else None
    return json.dumps(found, separators=(",", ":")) if found is not None else ""


def edition_questions(
    report: Report, runs: list[Run], edition: Edition | None
) -> tuple[PracticeQuestion, ...]:
    """Return every question of the edition of a report, in its order, with the final answers.

    The questions and their answers come from the edition, and the answers of
    the models from the runs, so no log is read again.  A question that no model
    has answered has no replies.  Without the edition of the report there are none.
    """
    if edition is None or edition.sha256 != report.condition.edition_sha256:
        return ()
    allowed = _allowed(report)
    chosen = []
    for model in report.models:
        run = next((run for run in runs if run.row == model.row), None)
        if run is not None and allowed(run.model):
            chosen.append(run)
    found = []
    for question in edition.questions:
        replies = tuple(
            Reply(run.model, answer.outcome, answer.given, "", effort=run.effort)
            for run in chosen
            if (answer := run.answers.get(question.id)) is not None
        )
        found.append(
            PracticeQuestion(
                id=question.id,
                subject=question.subject,
                template=question.template,
                prompt=question.prompt,
                answer=shown_answer(question.kind, question.answer),
                answer_latex=question.answer_latex,
                replies=replies,
                check=check_text(question.spec()),
                level=question.level,
            )
        )
    return tuple(found)


def answered_questions(found: Iterable[PracticeQuestion]) -> tuple[PracticeQuestion, ...]:
    """Return the questions that a model of the guide has answered, in the same order."""
    return tuple(question for question in found if question.replies)


_Drawn = TypeVar("_Drawn", Exercise, GraphExercise)


def _in_two_ways(
    report: Report,
    test: PictureReport | GraphReport | None,
    parts: list[Part],
    read: Callable[[Mapping[str, Any]], _Drawn],
) -> Iterator[tuple[_Drawn, tuple[Reply, ...], tuple[Reply, ...]]]:
    """Yield every question of a test with pictures that a model has answered with its picture.

    With each question come the final answers to it with the picture, and in words.
    The parts are the logs of the test; ``read`` builds a question from the record
    of it that they hold.
    """
    if test is None:
        return
    replies: dict[str, dict[str, list[Reply]]] = {}
    found: dict[str, _Drawn] = {}
    for run in _runs_of(report, test, parts):
        for answer in run.answers.values():
            if answer.exercise is None:
                continue
            exercise = read(answer.exercise)
            found[exercise.id] = exercise
            ways = replies.setdefault(exercise.id, {PICTURE: [], WORDS: []})
            ways[answer.subject].append(
                Reply(run.model, answer.outcome, answer.given, "", effort=run.effort)
            )
    for key, exercise in sorted(found.items()):
        if replies[key][PICTURE]:
            yield exercise, tuple(replies[key][PICTURE]), tuple(replies[key][WORDS])


def _runs_of(report: Report, test: PictureReport | GraphReport, parts: list[Part]) -> list[Run]:
    """Return the runs that a test with pictures shows, joined from the logs of the test."""
    allowed = _allowed(report)
    version = test.version
    counted = [part for part in parts if part.test_version == version and allowed(part.model)]
    runs = {run.row: run for run in join_runs(counted, report.condition)[0]}
    return [runs[result.row] for result in test.models if result.row in runs]


def picture_questions(report: Report, parts: list[Part]) -> tuple[PictureQuestion, ...]:
    """Return every question of the picture test that a model has answered with its picture.

    The parts are the logs of that test.  They hold the lines of every question,
    so the pictures can be drawn without the edition.
    """
    return tuple(
        PictureQuestion(
            exercise=exercise, replies=shown, in_words=told, check=check_text(exercise.spec)
        )
        for exercise, shown, told in _in_two_ways(
            report, report.pictures, parts, Exercise.from_record
        )
    )


def graph_questions(report: Report, parts: list[Part]) -> tuple[GraphQuestion, ...]:
    """Return every question of the graph test that a model has answered with its picture.

    The parts are the logs of that test.  They hold the corner points of every
    graph, so the pictures can be drawn without the edition.
    """
    return tuple(
        GraphQuestion(
            exercise=exercise, replies=shown, in_words=told, check=check_text(exercise.spec)
        )
        for exercise, shown, told in _in_two_ways(
            report, report.graphs, parts, GraphExercise.from_record
        )
    )


_Shown = TypeVar("_Shown", PictureQuestion, GraphQuestion)


def picture_of(day: str, found: tuple[_Shown, ...]) -> _Shown | None:
    """Return the picture of a day: one that a model misread, or any when none was misread.

    The graph of a day is chosen in the same way among the questions of the graph test.
    """
    pool = [question for question in found if question.wrong] or list(found)
    return min(pool, key=lambda question: _order(day, question.exercise.id), default=None)


def _when(snapshot: Snapshot) -> str:
    parts = [
        part
        for run in snapshot.runs.values()
        for part in run.parts
        if utc_day(part.created) == snapshot.day
    ]
    return max((part.completed or part.created for part in parts), default=snapshot.day)


def _warned(snapshot: Snapshot | None) -> set[tuple[str, str]]:
    if snapshot is None:
        return set()
    return {
        (model, subject)
        for model, result in snapshot.models.items()
        for subject, found in result.subjects.items()
        if found.warning is not None and found.warning.warned
    }


def events(snapshots: list[Snapshot], subjects: list[str], *, part: str = "") -> list[Event]:
    """Return the changes between the results of consecutive days, the newest first.

    With part, they are the changes of the results of another edition than the guide's:
    the name of its part of the report.
    """
    found: list[Event] = []
    before: Snapshot | None = None
    # Whether an earlier day has answers.
    begun = False
    # The first run that the guide had of each model, by the text that names the run.
    original: dict[str, str] = {}

    def about(row: str, snapshot: Snapshot, earlier: Snapshot | None) -> dict[str, Any]:
        """Return the model and the effort of a run, and whether it is its model's first."""
        result = snapshot.models.get(row) or (earlier.models.get(row) if earlier else None)
        model, effort = (result.model, result.effort) if result is not None else (row, "")
        return {"model": model, "effort": effort, "original": original.get(model, row) == row}

    for snapshot in snapshots:
        day, when = snapshot.day, _when(snapshot)
        for row, run in sorted(snapshot.runs.items(), key=lambda item: item[1].parts[0].began):
            original.setdefault(run.model, row)
        answered = []
        for row, run in sorted(snapshot.runs.items()):
            new = [
                answer
                for key, answer in run.answers.items()
                if utc_day(run.found[key].created) == day
            ]
            if not new:
                continue
            counts = Counter(answer.subject for answer in new)
            answered.append(
                Answered(
                    model=run.model,
                    answers=len(new),
                    wrong=sum(answer.outcome == "incorrect" for answer in new),
                    first=before is None or row not in before.runs,
                    subjects=tuple((key, counts[key]) for key in subjects if counts[key]),
                    effort=run.effort,
                    original=original.get(run.model, row) == row,
                )
            )
        # Within a day: the answers, then the warnings, then the subjects finished.
        today: list[Event] = []
        if answered:
            today.append(Event(day, when, "answers", answered=tuple(answered), opening=not begun))
            begun = True
        finished: list[Event] = []
        for row, result in sorted(snapshot.models.items()):
            earlier = before.models.get(row) if before is not None else None
            done = []
            for subject in subjects:
                found_now = result.subjects.get(subject)
                was = earlier.subjects.get(subject) if earlier is not None else None
                if found_now is not None and found_now.complete and not (was and was.complete):
                    done.append((subject, found_now))
            if done:
                finished.append(
                    Event(
                        day, when, "finished", finished=tuple(done), **about(row, snapshot, before)
                    )
                )
        now, then = _warned(snapshot), _warned(before)
        for row, subject in sorted(now - then):
            result = snapshot.models[row].subjects[subject]
            today.append(
                Event(
                    day,
                    when,
                    "warning",
                    subject=subject,
                    result=result,
                    **about(row, snapshot, before),
                )
            )
        for row, subject in sorted(then - now):
            result = snapshot.models[row].subjects.get(subject) if row in snapshot.models else None
            pairs = sum(
                1
                for found_model in snapshot.models.values()
                for found_subject in found_model.subjects.values()
                if found_subject.warning is not None
            )
            today.append(
                Event(
                    day,
                    when,
                    "withdrawn",
                    subject=subject,
                    result=result,
                    pairs=pairs,
                    **about(row, snapshot, before),
                )
            )
        today.extend(finished)
        found.extend(reversed(today))
        before = snapshot
    return [replace(event, part=part) for event in reversed(found)]


def _moment(when: str) -> float:
    """Return an ISO date and time as seconds, or 0 when it cannot be read.

    One without a time zone is in UTC, as for `report.utc_day`.
    """
    try:
        found = datetime.fromisoformat(when)
    except ValueError:
        return 0.0
    return (found if found.tzinfo is not None else found.replace(tzinfo=UTC)).timestamp()


def _latest(times: Iterable[str]) -> str:
    """Return the latest of some ISO dates and times, or an empty text when there is none.

    Logs that were made on two computers can give their times in two zones, so the moments
    are compared and not the texts.
    """
    return max(times, default="", key=_moment)


def _more_than_counted(parts: Iterable[Part], runs: Iterable[Run]) -> list[Part]:
    """Return the logs that hold a scored answer which is not counted in any of these runs."""
    counted = Counter(id(part) for run in runs for part in run.found.values())
    return [part for part in parts if len(part.scored) > counted[id(part)]]


def _left_out(
    report: Report,
    parts: Iterable[Part],
    asked: Mapping[str, list[Run]],
    **tests: list[Part] | None,
) -> frozenset[str]:
    """Return which sets of questions have answers that are not counted (see `Daily.left_out`).

    `parts` are the logs of the task, and `asked` has the runs that come from them for each
    edition of the report, by its digest.  The logs of the two tests with pictures stand under
    the names of these tests.
    """
    more = _more_than_counted(parts, (run for runs in asked.values() for run in runs))
    found = {part.condition.edition_sha256 for part in more} & asked.keys()
    allowed, edition = _allowed(report), report.condition.edition_sha256
    for name, logs in tests.items():
        test = getattr(report, name)
        theirs = [
            part
            for part in logs or []
            if allowed(part.model) and part.condition.edition_sha256 == edition
        ]
        if test is not None and _more_than_counted(theirs, _runs_of(report, test, theirs)):
            found.add(name)
    return frozenset(found)


def build_daily(
    parts: list[Part],
    report: Report,
    *,
    today: str,
    edition: Edition | None = None,
    rules: Rules = DEFAULT_RULES,
    picture_parts: list[Part] | None = None,
    harder_edition: Edition | None = None,
    graph_parts: list[Part] | None = None,
    units_edition: Edition | None = None,
    geometry_edition: Edition | None = None,
    statistics_edition: Edition | None = None,
    second_edition: Edition | None = None,
) -> Daily:
    """Return the question of the day and the changes of the results, from the logs of a report.

    Every question shown so far comes with it, for the pages that keep them.  With the
    logs of the picture test, its questions and the picture of the day do too; with those
    of the graph test, its questions and the graph of the day; with those of the harder
    questions, one of them and the changes of their results; with those of the physics and
    chemistry questions, of the geometry questions and of the probability and statistics
    questions, the changes of their results and, with their edition, the answered ones to
    practise; and with those of the second edition, the changes of its results.  For every
    edition given, all its questions come too, for the pages that list them.
    """
    allowed = _allowed(report)
    counted = [part for part in parts if allowed(part.model)]
    runs, _ = join_runs(counted, report.condition)
    subjects = [subject["key"] for subject in report.subjects]
    changes = events(history(counted, report.condition, rules), subjects)
    # The runs of each edition, by the digest of the edition.
    asked = {report.condition.edition_sha256: runs}
    harder = None
    every = {"": edition_questions(report, runs, edition)}
    practice = answered_questions(every[""])
    given = {
        "harder": harder_edition,
        "units": units_edition,
        "geometry": geometry_edition,
        "statistics": statistics_edition,
        "second": second_edition,
    }
    for name, other in editions(report):
        theirs, _ = join_runs(counted, other.condition)
        asked[other.condition.edition_sha256] = theirs
        every[name] = edition_questions(other, theirs, given[name])
        if name == "harder":
            harder = harder_question(other, theirs, today, harder_edition)
        elif name in ("units", "geometry", "statistics"):
            # Their subjects are no subjects of the guide, so the two do not mix.
            practice += answered_questions(every[name])
        there = [subject["key"] for subject in other.subjects]
        changes += events(history(counted, other.condition, rules), there, part=name)
    # The newest day first; within a day, the changes of the first table come first, then
    # those of the other editions in their order.
    changes.sort(key=lambda event: event.day, reverse=True)
    latest_by = {
        digest: _latest(part.completed or part.created for run in its for part in run.used)
        for digest, its in asked.items()
        if its
    }
    days = schedule(first_wrong(runs, allowed), today)
    last_shown = {key: (day, turns) for day, key, turns in days}
    notes = _notes(report.condition)
    questions = {
        key: _question(report, runs, key, day=day, turns=turns, edition=edition, notes=notes)
        for key, (day, turns) in sorted(last_shown.items())
    }
    pictures = picture_questions(report, picture_parts or [])
    graphs = graph_questions(report, graph_parts or [])
    return Daily(
        today=today,
        latest=_latest(latest_by.values()) or report.latest_run,
        question=questions[days[-1][1]] if days else None,
        events=tuple(changes),
        shown=tuple((day, key) for day, key, _ in reversed(days)),
        questions=questions,
        practice=practice,
        pictures=pictures,
        picture=picture_of(today, pictures),
        harder=harder,
        graphs=graphs,
        graph=picture_of(today, graphs),
        all_questions={name: found for name, found in every.items() if found},
        latest_by=latest_by,
        left_out=_left_out(report, counted, asked, pictures=picture_parts, graphs=graph_parts),
    )
