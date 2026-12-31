"""Mostly Right: how often AI models answer course questions correctly, by subject."""

#: The version of the program.  pyproject.toml says the same; a test compares the two.
__version__ = "0.2.0.dev0"

from .claude_code import ClaudeCode
from .tasks import (
    answer_check,
    mostlyright,
    mostlyright_graphs,
    mostlyright_pictures,
    mostlyright_suggestion,
    suggestion_check,
)

__all__ = [
    "ClaudeCode",
    "answer_check",
    "mostlyright",
    "mostlyright_graphs",
    "mostlyright_pictures",
    "mostlyright_suggestion",
    "suggestion_check",
]
