"""Question templates, grouped by subject."""

from . import (  # ruff: ignore[unused-import]
    algebra,
    differential,
    harder,
    integral,
    multivariable,
    precalculus,
    series,
)
from .base import (
    GENERATOR_VERSION,
    HARDER_GENERATOR_VERSION,
    HARDER_TEMPLATES,
    LEVELS,
    SUBJECTS,
    TEMPLATE_SETS,
    TEMPLATES,
    Question,
    make_question,
    wrong_answers,
)

__all__ = [
    "GENERATOR_VERSION",
    "HARDER_GENERATOR_VERSION",
    "HARDER_TEMPLATES",
    "LEVELS",
    "SUBJECTS",
    "TEMPLATES",
    "TEMPLATE_SETS",
    "Question",
    "make_question",
    "wrong_answers",
]
