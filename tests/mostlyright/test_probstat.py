"""The questions of probability and statistics: every answer is computed in two ways."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from types import ModuleType
from typing import Any
from xml.etree import ElementTree

import pytest
import sympy as sp
from mpmath import mp

from mostlyright.answers.check import Outcome, check_answer
from mostlyright.daily import TOPICS
from mostlyright.edition import (
    Edition,
    build_edition,
    load_edition,
    load_statistics_edition,
    template_order,
    write_edition,
)
from mostlyright.mathml import text_with_math
from mostlyright.prng import Rng
from mostlyright.questions import (
    GEOMETRY_TEMPLATES,
    HARDER_TEMPLATES,
    STATISTICS_GENERATOR_VERSION,
    STATISTICS_TEMPLATES,
    TEMPLATES,
    UNIT_TEMPLATES,
    Question,
    make_question,
    subjects_of,
    wrong_answers,
)
from mostlyright.questions.base import Draft, Retry, VerificationError, finish
from mostlyright.questions.probstat import probability, statistics, tools

from . import probability_solver, statistics_solver

SUBJECTS = ["probability", "statistics"]
ALL_TEMPLATES = sorted(STATISTICS_TEMPLATES)
MODULES: dict[str, ModuleType] = {"probability": probability, "statistics": statistics}

Kind = Callable[[Rng], Draft]
F = Fraction


def _kinds(subject: str, name: str, level: int) -> tuple[Kind, ...]:
    """Return the kinds of exercise from which a type draws at a level."""
    caught: list[tuple[Kind, ...]] = []

    def catch(rng: Rng, variants: tuple[Kind, ...]) -> Draft:
        caught.append(tuple(variants))
        raise Retry

    with pytest.MonkeyPatch.context() as patch, pytest.raises(Retry):
        patch.setattr(MODULES[subject], "drawn", catch)
        STATISTICS_TEMPLATES[subject, name](Rng("kinds"), level)
    return caught[0]


ALL_KINDS = [
    (subject, name, level, kind)
    for subject, name in ALL_TEMPLATES
    for level in (1, 2, 3)
    for kind in _kinds(subject, name, level)
]
KIND_NAMES = [f"{name}-{level}-{kind.__name__[1:]}" for _, name, level, kind in ALL_KINDS]


def _drafts(kind: Kind, count: int, key: str = "drafts") -> list[Draft]:
    """Return a number of drafts of one kind of exercise."""
    found: list[Draft] = []
    for index in range(400 * count):
        try:
            found.append(kind(Rng(key, kind.__name__, index)))
        except Retry:
            continue
        if len(found) == count:
            return found
    raise AssertionError(f"{kind.__name__} makes too few questions")


def _check_text(prompt: str) -> None:
    """Look for what a careful editor would strike out."""
    assert not re.search(r"  |\n|\t", prompt), prompt
    assert prompt.count("$") % 2 == 0, prompt
    assert not re.search(r"\d\.\d{6,}|\de-\d|None|Fraction|nan|\binf\b", prompt), prompt
    assert not re.search(r"\b[Aa]n? [0-9]|\b1 (balls|people|years|digits|tickets)\b", prompt), (
        prompt
    )
    assert not re.search(r"[+-] -|\+ \$-|\$\$|\{\}| [.,;?]", prompt), prompt
    # A range has two different ends, and more than two numbers of a die.
    assert not re.search(r"\bfrom (\d+) to \1(?![.\d])|shows a number from", prompt), prompt
    # Braces and brackets are closed, in the formulas and in the words.
    for one, other in ("()", "{}"):
        assert prompt.count(one) == prompt.count(other), prompt
    # A negative number stands between dollar signs.
    words = re.sub(r"\$[^$]*\$", "", prompt)
    assert not re.search(r"(?<![\w.])-\d", words), prompt
    assert not re.search(r"[\\^_{}]", words), prompt
    sentences = re.split(r"(?<=[.?]) (?=[A-Z$])", prompt)
    assert len(set(sentences)) == len(sentences), prompt
    # One question at the end, or the order of the values that are asked for.
    if prompt.count("?") == 0:
        order = (
            r"Give the values of \$\w\$ and \$\w\$ in this order(, as numbers between 0 and 1)?\.$"
        )
        assert re.search(order, prompt), prompt
    else:
        assert prompt.count("?") == 1 and prompt.endswith("?"), prompt
    # The English of textbooks: "a mean of 44", "with probability 0.5", "difference between".
    quantity = r"(mean|variance|standard deviation|expected value|covariance|standard score)"
    assert not re.search(rf"\b(has|have|with) the {quantity} (\$?-?\d|\$\\)", prompt), prompt
    assert not re.search(r"with the probabilit|difference of each", prompt), prompt
    assert not re.search(r"\b(rounded|approximately|percentage|table below|figure)\b", prompt), (
        prompt
    )


def _check_questions(questions: Sequence[Question]) -> None:
    for question in questions:
        key, spec = question.id, question.spec()
        assert question.kind in ("number", "tuple"), key
        assert (question.kind == "tuple") == bool(question.names), key
        assert " against " in question.verified, key
        _check_text(question.prompt)
        _check_symbols(question.prompt)
        assert not re.search(r"\d{7,}", question.answer), (key, question.answer)
        for text in (question.answer, f"${question.answer_latex}$"):
            verdict = check_answer(f"ANSWER: {text}", spec)
            assert (verdict.outcome, verdict.reason) == (Outcome.CORRECT, "equal"), (key, text)
        for wrong in wrong_answers(question):
            verdict = check_answer(f"ANSWER: {wrong}", spec)
            assert verdict.outcome is Outcome.INCORRECT, (key, wrong, verdict.detail)
        assert check_answer("ANSWER: UNKNOWN", spec).outcome is Outcome.DECLINED


#: What introduces a symbol: a value, or words that say what it stands for.
_INTRODUCED = {
    "n": r"\$n = \d|\$n\$ (independent|people|such|pairs|seeds|shots|parts|calls|times)\b"
    r"|\$n\$ is the number|n\$ of trials",
    "\\sigma": r"\\sigma = \d|\$\\sigma\$ is the known standard deviation",
    "\\bar{x}": r"\\bar\{x\} = \d|(mean|means) \$\\bar\{x\}|\$\\bar\{x\}\$ is the sample mean"
    r"|Let \$\\bar\{x\}\$ (be its mean|and \$\\bar\{y\}\$ be their means)",
    "\\bar{y}": r"\\bar\{y\} = \d|\$\\bar\{y\}\$ be their means|have means \$\\bar\{x\}\$ and"
    r"|the mean of the values \$y_i\$ is \$\\bar\{y\}",
    "\\bar{d}": r"Let \$\\bar\{d\}\$ be the mean",
    "\\hat{p}": r"\$\\hat\{p\}\$ (is (their|the) share|the share)",
    "\\mu_0": r"mean \$\\mu_0 = \d",
    "p_0": r"share of \$p_0 = 0",
    "O": r"\$O\$ is the observed",
    "E": r"\$E\$ (the expected number|the number expected)",
}


def _check_symbols(prompt: str) -> None:
    """Require a symbol to be introduced in the sentence that uses it first, or before."""
    sentences = re.split(r"(?<=[.?]) (?=[A-Z$])", prompt)
    for symbol, introduced in _INTRODUCED.items():
        bare = rf"(?<![\\\w]){re.escape(symbol)}(?![\w{{])"
        for k, sentence in enumerate(sentences):
            if any(re.search(bare, part) for part in sentence.split("$")[1::2]):
                assert re.search(introduced, " ".join(sentences[: k + 1])), (symbol, prompt)
                break
    # A divisor is given in words, or with an n that the question has introduced.
    if re.search(r"divisor \$n", prompt):
        assert re.search(r"\$n\$ pairs|\$n = \d", prompt), prompt


def _check_percent(prompt: str, answers: Sequence[Any]) -> None:
    """Require the words on numbers from 0 to 1 where a reader could answer in percent."""
    last = re.split(r"(?<=[.?]) (?=[A-Z$])", prompt)[-1]
    shares = r"probability|What share|margin of error, as|share in the whole population goes"
    if "%" in prompt and all(0 < answer < 1 for answer in answers) and re.search(shares, prompt):
        words = "as numbers between 0 and 1" if len(answers) > 1 else "as a number between 0 and 1"
        assert words in last, prompt


@pytest.fixture(scope="module")
def trial() -> Edition:
    """An edition as large as a real one: 360 questions."""
    return build_edition(
        "statistics-test", per_template=15, salt="t", generator=STATISTICS_GENERATOR_VERSION
    )


# --------------------------------------------------------------------------
# The set and its editions
# --------------------------------------------------------------------------


def test_the_set_has_two_subjects_with_twelve_types_each_with_names_of_their_own() -> None:
    assert subjects_of(STATISTICS_GENERATOR_VERSION) == SUBJECTS
    names = [name for _, name in STATISTICS_TEMPLATES]
    assert len(names) == len(set(names)) == 24
    others = {
        name for _, name in [*TEMPLATES, *HARDER_TEMPLATES, *UNIT_TEMPLATES, *GEOMETRY_TEMPLATES]
    }
    assert not set(names) & others
    order = template_order(STATISTICS_GENERATOR_VERSION)
    assert [subject for subject, _ in order] == [SUBJECTS[0]] * 12 + [SUBJECTS[1]] * 12
    words = {TOPICS[name] for name in names}
    assert len(words) == 24
    assert not words & {TOPICS[name] for name in others}


def test_every_type_has_three_kinds_of_exercise_or_more_at_each_level() -> None:
    count = Counter((name, level) for _, name, level, _ in ALL_KINDS)
    assert len(count) == 72
    assert min(count.values()) >= 3
    # A kind belongs to one level of one type, and says what is given and what is asked.
    kinds = [kind for *_, kind in ALL_KINDS]
    assert len(set(kinds)) == len(kinds)
    for kind in kinds:
        assert re.match(r"Given .*; asked: ", kind.__doc__ or ""), kind.__name__


@pytest.mark.parametrize(("subject", "name"), ALL_TEMPLATES)
def test_every_type_gives_twenty_different_questions_at_each_level(subject: str, name: str) -> None:
    questions: list[Question] = []
    for index in range(60):
        questions.append(
            make_question(
                subject,
                name,
                index,
                edition="tests",
                avoid={question.prompt for question in questions},
                generator=STATISTICS_GENERATOR_VERSION,
            )
        )
    assert len({question.prompt for question in questions}) == 60
    assert Counter(question.level for question in questions) == {1: 20, 2: 20, 3: 20}
    assert len({question.answer for question in questions}) >= 35
    _check_questions(questions)


@pytest.mark.parametrize(("subject", "name"), ALL_TEMPLATES)
def test_each_kind_of_exercise_appears_among_a_few_hundred_draws(
    subject: str, name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    module, seen = MODULES[subject], Counter[str]()
    original = module.drawn

    def counted(kind: Kind) -> Kind:
        def draw(rng: Rng) -> Draft:
            draft = kind(rng)
            seen[kind.__name__] += 1
            return draft

        return draw

    monkeypatch.setattr(module, "drawn", lambda rng, all_: original(rng, [*map(counted, all_)]))
    for level in (1, 2, 3):
        kinds = _kinds(subject, name, level)
        monkeypatch.setattr(module, "drawn", lambda rng, all_: original(rng, [*map(counted, all_)]))
        for index in range(200):
            try:
                STATISTICS_TEMPLATES[subject, name](Rng("appear", name, level, index), level)
            except Retry:
                continue
        # Each kind has a fair share: at least half of what the drawing of kinds gives it.
        for kind in kinds:
            assert seen[kind.__name__] >= 100 / len(kinds) * 0.8, (kind.__name__, seen)


def test_a_question_depends_only_on_the_edition_and_its_salt() -> None:
    def make(edition: str = "tests", salt: str = "") -> Question:
        return make_question(
            "probability",
            "bayes_rule",
            4,
            edition=edition,
            salt=salt,
            generator="statistics-0.2",
        )

    assert make() == make()
    assert make().id == "tests/probability/bayes_rule/004"
    assert len({make().prompt, make("other").prompt, make(salt="beacon").prompt}) == 3
    assert Question.from_record(make().to_record()) == make()


def test_an_edition_of_the_set_is_built_written_read_and_verified(
    trial: Edition, tmp_path: Path
) -> None:
    assert trial.generator_version == STATISTICS_GENERATOR_VERSION == "statistics-0.2"
    assert len(trial.questions) == len({question.prompt for question in trial.questions}) == 360
    assert {key: len(found) for key, found in trial.by_subject().items()} == dict.fromkeys(
        SUBJECTS, 180
    )
    by_level = Counter((question.template, question.level) for question in trial.questions)
    assert set(by_level.values()) == {5} and len(by_level) == 72
    path = tmp_path / "statistics-test.jsonl"
    write_edition(trial, path)
    assert load_edition(str(path)) == trial
    # The same name and salt give the same questions, and another salt gives others.
    small = [
        build_edition("small", per_template=1, salt=salt, generator="statistics-0.2")
        for salt in ("t", "t", "u")
    ]
    assert small[0] == small[1]
    assert small[0].sha256 != small[2].sha256


def test_every_reference_answer_of_an_edition_is_read_as_correct(trial: Edition) -> None:
    _check_questions(trial.questions)


def test_a_wrong_pair_keeps_the_bracket_of_its_last_value(trial: Edition) -> None:
    pair = next(question for question in trial.questions if question.kind == "tuple")
    rooted = replace(pair, answer="(960, 20*sqrt(5))")
    wrong = wrong_answers(rooted)
    assert wrong == ["(960, (20*sqrt(5)) + 1)", "((960) - 2, 20*sqrt(5))"]
    for reply in wrong:
        assert check_answer(f"ANSWER: {reply}", rooted.spec()).outcome is Outcome.INCORRECT


# --------------------------------------------------------------------------
# What a right answer must fulfil, for every kind of exercise
# --------------------------------------------------------------------------


def _values(draft: Draft) -> list[Any]:
    return list(draft.answer) if draft.kind == "tuple" else [draft.answer]


def _after(pattern: str, prompt: str) -> Fraction:
    """Return the number that follows some words of a question."""
    found = re.search(pattern + r"\$?(-?\d+(?:\.\d+)?)", prompt)
    assert found, (pattern, prompt)
    return Fraction(found[1])


def _list_after(pattern: str, prompt: str) -> list[Fraction]:
    """Return the numbers of a list such as 3, 7 and 12, after some words of a question."""
    one = r"\$?-?\d+(?:\.\d+)?\$?"
    found = re.search(pattern + rf"({one}(?:, {one})* and {one})", prompt)
    assert found, (pattern, prompt)
    return [Fraction(text) for text in re.findall(r"-?\d+(?:\.\d+)?", found[1])]


def _points_of(prompt: str) -> list[tuple[Fraction, Fraction]]:
    text = prompt.partition(". ")[0]
    return [(F(x), F(y)) for x, y in re.findall(r"\((\d+), (\d+)\)", text)]


def _a_chance(_: str, answer: Any) -> None:
    assert 0 < answer < 1


def _a_positive_number(_: str, answer: Any) -> None:
    assert answer > 0


def _a_count(_: str, answer: Any) -> None:
    assert answer == int(answer) and answer >= 1


def _any_number(_: str, answer: Any) -> None:
    assert answer != 0 and answer.is_real


def _an_expected_value(prompt: str, answer: Any) -> None:
    """A mean lies between the least and the greatest value, when these are given."""
    assert answer != 0
    if "takes the values" in prompt and re.search(r"expected value of \$X\$\?", prompt):
        values = _list_after("takes the values ", prompt)
        assert min(values) < answer < max(values)
    elif "takes the values" in prompt and "of $X^2$" in prompt:
        values = [value**2 for value in _list_after("takes the values ", prompt)]
        assert min(values) < answer < max(values)
    elif "density" in prompt:
        low, high = re.search(r"\$(\d+) \\le x \\le (\d+)\$", prompt).groups()  # type: ignore[union-attr]
        assert int(low) < answer < int(high)
    elif "has the numbers" not in prompt and "sides" in prompt:
        assert 0 < answer <= _after(r"sides with the numbers from 1 to ", prompt)


def _a_waiting_time(_: str, answer: Any) -> None:
    assert answer >= 1


def _a_mean_of_values(prompt: str, answer: Any) -> None:
    if prompt.startswith("The values are"):
        values = _list_after("The values are ", prompt)
        assert min(values) < answer < max(values)
        assert answer not in values or "mean" in prompt
    elif "have a mean score of" in prompt:
        first, second = (F(v) for v in re.findall(r"have a mean score of (\d+)", prompt)[:2])
        assert min(first, second) < answer < max(first, second)
    else:
        assert answer > 0


def _a_correlation(_: str, answer: Any) -> None:
    assert -1 < answer < 1


def _a_median(prompt: str, answer: Any) -> None:
    low, high = re.search(r"\$(\d+) \\le x \\le (\d+)\$", prompt).groups()  # type: ignore[union-attr]
    assert int(low) < answer < int(high)


def _a_most_likely_count(prompt: str, answer: Any) -> None:
    n = int(_after(r"(?:rolled|done|plants|takes|makes|receives) ", prompt))
    if "ball" in prompt:
        red, blue = (int(v) for v in re.findall(r"(\d+) (?:red|blue) ball", prompt))
        p = F(red, red + blue)
    elif "die" in prompt:
        p = {
            "the number 6": F(1, 6),
            "greater than 4": F(1, 3),
            "less than 5": F(2, 3),
            "multiple of 3": F(1, 3),
            "even": F(1, 2),
        }[re.search(r"the number 6|greater than 4|less than 5|multiple of 3|even", prompt)[0]]  # type: ignore[index]
    else:
        p = _after("with probability ", prompt)
    chances = [math.comb(n, k) * p**k * (1 - p) ** (n - k) for k in range(n + 1)]
    assert sum(chances) == 1
    best = [k for k, chance in enumerate(chances) if chance == max(chances)]
    assert best == [answer]


#: What is asked, as the last sentence of a question shows it, and what then holds.
_RULES: list[tuple[str, Callable[[str, Any], None]]] = [
    (r"the most probable one\?", _a_most_likely_count),
    (r"What is the median of \$X\$", _a_median),
    (r"What is the number \$a\$", _any_number),
    (r"which number does the mean", _a_positive_number),
    (
        r"[Ff]or which number|Which value of \$z\$|Which score|Which length|What is the new reading|which weight|which price",
        _a_positive_number,
    ),
    (r"What is the (least|number \$n\$|mean of \$X\$)|What is \$n\$", _a_positive_number),
    (r"By how much", _a_positive_number),
    (r"[Hh]ow many", _a_count),
    (r"expected number of (rolls|draws|shots|seeds|parts|calls|spins)", _a_waiting_time),
    (r"expected (number|value|score)", _an_expected_value),
    (r"probability|What share|What is \$P|on margin", _a_chance),
    (r"margin of error, as a number between 0 and 1", _a_chance),
    (r"correlation coefficient", _a_correlation),
    (r"covariance|slope|intercept|residual of the point|standard score", _any_number),
    (r"test statistic|predict", _any_number),
    (r"variance|standard deviation|[Ss]um of (the )?squares|F statistic", _a_positive_number),
    (r"chi-square|margin of error|\$\\sigma\$", _a_positive_number),
    (r"mean|median|score|price|value|number", _a_mean_of_values),
]


def _check_one_number(prompt: str, answer: Any) -> None:
    asked = next(part for part in re.split(r"(?<=[.?]) (?=[A-Z$])", prompt) if "?" in part)
    # The question itself comes after its condition.
    for pattern, check in _RULES:
        if re.search(pattern, asked):
            check(prompt, answer)
            return
    raise AssertionError(f"no rule for {asked!r}")


def _check_two_numbers(draft: Draft) -> None:
    prompt, names, (first, second) = draft.prompt, draft.names, draft.answer
    if names == ("a", "b") and ("lower end" in prompt or "$a < b$" in prompt):
        assert first < second
        if found := re.search(r"has mean \$\\bar\{x\} = (\d+)\$", prompt):
            assert (first + second) / 2 == int(found[1])
        if "uniformly" in prompt:
            assert (first + second) / 2 == sp.Rational(str(_after("Its mean is ", prompt)))
        if "in favour" in prompt:
            size, count = _after(r"n = ", prompt), _after(r"people, ", prompt)
            assert (first + second) / 2 == sp.Rational(str(count / size))
            assert first > 0 and second < 1
    elif names == ("a", "b") and "density" in prompt:
        high = int(re.search(r"x \\le (\d+)\$", prompt)[1])  # type: ignore[index]
        assert first > 0 and first + second * high > 0
    elif names == ("a", "b") and "The data are" in prompt:
        points = [(sp.Rational(str(x)), sp.Rational(str(y))) for x, y in _points_of(prompt)]
        off = [y - first - second * x for x, y in points]
        assert sum(off) == 0
        assert sum(rest * x for rest, (x, _) in zip(off, points, strict=True)) == 0
    elif names == ("a", "b"):
        n = _after("For ", prompt)
        x, y = _after(r"\\sum x_i = ", prompt), _after(r"\\sum y_i = ", prompt)
        assert first + second * sp.Rational(str(x / n)) == sp.Rational(str(y / n))
    elif names == ("c", "d"):
        assert second != 0
    elif names == ("m", "d"):
        values = [int(v) for v in re.findall(r"the value (\d+) occurs", prompt)]
        assert min(values) < first < max(values) and min(values) < second < max(values)
        assert first != second
    elif names == ("q", "f"):
        assert first > 0 and second in (1, 2, 3)
    else:
        assert names in {("m", "s"), ("m", "v"), ("m", "e"), ("b", "w")}, names
        assert second > 0


#: Kinds that cannot give eight different answers among forty drafts, with their own bound.
_FEWER_ANSWERS: dict[str, int] = {}


@pytest.mark.parametrize(("subject", "name", "level", "kind"), ALL_KINDS, ids=KIND_NAMES)
def test_every_kind_gives_answers_that_can_be_right(
    subject: str, name: str, level: int, kind: Kind
) -> None:
    """Forty drafts of each kind: the two ways agree, the text is clean, the answer possible."""
    drafts = _drafts(kind, 40)
    assert len({draft.prompt for draft in drafts}) >= 8
    # An edition does not ask for the same number again and again.
    answers = {str(draft.answer) for draft in drafts}
    assert len(answers) >= _FEWER_ANSWERS.get(kind.__name__, 8), sorted(answers)
    for index, draft in enumerate(drafts):
        _check_text(draft.prompt)
        _check_symbols(draft.prompt)
        _check_percent(draft.prompt, _values(draft))
        _check_drawn(draft.prompt)
        if draft.kind == "tuple":
            _check_two_numbers(draft)
        else:
            _check_one_number(draft.prompt, draft.answer)
        if index < 12:
            question = finish(draft, f"tests/{index}", subject, name, level)
            assert " against " in question.verified
            _check_drawn(f"${question.answer_latex}$")


def _check_drawn(text: str) -> None:
    """A page draws every formula of a text; none is left as it was written."""
    shown = text_with_math(text)
    assert "<code>" not in shown, text
    ElementTree.fromstring(f"<p>{shown}</p>")


def _bumped(value: Any) -> Any:
    whole = isinstance(value, int) or getattr(value, "denominator", 0) == 1
    return value + (1 if whole else F(1, 7))


@pytest.mark.parametrize(("subject", "name", "level", "kind"), ALL_KINDS, ids=KIND_NAMES)
def test_the_second_way_of_every_kind_refuses_a_wrong_answer(
    subject: str, name: str, level: int, kind: Kind
) -> None:
    """The answer inside ``verify`` is changed a little: the check has to notice it."""
    for draft in _drafts(kind, 3, "wrong"):
        verify = draft.verify
        names = verify.__code__.co_freevars
        cells = dict(zip(names, verify.__closure__ or (), strict=True))
        for wanted in _values(draft):
            refused = 0
            for cell in cells.values():
                old = cell.cell_contents
                if isinstance(old, (list, tuple)):
                    places = [k for k, value in enumerate(old) if _is(value, wanted)]
                    changed = [
                        type(old)(_bumped(v) if k == place else v for k, v in enumerate(old))
                        for place in places
                    ]
                else:
                    changed = [_bumped(old)] if _is(old, wanted) else []
                for new in changed:
                    cell.cell_contents = new
                    try:
                        with mp.workdps(40):
                            verify()
                    except VerificationError:
                        refused += 1
                    except KeyError:
                        # The changed number was a key of a table, not the answer.
                        continue
                    finally:
                        cell.cell_contents = old
            assert refused, (kind.__name__, draft.prompt, wanted)


def _is(value: Any, wanted: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, Fraction, sp.Expr)):
        return False
    return bool(tools.exact(value) == wanted)


# --------------------------------------------------------------------------
# A second program reads the printed text
# --------------------------------------------------------------------------

#: For each subject, a program that shares nothing with the question types.  It knows a question
#: by its printed text alone and computes the answer again, in two ways of its own.
SOLVERS: dict[str, ModuleType] = {
    "probability": probability_solver,
    "statistics": statistics_solver,
}


@pytest.mark.parametrize(("subject", "name", "level", "kind"), ALL_KINDS, ids=KIND_NAMES)
def test_a_second_program_finds_the_same_answer_from_the_printed_text(
    subject: str, name: str, level: int, kind: Kind
) -> None:
    """Eight drafts of each kind: the text alone is enough, and it leads to the same answer."""
    solver = SOLVERS[subject]
    for index, draft in enumerate(_drafts(kind, 8, "solved")):
        question = finish(draft, f"tests/{index}", subject, name, level)
        found = solver.solve(question.prompt)
        assert isinstance(found, list) == (question.kind == "tuple"), question.prompt
        reply = f"({', '.join(found)})" if isinstance(found, list) else found
        verdict = check_answer(f"ANSWER: {reply}", question.spec())
        assert (verdict.outcome, verdict.reason) == (Outcome.CORRECT, "equal"), (
            question.prompt,
            question.answer,
            found,
        )
        # A text with one sentence more is another question: the program does not guess.
        if index == 0:
            with pytest.raises(solver.Unknown):
                solver.solve(f"{question.prompt} Round the result to two places.")


def test_the_published_edition_passes_every_check_and_is_solved_again_from_its_text() -> None:
    """The 360 questions of the first edition, as a model is asked them."""
    edition = load_statistics_edition("statistics-2026-12")
    assert len(edition.questions) == 360
    _check_questions(edition.questions)
    for question in edition.questions:
        found = SOLVERS[question.subject].solve(question.prompt)
        assert isinstance(found, list) == (question.kind == "tuple"), question.id
        reply = f"({', '.join(found)})" if isinstance(found, list) else found
        verdict = check_answer(f"ANSWER: {reply}", question.spec())
        assert (verdict.outcome, verdict.reason) == (Outcome.CORRECT, "equal"), (
            question.id,
            question.answer,
            found,
        )


def test_the_second_program_shares_no_code_with_the_question_types() -> None:
    for solver in SOLVERS.values():
        source = Path(solver.__file__).read_text(encoding="utf-8")
        assert "mostlyright" not in source
        assert not re.search(r"^ *(from|import) +\.", source, flags=re.MULTILINE)
        with pytest.raises(solver.Unknown):
            solver.solve("What is the probability of rain tomorrow?")


# --------------------------------------------------------------------------
# Distributions add up, and a least or a most likely number is one
# --------------------------------------------------------------------------


def test_the_probabilities_of_all_values_of_a_count_add_up_to_one() -> None:
    for p in (F(1, 6), F(3, 10), F(5, 7)):
        for n in range(1, 9):
            chances = [probability._pmf(n, k, p) for k in range(n + 1)]
            assert sum(chances) == 1 and chances == tools.trials([p] * n)
            assert sum(tools.patterns([p] * n).values()) == 1
            mean = sum(k * chance for k, chance in enumerate(chances))
            assert mean == n * p
            assert tools.spread_of_count(p, n) == n * p * (1 - p)
    for among, red, draws in ((9, 4, 3), (12, 7, 5), (52, 13, 5)):
        assert sum(probability._choose(red, k, among, draws) for k in range(draws + 1)) == 1
        assert sum(probability._hands((red, among - red), draws).values()) == 1
    for k in range(4):
        mean = F(5, 2)
        exactly = probability._poisson(mean, k, k)
        with mp.workdps(40):
            tools.nearly(exactly, probability._arrived(mean, k) - probability._arrived(mean, k + 1))
    with mp.workdps(40):
        terms = [probability._poisson(F(3), k, k) for k in range(60)]
        tools.nearly(mp.fsum(tools.mpf(term) for term in terms), 1)


def test_the_questions_on_one_table_add_up_to_one() -> None:
    """The same numbers with each possible count in the question: the answers fill up 1."""
    # A binomial count, by the question itself: 6 rolls, an even number.
    answers = []
    for k in range(1, 6):
        draft = probability._exactly_k(_Fixed(0, _At(4), 6, k))
        answers.append(F(str(draft.answer)))
    assert sum(answers) == 1 - F(2, 2**6)
    # Red balls among 3 draws from 4 red and 6 blue ones, with none and all of them apart.
    some = [F(str(probability._exactly_red(_Fixed(4, 6, 3, k)).answer)) for k in (1, 2)]
    every = F(str(probability._all_red(_Fixed(4, 6, 3)).answer))
    least = F(str(probability._some_red(_Fixed(4, 6, 3)).answer))
    assert sum(some) + every == least


@pytest.mark.parametrize(
    "kind",
    [
        statistics._size_for_a_mean,
        statistics._size_for_a_share,
        statistics._size_for_an_error,
        statistics._size_for_a_length,
        statistics._size_for_two_groups,
        statistics._more_for_a_mean,
        statistics._more_for_a_share,
        statistics._size_to_reject,
    ],
)
def test_a_least_size_is_enough_and_one_less_is_not(kind: Kind) -> None:
    """Read from the text alone: the margin of error for n, and for n - 1."""
    for draft in _drafts(kind, 60, "least"):
        prompt, answer = draft.prompt, int(draft.answer)
        z = _after(r"\$z = ", prompt) if "$z = " in prompt and "mu_0" not in prompt else F(1)
        goal = F(1)
        if "mu_0" in prompt:
            spread = _after(r"sigma = ", prompt)
            z = _after("at least ", prompt)
            goal = _after(r"\\bar\{x\} = ", prompt) - _after(r"mu_0 = ", prompt)
            square = spread**2
        else:
            goal = [F(v) for v in re.findall(r"at most (\d+(?:\.\d+)?)", prompt)][-1]
            if "p (1 - p)" in prompt and "first random sample" not in prompt:
                p = _after(r"planning value \$p = ", prompt)
                square = p * (1 - p)
            elif "first random sample" in prompt:
                first, count = _after("sample of ", prompt), _after("people, ", prompt)
                square = count / first * (1 - count / first)
                answer += int(first)
            elif "two populations" in prompt:
                one, other = _list_after("populations are ", prompt.replace(". The", " ."))
                square = one**2 + other**2
            elif "sigma" in prompt:
                square = _after(r"sigma = ", prompt) ** 2
            else:
                square = _after("standard deviation of ", prompt) ** 2
        if "length of the interval" in prompt:
            goal /= 2
        if "observations already" in prompt:
            answer += int(_after("There are ", prompt))
        assert z**2 * square / answer <= goal**2 < z**2 * square / (answer - 1), prompt


def test_a_least_number_of_trials_reaches_its_goal_and_one_less_does_not() -> None:
    for draft in _drafts(probability._least_trials, 60):
        if "with probability" not in draft.prompt:
            continue
        p, goal = _after("with probability ", draft.prompt), _after("is at least ", draft.prompt)
        n = int(draft.answer)
        assert 1 - (1 - p) ** n >= goal > 1 - (1 - p) ** (n - 1)


def test_a_least_count_is_rejected_and_one_less_is_not() -> None:
    for draft in _drafts(statistics._least_count_to_reject, 60):
        prompt, count = draft.prompt, int(draft.answer)
        share, size = float(_after(r"p_0 = ", prompt)), float(_after(r"\$n = ", prompt))
        critical = float(_after("is at least ", prompt))

        def z(found: int, share: float = share, size: float = size) -> float:
            return (found / size - share) / math.sqrt(share * (1 - share) / size)

        assert z(count) >= critical > z(count - 1)


def test_a_sum_of_squared_residuals_is_least_for_the_line() -> None:
    for draft in _drafts(statistics._squared_residuals, 60):
        points = _points_of(draft.prompt)
        a, b = tools.line(points)

        def off(p: Fraction, q: Fraction, points: Any = points) -> Fraction:
            return sum(((y - p - q * x) ** 2 for x, y in points), F(0))

        least = off(a, b)
        assert tools.exact(least) == draft.answer and least > 0
        for p, q in ((a + F(1, 9), b), (a - F(1, 9), b), (a, b + F(1, 9)), (a, b - F(1, 9))):
            assert off(p, q) > least


def test_a_correlation_is_the_same_from_the_text_in_floating_point_numbers() -> None:
    for kind in (statistics._r_of_points, statistics._r_of_more_points):
        for draft in _drafts(kind, 40):
            points = [(float(x), float(y)) for x, y in _points_of(draft.prompt)]
            n = len(points)
            across, up = sum(x for x, _ in points) / n, sum(y for _, y in points) / n
            top = sum((x - across) * (y - up) for x, y in points)
            one = sum((x - across) ** 2 for x, _ in points)
            other = sum((y - up) ** 2 for _, y in points)
            assert float(draft.answer) == pytest.approx(top / math.sqrt(one * other), rel=1e-9)


def _groups_of(prompt: str) -> list[list[Fraction]]:
    texts = re.findall(r"[Gg]roup \d has the values ([^;.]*)", prompt)
    return [[F(v) for v in re.findall(r"\d+", text)] for text in texts]


def test_the_sums_of_squares_of_groups_make_up_the_total() -> None:
    for kind, asked in ((statistics._between_groups, 0), (statistics._within_groups, 1)):
        for draft in _drafts(kind, 40):
            groups = _groups_of(draft.prompt)
            every = [value for group in groups for value in group]
            middle = sum(every) / len(every)
            whole = sum((value - middle) ** 2 for value in every)
            both = statistics._sums(groups)
            assert sum(both) == whole
            assert tools.exact(both[asked]) == draft.answer


def test_expected_numbers_of_a_table_have_the_totals_of_the_table() -> None:
    table = [[21, 41, 28], [9, 29, 12]]
    expected = statistics._independent(table)
    for row, found in zip(table, expected, strict=True):
        assert sum(row) == sum(found)
    for column, found in zip(zip(*table, strict=True), zip(*expected, strict=True), strict=True):
        assert sum(column) == sum(found)
    assert statistics._chi_of_table(table) == statistics._by_table(table) > 0
    assert statistics._by_table([[10, 20], [30, 60]]) == 0


def test_the_zones_of_the_rule_are_those_of_the_three_shares() -> None:
    zones = statistics._ZONES
    assert sum(zones) == 10_000 and zones == zones[::-1]
    for k, within in ((1, F(68, 100)), (2, F(95, 100)), (3, F(997, 1000))):
        assert statistics._zones(-k, k) == within == statistics._WITHIN[k]
    ends = [statistics._up_to(k) for k in range(-3, 4)]
    assert all(one < other for one, other in pairwise(ends))


def test_two_events_leave_room_for_neither_of_them() -> None:
    for index in range(300):
        try:
            first, second, both = probability._overlap(Rng("events", index))
        except Retry:
            continue
        # The four cases have chances above zero, and the events are not independent.
        assert min(both, first - both, second - both, 100 - first - second + both) > 0
        assert 100 * both != first * second


def test_a_density_is_never_negative_and_has_the_area_one() -> None:
    for index in range(200):
        shape = probability._shape(Rng("shapes", index))
        assert tools.between(shape.density, shape.low, shape.high) == 1
        for step in range(11):
            x = shape.low + F(step * (shape.high - shape.low), 10)
            assert sum(c * x**k for k, c in enumerate(shape.density)) >= 0


def test_the_checks_of_a_text_notice_a_loose_symbol_a_percentage_and_stiff_english() -> None:
    margin = "The margin of error is $z \\frac{\\sigma}{\\sqrt{n}}$. What is it?"
    loose = [
        f"A population has a standard deviation of 3. A sample has 25 values. {margin}",
        f"A population has known standard deviation $\\sigma = 3$. {margin}",
        "The values are 1, 2 and 6. What is their variance (with the divisor $n$)?",
        "What is $S_{xx} = \\sum (x_i - \\bar{x})^2$ for these points?",
    ]
    for prompt in loose:
        with pytest.raises(AssertionError):
            _check_symbols(prompt)
    sample = (
        "A population has known standard deviation $\\sigma = 3$. A sample has $n = 25$ values."
    )
    _check_symbols(f"{sample} {margin}")
    percent = "Of all parts, 5% are defective. What is the probability"
    with pytest.raises(AssertionError):
        _check_percent(f"{percent} that both of two parts are?", [F(1, 400)])
    _check_percent(f"{percent}, as a number between 0 and 1, that both are?", [F(1, 400)])
    for words in (
        "has the mean 4",
        "has the standard deviation $\\sigma = 4$",
        "shows a number from 1 to 2",
    ):
        with pytest.raises(AssertionError):
            _check_text(f"This variable {words}. What is its score?")


# --------------------------------------------------------------------------
# What makes no good question
# --------------------------------------------------------------------------


def test_the_generator_refuses_answers_that_make_no_good_question() -> None:
    def verify() -> str:
        return "one against the other"

    text = "There are 3 of 8 balls, with $\\frac{2}{9}$ and 0.35 and 68%. What is it?"
    assert tools.numbers_in(text) == {F(3), F(8), F(2, 9), F(7, 20), F(17, 25)}
    # A number of the question, in any form, is no answer; nor is zero.
    for bad in (3, F(8), F(2, 9), F(7, 20), F(17, 25), 0):
        with pytest.raises(Retry):
            tools.number(text, bad, verify)
    assert tools.number(text, F(5, 8), verify).answer == sp.Rational(5, 8)
    # A probability is neither 0 nor 1, nor beyond them.
    for bad in (0, 1, F(9, 8), F(-1, 8), 1 - sp.exp(0)):
        with pytest.raises(Retry):
            tools.probability(text, bad, verify)
    assert tools.probability(text, 1 - sp.exp(-2), verify).answer == 1 - sp.exp(-2)
    # Long numbers are no numbers to calculate with by hand.
    for bad in (10**6, F(1, 10**6), sp.sqrt(100_003), sp.exp(-1) * 1_234_567):
        with pytest.raises(Retry):
            tools.settled(bad)
    assert tools.settled(999_999) == 999_999
    with pytest.raises(Retry):
        tools.several(text, ("a", "b"), (F(1, 2), 3), verify)
    assert tools.several(text, ("a", "b"), (F(1, 2), 3), verify, repeats=True).names == ("a", "b")


def test_kinds_refuse_degenerate_numbers() -> None:
    cases: list[tuple[Kind, tuple[Any, ...]]] = [
        # All drawn values are equal: no variance.
        (statistics._sample_variance, (4, 7, 7, 7, 7)),
        # The paired differences are all equal: no t statistic; or their mean is 0.
        (statistics._t_of_differences, (4, 3, 3, 3, 3)),
        (statistics._t_of_differences, (4, 3, -3, 2, -2)),
        # The groups have one mean: nothing between them.
        (statistics._between_groups, (2, 5, 3, -1, 0, 1, 5, 3, 0, -1, 1)),
        # The observed numbers are the expected ones.
        (statistics._three_equal_classes, (20, 0, 0)),
        # The points lie on one line.
        (statistics._squared_residuals, (4, [0, 1, 2, 3], 1, 2, 0, 0, 0, 0)),
        # (n + 1) p is whole: two counts are equally likely.
        (probability._most_likely, (0, _At(4), 9)),
        # Two independent events cannot be told from a pair with this chance for both.
        (probability._either, (8, 10, 20)),
        # Equal lifetimes: the answer is 1/2 without any calculation.
        (probability._which_fails_first, (4, "lamp", 4, "fan")),
        # The middle values of the list are equal, so the median is a value of the list.
        (statistics._median_of_a_list, (4, 3, 9, 9, 20)),
        # Three deviations of 16 below a mean of 40: a rod with a length of -8 centimetres,
        # as the answer, as the value that is given, and as one of two values that are given.
        (statistics._value_of_a_score, (40, 16, -12, 4)),
        (statistics._deviation_from_a_score, (40, 16, -12, 4)),
        (statistics._mean_and_deviation, (40, 16, -12, 4, 4, 4)),
        (statistics._third_score, (40, 16, -12, 4, 4, 4)),
        # Three deviations of 16 below 48, or of 13 below 40: "0 centimetres", "1 centimetres".
        (statistics._deviation_from_a_score, (48, 16, -12, 4)),
        (statistics._mean_and_deviation, (40, 13, -12, 4, 4, 4)),
        # A mean of 9 observations that is 27 below 20: the words would give it as -7.
        (statistics._score_of_a_mean, (20, 27, 9, -27, 1)),
        # Nine parcels with a mean of 10 kilograms that weigh 94 less than expected: -4.
        (statistics._score_of_a_total, (10, 11, 9, -94)),
        # 2.58 deviations of 39/3 below a mean of 25: the number asked for would be -8.54.
        (statistics._limit_for_a_mean, (25, 39, 9, F(258, 100), 0)),
    ]
    for kind, numbers in cases:
        with pytest.raises(Retry):
            kind(_Fixed(*numbers))


def test_a_wrong_sum_of_probabilities_and_a_false_statement_are_noticed() -> None:
    with pytest.raises(VerificationError, match="add up to 1"):
        tools.moments({1: F(1, 2), 2: F(1, 3)})
    with pytest.raises(VerificationError, match="differ"):
        tools.equal(F(1, 3), F(1, 4))
    with pytest.raises(VerificationError, match="differ"):
        tools.nearly(1, mp.mpf("1.0000000000001"))
    with pytest.raises(ValueError, match="no short decimal"):
        tools.decimal(F(1, 3))
    assert [tools.decimal(v) for v in (F(7, 20), F(-1, 200), 12, F(1, 8))] == [
        "0.35",
        "-0.005",
        "12",
        "0.125",
    ]


# --------------------------------------------------------------------------
# Examples that were worked out by hand
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class _At:
    """The place of an item in the list from which a kind of exercise chooses."""

    place: int


class _Fixed(Rng):
    """A stream that gives the numbers of an example, in the order in which they are drawn."""

    def __init__(self, *numbers: Any) -> None:
        super().__init__("fixed")
        self.left = list(numbers)

    def below(self, limit: int) -> int:
        value = self.left.pop(0)
        assert 0 <= value < limit
        return value

    def randint(self, low: int, high: int) -> int:
        value = self.left.pop(0)
        assert low <= value <= high, (low, value, high)
        return value

    def nonzero(self, low: int, high: int) -> int:
        value = self.randint(low, high)
        assert value != 0
        return value

    def choice(self, items: Sequence[Any]) -> Any:
        value = self.left.pop(0)
        if isinstance(value, _At):
            return items[value.place]
        assert value in items, (value, items)
        return value

    def chance(self, numerator: int, denominator: int) -> bool:
        return bool(self.left.pop(0))

    def shuffled(self, items: Sequence[Any]) -> list[Any]:
        value = self.left.pop(0)
        assert sorted(value) == sorted(items)
        return list(value)

    def sample(self, items: Sequence[Any], count: int) -> list[Any]:
        value = self.left.pop(0)
        assert len(value) == count and set(value) <= set(items)
        return list(value)


_Z95 = F(196, 100)

#: A type, a kind of exercise, its numbers in the order of the draws, words of the question,
#: and the answer, worked out by hand as the comment shows.
EXAMPLES: list[tuple[str, Kind, tuple[Any, ...], str, str]] = [
    # 10 * 9 * 8/(3 * 2 * 1) = 120.
    ("counting_arrangements", probability._one_committee, (10, 3), "3 people is chosen", "120"),
    # 7 steps, of which 3 go up: 7 * 6 * 5/6 = 35.
    ("counting_arrangements", probability._grid_paths, (4, 3), "$(4, 3)$", "35"),
    # 5!/2! = 60 rows, of which 4! = 24 have the two E side by side.
    ("counting_arrangements", probability._equal_letters_apart, (("SEVEN", "E"),), "SEVEN", "36"),
    # 6 pairs of red ones times 6 blue ones over 120 selections: 36/120.
    ("draws_without_replacement", probability._exactly_red, (4, 6, 3, 2), "4 red balls", "3/10"),
    # 2, 2 and 3 balls, 4 drawn: 1 * 2 * 3 + 2 * 1 * 3 + 2 * 2 * 3 = 24 of 35 selections.
    ("draws_without_replacement", probability._every_colour, (2, 2, 3, 4), "each colour", "24/35"),
    # 1 - 0.6 * 0.5 = 0.7.
    ("events_and_unions", probability._one_of_two, (8, 10), "$P(A) = 0.4$", "7/10"),
    # Up to 60: 15 multiples of 4, 10 of 6, 5 of 12: 20 of 60.
    ("events_and_unions", probability._divisible, (60, (4, 6)), "4 and 6", "1/3"),
    # The second ball is red: 3 red ones among the 9 others.
    ("conditional_probability", probability._earlier_draw, (4, 6, 0), "ball is red?", "1/3"),
    # 0.1/0.4.
    ("conditional_probability", probability._from_chances, (10, 8, 10), "occur is 0.1.", "1/4"),
    # 2/5 against 4/6: (2/5)/(2/5 + 2/3) = (6/15)/(16/15).
    ("bayes_rule", probability._which_urn, (2, 3, 4, 2), "Urn II holds 4 red", "3/8"),
    # Of 1000 people 100 are ill, 90 of them positive; 45 of the 900 others are: 90/135.
    ("bayes_rule", probability._positive_test, (10, 10, 15), "negative for 95%", "2/3"),
    # 4 rolls, 2 of them even: 6 of the 16 patterns.
    ("binomial_probabilities", probability._exactly_k, (0, _At(4), 4, 2), "exactly 2?", "3/8"),
    # With 0.5: 1 - 1/8 = 0.875 is too small, 1 - 1/16 = 0.9375 is enough.
    (
        "binomial_probabilities",
        probability._least_trials,
        (3, _At(0), 5, F(9, 10)),
        "with probability 0.5",
        "4",
    ),
    # 10 points for the 6, and 4 points for the 4 and the 5: (10 + 4 + 4)/6 = 3.
    ("expected_values", probability._points_of_a_die, (1, 2, 10, 4), "shows 4 or 5", "3"),
    # The larger of two numbers from 1 to 4 is 1, 2, 3, 4 in 1, 3, 5, 7 of 16 rolls: 50/16.
    ("expected_values", probability._two_dice_with_n, (4, 0), "larger", "25/8"),
    # A number greater than 4 at last after two others: 2/3 * 2/3 * 1/3.
    ("waiting_times", probability._first_at, (0, _At(1), 3), "roll number 3", "4/27"),
    # 1/4, 1/4 and 1/2: 4 + 4 + 2 - (2 + 4/3 + 4/3) + 1 = 19/3.
    ("waiting_times", probability._three_outcomes, (4, 1, 1, 2), "4 equal sectors", "19/3"),
    # Mean 2: 2^2 exp(-2)/2.
    ("poisson_probabilities", probability._exact_count, (2, 4, _At(0)), "mean 2.", "2*exp(-2)"),
    # Each of 3 customers is in shop A with 1/3: 3 * 1/3 * 4/9.
    ("poisson_probabilities", probability._part_of_a_total, (1, 2, 3, 1), "exactly 3", "4/9"),
    # The integral of x^2 from 0 to 3 is 9.
    ("probability_densities", probability._constant, (3, 1, 0, 2), "c x^2", "1/9"),
    # f(x) = x/2 on [0, 2]: m^2/4 = 1/2.
    ("probability_densities", probability._median_of_a_density, (2, 1, 0, 1), "c x$", "sqrt(2)"),
    # From 2 to 8: 6^2/12.
    ("uniform_and_exponential", probability._uniform_variance, (2, 6), "from 2 to 8", "3"),
    # The rates are 1/2 and 1/6: (1/2)/(2/3).
    (
        "uniform_and_exponential",
        probability._which_fails_first,
        (2, "lamp", 6, "fan"),
        "mean 6 for part B",
        "3/4",
    ),
    # The root of 9 + 16.
    ("sums_of_variables", probability._spread_of_two, (3, 4, 0), "are 3 and 4", "5"),
    # Two of 1 to 5: the sums 3, 4, 5, 5, 6, 6, 7, 7, 8, 9 are off 6 by squares with the sum 30.
    ("sums_of_variables", probability._sum_without_replacement, (5, 2), "two balls", "3"),
    # (10 * 60 + 30 * 80)/40 = 3000/40.
    ("mean_and_median", statistics._mean_of_two_groups, (10, 30, 60, 80), "30 students", "75"),
    # In order: 3, 9, 14, 20: half of 23.
    ("mean_and_median", statistics._median_of_a_list, (4, 14, 3, 20, 9), "14, 3, 20", "23/2"),
    # The mean is 5: 9 + 1 + 1 + 9 = 20, over 3.
    (
        "variance_and_deviation",
        statistics._sample_variance,
        (4, 2, 4, 6, 8),
        "2, 4, 6 and 8",
        "20/3",
    ),
    # 2, 4 and 2 times 0, 3 and 6: the mean is 3, and four values are off by 3: 36/8.
    (
        "variance_and_deviation",
        statistics._variance_from_counts,
        ([0, 3, 6], 1, 2, 1),
        "the value 3 occurs 4 times",
        "9/2",
    ),
    # 12 above the mean, with the deviation 8.
    (
        "standard_scores",
        statistics._score_of_a_value,
        (60, 8, 12),
        "a length of 72 centimetres",
        "3/2",
    ),
    # 40 at -1 and 70 at 2: 30 for three deviations.
    (
        "standard_scores",
        statistics._mean_and_deviation,
        (50, 10, -5, 5, 10, 5),
        "70 centimetres has a standard score of 2",
        "(50, 10)",
    ),
    # Outside two deviations lie 5%, half of them above.
    (
        "empirical_rule",
        statistics._one_end,
        (100, 10, _At(0), (2, None)),
        "greater than 120",
        "1/40",
    ),
    # 16% lie above one deviation and 2.5% below two: 18.5% of 2000 are not between them.
    (
        "empirical_rule",
        statistics._expected_outside,
        (100, 10, _At(2), (-2, 1), 10),
        "that are not between 80 and 110",
        "370",
    ),
    # 2.5% above two deviations and 16% above one: 25/160.
    (
        "empirical_rule",
        statistics._tail_of_a_tail,
        (100, 10, _At(0), (1, 2), 1),
        "greater than 110",
        "5/32",
    ),
    # 30/20.
    ("lines_of_best_fit", statistics._slope_from_sums, (20, 50, 30), "S_{xy} = 30", "3/2"),
    # (0, 1), (1, 3), (2, 2), (3, 6): S_xx = 5, S_xy = 7, S_yy = 14, and 14 - 49/5.
    (
        "lines_of_best_fit",
        statistics._squared_residuals,
        (4, [0, 1, 2, 3], 1, 2, -1, 0, -2, 1),
        "$(0, 1)$, $(1, 3)$, $(2, 2)$ and $(3, 6)$",
        "21/5",
    ),
    # 10/(4 * 5).
    ("correlation", statistics._r_from_covariance, (4, 5, 10), "is 10", "1/2"),
    # The root of 0.4 * 0.9 = 0.36.
    ("correlation", statistics._r_from_two_slopes, (4, 9, 1), "b = 0.4", "3/5"),
    # 12/6.
    ("sample_means", statistics._spread_of_a_mean, (12, 36), "36 independent", "2"),
    # Pairs of 1, 3, 5, 7 have the means 2, 3, 4, 4, 5, 6: (4 + 1 + 0 + 0 + 1 + 4)/6.
    (
        "sample_means",
        statistics._samples_without_replacement,
        (4, [1, 3, 5, 7], 2),
        "1, 3, 5 and 7",
        "5/3",
    ),
    # 1.96 * 20/10 = 3.92 on both sides of 50.
    (
        "confidence_intervals",
        statistics._both_ends,
        (20, 100, _Z95, 50),
        "x} = 50",
        "(1152/25, 1348/25)",
    ),
    # 1.96 * 0.5/10 = 0.098 on both sides of 0.5.
    (
        "confidence_intervals",
        statistics._share_ends,
        (50, 100, _Z95),
        "50 are in favour",
        "(201/500, 299/500)",
    ),
    # (1.96 * 10/2)^2 = 96.04.
    ("sample_sizes", statistics._size_for_a_mean, (8, 4, 10, _Z95), "at most 2?", "97"),
    # 1.96^2 * 0.25/0.05^2 = 384.16.
    ("sample_sizes", statistics._size_for_a_share, (10, _Z95, 10), "at most 0.05?", "385"),
    # 3 above 100, with the error 15/5 = 3: here 6/3.
    ("test_statistics", statistics._z_of_a_mean, (100, 15, 25, 12, 2), "x} = 106", "2"),
    # Mean 3, squares 4 + 1 + 0 + 9 = 14, s^2 = 14/3: t = 6/sqrt(14/3) = 3 sqrt(42)/7.
    (
        "test_statistics",
        statistics._t_of_differences,
        (4, 1, 2, 3, 6),
        "are 1, 2, 3 and 6",
        "3*sqrt(42)/7",
    ),
    # 25, 18 and 17 against 20 each: (25 + 4 + 9)/20.
    (
        "chi_square_statistics",
        statistics._three_equal_classes,
        (20, 5, -2),
        "25 in class A, 18 in class B and 17 in class C",
        "19/10",
    ),
    # Expected 20, 20 and 30, 30, each off by 10: 5 + 5 + 10/3 + 10/3.
    (
        "chi_square_statistics",
        statistics._statistic_of_two_by_two,
        (5, 5, 10, 4),
        "Of 40 adults, 30 prefer tea and 10 prefer coffee.",
        "50/3",
    ),
    # 1, 2, 3 and 5, 6, 7: the means are off 4 by 2, six times 4.
    (
        "analysis_of_variance",
        statistics._between_groups,
        (2, 4, 3, -3, -2, -1, 4, 3, 1, 2, 3),
        "1, 2 and 3; group 2 has the values 5, 6 and 7",
        "24",
    ),
    # 40/2 = 20 over 60/12 = 5.
    ("analysis_of_variance", statistics._f_from_sums, (3, 5, 40, 60), "groups is 40", "4"),
]


@pytest.mark.parametrize(
    ("name", "kind", "numbers", "words", "answer"),
    EXAMPLES,
    ids=[f"{name}-{kind.__name__[1:]}" for name, kind, *_ in EXAMPLES],
)
def test_the_program_agrees_with_an_example_worked_out_by_hand(
    name: str, kind: Kind, numbers: tuple[Any, ...], words: str, answer: str
) -> None:
    stream = _Fixed(*numbers)
    draft = kind(stream)
    assert not stream.left
    assert words in draft.prompt, draft.prompt
    subject, level = next((s, at) for s, n, at, k in ALL_KINDS if (n, k) == (name, kind))
    assert finish(draft, "tests/example", subject, name, level).answer == answer


def test_every_type_has_two_examples_worked_out_by_hand() -> None:
    count = Counter(name for name, *_ in EXAMPLES)
    assert set(count) == {name for _, name in STATISTICS_TEMPLATES}
    assert min(count.values()) >= 2
