"""A number with a unit: how it is read, converted and compared with a reference."""

from __future__ import annotations

from fractions import Fraction

import pytest

from mostlyright.answers.check import (
    KINDS,
    AnswerSpec,
    Outcome,
    browser_check,
    check_answer,
    reference_value,
)
from mostlyright.answers.parse import MAX_ANSWER_CHARS, ParseError
from mostlyright.answers.quantity import (
    ALIASES,
    CELSIUS_OFFSET,
    LOOSE,
    NAMES,
    PREFIX_NAMES,
    PREFIXES,
    QUANTITY_FIGURES,
    QUANTITY_TOLERANCE,
    UNITS,
    compare_quantity,
    number_text,
    quantity_latex,
    quantity_text,
    read_quantities,
    read_quantity,
    read_reference,
    rounded_quantity,
    shown_quantity,
    shown_unit,
    unit_readings,
    units_table,
)

from .quantities import (
    ACCELERATION,
    COMMA_READINGS,
    COMMAS,
    FAR,
    JUDGED,
    NAMED,
    NO_POWERS,
    NUMBERS,
    ON_A_LIMIT,
    RIGHT,
    ROUNDINGS,
    SECOND_WAY,
    SQUARE_METRES,
    TEMPERATURES,
    TWO_READINGS,
    USUAL,
    WARM,
    WRITTEN,
)


@pytest.mark.parametrize("text", RIGHT)
def test_a_right_quantity_is_read_in_many_ways_of_writing(text: str) -> None:
    verdict = check_answer(f"ANSWER: {text}", ACCELERATION)
    assert (verdict.outcome.value, verdict.reason) == ("correct", "equal"), verdict.detail


@pytest.mark.parametrize(("spec", "text", "outcome", "reason"), JUDGED)
def test_the_outcome_and_the_reason_of_an_answer(
    spec: AnswerSpec, text: str, outcome: str, reason: str
) -> None:
    verdict = check_answer(f"ANSWER: {text}", spec)
    assert (verdict.outcome.value, verdict.reason) == (outcome, reason), verdict.detail


def test_the_outcomes_of_a_reply_without_a_final_answer_stay_as_they_are() -> None:
    assert check_answer("ANSWER:", ACCELERATION).reason == "no_final_answer"
    assert check_answer("It is 45.2 m/s^2.", ACCELERATION).reason == "no_final_answer"
    cut = check_answer("So a = 45.2 m", ACCELERATION, stop_reason="max_tokens")
    assert (cut.outcome, cut.reason) == (Outcome.INVALID, "truncated")
    refused = check_answer("", ACCELERATION, stop_reason="content_filter")
    assert (refused.outcome, refused.reason) == (Outcome.DECLINED, "provider_refusal")
    long = check_answer("ANSWER: 45.2 m/s^2 " + "(so) " * 100, ACCELERATION)
    assert (long.outcome, long.reason) == (Outcome.INVALID, "too_long")
    assert len("45.2 m/s^2 " + "(so) " * 100) > MAX_ANSWER_CHARS
    boxed = check_answer("So the result is $\\boxed{45.2\\ \\text{m/s}^2}$.", ACCELERATION)
    assert (boxed.outcome, boxed.notes) == (Outcome.CORRECT, ("boxed",))
    later = check_answer("ANSWER: 30 m/s^2\nOn reflection:\nANSWER: 45.2 m/s^2", ACCELERATION)
    assert later.outcome is Outcome.CORRECT
    below = check_answer("**Answer:**\n45.2 m/s²", ACCELERATION)
    assert below.outcome is Outcome.CORRECT


def test_the_kind_is_known_and_its_reference_is_a_value_with_a_unit() -> None:
    assert "quantity" in KINDS
    assert reference_value(ACCELERATION) == Fraction(452356181347, 10**10)
    assert browser_check(ACCELERATION) == {
        "kind": "quantity",
        "value": 45.2356181347,
        "unit": "m/s^2",
    }
    assert browser_check(AnswerSpec("quantity", "45.2")) is None
    assert browser_check(AnswerSpec("quantity", "45.2 foo")) is None
    for text in ("45.2", "45.2 foo", "m/s", "4 5 m", ""):
        with pytest.raises(ParseError):
            read_reference(text)


# --------------------------------------------------------------------------
# The tolerance and the figures
# --------------------------------------------------------------------------


def test_the_tolerance_is_one_percent_of_the_reference_on_both_sides() -> None:
    assert Fraction(1, 100) == QUANTITY_TOLERANCE
    assert QUANTITY_FIGURES == 3
    exact = AnswerSpec("quantity", "200 m")
    for text, outcome in (
        ("202 m", "correct"),
        ("198 m", "correct"),
        ("202.0 m", "correct"),
        ("198.0 m", "correct"),
        ("202.001 m", "incorrect"),
        ("197.999 m", "incorrect"),
        ("0.202 km", "correct"),
        ("0.202001 km", "incorrect"),
        ("19800 cm", "correct"),
        ("19799.9 cm", "incorrect"),
    ):
        assert check_answer(f"ANSWER: {text}", exact).outcome.value == outcome, text
    # The share is taken of the reference, also when it is negative.
    below = AnswerSpec("quantity", "-200 J")
    assert check_answer("ANSWER: -202 J", below).outcome is Outcome.CORRECT
    assert check_answer("ANSWER: -198 J", below).outcome is Outcome.CORRECT
    assert check_answer("ANSWER: -202.1 J", below).outcome is Outcome.INCORRECT
    assert check_answer("ANSWER: 200 J", below).outcome is Outcome.INCORRECT


def test_too_few_figures_means_fewer_than_three_and_right_to_the_last_place() -> None:
    # A unit of the last place that the number shows: 0.1 for 4.6, 1 for 46, 10 for 5e1.
    for text, figures, last in (
        ("4.6 m", 2, "1/10"),
        ("46 m", 2, "1"),
        ("5e1 m", 1, "10"),
        ("0.05 m", 1, "1/100"),
        ("4.60 m", 3, "1/100"),
        ("460 m", 3, "1"),
        ("0.0460 m", 3, "1/10000"),
        ("4.6e2 m", 2, "10"),
        ("10^3 m", 1, "1000"),
        ("12,500 m", 5, "1"),
        ("007 m", 1, "1"),
        ("0 m", 1, "1"),
        ("0.0 m", 1, "1/10"),
    ):
        number, unit, _ = read_quantity(text)
        assert (number.figures, number.last, unit) == (figures, Fraction(last), "m"), text
    # With three figures or more a value beyond 1% is wrong, however close.
    assert compare_quantity("4.60 m", "4.52 m") == ("different", ())
    assert compare_quantity("4.6 m", "4.52 m") == ("too_few_figures", ())
    # Within 1% the answer is right, with any number of figures.
    assert compare_quantity("4.5 m", "4.52 m") == ("equal", ())
    assert compare_quantity("5 m", "5.04 m") == ("equal", ())


@pytest.mark.parametrize(("reference", "text", "relation"), ON_A_LIMIT)
def test_an_answer_exactly_on_a_limit_is_right_at_one_percent_and_wrong_at_one_last_place(
    reference: str, text: str, relation: str
) -> None:
    assert compare_quantity(text, reference)[0] == relation


@pytest.mark.parametrize(("reference", "text", "relation"), ROUNDINGS)
def test_a_number_whose_last_place_is_larger_than_the_reference_must_be_its_rounding(
    reference: str, text: str, relation: str
) -> None:
    assert compare_quantity(text, reference)[0] == relation


# --------------------------------------------------------------------------
# Numbers
# --------------------------------------------------------------------------


@pytest.mark.parametrize(("text", "value"), NUMBERS)
def test_the_ways_of_writing_a_number(text: str, value: str) -> None:
    number, unit, readings = read_quantity(text)
    assert number.value == Fraction(value)
    assert unit in ("m", "cm")
    assert readings[0].dimension == (1, 0, 0, 0, 0, 0)


@pytest.mark.parametrize(("reference", "text", "outcome", "reason", "decimal"), COMMAS)
def test_a_comma_stands_between_groups_of_three_digits_or_is_a_decimal_comma(
    reference: str, text: str, outcome: str, reason: str, decimal: bool
) -> None:
    verdict = check_answer(f"ANSWER: {text}", AnswerSpec("quantity", reference))
    assert (verdict.outcome.value, verdict.reason) == (outcome, reason)
    assert verdict.notes == (("the comma read as a decimal comma",) if decimal else ())


@pytest.mark.parametrize(("text", "values"), COMMA_READINGS)
def test_a_number_with_one_comma_before_three_digits_has_two_readings(
    text: str, values: list[str]
) -> None:
    found = read_quantities(text)
    assert [number.value for number, _, _ in found] == [Fraction(value) for value in values]
    assert [unit for _, unit, _ in found] == ["m"] * len(values)
    # The usual reading comes first, and `read_quantity` gives the first.
    assert [number.comma for number, _, _ in found] in ([False], [True], [False, True])
    assert read_quantity(text) == found[0]
    assert ("," in text and "." not in text and text.count(",") == 1) == found[-1][0].comma


def test_the_figures_of_a_decimal_comma_are_those_of_the_same_digits_with_a_point() -> None:
    for comma, point in (
        ("0,500 m", "0.500 m"),
        ("3,18 m", "3.18 m"),
        ("0,05 m", "0.05 m"),
        ("1 234,50 m", "1234.50 m"),
        ("1,2e3 m", "1.2e3 m"),
        ("1,234 m", "1.234 m"),
    ):
        with_comma, with_point = read_quantities(comma)[-1][0], read_quantity(point)[0]
        assert with_comma.comma and not with_point.comma
        assert (with_comma.value, with_comma.figures, with_comma.last) == (
            with_point.value,
            with_point.figures,
            with_point.last,
        )
    # With groups of three digits, 1,234 shows four figures down to the ones.
    grouped = read_quantity("1,234 m")[0]
    assert (grouped.value, grouped.figures, grouped.last, grouped.comma) == (1234, 4, 1, False)
    # The reference of a question never has a comma.
    for wrong in ("3,18 m", "1,234 m", "12,500.5 m"):
        with pytest.raises(ParseError):
            read_reference(wrong)


def test_numbers_beyond_the_size_limits_are_refused() -> None:
    assert check_answer(f"ANSWER: {'1' * 61} m", FAR).reason == "too_long"
    assert check_answer("ANSWER: 1e401 m", FAR).reason == "too_long"
    assert check_answer("ANSWER: 1e-401 m", FAR).reason == "too_long"
    assert check_answer(f"ANSWER: {'1' * 60} m", FAR).reason == "different"
    assert check_answer("ANSWER: 1e400 m", FAR).reason == "different"
    assert check_answer("ANSWER: 1 m^10", FAR).reason == "unreadable"
    assert check_answer("ANSWER: 1 m/" + "(" * 25 + "s" + ")" * 25, FAR).reason == "unreadable"
    assert check_answer("ANSWER: 1 m/" + "(" * 15 + "s" + ")" * 15, FAR).reason == "wrong_unit"


# --------------------------------------------------------------------------
# Units
# --------------------------------------------------------------------------

LENGTH, MASS_, TIME_, CURRENT, TEMPERATURE, AMOUNT = (
    (1, 0, 0, 0, 0, 0),
    (0, 1, 0, 0, 0, 0),
    (0, 0, 1, 0, 0, 0),
    (0, 0, 0, 1, 0, 0),
    (0, 0, 0, 0, 1, 0),
    (0, 0, 0, 0, 0, 1),
)
#: Every unit of the table: its size in the SI unit of its kind of quantity, worked out by
#: hand, and the powers of metre, kilogram, second, ampere, kelvin and mole in that unit.
BY_HAND = {
    "m": ("1", LENGTH),
    "g": ("0.001", MASS_),
    "t": ("1000", MASS_),
    "s": ("1", TIME_),
    "min": ("60", TIME_),
    "h": ("3600", TIME_),
    "d": ("86400", TIME_),
    "yr": ("31557600", TIME_),
    "N": ("1", (1, 1, -2, 0, 0, 0)),
    "J": ("1", (2, 1, -2, 0, 0, 0)),
    "eV": ("1.602176634e-19", (2, 1, -2, 0, 0, 0)),
    "cal": ("4.184", (2, 1, -2, 0, 0, 0)),
    "Wh": ("3600", (2, 1, -2, 0, 0, 0)),
    "W": ("1", (2, 1, -3, 0, 0, 0)),
    "Pa": ("1", (-1, 1, -2, 0, 0, 0)),
    "bar": ("100000", (-1, 1, -2, 0, 0, 0)),
    "atm": ("101325", (-1, 1, -2, 0, 0, 0)),
    "Torr": ("101325/760", (-1, 1, -2, 0, 0, 0)),
    "mmHg": ("133.322387415", (-1, 1, -2, 0, 0, 0)),
    "L": ("0.001", (3, 0, 0, 0, 0, 0)),
    "cc": ("0.000001", (3, 0, 0, 0, 0, 0)),
    "mol": ("1", AMOUNT),
    "M": ("1000", (-3, 0, 0, 0, 0, 1)),
    "A": ("1", CURRENT),
    "V": ("1", (2, 1, -3, -1, 0, 0)),
    "Ω": ("1", (2, 1, -3, -2, 0, 0)),
    "C": ("1", (0, 0, 1, 1, 0, 0)),
    "F": ("1", (-2, -1, 4, 2, 0, 0)),
    "T": ("1", (0, 1, -2, -1, 0, 0)),
    "H": ("1", (2, 1, -2, -2, 0, 0)),
    "Wb": ("1", (2, 1, -2, -1, 0, 0)),
    "Hz": ("1", (0, 0, -1, 0, 0, 0)),
    "K": ("1", TEMPERATURE),
    "°C": ("1", TEMPERATURE),
    "rad": ("1", (0, 0, 0, 0, 0, 0)),
}


def _only(text: str) -> tuple[Fraction, tuple[int, ...]]:
    """Return the size and the dimension of a unit in its first reading."""
    reading = unit_readings(text)[0]
    return reading.factor, reading.dimension


def _typed(text: str) -> tuple[Fraction, tuple[int, ...]]:
    """Return the same for a unit as it is typed after a number, in any way of writing."""
    reading = read_quantity(f"1 {text}")[2][0]
    return reading.factor, reading.dimension


def test_every_unit_of_the_table_has_the_size_worked_out_by_hand() -> None:
    assert set(UNITS) == set(BY_HAND)
    for symbol, (size, dimension) in BY_HAND.items():
        assert _only(symbol) == (Fraction(size), dimension), symbol
        assert (UNITS[symbol].factor, UNITS[symbol].dimension) == (Fraction(size), dimension)
    assert [symbol for symbol, unit in UNITS.items() if unit.level] == ["°C"]
    assert Fraction("273.15") == CELSIUS_OFFSET


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("N", "kg m/s^2"),
        ("J", "N m"),
        ("J", "kg m^2/s^2"),
        ("W", "J/s"),
        ("Pa", "N/m^2"),
        ("V", "W/A"),
        ("V", "J/C"),
        ("Ω", "V/A"),
        ("C", "A s"),
        ("F", "C/V"),
        ("T", "Wb/m^2"),
        ("T", "N/(A m)"),
        ("H", "Wb/A"),
        ("Wb", "V s"),
        ("Hz", "1/s"),
        ("Hz", "s^-1"),
        ("L", "dm^3"),
        ("mL", "cm^3"),
        ("mL", "cc"),
        ("1000 L", "m^3"),
        ("M", "mol/L"),
        ("M", "mol/dm^3"),
        ("mM", "mol/m^3"),
        ("kWh", "3600 kJ"),
        ("Wh", "W h"),
        ("kcal", "4184 J"),
        ("cal", "4.184 J"),
        ("atm", "101.325 kPa"),
        ("atm", "1.01325 bar"),
        ("atm", "760 Torr"),
        ("760 mmHg", "101325.0144354 Pa"),
        ("bar", "100 kPa"),
        ("mbar", "hPa"),
        ("eV", "1.602176634e-19 J"),
        ("MeV", "1.602176634e-13 J"),
        ("t", "1000 kg"),
        ("kg", "1000 g"),
        ("d", "24 h"),
        ("h", "60 min"),
        ("min", "60 s"),
        ("yr", "365.25 d"),
        ("km/h", "0.277777777777777777777777777778 m/s"),
        ("g/cm^3", "1000 kg/m^3"),
        ("g/mL", "kg/L"),
        ("N/cm^2", "10 kPa"),
        ("kJ/mol", "1000 J/mol"),
        ("J/(mol K)", "kg m^2 s^-2 mol^-1 K^-1"),
        ("L atm", "101.325 J"),
        ("A h", "3600 C"),
        ("mA h", "3.6 C"),
        ("Ω m", "V m/A"),
        ("μF", "0.000001 C/V"),
    ],
)
def test_units_convert_into_each_other(one: str, other: str) -> None:
    def size(text: str) -> tuple[Fraction, tuple[int, ...]]:
        head, _, rest = text.partition(" ")
        counted = bool(rest) and head[0].isdigit() and "/" not in head
        factor, dimension = _only(rest if counted else text)
        return (Fraction(head) if counted else 1) * factor, dimension

    first, second = size(one), size(other)
    assert first[1] == second[1]
    assert abs(first[0] - second[0]) <= abs(second[0]) / 10**12, (first[0], second[0])


def test_the_prefixes_are_powers_of_ten_and_only_the_usual_ones_are_read() -> None:
    assert PREFIXES == {
        "p": -12,
        "n": -9,
        "μ": -6,
        "m": -3,
        "c": -2,
        "d": -1,
        "h": 2,
        "k": 3,
        "M": 6,
        "G": 9,
    }
    for text, power in (
        ("pm", -12),
        ("nm", -9),
        ("μm", -6),
        ("µm", -6),
        ("um", -6),
        ("mm", -3),
        ("cm", -2),
        ("dm", -1),
        ("km", 3),
        ("Mm", 6),
        ("Gm", 9),
    ):
        assert read_quantity(f"1 {text}")[2][0].factor == Fraction(10) ** power, text
    assert _only("hPa") == (Fraction(100), (-1, 1, -2, 0, 0, 0))
    assert _only("hL") == (Fraction(1, 10), (3, 0, 0, 0, 0, 0))
    assert _only("kg") == (Fraction(1), MASS_)
    assert _only("mg") == (Fraction(1, 10**6), MASS_)
    assert _only("μg") == (Fraction(1, 10**9), MASS_)
    assert _only("Gg") == (Fraction(10**6), MASS_)
    assert _only("kt") == (Fraction(10**6), MASS_)
    for symbol, unit in UNITS.items():
        assert set(unit.prefixes) <= set(PREFIXES), symbol
        for letter in unit.prefixes:
            factor, dimension = _only(f"{letter}{symbol}")
            assert factor == unit.factor * Fraction(10) ** PREFIXES[letter], (letter, symbol)
            assert dimension == unit.dimension
    # A prefix that a unit does not take makes no unit: the kilosecond, the megalitre.
    for text in ("ks", "ML", "kmin", "mh", "kK", "cg", "dg", "matm", "k°C", "Mmol"):
        try:
            readings = unit_readings(text)
        except ParseError:
            continue
        symbol = text[1:]
        assert all(reading.dimension != UNITS[symbol].dimension for reading in readings), text


def test_the_names_of_the_units_are_read_singular_and_plural_with_prefixes_written_out() -> None:
    for name, symbol in NAMES.items():
        assert _only(name) == (UNITS[symbol].factor, UNITS[symbol].dimension), name
    for text, same in NAMED:
        assert _only(text) == _only(same), text
    assert set(PREFIX_NAMES.values()) == set(PREFIXES)
    # A prefix written out goes only with the units that take its letter.
    for text in ("kiloseconds", "megalitres", "centigrams", "kilominutes"):
        with pytest.raises(ParseError):
            unit_readings(text)


def test_other_ways_of_writing_a_symbol() -> None:
    for alias, symbol in ALIASES.items():
        assert symbol in UNITS
        assert _only(alias) == _only(symbol), alias
    # Three words for kilometres an hour that are no products of symbols.
    assert set(LOOSE) == {"kph", "kmh", "kmph"}
    for word in LOOSE:
        assert _only("km/h") in [(found.factor, found.dimension) for found in unit_readings(word)]
    for text, same in WRITTEN:
        assert _typed(text) == _only(same), text


def test_a_power_may_be_written_in_many_ways() -> None:
    for text in SQUARE_METRES:
        assert _typed(text) == (Fraction(1), (2, 0, 0, 0, 0, 0)), text
    # A number after a space is no power, and a power is at most nine.
    for text in NO_POWERS:
        with pytest.raises(ParseError):
            read_quantity(f"1 {text}")


# --------------------------------------------------------------------------
# A way of writing with two readings
# --------------------------------------------------------------------------


@pytest.mark.parametrize(("spec", "text", "relation", "notes"), TWO_READINGS)
def test_a_unit_with_two_readings_is_right_if_one_of_them_is(
    spec: AnswerSpec, text: str, relation: str, notes: tuple[str, ...]
) -> None:
    if relation == "unreadable":
        with pytest.raises(ParseError):
            compare_quantity(text, spec.reference)
        return
    assert compare_quantity(text, spec.reference) == (relation, notes)


def test_the_note_of_a_second_reading_reaches_the_verdict() -> None:
    verdict = check_answer("ANSWER: 45.2 ms^-2", ACCELERATION)
    assert (verdict.outcome, verdict.notes) == (Outcome.CORRECT, SECOND_WAY)
    assert check_answer("ANSWER: 45.2 m/s^2", ACCELERATION).notes == ()


# --------------------------------------------------------------------------
# Temperatures
# --------------------------------------------------------------------------


@pytest.mark.parametrize(("spec", "text", "outcome", "reason"), TEMPERATURES)
def test_temperatures(spec: AnswerSpec, text: str, outcome: str, reason: str) -> None:
    verdict = check_answer(f"ANSWER: {text}", spec)
    assert (verdict.outcome.value, verdict.reason) == (outcome, reason), verdict.detail


def test_a_bare_degree_celsius_is_a_level_and_any_other_use_of_it_is_a_kelvin() -> None:
    assert [(r.factor, r.dimension, r.level) for r in unit_readings("°C")] == [
        (1, TEMPERATURE, True)
    ]
    for text in ("K", "°C^2", "1/°C", "J/°C", "°C*m", "(°C)^2", "m*°C", "°C/s", "(°C/s)"):
        assert not any(reading.level for reading in unit_readings(text)), text
    for text in ("(°C)", "((°C))"):
        assert [reading.level for reading in unit_readings(text)] == [True], text
    assert unit_readings("J/°C") == unit_readings("J/K")
    assert read_reference("25.34 degC").absolute == Fraction("298.49")
    assert read_reference("25.34 K").absolute == Fraction("25.34")
    assert check_answer("ANSWER: 25.3 C", WARM).notes == ("C read as °C",)
    # Below zero the 1% is taken of the number without its sign.
    cold = AnswerSpec("quantity", "-40 degC")
    assert check_answer("ANSWER: -40.3 °C", cold).outcome is Outcome.CORRECT
    assert check_answer("ANSWER: −39.6 °C", cold).outcome is Outcome.CORRECT
    assert check_answer("ANSWER: -40.5 °C", cold).outcome is Outcome.INCORRECT
    assert check_answer("ANSWER: 233.15 K", cold).outcome is Outcome.CORRECT
    assert check_answer("ANSWER: 40.0 °C", cold).outcome is Outcome.INCORRECT


# --------------------------------------------------------------------------
# Other quantities, as the questions ask for them
# --------------------------------------------------------------------------


@pytest.mark.parametrize(("spec", "text"), USUAL)
def test_the_quantities_of_the_questions_in_their_usual_units(spec: AnswerSpec, text: str) -> None:
    verdict = check_answer(f"ANSWER: {text}", spec)
    assert (verdict.outcome.value, verdict.reason) == ("correct", "equal"), verdict.detail


# --------------------------------------------------------------------------
# Writing a quantity
# --------------------------------------------------------------------------


def test_a_reference_holds_twelve_significant_digits_in_a_plain_unit() -> None:
    assert quantity_text(Fraction(1, 3), "kJ/mol") == "0.333333333333 kJ/mol"
    assert quantity_text(Fraction(2, 3), "m") == "0.666666666667 m"
    assert quantity_text(Fraction(452, 10), "m/s^2") == "45.2 m/s^2"
    assert quantity_text("45.20000", "m/s^2") == "45.2 m/s^2"
    assert quantity_text(Fraction(12500), "J") == "12500 J"
    assert number_text(Fraction(123456789012345, 1000)) == "123456789012"
    assert number_text(Fraction(10) ** 11) == "100000000000"
    assert number_text(Fraction(10) ** 12) == "1e12"
    assert number_text(Fraction(1234567, 10) * 10**12) == "1.234567e17"
    assert number_text(Fraction(1, 10**7)) == "0.0000001"
    assert number_text(Fraction(1, 10**8)) == "1e-8"
    assert number_text(Fraction(-3, 10**9)) == "-3e-9"
    assert number_text(Fraction(1602176634, 10**28)) == "1.602176634e-19"
    assert number_text(Fraction(0)) == "0"
    assert number_text(Fraction(-5, 2)) == "-2.5"
    # Whatever the writer gives, the reader takes back as the same value to twelve digits.
    for value in (Fraction(1, 3), Fraction(2, 3) * 10**15, Fraction(-7, 3) / 10**12):
        read = read_reference(quantity_text(value, "J")).value
        assert abs(read - value) <= abs(value) / 10**11


@pytest.mark.parametrize(
    ("reference", "shown", "latex"),
    [
        ("45.2356181347 m/s^2", "45.2 m/s²", "45.2\\,\\mathrm{m/s^{2}}"),
        ("12500 J", "1.25 × 10⁴ J", "1.25 \\times 10^{4}\\,\\mathrm{J}"),
        ("1250 J", "1250 J", "1250\\,\\mathrm{J}"),
        ("9999 J", "1.00 × 10⁴ J", "1.00 \\times 10^{4}\\,\\mathrm{J}"),
        ("9994 J", "9990 J", "9990\\,\\mathrm{J}"),
        ("0.000125 mol/L", "1.25 × 10⁻⁴ mol/L", "1.25 \\times 10^{-4}\\,\\mathrm{mol/L}"),
        ("0.00125 mol/L", "0.00125 mol/L", "0.00125\\,\\mathrm{mol/L}"),
        ("8.314 J/(mol*K)", "8.31 J/(mol·K)", "8.31\\,\\mathrm{J/(mol\\cdot K)}"),
        ("25 degC", "25.0 °C", "25.0\\,\\mathrm{^{\\circ}C}"),
        ("-12.34 degC", "−12.3 °C", "-12.3\\,\\mathrm{^{\\circ}C}"),
        ("4.7 kohm", "4.70 kΩ", "4.70\\,\\mathrm{k\\Omega }"),
        ("4700 ohm", "4700 Ω", "4700\\,\\mathrm{\\Omega }"),
        ("2.2 uF", "2.20 μF", "2.20\\,\\mathrm{\\mu F}"),
        ("39.4588807831 um", "39.5 μm", "39.5\\,\\mathrm{\\mu m}"),
        ("0.0316276034073 min^-1", "0.0316 min⁻¹", "0.0316\\,\\mathrm{min^{-1}}"),
        ("3.2 kg*m/s", "3.20 kg·m/s", "3.20\\,\\mathrm{kg\\cdot m/s}"),
        ("0.5 m", "0.500 m", "0.500\\,\\mathrm{m}"),
        ("5 m", "5.00 m", "5.00\\,\\mathrm{m}"),
        ("0.9996 m", "1.00 m", "1.00\\,\\mathrm{m}"),
        ("99.96 m", "100 m", "100\\,\\mathrm{m}"),
        ("1.602176634e-19 J", "1.60 × 10⁻¹⁹ J", "1.60 \\times 10^{-19}\\,\\mathrm{J}"),
        ("1005 kg/m^3", "1010 kg/m³", "1010\\,\\mathrm{kg/m^{3}}"),
        ("22.4 L", "22.4 L", "22.4\\,\\mathrm{L}"),
    ],
)
def test_a_page_shows_three_significant_figures_and_the_usual_signs(
    reference: str, shown: str, latex: str
) -> None:
    assert shown_quantity(reference) == shown
    assert quantity_latex(reference) == latex
    spec = AnswerSpec("quantity", reference)
    # Both forms are read back as the reference, unless rounding moved it by more than 1%.
    for text in (shown, f"${latex}$", reference):
        verdict = check_answer(f"ANSWER: {text}", spec)
        assert verdict.outcome is Outcome.CORRECT, (text, verdict.detail)


def test_the_usual_signs_of_a_unit() -> None:
    assert shown_unit("m/s^2") == "m/s²"
    assert shown_unit("J/(mol*K)") == "J/(mol·K)"
    assert shown_unit("kg*m^2/s^2") == "kg·m²/s²"
    assert shown_unit("min^-1") == "min⁻¹"
    assert shown_unit("degC") == "°C"
    assert shown_unit("J/(g*degC)") == "J/(g·°C)"
    assert shown_unit("ohm") == "Ω"
    assert shown_unit("kohm") == "kΩ"
    assert shown_unit("uF") == "μF"
    assert shown_unit("um") == "μm"
    assert shown_unit("umol/L") == "μmol/L"
    # A u that is no prefix stays: no unit of the table begins with one.
    assert shown_unit("mol") == "mol"
    assert shown_unit("m") == "m"
    assert shown_quantity("no reference") == "no reference"
    assert shown_quantity("4.20*10^-3 kg") == "4.20*10^-3 kg"


def test_an_answer_in_plain_text_with_three_significant_figures() -> None:
    assert rounded_quantity(Fraction(452356181347, 10**10), "m/s^2") == "45.2 m/s^2"
    assert rounded_quantity(Fraction(42, 10000), "kg") == "0.00420 kg"
    assert rounded_quantity(Fraction(42, 100000), "kg") == "4.20*10^-4 kg"
    assert rounded_quantity(Fraction(12345), "J") == "1.23*10^4 J"
    assert rounded_quantity(Fraction(1234), "J") == "1230 J"
    assert rounded_quantity(Fraction(-5, 2), "degC") == "-2.50 degC"
    for value in (Fraction(42, 100000), Fraction(12345), Fraction(1, 3), Fraction(-5, 2)):
        text = rounded_quantity(value, "J")
        assert compare_quantity(text, quantity_text(value, "J")) == ("equal", ())
        assert read_quantity(text)[0].figures == 3


def test_the_table_for_the_page_script_is_plain_data() -> None:
    table = units_table()
    assert set(table) == {
        "units",
        "prefixes",
        "prefix_names",
        "aliases",
        "plurals",
        "loose",
        "tolerance",
        "figures",
        "offset",
    }
    assert (table["tolerance"], table["figures"], table["offset"]) == (0.01, 3, 273.15)
    assert set(table["units"]) == set(UNITS)
    assert table["units"]["Torr"]["factor"] == 101325 / 760
    assert table["units"]["°C"]["level"] is True
    assert table["loose"]["kph"] == [10 / 36, [1, 0, -1, 0, 0, 0]]
