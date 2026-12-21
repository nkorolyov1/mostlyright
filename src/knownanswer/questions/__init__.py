"""Question templates, grouped by subject."""

from . import (  # ruff: ignore[unused-import]
    algebra,
    differential,
    integral,
    multivariable,
    precalculus,
    series,
)
from .base import (
    GENERATOR_VERSION,
    LEVELS,
    SUBJECTS,
    TEMPLATES,
    Question,
    make_question,
    wrong_answers,
)

__all__ = [
    "GENERATOR_VERSION",
    "LEVELS",
    "SUBJECTS",
    "TEMPLATES",
    "Question",
    "make_question",
    "wrong_answers",
]
