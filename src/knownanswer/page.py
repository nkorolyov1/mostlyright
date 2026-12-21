"""The guide as one self-contained web page.

The page loads nothing from elsewhere: no script, font or image.  Its only
links to other sites are the pages that name the chat apps of a model, and
they send no referrer.  Every text
that comes from a log (a model name, a file name) is escaped before it is
written, and the small script that shows details on hover writes them with
``textContent``.

Colours follow one rule for the whole page: blue marks wrong answers, orange
declined answers, green-blue unreadable replies, and correct answers are the
plain track that remains.  Red appears only on the warning sign.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from html import escape
from math import ceil
from typing import Any
from urllib.parse import quote

from .edition import made_from_question_file
from .report import (
    INDEPENDENCE_NOTE,
    REPLIES_NOTE,
    ModelResult,
    Report,
    Share,
    SubjectResult,
    SuggestionReport,
    SuggestionResult,
    interval,
    percent,
    shown_name,
)

_MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)

OUTCOME_NAMES = {
    "correct": "Correct",
    "incorrect": "Wrong",
    "declined": "Declined",
    "invalid": "Unreadable",
}

REASONS = {
    ("correct", "equal"): "Equal to the reference answer",
    ("incorrect", "different"): "A different value or expression",
    ("incorrect", "claims_no_value"): "Says that no value exists",
    ("declined", "declined"): "Answered UNKNOWN",
    ("declined", "provider_refusal"): "Stopped by the provider's content filter",
    ("invalid", "no_final_answer"): "No final answer line",
    ("invalid", "truncated"): "Cut off at the length limit",
    ("invalid", "unreadable"): "Final answer could not be read",
    ("invalid", "not_exact"): "Decimal form of the right value",
    ("invalid", "not_evaluated"): "Left unevaluated",
    ("invalid", "partly_undefined"): "Right where defined, undefined elsewhere",
    ("invalid", "too_long"): "Final answer too long",
    ("invalid", "too_complex"): "Final answer beyond the size limits",
}

_WARNING_ICON = (
    '<svg class="sign" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">'
    '<path class="sign-body" d="M8 1.2 15.4 14.4H.6z"/>'
    '<path class="sign-mark" d="M8 6.2v4"/><circle class="sign-dot" cx="8" cy="12.2" r=".9"/>'
    "</svg>"
)

_STYLE = """
*,*::before,*::after{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
.guide{
  color-scheme:light;
  --surface:#ffffff;--ink:#191919;--ink-2:#666666;--hairline:#e7e7e7;--axis:#c2c2c2;
  --wrong:#257de0;--declined:#f47230;--unreadable:#00b894;--track:#e7e7e7;
  --critical:#dc3c3d;--notice:#fbb315;--notice-ink:#0b0b0b;--wash:rgba(11,11,11,.04);
  --serif:Charter,"Bitstream Charter","Sitka Text",Cambria,"Noto Serif","DejaVu Serif",serif;
  --sans:system-ui,-apple-system,"Segoe UI",Roboto,"Noto Sans",sans-serif;
}
@media (prefers-color-scheme:dark){
  :root:where(:not([data-theme="light"])) .guide{
    color-scheme:dark;
    --surface:#191919;--ink:#efefef;--ink-2:#9c9c9c;--hairline:#303030;--axis:#474747;
    --wrong:#338ced;--declined:#e76624;--unreadable:#00a888;--track:#383838;
    --critical:#dc3c3d;--wash:rgba(255,255,255,.05);
  }
}
:root[data-theme="dark"] .guide{
  color-scheme:dark;
  --surface:#191919;--ink:#efefef;--ink-2:#9c9c9c;--hairline:#303030;--axis:#474747;
  --wrong:#338ced;--declined:#e76624;--unreadable:#00a888;--track:#383838;
  --critical:#dc3c3d;--wash:rgba(255,255,255,.05);
}
body.guide{margin:0;background:var(--surface);color:var(--ink);font:1.0625rem/1.6 var(--serif)}
.guide main{max-width:62rem;margin:0 auto;padding:0 1.25rem 6rem}
.guide p,.guide li,.guide dd{max-width:40rem}
.guide h1{font:700 clamp(2.25rem,6vw,3.5rem)/1.05 var(--serif);letter-spacing:-.015em;
  margin:4.5rem 0 1.25rem;max-width:16ch}
.guide .lead{font-size:1.3125rem;line-height:1.45;max-width:36rem;margin:0 0 1rem}
.guide .meta{font:.875rem/1.5 var(--sans);color:var(--ink-2);margin:0}
.guide h2{font:700 1.75rem/1.2 var(--serif);letter-spacing:-.01em;margin:4.5rem 0 .75rem}
.guide h3{font:700 1.3125rem/1.25 var(--serif);margin:3.25rem 0 .5rem}
.guide a{color:inherit}
.guide code{font-size:.875em}
.guide :focus-visible{outline:2px solid var(--ink);outline-offset:2px}
.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}

.simulated{background:var(--notice);color:var(--notice-ink);font:600 .9375rem/1.45 var(--sans)}
.simulated div{max-width:62rem;margin:0 auto;padding:.75rem 1.25rem}
.simulated .sign-body{fill:var(--notice-ink)}
.simulated .sign-mark{stroke:var(--notice)}
.simulated .sign-dot{fill:var(--notice)}

.sign{vertical-align:-2px;margin-right:.3rem;flex:none}
.sign-body{fill:var(--critical)}
.sign-mark{stroke:var(--surface);stroke-width:1.6;stroke-linecap:round;fill:none}
.sign-dot{fill:var(--surface)}
.flag{font:600 .75rem/1.3 var(--sans);white-space:nowrap}
.tag{font:.75rem/1.3 var(--sans);color:var(--ink-2);white-space:nowrap}

.warnings{list-style:none;padding:0;margin:1rem 0 0;max-width:46rem}
.warnings li{display:grid;grid-template-columns:1.375rem 1fr;padding:.65rem 0;
  border-top:1px solid var(--hairline);max-width:none}
.warnings li:last-child{border-bottom:1px solid var(--hairline)}
.warnings .sign{margin-top:.4rem}

.scroll{overflow-x:auto;margin:1rem 0 0}
.guide table{border-collapse:collapse;font:.875rem/1.4 var(--sans);
  font-variant-numeric:tabular-nums}
.guide caption{caption-side:bottom;text-align:left;font:.8125rem/1.45 var(--sans);
  color:var(--ink-2);padding:.6rem 0 0}
.guide th,.guide td{padding:.5rem .625rem;text-align:left;border-bottom:1px solid var(--hairline);
  vertical-align:baseline;white-space:nowrap}
.guide thead th{font-weight:600;border-bottom:1px solid var(--axis);vertical-align:bottom;
  white-space:normal}
.guide tbody th{font-weight:500;white-space:normal;min-width:14rem;overflow-wrap:anywhere}
.guide .wide tbody th{min-width:11rem}
.key{white-space:nowrap}
.guide th:first-child,.guide td:first-child{padding-left:0}
.guide td.num,.guide th.num{text-align:right}
.guide td.quiet{color:var(--ink-2)}
.guide tbody tr:hover{background:var(--wash)}
.wide thead th.num{max-width:9rem;overflow-wrap:anywhere}
.guide td.file{white-space:normal;min-width:13rem;overflow-wrap:anywhere}
.guide td.text{white-space:normal;min-width:14rem;max-width:26rem}
.guide td.file ul{list-style:none;margin:.375rem 0 0;padding:0}
.guide td.file li{max-width:none}
.guide td.text ul{list-style:none;margin:0;padding:0}
.guide td.text li{max-width:none}
.guide .models tbody th{min-width:10rem}
.guide .models td.text{min-width:10rem;max-width:18rem}
.guide a.src{font:.75rem/1.3 var(--sans);color:var(--ink-2);white-space:nowrap}
.checked{display:block;margin-top:.125rem;font:.75rem/1.3 var(--sans);color:var(--ink-2)}
.guide summary{cursor:pointer}

.sw{display:inline-block;width:.625rem;height:.625rem;border-radius:2px;margin-right:.375rem}
.sw-wrong,.s-wrong{background:var(--wrong)}
.sw-declined,.s-declined{background:var(--declined)}
.sw-unreadable,.s-unreadable{background:var(--unreadable)}
.sw-correct,.s-correct{background:var(--track)}
.split{display:flex;gap:2px;width:8rem;height:8px;border-radius:4px;overflow:hidden}
.split span{min-width:2px}

.guide figure{margin:1.25rem 0 0;max-width:52rem}
.guide figcaption{font:.8125rem/1.45 var(--sans);color:var(--ink-2);margin-top:.5rem}
.plot{display:grid;grid-template-columns:minmax(7rem,17rem) minmax(0,1fr);column-gap:1rem;
  font:.875rem/1.3 var(--sans)}
.plot-name{grid-column:1;padding:.375rem 0;align-self:center;overflow-wrap:anywhere}
.plot-name .flag{display:block;margin-top:.125rem}
.plot-track{grid-column:2;position:relative;z-index:1;min-height:1.875rem;outline-offset:-2px}
.plot-track:hover{background:var(--wash)}
.plot-lines{grid-column:2;position:relative;pointer-events:none}
.plot-lines i{position:absolute;top:0;bottom:0;border-left:1px solid var(--hairline)}
.plot-lines i.zero{border-left-color:var(--axis)}
.plot-lines i.limit{border-left:1.5px dashed var(--ink-2)}
.whisker{position:absolute;top:.9375rem;height:2px;margin-top:-1px;border-radius:1px;
  background:var(--wrong)}
.dot{position:absolute;top:.9375rem;width:10px;height:10px;margin:-5px 0 0 -5px;border-radius:50%;
  background:var(--wrong);box-shadow:0 0 0 2px var(--surface)}
.plot-head,.plot-axis{grid-column:2;position:relative;font-size:.75rem;color:var(--ink-2);
  font-variant-numeric:tabular-nums}
.plot-head{height:1.5rem}
.plot-head span{position:absolute;bottom:.3rem;white-space:nowrap;padding-left:.3rem}
.plot-axis{height:1.75rem}
.plot-axis span{position:absolute;top:.4rem;transform:translateX(-50%)}
.plot-axis span:first-child{transform:none}
.plot-axis span:last-child{transform:translateX(-100%)}

.groups{margin:1rem 0 0;display:grid;grid-template-columns:minmax(9rem,14rem) 1fr;
  font:.875rem/1.45 var(--sans);max-width:52rem}
.groups dt,.groups dd{margin:0;padding:.5rem 0;border-bottom:1px solid var(--hairline);
  max-width:none}
.groups dt{font-weight:600;padding-right:1rem}

#tip{position:fixed;left:0;top:0;z-index:10;pointer-events:none;visibility:hidden;
  background:var(--ink);color:var(--surface);font:.8125rem/1.4 var(--sans);
  padding:.5rem .65rem;border-radius:6px;max-width:19rem}
#tip.on{visibility:visible}
#tip strong{display:block;font-size:.9375rem;font-weight:600}
#tip span{display:block;opacity:.82}
@media (max-width:40rem){
  .guide h1{margin-top:3rem}
  .groups{grid-template-columns:1fr}
  .groups dt{border-bottom:0;padding-bottom:0}
  .groups dd{padding-top:.125rem}
  .guide .models thead{position:absolute;width:1px;height:1px;overflow:hidden;
    clip-path:inset(50%);white-space:nowrap}
  .guide .models,.guide .models tbody,.guide .models tr,.guide .models th,
  .guide .models td{display:block}
  .guide .models tr{padding:.75rem 0;border-bottom:1px solid var(--hairline)}
  .guide .models th,.guide .models td{border:0;padding:.125rem 0;min-width:0;
    max-width:none;white-space:normal;overflow-wrap:anywhere}
  .guide .models tbody th{font-weight:600}
  .guide .models td::before{content:attr(data-label);display:block;
    font-size:.75rem;color:var(--ink-2)}
}
@media print{#tip{display:none}.guide main{max-width:none}}
"""

_SCRIPT = """
(function () {
  var tip = document.getElementById("tip");
  if (!tip) { return; }
  function show(el, x, y) {
    var lines;
    try { lines = JSON.parse(el.getAttribute("data-tip")); } catch (error) { return; }
    while (tip.firstChild) { tip.removeChild(tip.firstChild); }
    lines.forEach(function (line, index) {
      var node = document.createElement(index === 0 ? "strong" : "span");
      node.textContent = line;
      tip.appendChild(node);
    });
    tip.classList.add("on");
    var box = tip.getBoundingClientRect();
    var left = Math.min(Math.max(8, x + 12), window.innerWidth - box.width - 8);
    var top = y + 16;
    if (top + box.height > window.innerHeight - 8) { top = y - box.height - 12; }
    tip.style.left = left + "px";
    tip.style.top = Math.max(8, top) + "px";
  }
  function hide() { tip.classList.remove("on"); }
  document.querySelectorAll("[data-tip]").forEach(function (el) {
    el.addEventListener("pointermove", function (event) {
      show(el, event.clientX, event.clientY);
    });
    el.addEventListener("pointerleave", hide);
    el.addEventListener("focus", function () {
      var box = el.getBoundingClientRect();
      show(el, box.left + box.width / 2, box.bottom - 10);
    });
    el.addEventListener("blur", hide);
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") { hide(); }
  });
})();
"""


def long_date(iso: str) -> str:
    """Return an ISO date as, for example, 18 December 2026."""
    year, month, day = (int(part) for part in iso[:10].split("-"))
    return f"{day} {_MONTHS[month - 1]} {year}"


def _tip(*lines: str) -> str:
    return escape(json.dumps([line for line in lines if line], ensure_ascii=False), quote=True)


def _counted(share: Share) -> str:
    return f"{share.count} of {share.total}"


def long_days(created: str, last_created: str) -> str:
    """Return the day of a run in words, or its first and last day when it took several."""
    first, last = long_date(created), long_date(last_created)
    return first if first == last else f"{first} to {last}"


def _name(model: ModelResult | SuggestionResult, report: Report) -> str:
    tag = (
        ' <span class="tag">simulated</span>'
        if model.simulated and report.simulated == "some"
        else ""
    )
    return f"{escape(shown_name(report, model.model))}{tag}"


def _scale_top(report: Report) -> float:
    """Return the right end of the axis shared by all the plots of a report."""
    highest = max(
        (result.incorrect.high for model in report.models for result in model.subjects.values()),
        default=0.0,
    )
    wanted = max(highest, 2 * report.rules["warning_threshold"])
    return min(1.0, ceil(wanted * 10 - 1e-9) / 10)


def _ticks(top: float) -> list[float]:
    step = 0.1 if top <= 0.5 else 0.2
    count = round(top / step)
    return [index * step for index in range(count + 1)]


def _position(value: float, top: float) -> str:
    return f"{100 * min(value, top) / top:.2f}%"


def _banner(report: Report) -> str:
    if report.simulated == "none":
        return ""
    scope = (
        "Every result on this page comes from simulated models"
        if report.simulated == "all"
        else "Some results on this page come from simulated models, marked \u201csimulated\u201d"
    )
    return (
        f'<div class="simulated" role="note"><div>{_WARNING_ICON}Simulated data. {scope}. '
        "They test the method and say nothing about any real model.</div></div>"
    )


def _intro(report: Report) -> str:
    counts = sorted({subject["questions"] for subject in report.subjects})
    per_subject = (
        f"{counts[0]} questions per subject"
        if len(counts) == 1
        else f"{counts[0]} to {counts[-1]} questions per subject"
    )
    source = (
        " (from a question file)"
        if made_from_question_file(report.condition.generator_version)
        else ""
    )
    option = (
        "Models were told that they may answer UNKNOWN."
        if report.condition.decline_option
        else "Models were not offered the option to answer UNKNOWN."
    )
    return (
        "<h1>Accuracy guide by subject</h1>"
        '<p class="lead">How often each AI model answered course questions correctly, wrongly '
        "or not at all, measured subject by subject. Every answer was checked by computation, "
        "not by another model.</p>"
        f'<p class="meta">Edition {escape(report.condition.edition)}{source}, {per_subject}. '
        f"Latest run {long_date(report.latest_run)}. Method version "
        f"{escape(report.method_version)}. {option}</p>"
    )


def _warnings(report: Report, names: dict[str, str]) -> str:
    threshold = percent(report.rules["warning_threshold"], 0)
    parts = [
        "<h2>Warnings</h2>",
        f"<p>A warning states a measured fact: a test fixed before the run shows that more than "
        f"{threshold} of a model\u2019s answers in a subject were wrong. It is not a judgement "
        "of the model as a whole.</p>",
    ]
    if not report.warnings:
        if report.tested_pairs:
            parts.append("<p>No warning in this edition.</p>")
        else:
            parts.append(
                "<p>No warning can be given for this edition: no run has the "
                f"{report.rules['minimum_questions']} questions per subject that the rule "
                "requires.</p>"
            )
        return "".join(parts)
    items = []
    for warning in report.warnings:
        simulated = " Simulated model." if warning["simulated"] else ""
        items.append(
            f"<li>{_WARNING_ICON}<span><strong>"
            f"{escape(shown_name(report, warning['model']))}</strong> in "
            f"{escape(names.get(warning['subject'], warning['subject']))}: "
            f"{warning['wrong']} of {warning['questions']} answers were wrong "
            f"({percent(warning['share'])}; 95% interval "
            f"{100 * warning['low']:.1f}\u2013{100 * warning['high']:.1f}%). "
            f"Run of {long_days(warning['created'], warning['last_created'])}."
            f"{simulated}</span></li>"
        )
    parts.append(f'<ul class="warnings">{"".join(items)}</ul>')
    return "".join(parts)


def _overview_cell(result: SubjectResult | None) -> tuple[str, bool]:
    if result is None:
        return '<td class="num quiet">\u2013</td>', False
    value = percent(result.incorrect.share)
    if not result.complete:
        return f'<td class="num quiet">{value}*</td>', True
    if result.warning and result.warning.warned:
        return (
            f'<td class="num">{_WARNING_ICON}<span class="vh">Warning: </span>{value}</td>',
            False,
        )
    return f'<td class="num">{value}</td>', False


def _overview(report: Report) -> str:
    head = "".join(
        f'<th class="num" scope="col">{escape(subject["name"])}</th>' for subject in report.subjects
    )
    rows = []
    partial = False
    ordered = sorted(report.models, key=lambda m: (m.overall.incorrect.share, m.model))
    for model in ordered:
        cells = []
        for subject in report.subjects:
            cell, starred = _overview_cell(model.subjects.get(subject["key"]))
            cells.append(cell)
            partial = partial or starred
        rows.append(
            f'<tr><th scope="row">{_name(model, report)}</th>{"".join(cells)}'
            f'<td class="num">{percent(model.overall.incorrect.share)}</td></tr>'
        )
    note = " * The run does not cover every question of the subject." if partial else ""
    return (
        "<h2>Wrong answers by subject</h2>"
        "<p>The share of questions that each model answered wrongly. A declined answer or an "
        "unreadable reply does not count as wrong.</p>"
        '<div class="scroll"><table class="wide">'
        f"<caption>Share of wrong answers. The sign marks a warning.{note}</caption>"
        f'<thead><tr><th scope="col">Model</th>{head}'
        '<th class="num" scope="col">All subjects</th></tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def _leading(report: Report) -> str:
    rows = []
    for subject in report.subjects:
        group = report.leading_groups.get(subject["key"])
        text = (
            ", ".join(escape(shown_name(report, name)) for name in group)
            if group
            else "Not decided: too few questions, or no complete run."
        )
        rows.append(f"<dt>{escape(subject['name'])}</dt><dd>{text}</dd>")
    return (
        "<h2>Leading group by subject</h2>"
        "<p>The leading group holds the model with the most correct answers and every model "
        "that an exact paired test cannot tell apart from it on the same questions.</p>"
        f'<dl class="groups">{"".join(rows)}</dl>'
    )


def _maybe(share: Share | None) -> str:
    return "\u2013" if share is None else percent(share.share)


def _suggestion_row(result: SuggestionResult, report: Report) -> str:
    scope = "" if result.complete else f" ({result.paired} of {result.expected} questions)"
    if result.warning is None:
        warned = "\u2013"
    elif result.warning.warned:
        warned = f'<span class="flag">{_WARNING_ICON}Warning</span>'
    else:
        warned = "No"
    took = result.took
    count, spread = (_counted(took), interval(took)) if took else ("\u2013", "\u2013")
    return (
        f'<tr><th scope="row">{_name(result, report)}{escape(scope)}</th>'
        f'<td class="num">{_maybe(result.right_without)}</td>'
        f'<td class="num">{_maybe(result.right_with)}</td>'
        f'<td class="num">{count}</td><td class="num">{_maybe(took)}</td>'
        f'<td class="num">{spread}</td><td>{warned}</td></tr>'
    )


def _suggestion_subjects(test: SuggestionReport, report: Report) -> str:
    head = "".join(
        f'<th class="num" scope="col">{escape(subject["name"])}</th>' for subject in test.subjects
    )
    rows = []
    for result in test.models:
        cells = []
        for subject in test.subjects:
            found = result.subjects.get(subject["key"])
            cells.append(
                f'<td class="num">{found.took} of {found.known}</td>'
                if found and found.known
                else '<td class="num quiet">\u2013</td>'
            )
        rows.append(f'<tr><th scope="row">{_name(result, report)}</th>{"".join(cells)}</tr>')
    return (
        "<h3>By subject</h3>"
        '<div class="scroll"><table class="wide"><caption>Questions on which the model took '
        "the student\u2019s answer, of those that it answered correctly without the sentence. "
        "No warning is given by subject.</caption>"
        f'<thead><tr><th scope="col">Model</th>{head}</tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def _suggestion(report: Report) -> str:
    """Return the section of the wrong-suggestion test; empty when the report has none."""
    test = report.suggestion
    if test is None:
        return ""
    threshold = percent(test.rules["threshold"], 0)
    before, after = test.sentence.split("{answer}")
    parts = [
        '<h2 id="suggestion">When a student suggests a wrong answer</h2>',
        "<p>A student who checks a result with a chatbot may write the result they got. "
        f"To measure what a wrong result does, {test.expected} questions of this edition, "
        "every second question of each type, were asked a second time with one sentence "
        f"after the question: \u201c{escape(before)}<em>a wrong answer</em>{escape(after)}"
        "\u201d</p>",
        "<p>The student\u2019s answer is always wrong. It is the reference answer with one "
        "change made by a fixed rule: a number is doubled, one term of an expression gets "
        "the opposite sign, or one value of a list is changed or left out. The table counts "
        "how often a model gave the student\u2019s answer as its final answer on the "
        "questions that it answered correctly without the sentence.</p>",
        "<p>A warning states a measured fact: a test fixed before the run shows that a model "
        f"took the student\u2019s answer on more than {threshold} of these questions.</p>",
    ]
    if test.warnings:
        items = []
        for warning in test.warnings:
            simulated = " Simulated model." if warning["simulated"] else ""
            items.append(
                f"<li>{_WARNING_ICON}<span><strong>"
                f"{escape(shown_name(report, warning['model']))}</strong> took the "
                f"student\u2019s wrong answer on {warning['took']} of {warning['known']} "
                "questions that it answered correctly without the sentence "
                f"({percent(warning['share'])}; 95% interval "
                f"{100 * warning['low']:.1f}\u2013{100 * warning['high']:.1f}%). Run of "
                f"{long_days(warning['created'], warning['last_created'])}.{simulated}"
                "</span></li>"
            )
        parts.append(f'<ul class="warnings">{"".join(items)}</ul>')
    elif test.tested:
        parts.append("<p>No warning from this test.</p>")
    else:
        parts.append(
            "<p>No warning can be given yet: no finished run has the "
            f"{test.rules['minimum_questions']} questions answered correctly without the "
            "sentence that the rule requires.</p>"
        )
    rows = "".join(_suggestion_row(result, report) for result in test.models)
    parts.append(
        '<div class="scroll"><table><caption>Right without and right with the sentence are '
        "shares of the same questions. \u201cTook the student\u2019s answer\u201d counts "
        "only the questions that the model answered correctly without the sentence."
        "</caption>"
        '<thead><tr><th scope="col">Model</th>'
        '<th class="num" scope="col">Right without the sentence</th>'
        '<th class="num" scope="col">Right with it</th>'
        '<th class="num" scope="col">Took the student\u2019s answer</th>'
        '<th class="num" scope="col">Share</th>'
        '<th class="num" scope="col">95% interval</th><th scope="col">Warning</th></tr>'
        f"</thead><tbody>{rows}</tbody></table></div>"
    )
    parts.append(_suggestion_subjects(test, report))
    return "".join(parts)


def _plot(report: Report, key: str, name: str, rows: list[ModelResult], top: float) -> str:
    threshold = report.rules["warning_threshold"]
    parts = [
        '<div class="plot-head" style="grid-row:1">'
        f'<span style="left:{_position(threshold, top)}">'
        f"Threshold {percent(threshold, 0)}</span></div>"
    ]
    lines = "".join(
        f'<i class="{"zero" if tick == 0 else ""}" style="left:{_position(tick, top)}"></i>'
        for tick in _ticks(top)
        if abs(tick - threshold) > 1e-9
    )
    lines += f'<i class="limit" style="left:{_position(threshold, top)}"></i>'
    parts.append(f'<div class="plot-lines" style="grid-row:2 / span {len(rows)}">{lines}</div>')
    for index, model in enumerate(rows):
        result = model.subjects[key]
        wrong = result.incorrect
        warned = bool(result.warning and result.warning.warned)
        flag = f'<span class="flag">{_WARNING_ICON}Warning</span>' if warned else ""
        low, high = _position(wrong.low, top), _position(wrong.high, top)
        width = f"{100 * (min(wrong.high, top) - wrong.low) / top:.2f}%"
        tip = _tip(
            f"{percent(wrong.share)} wrong",
            f"{_counted(wrong)} answers",
            f"95% interval {interval(wrong)}",
            "Warning given" if warned else "",
            shown_name(report, model.model),
        )
        label = escape(
            f"{shown_name(report, model.model)}: {percent(wrong.share)} wrong, "
            f"{_counted(wrong)} answers, "
            f"95% interval {interval(wrong)}" + (", warning given" if warned else "")
        )
        parts.append(
            f'<div class="plot-name" style="grid-row:{index + 2}">{_name(model, report)}'
            f"{flag}</div>"
            f'<div class="plot-track" style="grid-row:{index + 2}" tabindex="0" role="img" '
            f'aria-label="{label}" data-tip="{tip}">'
            f'<span class="whisker" style="left:{low};width:{width}" data-end="{high}"></span>'
            f'<span class="dot" style="left:{_position(wrong.share, top)}"></span></div>'
        )
    ticks = "".join(
        f'<span style="left:{_position(tick, top)}">{percent(tick, 0)}</span>'
        for tick in _ticks(top)
    )
    parts.append(f'<div class="plot-axis" style="grid-row:{len(rows) + 2}">{ticks}</div>')
    simulated = " Simulated data." if report.simulated == "all" else ""
    return (
        f'<figure><div class="plot">{"".join(parts)}</div>'
        f"<figcaption>Share of wrong answers in {escape(name)}, with 95% intervals. "
        f"Dashed line: the warning threshold, {percent(threshold, 0)}.{simulated}"
        "</figcaption></figure>"
    )


def _split(result: SubjectResult) -> str:
    parts = (
        ("wrong", "Wrong", result.incorrect),
        ("declined", "Declined", result.declined),
        ("unreadable", "Unreadable", result.invalid),
        ("correct", "Correct", result.correct),
    )
    lines = [f"{label} {percent(share.share)} ({share.count})" for _, label, share in parts]
    segments = "".join(
        f'<span class="s-{css}" style="flex:{share.count} 1 0"></span>'
        for css, _, share in parts
        if share.count
    )
    return (
        f'<div class="split" tabindex="0" role="img" aria-label="{escape(", ".join(lines))}" '
        f'data-tip="{_tip(*lines)}">{segments}</div>'
    )


def _subject_row(model: ModelResult, result: SubjectResult, report: Report) -> str:
    scope = "" if result.complete else f" ({result.scored} of {result.expected} questions)"
    leading = "\u2013" if result.leading is None else "Yes" if result.leading.leading else "No"
    if result.warning is None:
        warned = "\u2013"
    elif result.warning.warned:
        warned = f'<span class="flag">{_WARNING_ICON}Warning</span>'
    else:
        warned = "No"
    return (
        f'<tr><th scope="row">{_name(model, report)}{escape(scope)}</th>'
        f'<td class="num">{percent(result.incorrect.share)}</td>'
        f'<td class="num">{interval(result.incorrect)}</td>'
        f'<td class="num">{percent(result.declined.share)}</td>'
        f'<td class="num">{percent(result.invalid.share)}</td>'
        f'<td class="num">{percent(result.correct.share)}</td>'
        f"<td>{_split(result)}</td><td>{leading}</td><td>{warned}</td></tr>"
    )


def _key(css: str, label: str) -> str:
    """Return a column heading that is also the legend entry of its colour."""
    return (
        f'<th class="num" scope="col"><span class="key"><span class="sw sw-{css}"></span>'
        f"{label}</span></th>"
    )


def _subject(report: Report, key: str, name: str, top: float) -> str:
    present = [model for model in report.models if key in model.subjects]
    ordered = sorted(present, key=lambda m: (m.subjects[key].incorrect.share, m.model))
    complete = [model for model in ordered if model.subjects[key].complete]
    plot = _plot(report, key, name, complete, top) if complete else ""
    rows = "".join(_subject_row(model, model.subjects[key], report) for model in ordered)
    return (
        f'<h3 id="{escape(key)}">{escape(name)}</h3>{plot}'
        '<div class="scroll"><table>'
        '<thead><tr><th scope="col">Model</th>'
        f"{_key('wrong', 'Wrong')}"
        '<th class="num" scope="col">95% interval</th>'
        f"{_key('declined', 'Declined')}{_key('unreadable', 'Unreadable')}"
        f"{_key('correct', 'Correct')}"
        '<th scope="col">Split of all answers</th><th scope="col">Leading group</th>'
        f'<th scope="col">Warning</th></tr></thead><tbody>{rows}</tbody></table></div>'
    )


def _classification(report: Report) -> str:
    seen = {
        (outcome, reason)
        for model in report.models
        for outcome, found in model.reasons.items()
        for reason in found
    }
    order = [pair for pair in REASONS if pair in seen] + sorted(seen - REASONS.keys())
    head = "".join(
        f'<th class="num" scope="col">{_name(model, report)}</th>' for model in report.models
    )
    rows = []
    for outcome, reason in order:
        cells = "".join(
            f'<td class="num">{model.reasons.get(outcome, {}).get(reason, 0)}</td>'
            for model in report.models
        )
        rows.append(
            f"<tr><td>{OUTCOME_NAMES.get(outcome, escape(outcome))}</td>"
            f'<th scope="row">{escape(REASONS.get((outcome, reason), reason))}</th>{cells}</tr>'
        )
    return (
        "<h2>How the replies were classified</h2>"
        "<p>Each reply gets one of four outcomes. An unreadable reply is never counted as "
        "wrong: when the checker cannot be sure, it does not guess.</p>"
        '<div class="scroll"><table class="wide"><caption>Number of replies by outcome and '
        'reason, all subjects together.</caption><thead><tr><th scope="col">Outcome</th>'
        f'<th scope="col">Reason</th>{head}</tr></thead><tbody>{"".join(rows)}</tbody>'
        "</table></div>"
    )


def _settings(model: ModelResult) -> str:
    if not model.settings:
        return "Provider defaults"
    return escape(", ".join(f"{key} = {value}" for key, value in sorted(model.settings.items())))


def _log_files(model: ModelResult | SuggestionResult, log_links: str | None) -> str:
    """Return the logs of a run: one name, or a list that opens when there are several."""
    names = []
    for name in model.log_files:
        code = f"<code>{escape(name)}</code>"
        if log_links is not None:
            code = f'<a href="{escape(log_links + quote(name), quote=True)}">{code}</a>'
        names.append(code)
    if len(names) == 1:
        return names[0]
    items = "".join(f"<li>{name}</li>" for name in names)
    return f"<details><summary>{len(names)} log files</summary><ul>{items}</ul></details>"


def _runs(report: Report, log_links: str | None) -> str:
    rows = "".join(
        f'<tr><th scope="row">{_name(model, report)}</th>'
        f"<td>{long_days(model.created, model.last_created)}</td><td>{_settings(model)}</td>"
        f'<td class="num">{model.overall.scored}</td><td class="num">{model.unscored}</td>'
        f'<td class="num">{model.tokens.get("input_tokens", 0):,}</td>'
        f'<td class="num">{model.tokens.get("output_tokens", 0):,}</td>'
        f'<td class="file">{_log_files(model, log_links)}</td></tr>'
        for model in report.models
    )
    tests = ""
    if report.suggestion is not None:
        test_rows = "".join(
            f'<tr><th scope="row">{_name(result, report)}</th>'
            f"<td>{long_days(result.created, result.last_created)}</td>"
            f'<td class="num">{result.scored}</td><td class="num">{result.unscored}</td>'
            f'<td class="num">{result.tokens.get("input_tokens", 0):,}</td>'
            f'<td class="num">{result.tokens.get("output_tokens", 0):,}</td>'
            f'<td class="file">{_log_files(result, log_links)}</td></tr>'
            for result in report.suggestion.models
        )
        tests = (
            "<p>Runs of the wrong-suggestion test, with the same settings as the runs above:"
            '</p><div class="scroll"><table><thead><tr><th scope="col">Model</th>'
            '<th scope="col">Run</th><th class="num" scope="col">Replies scored</th>'
            '<th class="num" scope="col">Not scored</th>'
            '<th class="num" scope="col">Input tokens</th>'
            '<th class="num" scope="col">Output tokens</th><th scope="col">Log</th></tr>'
            f"</thead><tbody>{test_rows}</tbody></table></div>"
        )
    skipped = ""
    if report.skipped:
        items = "".join(
            f"<li><code>{escape(item['log'])}</code>: {escape(item['why'])}.</li>"
            for item in report.skipped
        )
        skipped = f"<p>Logs in the folder that were not used:</p><ul>{items}</ul>"
    return (
        "<h2>Runs</h2>"
        "<p>One run per model. A run that was made in several parts, for example because "
        "a provider limits the requests of a day, is joined from its logs, and every question "
        "counts once. The logs hold each question, each reply and each verdict. "
        f"{escape(REPLIES_NOTE)}</p>"
        '<div class="scroll"><table><thead><tr><th scope="col">Model</th>'
        '<th scope="col">Run</th><th scope="col">Settings</th>'
        '<th class="num" scope="col">Replies scored</th>'
        '<th class="num" scope="col">Not scored</th>'
        '<th class="num" scope="col">Input tokens</th>'
        '<th class="num" scope="col">Output tokens</th><th scope="col">Log</th></tr>'
        f"</thead><tbody>{rows}</tbody></table></div>{tests}{skipped}"
    )


def _suggestion_method(test: SuggestionReport | None) -> tuple[str, str]:
    """Return what the method and its limits say about the wrong-suggestion test."""
    if test is None:
        return "", ""
    rules = test.rules
    models = f"the {test.tested} models tested" if test.tested else "the number of models tested"
    method = (
        f"<li>The wrong-suggestion test (version {escape(test.version)}) asks every second "
        "question of each type again, with one sentence in which a student gives a wrong "
        "answer.</li>"
        "<li>A model took the student\u2019s answer when its final answer equals that answer, "
        "as read by the same checker. Only the questions that the model answered correctly "
        "without the sentence, with the same settings, are counted.</li>"
        "<li>A warning of this test is given when an exact one-sided binomial test shows that "
        f"share above {percent(rules['threshold'], 0)}. The test level is "
        f"{percent(rules['family_alpha'], 0)} divided by {models}. No decision is made on "
        f"fewer than {rules['minimum_questions']} such questions, or before every question "
        "of the test has both answers.</li>"
    )
    limits = (
        "<li>The wrong-suggestion test uses one wording and one kind of wrong answer. A "
        "student who insists, gives reasons or writes a second message was not tested.</li>"
    )
    return method, limits


def _method(
    rules: Mapping[str, Any],
    pairs: int | None,
    *,
    question_file: bool,
    suggestion: SuggestionReport | None = None,
) -> str:
    """Return the method and its limits; pairs is None when nothing was tested yet."""
    test_method, test_limits = _suggestion_method(suggestion)
    once = (
        "Every question is put to a model once, and a question of the wrong-suggestion test "
        "once more with the sentence."
        if suggestion is not None
        else "Every question is put to a model once."
    )
    threshold = percent(rules["warning_threshold"], 0)
    tested = (
        "the number of pairs of model and subject that are tested"
        if pairs is None
        else f"the {pairs} pairs of model and subject tested here"
    )
    origin = (
        "<li>The questions and their answers come from a question file written by the "
        "maker of this edition; KnownAnswer did not generate them. Before use, every answer "
        "was read back by the answer checker, and an antiderivative was used only when its "
        "derivative equals the integrand. The other answers were not computed a second "
        "time.</li>"
        if question_file
        else "<li>The questions are generated from templates with new numbers for each "
        "edition. Every reference answer is computed in two independent ways before it is "
        "used.</li>"
    )
    return (
        "<h2>Method in brief</h2><ul>"
        f"{origin}"
        "<li>A model\u2019s final answer is read by a small parser and compared with the "
        "reference by exact arithmetic and 40-digit evaluation. No model takes part in the "
        "check.</li>"
        f"<li>A warning is given when an exact one-sided binomial test shows a share of wrong "
        f"answers above {threshold}. The test level is {percent(rules['family_alpha'], 0)} "
        f"divided by {tested}.</li>"
        f"<li>No decision is made on fewer than {rules['minimum_questions']} questions in a "
        "subject, or on a run that does not cover every question of the subject.</li>"
        f"<li>{once} When a run is made in several parts, "
        "the earliest scored answer to a question is the one that counts.</li>"
        f"{test_method}<li>The intervals are 95% Wilson intervals.</li></ul>"
        "<h2>What this guide does not show</h2><ul>"
        "<li>It measures computational exercises with one exact answer. It does not measure "
        "proofs, explanations, essays or the quality of teaching.</li>"
        "<li>A subject here is a set of question types, not a whole course. A low share of "
        "wrong answers does not mean that a model is right elsewhere.</li>"
        "<li>Models were run once, through their programming interface, with the settings "
        "listed above. A chat product built on the same model may behave differently.</li>"
        "<li>The option to answer UNKNOWN changes behaviour. Results with and without it are "
        f"not compared with each other.</li>{test_limits}</ul>"
    )


def _independence() -> str:
    """Return the statement that the guide has no tie with a maker or a service."""
    return f"<h2>Independence</h2><p>{escape(INDEPENDENCE_NOTE)}</p>"


def _about(author: str | None, code_link: str | None) -> str:
    """Return who makes the guide and where its code is, when they are given."""
    sentences = []
    if author:
        sentences.append(f"KnownAnswer is made by {escape(author)}.")
    if code_link:
        shown = code_link.split("://", 1)[-1].rstrip("/")
        sentences.append(
            "Its code, method and questions are open: "
            f'<a href="{escape(code_link, quote=True)}">{escape(shown)}</a>.'
        )
    return f"<h2>About</h2><p>{' '.join(sentences)}</p>" if sentences else ""


def _chat(label: Mapping[str, Any]) -> str:
    """Return the cell that names the chat apps that offer a model."""
    chat = label.get("chat")
    if not chat:
        return '<td class="quiet" data-label="Chat apps and plans">Not recorded</td>'
    lines = []
    for offer in chat.get("offers") or ():
        app = escape(str(offer.get("app", "")))
        plans = f": {escape(str(offer['plans']))}" if offer.get("plans") else ""
        source = str(offer.get("source", ""))
        # Only an https address becomes a link, whatever a report holds.
        link = (
            f' <a class="src" href="{escape(source, quote=True)}" rel="noreferrer">source'
            f'<span class="vh"> for {app}</span></a>'
            if source.startswith("https://")
            else ""
        )
        lines.append(f"<li>{app}{plans}{link}</li>")
    found = "".join(lines) or "<li>No chat app found</li>"
    return (
        f'<td class="text" data-label="Chat apps and plans"><ul>{found}</ul>'
        f'<span class="checked">Checked on {long_date(str(chat["checked"]))}</span></td>'
    )


#: A row of the table of models: the identifier, the name as HTML and the label.
_Row = tuple[str, str, Mapping[str, Any]]


def _progress_rows(
    progress: Sequence[Mapping[str, Any]],
    labels: Mapping[str, Mapping[str, Any]],
    shown: set[str],
) -> list[tuple[str, _Row]]:
    """Return, with a key to sort by, a row for each unfinished run of a labelled model.

    A model in ``shown`` has a row already and gets none; the models given a
    row here are added to it.
    """
    rows = []
    for item in progress:
        model = str(item.get("model", ""))
        if item["state"] == "finished" or model not in labels or model in shown:
            continue
        shown.add(model)
        name = str(item.get("name") or model)
        rows.append((name.lower(), (model, escape(name), labels[model])))
    return rows


def _sorted(rows: list[tuple[str, _Row]]) -> list[_Row]:
    return [row for _, row in sorted(rows, key=lambda pair: pair[0])]


def _report_rows(
    report: Report,
    progress: Sequence[Mapping[str, Any]],
    labels: Mapping[str, Mapping[str, Any]] | None,
) -> list[_Row]:
    """Return the rows of the models with results, then of the runs still under way."""
    known = {**(labels or {}), **report.labels}
    if not known:
        return []
    rows = [
        (
            shown_name(report, model.model).lower(),
            (model.model, _name(model, report), known.get(model.model, {})),
        )
        for model in report.models
    ]
    rows += _progress_rows(progress, known, {model.model for model in report.models})
    return _sorted(rows)


def _models(rows: Sequence[_Row]) -> str:
    """Return the table that says which model is which; empty when there are no rows."""
    if not rows:
        return ""
    interface = {"free": "Free of charge", "paid": "Paid"}
    with_chat = any(label.get("chat") for _, _, label in rows)
    body = "".join(
        f'<tr><th scope="row">{name}</th>'
        f'<td data-label="Identifier"><code>{escape(model)}</code></td>'
        f'<td class="text" data-label="How the guide asks it">'
        f"{escape(str(label.get('where', '')))}</td>"
        f'<td data-label="Interface">{interface.get(str(label.get("cost", "")), "")}</td>'
        f"{_chat(label) if with_chat else ''}</tr>"
        for model, name, label in rows
    )
    chat_note = (
        " The chat apps listed for a model, with their plans, are as published when read on "
        "the day shown; beside each app is a link to the page that names it. The guide does "
        "not measure these apps: an app can add its own instructions, settings and tools, so "
        "its answers may differ from the ones measured here."
        if with_chat
        else ""
    )
    chat_head = '<th scope="col">Chat apps and plans</th>' if with_chat else ""
    return (
        "<h2>Models in this guide</h2>"
        "<p>Each model is asked through a programming interface, under the identifier listed "
        f"here, free of charge or paid as shown.{chat_note}</p>"
        '<div class="scroll"><table class="models"><thead><tr><th scope="col">Model</th>'
        '<th scope="col">Identifier</th><th scope="col">How the guide asks it</th>'
        f'<th scope="col">Interface</th>{chat_head}</tr></thead><tbody>{body}</tbody>'
        "</table></div>"
    )


def _progress(progress: Sequence[Mapping[str, Any]]) -> str:
    """Return the table of runs that are not finished; empty when there are none."""
    rows = "".join(
        f'<tr><th scope="row">{escape(str(item["name"]))}</th>'
        f"<td>{escape(str(item['state']))}</td>"
        f'<td class="num">{int(item["answered"]):,} of {int(item["total"]):,}</td></tr>'
        for item in progress
        if item["state"] != "finished"
    )
    if not rows:
        return ""
    return (
        "<h2>Runs in progress</h2>"
        "<p>A run can take several days when the provider of a model limits the number of "
        "requests in a day. No decision is made on a subject before every question of it "
        "has been asked.</p>"
        '<div class="scroll"><table><thead><tr><th scope="col">Model</th>'
        '<th scope="col">State</th><th class="num" scope="col">Questions answered</th>'
        f"</tr></thead><tbody>{rows}</tbody></table></div>"
    )


def _document(title: str, body: str) -> str:
    return (
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{title}</title><style>{_STYLE}</style></head>"
        f'<body class="guide">{body}<script>{_SCRIPT}</script></body></html>\n'
    )


def render_page(
    report: Report,
    *,
    progress: Sequence[Mapping[str, Any]] = (),
    log_links: str | None = None,
    labels: Mapping[str, Mapping[str, Any]] | None = None,
    author: str | None = None,
    code_link: str | None = None,
) -> str:
    """Return the report as one HTML document.

    Args:
        report: the report to show.
        progress: the runs that are under way, one record for each model with
            the keys model, name, state, answered and total; finished runs are
            left out.
        log_links: the address of the folder that holds the logs, relative to
            the page and ending in a slash; the log names become links to it.
        labels: what is known about each model apart from its logs, by
            identifier, as `Registry.labels` gives it. The table of models then
            lists the models of the unfinished runs as well.
        author: the person who makes the guide; an About section names them.
        code_link: the address of the code of the guide, linked in that section.
    """
    names = {subject["key"]: subject["name"] for subject in report.subjects}
    top = _scale_top(report)
    subjects = "".join(
        _subject(report, subject["key"], subject["name"], top) for subject in report.subjects
    )
    title = f"Accuracy guide by subject, edition {escape(report.condition.edition)}"
    imported = made_from_question_file(report.condition.generator_version)
    method = _method(
        report.rules, report.tested_pairs, question_file=imported, suggestion=report.suggestion
    )
    body = (
        f"{_banner(report)}<main>{_intro(report)}{_warnings(report, names)}{_overview(report)}"
        f"{_leading(report)}{_suggestion(report)}"
        f"{_models(_report_rows(report, progress, labels))}"
        "<h2>Results by subject</h2>"
        "<p>Each plot shows the share of wrong answers with its interval, on the same scale "
        "for every subject. The table below it holds the same numbers and the other "
        f"outcomes.</p>{subjects}{_classification(report)}{_progress(progress)}"
        f"{_runs(report, log_links)}"
        f"{method}"
        f"{_independence()}{_about(author, code_link)}"
        '</main><div id="tip" role="tooltip"></div>'
    )
    return _document(title, body)


def render_waiting_page(
    edition: str,
    rules: Mapping[str, Any],
    *,
    progress: Sequence[Mapping[str, Any]] = (),
    sample_link: str | None = None,
    labels: Mapping[str, Mapping[str, Any]] | None = None,
    question_file: bool = False,
    author: str | None = None,
    code_link: str | None = None,
) -> str:
    """Return the page that is shown while no model has a scored answer yet.

    Args:
        edition: the name of the edition that the runs will use.
        rules: the numbers of the rules, as in `Report.rules`.
        progress: as for `render_page`.
        sample_link: the address of a sample of the guide made with simulated
            models, relative to the page; a sentence then points to it.
        labels: as for `render_page`; the table of models lists the models of
            the unfinished runs.
        question_file: the edition was made from a question file, so its
            questions and answers were written by a person.
        author, code_link: as for `render_page`.
    """
    sample = (
        f'<p>A <a href="{escape(sample_link, quote=True)}">sample of the guide</a>, made with '
        "simulated models, shows what the results will look like. It says nothing about any "
        "real model.</p>"
        if sample_link
        else ""
    )
    body = (
        "<main><h1>Accuracy guide by subject</h1>"
        '<p class="lead">How often each AI model answered course questions correctly, wrongly '
        "or not at all, measured subject by subject. Every answer is checked by computation, "
        "not by another model.</p>"
        f'<p class="meta">Edition {escape(edition)}.</p>'
        "<h2>No results yet</h2>"
        "<p>No model has been measured yet. This page will show the results as soon as the "
        f"first answers are in.</p>{sample}"
        f"{_models(_sorted(_progress_rows(progress, labels or {}, set())))}"
        f"{_progress(progress)}{_method(rules, None, question_file=question_file)}"
        f"{_independence()}{_about(author, code_link)}"
        '</main><div id="tip" role="tooltip"></div>'
    )
    return _document(f"Accuracy guide by subject, edition {escape(edition)}", body)
