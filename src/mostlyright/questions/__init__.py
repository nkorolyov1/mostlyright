"""Question templates, grouped by subject."""

from . import (  # ruff: ignore[unused-import]
    algebra,
    differential,
    geometry,
    harder,
    integral,
    multivariable,
    precalculus,
    series,
    units,
)
from .base import (
    GENERATOR_VERSION,
    GEOMETRY_GENERATOR_VERSION,
    GEOMETRY_TEMPLATES,
    HARDER_GENERATOR_VERSION,
    HARDER_TEMPLATES,
    LEVELS,
    SUBJECTS,
    TEMPLATE_SETS,
    TEMPLATES,
    UNIT_TEMPLATES,
    UNITS_GENERATOR_VERSION,
    Question,
    make_question,
    subjects_of,
    wrong_answers,
)

__all__ = [
    "GENERATOR_VERSION",
    "GEOMETRY_GENERATOR_VERSION",
    "GEOMETRY_TEMPLATES",
    "HARDER_GENERATOR_VERSION",
    "HARDER_TEMPLATES",
    "LEVELS",
    "SUBJECTS",
    "TEMPLATES",
    "TEMPLATE_SETS",
    "UNITS_GENERATOR_VERSION",
    "UNIT_TEMPLATES",
    "Question",
    "make_question",
    "subjects_of",
    "wrong_answers",
]
