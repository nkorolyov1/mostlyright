"""Chemistry of a first year: amounts, solutions, reactions, gases, heat, rates, acids.

Every answer is a number with a unit.  Every question gives its values with three
significant figures and states the constants that its answer depends on: the molar
masses of the elements, the gas constant, the Faraday constant.
"""

from __future__ import annotations

from fractions import Fraction
from itertools import pairwise
from typing import Any

import sympy as sp
from mpmath import mp

from ...prng import Rng
from ..base import Draft, Retry, unit_template
from .substances import ATOMS, NAMES, Reaction, Substance, molar_masses, reaction, substance
from .tools import Value, agree, mpf, pick, quantity, root, rounded, scientific

SUBJECT = "chemistry"

_GAS_CONSTANT = Fraction(8314, 1000)
_ZERO_CELSIUS = Fraction(27315, 100)
_GAS = "Treat the gas as ideal. R = 8.314 J/(mol·K), and 0 °C = 273.15 K."
_FARADAY = 96485
_WATER_HEAT = Fraction(418, 100)


def _mass(rng: Rng) -> Value:
    """Draw a mass in grams from 1.00 to 99.0."""
    return pick(rng, 100, 990, 1) if rng.chance(1, 2) else pick(rng, 100, 990, 2)


def _atom(element: str) -> Fraction:
    return Fraction(ATOMS[element])


def _titrant(rng: Rng) -> Value:
    """Draw the concentration of a solution for a titration, from 0.0500 to 0.250 mol/L."""
    return pick(rng, 500, 995, 4, 5) if rng.chance(1, 2) else pick(rng, 100, 250, 3)


def _share(rng: Rng, low: int, high: int) -> Fraction:
    """Draw a share in hundredths, which a question does not show."""
    return Fraction(rng.randint(low, high), 100)


# --------------------------------------------------------------------------
# Amounts of substance
# --------------------------------------------------------------------------

_COMPOUNDS = tuple(
    substance(formula)
    for formula in (
        "Fe2O3",
        "CuSO4",
        "NH4NO3",
        "CaCO3",
        "Na2CO3",
        "Al2O3",
        "C6H12O6",
        "H2SO4",
        "KMnO4",
        "Ca(OH)2",
        "Al2(SO4)3",
        "Mg(NO3)2",
        "K2Cr2O7",
        "NaHCO3",
        "(NH4)2SO4",
        "Ca3(PO4)2",
        "C2H5OH",
        "SiO2",
        "ZnCl2",
        "AgNO3",
        "BaSO4",
        "PbI2",
        "Fe3O4",
        "CH3COOH",
        "KClO3",
        "Na3PO4",
        "MgSO4",
        "CaCl2",
    )
)
_HYDRATES = (
    ("CuSO4", 5),
    ("Na2CO3", 10),
    ("MgSO4", 7),
    ("CaCl2", 2),
    ("FeSO4", 7),
    ("BaCl2", 2),
    ("CaSO4", 2),
    ("Na2SO4", 10),
    ("ZnSO4", 7),
    ("CoCl2", 6),
)
_WATER = substance("H2O")


def _mass_by_elements(one: Substance, amount: Any) -> Any:
    """Return the mass of an amount of a substance as the sum of the masses of its elements."""
    return sum(mpf(amount) * count * mpf(_atom(name)) for name, count in one.atoms)


def _grams_and_moles(rng: Rng) -> Draft:
    one = rng.choice(_COMPOUNDS)
    note = molar_masses(one)
    if rng.chance(1, 2):
        mass = _mass(rng)
        prompt = f"What is the amount of substance, in mol, of {mass.text} g of {one.text}? {note}"
        answer = mass.exact / one.molar

        def verify() -> str:
            agree(mass.exact, _mass_by_elements(one, answer))
            return "the mass over the molar mass against the masses of the elements in that amount"

        return quantity(prompt, answer, "mol", verify)
    amount = pick(rng, 100, 990, 3) if rng.chance(1, 2) else pick(rng, 100, 990, 2)
    prompt = f"What is the mass, in grams, of {amount.text} mol of {one.text}? {note}"
    answer = amount.exact * one.molar

    def verify_mass() -> str:
        agree(answer, _mass_by_elements(one, amount.exact))
        return "the amount times the molar mass against the sum of the masses of the elements"

    return quantity(prompt, answer, "g", verify_mass)


def _element_in_compound(rng: Rng) -> Draft:
    one = rng.choice(_COMPOUNDS)
    element, count = rng.choice(one.atoms)
    mass = _mass(rng)
    prompt = (
        f"What mass of {NAMES[element]}, in grams, is contained in {mass.text} g of {one.text}? "
        f"{molar_masses(one)}"
    )
    answer = mass.exact * count * _atom(element) / one.molar

    def verify() -> str:
        amount = mpf(mass.exact) / _mass_by_elements(one, 1)
        agree(answer, amount * count * mpf(_atom(element)))
        return "the mass fraction of the element against the amount of its atoms"

    return quantity(prompt, answer, "g", verify)


def _hydrates_and_samples(rng: Rng) -> Draft:
    asked = rng.choice(("water", "sample", "atoms"))
    if asked == "water":
        formula, waters = rng.choice(_HYDRATES)
        dry, wet = substance(formula), substance(f"{formula}*{waters}H2O")
        mass = _mass(rng)
        prompt = (
            f"What mass of water, in grams, is driven off when {mass.text} g of {wet.text} is "
            f"heated until only {dry.text} is left? {molar_masses(wet)}"
        )
        answer = mass.exact * waters * _WATER.molar / wet.molar

        def verify() -> str:
            left = mpf(mass.exact) / mpf(wet.molar) * mpf(dry.molar)
            agree(answer, mpf(mass.exact) - left)
            return "the mass fraction of the water against the mass of the dry salt that is left"

        return quantity(prompt, answer, "g", verify)
    one = rng.choice(_COMPOUNDS)
    element, count = rng.choice(one.atoms)
    mass = _mass(rng)
    if asked == "sample":
        prompt = (
            f"A sample of pure {one.text} contains {mass.text} g of {NAMES[element]}. What is "
            f"the mass of the sample, in grams? {molar_masses(one)}"
        )
        answer = mass.exact * one.molar / (count * _atom(element))

        def verify_sample() -> str:
            amount = mpf(answer) / mpf(one.molar)
            agree(mass.exact, amount * count * mpf(_atom(element)))
            return "the mass over the mass fraction against the mass of the element in the answer"

        return quantity(prompt, answer, "g", verify_sample)
    prompt = (
        f"What amount of {NAMES[element]} atoms, in mol, is contained in {mass.text} g of "
        f"{one.text}? {molar_masses(one)}"
    )
    answer = mass.exact * count / one.molar

    def verify_atoms() -> str:
        share = count * mpf(_atom(element)) / _mass_by_elements(one, 1)
        agree(answer, mpf(mass.exact) * share / mpf(_atom(element)))
        return "the amount of the compound times the atoms in it against the mass of the element"

    return quantity(prompt, answer, "mol", verify_atoms)


@unit_template(SUBJECT, "amount_of_substance")
def amount_of_substance(rng: Rng, level: int) -> Draft:
    """Amounts and masses: of a compound, of an element in it, of the water of a hydrate."""
    return (_grams_and_moles, _element_in_compound, _hydrates_and_samples)[level - 1](rng)


# --------------------------------------------------------------------------
# Concentrations of solutions
# --------------------------------------------------------------------------

_SOLUTES = tuple(
    substance(formula)
    for formula in (
        "NaCl",
        "KNO3",
        "NaOH",
        "KOH",
        "C6H12O6",
        "CuSO4",
        "Na2CO3",
        "KCl",
        "MgCl2",
        "CaCl2",
        "NH4Cl",
        "AgNO3",
        "Na2SO4",
        "KI",
        "C12H22O11",
        "KBr",
        "NaNO3",
        "MgSO4",
    )
)
#: An ordinary solution of a salt, an acid or a base is at most this strong, in mol/L: every
#: solute of these questions dissolves that far in water at room temperature.
_STRONGEST_SOLUTION = 1
#: Solutions that are described by a mass share, as they are sold: the solute, its name, and
#: measured densities at 20 °C as pairs of the share in per mille and the density in mg/mL.
#: The density of a question lies on the straight line between two neighbours of the table.
_STRONG = (
    ("HCl", "hydrochloric acid", ((200, 1098), (300, 1149), (370, 1184))),
    (
        "H2SO4",
        "sulfuric acid",
        (
            (300, 1219),
            (400, 1303),
            (500, 1395),
            (600, 1498),
            (700, 1611),
            (800, 1727),
            (900, 1814),
            (960, 1836),
        ),
    ),
    ("HNO3", "nitric acid", ((300, 1180), (400, 1246), (500, 1310), (600, 1367), (680, 1405))),
    ("NH3", "ammonia solution", ((100, 958), (200, 923), (280, 898))),
    ("NaOH", "sodium hydroxide solution", ((100, 1109), (200, 1219), (300, 1328), (400, 1430))),
    (
        "H3PO4",
        "phosphoric acid",
        ((400, 1254), (500, 1335), (600, 1426), (700, 1526), (850, 1689)),
    ),
)


def _density(table: tuple[tuple[int, int], ...], share: Fraction) -> Value:
    """Return the density in g/mL of a solution with a mass share in per cent, from its table."""
    place = share * 10
    for (low, light), (high, heavy) in pairwise(table):
        if low <= place <= high:
            along = (place - low) / (high - low)
            return rounded(Fraction(light + along * (heavy - light), 1000))
    raise ValueError(f"no density is known for a share of {share}%")


def _dissolving(rng: Rng) -> Draft:
    one = rng.choice(_SOLUTES)
    volume = pick(rng, 100, 950, 0, 50)
    note = molar_masses(one)
    if rng.chance(1, 2):
        mass = pick(rng, 100, 990, 2)
        prompt = (
            f"{mass.text} g of {one.text} is dissolved in water, and the solution is made up to "
            f"{volume.text} mL. What is the concentration of {one.text}, in mol/L? {note}"
        )
        answer = mass.exact / one.molar / (volume.exact / 1000)
        if answer > _STRONGEST_SOLUTION:
            raise Retry

        def verify() -> str:
            per_litre = mpf(mass.exact) * 1000 / mpf(volume.exact)
            agree(answer, per_litre / mpf(one.molar))
            return "the amount over the volume against the grams in a litre over the molar mass"

        return quantity(prompt, answer, "mol/L", verify)
    strength = pick(rng, 100, 900, 3, 5)
    prompt = (
        f"What mass of {one.text}, in grams, is needed to prepare {volume.text} mL of a solution "
        f"in which the concentration of {one.text} is {strength.text} mol/L? {note}"
    )
    answer = strength.exact * volume.exact / 1000 * one.molar

    def verify_mass() -> str:
        found = root(
            lambda m: m / mpf(one.molar) / (mpf(volume.exact) / 1000) - mpf(strength.exact), 1
        )
        agree(answer, found)
        return "c·V·M against the root of the concentration as a function of the mass"

    return quantity(prompt, answer, "g", verify_mass)


def _diluting(rng: Rng) -> Draft:
    one = rng.choice(_SOLUTES)
    strong = pick(rng, 100, 990, 3)
    asked = rng.choice(("diluted", "needed", "mixed"))
    if asked == "diluted":
        taken = pick(rng, 100, 500, 1, 5)
        total = pick(rng, 100, 950, 0, 50)
        prompt = (
            f"{taken.text} mL of a solution of {one.text} of concentration {strong.text} mol/L is "
            f"diluted with water to a total volume of {total.text} mL. What is the concentration "
            f"of {one.text}, in mol/L, in the diluted solution?"
        )
        answer = strong.exact * taken.exact / total.exact

        def verify() -> str:
            amount = mpf(strong.exact) * mpf(taken.exact) / 1000
            agree(answer, root(lambda c: c * mpf(total.exact) / 1000 - amount, 1))
            return "c₁V₁/V₂ against the root of the balance of the amount of solute"

        return quantity(prompt, answer, "mol/L", verify)
    if asked == "needed":
        total = pick(rng, 100, 950, 0, 50)
        weak = rounded(_share(rng, 5, 40) * strong.exact)
        prompt = (
            f"What volume, in mL, of a solution of {one.text} of concentration {strong.text} mol/L "
            f"must be diluted with water to prepare {total.text} mL of a solution of "
            f"concentration {weak.text} mol/L?"
        )
        answer = weak.exact * total.exact / strong.exact

        def verify_needed() -> str:
            amount = mpf(weak.exact) * mpf(total.exact) / 1000
            agree(answer, root(lambda v: mpf(strong.exact) * v / 1000 - amount, 10))
            return "c₂V₂/c₁ against the root of the balance of the amount of solute"

        return quantity(prompt, answer, "mL", verify_needed)
    first = pick(rng, 100, 900, 1, 5)
    second = pick(rng, 100, 900, 1, 5)
    other = pick(rng, 100, 990, 3)
    prompt = (
        f"{first.text} mL of a solution of {one.text} of concentration {strong.text} mol/L is "
        f"mixed with {second.text} mL of a solution of {one.text} of concentration {other.text} "
        f"mol/L. Assume that the volumes add. What is the concentration of {one.text}, in mol/L, "
        "in the mixture?"
    )
    answer = (strong.exact * first.exact + other.exact * second.exact) / (
        first.exact + second.exact
    )

    def verify_mixed() -> str:
        share = mpf(first.exact) / mpf(first.exact + second.exact)
        agree(answer, mpf(other.exact) + share * (mpf(strong.exact) - mpf(other.exact)))
        return "the amounts over the volumes against the lever rule between the two solutions"

    return quantity(prompt, answer, "mol/L", verify_mixed)


def _from_a_mass_share(rng: Rng) -> Draft:
    formula, name, table = rng.choice(_STRONG)
    one = substance(formula)
    share = pick(rng, table[0][0], table[-1][0], 1, 5)
    density = _density(table, share.exact)
    start = (
        f"A bottle of {name} contains {share.text}% {one.text} by mass, and the solution has a "
        f"density of {density.text} g/mL."
    )
    strength = 10 * share.exact * density.exact / one.molar

    def by_a_hundred_grams() -> Any:
        """Return the concentration from the solute and the volume of 100 g of the solution."""
        litres = 100 / mpf(density.exact) / 1000
        return mpf(share.exact) / mpf(one.molar) / litres

    if rng.chance(1, 2):
        prompt = f"{start} What is the concentration of {one.text}, in mol/L? {molar_masses(one)}"

        def verify() -> str:
            agree(strength, by_a_hundred_grams())
            return "the solute in a litre of the solution against the solute in 100 g of it"

        return quantity(prompt, strength, "mol/L", verify)
    total = pick(rng, 100, 950, 0, 50)
    weak = pick(rng, 100, 990, 3, 5)
    prompt = (
        f"{start} What volume of this solution, in mL, is needed to prepare {total.text} mL of a "
        f"solution in which the concentration of {one.text} is {weak.text} mol/L? "
        f"{molar_masses(one)}"
    )
    answer = weak.exact * total.exact / strength

    def verify_volume() -> str:
        agree(answer, mpf(weak.exact) * mpf(total.exact) / by_a_hundred_grams())
        return "the solute in a litre of the solution against the solute in 100 g of it"

    return quantity(prompt, answer, "mL", verify_volume)


@unit_template(SUBJECT, "solution_concentration")
def solution_concentration(rng: Rng, level: int) -> Draft:
    """Solutions: dissolving a solid, diluting and mixing, and a mass share with a density."""
    return (_dissolving, _diluting, _from_a_mass_share)[level - 1](rng)


# --------------------------------------------------------------------------
# Masses in reactions
# --------------------------------------------------------------------------

_REACTIONS = tuple(
    reaction(equation)
    for equation in (
        "2 H2 + O2 -> 2 H2O",
        "CaCO3 -> CaO + CO2",
        "2 Al + Fe2O3 -> Al2O3 + 2 Fe",
        "N2 + 3 H2 -> 2 NH3",
        "4 Fe + 3 O2 -> 2 Fe2O3",
        "2 Mg + O2 -> 2 MgO",
        "CH4 + 2 O2 -> CO2 + 2 H2O",
        "2 KClO3 -> 2 KCl + 3 O2",
        "Zn + 2 HCl -> ZnCl2 + H2",
        "2 NaHCO3 -> Na2CO3 + H2O + CO2",
        "C3H8 + 5 O2 -> 3 CO2 + 4 H2O",
        "Fe2O3 + 3 CO -> 2 Fe + 3 CO2",
        "2 Na + 2 H2O -> 2 NaOH + H2",
        "4 NH3 + 5 O2 -> 4 NO + 6 H2O",
        "2 Al + 3 Cl2 -> 2 AlCl3",
        "CaO + H2O -> Ca(OH)2",
        "2 C2H6 + 7 O2 -> 4 CO2 + 6 H2O",
        "SiO2 + 3 C -> SiC + 2 CO",
        "Mg + 2 HCl -> MgCl2 + H2",
        "2 Al + 6 HCl -> 2 AlCl3 + 3 H2",
        "CaC2 + 2 H2O -> C2H2 + Ca(OH)2",
        "2 SO2 + O2 -> 2 SO3",
        "TiCl4 + 2 Mg -> Ti + 2 MgCl2",
        "3 Fe + 4 H2O -> Fe3O4 + 4 H2",
        "2 Cu + O2 -> 2 CuO",
        "CuO + H2 -> Cu + H2O",
    )
)

#: Reactants that are solids: an impure sample of one of them can be weighed.
_SOLIDS = frozenset((
    "CaCO3",
    "Al",
    "Fe2O3",
    "Fe",
    "Mg",
    "KClO3",
    "Zn",
    "NaHCO3",
    "Na",
    "CaO",
    "SiO2",
    "C",
    "CaC2",
    "Cu",
    "CuO",
))
_WITH_A_SOLID = tuple(
    one for one in _REACTIONS if any(each.formula in _SOLIDS for _, each in one.reactants)
)


def _pair(
    rng: Rng, one: Reaction, solid: bool = False
) -> tuple[int, Substance, int, Substance, str]:
    """Draw a reactant and a product of a reaction, with the words on the other reactants."""
    reactants = [each for each in one.reactants if each[1].formula in _SOLIDS or not solid]
    given_number, given = rng.choice(reactants)
    wanted_number, wanted = rng.choice(one.products)
    others = len(one.reactants) - 1
    excess = "" if not others else " The other reactant is in excess."
    return given_number, given, wanted_number, wanted, excess


def _formed(one: Reaction, given: Substance, wanted: Substance, mass: Any) -> Any:
    """Return the mass of a product from a mass of a reactant, by way of the amounts."""
    amount = mpf(mass) / mpf(given.molar)
    return amount * one.number(wanted.formula) / one.number(given.formula) * mpf(wanted.molar)


def _product_mass(rng: Rng) -> Draft:
    one = rng.choice(_REACTIONS)
    a, given, b, wanted, excess = _pair(rng, one)
    mass = _mass(rng)
    prompt = (
        f"What mass of {wanted.text}, in grams, forms when {mass.text} g of {given.text} reacts "
        f"completely according to the equation {one.text}?{excess} "
        f"{molar_masses(given, wanted)}"
    )
    answer = mass.exact * b * wanted.molar / (a * given.molar)

    def verify() -> str:
        agree(answer, _formed(one, given, wanted, mass.exact))
        return "the ratio of the masses in the equation against the amounts of the substances"

    return quantity(prompt, answer, "g", verify)


def _yield_or_need(rng: Rng) -> Draft:
    one = rng.choice(_REACTIONS)
    a, given, b, wanted, excess = _pair(rng, one)
    mass = _mass(rng)
    note = molar_masses(given, wanted)
    if rng.chance(1, 2):
        share = pick(rng, 600, 950, 1, 5)
        prompt = (
            f"{mass.text} g of {given.text} reacts according to the equation {one.text}.{excess} "
            f"The yield of the reaction is {share.text}%. What mass of {wanted.text}, in grams, "
            f"is obtained? {note}"
        )
        answer = mass.exact * b * wanted.molar / (a * given.molar) * share.exact / 100

        def verify() -> str:
            agree(answer, _formed(one, given, wanted, mass.exact) * mpf(share.exact) / 100)
            return "the ratio of the masses in the equation against the amounts of the substances"

        return quantity(prompt, answer, "g", verify)
    prompt = (
        f"What mass of {given.text}, in grams, must react completely according to the equation "
        f"{one.text} to form {mass.text} g of {wanted.text}?{excess} {note}"
    )
    answer = mass.exact * a * given.molar / (b * wanted.molar)

    def verify_need() -> str:
        agree(mass.exact, _formed(one, given, wanted, answer))
        return "the ratio of the masses in the equation against the product that the answer gives"

    return quantity(prompt, answer, "g", verify_need)


def _impure_or_low_yield(rng: Rng) -> Draft:
    impure = rng.chance(1, 2)
    one = rng.choice(_WITH_A_SOLID if impure else _REACTIONS)
    a, given, b, wanted, excess = _pair(rng, one, impure)
    mass = _mass(rng)
    note = molar_masses(given, wanted)
    if impure:
        pure = pick(rng, 600, 950, 1, 5)
        prompt = (
            f"A sample of {mass.text} g contains {pure.text}% {given.text} by mass; the rest does "
            f"not react. All the {given.text} in the sample reacts according to the equation "
            f"{one.text}.{excess} What mass of {wanted.text}, in grams, forms? {note}"
        )
        answer = mass.exact * pure.exact / 100 * b * wanted.molar / (a * given.molar)

        def verify() -> str:
            agree(answer, _formed(one, given, wanted, mass.exact * pure.exact / 100))
            return "the ratio of the masses in the equation against the amounts of the substances"

        return quantity(prompt, answer, "g", verify)
    share = pick(rng, 600, 950, 1, 5)
    prompt = (
        f"{given.text} reacts according to the equation {one.text}.{excess} The yield of the "
        f"reaction is {share.text}%. What mass of {given.text}, in grams, must be used to obtain "
        f"{mass.text} g of {wanted.text}? {note}"
    )
    answer = mass.exact * a * given.molar / (b * wanted.molar) * 100 / share.exact

    def verify_need() -> str:
        agree(mass.exact, _formed(one, given, wanted, answer) * mpf(share.exact) / 100)
        return "the ratio of the masses in the equation against the product that the answer gives"

    return quantity(prompt, answer, "g", verify_need)


@unit_template(SUBJECT, "reaction_mass")
def reaction_mass(rng: Rng, level: int) -> Draft:
    """Masses in a reaction: a product, a yield, an impure sample."""
    return (_product_mass, _yield_or_need, _impure_or_low_yield)[level - 1](rng)


# --------------------------------------------------------------------------
# Limiting reagents
# --------------------------------------------------------------------------

_TWO_REACTANTS = tuple(one for one in _REACTIONS if len(one.reactants) == 2)
#: Reactions in which a salt precipitates, with the ions of the two reactants that form it.
_PRECIPITATIONS = (
    (reaction("AgNO3 + NaCl -> AgCl + NaNO3"), "AgCl", ("Ag⁺", "Cl⁻")),
    (reaction("BaCl2 + Na2SO4 -> BaSO4 + 2 NaCl"), "BaSO4", ("Ba²⁺", "SO₄²⁻")),
    (reaction("Pb(NO3)2 + 2 KI -> PbI2 + 2 KNO3"), "PbI2", ("Pb²⁺", "I⁻")),
    (reaction("CaCl2 + Na2CO3 -> CaCO3 + 2 NaCl"), "CaCO3", ("Ca²⁺", "CO₃²⁻")),
    (reaction("3 CaCl2 + 2 Na3PO4 -> Ca3(PO4)2 + 6 NaCl"), "Ca3(PO4)2", ("Ca²⁺", "PO₄³⁻")),
    (reaction("2 AgNO3 + K2CrO4 -> Ag2CrO4 + 2 KNO3"), "Ag2CrO4", ("Ag⁺", "CrO₄²⁻")),
)


#: The two solutions that are mixed for a precipitate are dilute: so many mol/L, from and to.
_DILUTE = (Fraction(5, 100), Fraction(1, 2))


def _clear(first: Fraction, second: Fraction) -> None:
    """Require one of two extents of a reaction to be clearly the smaller.

    Raises:
        Retry: they are within 15% of each other.
    """
    if Fraction(87, 100) < first / second < Fraction(115, 100):
        raise Retry


def _two_masses(rng: Rng) -> tuple[Reaction, Value, Value, Fraction, Fraction, str]:
    """Draw two masses of the reactants of a reaction, and return the two extents."""
    one = rng.choice(_TWO_REACTANTS)
    (a, first), (b, second) = one.reactants
    mass = _mass(rng)
    other = rounded(mass.exact / (a * first.molar) * b * second.molar * _share(rng, 40, 250))
    extents = mass.exact / (a * first.molar), other.exact / (b * second.molar)
    _clear(*extents)
    start = (
        f"{mass.text} g of {first.text} and {other.text} g of {second.text} are brought together "
        f"and react according to the equation {one.text} until one of them is used up."
    )
    return one, mass, other, extents[0], extents[1], start


def _by_trying_each(one: Reaction, masses: tuple[Fraction, Fraction]) -> tuple[Any, int]:
    """Return the extent of a reaction and the place of the reactant that runs out first."""
    extents = [
        mpf(mass) / (number * mpf(each.molar))
        for mass, (number, each) in zip(masses, one.reactants, strict=True)
    ]
    place = 0 if extents[0] < extents[1] else 1
    return extents[place], place


def _limited_product(rng: Rng) -> Draft:
    one, mass, other, first, second, start = _two_masses(rng)
    number, wanted = rng.choice(one.products)
    prompt = (
        f"{start} What mass of {wanted.text}, in grams, forms? "
        f"{molar_masses(*(each for _, each in one.reactants), wanted)}"
    )
    answer = min(first, second) * number * wanted.molar

    def verify() -> str:
        extent, _ = _by_trying_each(one, (mass.exact, other.exact))
        agree(answer, extent * number * mpf(wanted.molar))
        return "the smaller of the two extents against the reactant that gives less product"

    return quantity(prompt, answer, "g", verify)


def _left_over(rng: Rng) -> Draft:
    one, mass, other, first, second, start = _two_masses(rng)
    prompt = (
        f"{start} What mass, in grams, of the reactant that is in excess is left over? "
        f"{molar_masses(*(each for _, each in one.reactants))}"
    )
    place = 1 if first < second else 0
    number, rest = one.reactants[place]
    answer = abs(first - second) * number * rest.molar

    def verify() -> str:
        extent, short = _by_trying_each(one, (mass.exact, other.exact))
        had = (mass.exact, other.exact)[1 - short]
        agree(answer, mpf(had) - extent * number * mpf(rest.molar))
        return "the difference of the extents against the mass at the start less the mass used"

    return quantity(prompt, answer, "g", verify)


def _precipitate(rng: Rng) -> Draft:
    one, solid, ions = rng.choice(_PRECIPITATIONS)
    (a, first), (b, second) = one.reactants
    volumes = pick(rng, 100, 900, 1, 5), pick(rng, 100, 900, 1, 5)
    strong = pick(rng, 500, 995, 4, 5) if rng.chance(1, 4) else pick(rng, 100, 500, 3, 5)
    amount = strong.exact * volumes[0].exact / 1000
    other = rounded(amount / a * b * _share(rng, 40, 250) / (volumes[1].exact / 1000))
    if not _DILUTE[0] <= other.exact <= _DILUTE[1]:
        raise Retry
    extents = amount / a, other.exact * volumes[1].exact / 1000 / b
    _clear(*extents)
    salt = one.find(solid)
    start = (
        f"{volumes[0].text} mL of a solution of {first.text} of concentration {strong.text} mol/L "
        f"is mixed with {volumes[1].text} mL of a solution of {second.text} of concentration "
        f"{other.text} mol/L. {salt.text} precipitates according to the equation {one.text}; "
        "assume that the precipitation is complete."
    )
    extent = min(extents)
    if rng.chance(1, 2):
        prompt = f"{start} What mass of {salt.text}, in grams, precipitates? {molar_masses(salt)}"
        answer = extent * one.number(solid) * salt.molar

        def verify() -> str:
            amounts = (
                mpf(strong.exact) * mpf(volumes[0].exact) / 1000,
                mpf(other.exact) * mpf(volumes[1].exact) / 1000,
            )
            formed = min(amounts[0] / a, amounts[1] / b) * one.number(solid)
            agree(answer, formed * mpf(salt.molar))
            return "the smaller of the two extents against the reactant that gives less product"

        return quantity(prompt, answer, "g", verify)
    total = (volumes[0].exact + volumes[1].exact) / 1000
    prompt = (
        f"{start} Assume that the volumes add. One of the ions {ions[0]} and {ions[1]} is left "
        "over in the solution. What is its concentration, in mol/L?"
    )
    number = a if extents[0] > extents[1] else b
    answer = abs(extents[0] - extents[1]) * number / total

    def verify_left() -> str:
        had = max(mpf(extents[0]) * a / a, mpf(extents[1]) * b / b) * number
        used = mpf(extent) * number
        agree(answer, (had - used) / mpf(total))
        return "the difference of the extents against the amount at the start less the amount used"

    return quantity(prompt, answer, "mol/L", verify_left)


@unit_template(SUBJECT, "limiting_reagent")
def limiting_reagent(rng: Rng, level: int) -> Draft:
    """Two reactants of which one runs out: the product, what is left, a precipitate."""
    return (_limited_product, _left_over, _precipitate)[level - 1](rng)


# --------------------------------------------------------------------------
# Gas volumes
# --------------------------------------------------------------------------

_GASES = tuple(
    substance(formula)
    for formula in ("O2", "N2", "CO2", "H2", "CH4", "NH3", "Ar", "He", "Cl2", "C2H6", "C3H8", "CO")
)
#: Each of these is a gas at every temperature and pressure of `_state`: from 5 °C to 95 °C and
#: up to 300 kPa.  (Sulfur dioxide is not: it is a liquid at 10 °C and 300 kPa.)
_HIGHEST_PRESSURE, _LOWEST_PRESSURE = 300, 50
#: Reactions that give a gas from a solid or a liquid: the equation, the reactant, the gas, and
#: the words on the other reactant.
_GAS_SOURCES = (
    ("CaCO3 -> CaO + CO2", "CaCO3", "CO2", "is heated and decomposes completely"),
    ("2 KClO3 -> 2 KCl + 3 O2", "KClO3", "O2", "is heated and decomposes completely"),
    ("2 NaHCO3 -> Na2CO3 + H2O + CO2", "NaHCO3", "CO2", "is heated and decomposes completely"),
    (
        "Zn + 2 HCl -> ZnCl2 + H2",
        "Zn",
        "H2",
        "reacts completely with an excess of hydrochloric acid",
    ),
    (
        "Mg + 2 HCl -> MgCl2 + H2",
        "Mg",
        "H2",
        "reacts completely with an excess of hydrochloric acid",
    ),
    (
        "2 Al + 6 HCl -> 2 AlCl3 + 3 H2",
        "Al",
        "H2",
        "reacts completely with an excess of hydrochloric acid",
    ),
    ("CaC2 + 2 H2O -> C2H2 + Ca(OH)2", "CaC2", "C2H2", "reacts completely with an excess of water"),
    ("2 Na + 2 H2O -> 2 NaOH + H2", "Na", "H2", "reacts completely with an excess of water"),
    ("2 H2O2 -> 2 H2O + O2", "H2O2", "O2", "decomposes completely"),
)


def _state(rng: Rng) -> tuple[Value, Value, Fraction, str]:
    """Draw a temperature and a pressure; return them, RT/p in L/mol, and the words."""
    warmth = pick(rng, 50, 950, 1, 5)
    pressure = pick(rng, 80, 300, 0)
    per_mole = _GAS_CONSTANT * (warmth.exact + _ZERO_CELSIUS) / pressure.exact
    return warmth, pressure, per_mole, f"at {warmth.text} °C and {pressure.text} kPa"


def _litres(amount: Any, warmth: Value, pressure: Value) -> Any:
    """Return the volume of a gas in litres as the root of pV = nRT in SI units."""
    energy = mpf(amount) * mpf(_GAS_CONSTANT) * (mpf(warmth.exact) + mpf(_ZERO_CELSIUS))
    return 1000 * root(lambda volume: mpf(pressure.exact) * 1000 * volume - energy, 0.01)


def _volume_of_a_gas(rng: Rng) -> Draft:
    one = rng.choice(_GASES)
    warmth, pressure, per_mole, state = _state(rng)
    if rng.chance(1, 2):
        amount = pick(rng, 100, 990, 3) if rng.chance(1, 2) else pick(rng, 100, 990, 2)
        prompt = (
            f"What volume, in litres, does {amount.text} mol of {one.text} occupy {state}? {_GAS}"
        )
        moles = amount.exact
    else:
        mass = _mass(rng)
        prompt = (
            f"What volume, in litres, does {mass.text} g of {one.text} occupy {state}? {_GAS} "
            f"{molar_masses(one)}"
        )
        moles = mass.exact / one.molar
    answer = moles * per_mole

    def verify() -> str:
        agree(answer, _litres(moles, warmth, pressure))
        return "nRT/p in litres and kilopascals against the root of pV = nRT in SI units"

    return quantity(prompt, answer, "L", verify)


def _mass_density_pressure(rng: Rng) -> Draft:
    one = rng.choice(_GASES)
    warmth, pressure, per_mole, state = _state(rng)
    asked = rng.choice(("mass", "density", "pressure"))
    note = f"{_GAS} {molar_masses(one)}"
    if asked == "density":
        prompt = f"What is the density, in g/L, of {one.text} {state}? {note}"
        answer = one.molar / per_mole

        def verify() -> str:
            agree(answer, mpf(one.molar) / _litres(1, warmth, pressure))
            return "pM/(RT) against the mass of a mole over the volume of a mole"

        return quantity(prompt, answer, "g/L", verify)
    volume = pick(rng, 100, 990, 2) if rng.chance(1, 2) else pick(rng, 100, 990, 1)
    if asked == "mass":
        prompt = (
            f"A vessel of volume {volume.text} L holds {one.text} {state}. What is the mass of "
            f"the gas, in grams? {note}"
        )
        answer = volume.exact / per_mole * one.molar

        def verify_mass() -> str:
            agree(volume.exact, _litres(mpf(answer) / mpf(one.molar), warmth, pressure))
            return "pVM/(RT) against the volume that the answer occupies"

        return quantity(prompt, answer, "g", verify_mass)
    mass = _mass(rng)
    prompt = (
        f"{mass.text} g of {one.text} is held in a vessel of volume {volume.text} L at "
        f"{warmth.text} °C. What is the pressure of the gas, in kPa? {note}"
    )
    moles = mass.exact / one.molar
    answer = moles * _GAS_CONSTANT * (warmth.exact + _ZERO_CELSIUS) / volume.exact
    if not _LOWEST_PRESSURE <= answer <= _HIGHEST_PRESSURE:
        raise Retry  # at a pressure at which the substance is a gas, as in the other questions

    def verify_pressure() -> str:
        energy = mpf(moles) * mpf(_GAS_CONSTANT) * (mpf(warmth.exact) + mpf(_ZERO_CELSIUS))
        cubic_metres = mpf(volume.exact) / 1000
        agree(answer, root(lambda pascals: pascals * cubic_metres - energy, 100000) / 1000)
        return "nRT/V in litres and kilopascals against the root of pV = nRT in SI units"

    return quantity(prompt, answer, "kPa", verify_pressure)


def _gas_from_a_reaction(rng: Rng) -> Draft:
    equation, solid, gas, words = rng.choice(_GAS_SOURCES)
    one = reaction(equation)
    source, formed = one.find(solid), one.find(gas)
    ratio = Fraction(one.number(gas), one.number(solid))
    warmth, pressure, per_mole, state = _state(rng)
    note = f"{_GAS} {molar_masses(source)}"
    if rng.chance(1, 2):
        mass = _mass(rng)
        prompt = (
            f"{mass.text} g of {source.text} {words} ({one.text}). What volume of dry "
            f"{formed.text}, in litres, is collected {state}? {note}"
        )
        moles = mass.exact / source.molar * ratio
        answer = moles * per_mole

        def verify() -> str:
            agree(answer, _litres(moles, warmth, pressure))
            return "nRT/p in litres and kilopascals against the root of pV = nRT in SI units"

        return quantity(prompt, answer, "L", verify)
    volume = pick(rng, 100, 990, 2) if rng.chance(1, 2) else pick(rng, 100, 990, 1)
    prompt = (
        f"{source.text} {words} ({one.text}). What mass of {source.text}, in grams, gives "
        f"{volume.text} L of dry {formed.text}, collected {state}? {note}"
    )
    answer = volume.exact / per_mole / ratio * source.molar

    def verify_mass() -> str:
        moles = mpf(answer) / mpf(source.molar) * mpf(ratio)
        agree(volume.exact, _litres(moles, warmth, pressure))
        return "the amounts from pV/(RT) against the volume of gas that the answer gives"

    return quantity(prompt, answer, "g", verify_mass)


@unit_template(SUBJECT, "gas_volume")
def gas_volume(rng: Rng, level: int) -> Draft:
    """An ideal gas: its volume, its mass, density and pressure, and a gas from a reaction."""
    return (_volume_of_a_gas, _mass_density_pressure, _gas_from_a_reaction)[level - 1](rng)


# --------------------------------------------------------------------------
# Titrations
# --------------------------------------------------------------------------

#: Titrations of an acid with a base: the equation, the acid and the base.
_ONE_TO_ONE = (
    ("HCl + NaOH -> NaCl + H2O", "HCl", "NaOH"),
    ("HCl + KOH -> KCl + H2O", "HCl", "KOH"),
    ("HNO3 + NaOH -> NaNO3 + H2O", "HNO3", "NaOH"),
    ("HNO3 + KOH -> KNO3 + H2O", "HNO3", "KOH"),
    ("CH3COOH + NaOH -> CH3COONa + H2O", "CH3COOH", "NaOH"),
)
_NOT_ONE_TO_ONE = (
    ("H2SO4 + 2 NaOH -> Na2SO4 + 2 H2O", "H2SO4", "NaOH"),
    ("H2SO4 + 2 KOH -> K2SO4 + 2 H2O", "H2SO4", "KOH"),
    ("2 HCl + Ba(OH)2 -> BaCl2 + 2 H2O", "HCl", "Ba(OH)2"),
    ("2 HNO3 + Ba(OH)2 -> Ba(NO3)2 + 2 H2O", "HNO3", "Ba(OH)2"),
    ("H2C2O4 + 2 NaOH -> Na2C2O4 + 2 H2O", "H2C2O4", "NaOH"),
    ("H2C2O4 + 2 KOH -> K2C2O4 + 2 H2O", "H2C2O4", "KOH"),
)
#: A solution that dissolves less than the others: barium hydroxide, to about 0.2 mol/L at
#: room temperature.  (Calcium hydroxide, with about 0.02 mol/L, is not titrated here at all.)
_LESS_SOLUBLE = {"Ba(OH)2": Fraction(1, 10)}
#: A volume from a burette, in mL: from and to.
_BURETTE = (10, 50)


def _can_be_made(one: Substance, strength: Fraction) -> None:
    """Require a solution of a titration to be one that can be made.

    Raises:
        Retry: it is stronger than the substance dissolves, or than 1.00 mol/L.
    """
    if strength > _LESS_SOLUBLE.get(one.formula, _STRONGEST_SOLUTION):
        raise Retry


def _titration(rng: Rng, choices: tuple[tuple[str, str, str], ...]) -> Draft:
    equation, acid_formula, base_formula = rng.choice(choices)
    one = reaction(equation)
    acid, base = one.find(acid_formula), one.find(base_formula)
    # The numbers in the equation: so many moles of the acid meet so many of the base.
    acids, bases = one.number(acid_formula), one.number(base_formula)
    sample = pick(rng, 100, 500, 1, 5)
    strength = _titrant(rng)
    known_is_base = rng.chance(1, 2)
    known, unknown = (base, acid) if known_is_base else (acid, base)
    # The amount of the unknown that meets one mole of the known.
    ratio = Fraction(acids, bases) if known_is_base else Fraction(bases, acids)
    _can_be_made(known, strength.exact)
    if rng.chance(1, 2):
        used = pick(rng, 120, 450, 1)
        prompt = (
            f"A sample of {sample.text} mL of a solution of {unknown.text} is titrated with a "
            f"solution of {known.text} of concentration {strength.text} mol/L ({one.text}). The "
            f"equivalence point of this reaction is reached after exactly {used.text} mL of the "
            f"solution of {known.text}. What is the concentration of {unknown.text}, in mol/L, "
            "in the sample?"
        )
        answer = strength.exact * used.exact * ratio / sample.exact
        _can_be_made(unknown, answer)

        def verify() -> str:
            # A mole of the acid gives as many protons as the equation has moles of base for
            # each mole of acid, and so the other way round: these weights give equivalents.
            weights = (acids, bases) if known_is_base else (bases, acids)
            equivalents = mpf(strength.exact) * mpf(used.exact) * weights[0]
            agree(answer, equivalents / weights[1] / mpf(sample.exact))
            return "the amounts in the equation against the equivalents of acid and base"

        return quantity(prompt, answer, "mol/L", verify)
    other = _titrant(rng)
    _can_be_made(unknown, other.exact)
    prompt = (
        f"What volume, in mL, of a solution of {known.text} of concentration {strength.text} "
        f"mol/L must be added to {sample.text} mL of a solution of {unknown.text} of "
        f"concentration {other.text} mol/L to reach the equivalence point of the reaction "
        f"{one.text}?"
    )
    answer = other.exact * sample.exact / ratio / strength.exact
    if not _BURETTE[0] <= answer <= _BURETTE[1]:
        raise Retry

    def verify_volume() -> str:
        found = root(
            lambda v: mpf(strength.exact) * v * mpf(ratio) - mpf(other.exact) * mpf(sample.exact),
            20,
        )
        agree(answer, found)
        return "the amounts in the equation against the root of the balance of the two amounts"

    return quantity(prompt, answer, "mL", verify_volume)


def _simple_titration(rng: Rng) -> Draft:
    return _titration(rng, _ONE_TO_ONE)


def _titration_with_numbers(rng: Rng) -> Draft:
    return _titration(rng, _NOT_ONE_TO_ONE)


def _weighed_standard(rng: Rng) -> Draft:
    asked = rng.choice(("oxalic", "phthalate", "soda"))
    strength = _titrant(rng)
    used = pick(rng, 150, 450, 1)
    if asked == "soda":
        soda = substance("Na2CO3")
        answer = strength.exact * used.exact / 1000 / 2 * soda.molar
        sample = rounded(answer / _share(rng, 60, 95))
        if sample.exact <= answer:
            raise Retry  # a sample weighs more than the sodium carbonate in it
        prompt = (
            f"A sample of {sample.text} g of impure sodium carbonate is dissolved in water and "
            f"titrated with hydrochloric acid of concentration {strength.text} mol/L. The "
            "equivalence point of the reaction Na₂CO₃ + 2 HCl → 2 NaCl + H₂O + CO₂ is reached "
            f"after exactly {used.text} mL of the acid. The impurities do not react. What mass "
            f"of Na₂CO₃, in grams, does the sample contain? {molar_masses(soda)}"
        )

        def verify_soda() -> str:
            protons = mpf(strength.exact) * mpf(used.exact) / 1000
            agree(answer, protons * mpf(soda.molar) / 2)
            return "the amounts in the equation against the equivalents of acid and base"

        return quantity(prompt, answer, "g", verify_soda)
    if asked == "oxalic":
        acid, protons = substance("H2C2O4*2H2O"), 2
        name = f"oxalic acid dihydrate, {acid.text},"
        equation = "H₂C₂O₄ + 2 NaOH → Na₂C₂O₄ + 2 H₂O"
    else:
        acid, protons = substance("KHC8H4O4"), 1
        name = f"potassium hydrogen phthalate, {acid.text},"
        equation = "KHC₈H₄O₄ + NaOH → KNaC₈H₄O₄ + H₂O"
    # The mass that is weighed is the one that a solution of the drawn strength meets
    # with the drawn volume: so the volume is one that a burette holds.
    mass = rounded(strength.exact * used.exact / 1000 / protons * acid.molar)
    prompt = (
        f"{mass.text} g of {name} is dissolved in water and titrated with a solution of NaOH. "
        f"The equivalence point of the reaction {equation} is reached after exactly "
        f"{used.text} mL of the solution of NaOH. What is the concentration of NaOH, in mol/L? "
        f"{molar_masses(acid)}"
    )
    answer = mass.exact / acid.molar * protons / (used.exact / 1000)

    def verify() -> str:
        found = root(
            lambda c: c * mpf(used.exact) / 1000 - protons * mpf(mass.exact) / mpf(acid.molar), 0.1
        )
        agree(answer, found)
        return "the amounts in the equation against the root of the balance of the two amounts"

    return quantity(prompt, answer, "mol/L", verify)


@unit_template(SUBJECT, "titration")
def titration(rng: Rng, level: int) -> Draft:
    """Titrations: one to one, with other numbers in the equation, with a weighed solid."""
    return (_simple_titration, _titration_with_numbers, _weighed_standard)[level - 1](rng)


# --------------------------------------------------------------------------
# Heats of reaction
# --------------------------------------------------------------------------

#: Reactions with the heat that they release for the amounts in the equation, in kJ.
_HEATS = (
    ("CH4 + 2 O2 -> CO2 + 2 H2O", "890"),
    ("C3H8 + 5 O2 -> 3 CO2 + 4 H2O", "2220"),
    ("2 H2 + O2 -> 2 H2O", "572"),
    ("N2 + 3 H2 -> 2 NH3", "92.2"),
    ("2 C2H6 + 7 O2 -> 4 CO2 + 6 H2O", "3120"),
    ("C2H5OH + 3 O2 -> 2 CO2 + 3 H2O", "1370"),
    ("2 Al + Fe2O3 -> Al2O3 + 2 Fe", "852"),
    ("CaO + H2O -> Ca(OH)2", "65.2"),
    ("2 SO2 + O2 -> 2 SO3", "198"),
    ("C + O2 -> CO2", "394"),
    ("2 Mg + O2 -> 2 MgO", "1200"),
    ("4 Fe + 3 O2 -> 2 Fe2O3", "1650"),
    ("2 CO + O2 -> 2 CO2", "566"),
    ("4 NH3 + 5 O2 -> 4 NO + 6 H2O", "906"),
    ("2 Na + 2 H2O -> 2 NaOH + H2", "368"),
    ("Mg + 2 HCl -> MgCl2 + H2", "462"),
)
#: Fuels that are burned under a vessel of water: the formula, the name, and the heat of
#: combustion of a mole in kJ, as textbooks give it.  A question does not state it: the water
#: of the experiment takes up a part of it, from and to the shares of `_TAKEN_UP`.
_FUELS = (
    ("CH3OH", "methanol", 726),
    ("C2H5OH", "ethanol", 1367),
    ("C3H7OH", "propan-1-ol", 2021),
    ("C4H9OH", "butan-1-ol", 2676),
    ("C6H14", "hexane", 4163),
    ("C3H6O", "propanone", 1790),
)
_TAKEN_UP = (Fraction(1, 2), Fraction(9, 10))
#: The heat of a mole of water that forms from a strong acid and a strong base, in J, and
#: the range of what a question's numbers give for it, in kJ: a cup loses a little heat.
_NEUTRALISATION, _IN_A_CUP = 57000, (50, Fraction(575, 10))
#: Standard enthalpies of formation in kJ/mol, as the questions state them.
_FORMATION = (
    ("CH4", "-74.8"),
    ("C2H6", "-84.7"),
    ("C3H8", "-104"),
    ("C4H10", "-126"),
    ("CH3OH", "-239"),
    ("C2H5OH", "-278"),
    ("C2H4", "52.4"),
    ("C2H2", "227"),
    ("C6H6", "49.0"),
    ("C8H18", "-250"),
)
_CARBON_DIOXIDE, _LIQUID_WATER = 394, 286


def _signed(text: str) -> str:
    return text.replace("-", "\u2212") if text.startswith("-") else f"+{text}"


def _heat_from_an_equation(rng: Rng) -> Draft:
    equation, heat = rng.choice(_HEATS)
    one = reaction(equation)
    number, given = rng.choice(one.reactants)
    start = f"For the reaction {one.text}, ΔH = \u2212{heat} kJ for the amounts in the equation."
    per_gram = Fraction(heat) / (number * given.molar)
    note = molar_masses(given)
    if rng.chance(1, 2):
        mass = _mass(rng)
        prompt = (
            f"{start} How much heat, in kJ, is released when {mass.text} g of {given.text} reacts "
            f"completely? {note}"
        )
        answer = mass.exact * per_gram

        def verify() -> str:
            extent = mpf(mass.exact) / mpf(given.molar) / number
            agree(answer, extent * mpf(Fraction(heat)))
            return "the heat of a gram of the reactant against the extent of the reaction"

        return quantity(prompt, answer, "kJ", verify)
    wanted = pick(rng, 100, 990, 0) if rng.chance(1, 2) else pick(rng, 100, 990, 1)
    prompt = (
        f"{start} What mass of {given.text}, in grams, must react completely to release "
        f"{wanted.text} kJ of heat? {note}"
    )
    answer = wanted.exact / per_gram

    def verify_mass() -> str:
        extent = mpf(wanted.exact) / mpf(Fraction(heat))
        agree(answer, extent * number * mpf(given.molar))
        return "the heat of a gram of the reactant against the extent of the reaction"

    return quantity(prompt, answer, "g", verify_mass)


def _calorimeter(rng: Rng) -> Draft:
    cold = pick(rng, 150, 250, 1, 5)
    if rng.chance(1, 2):
        formula, name, typical = rng.choice(_FUELS)
        fuel = substance(formula)
        burned = pick(rng, 50, 200, 2)
        water = pick(rng, 200, 900, 0, 10)
        rise = typical * 1000 * _share(rng, 50, 90) * burned.exact / fuel.molar
        warm = rounded(cold.exact + rise / (water.exact * _WATER_HEAT))
        if not 5 <= warm.exact - cold.exact <= 60:
            raise Retry  # a clear rise, and water that stays well below its boiling point
        prompt = (
            f"{burned.text} g of {name}, {fuel.text}, is burned under a vessel that holds "
            f"{water.text} g of water. The water warms from {cold.text} °C to {warm.text} °C. "
            "The specific heat capacity of water is 4.18 J/(g·°C). How much heat does the "
            f"water take up for each mole of {name} that burns, in kJ/mol? {molar_masses(fuel)}"
        )
        heat = water.exact * _WATER_HEAT * (warm.exact - cold.exact) / 1000
        answer = heat * fuel.molar / burned.exact
        if not _TAKEN_UP[0] <= answer / typical <= _TAKEN_UP[1]:
            raise Retry  # as in the experiment: a part of the heat of combustion is lost

        def verify() -> str:
            per_gram = mpf(heat) / mpf(burned.exact)
            agree(answer, per_gram * mpf(fuel.molar))
            return (
                "the heat over the amount of fuel against the heat of a gram times the molar mass"
            )

        return quantity(prompt, answer, "kJ/mol", verify)
    volume = pick(rng, 250, 990, 1, 5)
    strength = pick(rng, 500, 1000, 3, 50)
    amount = strength.exact * volume.exact / 1000
    rise = _NEUTRALISATION * _share(rng, 88, 100) * amount / (2 * volume.exact * _WATER_HEAT)
    warm = rounded(cold.exact + rise)
    prompt = (
        f"{volume.text} mL of hydrochloric acid of concentration {strength.text} mol/L is mixed "
        f"in an insulated cup with {volume.text} mL of a solution of NaOH of the same "
        f"concentration (HCl + NaOH → NaCl + H₂O). The temperature rises from {cold.text} °C to "
        f"{warm.text} °C. Assume that the volumes add and that the cup takes up no heat. Take "
        "the density of the mixture as 1.00 g/mL and its specific heat capacity as "
        "4.18 J/(g·°C). How much heat is released for each mole of water that forms, in kJ/mol?"
    )
    heat = 2 * volume.exact * _WATER_HEAT * (warm.exact - cold.exact) / 1000
    answer = heat / amount
    if not _IN_A_CUP[0] <= answer <= _IN_A_CUP[1]:
        raise Retry

    def verify_cup() -> str:
        joules = mp.quad(
            lambda _: 2 * mpf(volume.exact) * mpf(_WATER_HEAT), [mpf(cold.exact), mpf(warm.exact)]
        )
        agree(answer, joules / 1000 / mpf(amount))
        return "m·c·ΔT over the amount against the heat capacity summed over the rise"

    return quantity(prompt, answer, "kJ/mol", verify_cup)


def _from_formation(rng: Rng) -> Draft:
    formula, formation = rng.choice(_FORMATION)
    fuel = substance(formula)
    carbons, hydrogens = fuel.count("C"), fuel.count("H")
    released = (
        carbons * _CARBON_DIOXIDE + Fraction(hydrogens, 2) * _LIQUID_WATER + Fraction(formation)
    )
    start = (
        f"Standard enthalpies of formation, in kJ/mol: {fuel.text} {_signed(formation)}, "
        f"CO₂ \u2212{_CARBON_DIOXIDE}, liquid H₂O \u2212{_LIQUID_WATER}; that of O₂ is zero. "
        f"{fuel.text} burns completely in oxygen to CO₂ and liquid H₂O."
    )

    def by_the_elements() -> Any:
        """Return the heat of a mole by way of the elements: apart first, then burned."""
        apart = -mpf(Fraction(formation))
        burned = carbons * mpf(-_CARBON_DIOXIDE) + mpf(hydrogens) / 2 * mpf(-_LIQUID_WATER)
        return -(apart + burned)

    asked = rng.choice(("heat", "mass", "mole"))
    if asked == "heat":
        mass = _mass(rng)
        prompt = (
            f"{start} How much heat, in kJ, is released when {mass.text} g of {fuel.text} burns? "
            f"{molar_masses(fuel)}"
        )
        answer = mass.exact / fuel.molar * released

        def verify() -> str:
            agree(answer, mpf(mass.exact) / mpf(fuel.molar) * by_the_elements())
            return "products less reactants against the way through the elements"

        return quantity(prompt, answer, "kJ", verify)
    if asked == "mass":
        wanted = pick(rng, 100, 990, 0) if rng.chance(1, 2) else pick(rng, 100, 990, -1)
        prompt = (
            f"{start} What mass of {fuel.text}, in grams, must burn to release {wanted.text} kJ "
            f"of heat? {molar_masses(fuel)}"
        )
        answer = wanted.exact / released * fuel.molar

        def verify_mass() -> str:
            agree(wanted.exact, mpf(answer) / mpf(fuel.molar) * by_the_elements())
            return "products less reactants against the way through the elements"

        return quantity(prompt, answer, "g", verify_mass)
    prompt = (
        f"{start} How much heat is released for each mole of {fuel.text} that burns, in kJ/mol?"
    )

    def verify_mole() -> str:
        agree(released, by_the_elements())
        return "products less reactants against the way through the elements"

    return quantity(prompt, released, "kJ/mol", verify_mole)


@unit_template(SUBJECT, "reaction_heat")
def reaction_heat(rng: Rng, level: int) -> Draft:
    """Heat of a reaction: from its equation, from a calorimeter, from enthalpies of formation."""
    return (_heat_from_an_equation, _calorimeter, _from_formation)[level - 1](rng)


# --------------------------------------------------------------------------
# Electrolysis
# --------------------------------------------------------------------------

#: Metals that are deposited: the symbol, the charge of the ion, and the density in g/cm³.
_METALS = (
    ("Cu", 2, "8.96"),
    ("Ag", 1, "10.5"),
    ("Ni", 2, "8.90"),
    ("Zn", 2, "7.14"),
    ("Cr", 3, "7.19"),
    ("Au", 3, "19.3"),
    ("Sn", 2, "7.31"),
    ("Co", 2, "8.90"),
)
_CHARGES = {1: "⁺", 2: "²⁺", 3: "³⁺"}
#: Gases at an electrode: the gas, the electrons for a molecule, the half-equation, the electrode.
_ELECTRODE_GASES = (
    ("H₂", 2, "2 H₂O + 2 e⁻ → H₂ + 2 OH⁻", "cathode"),
    ("O₂", 4, "2 H₂O → O₂ + 4 H⁺ + 4 e⁻", "anode"),
    ("Cl₂", 2, "2 Cl⁻ → Cl₂ + 2 e⁻", "anode"),
)
_FARADAY_NOTE = "The Faraday constant is 96485 C/mol"
_ALL_TO_THE_METAL = "Assume that all the charge deposits the metal."
_ALL_TO_THE_GAS = "Assume that all the charge forms the gas."


def _metal(rng: Rng) -> tuple[str, int, str, str, str]:
    """Draw a metal: its symbol, the charge of its ion, the density, and the words."""
    symbol, charge, density = rng.choice(_METALS)
    ion = f"{symbol}{_CHARGES[charge]}"
    electrons = "e⁻" if charge == 1 else f"{charge} e⁻"
    words = (
        f"through a solution that contains {ion} ions, and {NAMES[symbol]} is deposited at the "
        f"cathode ({ion} + {electrons} → {symbol})"
    )
    note = f"{_FARADAY_NOTE}, and the molar mass of {NAMES[symbol]} is {ATOMS[symbol]} g/mol."
    return symbol, charge, density, words, note


def _by_electrons(current: Any, seconds: Any, charge: int, symbol: str) -> Any:
    """Return the mass of a metal from the amount of electrons that passed."""
    electrons = mpf(current) * mpf(seconds) / _FARADAY
    return electrons / charge * mpf(_atom(symbol))


def _deposited_mass(rng: Rng) -> Draft:
    symbol, charge, _, words, note = _metal(rng)
    current = pick(rng, 50, 950, 2, 5)
    minutes = pick(rng, 100, 900, 1, 5)
    prompt = (
        f"A current of {current.text} A flows for {minutes.text} min {words}. "
        f"{_ALL_TO_THE_METAL} What mass of {NAMES[symbol]}, in grams, is deposited? {note}"
    )
    answer = current.exact * minutes.exact * 60 * _atom(symbol) / (charge * _FARADAY)

    def verify() -> str:
        agree(answer, _by_electrons(current.exact, minutes.exact * 60, charge, symbol))
        return "I·t·M/(zF) against the amount of electrons, step by step"

    return quantity(prompt, answer, "g", verify)


def _time_or_current(rng: Rng) -> Draft:
    symbol, charge, _, words, note = _metal(rng)
    mass = pick(rng, 100, 990, 2) if rng.chance(1, 2) else pick(rng, 100, 990, 3)
    charge_needed = mass.exact * charge * _FARADAY / _atom(symbol)
    if rng.chance(1, 2):
        current = pick(rng, 50, 950, 2, 5)
        prompt = (
            f"A current of {current.text} A flows {words}. {_ALL_TO_THE_METAL} For how long, "
            f"in minutes, must the current flow to deposit {mass.text} g of {NAMES[symbol]}? "
            f"{note}"
        )
        answer = charge_needed / current.exact / 60

        def verify() -> str:
            agree(mass.exact, _by_electrons(current.exact, mpf(answer) * 60, charge, symbol))
            return "m·z·F/(M·I) against the mass that this time deposits"

        return quantity(prompt, answer, "min", verify)
    minutes = pick(rng, 100, 900, 1, 5)
    prompt = (
        f"A constant current flows for {minutes.text} min {words}. {_ALL_TO_THE_METAL} What "
        f"current, in amperes, deposits {mass.text} g of {NAMES[symbol]} in this time? {note}"
    )
    answer = charge_needed / (minutes.exact * 60)

    def verify_current() -> str:
        agree(mass.exact, _by_electrons(mpf(answer), minutes.exact * 60, charge, symbol))
        return "m·z·F/(M·t) against the mass that this current deposits"

    return quantity(prompt, answer, "A", verify_current)


def _electrode_gas(rng: Rng, current: Value, minutes: Value) -> Draft:
    passed = current.exact * minutes.exact * 60
    gas, electrons, half, electrode = rng.choice(_ELECTRODE_GASES)
    warmth, pressure, per_mole, state = _state(rng)
    prompt = (
        f"A current of {current.text} A flows for {minutes.text} min through an electrolysis "
        f"cell in which {gas} forms at the {electrode} ({half}). {_ALL_TO_THE_GAS} What volume "
        f"of dry {gas}, in litres, is collected {state}? {_GAS} {_FARADAY_NOTE}."
    )
    answer = passed / (electrons * _FARADAY) * per_mole

    def verify() -> str:
        agree(answer, _litres(mpf(passed) / _FARADAY / electrons, warmth, pressure))
        return "I·t·R·T/(zFp) against the amount of electrons and the root of pV = nRT"

    return quantity(prompt, answer, "L", verify)


#: A plated layer is so many μm thick, from and to: what a plating bath lays down.
_LAYER = (1, 50)


def _gas_or_layer(rng: Rng) -> Draft:
    current = pick(rng, 50, 950, 2, 5)
    minutes = pick(rng, 100, 900, 1, 5)
    if rng.chance(1, 2):
        return _electrode_gas(rng, current, minutes)
    # A plating bath runs at a smaller current than a cell that makes a gas: 0.0500 to 0.950 A.
    current = pick(rng, 50, 950, 3, 5)
    passed = current.exact * minutes.exact * 60
    symbol, charge, density, words, note = _metal(rng)
    area = pick(rng, 200, 990, 1, 5)
    prompt = (
        f"An object with a surface of {area.text} cm² is plated evenly with {NAMES[symbol]}: a "
        f"current of {current.text} A flows for {minutes.text} min {words}. "
        f"{_ALL_TO_THE_METAL} The density of {NAMES[symbol]} is {density} g/cm³. How thick is "
        f"the layer, in μm? {note}"
    )
    mass = passed * _atom(symbol) / (charge * _FARADAY)
    answer = mass / (Fraction(density) * area.exact) * 10000
    if not _LAYER[0] <= answer <= _LAYER[1]:
        raise Retry

    def verify_layer() -> str:
        volume = _by_electrons(current.exact, minutes.exact * 60, charge, symbol) / mpf(
            Fraction(density)
        )
        agree(answer, volume / mpf(area.exact) * 10000)
        return "the mass over density and area against the volume of the metal, step by step"

    return quantity(prompt, answer, "um", verify_layer)


@unit_template(SUBJECT, "electrolysis")
def electrolysis(rng: Rng, level: int) -> Draft:
    """Electrolysis: the mass deposited, the time or the current, a gas or a layer."""
    return (_deposited_mass, _time_or_current, _gas_or_layer)[level - 1](rng)


# --------------------------------------------------------------------------
# First-order decay
# --------------------------------------------------------------------------

_TIMES = (
    ("s", "s", "seconds"),
    ("min", "min", "minutes"),
    ("h", "h", "hours"),
    ("d", "days", "days"),
)


def _decay_root(start: Any, constant: Any, time: Any) -> Any:
    """Return what is left after a time, as the root of ln(N₀/N) = kt."""
    whole, exponent = mpf(start), mpf(constant) * mpf(time)

    def balance(left: Any) -> Any:
        return mp.log(whole / left) - exponent

    low = whole / 2
    while balance(low) < 0:  # halve until the root lies between low and twice low
        low /= 2
    return root(balance, low, 2 * low)


def _what_is_left(rng: Rng) -> Draft:
    _, shown, _ = rng.choice(_TIMES)
    half = pick(rng, 100, 990, 1) if rng.chance(1, 2) else pick(rng, 100, 990, 2)
    after = rounded(_share(rng, 30, 400) * half.exact)
    left = sp.Integer(2) ** (-after.sym / half.sym)
    if rng.chance(1, 2):
        mass = pick(rng, 100, 990, 1)
        prompt = (
            f"A radioactive isotope has a half-life of {half.text} {shown}. A sample contains "
            f"{mass.text} mg of the isotope. What mass of the isotope, in mg, is left after "
            f"{after.text} {shown}?"
        )
        start, wanted = mass, "mg"
    else:
        strength = pick(rng, 100, 990, 3)
        prompt = (
            f"A substance decomposes in a first-order reaction with a half-life of {half.text} "
            f"{shown}. Its concentration is {strength.text} mol/L at the start. What is its "
            f"concentration, in mol/L, after {after.text} {shown}?"
        )
        start, wanted = strength, "mol/L"
    answer = start.sym * left

    def verify() -> str:
        constant = mp.log(2) / mpf(half.sym)
        agree(answer, _decay_root(start.sym, constant, after.sym), 1e-20)
        return "N₀·2^(−t/T) against the root of ln(N₀/N) = kt"

    return quantity(prompt, answer, wanted, verify)


def _from_the_constant(rng: Rng) -> Draft:
    unit, _, plural = rng.choice(_TIMES[:3])
    constant = pick(rng, 100, 990, 4) if rng.chance(1, 2) else pick(rng, 100, 990, 5)
    start = f"A first-order reaction has the rate constant k = {constant.text} {unit}⁻¹."
    asked = rng.choice(("fall", "half", "share"))
    if asked == "half":
        prompt = f"{start} What is the half-life of the reaction, in {plural}?"
        answer = sp.log(2) / constant.sym

        def verify_half() -> str:
            agree(sp.Rational(1, 2), _decay_root(1, constant.sym, answer), 1e-20)
            return "ln 2/k against the share that is left after that time"

        return quantity(prompt, answer, unit, verify_half)
    if asked == "fall":
        high = pick(rng, 100, 990, 3)
        low = rounded(_share(rng, 5, 80) * high.exact)
        prompt = (
            f"{start} How long, in {plural}, does it take for the concentration of the reactant "
            f"to fall from {high.text} mol/L to {low.text} mol/L?"
        )
        answer = sp.log(high.sym / low.sym) / constant.sym

        def verify_fall() -> str:
            agree(low.sym, _decay_root(high.sym, constant.sym, answer), 1e-20)
            return "ln(c₀/c)/k against the concentration that is left after that time"

        return quantity(prompt, answer, unit, verify_fall)
    gone = pick(rng, 200, 950, 1, 5)
    prompt = (
        f"{start} How long, in {plural}, does it take until {gone.text}% of the reactant has "
        "reacted?"
    )
    answer = sp.log(100 / (100 - gone.sym)) / constant.sym

    def verify_share() -> str:
        agree(100 - gone.sym, _decay_root(100, constant.sym, answer), 1e-20)
        return "ln(100/(100 − p))/k against the share that is left after that time"

    return quantity(prompt, answer, unit, verify_share)


def _from_two_measurements(rng: Rng) -> Draft:
    unit, _, plural = rng.choice(_TIMES[:3])
    first = pick(rng, 100, 990, 3)
    early = pick(rng, 50, 300, 1, 5)
    late = rounded(early.exact + rng.randint(100, 900) / Fraction(10))
    second = rounded(_share(rng, 20, 75) * first.exact)
    start = (
        f"In a first-order reaction the concentration of the reactant is {first.text} mol/L "
        f"{early.text} {unit} after the start and {second.text} mol/L {late.text} {unit} after "
        "the start."
    )
    constant = sp.log(first.sym / second.sym) / (late.sym - early.sym)
    asked = rng.choice(("constant", "half", "later"))
    if asked == "constant":
        prompt = f"{start} What is the rate constant of the reaction, in {unit}⁻¹?"

        def verify() -> str:
            found = _decay_root(first.sym, constant, late.sym - early.sym)
            agree(second.sym, found, 1e-20)
            return "ln(c₁/c₂)/Δt against the concentration that this constant gives"

        return quantity(prompt, constant, f"{unit}^-1", verify)
    if asked == "half":
        prompt = f"{start} What is the half-life of the reaction, in {plural}?"
        answer = sp.log(2) / constant

        def verify_half() -> str:
            agree(first.sym / 2, _decay_root(first.sym, constant, answer), 1e-20)
            return "ln 2/k against the concentration that is left after that time"

        return quantity(prompt, answer, unit, verify_half)
    third = rounded(_share(rng, 20, 75) * second.exact)
    prompt = (
        f"{start} How long after the start, in {plural}, is the concentration {third.text} mol/L?"
    )
    answer = late.sym + sp.log(second.sym / third.sym) / constant

    def verify_later() -> str:
        agree(third.sym, _decay_root(second.sym, constant, answer - late.sym), 1e-20)
        return "the time from ln(c₂/c₃)/k against the concentration that is left at that time"

    return quantity(prompt, answer, unit, verify_later)


@unit_template(SUBJECT, "first_order_decay")
def first_order_decay(rng: Rng, level: int) -> Draft:
    """First-order decay: what is left, times from the rate constant, two measurements."""
    return (_what_is_left, _from_the_constant, _from_two_measurements)[level - 1](rng)


# --------------------------------------------------------------------------
# Weak acids
# --------------------------------------------------------------------------

_EXACTLY = (
    "Solve the equation of the equilibrium without approximating, and neglect the "
    "self-ionisation of water."
)


def _constant(rng: Rng) -> Value:
    """Draw a dissociation constant from 1.00e-5 to 9.90e-3."""
    return scientific(rng.randint(10, 99) * 10, rng.choice((-5, -4, -3)))


def _strength_for(rng: Rng, constant: Value) -> Value:
    """Draw a concentration at which the usual approximation is clearly off.

    Raises:
        Retry: the solution would be stronger than 1.00 mol/L.
    """
    strength = rounded(constant.exact / Fraction(rng.randint(3, 200), 1000))
    if strength.exact > _STRONGEST_SOLUTION:
        raise Retry
    return strength


def _dissociated(constant: Any, strength: Any, salt: Any = 0) -> Any:
    """Return the concentration of the ions that a weak acid or base gives, exactly."""
    sum_ = constant + salt
    return (-sum_ + sp.sqrt(sum_**2 + 4 * constant * strength)) / 2


def _equilibrium_root(constant: Any, strength: Any, salt: Any = 0) -> Any:
    """Return the same concentration as the root of the equation of the equilibrium."""
    k, c, s = mpf(constant), mpf(strength), mpf(salt)
    return root(lambda x: x * (s + x) - k * (c - x), 0, c)


def _hydrogen_ions(rng: Rng) -> Draft:
    constant = _constant(rng)
    strength = _strength_for(rng, constant)
    prompt = (
        f"A weak monoprotic acid HA has the dissociation constant Ka = {constant.text}, with "
        f"concentrations in mol/L. What is the concentration of H⁺ ions, in mol/L, in a solution "
        f"of the acid of concentration {strength.text} mol/L? {_EXACTLY}"
    )
    answer = _dissociated(constant.sym, strength.sym)

    def verify() -> str:
        agree(answer, _equilibrium_root(constant.sym, strength.sym), 1e-20)
        return "the formula for the quadratic equation against the root of x² = K(c − x)"

    return quantity(prompt, answer, "mol/L", verify)


def _base_or_rest(rng: Rng) -> Draft:
    constant = _constant(rng)
    strength = _strength_for(rng, constant)
    ions = _dissociated(constant.sym, strength.sym)
    if rng.chance(1, 2):
        prompt = (
            f"A weak base B reacts with water, B + H₂O ⇌ BH⁺ + OH⁻, with the constant "
            f"Kb = {constant.text}, with concentrations in mol/L. What is the concentration of "
            f"OH⁻ ions, in mol/L, in a solution of the base of concentration {strength.text} "
            f"mol/L? {_EXACTLY}"
        )
        answer = ions
    else:
        prompt = (
            f"A weak monoprotic acid HA has the dissociation constant Ka = {constant.text}, with "
            f"concentrations in mol/L. What is the concentration of the undissociated acid HA, in "
            f"mol/L, at equilibrium in a solution of the acid of concentration {strength.text} "
            f"mol/L? {_EXACTLY}"
        )
        answer = strength.sym - ions

    def verify() -> str:
        found = _equilibrium_root(constant.sym, strength.sym)
        agree(answer, found if answer is ions else mpf(strength.sym) - found, 1e-20)
        return "the formula for the quadratic equation against the root of x² = K(c − x)"

    return quantity(prompt, answer, "mol/L", verify)


def _salt_or_dilution(rng: Rng) -> Draft:
    constant = _constant(rng)
    if rng.chance(1, 2):
        strength = _strength_for(rng, constant)
        salt = rounded(_share(rng, 5, 60) * strength.exact)
        answer = _dissociated(constant.sym, strength.sym, salt.sym)
        rough = constant.sym * strength.sym / salt.sym
        if abs(mpf(rough) / mpf(answer) - 1) < mp.mpf("0.03"):
            raise Retry  # the usual approximation must be clearly off
        prompt = (
            f"A solution is made by dissolving {strength.text} mol of a weak monoprotic acid HA "
            f"and {salt.text} mol of its sodium salt NaA, which dissociates fully, in water to "
            "give 1.00 L of solution. The dissociation constant of the acid is "
            f"Ka = {constant.text}, with concentrations in mol/L. What is the concentration of "
            f"H⁺ ions, in mol/L, in this solution? {_EXACTLY}"
        )

        def verify() -> str:
            agree(answer, _equilibrium_root(constant.sym, strength.sym, salt.sym), 1e-20)
            return "the formula for the quadratic equation against the root of x(s + x) = K(c − x)"

        return quantity(prompt, answer, "mol/L", verify)
    taken = pick(rng, 100, 500, 1, 5)
    total = pick(rng, 100, 950, 0, 50)
    stock = rounded(_strength_for(rng, constant).exact * total.exact / taken.exact)
    if stock.exact > _STRONGEST_SOLUTION:
        raise Retry
    diluted = stock.sym * taken.sym / total.sym
    prompt = (
        f"{taken.text} mL of a solution of a weak monoprotic acid HA of concentration "
        f"{stock.text} mol/L is diluted with water to {total.text} mL. The dissociation constant "
        f"of the acid is Ka = {constant.text}, with concentrations in mol/L. What is the "
        f"concentration of H⁺ ions, in mol/L, in the diluted solution? {_EXACTLY}"
    )
    answer = _dissociated(constant.sym, diluted)

    def verify_diluted() -> str:
        agree(answer, _equilibrium_root(constant.sym, diluted), 1e-20)
        return "the formula for the quadratic equation against the root of x² = K(c − x)"

    return quantity(prompt, answer, "mol/L", verify_diluted)


@unit_template(SUBJECT, "weak_acid")
def weak_acid(rng: Rng, level: int) -> Draft:
    """A weak acid or base, solved exactly: its ions, what is left, a salt or a dilution."""
    return (_hydrogen_ions, _base_or_rest, _salt_or_dilution)[level - 1](rng)
