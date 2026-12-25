"""The questions of physics and chemistry: every answer is a number with a unit."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path

import pytest
from mpmath import mp

from mostlyright.answers.check import Outcome, browser_check, check_answer
from mostlyright.answers.quantity import (
    QUANTITY_FIGURES,
    quantity_latex,
    read_quantity,
    read_reference,
    rounded_quantity,
    shown_quantity,
    shown_unit,
)
from mostlyright.cli import main
from mostlyright.edition import build_edition, load_edition, template_order, write_edition
from mostlyright.questions import (
    HARDER_TEMPLATES,
    LEVELS,
    TEMPLATES,
    UNIT_TEMPLATES,
    UNITS_GENERATOR_VERSION,
    Question,
    make_question,
    subjects_of,
    wrong_answers,
)
from mostlyright.questions.base import Retry, VerificationError
from mostlyright.questions.units import chemistry, physics, substances, tools
from mostlyright.simulate import PROFILES, planned_counts, planned_reply
from mostlyright.suggestion import suggestions

ALL_TEMPLATES = sorted(UNIT_TEMPLATES)

#: The units in which each type of question asks for its answer.
UNITS_OF = {
    "circular_motion": {"N", "m", "m/s"},
    "energy_conservation": {"cm", "m", "m/s"},
    "heating_and_melting": {"degC", "kJ"},
    "hydrostatic_pressure": {"kN", "kPa", "m", "mm"},
    "incline_with_friction": {"m", "m/s", "m/s^2", "s"},
    "inelastic_collision": {"J", "cm", "m", "m/s"},
    "oscillation_period": {"N/m", "m", "m/s", "s"},
    "projectile_motion": {"m", "m/s", "s"},
    "resistor_circuit": {"J", "V", "W", "mA", "mW"},
    "stopping_distance": {"m", "m/s", "m/s^2"},
    "amount_of_substance": {"g", "mol"},
    "electrolysis": {"A", "L", "g", "min", "um"},
    "first_order_decay": {"h", "h^-1", "mg", "min", "min^-1", "mol/L", "s", "s^-1"},
    "gas_volume": {"L", "g", "g/L", "kPa"},
    "limiting_reagent": {"g", "mol/L"},
    "reaction_heat": {"g", "kJ", "kJ/mol"},
    "reaction_mass": {"g"},
    "solution_concentration": {"g", "mL", "mol/L"},
    "titration": {"g", "mL", "mol/L"},
    "weak_acid": {"mol/L"},
}
#: The units that a question names by their word; the others it names by their sign.
WORDS = {
    "m": "metres",
    "s": "seconds",
    "g": "grams",
    "L": "litres",
    "N": "newtons",
    "J": "joules",
    "V": "volts",
    "W": "watts",
    "A": "amperes",
    "min": "minutes",
    "h": "hours",
}
#: What every question of a type says: the constants that its answers depend on.
STATED = {
    "projectile_motion": ("Neglect air resistance.", "Take g = 9.81 m/s²."),
    "incline_with_friction": ("Take g = 9.81 m/s².",),
    "circular_motion": ("Take g = 9.81 m/s².",),
    "hydrostatic_pressure": ("Take g = 9.81 m/s².",),
    "heating_and_melting": ("J/(g·°C)",),
    "gas_volume": ("Treat the gas as ideal. R = 8.314 J/(mol·K), and 0 °C = 273.15 K.",),
    "electrolysis": ("The Faraday constant is 96485 C/mol", "Assume that all the charge "),
    "amount_of_substance": ("Molar masses in g/mol:",),
    "reaction_mass": ("Molar masses in g/mol:",),
    "weak_acid": ("without approximating, and neglect the self-ionisation of water.",),
}
#: The constants that a question may state with more than three significant figures.
CONSTANTS = {"8.314", "273.15", "96485"}
_GIVEN = re.compile(r"(?<![0-9A-Za-z.])[0-9]+(?:\.[0-9]+)?(?![0-9⁰¹²³⁴⁵⁶⁷⁸⁹⁻])")

# --------------------------------------------------------------------------
# What a question must not describe: a situation that cannot be, or two readings
# --------------------------------------------------------------------------

_NUMBER = r"([0-9]+(?:\.[0-9]+)?)"
_g = 9.81
#: The heats of combustion of the fuels of the calorimeter, in kJ/mol, as textbooks give them.
HEATS_OF_COMBUSTION = {
    "methanol": 726,
    "ethanol": 1367,
    "propan-1-ol": 2021,
    "butan-1-ol": 2676,
    "hexane": 4163,
    "propanone": 1790,
}


#: How often each sentence that a check has looked for was found: a check must not go blind
#: when the wording of a question changes.
_LOOKED_FOR: Counter[str] = Counter()


def _given(sentence: str, prompt: str) -> list[float] | None:
    """Return the numbers at the places `#` of a sentence of a question, or None without it.

    An ellipsis in the sentence stands for any words between its parts.
    """
    pattern = re.escape(sentence).replace(re.escape("#"), _NUMBER).replace(re.escape("…"), ".*?")
    match = re.search(pattern, prompt)
    _LOOKED_FOR[sentence] += match is not None
    return [float(group) for group in match.groups()] if match else None


def _all(sentence: str, prompt: str) -> list[float]:
    """Return the number of every place of a question that reads as a sentence with one `#`."""
    pattern = re.escape(sentence).replace(re.escape("#"), _NUMBER)
    found = re.findall(pattern, prompt)
    _LOOKED_FOR[sentence] += bool(found)
    return [float(number) for number in found]


def _stopping_distance(prompt: str, value: float, unit: str) -> None:
    found = _given(
        "at # km/h. The driver sees an obstacle # m ahead and starts to brake # s later", prompt
    )
    if found is None:
        return
    assert "Until then the car keeps its speed" in prompt
    speed, ahead, wait = found[0] / 3.6, found[1], found[2]
    # The brakes act before the car is at the obstacle,
    assert ahead > speed * wait
    slowing = _given("then it slows down at a constant # m/s²", prompt)
    if slowing is not None:
        # and the car has not stopped before it.
        assert speed**2 - 2 * slowing[0] * (ahead - speed * wait) > 1


def _projectile_motion(prompt: str, value: float, unit: str) -> None:
    found = _given(
        "from a point # m above level ground with a speed of # m/s at #° above the horizontal, "
        "towards a tall vertical wall that stands # m away",
        prompt,
    )
    thrown = _given("is thrown from …with a speed of # m/s", prompt)
    if thrown is not None:
        # A hand throws a ball or a stone at 25 m/s at most.
        assert thrown[0] <= physics._FASTEST_THROW
    if found is None:
        assert "wall" not in prompt
        return
    start, speed, lean, away = found[0], found[1], math.radians(found[2]), found[3]
    # The ball is still in the air, above the height of its start, when it is at the wall,
    # and it hits the wall at most 20 m above the ground.
    hit = start + away * math.tan(lean) - _g * away**2 / (2 * (speed * math.cos(lean)) ** 2)
    assert start < hit <= physics._HIGHEST_HIT


def _incline_with_friction(prompt: str, value: float, unit: str) -> None:
    found = _given(
        "inclined at #° to the horizontal. The coefficient of kinetic friction between the block "
        "and the plane is #.",
        prompt,
    )
    assert found is not None
    # The block slides down by itself: tan θ is clearly more than μ.
    assert math.tan(math.radians(found[0])) > found[1] + 0.0999


def _energy_conservation(prompt: str, value: float, unit: str) -> None:
    if "slope" in prompt:
        assert "The slope joins the floor smoothly, so that no speed is lost there." in prompt
    if "roller-coaster" in prompt:
        assert "Treat the car as a particle." in prompt
    floor = _given(
        "slope, # m above a horizontal floor.…friction between the block and the floor is #.…"
        "after it has slid # m across the floor",
        prompt,
    )
    if floor is not None:  # the block has not stopped before the place that is asked about
        assert floor[1] * floor[2] < 0.9 * floor[0]
    strip = _given(
        "slope, # m above a horizontal floor.…a rough strip # m long, where the coefficient of "
        "kinetic friction is #,",
        prompt,
    )
    if strip is not None:  # the block reaches the spring behind the strip
        assert strip[2] * strip[1] < 0.9 * strip[0]
    spring = _given("and is compressed by # cm; the block is not attached to it", prompt)
    if spring is not None:  # the block leaves the spring before it stops
        assert "from its point of release" in prompt
        assert unit == "m" and value > 1.199 * spring[0] / 100


def _inelastic_collision(prompt: str, value: float, unit: str) -> None:
    same = _given(
        "moves at # m/s and runs into cart B, of mass # kg, which moves in the same direction "
        "at # m/s",
        prompt,
    )
    if same is not None:  # cart A catches up with cart B
        assert same[2] < same[0]
    rise = _given("The block rises # cm above its starting position", prompt)
    if rise is not None:
        assert rise[0] <= 30
    if "How high, in cm" in prompt:
        assert value <= 30
    if "table" in prompt:
        assert unit == "m" and value <= 2


def _circular_motion(prompt: str, value: float, unit: str) -> None:
    top = _given(
        "vertical circle of radius # m. At the highest point of the circle its speed is # m/s",
        prompt,
    )
    if top is not None:  # the string is taut: the tension is a fifth of the weight or more
        assert top[1] ** 2 > 1.199 * _g * top[0]
    hill = _given(
        "drives at # km/h over the top of a hill, where the road is an arc of a vertical circle "
        "of radius # m",
        prompt,
    )
    if hill is not None:  # the car stays on the road: it is pushed up with a tenth of its weight
        assert (hill[0] / 3.6) ** 2 < 0.901 * _g * hill[1]
    bank = _given(
        "banked at #° to the horizontal. The coefficient of static friction between the tyres "
        "and the road is #.",
        prompt,
    )
    if bank is not None:
        slope = math.tan(math.radians(bank[0]))
        if "smallest speed" in prompt:  # a car at rest would slide down
            assert slope > bank[1] + 0.0499
        else:  # there is a greatest speed
            assert bank[1] * slope < 1


def _oscillation_period(prompt: str, value: float, unit: str) -> None:
    found = _given("with an amplitude of # cm.…# cm from", prompt)
    if found is not None:  # a point inside the swing
        assert found[1] < found[0]


def _heating_and_melting(prompt: str, value: float, unit: str) -> None:
    assert not re.search(r"\ban? [0-9]", prompt)
    if "All the ice melts" in prompt:
        assert unit == "degC" and value >= 5
    dropped = _given("of mass # g at # °C is dropped into # g of water at # °C", prompt)
    if dropped is not None:  # the block is solid, and the water warms clearly and does not boil
        assert "No water turns into steam." in prompt
        assert dropped[1] <= 200 and dropped[3] + 3 <= value <= 90
    warmed = _given("of mass # g from # °C to # °C", prompt)
    if warmed is not None:  # no metal of the list melts on the way
        assert warmed[2] <= 200


def _solution_concentration(prompt: str, value: float, unit: str) -> None:
    if "by mass" in prompt:  # an acid or a base as it is sold, with its measured density
        return
    assert all(strength <= 1 for strength in _all("# mol/L", prompt))
    if unit == "mol/L":
        assert value <= 1


def _limiting_reagent(prompt: str, value: float, unit: str) -> None:
    strengths = _all("of concentration # mol/L", prompt)
    if strengths:  # two dilute solutions are mixed
        assert len(strengths) == 2 and all(0.05 <= strength <= 0.5 for strength in strengths)
    masses = _given("# g of … and # g of … are brought together", prompt)
    if masses is not None and "left over" in prompt:
        # The reactants are not in the ratio of the equation: a clear part of one is left.
        assert value > 0.1299 * min(masses)


def _titration(prompt: str, value: float, unit: str) -> None:
    assert "neutralis" not in prompt and "equivalence point" in prompt
    assert "H₃PO₄" not in prompt and "Ca(OH)₂" not in prompt
    # Every volume is one that a pipette or a burette measures.
    assert all(10 <= volume <= 50 for volume in _all("# mL", prompt))
    assert all(strength <= 0.25 for strength in _all("of concentration # mol/L", prompt))
    assert all(strength <= 0.1 for strength in _all("Ba(OH)₂ of concentration # mol/L", prompt))
    if unit == "mL":
        assert 10 <= value <= 50
    if unit == "mol/L":
        assert value <= (0.1 if "concentration of Ba(OH)₂, in mol/L" in prompt else 1)
    sample = _given("A sample of # g of impure sodium carbonate", prompt)
    if sample is not None:  # the sample weighs more than what the titration finds in it
        assert unit == "g" and value < sample[0]


def _reaction_heat(prompt: str, value: float, unit: str) -> None:
    burned = re.search(r" g of ([a-z0-9-]+), \S+, is burned under a vessel", prompt)
    if burned is not None:
        # As in the experiment: the water takes up a part of the heat, and does not boil.
        assert "take up for each mole" in prompt and "all the heat" not in prompt
        assert 0.5 <= value / HEATS_OF_COMBUSTION[burned.group(1)] <= 0.9
        cold, warm = _given("The water warms from # °C to # °C", prompt) or (0, 0)
        assert warm < 100 and warm - cold >= 5
    cup = _given("hydrochloric acid of concentration # mol/L is mixed in an insulated cup", prompt)
    if cup is not None:
        assert cup[0] <= 1 and 50 <= value <= 57.5
        assert "(HCl + NaOH → NaCl + H₂O)" in prompt
        assert "Assume that the volumes add and that the cup takes up no heat." in prompt
    if "enthalpies of formation" in prompt:
        assert "that of O₂ is zero" in prompt


def _gas_volume(prompt: str, value: float, unit: str) -> None:
    assert "SO₂" not in prompt
    if "What is the pressure of the gas" in prompt:
        assert unit == "kPa" and 50 <= value <= 300


def _electrolysis(prompt: str, value: float, unit: str) -> None:
    found = _given("is plated evenly with …: a current of # A flows for # min", prompt)
    if found is None:
        assert "plated" not in prompt
        return
    # A plating bath: a current below one ampere, and a layer of 1 to 50 μm.
    assert found[0] < 1 and unit == "um"
    assert chemistry._LAYER[0] <= value <= chemistry._LAYER[1]


def _weak_acid(prompt: str, value: float, unit: str) -> None:
    assert "K_" not in prompt and "Kₐ" not in prompt and ("Ka = " in prompt or "Kb = " in prompt)
    assert all(strength <= 1 for strength in _all("# mol/L", prompt) + _all("# mol of", prompt))
    if "sodium salt" in prompt:
        assert "in water to give 1.00 L of solution" in prompt


#: For each type, the check of what its questions must not describe.
IMPOSSIBLE: dict[str, Callable[[str, float, str], None]] = {
    "stopping_distance": _stopping_distance,
    "projectile_motion": _projectile_motion,
    "incline_with_friction": _incline_with_friction,
    "energy_conservation": _energy_conservation,
    "inelastic_collision": _inelastic_collision,
    "circular_motion": _circular_motion,
    "oscillation_period": _oscillation_period,
    "heating_and_melting": _heating_and_melting,
    "solution_concentration": _solution_concentration,
    "limiting_reagent": _limiting_reagent,
    "titration": _titration,
    "reaction_heat": _reaction_heat,
    "gas_volume": _gas_volume,
    "electrolysis": _electrolysis,
    "weak_acid": _weak_acid,
}


def _questions(subject: str, name: str, count: int, edition: str = "tests") -> list[Question]:
    """Draw questions as an edition does: none of a type has the text of an earlier one."""
    seen: set[str] = set()
    found = []
    for index in range(count):
        question = make_question(
            subject, name, index, edition=edition, avoid=seen, generator=UNITS_GENERATOR_VERSION
        )
        seen.add(question.prompt)
        found.append(question)
    return found


def _more_than_three_figures(prompt: str) -> list[str]:
    """Return the numbers of a question that are given with more than three significant figures.

    A decimal has exactly three; a whole number may be a count, and has at most three
    digits before its closing zeros.
    """
    found = []
    for number in _GIVEN.findall(prompt):
        if number in CONSTANTS:
            continue
        digits = number.replace(".", "").lstrip("0")
        if len(digits) != 3 if "." in number else len(number.rstrip("0")) > 3:
            found.append(number)
    return found


def _shows_three_figures(shown: str) -> bool:
    """Tell whether the number of a quantity on a page has three significant figures.

    A whole number of four or more digits has them before its closing zeros: 1260.
    """
    number = read_quantity(shown)[0]
    if number.figures == QUANTITY_FIGURES:
        return True
    spare = number.figures - QUANTITY_FIGURES
    return spare > 0 and number.last == 1 and number.value % 10**spare == 0


def _check_questions(questions: list[Question]) -> None:
    for question in questions:
        spec = question.spec()
        key = question.id
        assert (question.kind, question.answer_latex) == ("quantity", ""), key
        assert (question.variables, question.names, question.forbid) == ((), (), ()), key
        assert question.integrand is None and question.level in LEVELS, key
        # The answer was computed in two ways, and both are named.
        assert " against " in question.verified, key
        # The reference: a decimal of at most twelve digits, a space, a unit in plain signs.
        assert question.answer.isascii(), key
        wanted = read_reference(question.answer)
        number = question.answer.split(" ")[0]
        assert wanted.value > 0, key
        assert len(re.sub(r"e-?[0-9]+$", "", number).replace(".", "").strip("0")) <= 12, key
        assert wanted.unit in UNITS_OF[question.template], (key, wanted.unit)
        # The question is plain text, asks one thing, and names the unit that it asks for.
        prompt = question.prompt
        assert not re.search(r"[$\\^_{}]|  ", prompt) and prompt == prompt.strip(), key
        assert prompt.count("?") == 1 and prompt[-1] in "?.", key
        named = WORDS.get(wanted.unit, shown_unit(wanted.unit))
        assert f"in {named}" in prompt or f"how many {named}" in prompt, (key, named)
        for sentence in STATED.get(question.template, ()):
            assert sentence in prompt, (key, sentence)
        assert not _more_than_three_figures(prompt), (key, _more_than_three_figures(prompt))
        # No article stands before a number, and nothing is described that cannot be.
        assert not re.search(r"\b[Aa]n? [0-9]", prompt), key
        if question.template in IMPOSSIBLE:
            IMPOSSIBLE[question.template](prompt, float(wanted.value), wanted.unit)
        # The stored answer, the form of a page and the form of a model are all right.
        shown = shown_quantity(question.answer)
        for text in (
            question.answer,
            shown,
            f"${quantity_latex(question.answer)}$",
            rounded_quantity(wanted.value, wanted.unit),
        ):
            verdict = check_answer(f"ANSWER: {text}", spec)
            assert (verdict.outcome, verdict.reason) == (Outcome.CORRECT, "equal"), (key, text)
        assert _shows_three_figures(shown), (key, shown)
        # Wrong answers are wrong: two other values, and the value with a unit of another kind.
        wrong = wrong_answers(question)
        reasons = [check_answer(f"ANSWER: {text}", spec).reason for text in wrong]
        assert reasons == ["different", "different", "wrong_unit"], (key, wrong)
        # The number without its unit is no answer.
        bare = check_answer(f"ANSWER: {shown.split(' ')[0]}", spec)
        assert (bare.outcome, bare.reason) == (Outcome.INVALID, "no_unit"), key
        assert check_answer("ANSWER: UNKNOWN", spec).outcome is Outcome.DECLINED
        assert browser_check(spec) == {
            "kind": "quantity",
            "value": float(wanted.value),
            "unit": wanted.unit,
        }


def test_physics_and_chemistry_have_ten_types_each_with_names_of_their_own() -> None:
    assert subjects_of(UNITS_GENERATOR_VERSION) == ["physics", "chemistry"]
    for subject in ("physics", "chemistry"):
        assert sum(1 for key in UNIT_TEMPLATES if key[0] == subject) == 10
    names = {name for _, name in UNIT_TEMPLATES}
    assert names == set(UNITS_OF)
    assert not names & {name for _, name in [*TEMPLATES, *HARDER_TEMPLATES]}
    order = template_order(UNITS_GENERATOR_VERSION)
    assert [subject for subject, _ in order] == ["physics"] * 10 + ["chemistry"] * 10
    assert [name for _, name in order[:10]] == sorted(name for _, name in order[:10])


@pytest.mark.parametrize(("subject", "name"), ALL_TEMPLATES)
def test_every_type_gives_twenty_different_questions_at_each_level(subject: str, name: str) -> None:
    """Sixty questions of a type, as an edition draws them: each is checked in every way."""
    questions = _questions(subject, name, 60)
    assert len({question.prompt for question in questions}) == 60
    assert Counter(question.level for question in questions) == {1: 20, 2: 20, 3: 20}
    assert [question.level for question in questions[:6]] == [1, 2, 3, 1, 2, 3]
    assert len({question.answer for question in questions}) >= 55
    _LOOKED_FOR.clear()
    _check_questions(questions)
    # Every sentence that a check of the type looks for is one of its questions.
    assert all(_LOOKED_FOR.values()), [text for text, found in _LOOKED_FOR.items() if not found]
    # Every unit of the type is asked for.
    assert {read_reference(q.answer).unit for q in questions} == UNITS_OF[name]


def test_a_question_does_not_depend_on_the_run_but_on_the_edition_and_its_salt() -> None:
    def make(edition: str = "tests", salt: str = "") -> Question:
        return make_question(
            "physics", "projectile_motion", 4, edition=edition, salt=salt, generator="units-0.1"
        )

    assert make() == make()
    assert make().id == "tests/physics/projectile_motion/004"
    assert len({make().prompt, make("other").prompt, make(salt="beacon").prompt}) == 3
    assert Question.from_record(make().to_record()) == make()
    # The record has the fields of every other question: none is new.
    assert set(make().to_record()) == set(load_edition("demo").questions[0].to_record())


def test_an_edition_of_the_set_is_built_written_read_and_verified(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    edition = build_edition(
        "units-test", per_template=3, salt="t", generator=UNITS_GENERATOR_VERSION
    )
    assert (edition.name, edition.salt, edition.per_template) == ("units-test", "t", 3)
    assert edition.generator_version == UNITS_GENERATOR_VERSION == "units-0.1"
    assert {subject: len(found) for subject, found in edition.by_subject().items()} == {
        "physics": 30,
        "chemistry": 30,
    }
    assert Counter(question.template for question in edition.questions) == dict.fromkeys(
        UNITS_OF, 3
    )
    assert len({question.prompt for question in edition.questions}) == 60
    _check_questions(list(edition.questions))
    path = tmp_path / "units-test.jsonl"
    write_edition(edition, path)
    assert load_edition(str(path)) == edition
    assert main(["verify-edition", str(path)]) == 0
    assert "identical" in capsys.readouterr().out
    # The same name and salt give the same questions, and another salt gives others.
    again = build_edition("units-test", per_template=3, salt="t", generator="units-0.1")
    other = build_edition("units-test", per_template=3, salt="u", generator="units-0.1")
    assert again == edition
    assert other.sha256 != edition.sha256
    assert not {q.prompt for q in other.questions} & {q.prompt for q in edition.questions}
    # No wrong answer of a student is written for a question of this set.
    assert len(suggestions(edition)) == 0


def test_simulated_models_answer_with_a_unit_and_sometimes_without() -> None:
    edition = build_edition("units-sim", per_template=6, salt="s", generator="units-0.1")
    reasons: Counter[tuple[str, str]] = Counter()
    for profile in PROFILES.values():
        counts: Counter[tuple[str, str]] = Counter()
        for question in edition.questions:
            planned, reply = planned_reply(profile, question)
            verdict = check_answer(reply, question.spec())
            assert verdict.outcome.value == planned, (profile.name, question.id, reply)
            counts[question.subject, planned] += 1
            reasons[planned, verdict.reason] += 1
        assert counts == {
            (subject, outcome): count
            for subject, row in planned_counts(profile, edition).items()
            for outcome, count in row.items()
            if count
        }
    assert reasons["correct", "equal"] > 300
    for found in (
        ("incorrect", "different"),
        ("incorrect", "wrong_unit"),
        ("invalid", "no_unit"),
        ("invalid", "no_final_answer"),
        ("declined", "declined"),
    ):
        assert reasons[found] > 0, found


def test_the_checks_of_what_cannot_be_find_it() -> None:
    """The checks above are themselves checked on texts that they must refuse."""
    wall = (
        "A ball is thrown from a point 1.50 m above level ground with a speed of 12.0 m/s at "
        "45.0° above the horizontal, towards a tall vertical wall that stands # m away."
    )
    _projectile_motion(wall.replace("#", "10.0"), 5.0, "m")
    obstacle = (
        "A car travels along a straight, level road at 72.0 km/h. The driver sees an obstacle "
        "# m ahead and starts to brake 1.00 s later. Until then the car keeps its speed; then it "
        "slows down at a constant 8.00 m/s². With what speed, in m/s, does the car reach it?"
    )
    _stopping_distance(obstacle.replace("#", "40.0"), 9.0, "m/s")
    plane = (
        "a rough plane inclined at #° to the horizontal. The coefficient of kinetic friction "
        "between the block and the plane is 0.350."
    )
    _incline_with_friction(plane.replace("#", "25.0"), 1.0, "m/s^2")
    swing = "oscillates with an amplitude of 5.00 cm. What is its speed when it is # cm from it?"
    _oscillation_period(swing.replace("#", "4.50"), 1.0, "m/s")
    layer = (
        "An object with a surface of 40.0 cm² is plated evenly with copper: a current of # A "
        "flows for 30.0 min through a solution."
    )
    _electrolysis(layer.replace("#", "0.500"), 8.26, "um")
    for check, text in (
        (_projectile_motion, wall.replace("#", "20.0")),  # the ball lands after 17.5 m
        (_projectile_motion, wall.replace("12.0 m/s", "26.0 m/s").replace("#", "10.0")),
        # At 24 m/s and 70° the ball is 26 m up after 15 m.
        (
            _projectile_motion,
            wall.replace("12.0 m/s at 45.0°", "24.0 m/s at 70.0°").replace("#", "15.0"),
        ),
        (_electrolysis, layer.replace("#", "2.50")),  # no plating bath
        (_stopping_distance, obstacle.replace("#", "19.0")),  # the car is there before it brakes
        (_stopping_distance, obstacle.replace("#", "46.0")),  # the car stops after 45.0 m
        (_incline_with_friction, plane.replace("#", "20.0")),  # tan 20° = 0.364
        (_oscillation_period, swing.replace("#", "5.50")),
    ):
        with pytest.raises(AssertionError):
            check(text, 1.0, "m")


def test_the_generator_refuses_what_cannot_be() -> None:
    # Two reactants within 15% of the ratio of the equation leave no clear rest.
    for first in (86, 116, 40, 250):
        chemistry._clear(Fraction(first), Fraction(100))
    for first in (88, 100, 114):
        with pytest.raises(Retry):
            chemistry._clear(Fraction(first), Fraction(100))
    # A solution is at most 1.00 mol/L, and one of barium hydroxide 0.100 mol/L.
    acid, barium = substances.substance("H2SO4"), substances.substance("Ba(OH)2")
    chemistry._can_be_made(acid, Fraction(1))
    chemistry._can_be_made(barium, Fraction(1, 10))
    for one, strength in ((acid, Fraction(101, 100)), (barium, Fraction(11, 100))):
        with pytest.raises(Retry):
            chemistry._can_be_made(one, strength)
    equations = [row[0] for row in chemistry._ONE_TO_ONE + chemistry._NOT_ONE_TO_ONE]
    assert len(equations) == 11
    assert not any("H3PO4" in equation or "Ca(OH)2" in equation for equation in equations)
    # A block from a slope keeps a tenth of its energy or more across a rough floor.
    physics._still_moving(2, Fraction(1, 4), tools.value(Fraction(7)))
    with pytest.raises(Retry):
        physics._still_moving(2, Fraction(1, 4), tools.value(Fraction(36, 5)))
    assert (physics._HIGHEST_RISE, physics._LONGEST_SLIDE) == (30, 2)
    assert (physics._FASTEST_THROW, physics._HIGHEST_HIT, chemistry._LAYER) == (25, 20, (1, 50))
    # Every fuel has the heat of combustion of the textbooks, and none is given in a question.
    assert {name: heat for _, name, heat in chemistry._FUELS} == HEATS_OF_COMBUSTION
    assert (Fraction(1, 2), Fraction(9, 10)) == chemistry._TAKEN_UP


def test_an_acid_as_it_is_sold_has_its_measured_density() -> None:
    tables = {formula: table for formula, _, table in chemistry._STRONG}
    assert set(tables) == {"HCl", "H2SO4", "HNO3", "NH3", "NaOH", "H3PO4"}
    for table in tables.values():
        shares = [share for share, _ in table]
        assert shares == sorted(shares) and len(table) >= 3
        # At a place of the table the density is the measured one.
        for share, density in table:
            at_the_place = chemistry._density(table, Fraction(share, 10))
            assert at_the_place == tools.rounded(Fraction(density, 1000))
    # Concentrated acids and ammonia, as on the bottle.
    assert chemistry._density(tables["HCl"], Fraction(37)).text == "1.18"
    assert chemistry._density(tables["H2SO4"], Fraction(96)).text == "1.84"
    assert chemistry._density(tables["HNO3"], Fraction(68)).text == "1.40"
    assert chemistry._density(tables["NH3"], Fraction(28)).text == "0.898"
    assert chemistry._density(tables["H3PO4"], Fraction(85)).text == "1.69"
    # Between two places it lies on the line between them.
    assert chemistry._density(tables["H2SO4"], Fraction(85)).text == "1.77"
    with pytest.raises(ValueError, match="no density"):
        chemistry._density(tables["HCl"], Fraction(10))


# --------------------------------------------------------------------------
# The shared tools
# --------------------------------------------------------------------------


def test_a_given_value_has_three_significant_figures() -> None:
    assert tools.three(Fraction(985, 10)) == "98.5"
    assert tools.three(Fraction(76, 100)) == "0.760"
    assert tools.three(Fraction(40)) == "40.0"
    assert tools.three(Fraction(985)) == "985"
    assert tools.three(Fraction(1500)) == "1500"
    assert tools.three(Fraction(167, 100000)) == "0.00167"
    assert tools.three(Fraction(13, 100000)) == "1.30 × 10⁻⁴"
    assert tools.three(Fraction(-748, 10)) == "−74.8"
    for wrong in (Fraction(9855, 100), Fraction(1, 3), Fraction(0)):
        with pytest.raises(ValueError, match=r"significant figures|not zero"):
            tools.three(wrong)
    assert tools.value(Fraction(5, 2)) == tools.Value(Fraction(5, 2), "2.50")
    assert tools.value(3).sym == 3
    assert tools.scientific(180, -5) == tools.Value(Fraction(18, 10**6), "1.80 × 10⁻⁵")
    with pytest.raises(ValueError, match="three digits"):
        tools.scientific(18, -5)
    assert tools.rounded(Fraction(2, 3)).text == "0.667"
    assert tools.rounded(123456).exact == 123000
    assert (tools.subscripts("H2SO4"), tools.power_of_ten(-5)) == ("H₂SO₄", "10⁻⁵")
    assert tools.GRAVITY == "Take g = 9.81 m/s²." and Fraction(981, 100) == tools.G


def test_two_ways_must_agree_and_a_root_is_a_real_number() -> None:
    with mp.workdps(40):
        tools.agree(Fraction(1, 3), mp.mpf(1) / 3)
        with pytest.raises(VerificationError, match="differ"):
            tools.agree(Fraction(1, 3), mp.mpf("0.3333333333333333333"))
        # Near a guess the root of a straight line is found; between two ends, any root.
        assert abs(tools.root(lambda x: 3 * x - 12, 1) - 4) < mp.mpf(10) ** -30
        assert abs(tools.root(lambda x: x**2 - 2, 1, 2) - mp.sqrt(2)) < mp.mpf(10) ** -30
        assert tools.root(lambda x: x - 2, 2, 5) == 2
        assert tools.root(lambda x: x - 5, 2, 5) == 5
        # Between two ends the function must change its sign.
        with pytest.raises(VerificationError, match="one sign at both ends"):
            tools.root(lambda x: x**2 - 2, 3, 4)
        # A search that leaves the real numbers is no second way of computing.
        with pytest.raises(VerificationError, match="real number"):
            tools.root(lambda x: mp.log(1 / x) - 4, mp.mpf("0.0164"))


def test_formulas_are_read_and_their_molar_masses_added_up() -> None:
    acid = substances.substance("H2SO4")
    assert (acid.text, acid.atoms) == ("H₂SO₄", (("H", 2), ("S", 1), ("O", 4)))
    assert acid.molar == Fraction("98.12")
    assert acid.count("O") == 4 and acid.count("Na") == 0
    alum = substances.substance("Al2(SO4)3")
    assert (alum.text, alum.molar) == ("Al₂(SO₄)₃", Fraction("342.3"))
    hydrate = substances.substance("CuSO4*5H2O")
    assert (hydrate.text, hydrate.molar) == ("CuSO₄·5H₂O", Fraction("249.7"))
    assert dict(hydrate.atoms) == {"Cu": 1, "S": 1, "O": 9, "H": 10}
    stated = substances.molar_masses(acid, alum)
    assert stated == "Molar masses in g/mol: H 1.01, S 32.1, O 16.0, Al 27.0."
    for wrong in ("H2SO4)", "(H2", "h2o", "Xx2", "H2 O"):
        with pytest.raises(ValueError, match=r"cannot be read|no molar mass|not open"):
            substances.substance(wrong)
    # Every molar mass of an element has three significant figures.
    for element, mass in substances.ATOMS.items():
        assert len(mass.replace(".", "")) == 3, element
    assert set(substances.NAMES) <= set(substances.ATOMS)


def test_an_equation_must_be_balanced() -> None:
    thermite = substances.reaction("2 Al + Fe2O3 -> Al2O3 + 2 Fe")
    assert thermite.text == "2 Al + Fe₂O₃ → Al₂O₃ + 2 Fe"
    assert [one.formula for one in thermite.substances] == ["Al", "Fe2O3", "Al2O3", "Fe"]
    assert (thermite.number("Al"), thermite.number("Fe2O3")) == (2, 1)
    assert thermite.find("Al2O3").molar == Fraction("102.0")
    with pytest.raises(KeyError):
        thermite.number("H2O")
    for wrong in ("Al + Fe2O3 -> Al2O3 + Fe", "H2 + O2 -> H2O", "2 H2 + O2 -> 2 H2O2"):
        with pytest.raises(ValueError, match="not balanced"):
            substances.reaction(wrong)
