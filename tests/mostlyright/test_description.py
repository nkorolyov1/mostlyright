"""What search engines and link previews say of the main page: every subject that has an answer.

The reports hold counts that are made up here, one model in each set of questions.
"""

from __future__ import annotations

import json
import re
from dataclasses import replace
from html import escape
from pathlib import Path

import pytest

from mostlyright.page import Site, main_description, render_page
from mostlyright.questions import SUBJECTS
from mostlyright.report import Report

from .test_found import _report, _run, _way

SAID = "How often AI models answer course questions right, wrong or not at all"
CHECKED = "Every answer is checked by computation, and every reply is published."
#: The subjects of the questions of the guide, and those of its sets on other subjects.
MATHEMATICS = tuple(SUBJECTS)[:6]
UNITS, GEOMETRY, STATISTICS = (tuple(SUBJECTS)[start : start + 2] for start in (6, 8, 10))


@pytest.fixture
def plain(tmp_path: Path) -> Report:
    return _report(tmp_path, _run("groq/b"))


def _asked(plain: Report, *subjects: str, answered: tuple[str, ...] | None = None) -> Report:
    """Return a report on these subjects; `answered` are the ones with an answer, or all."""
    (model,) = plain.models
    found = subjects if answered is None else answered
    return replace(
        plain,
        subjects=[{"key": key, "name": SUBJECTS[key], "questions": 120} for key in subjects],
        models=[replace(model, subjects={key: _way(0) for key in found})],
    )


def test_the_description_names_every_subject_of_every_set_in_one_short_sentence(
    plain: Report,
) -> None:
    report = replace(
        _asked(plain, *MATHEMATICS),
        units=_asked(plain, *UNITS),
        geometry=_asked(plain, *GEOMETRY),
        statistics=_asked(plain, *STATISTICS),
        # These two ask the subjects of the guide again and add none.
        harder=_asked(plain, *MATHEMATICS),
        second=_asked(plain, *MATHEMATICS),
    )
    described = main_description(report)
    assert described == (
        "How often AI models answer course questions right or wrong, in precalculus, algebra, "
        "calculus, series, physics, chemistry, geometry, probability and statistics."
    )
    assert len(described) <= 160
    # Each subject that the program has is in it, by the last word or the first of its name.
    for name in SUBJECTS.values():
        words = name.lower().split()
        assert words[0] in described or words[-1] in described, name


def test_the_description_says_more_where_there_is_room(plain: Report) -> None:
    # One subject: how the answers are checked too, and the subject under its full name.
    assert main_description(_asked(plain, "algebra")) == f"{SAID}, in algebra. {CHECKED}"
    # Full names while they fit, then one word for each kind of subject.
    assert main_description(_asked(plain, "algebra", "integral_calc", "plane_geometry")) == (
        f"{SAID}, in algebra, integral calculus and plane geometry."
    )
    assert main_description(_asked(plain, *MATHEMATICS)) == (
        f"{SAID}, in precalculus, algebra, calculus and series."
    )


def test_a_subject_without_an_answer_is_not_in_the_description(plain: Report) -> None:
    begun = replace(
        _asked(plain, *MATHEMATICS, answered=("algebra",)),
        units=_asked(plain, *UNITS, answered=("chemistry",)),
        geometry=_asked(plain, *GEOMETRY, answered=()),
    )
    assert main_description(begun) == f"{SAID}, in algebra and chemistry."
    # A model that has only begun a subject has no answer in it yet.
    none = replace(_way(0), scored=0, complete=False)
    (model,) = begun.models
    subjects = {**model.subjects, "sequences_series": none}
    waiting = replace(begun, models=[replace(model, subjects=subjects)])
    assert main_description(waiting) == main_description(begun)
    # An answer to a harder question is an answer in its subject.
    harder = replace(begun, harder=_asked(plain, *MATHEMATICS, answered=("integral_calc",)))
    assert main_description(harder) == f"{SAID}, in algebra, integral calculus and chemistry."
    # Without an answer anywhere it names no subject.
    empty = _asked(plain, *MATHEMATICS, answered=())
    assert main_description(empty) == f"{SAID}. {CHECKED}"


def test_the_preview_of_a_link_always_says_how_the_answers_are_checked(plain: Report) -> None:
    for subjects in ((), ("algebra",), ("algebra", "integral_calc"), MATHEMATICS):
        report = _asked(plain, *subjects) if subjects else _asked(plain, "algebra", answered=())
        short, preview = main_description(report), main_description(report, preview=True)
        # It is the short text, with the sentence at its end where that had no room for it.
        assert preview.startswith(short) and preview.endswith(f". {CHECKED}")
        assert preview.count(CHECKED) == 1
        assert preview in (short, f"{short} {CHECKED}")


def test_the_main_page_carries_its_description(plain: Report) -> None:
    described = escape(main_description(plain), quote=True)
    assert described == f"{SAID}, in algebra and integral calculus."
    page = render_page(plain, site=Site("https://example.org/guide/"))
    assert f'<meta name="description" content="{described}">' in page
    # The preview of a link to it, and its record, have room for more.
    preview = f"{described} {CHECKED}"
    assert f'<meta property="og:description" content="{preview}">' in page
    [record] = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page)
    assert json.loads(record)["description"] == preview
