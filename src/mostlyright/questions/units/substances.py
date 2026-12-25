"""Substances and reactions for the chemistry questions.

A formula is typed in plain signs, such as ``Al2(SO4)3`` or ``CuSO4*5H2O``, and
shown with subscripts.  The molar masses of the elements have three significant
figures, and a question states those that its answer depends on.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction

from .tools import subscripts

#: The molar masses of the elements in g/mol, as the questions state them.
ATOMS: dict[str, str] = {
    "H": "1.01",
    "He": "4.00",
    "C": "12.0",
    "N": "14.0",
    "O": "16.0",
    "Ne": "20.2",
    "Na": "23.0",
    "Mg": "24.3",
    "Al": "27.0",
    "Si": "28.1",
    "P": "31.0",
    "S": "32.1",
    "Cl": "35.5",
    "Ar": "39.9",
    "K": "39.1",
    "Ca": "40.1",
    "Ti": "47.9",
    "Cr": "52.0",
    "Mn": "54.9",
    "Fe": "55.8",
    "Co": "58.9",
    "Ni": "58.7",
    "Cu": "63.5",
    "Zn": "65.4",
    "Br": "79.9",
    "Ag": "108",
    "Sn": "119",
    "I": "127",
    "Ba": "137",
    "Au": "197",
    "Pb": "207",
}
#: The names of the elements that a question names.
NAMES: dict[str, str] = {
    "H": "hydrogen",
    "C": "carbon",
    "N": "nitrogen",
    "O": "oxygen",
    "Na": "sodium",
    "Mg": "magnesium",
    "Al": "aluminium",
    "Si": "silicon",
    "P": "phosphorus",
    "S": "sulfur",
    "Cl": "chlorine",
    "K": "potassium",
    "Ca": "calcium",
    "Ti": "titanium",
    "Cr": "chromium",
    "Mn": "manganese",
    "Fe": "iron",
    "Co": "cobalt",
    "Ni": "nickel",
    "Cu": "copper",
    "Zn": "zinc",
    "Br": "bromine",
    "Ag": "silver",
    "Sn": "tin",
    "I": "iodine",
    "Ba": "barium",
    "Au": "gold",
    "Pb": "lead",
}

_PART = re.compile(r"([A-Z][a-z]?)(\d*)|(\()|\)(\d*)")


def _count(part: str) -> dict[str, int]:
    """Count the atoms of a formula without a hydrate part."""
    stack: list[dict[str, int]] = [{}]
    position = 0
    for match in _PART.finditer(part):
        if match.start() != position:
            raise ValueError(f"the formula {part} cannot be read")
        position = match.end()
        element, number, opens, closes = match.groups()
        if element:
            if element not in ATOMS:
                raise ValueError(f"the element {element} has no molar mass here")
            stack[-1][element] = stack[-1].get(element, 0) + int(number or 1)
        elif opens:
            stack.append({})
        else:
            if len(stack) < 2:
                raise ValueError(f"the formula {part} closes a bracket that is not open")
            inner = stack.pop()
            for name, count in inner.items():
                stack[-1][name] = stack[-1].get(name, 0) + count * int(closes or 1)
    if position != len(part) or len(stack) != 1:
        raise ValueError(f"the formula {part} cannot be read")
    return stack[0]


@dataclass(frozen=True, slots=True)
class Substance:
    """A substance: its formula as typed, and its atoms in the order in which they appear."""

    formula: str
    atoms: tuple[tuple[str, int], ...]

    @property
    def text(self) -> str:
        """Return the formula as a question shows it: Al₂(SO₄)₃, CuSO₄·5H₂O."""
        parts = []
        for part in self.formula.split("*"):
            lead = re.match(r"\d*", part)
            head = lead.group(0) if lead else ""
            parts.append(head + subscripts(part[len(head) :]))
        return "·".join(parts)

    @property
    def molar(self) -> Fraction:
        """Return the molar mass in g/mol, from the molar masses of the elements."""
        return sum((Fraction(ATOMS[name]) * count for name, count in self.atoms), Fraction(0))

    def count(self, element: str) -> int:
        """Return the number of atoms of an element in the formula."""
        return dict(self.atoms).get(element, 0)


def substance(formula: str) -> Substance:
    """Read a formula such as ``Al2(SO4)3`` or ``CuSO4*5H2O``.

    Raises:
        ValueError: the formula cannot be read, or names an element without a molar mass.
    """
    atoms: dict[str, int] = {}
    for part in formula.split("*"):
        lead = re.match(r"\d*", part)
        times = int(lead.group(0)) if lead and lead.group(0) else 1
        for name, count in _count(part[len(lead.group(0)) if lead else 0 :]).items():
            atoms[name] = atoms.get(name, 0) + times * count
    return Substance(formula, tuple(atoms.items()))


def molar_masses(*substances: Substance) -> str:
    """Return the sentence that states the molar masses of the elements of some substances."""
    elements: list[str] = []
    for one in substances:
        elements.extend(name for name, _ in one.atoms if name not in elements)
    listed = ", ".join(f"{name} {ATOMS[name]}" for name in elements)
    return f"Molar masses in g/mol: {listed}."


@dataclass(frozen=True, slots=True)
class Reaction:
    """A balanced reaction: its substances with their numbers in the equation."""

    reactants: tuple[tuple[int, Substance], ...]
    products: tuple[tuple[int, Substance], ...]

    @property
    def text(self) -> str:
        """Return the equation as a question shows it: 2 Al + Fe₂O₃ → Al₂O₃ + 2 Fe."""

        def side(terms: tuple[tuple[int, Substance], ...]) -> str:
            return " + ".join(
                f"{number} {one.text}" if number > 1 else one.text for number, one in terms
            )

        return f"{side(self.reactants)} → {side(self.products)}"

    @property
    def substances(self) -> tuple[Substance, ...]:
        """Return all the substances of the equation, the reactants first."""
        return tuple(one for _, one in (*self.reactants, *self.products))

    def number(self, formula: str) -> int:
        """Return the number of a substance in the equation.

        Raises:
            KeyError: the substance is not in the equation.
        """
        for number, one in (*self.reactants, *self.products):
            if one.formula == formula:
                return number
        raise KeyError(formula)

    def find(self, formula: str) -> Substance:
        """Return a substance of the equation by its formula as typed.

        Raises:
            KeyError: the substance is not in the equation.
        """
        for one in self.substances:
            if one.formula == formula:
                return one
        raise KeyError(formula)


def _side(text: str) -> tuple[tuple[int, Substance], ...]:
    terms = []
    for term in text.split(" + "):
        number, _, formula = term.strip().rpartition(" ")
        terms.append((int(number or 1), substance(formula)))
    return tuple(terms)


def _atoms(terms: tuple[tuple[int, Substance], ...]) -> dict[str, int]:
    total: dict[str, int] = {}
    for number, one in terms:
        for name, count in one.atoms:
            total[name] = total.get(name, 0) + number * count
    return total


def reaction(equation: str) -> Reaction:
    """Read an equation such as ``2 Al + Fe2O3 -> Al2O3 + 2 Fe``.

    Raises:
        ValueError: the equation is not balanced.
    """
    left, _, right = equation.partition(" -> ")
    found = Reaction(_side(left), _side(right))
    if _atoms(found.reactants) != _atoms(found.products):
        raise ValueError(f"the equation {equation} is not balanced")
    return found
