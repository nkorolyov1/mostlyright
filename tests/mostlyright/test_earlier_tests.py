"""The paragraph on earlier tests of the page Method agrees with section 9 of the method document."""

from __future__ import annotations

import re
from html import unescape
from pathlib import Path

import pytest

from mostlyright import site as site_module
from mostlyright.site import EARLIER

DOCUMENT = Path(__file__).resolve().parents[2] / "docs" / "METHOD.md"
CODE = "https://example.org/code"


@pytest.fixture(scope="module")
def section() -> str:
    text = DOCUMENT.read_text(encoding="utf-8")
    found = text[text.index("## 9. Relation to earlier tests") : text.index("## 10. ")]
    return " ".join(found.split())


def test_every_test_that_the_page_names_is_described_in_the_document(section: str) -> None:
    names = {name for _, tests in EARLIER for name in tests}
    # The document gives the authors and the number at arXiv of each, once.
    described = set(re.findall(r"([\w-]+) \([^()]+ et al\., arXiv:\d{4}\.\d{5}\)", section))
    assert names == described
    page = unescape(re.sub(r"<[^>]+>", "", site_module._earlier(None)))
    assert all(name in page for name in names)
    assert f"describes the {len(names)} tests" in page


def test_the_page_claims_neither_to_be_the_first_nor_a_part_of_others(section: str) -> None:
    page = unescape(re.sub(r"<[^>]+>", "", site_module._earlier(CODE)))
    assert page.startswith("Earlier tests have parts of what this guide does: ")
    assert page.endswith("None of these projects has any part in this guide.")
    for text in (page, section):
        assert not re.search(r"\b(?:the first|only guide|nobody|no other)\b", text)


def test_the_link_leads_to_the_section_of_the_document() -> None:
    [address] = re.findall(r'href="([^"]+)"', site_module._earlier(CODE))
    assert address == f"{CODE}/blob/HEAD/docs/METHOD.md#9-relation-to-earlier-tests"
    # The address of a heading at GitHub: small letters, hyphens for spaces, no full stops.
    heading = "9. Relation to earlier tests"
    assert f"\n## {heading}\n" in DOCUMENT.read_text(encoding="utf-8")
    assert address.partition("#")[2] == heading.lower().replace(".", "").replace(" ", "-")
    assert "href" not in site_module._earlier(None)
