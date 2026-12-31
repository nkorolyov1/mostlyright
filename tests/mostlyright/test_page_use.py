"""The pages for readers with a phone, a keyboard, a screen reader or a sheet of paper.

A chart gives nothing that its table does not give, a copy button says what it did, and a page
tells the programs that read it who made it, of which day it is and where the feed is.
"""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from html import escape, unescape
from pathlib import Path
from xml.etree import ElementTree

import pytest
from inspect_ai import eval as run_eval
from inspect_ai.model import get_model

from mostlyright import mostlyright
from mostlyright.cli import main
from mostlyright.daily import build_daily
from mostlyright.edition import load_edition
from mostlyright.inner_style import VERIFY_STYLE
from mostlyright.naming import NAME
from mostlyright.page import (
    COPY_SCRIPT,
    Site,
    addressed,
    document,
    feed_tag,
    render_feed,
    render_page,
)
from mostlyright.report import Report, collect, read_parts, utc_day
from mostlyright.simulate import PROFILES, responder
from mostlyright.site import MISSING, missing_page, render_site

ROOT = Path(__file__).resolve().parents[2]
ADDRESS = "https://example.org/"
ATOM = "{http://www.w3.org/2005/Atom}"


@pytest.fixture(scope="module")
def site_logs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One simulated model on the integral questions of the pilot edition, some answered wrongly."""
    folder = tmp_path_factory.mktemp("use")
    profile = PROFILES["weak-integrals"]
    model = get_model(
        profile.model, custom_outputs=responder(profile, load_edition("pilot")), memoize=False
    )
    log = run_eval(
        mostlyright(edition="pilot", subjects="integral_calc"),
        model=model,
        log_dir=str(folder),
        display="none",
    )[0]
    assert log.status == "success"
    return folder


@pytest.fixture(scope="module")
def report(site_logs: Path) -> Report:
    return collect(site_logs)


def _daily(logs: Path, report: Report):  # type: ignore[no-untyped-def]
    parts = read_parts(logs)
    day = date.fromisoformat(utc_day(parts[0][0].created)) + timedelta(days=1)
    return build_daily(parts[0], report, today=day.isoformat(), edition=load_edition("pilot"))


@pytest.fixture(scope="module")
def pages(site_logs: Path, report: Report) -> dict[str, str]:
    """Every page of a site with an address, by its file."""
    daily = _daily(site_logs, report)
    site = Site(ADDRESS)
    found = render_site(report, daily, site=site, author="A. Person")
    first = render_page(report, daily=daily, feed_link="feed.xml", site=site, author="A. Person")
    return {"index.html": first, **found}


def test_a_chart_gives_no_number_that_its_table_does_not_give(pages: dict[str, str]) -> None:
    seen = 0
    for name, page in pages.items():
        tables = " ".join(re.findall(r"<table.*?</table>", page, re.DOTALL))
        text = unescape(re.sub(r"<[^>]+>", " ", tables))
        for tip in re.findall(r'data-tip="([^"]*)"', page):
            lines = json.loads(unescape(tip))
            for number in re.findall(r"\d[\d.,\u2013]*%|\d[\d,]* of [\d,]+", " ".join(lines)):
                assert number in text, (name, number)
                seen += 1
            # The counts of a bar stand in brackets there, and in the table with their total.
            for count in re.findall(r"\((\d[\d,]*)\)", " ".join(lines)):
                assert f"{count} of " in text, (name, count)
    assert seen


def test_no_row_of_a_chart_takes_a_stop_of_the_tab_key(pages: dict[str, str]) -> None:
    charts = [
        tag
        for page in pages.values()
        for tag in re.findall(r"<[a-z]+ [^>]*>", page)
        if "data-tip=" in tag
    ]
    assert charts and not any("tabindex" in tag for tag in charts)
    # A reader who hears the page still gets the numbers of each.
    assert all('role="img"' in tag and re.search(r'aria-label="[^"]+"', tag) for tag in charts)


def test_a_finished_run_has_its_counts_under_its_shares(pages: dict[str, str]) -> None:
    [table] = re.findall(
        r'<table class="tally">.*?</table>', pages["subjects/integral_calc/index.html"], re.DOTALL
    )
    cells = re.findall(r'<td class="num">(.*?)</td>', table)
    shares = [cell for cell in cells if "%" in cell and "cell-note" in cell]
    assert shares
    for cell in shares:
        share, count, total = re.fullmatch(  # type: ignore[union-attr]
            r'([\d.]+)%<span class="cell-note">([\d,]+) of ([\d,]+)</span>', cell
        ).groups()
        told = 100 * int(count.replace(",", "")) / int(total.replace(",", ""))
        assert float(share) == pytest.approx(told, abs=0.051)


def test_every_page_names_its_author_its_day_and_the_feed(
    pages: dict[str, str], site_logs: Path, report: Report
) -> None:
    [day] = {
        found
        for page in pages.values()
        for found in re.findall(r'<meta name="dc.date" content="([^"]*)">', page)
    }
    # It is the day that the page Cite names in words.
    assert date.fromisoformat(day) == date.fromisoformat(_daily(site_logs, report).today)
    for name, page in pages.items():
        head = page[: page.index("<style>")]
        assert head.count('<meta name="author" content="A. Person">') == 1, name
        assert head.count(f'<meta name="dc.date" content="{day}">') == 1, name
        up = "../" * name.count("/")
        assert head.count(feed_tag(up)) == 1 and page.count("application/atom+xml") == 1, name
        assert f'href="{up}feed.xml">' in feed_tag(up)


def test_a_page_without_an_author_or_a_feed_names_neither() -> None:
    page = document("T", "")
    plain = addressed(page, ADDRESS, "a/index.html")
    assert not any(word in plain for word in ('name="author"', "dc.date", "atom+xml"))
    full = addressed(page, ADDRESS, "a/index.html", author='A "B" <C>', day="2026-12-31", feed=True)
    assert '<meta name="author" content="A &quot;B&quot; &lt;C&gt;">' in full
    # Without a public address the head of a page stays as it is.
    assert addressed(page, None, "a/index.html", author="A", day="2026-12-31", feed=True) == page


def test_the_feed_has_whole_addresses_and_the_newest_change_first(
    site_logs: Path, report: Report
) -> None:
    daily = _daily(site_logs, report)
    plain = ElementTree.fromstring(render_feed(report, daily))
    feed = ElementTree.fromstring(render_feed(report, daily, address=ADDRESS))
    entries = feed.findall(f"{ATOM}entry")
    assert len(entries) == len(daily.events) and entries
    assert all(link.get("href", "").startswith(ADDRESS) for link in feed.iter(f"{ATOM}link"))
    [own] = [link.get("href") for link in feed.findall(f"{ATOM}link") if link.get("rel") == "self"]
    assert own == f"{ADDRESS}feed.xml"
    times = [entry.findtext(f"{ATOM}updated") for entry in entries]
    assert times == sorted(times, reverse=True)
    # A change in one subject leads to the page of that subject, any other to the main page.
    for entry in entries:
        terms = [found.get("term") for found in entry.findall(f"{ATOM}category")]
        [link] = entry.findall(f"{ATOM}link")
        where = f"subjects/{terms[0]}/" if len(terms) == 1 else ""
        assert link.get("href") == f"{ADDRESS}{where}"
    # Without an address the links stay relative, and the names of the entries are the same.
    assert {link.get("href") for link in plain.iter(f"{ATOM}link")} == {"./", "feed.xml"}
    names = [[found.text for found in tree.iter(f"{ATOM}id")] for tree in (plain, feed)]
    assert names[0] == names[1]


def test_the_description_of_a_page_about_a_subject_names_the_subject(
    pages: dict[str, str],
) -> None:
    about = {
        name: unescape(re.findall(r'<meta name="description" content="([^"]*)">', page)[0])
        for name, page in pages.items()
    }
    assert about["subjects/integral_calc/index.html"].startswith("How often ")
    named = [
        name
        for name in about
        if name.startswith(("subjects/", "questions/all/", "questions/pilot/"))
        and name.count("/") < 5
    ]
    assert len(named) > 3
    for name, words in about.items():
        assert "this subject" not in words and "this topic" not in words, (name, words)
    assert "in Integral calculus" in about["subjects/integral_calc/index.html"]
    assert "in Integral calculus" in about["subjects/integral_calc/practice/index.html"]


def test_the_copy_script_says_what_it_did() -> None:
    assert COPY_SCRIPT.count('setAttribute("role", "status")') == 1
    assert 'say("Copied")' in COPY_SCRIPT
    # No key is named: it is another one on another computer.
    assert 'say("The text is selected. Copy it from here.")' in COPY_SCRIPT
    assert "Ctrl" not in COPY_SCRIPT


def test_a_wrong_address_leads_to_a_page_of_the_guide(site_logs: Path, tmp_path: Path) -> None:
    page = missing_page(Site(ADDRESS), code_link="https://example.org/code")
    assert "<h1>This page does not exist</h1>" in page
    assert '<meta name="robots" content="noindex">' in page
    # The page is shown under any address, so every way starts at the top of the site.
    ways = re.findall(r'(?:href|src)="([^"#]+)"|url\("?([^)"]+)', page)
    found = [one or other for one, other in ways if not (one or other).startswith("data:")]
    assert found and all(way.startswith(("/", "https://")) for way in found), found
    assert "canonical" not in page and "dc.date" not in page
    # The link that jumps over the menu leads to something, and the foot names the code.
    text = page.split('<main id="content"')[1].split("</main>")[0]
    assert 'The results are on the <a href="/">main page</a>.' in text
    assert 'href="https://example.org/code"' in page.split('<footer class="foot"')[1]
    out = tmp_path / "site"
    today = _daily(site_logs, collect(site_logs)).today
    arguments = ["report", str(site_logs), "--out", str(out), "--today", today, "--address"]
    assert main([*arguments, ADDRESS]) == 0
    assert (out / MISSING).read_text(encoding="utf-8") == missing_page(Site(ADDRESS))
    assert MISSING not in (out / "sitemap.xml").read_text(encoding="utf-8")
    robots = (out / "robots.txt").read_text(encoding="utf-8")
    assert robots.endswith(f"\nSitemap: {ADDRESS}sitemap.xml\n")


def test_the_example_of_a_web_server_shows_the_page_for_a_wrong_address() -> None:
    server = (ROOT / "deploy" / "Caddyfile.example").read_text(encoding="utf-8")
    [block] = re.findall(r"\n    handle_errors 404 \{\n(.*?)\n    \}\n", server, re.DOTALL)
    assert [line.strip() for line in block.splitlines()] == [
        f"rewrite * /{MISSING}",
        'header Content-Type "text/html; charset=utf-8"',
        "file_server",
    ]


def test_a_guide_in_a_folder_of_another_site_has_no_such_page(
    site_logs: Path, tmp_path: Path
) -> None:
    out = tmp_path / "site"
    address = f"{ADDRESS}guide/"
    assert main(["report", str(site_logs), "--out", str(out), "--address", address]) == 0
    assert (out / "index.html").is_file() and not (out / MISSING).exists()


def test_on_paper_no_table_is_cut_and_no_button_is_printed() -> None:
    """The look of a printed page was read on paper; this keeps the rules that make it."""
    style = document("T", "", layout="inner")
    paper = style[style.index("/* On paper nothing is cut off") :]
    for rule in (
        ".scroll,.card-scroll,.exercise,.sheet-task,.where p,.reveal .right{overflow:visible}",
        "print-color-adjust:exact",
        ".guide details:not([open])>summary{display:none}",
        # The row of a second effort names its model again: it can stand on the next sheet.
        ".guide tr.again>th .who{position:static;width:auto;height:auto;overflow:visible;",
        # An upright sheet has smaller type, and its cells may take several lines.
        "@media print and (max-width:50rem){\n  html{font-size:80%}",
        "  .guide .scroll>table :is(th,td){white-space:normal;min-width:0;max-width:none;",
        # A share of 100% keeps its mark beside it, also in the column with the shortest name.
        "  .guide .card:not(.card-one) td{min-width:5.25rem}",
    ):
        assert rule in paper, rule
    # It comes after the rule for a screen that hides the name, which weighs as much.
    assert style.index(".guide tr.again>th .who{position:absolute") < style.index(paper)
    hidden = paper[: paper.index("{display:none}")]
    assert ".try" in hidden and ".guide button" in hidden
    # A name that is typed by hand is never a rule.
    assert escape(NAME) in document(NAME, "")


def test_under_a_contrast_theme_what_only_a_colour_tells_keeps_its_colour() -> None:
    """There the browser replaces every ground by that of the page, unless a rule says no."""

    def kept(style: str) -> list[str]:
        [block] = re.findall(r"\n@media \(forced-colors:active\)\{\n(.*?)\n\}", style, re.DOTALL)
        return re.findall(r"^  ([^{}]+)\{forced-color-adjust:none\}$", block, re.MULTILINE)

    assert kept(document("T", "")) == [".dot,.whisker,.split span,.sw,.bar,.bar i,.marks i"]
    assert kept(VERIFY_STYLE) == [".verify-choice label:has(input:checked)"]


def test_the_labels_of_a_scale_leave_each_other_room_on_a_phone() -> None:
    """With five labels or more, every second one is left out; its line stays."""
    style = document("T", "")
    rule = (
        "  .plot-axis span:first-child:nth-last-child(n+5)~span:nth-child(even){visibility:hidden}"
    )
    assert f"@media (max-width:28rem){{\n{rule}\n}}" in style


def test_the_drawing_beside_the_name_of_a_subject_gives_way_on_a_phone() -> None:
    """The name comes first: the drawing gets smaller, then narrower, and then it goes."""
    style = document("T", "", layout="inner")
    sizes = [
        ".guide .art.hero-art{display:block;flex:0 1 auto;min-width:0;width:7.5rem;height:4rem;",
        "@media (max-width:62rem){\n  .guide .art.hero-art{width:5.625rem;height:3rem}\n}",
        "@media (max-width:21.5rem){\n  .guide .art.hero-art{display:none}\n}",
    ]
    # All three weigh the same, so that the one that stands last wins.
    places = [style.index(size) for size in sizes]
    assert places == sorted(places) and style.count(".hero-art{") == len(sizes)
    assert ".guide .subject-title h1{margin:0;flex-shrink:1000}" in style


def test_a_long_name_or_address_without_a_space_breaks_in_its_line() -> None:
    [rule] = re.findall(r"\.guide \.report-mistake\{([^}]*)\}", document("T", ""))
    assert "overflow-wrap:anywhere" in rule
    # An address in a paragraph, with very large type on a small screen.
    assert ".guide .part-body p a{overflow-wrap:anywhere}" in document("T", "", layout="inner")


def test_no_page_has_a_heading_that_slides_over_its_wide_table(pages: dict[str, str]) -> None:
    page = pages["subjects/integral_calc/index.html"]
    assert '<div class="part-wide">' in page
    stays = re.findall(r"([^{}]+)\{position:sticky[^}]*\}", page)
    heads = [rule for rule in stays if ".part-head" in rule]
    assert heads and all(":not(:has(>.part-wide))" in rule for rule in heads)


def test_a_note_keeps_its_distance_to_the_table_or_the_plot_above_it() -> None:
    """A paragraph in a part of a page has no room above it; a note under a table needs some."""
    inner, main_page = document("T", "", layout="inner"), document("T", "")
    paragraph = ".guide .part-body p{margin:0 0 .875rem}"
    note = ".guide .part-body .found-note{margin-top:.875rem}"
    assert inner.index(paragraph) < inner.index(note)
    assert ".guide figure+.meta{margin-top:.875rem}" in main_page
