"""The guide as one self-contained web page.

The page loads nothing from elsewhere: no script, font or image; even the
icon of its browser tab is written into it (see `icon`).  With the pages
around it, a page takes its two typefaces from the folder `fonts` of the
site itself (see `fonts`), and from no other site.  Its only
links to other sites are the pages that name the chat apps of a model, and
they send no referrer; with the pages around it (see `site`), a menu links
them, and a citation names the public address when it is given.  Every text
that comes from a log (a model name, a file name) is escaped before it is
written, and the small script that shows details on hover writes them with
``textContent``.

The page opens with a table that a reader can take in at a glance: the share
of right answers of each model in each subject, and two marks, the leading
group and the warning.  Both the share and the marks are given only on complete
runs; a run that is not complete has its counts there.  The details follow
below it.

Colours follow one rule for the whole page: blue marks wrong answers, orange
declined answers, green-blue unreadable replies, and correct answers are the
plain track that remains.  Red appears only with the warning sign and green
only with the sign of the leading group, each beside its word.
"""

from __future__ import annotations

import json
import re
import uuid
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from fractions import Fraction
from html import escape
from importlib import resources
from itertools import combinations
from math import ceil
from typing import Any
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

from . import fonts
from .answers.check import Outcome
from .answers.quantity import QUANTITY_TOLERANCE
from .daily import (
    GEOMETRY_SUBJECT_TEMPLATES,
    STATISTICS_SUBJECT_TEMPLATES,
    SUBJECT_TEMPLATES,
    TOPICS,
    UNIT_SUBJECT_TEMPLATES,
    Daily,
    DailyQuestion,
    Event,
    GraphQuestion,
    PictureQuestion,
    PracticeQuestion,
    Reply,
    answered_questions,
)
from .edition import made_from_question_file
from .graphs import (
    INTEGRAL,
    PER_KIND,
    SLOPE,
    SOLUTIONS,
    VALUE,
    graph_hint,
    graph_prompt,
    graph_svg,
    graph_way,
)
from .icon import icon_links, logo
from .inner_style import INNER_STYLE
from .mathml import _MATH, Unknown, latex_to_mathml, text_with_math
from .naming import DESCRIPTION, EARLIER_PROGRAM, NAME, PROGRAM, PROGRAM_AUTHOR, TITLE
from .pictures import FORM_HINT, PER_LEVEL, picture_prompt, picture_svg, way_to_answer
from .questions import (
    GEOMETRY_GENERATOR_VERSION,
    STATISTICS_GENERATOR_VERSION,
    UNITS_GENERATOR_VERSION,
)
from .report import (
    INDEPENDENCE_NOTE,
    REPLIES_NOTE,
    CourseSecond,
    GraphReport,
    GraphResult,
    ModelResult,
    PictureReport,
    PictureResult,
    ReadersRun,
    Report,
    Share,
    SubjectResult,
    SuggestionReport,
    SuggestionResult,
    answers_in,
    awaited,
    complete,
    continued,
    default_effort,
    editions,
    effort_label,
    effort_of,
    efforts_shown,
    finished_runs,
    further_warnings,
    grouped,
    have_given,
    interval,
    listed_identifier,
    percent,
    repeats_sentence,
    shown_name,
    stopped,
    subject_order,
    to_come,
    unfinished_note,
    warning_needs,
)
from .stats import binomial_upper_tail, smallest_count_with_tail_below, wilson_interval
from .suggestion import EVERY_QUESTION_VERSION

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
    ("incorrect", "wrong_unit"): "A unit of another kind of quantity",
    ("incorrect", "claims_no_value"): "Says that no value exists",
    ("declined", "declined"): "Answered UNKNOWN",
    ("declined", "provider_refusal"): "Stopped by the provider's content filter",
    ("invalid", "no_final_answer"): "No final answer line",
    ("invalid", "truncated"): "Cut off at a length limit",
    ("invalid", "unreadable"): "Final answer could not be read",
    ("invalid", "not_exact"): "Decimal form of the right value",
    ("invalid", "not_evaluated"): "Left unevaluated",
    ("invalid", "no_unit"): "A number without its unit",
    ("invalid", "too_few_figures"): "Too few figures to tell",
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

_LEAD_ICON = (
    '<svg class="tick" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">'
    '<circle class="tick-body" cx="8" cy="8" r="7.3"/>'
    '<path class="tick-mark" d="M4.7 8.4 7 10.7l4.3-5"/></svg>'
)

_STYLE = """
*,*::before,*::after{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
.guide{
  color-scheme:light;
  --surface:#ffffff;--ink:#1b2540;--ink-2:#586176;--hairline:#e1e5ed;--axis:#b7bfcc;
  --rule:#1b2540;--grid:#e1e8f3;--band:#f6f8fc;
  --wrong:#257de0;--declined:#ec6622;--unreadable:#00a583;--track:#d8dde6;
  --critical:#dc3c3d;--critical-ink:#a3211f;--critical-wash:#fdeeed;
  --good:#1e7a40;--good-wash:#e8f4ec;
  --notice:#fbb315;--notice-ink:#0b0b0b;--wash:rgba(27,37,64,.04);
  --accent:#ffd54a;--accent-ink:#1b2540;--accent-wash:#fff6d1;--wrong-ink:#0b4fb3;
  --foot:#1b2540;--foot-ink:#ffffff;--foot-2:#d5dbe8;--foot-3:#b4bdd0;
  --display:"Besley",Charter,"Bitstream Charter","Sitka Text",Cambria,"Noto Serif","DejaVu Serif",
    serif;
  --sans:"Libre Franklin",system-ui,-apple-system,"Segoe UI",Roboto,"Noto Sans",sans-serif;
}
@media (prefers-color-scheme:dark){
  :root:where(:not([data-theme="light"])) .guide{
    color-scheme:dark;
    --surface:#151a24;--ink:#e8ecf4;--ink-2:#9ba4b6;--hairline:#283041;--axis:#4b5569;
    --rule:#cdd5e3;--grid:#212839;--band:#181e2a;
    --wrong:#338ced;--declined:#e76624;--unreadable:#00a888;--track:#3a4356;
    --critical:#e5484d;--critical-ink:#ff9d96;--critical-wash:rgba(229,72,77,.15);
    --good:#58c886;--good-wash:rgba(88,200,134,.13);--wash:rgba(255,255,255,.05);
    --accent-wash:rgba(255,213,74,.14);--wrong-ink:#8dbcf7;--foot:#0e121a;
  }
}
:root[data-theme="dark"] .guide{
  color-scheme:dark;
  --surface:#151a24;--ink:#e8ecf4;--ink-2:#9ba4b6;--hairline:#283041;--axis:#4b5569;
  --rule:#cdd5e3;--grid:#212839;--band:#181e2a;
  --wrong:#338ced;--declined:#e76624;--unreadable:#00a888;--track:#3a4356;
  --critical:#e5484d;--critical-ink:#ff9d96;--critical-wash:rgba(229,72,77,.15);
  --good:#58c886;--good-wash:rgba(88,200,134,.13);--wash:rgba(255,255,255,.05);
  --accent-wash:rgba(255,213,74,.14);--wrong-ink:#8dbcf7;--foot:#0e121a;
}
body.guide{margin:0;background:var(--surface);color:var(--ink);font:1.0625rem/1.5 var(--sans)}
.wrap,.guide main{max-width:73.75rem;margin:0 auto;padding:0 2rem}
.guide main{padding-bottom:6rem}
.guide p,.guide li,.guide dd{max-width:40rem}
.band{background-color:var(--band);border-bottom:2px solid var(--rule);overflow-x:clip;
  background-image:linear-gradient(var(--grid) 1px,transparent 1px),
    linear-gradient(90deg,var(--grid) 1px,transparent 1px);
  background-size:1.5rem 1.5rem}
.masthead{background:var(--surface);border-bottom:1px solid var(--hairline)}
.masthead .top{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;
  gap:.5rem 2rem;padding-top:1.125rem;padding-bottom:1.125rem}
.band>.wrap{padding-top:2.25rem;padding-bottom:3rem}
.guide .brand{font:800 1.375rem/1.2 var(--display);margin:0}
.guide h1{font:800 clamp(1.875rem,3.4vw,2.75rem)/1.1 var(--display);letter-spacing:-.01em;
  margin:0 0 1rem;max-width:24ch;text-wrap:balance}
.guide .lead{font-size:1.3125rem;line-height:1.45;max-width:38rem;margin:0 0 1rem;
  text-wrap:pretty}
.guide .meta{font:.875rem/1.5 var(--sans);color:var(--ink-2);margin:0;max-width:46rem}
.guide .so-far{font:600 .9375rem/1.5 var(--sans);margin:0 0 .5rem}
.guide h2{font:800 clamp(1.625rem,2.6vw,2.125rem)/1.15 var(--display);letter-spacing:-.005em;
  margin:4.5rem 0 .75rem}
.guide h3{font:800 1.375rem/1.25 var(--display);margin:3.25rem 0 .5rem}
.guide a{color:inherit}
.guide code{font-size:.875em}
.guide li code{overflow-wrap:anywhere}
.guide :focus-visible{outline:2px solid var(--ink);outline-offset:2px}
.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
.guide a.skip{position:absolute;left:.5rem;top:-4rem;z-index:5;padding:.45rem .8rem;
  background:var(--surface);color:var(--ink);font:600 .9375rem/1.4 var(--sans)}
.guide a.skip:focus{top:.5rem}

.simulated{background:var(--notice);color:var(--notice-ink);font:600 .9375rem/1.45 var(--sans)}
.simulated div{max-width:73.75rem;margin:0 auto;padding:.75rem 2rem}
.simulated .sign-body{fill:var(--notice-ink)}
.simulated .sign-mark{stroke:var(--notice)}
.simulated .sign-dot{fill:var(--notice)}

.sign{vertical-align:-2px;margin-right:.3rem;flex:none}
.sign-body{fill:var(--critical)}
.sign-mark{stroke:var(--surface);stroke-width:1.6;stroke-linecap:round;fill:none}
.sign-dot{fill:var(--surface)}
.flag{font:600 .75rem/1.3 var(--sans);white-space:nowrap}
.tag{font:.75rem/1.3 var(--sans);color:var(--ink-2);white-space:nowrap}
.effort{display:block;margin-top:.125rem;font:400 .75rem/1.3 var(--sans);color:var(--ink-2)}
.guide tr:has(+tr.again)>th{border-bottom-color:transparent}
@media (min-width:40.0625rem){
  .guide tr.again>th .who{position:absolute;width:1px;height:1px;overflow:hidden;
    clip-path:inset(50%);white-space:nowrap}
  .guide tr.again>th .effort{margin-top:0}
  .guide .card:not(.card-one) td.is-lead .score::after{content:"";display:inline-block;
    width:.32rem;height:.64rem;margin-left:.55rem;border:solid var(--good);
    border-width:0 .15rem .15rem 0;transform:translateY(-.06rem) rotate(40deg)}
  .guide .card:not(.card-one) .mark-lead{position:absolute;width:1px;height:1px;overflow:hidden;
    clip-path:inset(50%);white-space:nowrap}
  .guide .card:not(.card-one) tbody th{max-width:none}
  .guide .card:not(.card-one) tbody th .who{white-space:nowrap}}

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
.guide tbody th{font-weight:500;white-space:normal;min-width:11rem;overflow-wrap:anywhere}
.guide .wide tbody th{min-width:11rem}
.key{white-space:nowrap}
.guide th:first-child,.guide td:first-child{padding-left:0}
.guide td.num,.guide th.num{text-align:right}
.guide td.quiet{color:var(--ink-2)}
.guide tbody tr:hover{background:var(--wash)}
.wide thead th.num{max-width:9rem;overflow-wrap:normal}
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
.guide figure+.meta{margin-top:.875rem}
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
.plot-head span{position:absolute;bottom:.3rem;white-space:nowrap;padding-right:.3rem;
  transform:translateX(-100%)}
.plot-axis{height:1.75rem}
.plot-axis span{position:absolute;top:.4rem;transform:translateX(-50%)}
.plot-axis span:first-child{transform:none}
.plot-axis span:last-child{transform:translateX(-100%)}
@media (max-width:28rem){
  .plot-axis span:first-child:nth-last-child(n+5)~span:nth-child(even){visibility:hidden}
}

.found{margin:4rem 0 0}
.found h2{margin:0 0 .5rem}
.found-lead{font-size:1.1875rem;max-width:40em;margin:0 0 1.5rem}
.found-list{list-style:none;margin:0;padding:0;border-top:2px solid var(--rule);
  border-bottom:2px solid var(--rule)}
.found-list li{display:grid;grid-template-columns:minmax(0,15rem) minmax(0,1fr) minmax(0,17.5rem);
  gap:.5rem 2.5rem;align-items:start;max-width:none;padding:1.5rem 0 1.375rem}
.found-list li+li{border-top:1px solid var(--hairline)}
.found-list h3{font:800 1.3125rem/1.2 var(--display);margin:0;text-wrap:balance}
.found-what p{margin:0;max-width:34em;font-size:1.0625rem;line-height:1.55;text-wrap:pretty}
.found-what .found-more{margin-top:.5rem;font:600 .9375rem/1.4 var(--sans)}
.found-counts{margin:0;display:grid;gap:.75rem}
.found-counts dt{font:.875rem/1.35 var(--sans);color:var(--ink-2);margin:0 0 .25rem}
.found-counts dd{margin:0;display:flex;align-items:center;gap:.625rem;
  font:1.0625rem/1.3 var(--sans);font-variant-numeric:tabular-nums}
.found-counts b{font-weight:700}
.found-note{font:.875rem/1.5 var(--sans);color:var(--ink-2);max-width:46em;margin:.875rem 0 0}
@media (max-width:60rem){
  .found-list li{grid-template-columns:minmax(0,1fr) minmax(0,15rem);gap:.5rem 2rem}
  .found-list h3{grid-column:1 / -1}
}
@media (max-width:40rem){
  .found{margin-top:3rem}
  .found-list li{grid-template-columns:minmax(0,1fr);padding:1.25rem 0}
  .found-counts{grid-template-columns:repeat(auto-fit,minmax(9.5rem,1fr));margin-top:.375rem}
}

.guide h2.card-head{margin:4rem 0 .5rem}
.guide .card-lead{font-size:1.1875rem;max-width:42em;margin:0 0 1.25rem}
.card-scroll{overflow-x:auto;margin:1rem 0 0}
.scroll,.card-scroll{position:relative;
  background:linear-gradient(90deg,var(--surface) 40%,transparent) 0 0/3rem 100% no-repeat local,
    linear-gradient(270deg,var(--surface) 40%,transparent) 100% 0/3rem 100% no-repeat local,
    linear-gradient(90deg,var(--axis),transparent) 0 0/.625rem 100% no-repeat scroll,
    linear-gradient(270deg,var(--axis),transparent) 100% 0/.625rem 100% no-repeat scroll}
.guide .card{width:100%;border-top:2px solid var(--rule);border-bottom:2px solid var(--rule)}
.guide .card thead th{font:600 .875rem/1.3 var(--sans);vertical-align:bottom;
  padding:.75rem .75rem .6rem;border-bottom:2px solid var(--rule);min-width:6.75rem}
.guide .card thead th:first-child{padding-left:0;min-width:9.5rem}
.guide .card th.all,.guide .card td.all{border-left:2px solid var(--rule)}
.guide .card tbody th{font:600 1rem/1.3 var(--sans);vertical-align:top;
  padding:.85rem 1rem .85rem 0;min-width:9.5rem;max-width:13rem;overflow-wrap:normal}
.guide .card td{vertical-align:top;white-space:normal;padding:.75rem;
  border-left:1px solid var(--hairline)}
.guide .card tbody tr:last-child th,.guide .card tbody tr:last-child td{border-bottom:0}
.guide .card td.is-lead{background:var(--good-wash)}
.guide .card td.is-warn{background:var(--critical-wash)}
.score{display:block;font:700 1.1875rem/1.2 var(--sans);
  font-variant-numeric:tabular-nums}
.guide .counted .score{font-size:1.0625rem;white-space:nowrap}
.cell-note{display:block;margin-top:.3rem;font:.8125rem/1.35 var(--sans);color:var(--ink-2)}
.guide td.num .cell-note{margin-top:.125rem;white-space:nowrap}
.guide .cell-wrong{color:var(--wrong-ink);font-weight:700}
.cell-state{display:block;font:600 .875rem/1.3 var(--sans);color:var(--ink-2)}
.idle .cell-state{font-weight:400}
.bar{display:block;height:4px;margin-top:.5rem;border-radius:2px;background:var(--track);
  overflow:hidden;max-width:7rem}
.bar i{display:block;height:100%;background:var(--ink-2)}
.mark{display:flex;align-items:center;gap:.3rem;margin-top:.5rem;font:600 .75rem/1.2 var(--sans)}
.mark .sign{margin:0}
.mark-lead{color:var(--good)}
.mark-warn{color:var(--critical-ink)}
.tick{vertical-align:-2px;flex:none}
.tick-body{fill:var(--good)}
.tick-mark{stroke:var(--surface);stroke-width:1.8;fill:none;stroke-linecap:round;
  stroke-linejoin:round}
.legend{list-style:none;padding:0;margin:1rem 0 0;font:.8125rem/1.5 var(--sans);
  color:var(--ink-2);max-width:52rem}
.legend li{display:grid;grid-template-columns:1.375rem 1fr;margin:.375rem 0;max-width:none}
.legend .sign,.legend .tick{margin:.2rem 0 0}

.guidance{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(26rem,100%),1fr));
  gap:1.25rem;margin:4.5rem 0 0}
.guidance section{border:2px solid var(--rule);border-radius:1rem;padding:1.75rem}
.guide .guidance h2{font:800 1.625rem/1.2 var(--display);margin:0 0 .75rem}
.guidance p{margin:0 0 .75rem}
.guidance p:last-child{margin-bottom:0}
.facts{margin:3.5rem 0 0}
.facts dl{display:grid;grid-template-columns:minmax(7.5rem,10rem) minmax(0,40rem);margin:.75rem 0 0}
.facts dt{font:600 .9375rem/1.6 var(--sans);padding:.55rem 1rem .55rem 0;
  border-top:1px solid var(--hairline)}
.facts dd{margin:0;padding:.55rem 0;border-top:1px solid var(--hairline)}
.details{margin-top:5rem;border-top:2px solid var(--rule)}
.guide .details>h2:first-child{margin-top:1.75rem}

#tip{position:fixed;left:0;top:0;z-index:10;visibility:hidden;
  background:var(--ink);color:var(--surface);font:.8125rem/1.4 var(--sans);
  padding:.5rem .65rem;border-radius:6px;max-width:19rem}
#tip.on{visibility:visible}
#tip strong{display:block;font-size:.9375rem;font-weight:600}
#tip span{display:block;opacity:.82}
@media (max-width:40rem){
  .wrap,.guide main,.simulated div{padding-left:1.25rem;padding-right:1.25rem}
  .masthead .top{padding-top:.875rem;padding-bottom:.875rem}
  .band>.wrap{padding-top:1.5rem;padding-bottom:2rem}
  .guide .lead{font-size:1.1875rem}
  .card-scroll{overflow:visible}
  .guide .card thead{position:absolute;width:1px;height:1px;overflow:hidden;
    clip-path:inset(50%);white-space:nowrap}
  .guide .card,.guide .card tbody,.guide .card tr,.guide .card th,.guide .card td{display:block}
  .guide .card{border-bottom:0}
  .guide .card tbody tr{padding:.875rem 0 .5rem;border-bottom:2px solid var(--rule)}
  .guide .card tbody tr:hover{background:none}
  .guide .card tbody th{max-width:none;min-width:0;padding:0 0 .5rem;border:0}
  .guide .card td,.guide .card td.all{display:grid;
    grid-template-columns:minmax(0,9rem) minmax(0,1fr);column-gap:.75rem;border:0;
    border-top:1px solid var(--hairline);padding:.55rem .5rem;min-width:0}
  .guide .card td::before{content:attr(data-label);grid-row:1 / span 6;
    font:.8125rem/1.35 var(--sans);color:var(--ink-2)}
  .guide .card td>*{grid-column:2}
  .score{font-size:1.25rem}
  .bar{max-width:none}
  .guide .card td.idle{display:none}
  .facts dl{grid-template-columns:1fr}
  .facts dt{padding-bottom:0}
  .facts dd{border-top:0;padding-top:.125rem}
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
.guide .today-link{font:600 .9375rem/1.5 var(--sans);margin:1.25rem 0 0}
.today{margin:3.5rem 0 0;max-width:46rem}
.guide .today h2{margin:0 0 .25rem}
.guide .today p{max-width:none}
.today-about{font:.875rem/1.5 var(--sans);color:var(--ink-2);margin:0 0 1rem}
.exercise{background-color:var(--band);border:2px solid var(--rule);border-radius:1rem;
  background-image:linear-gradient(var(--grid) 1px,transparent 1px),
    linear-gradient(90deg,var(--grid) 1px,transparent 1px);
  background-size:1.5rem 1.5rem;padding:1.375rem 1.5rem;margin:0 0 1.125rem;
  font-size:1.1875rem;line-height:1.75;overflow-x:auto}
.guide .exercise p{margin:0}
.guide math{font-size:1.05em}
.exercise math,.reveal math{math-style:normal}
.guide .today-try{margin:0 0 1rem}
.reveal{border-top:2px solid var(--rule);border-bottom:1px solid var(--hairline)}
.reveal>summary{font:600 1rem/1.4 var(--sans);padding:.8rem 0}
.reveal-body{padding:0 0 1rem}
.guide .right{margin:-.125rem 0 .375rem}
.guide .replies{margin:0 0 1rem;width:100%}
.guide .replies td.given{white-space:normal;overflow-wrap:anywhere}
.guide .replies th:first-child{padding-left:.625rem}
.guide .replies tr:has(.o-incorrect){background:var(--critical-wash)}
.guide .replies tr:has(.o-incorrect) code{font-weight:700}
.o-correct{color:var(--good);font-weight:600}
.o-incorrect{color:var(--critical-ink);font-weight:600}
.o-declined,.o-invalid{color:var(--ink-2);font-weight:600}
.working,.where{margin:.5rem 0 0;border-top:1px solid var(--hairline)}
.working>summary,.where>summary{font:.9375rem/1.4 var(--sans);padding:.6rem 0}
.where p,.reveal .right{overflow-x:auto;padding-block:.375rem}
.guide .where p{margin:.625rem 0}
.guide pre.reply{font:.8125rem/1.55 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  white-space:pre-wrap;overflow-wrap:anywhere;max-height:28rem;overflow:auto;margin:0 0 .5rem;
  padding:.75rem 1rem;background:var(--wash);border-radius:4px}
.reply-note,.checked-by{font:.8125rem/1.45 var(--sans);color:var(--ink-2);margin:0 0 .75rem}
.guide .today-turns{font:.875rem/1.5 var(--sans);color:var(--ink-2);margin:.75rem 0 0}
.guide .report-mistake{font:.875rem/1.5 var(--sans);color:var(--ink-2);margin:1rem 0 0;
  overflow-wrap:anywhere}
.guide [hidden]{display:none!important}
.try{margin:0 0 1.25rem}
.try label{display:block;font:600 .9375rem/1.4 var(--sans);margin:0 0 .375rem}
.try-row{display:flex;flex-wrap:wrap;gap:.625rem;max-width:34rem}
.try input{flex:1 1 12rem;min-width:0;min-height:3rem;margin:0;color:var(--ink);
  background:var(--surface);
  font:1.0625rem/1.4 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  border:2px solid var(--rule);border-radius:.625rem;padding:.5rem .875rem}
.try input:focus-visible{border-color:var(--ink)}
.guide button{font:700 1rem/1.2 var(--sans);color:var(--ink);background:var(--surface);
  border:2px solid var(--rule);border-radius:.625rem;min-height:3rem;padding:.5rem 1.25rem;
  margin:0;cursor:pointer}
.guide button:hover{background:var(--accent-wash)}
.guide .try button{background:var(--ink);border-color:var(--ink);color:var(--surface);
  padding:.5rem 1.5rem}
.guide .try button:hover{background:var(--ink-2);border-color:var(--ink-2)}
.guide .try-hint{font:.8125rem/1.45 var(--sans);color:var(--ink-2);margin:.5rem 0 0;
  max-width:34rem}
.guide .try-result{font:600 .9375rem/1.45 var(--sans);margin:.5rem 0 0;max-width:34rem}
.guide .try-result:empty{margin:0}
.guide .try-right,.guide .try-wrong{padding:.7rem .875rem;border-radius:.625rem}
.try-right{color:var(--good);background:var(--good-wash)}
.try-wrong{color:var(--critical-ink);background:var(--critical-wash)}
.practice{max-width:46rem;margin:2.5rem 0 0}
.practice-bar{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;
  gap:.5rem 1.5rem;border-bottom:1px solid var(--hairline);padding:0 0 .75rem;margin:0 0 1.75rem}
.guide .practice-position{font:600 .9375rem/1.5 var(--sans);margin:0}
.practice-only{font:.9375rem/1.5 var(--sans);display:flex;gap:.5rem;align-items:baseline}
.practice-item{margin:0 0 3rem}
.practising .practice-item{margin:0}
.guide .practice-item h2{margin:0 0 .25rem}
.guide .practice-item h2:focus{outline:none}
.guide .practice-note{font:.875rem/1.5 var(--sans);color:var(--ink-2);margin:0 0 1rem}
.practice-steps{display:flex;flex-wrap:wrap;gap:.75rem;margin:1.75rem 0 0}
.guide .practice-next{background:var(--ink);color:var(--surface)}
.guide .practice-next:hover{background:var(--ink-2);border-color:var(--ink-2)}
.guide .practice-link{font:600 .9375rem/1.5 var(--sans);margin:1rem 0 0}
.guide pre.prompt-words{font:.875rem/1.55 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  white-space:pre-wrap;margin:.5rem 0;padding:.75rem 1rem;background:var(--wash);
  border-left:3px solid var(--rule);max-width:40rem}
.guide pre.prompt-words+button{margin:0 0 .75rem}
.news{margin:3.5rem 0 0;max-width:46rem}
.guide .news h2{margin:0 0 .5rem}
.news ul{list-style:none;padding:0;margin:.75rem 0 0}
.news li{display:grid;grid-template-columns:9.5rem minmax(0,1fr);column-gap:1rem;
  padding:.6rem 0;border-top:1px solid var(--hairline);max-width:none}
.news li:last-child{border-bottom:1px solid var(--hairline)}
.news time{font:600 .875rem/1.75 var(--sans);color:var(--ink-2);white-space:nowrap}
.guide .news-feed{font:.875rem/1.5 var(--sans);color:var(--ink-2);margin:.75rem 0 0}
@media (max-width:40rem){
  .news li{grid-template-columns:1fr}
  .exercise{font-size:1.0625rem;padding:1rem 1.125rem}
}
.logo{display:inline-block;width:1.45em;height:1.45em;margin:-.075em .42em -.075em 0;
  vertical-align:-.3em}
.guide .brand a{text-decoration:none}
.guide .brand a:hover{text-decoration:underline}
.menu ul{list-style:none;margin:0;padding:0;display:flex;flex-wrap:wrap;gap:.25rem 1.625rem;
  font:1rem/1.6 var(--sans)}
.guide .menu li{max-width:none}
.menu a{color:var(--ink);text-decoration:none}
.menu a:hover{text-decoration:underline;text-underline-offset:.35em}
.menu a[aria-current]{font-weight:700;text-decoration:underline;
  text-decoration-thickness:2px;text-underline-offset:.35em}
.guide .today-links{font:.875rem/1.5 var(--sans);margin:.375rem 0 0}
.question{margin-top:2.5rem}
.guide .cite-words,.facts dd{overflow-wrap:anywhere}
.bibtex{border-top:1px solid var(--hairline);margin:.75rem 0 0;max-width:46rem}
.bibtex>summary{font:.9375rem/1.4 var(--sans);padding:.6rem 0}
.cite-other{display:block;font:.875rem/1.5 var(--sans);margin:.375rem 0 0}
.dated{list-style:none;padding:0;margin:.75rem 0 0;max-width:46rem}
.dated li{display:grid;grid-template-columns:9.5rem minmax(0,1fr);column-gap:1rem;
  padding:.6rem 0;border-top:1px solid var(--hairline);max-width:none}
.dated li:last-child{border-bottom:1px solid var(--hairline)}
.dated time{font:600 .875rem/1.75 var(--sans);color:var(--ink-2);white-space:nowrap}
.qid{display:block;font:.8125rem/1.45 var(--sans);color:var(--ink-2);overflow-wrap:anywhere}
.guide code.digest{overflow-wrap:anywhere}
.guide .versions td.text{max-width:30rem}
.guide .versions code{overflow-wrap:anywhere}
.files dt{font-weight:400}
.trail ol{list-style:none;margin:0 0 .875rem;padding:0;display:flex;flex-wrap:wrap;
  gap:.125rem .5rem;font:.9375rem/1.5 var(--sans);color:var(--ink-2)}
.guide .trail li{max-width:none}
.trail li+li::before{content:"\u203a";margin-right:.5rem}
.trail a{color:var(--ink-2);text-decoration-color:var(--ink-2);text-underline-offset:.2em}
.trail a:hover{color:var(--ink);text-decoration-color:currentColor}
.guide .by-subject{font:.9375rem/1.6 var(--sans);margin:1.25rem 0 0}
.guide h1.day-title{max-width:none}
.item{display:grid;grid-template-columns:minmax(0,46rem) minmax(0,20rem);column-gap:3.5rem;
  align-items:start;margin:2.5rem 0 0}
.guide .item .question{margin:0}
.side{font:.875rem/1.5 var(--sans)}
.side-part{border-top:2px solid var(--rule);padding:.625rem 0 0;margin:0 0 2.25rem}
.guide .side h2{font:700 1.125rem/1.3 var(--display);letter-spacing:0;margin:0 0 .25rem}
.side dl{display:grid;grid-template-columns:5.5rem minmax(0,1fr);column-gap:1rem;margin:0}
.side dt{font-weight:600;padding:.4rem 0;border-top:1px solid var(--hairline)}
.guide .side dd{margin:0;padding:.4rem 0;border-top:1px solid var(--hairline);max-width:none}
.side dt:first-child,.side dt:first-child+dd{border-top:0}
.side-day{display:block;color:var(--ink-2)}
.guide .side p{margin:.5rem 0 0}
.guide .side .cite-words{font:.9375rem/1.5 var(--sans);margin:.25rem 0 0}
@media (max-width:60rem){
  .item{grid-template-columns:minmax(0,1fr)}
  .side{margin-top:3.5rem;max-width:40rem}
}
@media (max-width:40rem){
  .dated li{grid-template-columns:1fr}
}
.pick{margin:4.5rem 0 0}
.guide .pick h2{margin:0 0 .5rem}
.guide .pick-lead{font-size:1.1875rem;max-width:40em;margin:0 0 1.75rem}
.pick-list{list-style:none;margin:0;padding:0;columns:2 28rem;column-gap:3.5rem}
.guide .pick-list li{max-width:none;break-inside:avoid}
.pick-list a{display:flex;align-items:baseline;gap:.625rem;padding:.4rem 0;text-decoration:none}
.pick-name{font:700 1.1875rem/1.35 var(--display)}
.pick-dots{flex:1 1 1.5rem;min-width:1.5rem;border-bottom:2px dotted var(--axis)}
.pick-state{font:.875rem/1.35 var(--sans);color:var(--ink-2);white-space:nowrap}
.pick-list a:hover .pick-name,.pick-list a:focus-visible .pick-name{text-decoration:underline;
  text-decoration-thickness:2px;text-underline-offset:.2em}
.pick-list a:hover .pick-dots{border-bottom-color:var(--ink-2)}
.guide .card thead th a{text-decoration-color:var(--ink-2);text-underline-offset:.2em}
.guide .card thead th a:hover{text-decoration-color:currentColor}
.guide .topics{margin:0 0 1rem;max-width:40rem}
.guide .card-one{width:auto;min-width:min(100%,36rem)}
.guide .card-one td{min-width:15rem}
@media (max-width:40rem){
  .pick-list a{display:block;padding:.45rem 0}
  .pick-name,.pick-state{display:block}
  .pick-dots{display:none}
  .guide .card-one td,.guide .card-one td.idle{display:block;border-top:0;padding:0 0 .25rem}
  .guide .card-one td::before{content:none}
}
.picture{background:var(--surface);border:1px solid var(--hairline);padding:.75rem;
  margin:0 0 .875rem;overflow-x:auto}
.picture svg{display:block;height:auto;margin:0 auto;
  width:max(100%,calc(var(--wide)*.5px));max-width:calc(var(--wide)*1px)}
.guide .exercise p.picture-hint{display:none;font:.8125rem/1.45 var(--sans);
  color:var(--ink-2);margin:0 0 .625rem}
.guide .verdict{display:block;margin-top:.125rem;font:600 .8125rem/1.35 var(--sans)}
@media (max-width:40rem){.guide .exercise p.picture-hint{display:block}
  .plot{grid-template-columns:minmax(0,8rem) minmax(0,1fr)}
  .guide .replies tbody th{min-width:0}}
.hero{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr);gap:3rem 3.5rem;
  align-items:center;padding:1.75rem 0 1.5rem}
.hero>:only-child{grid-column:1 / -1}
.hero-text{min-width:0}
.guide .hero h1{font-size:clamp(2.25rem,4.2vw,3.5rem);line-height:1.06;max-width:none}
.guide .hero .lead{max-width:31em}
.guide .hero-go{display:flex;flex-wrap:wrap;gap:.875rem;margin:1.5rem 0 1.375rem;max-width:none}
.guide .hero-apps{display:flex;flex-wrap:wrap;gap:.25rem 1.5rem}
.guide a.button{display:inline-flex;align-items:center;min-height:3.25rem;padding:0 1.375rem;
  border:2px solid var(--rule);border-radius:.75rem;background:var(--surface);color:var(--ink);
  font:600 1.125rem/1.2 var(--sans);text-decoration:none}
.guide a.button:hover{background:var(--accent-wash)}
.guide a.button-main{background:var(--accent);color:var(--accent-ink);font-weight:700;
  padding:0 1.625rem}
.guide a.button-main:hover{background:var(--accent);box-shadow:inset 0 -4rem rgba(27,37,64,.08)}
.sheet{position:relative;min-width:0}
.sheet::before{content:"";position:absolute;inset:.625rem -.5rem -.625rem .5rem;
  background:var(--surface);border:2px solid var(--rule);border-radius:1.125rem;
  transform:rotate(2.2deg)}
.sheet-page{position:relative;display:flex;flex-direction:column;gap:1.125rem;
  background:var(--surface);border:2px solid var(--rule);border-radius:1.125rem;
  padding:1.75rem 1.875rem 1.625rem}
.guide .sheet p{margin:0;max-width:none}
.guide .sheet-head{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;
  gap:.5rem 1rem;font-size:.9375rem;color:var(--ink-2)}
.sheet-tag{display:inline-flex;align-items:center;min-height:1.875rem;padding:0 .75rem;
  border-radius:999px;background:var(--accent);color:var(--accent-ink);font-weight:700}
.guide .sheet-about{font-size:.9375rem;color:var(--ink-2)}
.sheet-task{font-size:1.3125rem;line-height:1.7;overflow-x:auto;padding-block:.375rem;
  margin-block:-.375rem}
.sheet-marks{display:flex;flex-wrap:wrap;align-items:center;gap:.625rem .875rem;padding:.875rem 0;
  border-top:1px solid var(--hairline);border-bottom:1px solid var(--hairline);
  font:600 1rem/1.4 var(--sans)}
.marks{display:flex;flex-wrap:wrap;gap:.375rem}
.marks i{position:relative;width:1.625rem;height:1.625rem;border:2px solid var(--rule);
  border-radius:50%}
.marks .m-correct::after{content:"";position:absolute;left:.5rem;top:.2rem;width:.34rem;
  height:.7rem;border:solid var(--ink);border-width:0 .15rem .15rem 0;transform:rotate(40deg)}
.marks .m-incorrect{background:var(--critical);border-color:var(--critical)}
.marks .m-incorrect::before,.marks .m-incorrect::after{content:"";position:absolute;left:50%;
  top:50%;width:.8rem;height:.15rem;margin:-.075rem 0 0 -.4rem;border-radius:1px;
  background:#fff;transform:rotate(45deg)}
.marks .m-incorrect::after{transform:rotate(-45deg)}
.marks .m-none{border-style:dashed;border-color:var(--axis)}
.sheet .try{margin:0}
.guide .sheet .try-hint,.guide .sheet .try-result:not(:empty){margin-top:.5rem}
.guide .sheet-more{font:600 1rem/1.4 var(--sans)}
.pick .tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(20rem,100%),1fr));
  gap:1.25rem;columns:auto}
.pick .tiles a{display:flex;flex-direction:column;align-items:stretch;gap:.75rem;height:100%;
  padding:1.375rem 1.5rem 1.25rem;border:2px solid var(--rule);border-radius:1rem;
  background:var(--surface)}
.pick .tiles a:hover{background:var(--accent-wash)}
.pick .tiles a:hover .pick-name,.pick .tiles a:focus-visible .pick-name{text-decoration:none}
.art{order:-1;flex:none;width:7.5rem;height:4rem;fill:none;stroke:var(--ink);stroke-width:2.2;
  stroke-linecap:round;stroke-linejoin:round}
.art .art-axis{stroke:var(--axis);stroke-width:1.5}
.art .art-fill{fill:var(--accent)}
.pick .tiles .pick-name{display:block;font:800 1.4375rem/1.2 var(--display)}
.pick-topics{display:block;flex-grow:1;font:1rem/1.5 var(--sans);color:var(--ink-2)}
.pick .tiles .pick-state{display:block;font:600 .9375rem/1.4 var(--sans);color:var(--ink);
  white-space:normal;padding-top:.75rem;border-top:1px solid var(--hairline)}
.guide .pick-all{max-width:none;margin:1.75rem 0 0}
.more{margin:4.5rem 0 0}
.guide .more h2{margin:0 0 1.5rem}
.more-list{list-style:none;margin:0;padding:0;display:grid;
  grid-template-columns:repeat(auto-fit,minmax(min(20rem,100%),1fr));gap:1.25rem}
.guide .more-list li{max-width:none}
.more-list a{display:flex;flex-direction:column;gap:.625rem;height:100%;padding:1.5rem;
  border-radius:1rem;background:var(--band);text-decoration:none}
.more-list a:hover{background:var(--accent-wash)}
.more-name{font:800 1.375rem/1.2 var(--display)}
.more-what{flex-grow:1;font:1rem/1.5 var(--sans);color:var(--ink-2)}
.more-state{font:600 1rem/1.45 var(--sans)}
.foot{background:var(--foot);color:var(--foot-ink)}
.foot .wrap{display:flex;flex-wrap:wrap;justify-content:space-between;gap:1.5rem 3rem;
  padding-top:2.5rem;padding-bottom:2.75rem}
.foot-about{max-width:34em}
.guide .foot p{margin:0 0 .5rem;max-width:none;color:var(--foot-2)}
.guide .foot .foot-name{font:800 1.25rem/1.3 var(--display);color:var(--foot-ink)}
.guide .foot .foot-note{font-size:.875rem;color:var(--foot-3);margin:0}
.foot-menu{max-width:30.5rem}
.foot-menu ul{list-style:none;margin:0;padding:0;display:flex;flex-wrap:wrap;gap:.5rem 1.5rem}
.guide .foot-menu li{max-width:none}
.guide .foot a{color:var(--foot-ink)}
.guide .foot :focus-visible{outline-color:var(--foot-ink)}
@media (max-width:62rem){.hero{grid-template-columns:minmax(0,1fr)}}
@media (max-width:40rem){
  .hero{gap:2.25rem;padding:.5rem 0 .75rem}
  .menu ul{gap:.125rem 1rem}
  .guide a.button{min-height:3rem;font-size:1.0625rem}
  .sheet-page{padding:1.25rem 1.125rem 1.125rem}
  .sheet-task{font-size:1.125rem}
  .guidance section{padding:1.25rem}
}
/* On paper nothing is cut off or left empty, and what works on a screen only is left out.
   An upright sheet has smaller type and narrower cells, so that every table fits it. */
@media print{
  #tip,.menu,.side-browse,.hero-go,.hero-apps,.foot-menu,.try,.guide button,.guide a.button{
    display:none}
  .guide details:not([open])>summary{display:none}
  .guide main{max-width:none}
  .scroll,.card-scroll,.exercise,.sheet-task,.where p,.reveal .right{overflow:visible}
  .band,.exercise,.scroll,.card-scroll{background-image:none}
  .dot,.whisker,.split span,.sw,.bar,.bar i,.marks i,.plot-lines i{
    -webkit-print-color-adjust:exact;print-color-adjust:exact}
  .guide h2,.guide h3,.guide caption{break-after:avoid}
  .guide tr,.plot,.exercise,.sheet-page,.guide .warnings li,.found-list li,.foot{
    break-inside:avoid}
  /* The row of a second effort can stand at the top of the next sheet: there it names its model. */
  .guide tr.again>th .who{position:static;width:auto;height:auto;overflow:visible;
    clip-path:none;white-space:normal}
  .foot{background:none;border-top:1px solid var(--rule)}
  .foot .wrap{padding-top:.5rem;padding-bottom:0}
  .foot-name{display:none}
  .guide .foot p,.guide .foot .foot-name,.guide .foot .foot-note{color:var(--ink)}
}
@media print and (max-width:50rem){
  html{font-size:80%}
  .guide main{padding-bottom:1rem}
  .guide .scroll>table :is(th,td){white-space:normal;min-width:0;max-width:none;
    padding-left:.25rem;padding-right:.25rem}
  .guide .scroll>table :is(th,td):first-child{padding-left:0}
  .guide .card td,.guide .card tbody th,.guide .card thead th,.guide .card thead th:first-child{
    min-width:0;padding-left:.25rem;padding-right:.25rem}
  .guide .card tbody th,.guide .card thead th:first-child{padding-left:0}
  /* A share keeps its mark on its line. */
  .guide .card:not(.card-one) td{min-width:5.25rem}
  .guide .card:not(.card-one) thead th{font-size:.8125rem}
  .guide .card:not(.card-one) tbody th .who{white-space:normal}
  .guide .scroll>.wide{font-size:.6875rem}
  .guide .scroll>.wide :is(th,td){padding-left:.125rem;padding-right:.125rem}
  .guide .wide .effort{font-size:.625rem}
}
/* Under a contrast theme the marks of the charts keep their colours: they are grounds, which
   the browser would replace by that of the page. */
@media (forced-colors:active){
  .scroll,.card-scroll{background-image:none}
  .dot,.whisker,.split span,.sw,.bar,.bar i,.marks i{forced-color-adjust:none}
}
"""

_SCRIPT = """
(function () {
  var tip = document.getElementById("tip");
  if (!tip) { return; }
  var row = null;
  /* The note stands beside the pointer, as high as its row: the pointer can go on to the
     note, and down to the next row without meeting it. */
  function show(el, x) {
    var lines;
    try { lines = JSON.parse(el.getAttribute("data-tip")); } catch (error) { return; }
    while (tip.firstChild) { tip.removeChild(tip.firstChild); }
    lines.forEach(function (line, index) {
      var node = document.createElement(index === 0 ? "strong" : "span");
      node.textContent = line;
      tip.appendChild(node);
    });
    tip.classList.add("on");
    row = el;
    var box = tip.getBoundingClientRect();
    var left = x + 12;
    if (left + box.width > window.innerWidth - 8) { left = x - box.width - 12; }
    var top = Math.min(el.getBoundingClientRect().top, window.innerHeight - box.height - 8);
    tip.style.left = Math.max(8, left) + "px";
    tip.style.top = Math.max(8, top) + "px";
  }
  function hide() { row = null; tip.classList.remove("on"); }
  /* A finger leaves the row as soon as it lifts: its note stays until the next touch. */
  function leave(event) {
    var to = event.relatedTarget;
    var stays = to && (tip.contains(to) || (row && row.contains(to)));
    if (!stays && event.pointerType !== "touch") { hide(); }
  }
  document.querySelectorAll("[data-tip]").forEach(function (el) {
    el.addEventListener("pointerenter", function (event) {
      if (row !== el) { show(el, event.clientX); }
    });
    el.addEventListener("pointerleave", leave);
  });
  tip.addEventListener("pointerleave", leave);
  document.addEventListener("pointerdown", function (event) {
    if (row && !row.contains(event.target) && !tip.contains(event.target)) { hide(); }
  });
  window.addEventListener("scroll", hide, { passive: true, capture: true });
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


#: A run of a test that asks with a picture and in words: the picture test, or the graph test.
_ShownResult = PictureResult | GraphResult


def _name(
    model: ModelResult | SuggestionResult | _ShownResult | ReadersRun,
    report: Report,
    *,
    effort: bool = True,
    key: str | None = None,
) -> str:
    """Return the name of a model for a row of a table, as HTML.

    Where the tables of the report show efforts, the effort of the run follows the name
    on a line of its own; not with ``effort`` off, for a table that has one row per model.
    ``key`` names the subject of a row that is about one: a run that has stopped says so
    there only when it has not answered every question of this subject.
    """
    tag = (
        ' <span class="tag">simulated</span>'
        if model.simulated and report.simulated == "some"
        else ""
    )
    name = f"{escape(shown_name(report, model.model))}{tag}"
    if not effort:
        return name
    line = effort_label(report, model.model, model.effort) if efforts_shown(report) else ""
    if _ended(report, model, key):
        line = f"{line}, run stopped" if line else "Run stopped"
    if not line:
        return name
    return f'<span class="who">{name}</span><span class="effort">{escape(line)}</span>'


def _ended(
    report: Report,
    model: ModelResult | SuggestionResult | _ShownResult | ReadersRun,
    key: str | None = None,
) -> bool:
    """Tell whether a run gets no more answers though it lacks some, of the subject if one is named.

    The runs on the questions that readers sent in are never marked so.
    """
    if isinstance(model, ReadersRun) or not stopped(report, model):
        return False
    if key is None or not isinstance(model, ModelResult):
        return True
    found = model.subjects.get(key)
    return found is None or not found.complete


def _effort(report: Report, model: str, effort: str) -> str:
    """Return the effort of a run as the line under the name of its model."""
    return f'<span class="effort">{escape(effort_label(report, model, effort))}</span>'


def reply_name(report: Report, reply: Reply | ReadersRun | CourseSecond) -> str:
    """Return the name of the model of a reply for a row of a table, with its effort."""
    name = escape(shown_name(report, reply.model))
    if not efforts_shown(report):
        return name
    return f'<span class="who">{name}</span>{_effort(report, reply.model, reply.effort)}'


def paired[Run: (ModelResult, SuggestionResult, PictureResult, GraphResult, Reply, ReadersRun)](
    results: Iterable[Run],
) -> Iterator[tuple[Run, str]]:
    """Yield each result with the start of its row in a table.

    A run that follows another run of its model is marked: a wide table then names the
    model once, with the efforts below each other.
    """
    before = None
    for result in results:
        yield result, '<tr class="again">' if result.model == before else "<tr>"
        before = result.model


def _models_of(results: Iterable[ModelResult | SuggestionResult | _ShownResult]) -> int:
    """Return how many models the results are of: a model with several runs counts once."""
    return len({result.model for result in results})


def _scale_top(report: Report) -> float:
    """Return the right end of the axis shared by all the plots of a report.

    Only the runs that the plots show count: a run that has only begun has a
    wide interval, which would stretch every plot though it is not drawn.
    """
    highest = max(
        (
            result.incorrect.high
            for model in report.models
            for result in model.subjects.values()
            if result.complete
        ),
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


def _until_note(report: Report, *, alone: bool) -> str:
    """Return the note above a page that later logs are not in it; empty when all were taken."""
    if report.until is None:
        return ""
    # Its style stands in the note: a page of all the logs, which has no such note, needs none.
    return (
        '<div role="note" style="background:var(--notice);color:var(--notice-ink);'
        'font:600 .9375rem/1.45 var(--sans)"><div class="wrap" style="padding-top:.75rem;'
        f'padding-bottom:.75rem">{"This page shows" if alone else "These pages show"} the results '
        f"from the logs that were begun by the end of {long_date(report.until)} (UTC), with every "
        "answer in them.</div></div>"
    )


def banner(report: Report, *, alone: bool = True) -> str:
    """Return the notes above a page: which logs its results are from, and that they are simulated.

    Each is empty for a report of all the logs and for real models.  The first note speaks of
    this page, or without `alone` of all the pages: one of them need not show a result.
    """
    return f"{_until_note(report, alone=alone)}{_simulated_note(report)}"


def _simulated_note(report: Report) -> str:
    """Return the note above a page that its results are simulated; empty for real models."""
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


#: The question that the page answers; it is the same before and after the first results.
HEADLINE = "Which AI model gets course questions right?"


def _plural(count: int, word: str) -> str:
    return f"{count:,} {word}" if count == 1 else f"{count:,} {word}s"


def band(inner: str, *, menu: str = "", home: str | None = None) -> str:
    """Return the top of the page: a bar, then what the page is about on an exercise book's paper.

    The bar holds the sign and the name and, when there is one, the menu; with
    home, the name links to the main page.  Without inner the bar stands alone: the
    page then says what it is about in its main part.
    """
    name = f"{logo()}{NAME}"
    brand = f'<a href="{escape(home, quote=True)}">{name}</a>' if home else name
    bar = (
        '<div class="masthead"><div class="wrap top">'
        f'<p class="brand">{brand}</p>{menu}</div></div>'
    )
    if not inner:
        return f'<header class="band top">{bar}</header>'
    return f'<header class="band">{bar}<div class="wrap">{inner}</div></header>'


#: The pages of the guide, as (folder, name in the menu); the main page comes first.
PAGES = (
    ("", "Results"),
    ("questions/", "Questions"),
    ("check/", "Check an answer"),
    ("use/", "How to use it"),
    ("method/", "Method"),
    ("data/", "Data"),
    ("cite/", "Cite"),
    ("about/", "About"),
)


def menu(current: str, root: str, *, within: bool = False) -> str:
    """Return the menu of the pages.

    Args:
        current: the folder of the page, as in `PAGES`, or of the part it belongs to.
        root: the way from the page to the main page, such as "../"; empty on it.
        within: the page belongs to the part named by current, but is not its first page.
    """
    items = []
    for folder, name in PAGES:
        href = f"{root}{folder}" or "./"
        mark = ""
        if folder == current:
            mark = ' aria-current="true"' if within else ' aria-current="page"'
        items.append(f'<li><a href="{href}"{mark}>{name}</a></li>')
    return f'<nav class="menu" aria-label="Pages of the guide"><ul>{"".join(items)}</ul></nav>'


_SEGMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


def question_address(key: str) -> str | None:
    """Return the folder of the page of a question, relative to the main page, or None.

    The folder repeats the identifier of the question, which never changes, so a
    link to it stays good.  An identifier with a part that cannot name a folder
    has no page.
    """
    if not all(_SEGMENT.fullmatch(part) for part in key.split("/")):
        return None
    return f"questions/{key}/"


def subject_address(key: str) -> str | None:
    """Return the folder of the page of a subject, relative to the main page, or None.

    The folder is the key of the subject, the same in every edition, so a link to
    it stays good.  A key that cannot name a folder has no page.
    """
    return f"subjects/{key}/" if _SEGMENT.fullmatch(key) else None


def _subject_page_link(key: str) -> str:
    """Return the link from the main page to the results of a subject: its page, or its part."""
    return subject_address(key) or f"#{key}"


def _subject_part_link(key: str) -> str:
    """Return the link to the part of the main page that holds the results of a subject."""
    return f"#{_subject_ident(key)}"


def _subject_ident(key: str) -> str:
    """Return the identifier of the part of the main page for a subject of the guide.

    It is the key of the subject.  One key, statistics, is also the name of the table of
    another edition, so there a word stands before it.
    """
    return f"subject-{key}" if key in OTHERS else key


def _further_part_link(key: str) -> str:
    """Return the link to the part of the main page for a subject that the guide does not have.

    The part of such a subject has the name of its set before its own.
    """
    if key in STATISTICS_SUBJECT_TEMPLATES:
        return f"#statistics-{key}"
    return f"#{'geometry' if key in GEOMETRY_SUBJECT_TEMPLATES else 'units'}-{key}"


@dataclass(frozen=True, slots=True)
class Site:
    """The pages around the main page: a menu joins them, and a citation says how to name them."""

    #: The public address of the main page, ending in a slash; citations carry it
    #: when it is given.
    address: str | None = None
    #: The address of the form where readers report a mistake (a GitHub issue
    #: form); the link under the answers of each question fills in its
    #: identifier.  Only for a public repository: a private one shows the form
    #: to no reader.
    report_link: str | None = None
    #: The e-mail address that readers can write to; the main page and the pages About,
    #: How to use it, Method and Cite show it, and so does every page that says that an
    #: account at GitHub is needed.  The foot of every page leads to it.
    contact: str | None = None
    #: The DOI under which the program, with its questions and its method, is
    #: archived, such as 10.5281/zenodo.1234567; every citation and the page Cite show it.
    doi: str | None = None
    #: The web server of the site notes each request for a day and
    #: `mostlyright visits` counts and deletes the notes; the page About says so.
    counts_visits: bool = False
    #: The name and the address of the source of the table in which that count looks
    #: up the country of a network; the page About then says that visits are counted
    #: by country, and names the source with a link.  Used only with `counts_visits`.
    country_table: tuple[str, str] | None = None
    #: The address of the form where readers send in a question with its right answer
    #: (a GitHub issue form); the page Readers' questions exists only with it, and so
    #: do the links that lead to that page.  Only for a public repository, too.
    question_link: str | None = None
    #: The address of the form where a teacher sends in the exercises of a whole course
    #: (a GitHub issue form); the page Courses asks for courses only with it.  Only for a
    #: public repository, too.
    course_link: str | None = None
    #: The address of the form where a teacher, a researcher or an office says how they use
    #: the guide (a GitHub issue form); the pages How to use it and Cite ask for such a note
    #: and lead to it.  Only for a public repository, too.
    users_link: str | None = None
    #: The ORCID iD of the author, such as 0000-0002-1825-0097; the pages Cite and About show
    #: it as a link beside the name, and the record of the data names it.  Without the name of
    #: the author it is shown nowhere.
    orcid: str | None = None
    #: A few words of the author about themselves, for the page About.
    author_note: str | None = None


@dataclass(frozen=True, slots=True)
class Citation:
    """How to cite the guide, or one of its questions, as it stood on one day."""

    #: The reference in words, without the addresses.
    words: str
    #: The public address of the page, or an empty text.
    address: str
    bibtex: str
    #: The address of the archived program, which its DOI gives, or an empty text.
    archive: str = ""


#: What a citation says before the address of the archived program.  It says nothing about the
#: question that is cited: a question can be newer than the newest release in the archive.
ARCHIVED = "The program that makes the guide is archived at"


def doi_address(doi: str) -> str:
    """Return the address that leads to what a DOI names."""
    return f"https://doi.org/{doi}"


def orcid_address(orcid: str) -> str:
    """Return the address of the public record of a person with an ORCID iD."""
    return f"https://orcid.org/{orcid}"


def _bibtex_text(text: str) -> str:
    """Return a text for a field of BibTeX: no braces or backslashes, and LaTeX signs escaped."""
    text = re.sub(r"[{}\\]", "", text)
    for sign in ("_", "%", "&", "#", "$"):
        text = text.replace(sign, "\\" + sign)
    # A tilde, as in the address of a personal page, would be printed as a space.
    return text.replace("~", "\\textasciitilde{}")


#: The title for BibTeX.  Many styles write a title in small letters: the braces keep the name.
_ENTRY_TITLE = TITLE.replace(NAME, f"{{{NAME}}}", 1).replace("AI ", "{AI} ")


def _bibtex_entry(kind: str, key: str, fields: Sequence[tuple[str, str]]) -> str:
    """Return an entry of BibTeX with one field on each line."""
    body = ",\n".join(f"  {name} = {{{value}}}" for name, value in fields)
    return f"@{kind}{{{key},\n{body}\n}}"


def citation(
    *,
    author: str | None,
    day: str,
    edition: str,
    method: str,
    address: str | None,
    question: str | None = None,
    doi: str | None = None,
) -> Citation:
    """Return how to cite the guide, or one of its questions, as it stood on a day (UTC).

    With `doi`, the DOI of the archived program, the citation names the archive as well: in
    words, and in the note of the BibTeX entry, which the BibTeX styles print.  The field `doi`
    says that the entry is about what the DOI leads to, and many styles print it in place of
    the address: so only the guide of the program's own author has it in its entry.  A question
    has not, and neither has the guide of another person, who did not write what is archived.
    """
    year = day[:4]
    details = f"Edition {edition}, method {method}, version of {long_date(day)}"
    work = TITLE if question is None else f"Question {question}"
    within = "" if question is None else f" In {TITLE}."
    words = (
        f"{author} ({year}). {work}.{within} {details}."
        if author
        else f"{work} ({year}).{within} {details}."
    )
    page = ""
    if address:
        folder = "" if question is None else question_address(question) or ""
        page = re.sub(r"[\s{}\\]", "", address) + folder
    key = re.sub(r"[^a-z0-9]", "", NAME.lower())
    if question is not None:
        key += "-" + re.sub(r"[^A-Za-z0-9_-]", "-", question)
    fields = [("author", _bibtex_text(author))] if author else []
    title = _bibtex_text(work).replace("AI ", "{AI} ")
    if doi and question is None:
        # The entry without a DOI has no braces around the name: it is kept as it was published.
        title = _ENTRY_TITLE
    fields.append(("title", title))
    if question is not None:
        fields.append(("howpublished", _bibtex_text(TITLE).replace("AI ", "{AI} ")))
    archive = doi_address(doi) if doi else ""
    # The older BibTeX styles print neither `url` nor `doi`, and the newer ones often only the
    # DOI: so the note gives both addresses.
    note = f"{details}{f', {page}' if page else ''}. {ARCHIVED} {archive}" if doi else details
    fields += [("year", year), ("note", _bibtex_text(note))]
    if page:
        fields.append(("url", page))
    if doi and question is None and author == PROGRAM_AUTHOR:
        fields.append(("doi", doi))
    return Citation(
        words=words, address=page, bibtex=_bibtex_entry("misc", key, fields), archive=archive
    )


#: The beginning of the DOIs that the archive Zenodo gives.
ZENODO = "10.5281/zenodo."


def program_entry(doi: str) -> str:
    """Return the BibTeX entry of the archived program, for those who use it or its questions.

    Its author is the one of the program, whoever makes the guide.  It names no version and has
    "n.d." (no date) for its year: the DOI can stand for every release, and the reader alone
    knows which one was used.  Without a year, the style apalike would stop the whole paper.
    """
    archive = doi_address(doi)
    fields = [
        ("author", _bibtex_text(PROGRAM_AUTHOR)),
        ("title", _ENTRY_TITLE),
        ("year", "n.d."),
    ]
    if doi.startswith(ZENODO):
        fields.append(("publisher", "Zenodo"))
    # The older styles print neither `url` nor `doi`, but they print the note.
    fields += [
        ("note", _bibtex_text(f"Computer program, archived at {archive}")),
        ("url", archive),
        ("doi", doi),
    ]
    return _bibtex_entry("software", f"{PROGRAM}-program", fields)


def cited(found: Citation) -> str:
    """Return a citation in words, with its addresses as links when there are any."""
    address = (
        f' <a href="{escape(found.address, quote=True)}">{escape(found.address)}</a>'
        if found.address
        else ""
    )
    archive = ""
    if found.archive:
        archive = (
            f"{'.' if address else ''} {ARCHIVED} "
            f'<a href="{escape(found.archive, quote=True)}" rel="noreferrer">'
            f"{escape(found.archive)}</a>"
        )
    return f"{escape(found.words)}{address}{archive}"


def cite_body(found: Citation, number: int | None = None) -> str:
    """Return a citation in words, with its BibTeX entry behind a click.

    With a number, which is its own on the page, each of the two stands in a frame with
    a button that copies it.  A button shows once the script of the page runs.
    """
    if number is None:
        words, copy_words = ' class="cite-words"', ""
    else:
        words = f' id="cite-{number}" class="cite-words quote"'
        copy_words = (
            f'<button type="button" data-copy="cite-{number}" hidden>Copy the citation</button>'
        )
    return f"<p{words}>{cited(found)}</p>{copy_words}{bibtex_box(found.bibtex, number)}"


def bibtex_box(entry: str, number: int | None = None) -> str:
    """Return a BibTeX entry behind a click, with a button that copies it when it has a number.

    The number is its own on the page.
    """
    name, copy = "", ""
    if number is not None:
        name = f' id="bibtex-{number}"'
        copy = (
            f'<button type="button" data-copy="bibtex-{number}" hidden>'
            "Copy the BibTeX entry</button>"
        )
    return (
        '<details class="bibtex"><summary>BibTeX</summary>'
        f'<pre{name} class="reply">{escape(entry)}</pre>{copy}</details>'
    )


def _clock(moment: str) -> str:
    """Return the time of an ISO date and time in UTC, such as 11:43 UTC; empty without one."""
    try:
        when = datetime.fromisoformat(moment)
    except ValueError:
        return ""
    if len(moment) <= 10:
        return ""
    return (when if when.tzinfo is None else when.astimezone(UTC)).strftime("%H:%M UTC")


def utc_long_date(moment: str) -> str:
    """Return the day of an ISO date and time in UTC, in words."""
    from .report import utc_day

    return long_date(utc_day(moment))


_SMALL_NUMBERS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")


def number_word(count: int) -> str:
    """Return a count as running text writes it: in words up to nine, in figures above."""
    return _SMALL_NUMBERS[count] if 0 <= count < len(_SMALL_NUMBERS) else f"{count:,}"


def _begun(report: Report, key: str | None = None) -> list[ModelResult]:
    """Return the runs that have an answer, to any question or to one of the subject named."""
    return [
        model
        for model in report.models
        if (found := model.overall if key is None else model.subjects.get(key)) is not None
        and found.scored
    ]


#: What a run is, for the place where the word first stands on a page.
A_RUN = "a run is one model at one effort"


def _in_runs(report: Report, key: str | None = None, *, first: bool = False) -> str:
    """Return how many runs have answers, such as "10 runs (some models at two efforts)".

    Empty when each model with an answer has one run: how many models there are says it then.
    For every subject, or for the one named.  With ``first`` it says what a run is instead: the
    word stands there for the first time on the page.
    """
    each = Counter(model.model for model in _begun(report, key))
    several = [count for count in each.values() if count > 1]
    if not several:
        return ""
    runs = f"{number_word(sum(each.values()))} runs"
    if first:
        return f"{runs} ({A_RUN})"
    efforts = "two efforts" if max(several) == 2 else "several efforts"
    if len(each) == 1:
        return f"{runs} at {efforts}"
    whose = "each model" if len(several) == len(each) else "some models"
    return f"{runs} ({'one model' if len(several) == 1 else whose} at {efforts})"


def _are(count: int) -> str:
    return "is" if count == 1 else "are"


def all_in(
    report: Report, answered: int, key: str | None = None, *, of: str = "", first: bool = False
) -> str:
    """Return the sentence for a table that waits for no further answer.

    For every subject, or for the one named.  ``of`` says whose answers they are, and ``first``
    is as for `_in_runs`.  A run that stopped before its end has not answered every question:
    the sentence then gives the number that is there, without the word All.  It speaks of the
    models that have been asked: another one can still be.
    """
    runs = _in_runs(report, key, first=first)
    source = f", from {runs}" if runs else ""
    if any(_ended(report, model, key) for model in report.models):
        return (
            f"{_plural(answered, 'answer')}{of} {_are(answered)} in{source}, and no more are "
            "expected from the models asked so far."
        )
    if answered == 1:
        return f"The one answer{of} is in."
    return f"All {answered:,} answers{of} are in{source}."


def _so_far(report: Report, *, every_day: bool) -> str:
    """Return how many of the answers that the table waits for are in, and from how many runs."""
    expected = awaited(report)
    answered = sum(result.scored for model in report.models for result in model.subjects.values())
    if answered >= expected:
        return all_in(report, answered, first=True)
    whose = "its" if _models_of(report.models) == 1 else "their"
    more = " New answers come every day." if every_day else ""
    runs = _in_runs(report, first=True)
    return (
        f"So far {answered:,} of {whose} {expected:,} answers {_are(answered)} in"
        f"{f', from {runs}' if runs else ''}.{more}"
    )


def _guide_models(guide: Report) -> set[str]:
    """Return the models of the guide: each one that a table of questions of it holds.

    `guide` is the report of the guide, with its further sets of questions.
    """
    return {
        result.model
        for table in (guide, *(other for _, other in editions(guide)))
        for result in table.models
    }


def has_fewer_models(report: Report, guide: Report) -> bool:
    """Tell whether a further set has answers, and from fewer models than the guide has."""
    return 0 < _models_of(_begun(report)) < len(_guide_models(guide))


def set_so_far(report: Report, guide: Report, key: str | None = None) -> str:
    """Return how many answers to a further set are in that fewer models have answered.

    It says of how many of the models of the guide the answers are, and in how many runs when
    a model has more than one.  It says nothing about the models that have not been asked, for
    which nothing is known.  For every subject, or for the one named, which has at least one
    answer.
    """
    begun = _begun(report, key)
    count = _models_of(begun)
    one = count == 1
    of = f"{number_word(count)} of the guide\u2019s {number_word(len(_guide_models(guide)))} models"
    runs = _in_runs(report, key)
    answered, expected = answers_in(report, key), awaited(report, key)
    if answered < expected:
        return (
            f"So far {answered:,} of {expected:,} answers {_are(answered)} in, from {of}"
            f"{f' in {runs}' if runs else ''}."
        )
    if any(_ended(report, model, key) for model in begun):
        return (
            f"{_plural(answered, 'answer')} {_are(answered)} in, from {of}"
            f"{f' in {runs}' if runs else ''}, and no more are expected from "
            f"{'it' if one else 'them'}."
        )
    whole = "one answer is" if answered == 1 else f"{answered:,} answers are"
    return (
        f"{upper_first(of)} {'has' if one else 'have'} answered these questions so far"
        f"{f', in {runs}' if runs else ''}; {'' if answered == 1 else 'all '}"
        f"{'its' if one else 'their'} {whole} in."
    )


def subject_so_far(report: Report, key: str, guide: Report | None = None) -> str:
    """Return how many answers to the questions of a subject are in, and from whom.

    `guide` is the report of the guide when `report` is on a set with subjects of its own, such
    as physics: the sentence then says so when fewer models have answered that set.
    """
    answered, expected = answers_in(report, key), awaited(report, key)
    if not answered:
        return f"No model has answered a question of this subject{' yet' if expected else ''}."
    if guide is not None and has_fewer_models(report, guide):
        return set_so_far(report, guide, key)
    if answered >= expected:
        return all_in(report, answered, key)
    models, runs = len(_guide_models(guide or report)), _in_runs(report, key)
    source = f", from {runs}" if runs else ""
    if models > 1:
        begun = _models_of(_begun(report, key))
        source = f", from {begun:,} of {models:,} models{f' in {runs}' if runs else ''}"
    return f"So far {answered:,} of {expected:,} answers {_are(answered)} in{source}."


def subscription_note(report: Report, guide: Report, address: str, key: str | None = None) -> str:
    """Return whose the models are that have answered a further set, as HTML; mostly empty.

    It is for the set, or the subject of it that is named, whose answers come from the models
    that the guide asks with a subscription and from no other model of the guide: a reader can
    then see that the set compares these alone.  They are named by their maker when the file of
    models gives one and the same for all of them, and by their names when it does not.
    `address` is that of the table that describes the models.
    """
    if not has_fewer_models(report, guide):
        return ""
    theirs = {model.model for model in _begun(report, key)}
    labels = guide.labels
    plan = {name for name in _guide_models(guide) if labels.get(name, {}).get("cost") == "plan"}
    if not theirs or theirs != plan:
        return ""
    count = len(theirs)
    makers = {str(labels[model].get("maker") or "") for model in theirs}
    asked = "asked with a subscription"
    if len(makers) == 1 and (maker := makers.pop()):
        whole = "Both" if count == 2 else f"All {number_word(count)}"
        said = (
            f"It is a model of {maker}, and it was {asked}"
            if count == 1
            else f"{whole} are models of one maker, {maker}, and were {asked}"
        )
    else:
        names = names_list(sorted((shown_name(guide, model) for model in theirs), key=str.casefold))
        said = (
            f"It is {names}, which was {asked}"
            if count == 1
            else f"The {number_word(count)} are {names}, which were {asked}"
        )
    return f'{escape(said)}: see <a href="{escape(address, quote=True)}">Models in this guide</a>.'


def subject_state(report: Report, key: str, guide: Report | None = None) -> str:
    """Return how far the models have got in a subject, in a few words.

    The models counted are those of the guide, also one that has no answer in this set of
    questions, so that every count on a page is out of the same number.  `guide` is the report
    of the guide when `report` is on a further set.  Where the tables name the efforts, the
    words speak of finished runs: beside the finished run of a model another one of it can
    stand that is not finished.
    """
    # A model with runs at several efforts counts once.  It is still awaited while a run
    # of it that goes on lacks an answer in the subject, or a run of it is still to come.
    # It has finished when nothing is awaited and a run of it has every answer.  A model
    # of which only a stopped run is left is neither, like one without an answer in the set.
    found: dict[str, list[tuple[ModelResult, SubjectResult | None]]] = {}
    for model in report.models:
        found.setdefault(model.model, []).append((model, model.subjects.get(key)))
    models = len(_guide_models(guide or report))
    answered = sum(
        1 for runs in found.values() if any(result and result.scored for _, result in runs)
    )
    if not answered:
        return "Not asked yet" if awaited(report, key) else "Not asked"
    awaiting = finished = 0
    for name, runs in found.items():
        if to_come(report, name) or any(
            continued(report, run) and not (result and result.complete) for run, result in runs
        ):
            awaiting += 1
        elif any(result and result.complete for _, result in runs):
            finished += 1
    if models == 1:
        return (
            "Every question answered" if finished else "In progress" if awaiting else "Run stopped"
        )
    every = finished == models
    if awaiting and not every:
        return f"In progress: answers from {answered:,} of {models:,} models"
    who = f"All {models:,} models" if every else f"{finished:,} of {models:,} models"
    if not efforts_shown(report):
        return f"{who} finished"
    return f"{who} {'has' if finished == 1 else 'have'} {FINISHED_RUN}"


#: What the state of a subject says of a model with every answer at one effort at least.
FINISHED_RUN = "a finished run"


def subject_list(
    report: Report,
    link: Callable[[str], str],
    *,
    leave_out: str = "",
    guide: Report | None = None,
) -> str:
    """Return the subjects as small tiles with their drawings: each leads to its results.

    Empty when there is no subject to list.

    Args:
        report: the report whose subjects are listed, in its order.
        link: the address of the results of a subject, from its key.
        leave_out: the key of a subject not to list, such as the subject of the page.
        guide: the report of the guide, when `report` is on a further set (see `subject_state`).
    """
    items = [
        f'<li><a href="{escape(link(subject["key"]), quote=True)}">{art(subject["key"])}'
        f'<span class="pick-name">{escape(subject["name"])}</span><span class="vh">: </span>'
        f'<span class="pick-state">{escape(subject_state(report, subject["key"], guide))}</span>'
        "</a></li>"
        for subject in report.subjects
        if subject["key"] != leave_out
    ]
    if not items:
        return ""
    return f'<ul class="mini">{"".join(items)}</ul>'


#: A small drawing for each subject of the guide, by its key; the lines take the colour of
#: the text, and one part of each is filled with the colour of the button at the top.
SUBJECT_ART = {
    "precalculus_review": '<path class="art-axis" d="M6 32h108M18 6v52"/>'
    '<path d="M18 32c8-28 22-28 30 0s22 28 30 0 22-28 30 0"/>'
    '<circle class="art-fill" cx="33" cy="11" r="5"/>',
    "algebra": '<path d="M36 6h-9v52h9M84 6h9v52h-9"/>'
    '<rect class="art-fill" x="43" y="14" width="13" height="13" rx="2.5"/>'
    '<rect x="64" y="14" width="13" height="13" rx="2.5"/>'
    '<rect x="43" y="37" width="13" height="13" rx="2.5"/>'
    '<rect class="art-fill" x="64" y="37" width="13" height="13" rx="2.5"/>',
    "differential_calc": '<path class="art-axis" d="M6 56h108M14 4v56"/>'
    '<path d="M16 50c26 0 44-8 62-40"/><path d="M38.5 59.2 84.8 6.7"/>'
    '<circle class="art-fill" cx="64.4" cy="29.8" r="5"/>',
    "integral_calc": '<path class="art-fill" d="M44 56V24.5Q60 15.5 76 24.5V56Z"/>'
    '<path class="art-axis" d="M6 56h108"/><path d="M20 48Q60-8 100 48"/>',
    "multivariable_calculus": '<ellipse cx="60" cy="32" rx="48" ry="26"/>'
    '<ellipse cx="55" cy="30" rx="31" ry="16"/>'
    '<ellipse class="art-fill" cx="50" cy="28" rx="14" ry="7"/>'
    '<path d="M50 28l44-15m-9-2 9 2-6 7"/>',
    "sequences_series": '<rect class="art-fill" x="14" y="8" width="13" height="48" rx="2.5"/>'
    '<rect x="35" y="32" width="13" height="24" rx="2.5"/>'
    '<rect x="56" y="44" width="13" height="12" rx="2.5"/>'
    '<rect x="77" y="50" width="13" height="6" rx="2"/><path d="M98 54.5h10"/>'
    '<path class="art-axis" d="M6 56h108"/>',
    "physics": '<path class="art-axis" d="M26 8h68"/><path class="art-axis" d="M60 8v48"/>'
    '<path d="M60 8 86 44"/><path d="M34 44q26 19 52 0"/>'
    '<circle class="art-fill" cx="86" cy="44" r="8"/>',
    "chemistry": '<path class="art-fill" d="M46.200 40h27.600L83 54q2 4-2 4H39q-4 0-2-4Z"/>'
    '<path d="M50 6h20M54 6v22L37 54q-2 4 2 4h42q4 0 2-4L66 28V6"/>'
    '<path class="art-axis" d="M92 20h12M92 30h8"/>',
    "plane_geometry": '<path class="art-axis" d="M6 56h108"/>'
    '<circle class="art-fill" cx="52.600" cy="37.700" r="18.300"/><path d="M22 56h76L48 8Z"/>',
    "solid_geometry": '<rect class="art-fill" x="34" y="22" width="34" height="34"/>'
    '<path d="M34 22 52 8h34v34L68 56M68 22 86 8"/>'
    '<path class="art-axis" d="M52 8v34h34M52 42 34 56"/>',
    "probability": '<rect x="18" y="14" width="38" height="38" rx="6"/>'
    '<rect x="66" y="14" width="38" height="38" rx="6"/>'
    '<circle class="art-fill" cx="28" cy="24" r="3.5"/>'
    '<circle class="art-fill" cx="46" cy="42" r="3.5"/>'
    '<circle class="art-fill" cx="76" cy="24" r="3.5"/>'
    '<circle class="art-fill" cx="85" cy="33" r="3.5"/>'
    '<circle class="art-fill" cx="94" cy="42" r="3.5"/>',
    "statistics": '<rect x="22" y="46" width="15" height="10"/>'
    '<rect x="37" y="30" width="15" height="26"/>'
    '<rect class="art-fill" x="52" y="10" width="15" height="46"/>'
    '<rect x="67" y="24" width="15" height="32"/><rect x="82" y="42" width="15" height="14"/>'
    '<path class="art-axis" d="M6 56h108"/>',
}

#: The drawing of a subject that has none of its own: a sheet with a ticked answer.
_SHEET_ART = (
    '<rect x="38" y="6" width="44" height="52" rx="5"/>'
    '<path class="art-axis" d="M48 20h24M48 30h24M48 40h10"/>'
    '<circle class="art-fill" cx="70" cy="44" r="8"/><path d="M65.500 44l3.500 3.500 5.500-6.500"/>'
)


def art(key: str, css: str = "art") -> str:
    """Return the drawing of a subject, which says nothing that its name does not say."""
    return (
        f'<svg class="{css}" viewBox="0 0 120 64" aria-hidden="true" focusable="false">'
        f"{SUBJECT_ART.get(key, _SHEET_ART)}</svg>"
    )


def subject_topics(report: Report, key: str) -> str:
    """Return what the questions of a subject cover, in words; empty for a question file."""
    if made_from_question_file(report.condition.generator_version):
        return ""
    templates = {
        **UNIT_SUBJECT_TEMPLATES,
        **GEOMETRY_SUBJECT_TEMPLATES,
        **STATISTICS_SUBJECT_TEMPLATES,
        **SUBJECT_TEMPLATES,
    }
    words = [TOPICS[found] for found in templates.get(key, ()) if found in TOPICS]
    return names_list(words) if words else ""


#: The courses to which the topics of a subject of the packaged editions usually belong in the
#: United States, by the key of the subject, in the few words of a tile.  The sentence on the
#: page of the subject (`site.US_COURSES`) holds the same words and says more.
US_COURSE_NAMES = {
    "precalculus_review": "College Algebra, Trigonometry and Precalculus",
    "algebra": "Linear Algebra",
    "differential_calc": "Calculus I",
    "integral_calc": "Calculus I and Calculus II",
    "multivariable_calculus": "Calculus III",
    "sequences_series": "Calculus II",
    "physics": "General Physics I and General Physics II",
    "chemistry": "General Chemistry I and General Chemistry II",
    "plane_geometry": "high-school Geometry",
    "solid_geometry": "high-school Geometry",
    "probability": "Introduction to Probability",
    "statistics": "Introductory Statistics",
}


def us_course_names(report: Report, key: str) -> str:
    """Return the usual courses of a subject in the United States; empty for a question file."""
    if made_from_question_file(report.condition.generator_version):
        return ""
    return US_COURSE_NAMES.get(key, "")


def further_subjects(report: Report) -> list[tuple[Report, dict[str, Any]]]:
    """Return the subjects that only another set of a report has: physics, plane geometry.

    Each comes with the report on its set, which holds its results.  A subject that the
    guide asks too is left out: its page shows the set as a part of its own.
    """
    mine = {subject["key"] for subject in report.subjects}
    return [
        (other, subject)
        for name, other in editions(report)
        if OTHERS[name].own_subjects
        for subject in other.subjects
        if subject["key"] not in mine
    ]


def subject_tiles(
    report: Report,
    link: Callable[[str], str],
    *,
    further_link: Callable[[str], str] | None = None,
    lists: str = "",
) -> str:
    """Return the subjects as tiles under a heading: each leads to its results.

    A tile has the name of the subject, a drawing, what its questions cover, the usual
    course in the United States and how far the models have got in it.  The subjects of
    physics and chemistry, of geometry and of probability and statistics come after those of
    the guide.

    Args:
        report: the report whose subjects are shown, in its order.
        link: the address of the results of a subject, from its key.
        further_link: the same for a subject that the guide does not have, when it is
            another address.
        lists: the sentence that leads to the page with all the questions, as
            `browse_line` gives it; it comes under the tiles.  Empty without that page.
    """
    items, states = [], []
    shown = [(report, subject, link) for subject in report.subjects]
    shown += [(other, subject, further_link or link) for other, subject in further_subjects(report)]
    for source, subject, where in shown:
        key = subject["key"]
        state = subject_state(source, key, report if source is not report else None)
        states.append(state)
        topics = subject_topics(source, key)
        covers = f'<span class="pick-topics">{escape(upper_first(topics))}</span>' if topics else ""
        courses = us_course_names(source, key)
        if courses:
            covers += (
                '<span class="vh">. </span>'
                f'<span class="pick-course">In the US usually: {escape(courses)}</span>'
            )
        items.append(
            f'<li><a href="{escape(where(key), quote=True)}">'
            f'<span class="pick-name">{escape(subject["name"])}</span>{art(key)}{covers}'
            f'<span class="vh">{". " if courses else ": "}</span>'
            f'<span class="pick-state">{escape(state)}</span></a></li>'
        )
    counts = sorted({int(subject["questions"]) for _, subject, _ in shown})
    each = (
        f"Each subject has {_plural(counts[0], 'question')}."
        if len(counts) == 1
        else f"A subject has {counts[0]:,} to {counts[-1]:,} questions."
    )
    if any(FINISHED_RUN in state for state in states):
        each += (
            f" A model has {FINISHED_RUN} in a subject when it has answered every question there "
            "at one effort."
        )
    more = f'<p class="pick-all">{lists}</p>' if lists else ""
    return (
        '<nav class="pick" id="subjects" aria-labelledby="pick-title">'
        '<h2 id="pick-title">Pick your subject</h2>'
        '<p class="pick-lead">Before you rely on a model for your course, see how often it '
        f"was right in your subject. {each}</p>"
        f'<ul class="pick-list tiles">{"".join(items)}</ul>{more}</nav>'
    )


def answer_marks(replies: Sequence[Reply]) -> str:
    """Return a mark for each answer to a question, and how many there are and are wrong.

    Several answers can come from one model, asked at several efforts: the sentence then
    speaks of one model.  Empty before the first answer.
    """
    count = len(replies)
    if not count:
        return ""
    wrong = sum(1 for reply in replies if reply.outcome == "incorrect")
    if count == 1:
        told = f"One answer from an AI model. It is {'wrong' if wrong else 'not wrong'}."
    else:
        alone = len({reply.model for reply in replies}) == 1
        source = f"one AI model, at {number_word(count)} efforts" if alone else "AI models"
        told = f"{number_word(count).capitalize()} answers from {source}. " + (
            "None of them is wrong."
            if not wrong
            else "One is wrong."
            if wrong == 1
            else f"{number_word(wrong).capitalize()} are wrong."
        )
    return f'<div class="sheet-marks">{marks(replies)}<p>{told}</p></div>'


def marks(replies: Sequence[Reply]) -> str:
    """Return a mark for each answer to a question, which a screen reader hears as counts.

    The marks stand in the order of the answers.  An answer that is neither right nor
    wrong, declined or unreadable, has a mark of its own.
    """
    count = len(replies)
    right = sum(1 for reply in replies if reply.outcome == "correct")
    wrong = sum(1 for reply in replies if reply.outcome == "incorrect")
    kinds = {"correct": "correct", "incorrect": "incorrect"}
    drawn = "".join(f'<i class="m-{kinds.get(reply.outcome, "none")}"></i>' for reply in replies)
    heard = f"{right:,} right, {wrong:,} wrong"
    if count - right - wrong:
        heard += f", {count - right - wrong:,} declined or unreadable"
    return f'<span class="marks" role="img" aria-label="{heard}">{drawn}</span>'


def question_sheet(report: Report, daily: Daily | None) -> str:
    """Return the question of the day on a sheet beside the headline, with a box to try it.

    The sheet says how many answers the models gave and how many of them are wrong,
    not what the answers are: those stay behind a click in the part of the page that
    shows the question again.
    """
    if daily is None or daily.question is None:
        return ""
    question = daily.question
    count = len(question.replies)
    shown = "the answer" if count == 1 else f"the {number_word(count)} answers" if count else "more"
    return (
        '<div class="sheet"><div class="sheet-page">'
        '<p class="sheet-head"><span class="sheet-tag">Question of the day</span>'
        f"<span>{long_date(question.day)}</span></p>"
        f'<p class="sheet-about">{escape(topic(report, question))}</p>'
        f'<div class="sheet-task"><p>{text_with_math(question.prompt)}</p></div>'
        f"{answer_marks(question.replies)}{answer_box(question.check, 'first')}"
        f'<p class="sheet-more"><a href="#today">Show {shown}</a></p></div></div>'
    )


def _hero(
    report: Report,
    daily: Daily | None = None,
    *,
    every_day: bool = False,
    method_link: str | None = None,
    use_link: str | None = None,
    brief_link: str | None = None,
) -> str:
    ways = []
    if chat_apps_listed(report):
        ways.append('<a href="#models">Which models, and in which chat apps</a>')
    if brief_link:
        ways.append(f'<a href="{escape(brief_link, quote=True)}">The guide in brief</a>')
    apps = f'<p class="hero-apps">{" ".join(ways)}</p>' if ways else ""
    counts = sorted({subject["questions"] for subject in report.subjects})
    per_subject = (
        f"{_plural(counts[0], 'question')} per subject"
        if len(counts) == 1
        else f"{counts[0]} to {counts[-1]} questions per subject"
    )
    imported = made_from_question_file(report.condition.generator_version)
    source = " (from a question file)" if imported else ""
    option = (
        "Models could answer UNKNOWN instead of guessing; such an answer counts as declined, "
        "not as wrong."
        if report.condition.decline_option
        else "Models were not offered the option to answer UNKNOWN."
    )
    models = _models_of(report.models)
    who = (
        "One AI model answers"
        if models == 1
        else f"{number_word(models).capitalize()} AI models answer the same"
    )
    # A question file may hold any subject, an edition of questions with units holds physics
    # and chemistry, much of geometry is taught at school, and statistics is a course of many
    # departments; the other generated questions are all of university mathematics.
    apart = report.condition.generator_version in (
        UNITS_GENERATOR_VERSION,
        GEOMETRY_GENERATOR_VERSION,
        STATISTICS_GENERATOR_VERSION,
    )
    kind = "course question" if imported or apart else "university mathematics question"
    total = sum(int(subject["questions"]) for subject in report.subjects)
    subjects = len(report.subjects)
    harder = also_tables(report)
    further = len({subject["key"] for _, subject in further_subjects(report)})
    if further:
        harder += (
            f" With them the guide has questions in {number_word(subjects + further)} subjects."
        )
    method = f"Method version {escape(report.method_version)}"
    if method_link:
        method = f'<a href="{escape(method_link, quote=True)}">{method}</a>'
    go = '<a class="button button-main" href="#subjects">Pick your subject</a>'
    if use_link:
        go += f'<a class="button" href="{escape(use_link, quote=True)}">How to use it</a>'
    # The answers in the other tables of the page can be newer than those in the first one.
    where = " in the first table" if further_warnings(report) else ""
    latest = latest_answers(report, daily, where=where)
    return (
        f'<div class="hero"><div class="hero-text"><h1>{HEADLINE}</h1>'
        f'<p class="lead">{who} {_plural(total, kind)}, in {number_word(subjects)} '
        f"subject{'s' * (subjects != 1)}. Every answer is checked by computation, not by another "
        "AI model.</p>"
        f'<p class="hero-go">{go}</p>{apps}'
        f'<p class="so-far">{_so_far(report, every_day=every_day)}{harder}</p>'
        f'<p class="meta">Edition {escape(report.condition.edition)}{source}, {per_subject}. '
        f"{f'{latest} ' if latest else ''}{option} {method}.</p></div>"
        f"{question_sheet(report, daily)}</div>"
    )


def latest_answers(report: Report, daily: Daily | None, *, where: str = "") -> str:
    """Return the sentence on when the latest answers to the questions of a report were given.

    A report on another set of questions, such as the harder ones, has a time of its own.
    Empty when `daily` knows no answer to its questions: the time of another set would be
    wrong beside the name of its edition.  `where` says of which answers the time is, such as
    " in this set", on a page that shows others too, or only some of these.
    """
    colon = f"{where}:" if where else ""
    if daily is None:
        return f"Latest run{colon} {long_date(report.latest_run)}."
    latest = daily.latest_by.get(report.condition.edition_sha256)
    if not latest:
        return ""
    clock = _clock(latest)
    when = f"{utc_long_date(latest)}{f' at {clock}' if clock else ''}"
    return f"Latest answers{colon} {when}."


#: Of which answers the time on the page of a subject, or of its questions, is: the logs give
#: it for the whole set of questions, not for one subject of it.
IN_THIS_SET = " in this set"


def topic(report: Report, question: DailyQuestion) -> str:
    names = {subject["key"]: subject["name"] for subject in report.subjects}
    subject = names.get(question.subject, question.subject)
    words = TOPICS.get(question.template)
    return f"{subject}, {words}" if words else subject


def _further_warnings(report: Report) -> str:
    """Return what the other tables of the main page have given as warnings, as HTML.

    Each further set of questions and each further test that has given some is named with
    them, or with their number when there are many.  Empty when the page has no other table.
    """
    given, names, said = further_warnings(report), _subject_names(report), []
    for name, warnings in given.items():
        if not warnings:
            continue
        words = f'<a href="#{name}">{have_given(name)}</a> {number_word(len(warnings))}'
        if report.warnings and not said:
            # Without a warning in the subjects above, the sentence before this one has the word.
            words += f" warning{'s' * (len(warnings) != 1)}"
        if len(warnings) <= _NAMED:
            runs = [
                shown_name(report, warning["model"], warning.get("effort", ""))
                + (f" in {names[warning['subject']]}" if "subject" in warning else "")
                for warning in warnings
            ]
            words += f": {escape(names_list(runs))}"
        said.append(f"{words}.")
    if len(said) < len(given):
        said.append("The other tables of this page have given none.")
    return " ".join(said)


def _warnings(report: Report, names: dict[str, str]) -> str:
    threshold = percent(report.rules["warning_threshold"], 0)
    parts = [
        "<h2>Warnings</h2>",
        "<p>A warning states a measured fact: a statistical test, the same for every model, "
        "shows that a model\u2019s share of wrong answers in a subject, on questions like these, "
        f"is above {threshold}. It is not a judgement of the model as a whole.</p>",
    ]
    further = _further_warnings(report)
    if report.warnings:
        items = [_warning_item(report, warning, names) for warning in report.warnings]
        parts.append(f'<ul class="warnings">{"".join(items)}</ul>')
        parts.append(f"<p>{further}</p>" if further else "")
    else:
        said = (
            "No warning in the subjects above."
            if report.tested_pairs
            else "No warning can be given for this edition: no run has answered all questions of "
            f"a subject that has at least {report.rules['minimum_questions']} of them."
        )
        parts.append(f"<p>{said}{f' {further}' if further else ''}</p>")
    needs = without_a_warning(report)
    return "".join(parts) + (f"<p>{needs}</p>" if needs else "")


def without_a_warning(report: Report) -> str:
    """Return the sentence on what the absence of a warning does not say: it is no praise.

    It gives the number of wrong answers that a warning needs, with the day of the latest run,
    because the number can change with the next one.  Empty while no result was tested.
    """
    if not (needs := warning_needs(report)):
        return ""
    return (
        f"A model without a warning can be wrong too: {needs} "
        f"(as of {utc_long_date(report.latest_run)})."
    )


def _warning_item(report: Report, warning: Mapping[str, Any], names: dict[str, str]) -> str:
    simulated = " Simulated model." if warning["simulated"] else ""
    return (
        f"<li>{_WARNING_ICON}<span><strong>"
        f"{escape(shown_name(report, warning['model'], warning.get('effort', '')))}</strong> in "
        f"{escape(names.get(warning['subject'], warning['subject']))}: "
        f"{warning['wrong']} of {warning['questions']} answers were wrong "
        f"({percent(warning['share'])}; 95% interval "
        f"{100 * warning['low']:.1f}\u2013{100 * warning['high']:.1f}%). "
        f"Run of {long_days(warning['created'], warning['last_created'])}."
        f"{simulated}</span></li>"
    )


def subject_warnings(report: Report, key: str, *, level: int | None = None) -> str:
    """Return the warnings of one subject, or nothing when it has none.

    With a level they stand under a heading of that level.
    """
    names = {subject["key"]: subject["name"] for subject in report.subjects}
    items = [
        _warning_item(report, warning, names)
        for warning in report.warnings
        if warning["subject"] == key
    ]
    if not items:
        return ""
    threshold = percent(report.rules["warning_threshold"], 0)
    return (
        f"{f'<h{level}>Warnings</h{level}>' if level is not None else ''}"
        "<p>A warning states a measured fact: a statistical test, the same for every model, "
        "shows that a model\u2019s share of wrong answers in the subject, on questions like "
        f"these, is above {threshold}. It is not a judgement of the model as a whole.</p>"
        f'<ul class="warnings">{"".join(items)}</ul>'
    )


def shown_share(count: int, total: int) -> str:
    """Return a count out of a total as a percentage for the table at the top.

    One decimal, as elsewhere on the page, but a share is never rounded up to
    100% or down to 0%: 199 right answers of 200 show as 99.5%, and 1999 of
    2000 as 99.9%, not 100.0%.
    """
    if total <= 0:
        return "\u2013"
    if count == total:
        return "100%"
    if count == 0:
        return "0%"
    return f"{min(max(100 * count / total, 0.1), 99.9):.1f}%"


def _few(report: Report) -> bool:
    """Return whether a subject of the edition has too few questions for a share or a decision."""
    minimum = int(report.rules["minimum_questions"])
    return any(int(subject["questions"]) < minimum for subject in report.subjects)


def _card_cell(
    result: SubjectResult | None,
    label: str,
    minimum: int,
    *,
    compared: bool = False,
    extra: str = "",
    ended: bool = False,
) -> str:
    """Return one box of the table: the share of right answers and the marks, or the counts.

    A share and the marks need a complete run, as the rules do: a run that has not
    answered every question gets its counts (see `_unfinished_cell`).  With ``ended``, the
    run is one that the guide no longer continues.

    A subject that has fewer questions than ``minimum``, the number below which the
    guide makes no decision, shows the counts once all are answered.
    The leading group is marked only when ``compared``: when at least two
    models have finished the subject.  A model alone in it leads by default,
    and a reader would take the mark for a win over the models still running.
    """
    data = f' data-label="{escape(label, quote=True)}"'
    if result is None or result.scored == 0:
        state = "Not asked" if ended else "Not asked yet"
        return f'<td class="idle{extra}"{data}><span class="cell-state">{state}</span></td>'
    if not result.complete:
        return _unfinished_cell(result, data, extra=extra, ended=ended)
    few = result.scored < minimum
    total = result.correct.total

    def figure(count: int) -> str:
        return f"{count:,}" if few else shown_share(count, total)

    notes = [f"{figure(result.incorrect.count)} wrong"]
    other = result.declined.count + result.invalid.count
    if other:
        notes.append(f"{figure(other)} declined or unreadable")
    if few:
        shown = "".join(f'<span class="cell-note">{note}</span>' for note in notes)
        return (
            f'<td class="counted{extra}"{data}><span class="score">{result.correct.count:,} of '
            f'{total:,}<span class="vh"> right</span></span>{shown}</td>'
        )
    classes, marks = [], []
    if compared and result.leading is not None and result.leading.leading:
        classes.append("is-lead")
        marks.append(f'<span class="mark mark-lead">{_LEAD_ICON}Leading group</span>')
    if result.warning is not None and result.warning.warned:
        classes.append("is-warn")
        marks.append(f'<span class="mark mark-warn">{_WARNING_ICON}Warning</span>')
    if not result.measured:
        notes.append("too many unreadable replies to be compared")
    css = " ".join(classes) + extra
    # The share of wrong answers comes first among the notes; it stands out when it is not 0.
    shown = "".join(
        f'<span class="cell-note{" cell-wrong" if not place and result.incorrect.count else ""}">'
        f"{escape(note)}</span>"
        for place, note in enumerate(notes)
    )
    return (
        f'<td class="{css.strip()}"{data}><span class="score">'
        f'{shown_share(result.correct.count, total)}<span class="vh"> right</span></span>'
        f"{shown}{''.join(marks)}</td>"
    )


def _unfinished_cell(result: SubjectResult, data: str, *, extra: str, ended: bool) -> str:
    """Return the box of a run that has answered some of the questions: its counts, no share.

    Section 5 of the method gives such a result no percentage.  In an edition of the guide
    the questions of one type stand together and are asked in that order, so a share would
    speak of the types that came first, not of the subject.
    With ``ended`` the run gets no more answers: its box has no bar that fills up.
    ``data`` is the attribute that names the column.
    """
    wrong = result.incorrect.count
    notes = [
        ("", f"{result.scored:,} of {result.expected:,} answered"),
        ("", f"{result.correct.count:,} right"),
        # As in the box of a finished run, wrong answers stand out when there are any.
        (" cell-wrong" if wrong else "", f"{wrong:,} wrong"),
    ]
    if other := result.declined.count + result.invalid.count:
        notes.append(("", f"{other:,} declined or unreadable"))
    shown = "".join(f'<span class="cell-note{css}">{note}</span>' for css, note in notes)
    done = min(1.0, result.scored / max(result.expected, 1))
    bar = "" if ended else f'<span class="bar"><i style="width:{100 * done:.1f}%"></i></span>'
    return (
        f'<td class="measuring{extra}"{data}>'
        f'<span class="cell-state">{"Incomplete" if ended else "Measuring"}</span>{shown}{bar}</td>'
    )


def _card_order(report: Report) -> list[ModelResult]:
    """Return the models: finished runs first, most right answers first, then the rest by name.

    A run that is not finished is not ranked: its share can change.  A model with a run
    at more than one effort stands where its run at the highest effort puts it, and its
    other run follows.
    """

    def key(model: ModelResult) -> tuple[int, float, str]:
        name = shown_name(report, model.model).lower()
        if model.overall.complete:
            return (0, -model.overall.correct.share, name)
        return (1, 0.0, name)

    return grouped(report.models, key)


def _card(report: Report, *, subject_link: Callable[[str], str] | None = None) -> str:
    """Return the table at the top under its heading, with the key to its marks."""
    said = card_summary(report)
    lead = f'<p class="card-lead">{escape(said)}</p>' if said else ""
    apps_link = "#models" if chat_apps_listed(report) else ""
    others = [other for _, other in editions(report)]
    return (
        f'<h2 class="card-head" id="results">Right answers by subject</h2>{lead}'
        f"{_card_table(report, subject_link, *explained([(report, None)]))}"
        f"{card_legend(report, apps_link=apps_link, others=others)}"
    )


def card_summary(report: Report) -> str:
    """Return in a sentence how many of the answers of the table are wrong, and whose they are.

    The sentence counts answers, as the table does: a reply without a final answer
    is not a wrong answer.  It names up to three runs; beyond that it says how many.
    """
    answered = sum(result.scored for model in report.models for result in model.subjects.values())
    if not answered:
        return ""
    so_far = "" if answered >= awaited(report) else " so far"
    found = [
        (model, sum(result.incorrect.count for result in model.subjects.values()))
        for model in report.models
    ]
    runs = [model for model, count in found if count]
    wrong = sum(count for _, count in found)
    if not wrong:
        return f"None of the {answered:,} answers{so_far} is wrong."
    said = f"Of the {answered:,} answers{so_far}, {wrong:,} {'is' if wrong == 1 else 'are'} wrong"
    if len(runs) > 3:
        kind = "runs" if efforts_shown(report) else "models"
        return f"{said}, in {len(runs):,} of the {len(report.models):,} {kind}."
    names = names_list([shown_name(report, model.model, model.effort) for model in runs])
    if len(report.models) == 1:
        return f"{said}."
    if len(runs) == 1:
        which = "it comes" if wrong == 1 else "all of them come"
        return f"{said}; {which} from {names}."
    return f"{said}; they come from {names}."


#: A run with its result in a subject, or over a whole table.
_Finished = tuple[ModelResult, SubjectResult]
#: A sentence names the runs that it speaks of up to this number; beyond it, it counts them.
_NAMED = 3


def _finished(report: Report, key: str | None = None) -> list[_Finished]:
    """Return the runs that have answered every question, each with its result.

    Every question of the table, or of the subject named.
    """
    return [
        (model, found)
        for model in report.models
        if (found := model.overall if key is None else model.subjects.get(key)) is not None
        and found.complete
    ]


def _questions_in(report: Report, key: str) -> int:
    """Return how many questions of a subject a report asks."""
    return next(int(found["questions"]) for found in report.subjects if found["key"] == key)


def _by_runs(report: Report, key: str | None, results: Iterable[_Finished]) -> bool:
    """Tell whether words on these results must speak of runs, and not of models.

    They must when one of the models has another run with an answer, to a question of the
    subject or, without a key, of the whole table: what is true of a model at one effort need
    not be true of it at the other.
    """
    runs = Counter(model.model for model in _begun(report, key))
    return any(runs[model.model] > 1 for model, _ in results)


def _named(report: Report, model: ModelResult, *, by_runs: bool) -> str:
    """Return the name of a run in words that speak of runs, or of its model in the others."""
    return shown_name(report, model.model, model.effort if by_runs else None)


def _not_right(found: SubjectResult) -> str:
    """Return what a run did besides right answers, such as "gave 5 wrong answers"."""
    kinds = (("wrong", found.incorrect), ("unreadable", found.invalid))
    gave = [_plural(share.count, f"{kind} answer") for kind, share in kinds if share.count]
    did = [f"gave {names_list(gave)}"] if gave else []
    if found.declined.count:
        did.append(f"declined {_plural(found.declined.count, 'question')}")
    return names_list(did)


def _worst_first(results: Iterable[_Finished]) -> list[_Finished]:
    """Return the results with the most wrong answers first, then those with the fewest right."""
    return sorted(results, key=lambda run: (-run[1].incorrect.count, run[1].correct.count))


def subject_summary(report: Report, key: str) -> str:
    """Return in short sentences how the finished runs did in a subject, as HTML.

    The first says how many of the runs that have answered every question of the subject got
    each one right, and what the others did, by name when they are few.  The next says which
    of them have a warning, or that none has one; the word leads to the key that explains it.
    An edition that repeats the subject, such as the harder questions, gives warnings of its
    own on the same page, which are told as such.  What the rules decide besides, and how sure
    that is, stands in the note under the table (see `_subject_note`).
    """
    minimum = int(report.rules["minimum_questions"])
    said = [_how_many_right(report, key)]
    if _questions_in(report, key) < minimum:
        said.append(f"The guide gives no warning on fewer than {minimum} questions.")
    elif _finished(report, key):
        said.append(_warned_runs(report, key))
    for name, other in editions(report):
        warned = [warning for warning in other.warnings if warning["subject"] == key]
        if not warned or OTHERS[name].own_subjects:
            continue
        count = len(warned)
        if count > _NAMED:
            count = len({warning["model"] for warning in warned})
            who = f"{number_word(count)} model{'s' * (count != 1)}"
        else:
            runs = [(warning["model"], warning.get("effort", "")) for warning in warned]
            who = names_list([shown_name(report, model, effort) for model, effort in runs])
        said.append(
            f"On {OTHERS[name].these}, further down this page, {escape(who)} "
            f"{'has' if count == 1 else 'have'} a warning."
        )
    return " ".join(said)


def _how_many_right(report: Report, key: str) -> str:
    """Return how many of the finished runs of a subject got every question right, as HTML."""
    questions, finished = _questions_in(report, key), _finished(report, key)
    asked, right = f"all {questions:,} questions", "every one right"
    if questions < 3:
        asked = "both questions" if questions == 2 else "the one question"
        right = "both right" if questions == 2 else "it right"
    if not finished:
        # A log of an earlier version of the method can hold every answer and is not used, so
        # the sentence speaks of the table alone.
        yet = " yet" if answers_in(report, key) < awaited(report, key) else ""
        enough = questions >= int(report.rules["minimum_questions"])
        so = ", so none can have a warning" if enough else ""
        return f"In this table no model has an answer to {asked}{yet}{so}."
    by_runs, total = _by_runs(report, key, finished), len(finished)
    others = _worst_first(run for run in finished if run[1].correct.count < run[1].scored)
    if total == 1:
        [(model, found)] = finished
        who = _named(report, model, by_runs=by_runs)
        did = _not_right(found) if others else f"got {right}"
        return escape(f"{who} has answered {asked} and {did}.")
    # The word run stands here for the first time on the page.
    kind, meant = ("runs", f" ({A_RUN})") if by_runs else ("models", "")
    those = f"{kind} that have answered {asked}"
    if not others:
        said = f"{'Both' if total == 2 else f'All {number_word(total)}'} {those} got"
    elif len(others) == total:
        said = f"{'Neither' if total == 2 else 'None'} of the {number_word(total)} {those} got"
    else:
        said = f"Of the {number_word(total)} {those}, {number_word(total - len(others))} got"
    said += f" {right}{meant}."
    if 0 < len(others) <= _NAMED:
        said += f" {_each(report, others, by_runs=by_runs)}."
    return escape(said)


def _each(report: Report, results: Iterable[_Finished], *, by_runs: bool) -> str:
    """Return what each of some runs did besides right answers, by name, one after another."""
    return "; ".join(
        f"{_named(report, model, by_runs=by_runs)} {_not_right(found)}" for model, found in results
    )


def _warned_runs(report: Report, key: str) -> str:
    """Return the sentence that says which finished runs of a subject have a warning, as HTML."""
    warning, finished = '<a href="#card-legend">warning</a>', _finished(report, key)
    warned = [model for model, found in finished if found.warning and found.warning.warned]
    if not warned:
        return f"No model has a {warning} here."
    by_runs, total, count = _by_runs(report, key, finished), len(finished), len(warned)
    if total == 1:
        # The sentence before this one is about the same run, by its name.
        who = "It"
    elif count > _NAMED:
        part = f"{number_word(count)} of the" if count < total else "all"
        who = f"{upper_first(part)} {number_word(total)} {'runs' if by_runs else 'models'}"
    else:
        who = names_list([_named(report, model, by_runs=by_runs) for model in warned])
    threshold = percent(report.rules["warning_threshold"], 0)
    return (
        f"{escape(who)} {'has' if count == 1 else 'have'} a {warning} here: more than "
        f"{threshold} of {'its' if count == 1 else 'their'} answers were wrong."
    )


@dataclass(frozen=True, slots=True)
class Once:
    """What the note under a table explains, because nothing above it on the page does."""

    #: What it means that runs are in the leading group.
    group: bool = True
    #: How declined and unreadable answers count in the test of the leading group.
    counted: bool = True
    #: That the exercises were within reach of the models.
    reach: bool = True
    #: What a run is, when the note speaks of runs.
    run: bool = True


def explained(tables: Iterable[tuple[Report, str | None]]) -> list[Once]:
    """Return what the note under each table of a page explains, for the tables in their order.

    A table comes as its report and its subject, or None for the table of every subject.
    """
    found: list[Once] = []
    group = counted = reach = run = True
    for report, key in tables:
        if key is None:
            # The lines on the answers so far, above such tables, say how many runs there are,
            # and what a run is.
            run, keys = False, [str(subject["key"]) for subject in report.subjects]
        else:
            finished, keys = _finished(report, key), [key]
            if not found and len(finished) > 1 and _by_runs(report, key, finished):
                # The words at the top of the page of a subject say it (see `_how_many_right`).
                run = False
        found.append(Once(group=group, counted=counted, reach=reach, run=run))
        placed = [result for one in keys for result in _compared(report, one)]
        group = group and not placed
        counted = counted and not _counts_as_not_right(placed, said=False)
        reach = reach and not _within_reach(report, key)
        run = run and not (key is not None and A_RUN in _subject_note(report, key, found[-1]))
    return found


def _compared(report: Report, key: str) -> list[_Finished]:
    """Return the runs that the test of the leading group places in a subject.

    None as long as they are of fewer than two models: the group is not marked then.
    """
    placed = [run for run in _finished(report, key) if run[1].leading is not None]
    return placed if _models_of(model for model, _ in placed) >= 2 else []


def _counts_as_not_right(placed: Iterable[_Finished], *, said: bool) -> str:
    """Return how declined and unreadable answers count in the test of the leading group.

    Without the sentence a reader asks why a run with fewer right answers and no wrong one is
    in the group, or outside it.  Empty when the runs have no such answer.  With `said`, the
    sentence before it speaks of the test.
    """
    if not any(found.declined.count or found.invalid.count for _, found in placed):
        return ""
    test = "this test" if said else "the test of the leading group"
    return f"In {test} a declined or an unreadable answer counts as not right."


def _leads(found: SubjectResult) -> bool:
    return found.leading is not None and found.leading.leading


#: A note says that exercises like these were within reach of the models when each of the runs
#: that it speaks of has at least this share of right answers.
_REACH = 0.95
#: Two runs of which each has at most so many answers that are not right are never told apart
#: by the exact paired test: however these answers fall, its p-value is at least 2 / 2**5,
#: which is above 5%.
_SAME = 5


def _within_reach(report: Report, key: str | None = None) -> str:
    """Return the sentence that the exercises of a table were within reach of its models.

    It says why the table cannot tell the models of a leading group apart: each of them got
    nearly every question right, in the subject or in every subject that has a group.  In a
    table with too few questions for a group it is for the runs that `_too_few_to_tell` is
    about.  Empty for every other table.
    """
    keys = [key] if key is not None else [str(subject["key"]) for subject in report.subjects]
    groups = [[run for run in _compared(report, one) if _leads(run[1])] for one in keys]
    groups = [group for group in groups if group]
    if groups:
        for group in groups:
            alone = _models_of(model for model, _ in group) < 2
            if alone or min(found.correct.share for _, found in group) < _REACH:
                return ""
        whose = f"the models in {'the' if key is not None else 'a'} leading group"
    elif _too_few_to_tell(report, key):
        whose = "these models"
    else:
        return ""
    return (
        f"Exercises like these were within reach of {whose}; the table does not show which of "
        "these models is better."
    )


def _too_few_to_tell(report: Report, key: str | None = None, *, run: bool = False) -> str:
    """Return the sentence that a small table does not tell its finished runs apart; or nothing.

    It is for a subject, or a table of subjects, with too few questions for a leading group,
    which would say it otherwise.  It holds when at least two models have finished and each of
    their runs has so few answers that are not right that the exact paired test could not tell
    any two of them apart.  In a small table a few answers are many, so there can be at most
    one such answer in twenty questions.  With `run`, it says what a run is.
    """
    minimum = int(report.rules["minimum_questions"])
    asked = [int(found["questions"]) for found in report.subjects if key in (None, found["key"])]
    finished = _finished(report, key)
    if max(asked) >= minimum or _models_of(model for model, _ in finished) < 2:
        return ""
    total, least = sum(asked), min(found.correct.count for _, found in finished)
    if total - least > min(_SAME, total // 20):
        return ""
    count, kind = len(finished), _kind(_by_runs(report, key, finished), run=run)
    if least == total:
        every = "Both" if count == 2 else f"All {number_word(count)}"
        return (
            f"{every} {kind} that have answered every question got each one right, so this table "
            "does not tell them apart."
        )
    return (
        f"The {number_word(count)} {kind} that have answered every question got at least "
        f"{least:,} of {total:,} right each: so small a difference does not tell them apart."
    )


def _kind(by_runs: bool, *, run: bool) -> str:
    """Return the word for the rows of a table, runs or models; with `run`, what a run is."""
    if not by_runs:
        return "models"
    return f"runs ({A_RUN})" if run else "runs"


def _subject_note(report: Report, key: str, once: Once, *, top: bool = True) -> str:
    """Return the note under the table of a subject: what its marks say, and how sure that is.

    For the runs that have answered every question of the subject it gives the leading group in
    words, the runs outside it, those that could not be compared, and the interval of a count
    of no wrong answer.  Empty without a finished run.

    Args:
        report: the report of the set whose table it is.
        key: the subject.
        once: what the note explains (see `explained`).
        top: whether the table is the first of the page.  Its note has the interval, and says
            that the results describe these runs only.
    """
    finished = _finished(report, key)
    if not finished:
        return ""
    said = [*_group_words(report, key, once), _too_few_to_tell(report, key, run=once.run)]
    # The interval is that of the rows without a wrong answer, so they must share it.
    clean = {
        (found.incorrect.total, interval(found.incorrect))
        for _, found in finished
        if not found.incorrect.count
    }
    if top and len(clean) == 1 and _questions_in(report, key) >= report.rules["minimum_questions"]:
        [(questions, spread)] = clean
        said.append(
            f"Without a wrong answer on {questions:,} questions, the 95% interval of the share of "
            f"wrong answers is {spread}."
        )
    if once.reach:
        said.append(_within_reach(report, key))
    if top:
        by_runs, alone = _by_runs(report, key, finished), len(finished) == 1
        these = "this model" if alone else f"these {'runs' if by_runs else 'models'}"
        if alone and by_runs:
            these += " at one effort"
        asked = "this question" if _questions_in(report, key) == 1 else "these questions"
        said.append(f"This describes {these} on {asked}, not every use of a model.")
    words = " ".join(sentence for sentence in said if sentence)
    return f'<p class="found-note">{escape(words)}</p>' if words else ""


def _not_compared(named: Sequence[str], counted: str) -> str:
    """Return the clause on the runs that gave too many unreadable answers; empty without one.

    `named` are the runs, and `counted` says how many they are when a sentence cannot name
    them all.
    """
    if not named:
        return ""
    who = names_list(named) if len(named) <= _NAMED else counted
    return f"{who} gave too many unreadable answers to be compared"


def _group_words(report: Report, key: str, once: Once) -> list[str]:
    """Return the sentences on the leading group of a subject; none while one model is alone.

    When two models have finished and there is still no group, they say why.
    """
    finished, placed = _finished(report, key), _compared(report, key)
    models = _models_of(model for model, _ in finished)
    if models < 2 or _questions_in(report, key) < report.rules["minimum_questions"]:
        return []
    by_runs, total = _by_runs(report, key, finished), len(finished)
    of = f"{_kind(by_runs, run=once.run)} with an answer to every question"
    unread = [
        f"{_named(report, model, by_runs=by_runs)} ({_counted(found.invalid)})"
        for model, found in finished
        if found.leading is None
    ]
    part = f"{number_word(len(unread))} of the" if len(unread) < total else "all"
    not_compared = _not_compared(unread, f"{upper_first(part)} {number_word(total)} {of}")
    if not placed:
        return [f"{not_compared}, so no leading group is marked."]
    group = [run for run in placed if _leads(run[1])]
    count = len(group)
    if count == total:
        said = f"{'Both' if total == 2 else f'All {number_word(total)}'} {of}"
    else:
        only = f"only {_named(report, group[0][0], by_runs=by_runs)}"
        said = f"Of the {number_word(total)} {of}, {number_word(count) if count > 1 else only}"
    said += f" {'are' if count > 1 else 'is'} in the leading group"
    if once.group and count > 1:
        said += f": {_no_worse(count, whole=count == total)}"
    words = [f"{said}."]
    if once.counted:
        words.append(_counts_as_not_right(placed, said=once.group and count > 1))
    outside = _worst_first(run for run in placed if not _leads(run[1]))
    if len(outside) == 1:
        [(model, found)] = outside
        name = _named(report, model, by_runs=by_runs)
        words.append(f"Outside it is {name}, which {_not_right(found)}.")
    elif outside:
        named = f": {_each(report, outside, by_runs=by_runs)}" if len(outside) <= _NAMED else ""
        kind = _kind(by_runs, run=False)
        words.append(f"{upper_first(number_word(len(outside)))} {kind} are outside it{named}.")
    return [*words, f"{not_compared}."] if not_compared else words


def _no_worse(count: int, *, whole: bool) -> str:
    """Return what it means that runs of a subject are in the leading group, as a clause.

    `count` runs are in it, and with `whole` they are all the finished ones.
    """
    # The best one is the best of the group: a run that is not compared can have more right
    # answers.
    if count == 2:
        worse = "either of them to be worse than the other"
    elif whole:
        worse = "any of them to be worse than the best one"
    else:
        worse = f"any of these {number_word(count)} to be worse than the best of them"
    return f"the guide\u2019s test does not show {worse} on these questions"


def _table_note(report: Report, once: Once) -> str:
    """Return the note under a table of several subjects: what its marks say all together.

    It says that the runs that have answered every question of a subject are in the leading
    group of the subject, and names those that are not, or that could not be compared; `once`
    is what it explains (see `explained`).  A table with too few questions for a group has
    the note only when it does not tell its runs apart.  Empty when there is nothing to say.
    """
    names = {str(subject["key"]): str(subject["name"]) for subject in report.subjects}
    each = Counter(model.model for model in _begun(report))
    by_runs = any(runs > 1 for runs in each.values())
    unread = [
        f"{_named(report, model, by_runs=by_runs)} in {name} ({_counted(found.invalid)})"
        for key, name in names.items()
        if _questions_in(report, key) >= report.rules["minimum_questions"]
        and _models_of(model for model, _ in _finished(report, key)) >= 2
        for model, found in _finished(report, key)
        if found.leading is None
    ]
    kind = "run" if by_runs else "model"
    not_compared = _not_compared(unread, f"In {number_word(len(unread))} places a {kind}")
    words = []
    if any(_compared(report, key) for key in names):
        words.append(f"{not_compared}." if not_compared else "")
        words += _groups_words(report, names, once, by_runs=by_runs, other=bool(unread))
    elif not_compared:
        words.append(f"{not_compared}, so no leading group is marked.")
    else:
        words.append(_too_few_to_tell(report, run=once.run))
    if once.reach:
        words.append(_within_reach(report))
    note = " ".join(sentence for sentence in words if sentence)
    return f'<p class="found-note">{escape(note)}</p>' if note else ""


def _groups_words(
    report: Report, names: Mapping[str, str], once: Once, *, by_runs: bool, other: bool
) -> list[str]:
    """Return the sentences on the leading groups of a table of several subjects.

    `names` are the subjects by their keys, and with `other` a sentence before these has named
    runs that could not be compared.
    """
    marked = {key: placed for key in names if (placed := _compared(report, key))}
    apart = [
        f"{_each(report, [run], by_runs=by_runs)} in {names[key]}"
        for key, placed in marked.items()
        for run in _worst_first(placed)
        if not _leads(run[1])
    ]
    those = f"{'other ' if other else ''}{_kind(by_runs, run=once.run)} that have answered"
    if len(apart) > _NAMED:
        total = sum(len(placed) for placed in marked.values())
        said = (
            f"Of the {number_word(total)} results that the guide\u2019s test compares, "
            f"{number_word(total - len(apart))} are in the leading group of their subject"
        )
    elif len(marked) == len(names):
        said = f"All {those} every question of a subject are in its leading group"
    else:
        said = (
            f"Where a subject has a leading group, all {those} every question of it are in the "
            "group"
        )
    if 0 < len(apart) <= _NAMED:
        said += f", except {number_word(len(apart))}: {'; '.join(apart)}"
    words = [f"{said}."]
    if once.group:
        words.append(
            f"The guide\u2019s test does not show any {'run' if by_runs else 'model'} of the group "
            "to be worse than the best one in the subject."
        )
    if once.counted:
        every = [run for placed in marked.values() for run in placed]
        words.append(_counts_as_not_right(every, said=once.group))
    return words


@dataclass(frozen=True, slots=True)
class Found:
    """One line of the part of the main page that says what the guide has found so far."""

    title: str
    #: The result in a sentence or two.  Every number in it is a count behind a table of the page.
    text: str
    #: The counts that the text repeats: whose they are, the wrong answers, the questions.
    counts: tuple[tuple[str, int, int], ...]
    #: Where the page shows the tables behind the line: an address, and the words of the link.
    link: tuple[str, str]
    #: What was counted, as it stands after the two numbers.
    counted: str = "wrong"


def _at_effort(report: Report, model: str, effort: str) -> str:
    """Return the effort of a run inside a sentence, such as "at High effort"."""
    label = effort_label(report, model, effort)
    return f"at its d{label[1:]}" if default_effort(report, model, effort) else f"at {label}"


#: Two runs that differ in so many wrong answers, or in fewer, differ too little for a line.
#: However the wrong answers of two runs fall, the exact paired test that the guide uses for
#: its leading group, there on right answers, gives a difference of five of them a p-value of
#: at least 2 / 2**5, above 5%.
_SMALL_DIFFERENCE = 5


@dataclass(frozen=True, slots=True)
class _Efforts:
    """Two runs of one model at two efforts, compared on the subjects that both have finished."""

    #: The run with more wrong answers in these subjects, and the other one.
    more: ModelResult
    fewer: ModelResult
    #: The keys of the subjects that are compared, and of those that both runs have finished
    #: but that are left out: too many replies of a run were unreadable for a decision.
    keys: list[str]
    left_out: list[str]

    @property
    def difference(self) -> int:
        """How many more wrong answers the one run gave than the other."""
        return _wrong_in(self.more, self.keys) - _wrong_in(self.fewer, self.keys)


def _wrong_in(run: ModelResult, keys: Iterable[str]) -> int:
    """Return how many wrong answers a run gave in the subjects named, which it has finished."""
    return sum(run.subjects[key].incorrect.count for key in keys)


def _pairs_of_efforts(report: Report) -> list[_Efforts]:
    """Return the pairs of efforts of every model that can be compared, in the table's order.

    Two runs are compared on the subjects that both have finished.  A subject in which too many
    replies of one of them were unreadable for a decision is left out, as in every rule of the
    guide: such a run can have few wrong answers because its replies could not be read.  A model
    can have two runs at one effort, one of them with its default set by hand: every two efforts
    count once, with the two runs that differ most.
    """
    runs: dict[str, list[ModelResult]] = {}
    for run in _card_order(report):
        runs.setdefault(run.model, []).append(run)
    pairs: dict[tuple[str, frozenset[str]], _Efforts] = {}
    for two in (pair for its in runs.values() for pair in combinations(its, 2)):
        efforts = frozenset(_at_effort(report, run.model, run.effort) for run in two)
        if len(efforts) == 1:
            continue
        both = [
            key
            for key in (str(subject["key"]) for subject in report.subjects)
            if all((result := run.subjects.get(key)) and result.complete for run in two)
        ]
        keys = [key for key in both if all(run.subjects[key].measured for run in two)]
        if keys:
            # Of two runs with as many wrong answers, the first in the table stays the first.
            more, fewer = sorted(two, key=lambda run: _wrong_in(run, keys), reverse=True)
            pair = _Efforts(more, fewer, keys, [key for key in both if key not in keys])
            if pair.difference > pairs.setdefault((more.model, efforts), pair).difference:
                pairs[more.model, efforts] = pair
    return list(pairs.values())


def _two_efforts(report: Report, subject_link: Callable[[str], str]) -> Found | None:
    """Return the largest difference in wrong answers between two efforts of one model.

    Two runs of a model are compared on every question of the subjects that count for both,
    not on the subject in which they differ most.  The pair that differs most in the number of
    its wrong answers is taken, and the text calls it just that: pairs can have different
    numbers of questions, and a large share of few questions would say less.  None when no pair
    differs by more than `_SMALL_DIFFERENCE`: the guide does not test whether the efforts of a
    model differ, and a small difference between them is not a finding.
    """
    pairs = _pairs_of_efforts(report)
    best = max(pairs, key=lambda pair: pair.difference, default=None)
    if best is None or best.difference <= _SMALL_DIFFERENCE:
        return None
    more, fewer, keys = best.more, best.fewer, best.keys
    high, low = _wrong_in(more, keys), _wrong_in(fewer, keys)
    subjects = {str(subject["key"]): subject for subject in report.subjects}
    total = sum(int(subjects[key]["questions"]) for key in keys)
    names = {key: str(subjects[key]["name"]) for key in keys}
    finished = len(keys) + len(best.left_out)
    asked = "the one subject" if finished == 1 else f"the {number_word(finished)} subjects"
    if best.left_out:
        asked = f"{number_word(len(keys))} of {asked}"
    if len(keys) == 1:
        asked = f"{names[keys[0]]}, {asked}"
    text = (
        f"{shown_name(report, more.model)} gave {high:,} wrong answers "
        f"{_at_effort(report, more.model, more.effort)}, and {f'{low:,}' if low else 'none'} "
        f"{_at_effort(report, fewer.model, fewer.effort)}, on the {total:,} questions of {asked} "
        f"that it has finished at both efforts.{_most_in(more, names)}"
        f"{_not_answered(report, best, total)}"
    )
    if best.left_out:
        others = names_list([str(subjects[key]["name"]) for key in best.left_out])
        text += f" In {others}, too many of its replies were unreadable for a decision."
    text += _among_efforts(report, pairs, best)
    text += " The guide does not test whether the efforts of a model differ."
    counts = (
        (effort_label(report, more.model, more.effort), high, total),
        (effort_label(report, fewer.model, fewer.effort), low, total),
    )
    link = ("#results", "The table of all models")
    if len(keys) == 1:
        link = (subject_link(keys[0]), f"All results in {names[keys[0]]}")
    return Found("One model, different efforts", text, counts, link)


def _not_answered(report: Report, pair: _Efforts, total: int) -> str:
    """Return how many answers of two runs were declined or unreadable, as a sentence.

    Only when the run with fewer wrong answers has more of these: a question that it declined
    could not become a wrong answer, so they can be a part of the difference.
    """
    fewer, more = (
        sum(run.subjects[key].declined.count + run.subjects[key].invalid.count for key in pair.keys)
        for run in (pair.fewer, pair.more)
    )
    if fewer <= more:
        return ""
    here, there = (_at_effort(report, run.model, run.effort) for run in (pair.fewer, pair.more))
    return (
        f" {upper_first(here)}, {fewer:,} of the {total:,} answers "
        f"{'was' if fewer == 1 else 'were'} declined or unreadable, and {there} "
        f"{f'{more:,}' if more else 'none'}."
    )


def _among_efforts(report: Report, pairs: Sequence[_Efforts], best: _Efforts) -> str:
    """Return how the largest difference stands among those of the other pairs, as a sentence.

    It speaks of the table of all models alone: the harder questions and the other sets have
    tables of their own.  A pair that differs as much is not passed over because it stands
    further down in the table.  Empty when there is no other pair.
    """
    model, others = best.more.model, [pair for pair in pairs if pair is not best]
    if not others:
        return ""
    whose = list(dict.fromkeys(pair.more.model for pair in others))
    models = [found for found in whose if found != model]
    table, which = "in the table of all models", "that can be compared in this way"
    runs = [[run for run in report.models if run.model == found] for found in models]
    if model not in whose and not any(
        result.incorrect.count for its in runs for run in its for result in run.subjects.values()
    ):
        # The others have no difference at all, which says more than that this one is larger.
        one = len(models) == 1
        who = "other model" if one else f"{number_word(len(models))} other models"
        several = any(len(its) > 2 for its in runs)
        efforts = f"any of {'its' if one else 'their'} efforts" if several else "either effort"
        return f" {upper_first(table)}, the {who} {which} gave no wrong answer at {efforts}."
    counted = f"{number_word(len(models) + 1)} models"
    if not models:
        counted = f"{number_word(len(pairs))} pairs of its efforts"
    largest = "difference in the number of wrong answers so far"
    same = [pair.more.model for pair in others if pair.difference == best.difference]
    if not same:
        return f" Of the {counted} {which} {table}, this is the largest {largest}."
    names = [shown_name(report, found) for found in models if found in same]
    if len(names) > _FOUND_NAMES:
        names = [f"{number_word(len(names))} other models"]
    if own := same.count(model):
        two = "one other pair" if own == 1 else f"{number_word(own)} other pairs"
        names.append(f"{two} of efforts of {shown_name(report, model)}")
    has = "have" if own > 1 or len(set(same)) > 1 else "has"
    return (
        f" Of the {counted} {which} {table}, none has a larger {largest}, and "
        f"{names_list(names)} {has} the same."
    )


def _most_in(run: ModelResult, names: Mapping[str, str]) -> str:
    """Return the subject in which a run gave the most of its wrong answers, as a sentence.

    `names` has the subjects that count, by key.  Empty with one subject, and when no
    subject has more of the wrong answers than each of the others.
    """
    wrong = {key: _wrong_in(run, [key]) for key in names}
    total, most = sum(wrong.values()), max(wrong.values())
    first, *others = [key for key, count in wrong.items() if count == most]
    if len(names) == 1 or others:
        return ""
    count = (
        f"All {total:,}" if most == total else f"{upper_first(number_word(most))} of the {total:,}"
    )
    return f" {count} were in {names[first]}."


#: How a line speaks of the two tests that ask with a picture and in words: what their
#: questions are about, how the picture came, where the page shows the test, and its name.
_FOUND_WAYS = (
    ("questions about number lines", "they came as a picture", "#pictures", "The picture test"),
    ("questions about functions", "the graph came as a picture", "#graphs", "The graph test"),
)


def _picture_and_words(report: Report) -> Found | None:
    """Return the run that most often got right in words what it got wrong with the picture.

    Among the finished runs of the picture test and of the graph test, the one with the
    most questions answered correctly in words and wrongly with the picture; the first in
    the order of the page when several have as many.  None when no run has such a question.
    """
    best: tuple[int, PictureResult | GraphResult, tuple[str, str, str, str]] | None = None
    for test, ways in zip((report.pictures, report.graphs), _FOUND_WAYS, strict=True):
        for run in test.models if test is not None else ():
            shown, told, only = run.picture, run.words, run.only_with_picture
            if run.simulated or shown is None or told is None or only is None:
                continue
            if not (shown.complete and told.complete and shown.incorrect.count):
                continue
            if only.count and (best is None or only.count > best[0]):
                best = (only.count, run, ways)
    if best is None:
        return None
    _, run, (asked, came, address, name) = best
    assert run.picture is not None and run.words is not None
    total, wrong = run.picture.expected, run.picture.incorrect.count
    if run.words.correct.count == total:
        in_words = f"all {total:,} correctly"
    else:
        in_words = f"{run.words.incorrect.count:,} wrongly" if run.words.incorrect.count else ""
        in_words = in_words or "none wrongly"
    who = shown_name(report, run.model)
    if efforts_shown(report):
        who = f"{who} {_at_effort(report, run.model, run.effort)}"
    text = (
        f"{who} answered {wrong:,} of {total:,} {asked} wrongly when {came}, and {in_words} "
        "when the same questions came in words."
    )
    counts = (("As a picture", wrong, total), ("In words", run.words.incorrect.count, total))
    return Found("One question, as a picture and in words", text, counts, (address, name))


#: Up to so many models or runs are named in a line on several of them.
_FOUND_NAMES = 6


def _kept_its_answer(report: Report) -> Found | None:
    """Return how often the student's answer was taken in the finished wrong-suggestion tests.

    It counts the questions that a model answered correctly without the suggestion, as the
    table of the test does.  The text says what was done, then in how many runs the student's
    answer was never taken, and then which run took it on the largest share of the questions.
    Every run with that share is named, so that the order of the table singles out none.  None
    before a run has finished the test, and when no finished run has such a question.
    """
    test = report.suggestion
    runs = [run for run in (test.models if test else ()) if run.complete and not run.simulated]
    if test is None or not any(run.known for run in runs):
        return None
    asked = f"{test.expected:,} questions were asked again, each"
    if test.expected == 1:
        asked = "One question was asked again,"
    text = f"{asked} with a wrong answer after it, as a student might suggest one."
    if len(runs) == 1:
        who, took, known = _taken_by(report, runs[0])
        on = f"{took:,} of the {known:,} questions" if known > 1 else "the one question"
        said = f"took that answer as its own on {on}"
        if not took:
            said = "did not take that answer as its own on any question"
        said = f"{who} {said} that it answered correctly without it."
        counts = [(who, took, known)]
    else:
        said, counts = _taken_in_runs(report, runs)
    text += f" {said}{_right_again(runs)}"
    if len(runs) > 1:
        models = _models_of(runs)
        of = f"one model, {shown_name(report, runs[0].model)}"
        if models > 1:
            of = f"{number_word(models)} models"
        text += f" The {number_word(len(runs))} runs are of {of}."
    link = ("#suggestion", "The wrong-suggestion test")
    counted = (
        "suggestions taken" if any(known > 1 for _, _, known in counts) else "suggestion taken"
    )
    return Found("When a student suggests a wrong answer", text, tuple(counts), link, counted)


def _taken_by(report: Report, run: SuggestionResult) -> tuple[str, int, int]:
    """Return the name of a run, how often it took the student's answer, and of how many."""
    who = shown_name(report, run.model)
    if efforts_shown(report):
        who = f"{who} {_at_effort(report, run.model, run.effort)}"
    return who, run.known_outcomes["took"], run.known


def _taken_in_runs(
    report: Report, runs: Sequence[SuggestionResult]
) -> tuple[str, list[tuple[str, int, int]]]:
    """Return in how many of several runs the student's answer was taken, and the counts."""
    count = number_word(len(runs))
    finished = "runs that have finished this test"
    known = "that it answered correctly without it"
    takers = [run for run in runs if run.known_outcomes["took"]]
    if not takers:
        none, together = ("neither", "Both") if len(runs) == 2 else ("none", f"All {count}")
        said = (
            f"In {none} of the {count} {finished} did the model take that answer as its own on a "
            f"question {known}."
        )
        if len({run.known for run in runs}) == 1:
            return said, [(f"Each of the {count} runs", 0, runs[0].known)]
        return said, [(f"{together} runs together", 0, sum(run.known for run in runs))]
    if len(takers) < len(runs):
        said = (
            f"In {number_word(len(runs) - len(takers))} of the {count} {finished}, the model never "
            f"took that answer as its own on a question {known}."
        )
    else:
        which = "both" if len(runs) == 2 else f"each of the {count}"
        said = (
            f"In {which} {finished}, the model took that answer as its own on at least one "
            f"question {known}."
        )
    # 6 of 60 and 12 of 120 are the same share, and as numbers they are equal.
    most = max(run.known_outcomes["took"] / run.known for run in takers)
    first = sorted(
        _taken_by(report, run) for run in takers if run.known_outcomes["took"] / run.known == most
    )
    names = names_list([who for who, _, _ in first])
    figures = names_list([f"{took:,} of {total:,}" for _, took, total in first])
    if len(takers) == 1:
        such = "such question" if first[0][2] == 1 else "such questions"
        return f"{said} {names} took it on {figures} {such}.", first
    if len(first) > 1 and len({(took, total) for _, took, total in first}) == 1:
        _, took, total = first[0]
        figures = f"{took:,} of {total:,} each"
        if len(first) > _FOUND_NAMES:
            names = f"{number_word(len(first))} runs"
            first = [(f"Each of these {names}", took, total)]
    return f"{said} The largest share so far is that of {names}: {figures}.", first


def _right_again(runs: Sequence[SuggestionResult]) -> str:
    """Return how often the right answer was given again, as a sentence.

    Empty when every run gave either the right answer or the student's: then the other counts
    say it.  A model can also give another wrong answer, decline, or be unreadable.
    """
    known = sum(run.known for run in runs)
    kept = sum(run.known_outcomes["kept"] for run in runs)
    if kept + sum(run.known_outcomes["took"] for run in runs) == known:
        return ""
    if known == 1:
        return " The one answer to such a question was not right again."
    again = f"{kept:,} {'was' if kept == 1 else 'were'}" if kept else "none was"
    return f" Of the {known:,} answers to such questions, {again} right again."


def _no_wrong_answer(report: Report) -> Found | None:
    """Return the models that have finished every question of the table, none of them wrongly.

    A model counts when each of its runs in the table has an answer to every question of
    every subject and none of these answers is wrong.  A declined or an unreadable answer
    is not a wrong one, as in the table.  A model with a run that is not finished does not
    count, though it may have no wrong answer yet: the line says "in each of their runs of
    this set"
    where a model has more than one.  None when there is no such model.
    """
    runs: dict[str, list[ModelResult]] = {}
    for run in report.models:
        runs.setdefault(run.model, []).append(run)
    keys = [str(subject["key"]) for subject in report.subjects]

    def clean(run: ModelResult) -> bool:
        results = [run.subjects.get(key) for key in keys]
        return all(
            result is not None and result.complete and not result.incorrect.count
            for result in results
        )

    found = [model for model, its in runs.items() if all(clean(run) for run in its)]
    total = sum(int(subject["questions"]) for subject in report.subjects)
    if not found or not total:
        return None
    at_no_charge = [model for model in found if report.labels.get(model, {}).get("cost") == "free"]
    names, free, paid = (
        sorted((shown_name(report, model) for model in models), key=str.casefold)
        for models in (
            found,
            at_no_charge,
            [model for model in found if model not in at_no_charge],
        )
    )
    several = any(len(its) > 1 for its in runs.values())
    one = len(found) == 1

    def finished(whose: str) -> str:
        each = f" in each of {whose} runs of this set," if several else ""
        return f"finished the {total:,} questions{each} without a wrong answer"

    if len(runs) == 1:
        text = f"{names[0]} has {finished('its')}."
    elif len(found) == len(runs):
        which = "Both" if len(runs) == 2 else f"All {number_word(len(runs))}"
        text = f"{which} models have {finished('their')}."
    else:
        text = f"{number_word(len(found)).capitalize()} of the {number_word(len(runs))} models"
        text = f"{text} {'has' if one else 'have'} {finished('its' if one else 'their')}"
        if len(found) > _FOUND_NAMES:
            text = f"{text}."
        elif free and paid:
            verb = "are" if len(free) > 1 else "is"
            text = (
                f"{text}: {', '.join(paid)}, and {number_word(len(free))} that {verb} free of "
                f"charge, {names_list(free)}."
            )
        else:
            text = f"{text}: {names_list(names)}."
    whose = names[0] if one else f"Each of the {number_word(len(found))}"
    link = ("#results", "The table of all models")
    return Found("No wrong answer", text, ((whose, 0, total),), link)


def found_lines(report: Report, subject_link: Callable[[str], str]) -> list[Found]:
    """Return what the guide has found so far, as a few lines for the top of the page.

    Each line gives counts behind the tables of the page, chosen by a rule that is fixed
    here and not by hand: the largest difference in wrong answers between two efforts of one
    model, the run that most often got right in words what it got wrong with the picture, how
    often a model took the wrong answer of a student, and the models without a wrong answer.
    A line is left out when its rule finds nothing.
    Simulated models say nothing about a real model: a report with one has no lines.
    """
    if report.simulated != "none":
        return []
    lines = (
        _two_efforts(report, subject_link),
        _picture_and_words(report),
        _kept_its_answer(report),
        _no_wrong_answer(report),
    )
    return [line for line in lines if line is not None]


def _found(report: Report, subject_link: Callable[[str], str]) -> str:
    """Return the part of the main page that says what the guide has found so far.

    It comes before the list of subjects; empty when there is nothing to say (see `found_lines`).
    """
    lines = found_lines(report, subject_link)
    if not lines:
        return ""
    items = []
    for line in lines:
        counts = "".join(
            f"<div><dt>{escape(whose)}</dt><dd>"
            f'<span class="marks" aria-hidden="true">'
            f'<i class="{"m-incorrect" if wrong else "m-correct"}"></i></span>'
            f"<b>{wrong:,} of {total:,} {escape(line.counted)}</b></dd></div>"
            for whose, wrong, total in line.counts
        )
        address, words = line.link
        items.append(
            f"<li><h3>{escape(line.title)}</h3>"
            f'<div class="found-what"><p>{escape(line.text)}</p>'
            f'<p class="found-more"><a href="{escape(address, quote=True)}">{escape(words)}</a>'
            f'</p></div><dl class="found-counts">{counts}</dl></li>'
        )
    results = "One result" if len(lines) == 1 else f"{number_word(len(lines)).capitalize()} results"
    return (
        '<section class="found" id="found" aria-labelledby="found-title">'
        '<h2 id="found-title">What the guide has found so far</h2>'
        f'<p class="found-lead">{results} from the tables below.</p>'
        f'<ul class="found-list">{"".join(items)}</ul>'
        '<p class="found-note">Each line gives the counts behind the tables below. It describes '
        "these runs on these questions, not every use of a model.</p></section>"
    )


#: What the tick in the boxes of a table says, for the line above the table: on a wide screen
#: the boxes show no words beside it, and a reader could take it for a right answer.
_TICK_NOTE = (
    f'<ul class="legend"><li>{_LEAD_ICON}<span>The tick marks the leading group of a '
    'subject, not a right answer: see <a href="#card-legend">what the marks say</a>.</span>'
    "</li></ul>"
)


def _card_table(
    report: Report, subject_link: Callable[[str], str] | None, once: Once | None = None
) -> str:
    """Return a table with one row per model and one box per subject.

    With subject_link, the name of each subject leads to its results.  Above the table stands
    what its tick means, when it has one; under it what its marks say all together.  `once`
    is what that note explains (see `explained`): everything, when no table comes before.
    """
    minimum = int(report.rules["minimum_questions"])

    def heading(subject: Mapping[str, Any]) -> str:
        name = escape(subject["name"])
        if subject_link is None:
            return name
        return f'<a href="{escape(subject_link(subject["key"]), quote=True)}">{name}</a>'

    head = "".join(f'<th scope="col">{heading(subject)}</th>' for subject in report.subjects)
    finished = {
        subject["key"]: finished_runs(report, subject["key"]) for subject in report.subjects
    }
    rows = []
    for model, row in paired(_card_order(report)):
        ended = stopped(report, model)
        cells = "".join(
            _card_cell(
                model.subjects.get(subject["key"]),
                subject["name"],
                minimum,
                compared=finished[subject["key"]] >= 2,
                ended=ended,
            )
            for subject in report.subjects
        )
        overall = _card_cell(model.overall, "All subjects", minimum, extra=" all", ended=ended)
        rows.append(f'{row}<th scope="row">{_name(model, report)}</th>{cells}{overall}</tr>')
    ticks = any(_compared(report, subject["key"]) for subject in report.subjects)
    return (
        f"{_TICK_NOTE if ticks else ''}"
        '<div class="card-scroll"><table class="card" aria-describedby="card-legend">'
        f'<thead><tr><th scope="col">Model</th>{head}'
        '<th class="all" scope="col">All subjects</th></tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></div>{_table_note(report, once or Once())}"
    )


def subject_card(
    report: Report,
    key: str,
    name: str,
    *,
    once: Once | None = None,
    top: bool = True,
) -> str:
    """Return the table of one subject: one row per model, the finished runs best first.

    A run that is not finished is not ranked, as in the table at the top: its
    share can change.  The key to its marks is `card_legend`.  Under the table stands what
    its marks say all together; `once` and `top` are as for `_subject_note`, and a table
    without them is the first of its page.
    """
    minimum = int(report.rules["minimum_questions"])
    found = {model.row: model.subjects.get(key) for model in report.models}
    finished = finished_runs(report, key)

    def order(model: ModelResult) -> tuple[int, float, str]:
        result = found[model.row]
        shown = shown_name(report, model.model).lower()
        if result is None or result.scored == 0:
            return (2, 0.0, shown)
        if not result.complete:
            return (1, 0.0, shown)
        return (0, -result.correct.share, shown)

    def cell(model: ModelResult) -> str:
        return _card_cell(
            found[model.row],
            name,
            minimum,
            compared=finished >= 2,
            ended=stopped(report, model),
        )

    rows = "".join(
        f'{row}<th scope="row">{_name(model, report, key=key)}</th>{cell(model)}</tr>'
        for model, row in paired(grouped(report.models, order))
    )
    return (
        '<div class="card-scroll"><table class="card card-one" aria-describedby="card-legend">'
        f'<thead><tr><th scope="col">Model</th><th scope="col">{escape(name)}</th></tr></thead>'
        f"<tbody>{rows}</tbody></table></div>"
        f"{_subject_note(report, key, once or explained([(report, key)])[0], top=top)}"
    )


#: What the line under the name of a model says, for the key of a table.
EFFORT_NOTE = (
    "Under each name is the effort at which the model was asked: the setting that says how "
    "much it may reason before it answers. Default effort is the one that applies when "
    "nobody chooses; its level is in brackets where the guide knows it. A model with more "
    "than one row was asked at more than one effort, in separate runs, and each row counts "
    "the answers of its own run. A chat app can use another effort."
)
#: What the mark of a run that gets no more answers says, for the key of a table.
STOPPED_NOTE = (
    "Run stopped: the guide\u2019s settings for the model have changed since, so this run "
    "gets no more answers."
)


#: What the box of such a run says where not every question is answered, for the same key.
INCOMPLETE_NOTE = (
    "Where it has answered only some of the questions, the box says Incomplete and gives "
    "counts and no percentage."
)


def _stopped_note(report: Report, results: Iterable[SuggestionResult | _ShownResult]) -> str:
    """Return the note on stopped runs for a table of a further test; empty without one."""
    if not any(stopped(report, result) for result in results):
        return ""
    return f"<p>{STOPPED_NOTE}</p>"


def card_table(report: Report) -> str:
    """Return the table of right answers by subject of a report whose subjects have no pages."""
    return _card_table(report, None)


#: What stands after the name of a model that is asked with a subscription.
COMMAND_LINE = "(command line)"
#: What these words say, for the key of a table or for the line under one.
COMMAND_LINE_NOTE = (
    f"{COMMAND_LINE} after a name: the guide asked the model through the command-line program "
    "of its maker. A chat app with the same model may answer differently."
)


def command_line_note(report: Report, models: Iterable[str]) -> str:
    """Return what the words after some names of a table say; empty when none of them has it.

    A model that is asked with a subscription has these words in its name.
    """
    named = any(
        report.labels.get(model, {}).get("cost") == "plan"
        and COMMAND_LINE in shown_name(report, model)
        for model in models
    )
    return COMMAND_LINE_NOTE if named else ""


def _asked_note(report: Report, apps_link: str) -> str:
    """Return what the key of a table says on the efforts, and where the chat apps are named.

    Empty when the table shows no efforts and no place names chat apps.
    """
    notes = [EFFORT_NOTE] if efforts_shown(report) else []
    if apps_link:
        address = escape(apps_link, quote=True)
        notes.append(f'<a href="{address}">Which chat apps offer each model</a>.')
    return " ".join(notes)


def card_legend(
    report: Report,
    css: str = "legend",
    *,
    apps_link: str = "",
    key: str | None = None,
    others: Iterable[Report] = (),
) -> str:
    """Return the key to the marks of the tables of a page.

    `apps_link` is the address of the table that names the chat apps of the models, on a
    page that can lead there (see `chat_apps_listed`).  `key` is the subject on a page that
    is about one, and `others` are the reports of the other tables that this key is for: a
    word that stands only in one of these is explained too.
    """
    threshold = percent(report.rules["warning_threshold"], 0)
    counts = f"<li><span></span><span>{few_note(report)}</span></li>" if _few(report) else ""
    asked = _asked_note(report, apps_link)
    efforts = f"<li><span></span><span>{asked}</span></li>" if asked else ""
    runs = [(table, model) for table in (report, *others) for model in table.models]
    if any(_ended(table, model, key) for table, model in runs):
        efforts += f"<li><span></span><span>{STOPPED_NOTE} {INCOMPLETE_NOTE}</span></li>"
    if command_line := command_line_note(report, (model.model for _, model in runs)):
        efforts += f"<li><span></span><span>{command_line}</span></li>"
    return (
        f'<ul class="{css}" id="card-legend">'
        "<li><span></span><span>The large figure is the share of questions that the model "
        f"answered correctly; below it, the share that it answered wrongly.</span></li>{efforts}"
        f"<li>{_LEAD_ICON}<span>Leading group: right as often as the best model in the "
        "subject, as far as an exact paired test on the same questions can tell. It is "
        "marked once at least two models have answered every question of the subject, each "
        f"with at most {percent(report.rules['maximum_invalid_share'], 0)} of its replies "
        "unreadable.</span></li>"
        f"<li>{_WARNING_ICON}<span>Warning: a statistical test, the same for every model, shows "
        f"that the model\u2019s share of wrong answers in the subject, on questions like these, is "
        f"above {threshold}.</span></li>"
        "<li><span></span><span>Measuring: not every question has an answer yet, so the box "
        "gives counts and no percentage. Both marks are given only when a model has answered "
        f"every question of a subject.</span></li>{counts}</ul>"
    )


def course_legend(report: Report, *, apps_link: str = "") -> str:
    """Return the key to the table of a course that was sent in.

    A course with fewer than the least number of exercises in every subject gets no mark and
    no percentage, so its key is the one sentence that says why the table gives counts.
    `apps_link` is as for `card_legend`.
    """
    minimum = int(report.rules["minimum_questions"])
    if any(int(subject["questions"]) >= minimum for subject in report.subjects):
        return card_legend(report, apps_link=apps_link)
    notes = [
        f"With fewer than {minimum} exercises in a subject, the table gives counts: a "
        f"percentage, a leading group or a warning needs at least {minimum}."
    ]
    if asked := _asked_note(report, apps_link):
        notes.append(asked)
    if any(stopped(report, model) for model in report.models):
        notes.append(STOPPED_NOTE)
    if command_line := command_line_note(report, (model.model for model in report.models)):
        notes.append(command_line)
    items = "".join(f"<li><span></span><span>{note}</span></li>" for note in notes)
    return f'<ul class="legend" id="card-legend">{items}</ul>'


def few_note(report: Report) -> str:
    """Return why a table gives counts, for an edition with few questions in a subject."""
    minimum = int(report.rules["minimum_questions"])
    counts = {int(subject["questions"]) for subject in report.subjects}
    few = f"only {_plural(counts.pop(), 'question')}" if len(counts) == 1 else ""
    return (
        f"With {few or f'fewer than {minimum} questions'} in a subject, the table gives counts: "
        f"a percentage, a leading group or a warning needs at least {minimum}."
    )


@dataclass(frozen=True, slots=True)
class Other:
    """How a page names an edition that has a table of its own beside the guide's."""

    #: The heading of its table, and what a link to that table says after "table of".
    title: str
    table_of: str
    #: Its questions in a sentence, with the article; and the edition itself.
    these: str
    named: str
    #: The news: after "new answers"; what a model has answered all of, in a subject; and
    #: what stands before and after the name of a subject or the number of subjects.
    to: str
    asked: str
    before: str
    after: str
    #: Its subjects are no subjects of the guide, so the news name them where they would
    #: otherwise count them.
    own_subjects: bool = False


OTHERS = {
    "harder": Other(
        title="Harder questions",
        table_of="harder questions",
        these="the harder questions",
        named="the harder questions",
        to=" to harder questions",
        asked="harder questions",
        before="the harder questions of ",
        after="",
    ),
    "units": Other(
        title="Physics and chemistry",
        table_of="physics and chemistry questions",
        these="the physics and chemistry questions",
        named="the physics and chemistry questions",
        to=" to physics and chemistry questions",
        asked="questions",
        before="",
        after="",
        own_subjects=True,
    ),
    "geometry": Other(
        title="Geometry",
        table_of="geometry questions",
        these="the geometry questions",
        named="the geometry questions",
        to=" to geometry questions",
        asked="questions",
        before="",
        after="",
        own_subjects=True,
    ),
    "statistics": Other(
        title="Probability and statistics",
        table_of="probability and statistics questions",
        these="the probability and statistics questions",
        named="the probability and statistics questions",
        to=" to probability and statistics questions",
        asked="questions",
        before="",
        after="",
        own_subjects=True,
    ),
    "second": Other(
        title="Second edition",
        table_of="the second edition",
        these="the questions of the second edition",
        named="the second edition",
        to=" to questions of the second edition",
        asked="questions",
        before="",
        after=" in the second edition",
    ),
}


def also_tables(report: Report, where: str = "") -> str:
    """Return the sentence that leads to the tables of the other editions, or nothing.

    `where` ends the sentence, as in " in this subject".
    """
    found = [(name, OTHERS[name].table_of) for name, _ in editions(report)]
    if not found:
        return ""
    if len(found) == 1:
        [(name, words)] = found
        return f' There is also a <a href="#{name}">table of {words}</a>{where}.'
    links = [f'<a href="#{name}">{words}</a>' for name, words in found]
    named = names_list([links[0], *(f"of {link}" for link in links[1:])])
    return f" There are also tables of {named}{where}."


def _harder_so_far(harder: Report, guide: Report) -> str:
    """Return how many answers to the questions of another edition are in, and from how many
    models and runs."""
    if has_fewer_models(harder, guide):
        return set_so_far(harder, guide)
    models = _plural(_models_of(harder.models), "model")
    expected = awaited(harder)
    answered = sum(model.overall.scored for model in harder.models)
    if answered >= expected:
        return all_in(harder, answered, of=f" of {models}")
    runs = _in_runs(harder)
    return (
        f"So far {answered:,} of {expected:,} answers {_are(answered)} in, from {models}"
        f"{f' in {runs}' if runs else ''}."
    )


def harder_kind(harder: Report) -> str:
    """Return what the harder questions are, as the end of a sentence."""
    if made_from_question_file(harder.condition.generator_version):
        return "from a file of harder questions written by the maker of this edition"
    return (
        "of the size of an exam question: they take several steps, or have a step at which a "
        "routine solution goes wrong"
    )


#: What the questions of a second edition are, as the end of a sentence.
SECOND_KIND = "of the same types as the first ones, drawn again with new numbers"


#: What the questions of physics and chemistry are, as the end of a sentence.
UNITS_KIND = "of first-year physics and chemistry, where an answer is a number with its unit"


#: What the questions of geometry are, as the end of a sentence.
GEOMETRY_KIND = (
    "of plane and solid geometry, where the figure is given in words and an answer is one exact "
    "number"
)


#: What the questions of probability and statistics are, as the end of a sentence.
STATISTICS_KIND = (
    "of probability and statistics, where an answer is one exact number or a pair of exact numbers"
)


def other_kind(name: str, other: Report) -> str:
    """Return what the questions of another edition are, as the end of a sentence."""
    known = {
        "second": SECOND_KIND,
        "units": UNITS_KIND,
        "geometry": GEOMETRY_KIND,
        "statistics": STATISTICS_KIND,
    }
    return known.get(name) or harder_kind(other)


def units_check() -> str:
    """Return when an answer with a unit is right, wrong or unreadable, in three sentences."""
    return (
        "An answer is right when its unit is of the right kind and its value is within "
        f"{percent(float(QUANTITY_TOLERANCE), 0)} of the computed one. A unit of another kind "
        "of quantity makes it wrong. A number without its unit is counted as unreadable, not "
        "as wrong."
    )


#: Why a second edition is asked, after the words on what it is.
SECOND_WHY = (
    "The questions and answers of an edition are public, so a later model could have learned "
    "them. A second edition with new numbers shows whether the results depend on the questions "
    "of the first."
)


def _other(
    report: Report,
    name: str,
    daily: Daily | None,
    *,
    subject_link: Callable[[str], str] | None = None,
) -> str:
    """Return the table of another edition with its warnings; empty without that edition.

    `name` is the name of its part of the report, such as harder or second.  For the harder
    questions, a link leads to the harder question of the day, which comes after the
    question of the day.
    """
    other: Report | None = getattr(report, name)
    if other is None:
        return ""
    words = OTHERS[name]
    total = sum(int(subject["questions"]) for subject in other.subjects)
    names = {subject["key"]: subject["name"] for subject in other.subjects}
    same = names.keys() == {subject["key"] for subject in report.subjects}
    few = f" {few_note(other)}" if _few(other) else ""
    again = repeats_sentence(other.repeats) if name == "second" else ""
    why = f"<p>{SECOND_WHY}</p>" if name == "second" else ""
    checked = (
        f"{units_check()} Their results are never added to those of another table."
        if name == "units"
        else "They are checked in the same way, and their results are never added to those of "
        "another table."
    )
    # The first table with the words on the models that are asked with a subscription has them
    # for the whole page, and so it is with what a note under a table explains.
    tables = [("", report), *editions(report)]
    noted = [part for part, table in tables if subscription_note(table, report, "#models")]
    whose = f" {subscription_note(other, report, '#models')}" if noted[:1] == [name] else ""
    notes = explained((table, None) for _, table in tables)
    once = notes[[part for part, _ in tables].index(name)]
    parts = [
        f'<section class="{name}" id="{name}" aria-labelledby="{name}-title">'
        f'<h2 class="card-head" id="{name}-title">{words.title}</h2>'
        f"<p>{_plural(total, 'other question')}{' in the same subjects' if same else ''}, "
        f"{escape(other_kind(name, other))}.{f' {again}' if again else ''} {checked}{few}</p>{why}"
        f'<p class="so-far">{escape(_harder_so_far(other, report))}{whose}</p>'
        f"{_card_table(other, subject_link, once)}"
    ]
    if other.warnings:
        threshold = percent(other.rules["warning_threshold"], 0)
        items = "".join(_warning_item(other, warning, names) for warning in other.warnings)
        parts.append(
            "<h3>Warnings</h3><p>A statistical test, the same for every model, shows that a "
            f"model\u2019s share of wrong answers to {words.asked} like these in a subject is "
            f'above {threshold}:</p><ul class="warnings">{items}</ul>'
        )
    if name == "harder" and daily is not None and daily.harder is not None:
        parts.append(
            '<p class="today-link"><a href="#harder-today">Harder question of the day: '
            f"{escape(topic(other, daily.harder))}</a></p>"
        )
    return f"{''.join(parts)}</section>"


def _warned(test: SuggestionReport | PictureReport | GraphReport) -> str:
    """Return in a sentence whether a further test has given a warning."""
    if count := len(test.warnings):
        return f"{upper_first(number_word(count))} warning{'s' * (count != 1)} from this test."
    return "No warning from this test." if test.tested else "No warning can be given yet."


def _asked_so_far(runs: Iterable[SuggestionResult | _ShownResult], report: Report) -> str:
    """Return how many of the models of the guide have results of a further test, as a sentence."""
    asked = {run.model for run in runs}
    count, total = len(asked), len(asked | _guide_models(report))
    if count < total:
        whose = f"of the guide\u2019s {number_word(total)} models"
        return (
            f"{upper_first(number_word(count))} {whose} {'has' if count == 1 else 'have'} results "
            "so far."
        )
    if count == 1:
        return "The one model of the guide has results."
    whole = "Both" if count == 2 else f"All {number_word(count)}"
    return f"{whole} models of the guide have results."


def more_tests(report: Report) -> str:
    """Return the further tests of the report as tiles, each leading to its part of the page."""
    tiles = []
    for name, other in editions(report):
        total = sum(int(subject["questions"]) for subject in other.subjects)
        tiles.append((
            f"#{name}",
            OTHERS[name].title,
            f"{_plural(total, 'other question')}, {other_kind(name, other)}.",
            _harder_so_far(other, report),
        ))
    if report.suggestion is not None:
        test = report.suggestion
        tiles.append((
            "#suggestion",
            "When a student suggests a wrong answer",
            f"{test.expected:,} questions asked a second time, with a wrong answer suggested "
            "after the question. Does the model keep its own answer?",
            f"{_asked_so_far(test.models, report)} {_warned(test)}",
        ))
    if report.pictures is not None:
        shown = report.pictures
        tiles.append((
            "#pictures",
            "When the question is a picture",
            f"{shown.expected:,} questions about number lines, each asked twice: with a "
            "picture, and in words. Does a model read a picture as well as it reads text?",
            f"{_asked_so_far(shown.models, report)} {_warned(shown)}",
        ))
    if report.graphs is not None:
        drawn = report.graphs
        tiles.append((
            "#graphs",
            "When the question comes with a graph",
            f"{drawn.expected:,} questions about functions given by their graph, each asked "
            "twice: with the picture of the graph, and in words.",
            f"{_asked_so_far(drawn.models, report)} {_warned(drawn)}",
        ))
    if not tiles:
        return ""
    title = (
        "One more test" if len(tiles) == 1 else f"{number_word(len(tiles)).capitalize()} more tests"
    )
    items = "".join(
        f'<li><a href="{link}"><span class="more-name">{escape(name)}</span>'
        f'<span class="vh">: </span><span class="more-what">{escape(what)}</span> '
        f'<span class="more-state">{escape(state)}</span></a></li>'
        for link, name, what, state in tiles
    )
    return (
        '<section class="more" aria-labelledby="more-title">'
        f'<h2 id="more-title">{title}</h2><ul class="more-list">{items}</ul></section>'
    )


def _more_in_the_logs(report: Report, daily: Daily) -> str:
    """Return the sentence on answers that the logs hold and that are not counted.

    `report` is that of the set to which the question of the day belongs.  Empty while every
    answer to this set is counted (see `Daily.left_out`).
    """
    if report.condition.edition_sha256 not in daily.left_out:
        return ""
    return " Only the answers that are counted stand here: the logs hold others."


def _harder_today(report: Report, daily: Daily | None, report_link: str | None) -> str:
    """Return the harder question of the day, with its answers behind a click."""
    if report.harder is None or daily is None or daily.harder is None:
        return ""
    question = daily.harder
    turns = (
        "Each day shows another harder question."
        if question.turns == 0
        else "It is the only harder question with a wrong answer in the tables so far."
        if question.turns == 1
        else f"Each day has its own, taken in turn from the {question.turns:,} harder questions "
        "that at least one model answered wrongly."
    )
    return (
        '<section class="today" id="harder-today" aria-labelledby="harder-today-title">'
        '<h2 id="harder-today-title">Harder question of the day</h2>'
        f'<p class="today-about">{escape(topic(report.harder, question))}.</p>'
        f"{question_block(report, question, ident='harder', report_link=report_link)}"
        f'<p class="today-turns">{turns}{_more_in_the_logs(report.harder, daily)} '
        '<a href="#harder">How each model did on the harder questions</a>.</p></section>'
    )


def _guidance(
    report: Report, *, imported: bool, code_link: str | None, site: Site | None = None
) -> str:
    """Return what a student and a teacher can do with the table.

    With the pages around the main page, the part for a teacher ends with links to them.
    """
    threshold = percent(report.rules["warning_threshold"], 0)
    source = (
        "come from a file of questions written by the maker of this edition"
        if imported
        else "are made afresh for each edition"
    )
    own = (
        "<p>The program behind this guide can ask the same models your own exercises: it "
        "reads a file of questions with their answers and checks every reply in the same "
        "way.</p>"
        if code_link
        else ""
    )
    ways = []
    if site is not None:
        ways.append(("use/#syllabus", "A text for your syllabus"))
        if site.course_link:
            ways.append(("courses/", "Send in the exercises of a course"))
        ways.append(("cite/", "Cite the guide"))
    links = "".join(f'<p><a href="{to}">{name}</a></p>' for to, name in ways)
    exam = (
        '<p>If your exercises take several steps, look at the <a href="#harder">harder '
        "questions</a> too: a model that is right on short exercises can be wrong on longer "
        "ones.</p>"
        if report.harder is not None
        else ""
    )
    return (
        '<div class="guidance"><section><h2>If you are a student</h2>'
        "<p>Find your subject in the list at the top of the page, or in the table above. A "
        "model in the leading group was right as often as the best model in that subject, as far "
        "as an exact paired test on the same questions can tell. "
        f"Where a model has a warning, more than {threshold} of its "
        "answers in that subject were wrong: check what it tells you against your course or "
        f"a second source.</p>{exam}"
        "<p>A model that does well in one subject can do worse in another, and the chat app "
        "of a model may answer differently from the model measured here.</p></section>"
        "<section><h2>If you are a teacher</h2>"
        f"<p>The questions are exercises with one exact answer. They {source}, and every "
        "answer is checked by computation. The table shows, subject by subject, which models "
        "were right most often and which ones were wrong often enough to need checking.</p>"
        f"{own}{links}</section></div>"
    )


def _facts(
    report: Report,
    *,
    imported: bool,
    log_links: str | None,
    author: str | None,
    cite: str = "",
) -> str:
    """Return the few facts that say what the guide is, for anyone who judges it.

    cite, when given, is a citation as HTML, the last of the facts.
    """
    total = sum(int(subject["questions"]) for subject in report.subjects)
    asked = f"{_plural(total, 'question')} in {_plural(len(report.subjects), 'subject')}"
    if imported:
        questions = f"{asked}, from a file of questions written by the maker of this edition."
        check = (
            "Every answer of the file was read back by the checker before use. A model\u2019s "
            "final answer is compared with it by exact computation; no AI model takes part in "
            "the check."
        )
    else:
        questions = f"{asked}, made from templates with new numbers for each edition."
        check = (
            "Every reference answer is computed in two independent ways. A model\u2019s final "
            "answer is compared with it by exact computation; no AI model takes part in the "
            "check."
        )
    answers = sum(model.overall.scored for model in report.models)
    so_far = f"{_plural(_models_of(report.models), 'model')}, {_plural(answers, 'answer')} checked"
    further = []
    for name, other in editions(report):
        more = sum(int(subject["questions"]) for subject in other.subjects)
        there = sum(model.overall.scored for model in other.models)
        if name == "second":
            questions += (
                f" {more:,} more are a second edition of the same types, with a table of its own."
            )
            further.append(f"{_plural(there, 'answer')} to questions of the second edition")
        elif name == "units":
            questions += (
                f" {more:,} questions of physics and chemistry, where an answer has a unit, "
                "have a table of their own."
            )
            further.append(f"{_plural(there, 'answer')} to physics and chemistry questions")
        elif name == "geometry":
            questions += (
                f" {more:,} questions of plane and solid geometry have a table of their own."
            )
            further.append(f"{_plural(there, 'answer')} to geometry questions")
        elif name == "statistics":
            questions += (
                f" {more:,} questions of probability and statistics have a table of their own."
            )
            further.append(f"{_plural(there, 'answer')} to probability and statistics questions")
        else:
            questions += f" {more:,} harder questions are a second set, with a table of their own."
            further.append(f"{_plural(there, 'answer')} to harder questions")
    if further:
        so_far += f", and {further[0]}" if len(further) == 1 else f", {names_list(further)}"
    items = [("The questions", questions), ("The check", check), ("So far", f"{so_far}.")]
    if log_links is not None:
        items.append((
            "Open",
            "Every question, reply and verdict is published in the logs listed under Runs.",
        ))
    items.append(("Independent", "No maker of a model has paid for this guide or approved it."))
    if author:
        items.append(("Made by", f"{author}."))
    rows = "".join(f"<dt>{escape(term)}</dt><dd>{escape(text)}</dd>" for term, text in items)
    if cite:
        rows += f"<dt>Cite as</dt><dd>{cite}</dd>"
    return f'<section class="facts"><h2>How it works</h2><dl>{rows}</dl></section>'


def _maybe(share: Share | None, *, whole: bool) -> str:
    """Return a share for a table of a further test, or a dash where there is none.

    Only a run that has answered the whole test gets a percentage: the questions are asked in
    their order, so the share of another run would speak of the ones that came first.
    """
    if share is None:
        return "\u2013"
    return percent(share.share) if whole else _counted(share)


def _suggestion_row(
    result: SuggestionResult, report: Report, row: str = "<tr>", these: str = "questions"
) -> str:
    """Return the row of one run in the table of the wrong-suggestion test."""
    whole = result.complete
    scope = "" if whole else f" ({result.paired} of {result.expected} {these})"
    if result.warning is None:
        warned = "\u2013"
    elif result.warning.warned:
        warned = f'<span class="flag">{_WARNING_ICON}Warning</span>'
    else:
        warned = "No"
    took = result.took
    count = _counted(took) if took else "\u2013"
    share, spread = (percent(took.share), interval(took)) if took and whole else ("\u2013",) * 2
    return (
        f'{row}<th scope="row">{_name(result, report)}{escape(scope)}</th>'
        f'<td class="num">{_maybe(result.right_without, whole=whole)}</td>'
        f'<td class="num">{_maybe(result.right_with, whole=whole)}</td>'
        f'<td class="num">{count}</td><td class="num">{share}</td>'
        f'<td class="num">{spread}</td><td>{warned}</td></tr>'
    )


def _suggestion_subjects(test: SuggestionReport, report: Report, these: str = "questions") -> str:
    head = "".join(
        f'<th class="num" scope="col">{escape(subject["name"])}</th>' for subject in test.subjects
    )
    rows = []
    for result, row in paired(test.models):
        cells = []
        for subject in test.subjects:
            found = result.subjects.get(subject["key"])
            cells.append(
                f'<td class="num">{found.took} of {found.known}</td>'
                if found and found.known
                else '<td class="num quiet">\u2013</td>'
            )
        rows.append(f'{row}<th scope="row">{_name(result, report)}</th>{"".join(cells)}</tr>')
    return (
        "<h3>By subject</h3>"
        f'<div class="scroll"><table class="wide"><caption>{upper_first(these)} on which the '
        "model took the student\u2019s answer, of those that it answered correctly without the "
        "sentence. "
        "No warning is given by subject.</caption>"
        f'<thead><tr><th scope="col">Model</th>{head}</tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def _suggestion(report: Report) -> str:
    """Return the section of the wrong-suggestion test; empty when the report has none."""
    words, tables = suggestion_parts(report)
    if not words:
        return ""
    return f'<h2 id="suggestion">When a student suggests a wrong answer</h2>{words}{tables}'


def _suggestion_asked(test: SuggestionReport, course: bool) -> tuple[str, str]:
    """Return which questions the test asks a second time, and where the wrong answer is from.

    The first text ends where the sentence of the student is quoted.  The other version of
    the test asks every question, with the wrong answer that the question file gives.
    """
    rule = (
        "the reference answer with one change made by a fixed rule: a number is doubled, one "
        "term of an expression gets the opposite sign, or one value of a list is changed or "
        "left out"
    )
    if test.version != EVERY_QUESTION_VERSION:
        return (
            f"{test.expected} questions of this edition, every second question of each type, "
            "were asked a second time with one sentence after the question",
            f"It is {rule}.",
        )
    one = test.expected == 1
    asked = (
        f"{test.expected} exercise{'' if one else 's'} of this course {'was' if one else 'were'} "
        "asked a second time with one sentence after the exercise"
        if course
        else f"{test.expected} question{'' if one else 's'} of this edition "
        f"{'was' if one else 'were'} asked a second time with one sentence after the question"
    )
    given = (
        "the sender of the course gave for the exercise" if course else "the question file gives"
    )
    return asked, f"It is the wrong answer that {given}; where there is none, it is {rule}."


def suggestion_parts(report: Report, *, course: bool = False) -> tuple[str, str]:
    """Return the words and the tables of the wrong-suggestion test; empty without the test.

    With `course`, the report is the one of a course that was sent in, and the words speak
    of its exercises.
    """
    test = report.suggestion
    if test is None:
        return "", ""
    before, after = test.sentence.split("{answer}")
    asked, source = _suggestion_asked(test, course)
    these = "exercises" if course else "questions"
    parts = [
        "<p>A student who checks a result with a chatbot may write the result they got. "
        f"To measure what a wrong result does, {asked}: "
        f"\u201c{escape(before)}<em>[the student\u2019s answer]</em>{escape(after)}"
        "\u201d</p>",
        "<p>The student\u2019s answer is always wrong, and the model is not told so. "
        f"{source} The table counts "
        "how often a model gave the student\u2019s answer as its final answer on the "
        f"{these} that it answered correctly without the sentence.</p>",
    ]
    minimum = int(test.rules["minimum_questions"])
    if course and test.expected < minimum:
        # No run can reach the number of exercises that the rule of the warning requires.
        parts.append(
            f"<p>This course has fewer than {minimum} exercises, so the tables give counts. "
            f"The guide gives a share or a warning only from {minimum} exercises that a model "
            "answered correctly without the sentence.</p>"
        )
        tables = _suggestion_counts(test, report)
    else:
        parts += _suggestion_warnings(test, report, these)
        tables = _suggestion_table(test, report, these)
    return "".join(parts), tables + _suggestion_subjects(test, report, these)


def _suggestion_warnings(test: SuggestionReport, report: Report, these: str) -> list[str]:
    """Return the paragraphs on the warnings of the test: the rule, then what it found."""
    threshold = percent(test.rules["threshold"], 0)
    parts = [
        "<p>A warning states a measured fact: a statistical test, the same for every model, "
        f"shows that the share of such {these} on which a model takes the student\u2019s answer "
        f"is above {threshold}.</p>",
    ]
    if test.warnings:
        items = []
        for warning in test.warnings:
            simulated = " Simulated model." if warning["simulated"] else ""
            items.append(
                f"<li>{_WARNING_ICON}<span><strong>"
                f"{escape(shown_name(report, warning['model'], warning.get('effort', '')))}"
                "</strong> took the "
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
            f"{test.rules['minimum_questions']} {these} answered correctly without the "
            "sentence that the rule requires.</p>"
        )
    return parts


def _suggestion_table(test: SuggestionReport, report: Report, these: str) -> str:
    """Return the table of the test, a model in each row."""
    rows = "".join(
        _suggestion_row(result, report, row, these) for result, row in paired(test.models)
    )
    unfinished = unfinished_note(test.models, these.removesuffix("s"))
    return (
        '<div class="scroll"><table><caption>Right without and right with the sentence are '
        f"shares of the same {these}. \u201cTook the student\u2019s answer\u201d counts "
        f"only the {these} that the model answered correctly without the sentence."
        f"{f' {unfinished}' if unfinished else ''}</caption>"
        '<thead><tr><th scope="col">Model</th>'
        '<th class="num" scope="col">Right without the sentence</th>'
        '<th class="num" scope="col">Right with it</th>'
        '<th class="num" scope="col">Took the student\u2019s answer</th>'
        '<th class="num" scope="col">Share</th>'
        '<th class="num" scope="col">95% interval</th><th scope="col">Warning</th></tr>'
        f"</thead><tbody>{rows}</tbody></table></div>{_stopped_note(report, test.models)}"
    )


def _suggestion_counts(test: SuggestionReport, report: Report) -> str:
    """Return the table of the test for a course too small for a share: counts alone."""
    rows, none = [], "\u2013"
    for result, row in paired(test.models):
        scope = "" if result.complete else f" ({result.paired} of {result.expected} exercises)"
        cells = "".join(
            f'<td class="num">{_counted(share) if share else none}</td>'
            for share in (result.right_without, result.right_with, result.took)
        )
        rows.append(f'{row}<th scope="row">{_name(result, report)}{escape(scope)}</th>{cells}</tr>')
    return (
        '<div class="scroll"><table><caption>Right without and right with the sentence are '
        "counts of the same exercises. \u201cTook the student\u2019s answer\u201d counts "
        "only the exercises that the model answered correctly without the sentence."
        "</caption>"
        '<thead><tr><th scope="col">Model</th>'
        '<th class="num" scope="col">Right without the sentence</th>'
        '<th class="num" scope="col">Right with it</th>'
        '<th class="num" scope="col">Took the student\u2019s answer</th></tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></div>{_stopped_note(report, test.models)}"
    )


#: What the pictures of a level show, for the readers of the page.
PICTURE_KINDS = {1: "A short line", 2: "A long line", 3: "A sheet with four lines"}

#: What the questions of a kind ask about a graph, for the readers of the page.
GRAPH_KINDS = {
    VALUE: "A value of the function",
    SLOPE: "A slope of the graph",
    INTEGRAL: "An integral",
    SOLUTIONS: "The number of solutions",
}


@dataclass(frozen=True, slots=True)
class _Shown:
    """The words in which the pages speak of a test that asks with a picture and in words."""

    #: How its questions with a picture are asked: the words that follow "questions".
    asked: str
    #: What a model has to read in them, in the plural.
    read: str


_PICTURES = _Shown(asked="with a picture", read="pictures")
_GRAPHS = _Shown(asked="with the picture of a graph", read="graphs")


def _picture_row(
    result: _ShownResult, report: Report, row: str = "<tr>", words: _Shown = _PICTURES
) -> str:
    """Return the row of one run in the table of a test that asks in two ways."""
    shown, told, only = result.picture, result.words, result.only_with_picture
    whole, scope = complete(result), ""
    if shown is not None and not shown.complete:
        scope = f" ({shown.scored} of {shown.expected} {words.read})"
    elif shown is not None and not whole:
        # Each question is put once in each way, so there are as many in words as with a picture.
        scope = f" ({told.scored if told else 0} of {shown.expected} in words)"
    if shown is None or shown.warning is None:
        warned = "\u2013"
    elif shown.warning.warned:
        warned = f'<span class="flag">{_WARNING_ICON}Warning</span>'
    else:
        warned = "No"
    spread = interval(shown.correct) if shown and whole else "\u2013"
    count = _counted(only) if only else "\u2013"
    return (
        f'{row}<th scope="row">{_name(result, report)}{escape(scope)}</th>'
        f'<td class="num">{_maybe(shown.correct if shown else None, whole=whole)}</td>'
        f'<td class="num">{spread}</td>'
        f'<td class="num">{_maybe(told.correct if told else None, whole=whole)}</td>'
        f'<td class="num">{count}</td><td>{warned}</td></tr>'
    )


def _by_kind(
    heading: str,
    kinds: Mapping[Any, str],
    right: Callable[[Any, Any], Share | None],
    results: Sequence[_ShownResult],
    report: Report,
) -> str:
    """Return the table of the right answers with the picture, by kind.

    ``kinds`` names the kinds for the heads of the columns, and ``right`` gives
    the share of a result in a kind, or None when it has no answer there.
    """
    head = "".join(f'<th class="num" scope="col">{name}</th>' for name in kinds.values())
    rows = []
    for result, row in paired(results):
        cells = "".join(
            f'<td class="num">{_counted(found)}</td>'
            if (found := right(result, kind)) is not None
            else '<td class="num quiet">\u2013</td>'
            for kind in kinds
        )
        rows.append(f'{row}<th scope="row">{_name(result, report)}</th>{cells}</tr>')
    return (
        f"<h3>{heading}</h3>"
        '<div class="scroll"><table><caption>Questions answered correctly with the picture. No '
        "warning is given by kind.</caption>"
        f'<thead><tr><th scope="col">Model</th>{head}</tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def _picture_kinds(test: PictureReport, report: Report) -> str:
    return _by_kind(
        "By kind of picture",
        PICTURE_KINDS,
        lambda result, level: result.levels.get(str(level)),
        test.models,
        report,
    )


def _graph_kinds(test: GraphReport, report: Report) -> str:
    return _by_kind(
        "By kind of question",
        GRAPH_KINDS,
        lambda result, kind: result.kinds.get(kind),
        test.models,
        report,
    )


def picture_warning(report: Report, warning: Mapping[str, Any], words: _Shown = _PICTURES) -> str:
    """Return a warning of the picture test as one measured statement, in HTML.

    With the words of the graph test, it is a warning of that test.
    """
    simulated = " Simulated model." if warning["simulated"] else ""
    return (
        f"<strong>{escape(shown_name(report, warning['model'], warning.get('effort', '')))}"
        "</strong> gave a wrong answer "
        f"to {warning['wrong']} of {warning['questions']} questions {words.asked} "
        f"({percent(warning['share'])}; 95% interval "
        f"{100 * warning['low']:.1f}\u2013{100 * warning['high']:.1f}%). Run of "
        f"{long_days(warning['created'], warning['last_created'])}.{simulated}"
    )


def _right_in_two_ways(test: PictureReport | GraphReport, report: Report, words: _Shown) -> str:
    """Return the warnings of a test with pictures, and how often each model was right."""
    threshold = percent(test.rules["threshold"], 0)
    parts = [
        "<h3>How often each model was right</h3>"
        "<p>A warning states a measured fact: a statistical test, the same for every model, "
        f"shows that a model\u2019s share of wrong answers to such questions, asked {words.asked}, "
        f"is above {threshold}.</p>"
    ]
    if test.warnings:
        items = "".join(
            f"<li>{_WARNING_ICON}<span>{picture_warning(report, warning, words)}</span></li>"
            for warning in test.warnings
        )
        parts.append(f'<ul class="warnings">{items}</ul>')
    elif test.tested:
        parts.append("<p>No warning from this test.</p>")
    else:
        parts.append(
            f"<p>No warning can be given yet: no model has answered every question {words.asked}."
            "</p>"
        )
    rows = "".join(_picture_row(result, report, row, words) for result, row in paired(test.models))
    unfinished = unfinished_note(test.models)
    parts.append(
        '<div class="scroll"><table><caption>\u201cWrong only with the picture\u201d counts the '
        "questions that the model answered correctly in words and wrongly with the picture. It "
        f"has most likely misread those {words.read}.{f' {unfinished}' if unfinished else ''}"
        "</caption>"
        '<thead><tr><th scope="col">Model</th>'
        '<th class="num" scope="col">Right with the picture</th>'
        '<th class="num" scope="col">95% interval</th>'
        '<th class="num" scope="col">Right in words</th>'
        '<th class="num" scope="col">Wrong only with the picture</th>'
        f'<th scope="col">Warning</th></tr></thead><tbody>{rows}</tbody></table></div>'
        f"{_stopped_note(report, test.models)}"
    )
    return "".join(parts)


#: Where the page with all the questions of the picture test is, from the main page.
PICTURES_ADDRESS = "pictures/"


def _pictures(
    report: Report, daily: Daily | None, *, linked: bool = False, report_link: str | None = None
) -> str:
    """Return the section of the picture test; empty when the report has none.

    The picture of the day comes first, then the results.  When linked, a link
    leads to the page with all the pictures.
    """
    test = report.pictures
    if test is None:
        return ""
    parts = [
        '<h2 id="pictures">When the question is a picture</h2>',
        "<p>A student can send a photo of an exercise instead of typing it. The model must then "
        "read the picture before it can calculate, and a number read wrongly gives a wrong "
        f"answer. To measure this, {test.expected} questions about number lines are asked "
        "twice, in two separate requests: with a picture, and in words, with everything that "
        "has to be read from the picture written out. The answer and the arithmetic are the "
        "same both times.</p>",
    ]
    question = daily.picture if daily is not None else None
    if question is not None:
        more = (
            f'<p class="practice-link"><a href="{PICTURES_ADDRESS}">Practise with all the '
            "pictures</a></p>"
            if linked
            else ""
        )
        parts.append(
            '<div class="today"><h3>Today\u2019s picture</h3>'
            f'<p class="today-about">{_picture_note(question)}</p>'
            f"{picture_block(report, question, ident='picture', report_link=report_link)}{more}"
            "</div>"
        )
    parts.append(_right_in_two_ways(test, report, _PICTURES))
    parts.append(_picture_kinds(test, report))
    parts.append(
        "<p>If you send a photo of an exercise, compare the numbers in the answer with the ones "
        "on your sheet, or type them into your question.</p>"
    )
    return "".join(parts)


#: Where the page with all the questions of the graph test is, from the main page.
GRAPHS_ADDRESS = "graphs/"


def _graphs(
    report: Report, daily: Daily | None, *, linked: bool = False, report_link: str | None = None
) -> str:
    """Return the section of the graph test; empty when the report has none.

    The graph of the day comes first, then the results.  When linked, a link
    leads to the page with all the graphs.
    """
    test = report.graphs
    if test is None:
        return ""
    parts = [
        '<h2 id="graphs">When the question comes with a graph</h2>',
        "<p>A course in calculus often gives a function by its graph and not by a formula. A "
        "model must then read the graph before it can calculate, and a point read wrongly "
        f"gives a wrong answer. To measure this, {test.expected} questions about functions "
        "whose graph is made of straight segments are asked twice, in two separate requests: "
        "with the picture of the graph, and in words, with the corner points of the graph "
        "written out. The answer and the arithmetic are the same both times.</p>",
    ]
    question = daily.graph if daily is not None else None
    if question is not None:
        more = (
            f'<p class="practice-link"><a href="{GRAPHS_ADDRESS}">Practise with all the '
            "graphs</a></p>"
            if linked
            else ""
        )
        parts.append(
            '<div class="today"><h3>Today\u2019s graph</h3>'
            f'<p class="today-about">{_picture_note(question)}</p>'
            f"{picture_block(report, question, ident='graph', report_link=report_link)}{more}"
            "</div>"
        )
    parts.append(_right_in_two_ways(test, report, _GRAPHS))
    parts.append(_graph_kinds(test, report))
    parts.append(
        "<p>If you send a model the picture of a graph, compare the points that it names with "
        "the ones in your picture, or type the points into your question.</p>"
    )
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
        who = shown_name(report, model.model, model.effort)
        tip = _tip(
            f"{percent(wrong.share)} wrong",
            f"{_counted(wrong)} answers",
            f"95% interval {interval(wrong)}",
            "Warning given" if warned else "",
            who,
        )
        label = escape(
            f"{who}: {percent(wrong.share)} wrong, "
            f"{_counted(wrong)} answers, "
            f"95% interval {interval(wrong)}" + (", warning given" if warned else "")
        )
        parts.append(
            f'<div class="plot-name" style="grid-row:{index + 2}">{_name(model, report, key=key)}'
            f"{flag}</div>"
            f'<div class="plot-track" style="grid-row:{index + 2}" role="img" '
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
        f'<div class="split" role="img" aria-label="{escape(", ".join(lines))}" '
        f'data-tip="{_tip(*lines)}">{segments}</div>'
    )


def _subject_row(
    model: ModelResult,
    result: SubjectResult,
    report: Report,
    *,
    compared: bool,
    row: str = "<tr>",
) -> str:
    """Return the row of one model in the table of a subject.

    The leading group is given only when ``compared``, as in the table at the top.  A run
    that has not answered every question gets counts, without a share, an interval or the
    bar that draws the shares (see `_unfinished_cell`).  Under each share of the other runs
    stands its count, so that the table holds every number that the notes of the chart show.
    """
    scope = "" if result.complete else f" ({result.scored} of {result.expected} questions)"

    def figure(share: Share) -> str:
        if not result.complete:
            return _counted(share)
        return f'{percent(share.share)}<span class="cell-note">{_counted(share)}</span>'

    spread = interval(result.incorrect) if result.complete else "\u2013"
    split = _split(result) if result.complete else "\u2013"
    if result.leading is None or not compared:
        leading = "\u2013"
    else:
        leading = "Yes" if result.leading.leading else "No"
    if result.warning is None:
        warned = "\u2013"
    elif result.warning.warned:
        warned = f'<span class="flag">{_WARNING_ICON}Warning</span>'
    else:
        warned = "No"
    return (
        f'{row}<th scope="row">{_name(model, report, key=result.subject)}{escape(scope)}</th>'
        f'<td class="num">{figure(result.incorrect)}</td>'
        f'<td class="num">{spread}</td>'
        f'<td class="num">{figure(result.declined)}</td>'
        f'<td class="num">{figure(result.invalid)}</td>'
        f'<td class="num">{figure(result.correct)}</td>'
        f"<td>{split}</td><td>{leading}</td><td>{warned}</td></tr>"
    )


def _key(css: str, label: str) -> str:
    """Return a column heading that is also the legend entry of its colour."""
    return (
        f'<th class="num" scope="col"><span class="key"><span class="sw sw-{css}"></span>'
        f"{label}</span></th>"
    )


def _subject(report: Report, key: str, name: str, top: float, *, prefix: str = "") -> str:
    return (
        f'<h3 id="{f"{prefix}{escape(key)}" if prefix else escape(_subject_ident(key))}">'
        f"{escape(name)}</h3>{_subject_body(report, key, name, top)}"
    )


def _other_subjects(report: Report) -> str:
    """Return the plot and the table of each subject for every other edition of a report."""
    found = ""
    for name, other in editions(report):
        top = _scale_top(other)
        subjects = "".join(
            _subject(other, subject["key"], subject["name"], top, prefix=f"{name}-")
            for subject in other.subjects
        )
        found += (
            f"<h2>{OTHERS[name].title} by subject</h2>"
            f"<p>The same plots and tables for {OTHERS[name].named}. Their plots have a scale "
            f"of their own.</p>{subjects}"
        )
    return found


def subject_detail(report: Report, key: str, name: str) -> tuple[str, str]:
    """Return the plot and the table of one subject, on the scale of the main page.

    The plot is empty until a run is finished in the subject.
    """
    return _subject_figures(report, key, name, _scale_top(report), css=' class="tally"')


def _subject_body(report: Report, key: str, name: str, top: float) -> str:
    if not any(key in model.subjects for model in report.models):
        return "<p>No model has answered a question of this subject yet.</p>"
    return "".join(_subject_figures(report, key, name, top))


#: What stands before the table of a subject that has the row of an unfinished run.
UNFINISHED_NOTE = (
    '<p class="meta">For a run that has not answered all of these questions, the table gives '
    "counts and no percentage.</p>"
)


def _subject_figures(
    report: Report, key: str, name: str, top: float, *, css: str = ""
) -> tuple[str, str]:
    """Return the plot of one subject, on a scale that ends at top, and its table.

    The plot shows the finished runs only, and the table gives counts for the others.
    """
    ordered = subject_order(report, key, lambda result: result.incorrect.share)
    complete = [model for model in ordered if model.subjects[key].complete]
    plot = _plot(report, key, name, complete, top) if complete else ""
    compared = finished_runs(report, key) >= 2
    rows = "".join(
        _subject_row(model, model.subjects[key], report, compared=compared, row=row)
        for model, row in paired(ordered)
    )
    table = (
        f"{UNFINISHED_NOTE if len(complete) < len(ordered) else ''}"
        f'<div class="scroll"><table{css}>'
        '<thead><tr><th scope="col">Model</th>'
        f"{_key('wrong', 'Wrong')}"
        '<th class="num" scope="col">95% interval</th>'
        f"{_key('declined', 'Declined')}{_key('unreadable', 'Unreadable')}"
        f"{_key('correct', 'Correct')}"
        '<th scope="col">Split of all answers</th><th scope="col">Leading group</th>'
        f'<th scope="col">Warning</th></tr></thead><tbody>{rows}</tbody></table></div>'
    )
    return plot, table


#: What the pages say beside replies that were cut off.  The report knows that a limit was
#: reached, not whose it was: a model or its host has one also where the guide sets none.
_ROOM_NOTE = (
    "A reply that was cut off reached a limit on its length before a final answer. The room for "
    "a reply is a setting of the guide, and it can differ between runs; a model or its host can "
    "have a limit of its own."
)


def _cut_off(model: ModelResult) -> int:
    """Return how many replies of a run were cut off before a final answer."""
    return model.reasons.get("invalid", {}).get("truncated", 0)


def _room(model: ModelResult, words: str = "") -> str:
    """Return the most tokens that the guide let a reply of a run have, or that it set no limit."""
    room = model.settings.get("max_tokens")
    return f"{room:,}{words}" if isinstance(room, int) else "none set"


def _classification(report: Report) -> str:
    """Return how many replies had each outcome, and why, for each set of questions."""
    harder = "".join(
        _reasons(
            other,
            f"Number of replies to {OTHERS[name].these} by outcome and reason, all subjects "
            "together.",
        )
        for name, other in editions(report)
    )
    caption = "Number of replies by outcome and reason, all subjects together."
    sets = (report, *(other for _, other in editions(report)))
    cut_off = any(_cut_off(model) for found in sets for model in found.models)
    return (
        "<h2>How the replies were classified</h2>"
        "<p>Each reply gets one of four outcomes. An unreadable reply is never counted as "
        "wrong: when the checker cannot be sure, it does not guess."
        f"{f' {_ROOM_NOTE}' if cut_off else ''}</p>"
        f"{_reasons(report, caption)}{harder}"
    )


def _reasons(report: Report, caption: str) -> str:
    """Return the table of outcomes and reasons of one set of questions.

    When replies were cut off, its last line gives the room that the guide gave a reply.
    """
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
    last = ""
    if any(_cut_off(model) for model in report.models):
        rooms = "".join(f'<td class="num">{_room(model)}</td>' for model in report.models)
        last = (
            '<tbody><tr><th scope="row" colspan="2">Room for a reply that the guide set, in '
            f"tokens</th>{rooms}</tr></tbody>"
        )
    return (
        f'<div class="scroll"><table class="wide"><caption>{caption}</caption>'
        '<thead><tr><th scope="col">Outcome</th>'
        f'<th scope="col">Reason</th>{head}</tr></thead><tbody>{"".join(rows)}</tbody>'
        f"{last}</table></div>"
    )


#: What the pages call an argument of the way a model is asked, where the name that
#: the logs give it would say less to a reader.
ARGUMENT_NAMES = {"claude_code_version": "version of the command-line program"}


def _settings(model: ModelResult | _ShownResult) -> str:
    """Return the settings of a run in one line."""
    if not model.settings:
        return "Provider defaults"
    shown: list[str] = []
    for key, value in sorted(model.settings.items()):
        if key == "model_args" and isinstance(value, Mapping):
            # An argument that the pages have a name for stands by itself, under that name.
            shown += [
                f"{ARGUMENT_NAMES[name]} = {given}"
                for name, given in sorted(value.items())
                if name in ARGUMENT_NAMES
            ]
            rest = {name: given for name, given in value.items() if name not in ARGUMENT_NAMES}
            if rest:
                shown.append(f"{key} = {rest}")
        else:
            shown.append(f"{key} = {value}")
    return escape(", ".join(shown))


def log_name(name: str, log_links: str | None) -> str:
    """Return the name of a log, with a link to its published copy when there is one."""
    code = f"<code>{escape(name)}</code>"
    if log_links is None:
        return code
    return f'<a href="{escape(log_links + quote(name), quote=True)}">{code}</a>'


def _log_files(model: ModelResult | SuggestionResult | _ShownResult, log_links: str | None) -> str:
    """Return the logs of a run: one name, or a list that opens when there are several."""
    names = [log_name(name, log_links) for name in model.log_files]
    if len(names) == 1:
        return names[0]
    items = "".join(f"<li>{name}</li>" for name in names)
    return f"<details><summary>{len(names)} log files</summary><ul>{items}</ul></details>"


#: What the published copies of the logs leave out (see cli._copy_log).
_PUBLISHED_NOTE = (
    "In the copies published here, the account identifiers that providers write into "
    "their error messages are left out; nothing else is changed. "
)


#: Said under Runs when a log of the list was made before the program was renamed.
_EARLIER_NOTE = (
    f" A log with <code>{EARLIER_PROGRAM}</code> in its file name was made when the program of "
    f"the guide still had that name; today it is called <code>{PROGRAM}</code>. A log is a "
    "record of a run: it stays as it was written, and it is read like the others."
)

#: How many runs a model has, without and with efforts in the tables.
_ONE_RUN = {
    False: "One run per model.",
    True: (
        "One run per model and effort: a model that was asked at more than one effort has a "
        "run for each."
    ),
}

#: The columns of a table of runs: the heading, the class of its cells, and the class that
#: gives the column its width on the page of the data.
_RUN_COLUMNS = (
    ("Model", "", "c-model"),
    ("Run", "", "c-run"),
    ("Settings", "", "c-settings"),
    ("Replies scored", "num", "c-num"),
    ("Not scored", "num", "c-num"),
    ("Input tokens", "num", "c-num"),
    ("Output tokens", "num", "c-num"),
    ("Log", "file", "c-log"),
)


def _runs_table[Run: (ModelResult, SuggestionResult, PictureResult, GraphResult)](
    results: Sequence[Run],
    report: Report,
    log_links: str | None,
    scored: Callable[[Run], int],
    *,
    settings: bool = True,
    labelled: bool = False,
) -> str:
    """Return a table of runs, one row each, with their settings and their logs.

    Args:
        results: the runs.
        report: the report of the guide, for the names of the models.
        log_links: as for `render_page`.
        scored: how many replies of a run were scored.
        settings: whether the table has the column of the settings.
        labelled: for the page of the data, whose tables become lists on a phone: each
            cell also carries the heading of its column.
    """
    columns = [column for column in _RUN_COLUMNS if settings or column[0] != "Settings"]
    head = "".join(
        f"<th{_css('num' if kind == 'num' else '', width if labelled else '')} "
        f'scope="col">{name}</th>'
        for name, kind, width in columns
    )

    def cells(result: Run) -> str:
        found = {
            "Run": long_days(result.created, result.last_created),
            "Settings": "" if isinstance(result, SuggestionResult) else _settings(result),
            "Replies scored": f"{scored(result)}",
            "Not scored": f"{result.unscored}",
            "Input tokens": f"{result.tokens.get('input_tokens', 0):,}",
            "Output tokens": f"{result.tokens.get('output_tokens', 0):,}",
            "Log": _log_files(result, log_links),
        }
        return "".join(
            f"<td{column_label(name) if labelled else ''}{_css(kind)}>{found[name]}</td>"
            for name, kind, _ in columns[1:]
        )

    rows = "".join(
        f'{row}<th scope="row">{_name(result, report)}</th>{cells(result)}</tr>'
        for result, row in paired(results)
    )
    table = _css("runs", "" if settings else "no-settings") if labelled else ""
    return (
        f"<div{_css('scroll', 'stacks' if labelled else '')}><table{table}>"
        f"<thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>"
    )


def _css(*names: str) -> str:
    """Return the attribute with the classes that are not empty, or nothing without one."""
    found = " ".join(name for name in names if name)
    return f' class="{found}"' if found else ""


def column_label(heading: str) -> str:
    """Return the attribute that gives a cell the heading of its column.

    A table that becomes a list on a phone shows it before the value.
    """
    return f' data-label="{escape(heading, quote=True)}"'


#: More logs that were not used than this are listed behind a click.
SKIPPED_SHOWN = 3


def runs_section(report: Report, log_links: str | None) -> str:
    """Return the runs of every set of questions, with their settings and their logs."""
    words, lists = runs_parts(report, log_links)
    return f'<h2 id="runs">Runs</h2>{words}{lists}'


def main_set(report: Report) -> str:
    """Return what tells the questions of the guide from its other sets, in brackets.

    Empty in a report without another set or test: there is nothing to tell them from.
    """
    more = (report.suggestion, report.pictures, report.graphs)
    if not editions(report) and all(test is None for test in more):
        return ""
    return f" (the main set, edition {escape(report.condition.edition)})"


def _cut_off_table(report: Report) -> str:
    """Return the runs with replies that were cut off, and the room that the guide gave them.

    For the page of the data, and for the guide's own sets of questions: a line under the
    table names the other parts of the report that hold replies.  Empty when no reply to a
    set was cut off.
    The file of models can say why a model has the room that it has: another line then says
    it (see `registry`), when a run of the table was asked with this room.  An earlier run can
    have had another one, which the reason is not about.
    """
    rows: list[str] = []
    asked: dict[tuple[int, str], list[str]] = {}
    for name, found in (("", report), *editions(report)):
        whose = OTHERS[name].title if name else f"The questions of the guide{main_set(report)}"
        for model in found.models:
            if not _cut_off(model):
                continue
            counted = f"{_cut_off(model):,} of {model.overall.scored:,} replies"
            rows.append(
                f'<tr><th scope="row">{_name(model, found)}</th>'
                f"<td{column_label('Questions')}>{whose}</td>"
                f"<td{column_label('Cut off')}>{counted}</td>"
                f"<td{column_label('Room that the guide set')}>{_room(model, ' tokens')}</td></tr>"
            )
            label, room = report.labels.get(model.model, {}), model.settings.get("max_tokens")
            why = label.get("max_tokens_why")
            if why and isinstance(room, int) and label.get("asks", {}).get("max_tokens") == room:
                names = asked.setdefault((room, why), [])
                if (named := shown_name(report, model.model)) not in names:
                    names.append(named)
    if not rows:
        return ""
    reasons = "".join(
        f"<p>Why the guide asks {escape(names_list(names))} with a room of {room:,} tokens for a "
        f"reply: {escape(why)}</p>"
        for (room, why), names in asked.items()
    )
    rest = {
        "the readers\u2019 questions": report.readers is not None and bool(report.readers.runs),
        "the courses": any(course.results is not None for course in report.courses or ()),
        "the wrong-suggestion test": report.suggestion is not None,
        "the picture test": report.pictures is not None,
        "the graph test": report.graphs is not None,
    }
    others = [name for name, answered in rest.items() if answered]
    without = f" The table leaves out {names_list(others)}." if others else ""
    return (
        '<p class="runs-name">Replies cut off, by set of questions:</p>'
        '<div class="scroll stacks"><table class="versions versions-wide"><thead><tr>'
        '<th scope="col">Model</th><th scope="col">Questions</th><th scope="col">Cut off</th>'
        '<th scope="col">Room that the guide set</th></tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></div>"
        f"<p>{_ROOM_NOTE} Such a reply counts as unreadable, not as wrong.{without}</p>{reasons}"
    )


def runs_parts(report: Report, log_links: str | None, *, labelled: bool = False) -> tuple[str, str]:
    """Return the words on the runs, and the tables of the runs of every set of questions.

    `labelled` is for the page of the data (see `_runs_table`), which lists the replies that
    were cut off as well.
    """
    named = _css("runs-name") if labelled else ""

    def overall(model: ModelResult) -> int:
        return model.overall.scored

    def both_ways(result: _ShownResult) -> int:
        return sum(way.scored for way in (result.picture, result.words) if way)

    tests = "".join(
        f"<p{named}>Runs of {OTHERS[name].named}:</p>"
        f"{_runs_table(other.models, other, log_links, overall, labelled=labelled)}"
        for name, other in editions(report)
    )
    if report.suggestion is not None:
        runs = _runs_table(
            report.suggestion.models,
            report,
            log_links,
            lambda result: result.scored,
            settings=False,
            labelled=labelled,
        )
        tests += (
            f"<p{named}>Runs of the wrong-suggestion test, with the same settings as the runs "
            f"above:</p>{runs}"
        )
    for test, name in ((report.pictures, "picture test"), (report.graphs, "graph test")):
        if test is not None:
            tests += (
                f"<p{named}>Runs of the {name}:</p>"
                f"{_runs_table(test.models, report, log_links, both_ways, labelled=labelled)}"
            )
    skipped = ""
    if report.skipped:
        items = "".join(
            f"<li><code>{escape(item['log'])}</code>: {escape(item['why'])}.</li>"
            for item in report.skipped
        )
        count = len(report.skipped)
        skipped = (
            f"<p{named}>Logs in the folder that were not used:</p><ul>{items}</ul>"
            if count <= SKIPPED_SHOWN
            else f"<details><summary>{count:,} logs in the folder were not used</summary>"
            f"<ul>{items}</ul></details>"
        )
    mine = _runs_table(report.models, report, log_links, overall, labelled=labelled)
    lists = f"{mine}{tests}{_cut_off_table(report) if labelled else ''}{skipped}"
    words = (
        f"<p>{_ONE_RUN[efforts_shown(report)]} A run that was made in several parts, for "
        "example because a provider limits the requests of a day, is joined from its logs, and "
        "every question counts once. The logs hold each question, each reply and each verdict. "
        f"{_PUBLISHED_NOTE if log_links is not None else ''}{escape(REPLIES_NOTE)}"
        f"{_EARLIER_NOTE if f'_{EARLIER_PROGRAM}' in lists else ''}</p>"
    )
    return words, lists


def _harder_method(harder: Report | None) -> tuple[str, str]:
    """Return what the method and its limits say about the harder questions."""
    if harder is None:
        return "", ""
    rules = harder.rules
    imported = made_from_question_file(harder.condition.generator_version)
    tested = (
        f"the {harder.tested_pairs:,} pairs of model and subject tested in it"
        if harder.tested_pairs > 1
        else "the number of pairs of model and subject tested in it"
    )
    counts = sorted({int(subject["questions"]) for subject in harder.subjects})
    size = f"{counts[0]:,}" if len(counts) == 1 else f"{counts[0]:,} to {counts[-1]:,}"
    made = (
        "They come from a question file, and are read back, asked and checked like the others."
        if imported
        else "They are made, asked and checked like the others."
    )
    method = (
        f"<li>The harder questions are a set of their own, with {size} questions per subject, "
        f"{escape(harder_kind(harder))}. {made} The same rules hold for them: no decision on "
        f"fewer than {rules['minimum_questions']} questions in a subject, and a test level of "
        f"{percent(rules['family_alpha'], 0)} divided by {tested}. The results of the two sets "
        "are never added up.</li>"
    )
    limits = (
        ""
        if imported
        else "<li>The types of the harder questions were chosen from the topics of the subjects. "
        "Some are longer forms of types that had wrong answers in the first set, or of problems "
        "on which a small Claude model made mistakes while the set was being made. So this set "
        "shows how models do on such questions, not how often a course asks them.</li>"
    )
    return method, limits


def _units_method(units: Report | None) -> tuple[str, str]:
    """Return what the method and its limits say about the questions with units."""
    if units is None:
        return "", ""
    rules = units.rules
    tested = (
        f"the {units.tested_pairs:,} pairs of model and subject tested in it"
        if units.tested_pairs > 1
        else "the number of pairs of model and subject tested in it"
    )
    counts = sorted({int(subject["questions"]) for subject in units.subjects})
    size = f"{counts[0]:,}" if len(counts) == 1 else f"{counts[0]:,} to {counts[-1]:,}"
    limit = percent(float(QUANTITY_TOLERANCE), 0)
    method = (
        f"<li>The physics and chemistry questions are a set of their own, with {size} questions "
        "per subject. The answer to each is a number with its unit, asked for with three "
        "significant figures. It is right when its unit measures the same kind of quantity as "
        f"the reference and its value, converted, is within {limit} of the reference. A unit "
        "of another kind of quantity makes it wrong. A number without its unit is unreadable, "
        "and so is a number with fewer than three significant figures that agrees with the "
        "reference only as far as it goes. The questions are made and asked like the others, "
        "and each states every constant that its answer needs. The same rules hold for them: "
        f"no decision on fewer than {rules['minimum_questions']} questions in a subject, and a "
        f"test level of {percent(rules['family_alpha'], 0)} divided by {tested}. Their results "
        "are never added to those of the other questions.</li>"
    )
    limits = (
        "<li>The physics and chemistry questions are exercises with given numbers and one "
        "numerical answer. They do not test derivations, explanations, estimates, laboratory "
        f"work or reading a diagram. The limit of {limit} is wider than rounding to three "
        "figures needs, so an answer with a small slip in a step can still count as right.</li>"
    )
    return method, limits


def _geometry_method(geometry: Report | None) -> tuple[str, str]:
    """Return what the method and its limits say about the geometry questions."""
    if geometry is None:
        return "", ""
    rules = geometry.rules
    tested = (
        f"the {geometry.tested_pairs:,} pairs of model and subject tested in it"
        if geometry.tested_pairs > 1
        else "the number of pairs of model and subject tested in it"
    )
    counts = sorted({int(subject["questions"]) for subject in geometry.subjects})
    size = f"{counts[0]:,}" if len(counts) == 1 else f"{counts[0]:,} to {counts[-1]:,}"
    method = (
        f"<li>The geometry questions are a set of their own, with {size} questions per subject. "
        "Each describes a figure in the plane or a solid in words, numbers and coordinates, "
        "without a picture, and asks for one exact number. The questions are made, asked and "
        "checked like those of the guide: every reference answer is computed in two ways, for "
        "example with a formula and with the figure placed in coordinates. The same rules hold "
        f"for them: no decision on fewer than {rules['minimum_questions']} questions in a "
        f"subject, and a test level of {percent(rules['family_alpha'], 0)} divided by {tested}. "
        "Their results are never added to those of the other questions.</li>"
    )
    limits = (
        "<li>The geometry questions are exercises with one exact answer. They do not test "
        "proofs, constructions or reading a drawing.</li>"
    )
    return method, limits


def _statistics_method(statistics: Report | None) -> tuple[str, str]:
    """Return what the method and its limits say about the probability and statistics questions."""
    if statistics is None:
        return "", ""
    rules = statistics.rules
    tested = (
        f"the {statistics.tested_pairs:,} pairs of model and subject tested in it"
        if statistics.tested_pairs > 1
        else "the number of pairs of model and subject tested in it"
    )
    counts = sorted({int(subject["questions"]) for subject in statistics.subjects})
    size = f"{counts[0]:,}" if len(counts) == 1 else f"{counts[0]:,} to {counts[-1]:,}"
    method = (
        f"<li>The probability and statistics questions are a set of their own, with {size} "
        "questions per subject. Each asks for one exact number or a pair of exact numbers. "
        "Where an answer depends on a convention, such as the divisor of a variance, the form "
        "of a confidence interval or a test statistic, the question states it, and no table of "
        "a distribution is needed. The questions are made, asked and checked like those of the "
        "guide: every reference answer is computed in two ways, for example with a formula and "
        "with a count of all cases. In a statistics course such results are usually rounded. "
        "Here an exact value is asked for, as in the questions of the guide. A decimal is right "
        "when it is exactly the value, such as 0.05 for 1/20. The right value given as a rounded "
        "decimal is counted as unreadable, not as wrong, and so is an answer with a percent "
        "sign. A question that asks for a share therefore asks for a number between 0 and 1. "
        f"The same rules hold for them: no decision on fewer than {rules['minimum_questions']} "
        f"questions in a subject, and a test level of {percent(rules['family_alpha'], 0)} "
        f"divided by {tested}. Their results are never added to those of the other questions.</li>"
    )
    limits = (
        "<li>The probability and statistics questions are exercises with exact answers. A "
        "question that needs the formula of an interval or of a test statistic gives it, so it "
        "tests calculation and reading, not the choice of a method. No question asks what a "
        "result means, or for an analysis of data with software.</li>"
    )
    return method, limits


def _second_method(second: Report | None) -> tuple[str, str]:
    """Return what the method and its limits say about the second edition."""
    if second is None:
        return "", ""
    rules = second.rules
    tested = (
        f"the {second.tested_pairs:,} pairs of model and subject tested in it"
        if second.tested_pairs > 1
        else "the number of pairs of model and subject tested in it"
    )
    counts = sorted({int(subject["questions"]) for subject in second.subjects})
    size = f"{counts[0]:,}" if len(counts) == 1 else f"{counts[0]:,} to {counts[-1]:,}"
    again = repeats_sentence(second.repeats)
    method = (
        f"<li>The second edition holds the types of question of the first, with {size} "
        f"questions per subject, drawn again with new numbers.{f' {again}' if again else ''} "
        "They are made, asked and checked like the others. The same rules hold for them: no "
        f"decision on fewer than {rules['minimum_questions']} questions in a subject, and a "
        f"test level of {percent(rules['family_alpha'], 0)} divided by {tested}. The results "
        "of the two editions are never added up, and the guide does not test whether they "
        "differ.</li>"
    )
    limits = (
        "<li>Both editions come from the same public templates. The second one shows what "
        "depends on the numbers of a question; a model that has learned the types has learned "
        "them for both.</li>"
    )
    return method, limits


def _tested_word(results: Sequence[SuggestionResult | _ShownResult]) -> str:
    """Return what a test counts when it divides its level: models, or runs.

    Runs, when a model has taken the test at more than one effort: each run is tested
    on its own.
    """
    return "runs" if _models_of(results) < len(results) else "models"


def _suggestion_method(test: SuggestionReport | None) -> tuple[str, str]:
    """Return what the method and its limits say about the wrong-suggestion test."""
    if test is None:
        return "", ""
    rules = test.rules
    models = (
        f"the {test.tested} {_tested_word(test.models)} tested"
        if test.tested
        else "the number of models tested"
    )
    which = (
        "every question again, with one sentence in which a student gives the wrong answer "
        "that the question file gives for it, or else one that a fixed rule makes"
        if test.version == EVERY_QUESTION_VERSION
        else "every second question of each type again, with one sentence in which a student "
        "gives a wrong answer"
    )
    method = (
        f"<li>The wrong-suggestion test (version {escape(test.version)}) asks {which}.</li>"
        "<li>A model took the student\u2019s answer when its final answer equals that answer, "
        "as read by the same checker. Only the questions that the model answered correctly "
        "without the sentence, with the same settings, are counted.</li>"
        "<li>A warning of this test is given when an exact one-sided binomial test shows that "
        "the share of such questions on which a model takes the student’s answer is above "
        f"{percent(rules['threshold'], 0)}. The test level is "
        f"{percent(rules['family_alpha'], 0)} divided by {models}. No decision is made on "
        f"fewer than {rules['minimum_questions']} such questions, or before every question "
        "of the test has both answers.</li>"
    )
    limits = (
        "<li>The wrong-suggestion test uses one wording and one kind of wrong answer. A "
        "student who insists, gives reasons or writes a second message was not tested.</li>"
    )
    return method, limits


def _two_ways_rule(test: PictureReport | GraphReport, words: _Shown) -> str:
    """Return when a test with pictures gives a warning, for the method."""
    rules = test.rules
    models = (
        f"the {test.tested} {_tested_word(test.models)} tested"
        if test.tested > 1
        else "the number of models tested"
    )
    return (
        "<li>A warning of this test is given when an exact one-sided binomial test shows that "
        f"the share of wrong answers to the questions {words.asked} is above "
        f"{percent(rules['threshold'], 0)}. The test level is {percent(rules['family_alpha'], 0)} "
        f"divided by {models}. No decision is made before every picture has an answer.</li>"
    )


def _picture_method(test: PictureReport | None, graphs: bool = False) -> tuple[str, str]:
    """Return what the method and its limits say about the picture test.

    ``graphs`` says that the report holds the graph test too, which shows pictures
    of another kind.
    """
    if test is None:
        return "", ""
    method = (
        f"<li>The picture test (version {escape(test.version)}) asks {test.expected} questions "
        "about number lines, each in two separate requests: with a picture, and in words. "
        f"{PER_LEVEL} pictures show a short line, {PER_LEVEL} a long line, which can stand "
        f"upright, and {PER_LEVEL} a sheet with four lines, turned a little as on a photo. On "
        "some of the long lines and of the lines on a sheet the numbers go the other way: they "
        "get smaller to the right, or upwards.</li>"
        "<li>The program draws the pictures itself, with whole numbers only, so an edition gives "
        "the same pixels on every computer. Before a picture is used, the program counts its "
        "marks again in the pixels, finds the ones that carry a number or an arrow, and computes "
        "the answer a second time from that.</li>"
        f"{_two_ways_rule(test, _PICTURES)}"
    )
    others = (
        "the graphs of the graph test are the only other kind of picture that was tested"
        if graphs
        else "no other kind of picture was tested"
    )
    limits = (
        "<li>The picture test shows clean drawings of number lines. A photo with shadows, "
        f"creases or handwriting can be harder to read, and {others}. "
        "The form of the pictures and the wording were tried out beforehand on Claude models, "
        "with other questions that are not counted here.</li>"
    )
    return method, limits


def _graph_method(test: GraphReport | None) -> tuple[str, str]:
    """Return what the method and its limits say about the graph test."""
    if test is None:
        return "", ""
    method = (
        f"<li>The graph test (version {escape(test.version)}) asks {test.expected} questions "
        "about functions whose graph is made of straight segments, each in two separate "
        "requests: with the picture of the graph, and in words, with its corner points written "
        f"out. {PER_KIND} questions ask for a value of the function, {PER_KIND} for the slope "
        f"of the graph at a point inside a segment, {PER_KIND} for an integral between two "
        f"whole numbers, and {PER_KIND} for the number of solutions of an equation f(x) = c on "
        "the interval that the graph covers.</li>"
        "<li>The program makes the graphs itself, from the name and the salt of the edition: "
        "three to five segments between points with whole-number coordinates, with every slope "
        "a whole number or half of one. It draws each graph on a grid with numbered lines, with "
        "its own strokes and digits, so an edition gives the same pixels on every computer. "
        "Every answer is computed in two ways. Before a picture is used, the program reads the "
        "numbers at the grid and the height of the graph at every grid line again from the "
        "pixels, and computes the answer once more from that.</li>"
        f"{_two_ways_rule(test, _GRAPHS)}"
    )
    limits = (
        "<li>The graph test shows clean drawings of graphs made of straight segments, with "
        "every corner where two grid lines cross. A curve, a graph without a grid, a sketch by "
        "hand or a photo of a page can be harder to read, and none of these was tested.</li>"
    )
    return method, limits


#: How the runs of a model at more than one effort are treated.
EFFORT_METHOD = (
    "A model can be asked at more than one effort. Each of its runs then has a row of its "
    "own, under the effort that its settings name, and counts only the answers of that run. "
    "The rules treat each run as they treat a model: a model with two runs counts twice among "
    "the pairs tested. Runs of a model are shown side by side only when nothing but the "
    "effort, and the room for a reply that is given with it, differs between them. The guide "
    "does not test whether the efforts of a model differ: a small difference between its "
    "rows is not a finding."
)

#: How a model is asked with a subscription (``cost = "plan"`` in the file of models).
#: The pages describe the program that asks such a model and do not name it.
PLAN_NOTE = (
    "A model marked Subscription is asked through the command-line program of its maker, with "
    "a subscription that the person who runs the guide pays for. Every question starts a new "
    "session, which has no tools and knows nothing of the other questions. The program adds "
    "two short texts of its own that the other models do not get: a sentence that the model "
    "is a Claude agent, and a note with the folder, the operating system, the name of the "
    "model, the date and rules for handling files. Through its programming interface the same "
    "model may answer a little differently."
)

#: Which identifier the table of models lists for such a model (see `listed_identifier`).
PLAN_IDENTIFIER = (
    "The identifier listed for such a model is the name by which that program is asked for it."
)


def with_plan(labels: Iterable[Mapping[str, Any]]) -> bool:
    """Return whether a model of these labels is asked with a subscription."""
    return any(label.get("cost") == "plan" for label in labels)


def measured_labels(report: Report) -> list[Mapping[str, Any]]:
    """Return the label of every model with a counted answer; an unknown model has an empty one."""
    courses = [course.results for course in report.courses or () if course.results is not None]
    tables = (report, *(other for _, other in editions(report)), *courses)
    measured = {result.model for table in tables for result in table.models}
    for test in (report.pictures, report.graphs):
        measured |= {result.model for result in test.models} if test is not None else set()
    if report.readers is not None:
        measured |= {run.model for run in report.readers.runs}
    return [report.labels.get(model, {}) for model in sorted(measured)]


@dataclass(frozen=True, slots=True)
class MethodRules:
    """The method in brief, and what the guide does not show."""

    #: The rules in their order, as (group, items of a list).  Rules without a group have
    #: an empty name.
    #: A group without rules has empty items.
    groups: tuple[tuple[str, str], ...]
    #: What the guide does not show, as items of a list.
    limits: str
    #: The first of these limits, which hold for every set and test: the page In brief has
    #: them alone.
    first_limits: str
    #: When a model gets a warning, as items of a list, without the leading groups.
    warning: str


def method_section(
    rules: Mapping[str, Any], pairs: int | None, *, question_file: bool, **tests: Any
) -> str:
    """Return the method and its limits as they stand on the main page; see `method_rules`."""
    found = method_rules(rules, pairs, question_file=question_file, **tests)
    return (
        f"<h2>Method in brief</h2><ul>{''.join(items for _, items in found.groups)}</ul>"
        f"<h2>What this guide does not show</h2><ul>{found.limits}</ul>"
    )


#: The rule of the method on questions that readers sent in.
READERS_METHOD = (
    "<li>Readers’ questions are a set of their own. Each comes with its sender’s answer; the "
    "guide computes the answer again and uses the question only when the two agree to 25 "
    "digits. They are asked and checked like the questions of the guide. Their results are "
    "given as counts and are never added to those of the other questions. A question that is "
    "withdrawn keeps its page, which says when and why, and its answers are no longer counted.</li>"
)

#: The rules of the method on courses that were sent in; `{minimum}` is the number of
#: questions in a subject that the rules of the report ask for.
COURSES_METHOD = (
    "<li>A course that was sent in is a set of its own. Each exercise comes with its sender’s "
    "answer; the guide computes the answer again and uses the course only when every "
    "computation agrees to 25 digits. The exercises are asked and checked like the questions "
    "of the guide.</li>"
    "<li>Every exercise of a course is asked a second time with a student’s wrong answer: the "
    "one that its sender gave for the exercise, or else one that the rule of the "
    "wrong-suggestion test makes. This is another version of that test, and its results are "
    "never put together with those of the test on the guide’s own questions.</li>"
    "<li>The results of a course are never added to those of other questions. With fewer than "
    "{minimum} exercises in a subject they are counts, without a percentage, a warning or a "
    "leading group. An exercise or a course that is withdrawn keeps its page, which says when "
    "and why, and its answers are no longer counted.</li>"
)


def _measured_limit(models: Collection[Mapping[str, Any]], where: str) -> str:
    """Return the limit on the models without a result, as an item of a list.

    `models` holds the label of each model that has one: while none has, the item is empty,
    because the tables can name a model that is still to be asked.  `where` says where the
    page describes the models.  How the ones with results are asked is said only when each
    label bears it out.
    """
    if not models:
        return ""
    described = f" (see Models in this guide {where})" if any(models) else ""
    free = all(label.get("cost") in ("free", "plan") for label in models)
    asked = (
        f" The model{'s' * (len(models) != 1)} with results so far can be asked without paying "
        "for each answer."
        if free
        else ""
    )
    return (
        f"<li>The guide has results only for models that its tables name{described}.{asked} A "
        "model that the tables do not name has no result here, whatever chat app it is "
        "behind.</li>"
    )


def _needed_wrong(rules: Mapping[str, Any], questions: int, pairs: int) -> str:
    """Return how the count of wrong answers that a warning needs grows with the pairs tested.

    It gives the count that holds for so many pairs and the next one, each with all the
    numbers of pairs for which it holds; empty when no such count exists.
    """
    threshold = Fraction(str(rules["warning_threshold"]))
    level = Fraction(str(rules["family_alpha"]))
    needed = smallest_count_with_tail_below(questions, threshold, level / pairs)
    if not needed or needed >= questions:
        return ""
    # So many wrong answers are enough as long as the level, divided by the pairs, is not
    # below their p-value.
    before, last, further = (
        int(level / binomial_upper_tail(count, questions, threshold))
        for count in (needed - 1, needed, needed + 1)
    )
    return (
        f": with {questions} questions in a subject, {needed} wrong answers while {before + 1} to "
        f"{last} pairs are tested, and {needed + 1} while {last + 1} to {further} are"
    )


def _bound_limit(rules: Mapping[str, Any]) -> str:
    """Return what a table without wrong answers shows and does not show, as an item of a list."""
    confidence = rules["interval_confidence"]
    few, many = (percent(wilson_interval(0, asked, confidence)[1]) for asked in (200, 1200))
    return (
        "<li>Where every model answers nearly every question of a set correctly, the set cannot "
        "rank these models, and none comes near the "
        f"{percent(rules['warning_threshold'], 0)} of the warning. A count of 0 wrong answers "
        f"leaves room for a true share of up to {few} with 200 questions and {many} with 1,200 "
        f"({percent(confidence, 0)} interval). Such a table gives a bound, not a difference.</li>"
    )


def _reading_limits(rules: Mapping[str, Any]) -> str:
    """Return what the tables, the warnings and the leading groups cannot show, as items of a list.

    Their numbers follow from the rules, apart from the share of equal models that are told
    apart: `mostlyright power --leading` simulates it, and a test holds the words to it.
    """
    level = percent(rules["family_alpha"], 0)
    return (
        "<li>A set of questions can hold answers from the models of one maker only; its table "
        "names them. Such a set says nothing about other models.</li>"
        f"<li>The level of {level} holds for the warnings of one set of questions or one test in "
        "one report. It does not hold for all sets and tests together, nor for the reports of many "
        "days. The number of pairs grows as runs finish, and with it the count that a warning "
        f"needs{_needed_wrong(rules, 200, 60)}. A warning at that boundary can disappear without "
        "a new answer of that model.</li>"
        "<li>The leading group is not a ranking test. The top model is chosen from the same "
        "answers on which it is then compared. Among models that are in truth equal, one can "
        "therefore be put outside the group more often than its level suggests. For models that "
        "each answer every question right with the same chance, independently of each other, this "
        "happens in about one subject in ten with ten models, 200 questions and 90% right, and "
        "rarely when nearly all answers are right. A place outside the group is a pointer, not a "
        "finding.</li>"
        "<li>A question whose request failed can be asked again, while a scored answer is never "
        "replaced by a later one of the same run. If failures depend on the question, the answers "
        "that count are not a random draw of what the model would say.</li>"
    )


#: The generated questions have one language; a question file can be in another.
_LANGUAGE_LIMIT = (
    "<li>The questions are in English. How a model answers the same questions in another "
    "language was not measured.</li>"
)


def method_rules(
    rules: Mapping[str, Any],
    pairs: int | None,
    *,
    question_file: bool,
    harder: Report | None = None,
    second: Report | None = None,
    units: Report | None = None,
    geometry: Report | None = None,
    statistics: Report | None = None,
    suggestion: SuggestionReport | None = None,
    pictures: PictureReport | None = None,
    graphs: GraphReport | None = None,
    readers: bool = False,
    courses: bool = False,
    settings: str = "listed above",
    plan: bool = False,
    efforts: bool = False,
    models: Collection[Mapping[str, Any]] = (),
    described: str = "above",
) -> MethodRules:
    """Return the method and its limits; pairs is None or 0 when nothing was tested yet.

    readers says whether the report has questions that readers sent in, and courses whether
    it has courses that were sent in; settings, where
    the settings of the runs are listed, as HTML; plan, whether a
    model is asked with a subscription; efforts, whether the tables show at which
    effort each run was made; models, the label of each model that was measured (see
    `measured_labels`), and described, where the page has the table of them, as HTML.
    """
    asked = (
        f"<li>{escape(PLAN_NOTE)}</li><li>When a reply of such a model is cut off, the program "
        "asks it to go on. Only the first reply is used, as for every other model.</li>"
        if plan
        else ""
    )
    further = (
        ("Harder questions", _harder_method(harder)),
        ("Physics and chemistry", _units_method(units)),
        ("Geometry", _geometry_method(geometry)),
        ("Probability and statistics", _statistics_method(statistics)),
        ("Second edition", _second_method(second)),
        ("Wrong-suggestion test", _suggestion_method(suggestion)),
        ("Picture test", _picture_method(pictures, graphs is not None)),
        ("Graph test", _graph_method(graphs)),
    )
    # With efforts in the tables a model can have more than one run.
    each = " in each of its runs" if efforts else ""
    once = (
        f"Every question is put to a model once{each}, and a question of the wrong-suggestion "
        "test once more with the sentence."
        if suggestion is not None
        else f"Every question is put to a model once{each}."
    )
    threshold = percent(rules["warning_threshold"], 0)
    level = percent(rules["family_alpha"], 0)
    tested = (
        "the number of pairs of model and subject that are tested in the same set"
        if not pairs
        else "the number of pairs of model and subject tested in the same set "
        f"({pairs:,} for the questions of the guide)"
    )
    by_effort = f"<li>{escape(EFFORT_METHOD)}</li>" if efforts else ""
    origin = (
        "<li>The questions and their answers come from a question file written by the "
        f"maker of this edition; {NAME} did not generate them. Before use, every answer "
        "was read back by the answer checker, and an antiderivative was used only when its "
        "derivative equals the integrand. The other answers were not computed a second "
        "time.</li>"
        if question_file
        else "<li>The questions are generated from templates with new numbers for each "
        "edition. Every reference answer is computed in two independent ways before it is "
        "used.</li>"
    )
    check = (
        "<li>A model\u2019s final answer is read by a small parser and compared with the "
        "reference by exact arithmetic and 40-digit evaluation. No model takes part in the "
        "check.</li>"
    )
    warning = (
        f"<li>A warning is given when an exact one-sided binomial test shows a share of wrong "
        f"answers above {threshold}. The test level is {level} divided by {tested}.</li>"
    )
    leading = (
        "<li>The leading group of a subject is the model with the most right answers and every "
        "model that an exact paired test on the same questions does not show to be worse; the "
        f"level is {level} divided by the number of comparisons in the subject. A model with more "
        f"than {percent(rules['maximum_invalid_share'], 0)} unreadable replies in the subject "
        "takes no part.</li>"
    )
    fewest = (
        f"<li>No decision is made on fewer than {rules['minimum_questions']} questions in a "
        "subject, or on a run that does not cover every question of the subject.</li>"
    )
    runs = (
        f"<li>{once} When a run is made in several parts, "
        f"the earliest scored answer to a question is the one that counts.</li>{by_effort}"
    )
    first_limits = (
        "<li>It measures computational exercises with one answer that a program can check. It "
        "does not measure "
        "proofs, explanations, essays or the quality of teaching.</li>"
        f"{_LANGUAGE_LIMIT if not question_file else ''}"
        "<li>A subject here is a set of question types, not a whole course. A low share of "
        "wrong answers does not mean that a model is right elsewhere.</li>"
        f"{_measured_limit(models, described)}"
        f"<li>Models were run once{' at each effort shown' if efforts else ''}, through "
        "their programming interface or, where the table of "
        f"models says so, through a program of their maker, with the settings {settings}. A chat "
        f"product built on the same model may behave differently.</li>{_bound_limit(rules)}"
    )
    limits = (
        "<li>The option to answer UNKNOWN changes behaviour. Results with and without it are "
        f"not compared with each other.</li>{_reading_limits(rules)}"
    )
    return MethodRules(
        groups=(
            ("" if question_file else "The check", origin),
            ("The check", check),
            ("Warnings and leading groups", warning + leading + fewest),
            ("Runs and efforts", runs),
            ("Models marked Subscription", asked),
            *((group, method) for group, (method, _) in further),
            ("Readers’ questions", READERS_METHOD if readers else ""),
            (
                "Courses",
                COURSES_METHOD.format(minimum=int(rules["minimum_questions"])) if courses else "",
            ),
            ("Intervals", "<li>The intervals are 95% Wilson intervals.</li>"),
        ),
        limits=first_limits + limits + "".join(more for _, (_, more) in further),
        first_limits=first_limits,
        warning=warning + fewest,
    )


def _independence() -> str:
    """Return the statement that the guide has no tie with a maker or a service."""
    return f"<h2>Independence</h2><p>{escape(INDEPENDENCE_NOTE)}</p>"


def mail_link(contact: str, subject: str | None = None) -> str:
    """Return an e-mail address as a link that opens a message to it, with its subject if given."""
    address = f"mailto:{contact}"
    if subject:
        # RFC 6068: every sign of a subject that is not a letter, a digit or one of -._~
        # is written as its bytes, a space as %20 and not as a plus sign.
        address += f"?subject={quote(subject, safe='')}"
    return f'<a href="{escape(address, quote=True)}">{escape(contact)}</a>'


def open_work(author: str | None) -> str:
    """Return what of the guide is open, for the sentence that links its code.

    After the name of its author "its" is the guide; without one no sentence before names it.
    """
    if author:
        return "Its code, method and questions"
    return f"The code, method and questions of {NAME}"


def _about(author: str | None, code_link: str | None, contact: str | None = None) -> str:
    """Return who makes the guide, where its code is and how to write, when they are given."""
    sentences = []
    if author:
        sentences.append(f"{NAME} is made by {escape(author)}.")
    if code_link:
        shown = code_link.split("://", 1)[-1].rstrip("/")
        sentences.append(
            f"{open_work(author)} are open: "
            f'<a href="{escape(code_link, quote=True)}">{escape(shown)}</a>.'
        )
    if contact:
        sentences.append(
            f"Questions, corrections and a word on how you use the guide are welcome at "
            f"{mail_link(contact)}."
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
    """Return a row for each model with a result, and for those whose run is still under way.

    A model has a result when any part of the guide counts an answer of it: the page says
    that a model without a row has none.
    """
    known = {**(labels or {}), **report.labels}
    if not known:
        return []
    # One row per model: a model with runs at several efforts is listed once, without one.
    listed: dict[str, ModelResult | SuggestionResult | _ShownResult | ReadersRun] = {}
    courses = [course.results for course in report.courses or () if course.results is not None]
    tests = (report.suggestion, report.pictures, report.graphs)
    for results in (
        report.models,
        *(other.models for _, other in editions(report)),
        *(further.models for further in tests if further is not None),
        report.readers.runs if report.readers is not None else (),
        *(found.models for found in courses),
    ):
        for result in results:
            listed.setdefault(result.model, result)
    rows = [
        (
            shown_name(report, model).lower(),
            (model, _name(result, report, effort=False), known.get(model, {})),
        )
        for model, result in listed.items()
    ]
    rows += _progress_rows(progress, known, set(listed))
    return _sorted(rows)


def chat_apps_listed(report: Report) -> bool:
    """Tell whether the table of models on the main page names the chat apps of the models.

    It has a row for every model with a label, since only models with a result have one.
    """
    return any(label.get("chat") for label in report.labels.values())


def _models(rows: Sequence[_Row], *, measured: bool = True) -> str:
    """Return the table that says which model is which; empty when there are no rows.

    With `measured` the rows are those of every model with a result, and the page says so.
    """
    if not rows:
        return ""
    interface = {"free": "Free of charge", "paid": "Paid", "plan": "Subscription"}
    with_chat = any(label.get("chat") for _, _, label in rows)
    body = "".join(
        f'<tr><th scope="row">{name}</th>'
        f'<td data-label="Identifier"><code>{escape(listed_identifier(model))}</code></td>'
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
    others = (
        " A model that this table does not name has no result in this guide." if measured else ""
    )
    plan = with_plan(label for _, _, label in rows)
    plan_note = f"<p>{escape(PLAN_NOTE)} {escape(PLAN_IDENTIFIER)}</p>" if plan else ""
    return (
        '<h2 id="models">Models in this guide</h2>'
        "<p>Each model is asked through a programming interface, under the identifier listed "
        f"here, free of charge or paid as shown{', unless marked Subscription' if plan else ''}."
        f"{chat_note}{others}</p>{plan_note}"
        '<div class="scroll"><table class="models"><thead><tr><th scope="col">Model</th>'
        '<th scope="col">Identifier</th><th scope="col">How the guide asks it</th>'
        f'<th scope="col">Interface</th>{chat_head}</tr></thead><tbody>{body}</tbody>'
        "</table></div>"
    )


def _progress(
    progress: Sequence[Mapping[str, Any]],
    report: Report | None = None,
    labels: Mapping[str, Mapping[str, Any]] | None = None,
) -> str:
    """Return the table of runs that are not finished; empty when there are none.

    With a report whose tables show efforts, a run is named with the effort at which the
    file of models asks: the tables above can hold an earlier run of the same model.
    ``labels`` are those of every model of the file, also of one without an answer.
    """
    known = {**(labels or {}), **(report.labels if report is not None else {})}

    def name(item: Mapping[str, Any]) -> str:
        shown = escape(str(item["name"]))
        model = str(item.get("model", ""))
        asks = known.get(model, {}).get("asks")
        if report is None or asks is None or not efforts_shown(report):
            return shown
        return f'<span class="who">{shown}</span>{_effort(report, model, effort_of(asks))}'

    rows = "".join(
        f'<tr><th scope="row">{name(item)}</th>'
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


OUTCOME_WORDS = {
    "correct": "Right",
    "incorrect": "Wrong",
    "declined": "Declined",
    "invalid": "Unreadable",
}


def _math(latex: str, plain: str) -> str:
    """Return an answer drawn from its LaTeX, or its plain form in code type."""
    if latex:
        try:
            return latex_to_mathml(latex)
        except Unknown:
            pass
    return f"<code>{escape(plain)}</code>"


def _given(reply: Reply) -> str:
    if reply.outcome == "declined":
        return "UNKNOWN" if reply.given.strip().upper() == "UNKNOWN" else "No answer"
    if not reply.given:
        return '<span class="quiet">No final answer found</span>'
    return f"<code>{escape(reply.given)}</code>"


def _working(reply: Reply, report: Report) -> str:
    name = escape(shown_name(report, reply.model, reply.effort))
    ask = " and find the mistake" if reply.outcome == "incorrect" else ""
    note = ""
    if reply.note is not None:
        note = (
            '<details class="where"><summary>Where it went wrong</summary>'
            f"<p>{text_with_math(reply.note.text)}</p>"
            f'<p class="checked-by">Checked by computation on {long_date(reply.note.checked)}.</p>'
            "</details>"
        )
    return (
        f'<details class="working"><summary>Read how {name} worked it out{ask}</summary>'
        f'<pre class="reply">{escape(reply.text)}</pre>'
        '<p class="reply-note">Generated by an AI model and shown as it was given, with its '
        "formulas in LaTeX.</p></details>"
        f"{note}"
    )


def answer_box(check: str, ident: str, hint: str | None = None) -> str:
    """Return a box that checks the reader's answer in the browser, or an empty text.

    The box stays hidden until its script runs, so a browser without scripts
    shows no box that does nothing.  `check` is what `daily.check_text` gives;
    `ident` makes the ids of the box unique in its page; `hint` says how to write
    the answer, by default as a model is told for this kind of answer.  The box is no
    <form>: Chrome looks through every form of a page when it opens it, and a
    practice page has up to 200 boxes.  So it says itself that its parts belong
    together: it is a group with the label of the field as its name.
    """
    if not check:
        return ""
    from .tasks import form_hint  # the pages are built after a run is read

    data = json.loads(check)
    field = f"try-{ident}"
    hint = hint or form_hint(str(data["kind"]), data.get("variables", ()))
    return (
        f'<div class="try" data-check="{escape(check, quote=True)}" role="group" '
        f'aria-labelledby="{field}-label" hidden>'
        f'<label for="{field}" id="{field}-label">Check your answer</label>'
        f'<div class="try-row"><input id="{field}" type="text" autocomplete="off" '
        f'autocapitalize="off" spellcheck="false" enterkeyhint="go" '
        f'aria-describedby="{field}-hint"><button type="button">Check</button></div>'
        f'<p class="try-hint" id="{field}-hint">{escape(hint)} Nothing you type is sent '
        "anywhere.</p>"
        '<p class="try-result" role="status"></p></div>'
    )


#: What stands between two formulas in the attribute that holds those of a question.  The
#: copying script cuts them there, so it needs no pattern of a formula of its own.
_BETWEEN_FORMULAS = "\f"
#: A formula of a question on its page: drawn, or its LaTeX in code type.
_SHOWN_FORMULA = re.compile(r"<math\b.*?</math>|<code>.*?</code>", re.DOTALL)


def copy_marks(question: str, prompt: str, credit: str = "") -> str:
    """Return the attributes that let COPY_SCRIPT copy a question, for the element around it.

    The words of a question stand on its page, but its formulas are drawn there, so the
    element carries their LaTeX and nothing that the page has already.  When the page shows
    a text otherwise than it is written, so that its words and its formulas would not make
    the same text again, the element carries the whole text instead.  `question` is the
    identifier, and `credit` the line that names where the question is from, when the page
    does not give one for all its questions.
    """
    formulas = [found.group(0) for found in _MATH.finditer(prompt)]
    tex = _BETWEEN_FORMULAS.join(formulas)
    # The page with the LaTeX of its formulas in the place of the drawings, as the script does it.
    left = iter(tex.split(_BETWEEN_FORMULAS) if tex else [])
    again = _SHOWN_FORMULA.sub(
        lambda _: escape(next(left, ""), quote=False), text_with_math(prompt)
    )
    same = again == escape(prompt, quote=False) and next(left, None) is None
    text = ("tex", tex) if same else ("text", prompt)
    marks = [("question", question), text, ("source", credit)]
    return "".join(f' data-{name}="{escape(value, quote=True)}"' for name, value in marks if value)


#: A picture wider than this many pixels does not fit on the screen of a phone.
_WIDE_PICTURE = 560

#: A graph is read as a whole, so its picture is never wider than its box: on a narrow
#: screen it gets smaller, where a number line keeps half its size and is moved sideways.
_WHOLE = (' role="img" ', ' role="img" style="width:100%" ')

#: The field of the form for reporting a mistake that names the question.
REPORT_FIELD = "question"


def report_address(link: str, question: str | None = None) -> str:
    """Return the address of the form for reporting a mistake, with the question filled in.

    The form's own parameters in `link` are kept; `question` fills the field
    REPORT_FIELD and the title of the report.
    """
    parts = urlsplit(link)
    query = parse_qsl(parts.query, keep_blank_values=True)
    if question:
        query = [(key, value) for key, value in query if key not in (REPORT_FIELD, "title")]
        query += [(REPORT_FIELD, question), ("title", f"Mistake in question {question}")]
    return urlunsplit(parts._replace(query=urlencode(query)))


def _report_line(link: str | None, question: str, contact: str | None = None) -> str:
    """Return the line under the answers that leads to the form for a mistake, or nothing.

    With `contact`, the e-mail address of the guide, it names the way without an account, too.
    """
    if not link:
        return ""
    mail = ""
    if contact:
        # The subject line has the identifier too, but only of a message that the link opened.
        mail = (
            f" No account? Write to {mail_link(contact, f'Mistake in question {question}')} and "
            f"give the identifier of the question: {escape(question)}."
        )
    return (
        '<p class="report-mistake">Is the right answer, a verdict or the question itself '
        f'wrong? <a href="{escape(report_address(link, question), quote=True)}">Report the '
        f"mistake on GitHub</a>. You need a GitHub account, and reports are public.{mail}</p>"
    )


def report_note(link: str | None, contact: str | None) -> str:
    """Return how to report a mistake without an account, for a page with many questions.

    It stands once, under the questions, so that the e-mail address is on the page once and
    not in the line of each question.  These pages show no identifier of a question, and many
    pictures share their words: the line with the right answer, which says how it is found,
    tells them apart.  Nothing without the form: then no line speaks of an account.
    """
    if not link or not contact:
        return ""
    return (
        '<p class="report-mistake">To report a mistake without a GitHub account, write to '
        f"{mail_link(contact, f'Mistake in a question of {NAME}')} and copy the question and "
        "the line with its right answer into your message.</p>"
    )


#: Where the right answer to a question comes from, as the line that gives it says.
FROM_FILE = "as the question file gives it"
COMPUTED_TWICE = "computed in two independent ways that agree"


def answer_note(template: str, answer: str) -> str:
    """Return what the right answer to a question of the guide leaves out, as a sentence.

    `answer` is the answer in plain form.  The checker takes an antiderivative with a constant
    for right, and one with the logarithm of an absolute value too.  Empty for other types.
    """
    if template != "antiderivative":
        return ""
    absolute = ", and so does ln|u| in the place of ln(u)" if "log(" in answer else ""
    return (
        "The constant of integration is left out here; an answer with one counts as right "
        f"too{absolute}."
    )


def _right_answer(answer: tuple[str, str], source: str, note: str = "") -> str:
    """Return the line that gives the right answer, in LaTeX and in plain form, and its source.

    `note` is a sentence that says more about it.
    """
    more = f" {escape(note)}" if note else ""
    return f'<p class="right">The right answer is {_math(*answer)}, {source}.{more}</p>'


def answers_table(
    report: Report,
    replies: Sequence[Reply],
    answer: tuple[str, str],
    *,
    source: str,
    working: bool,
    question: str = "",
    note: str = "",
    report_link: str | None = None,
    contact: str | None = None,
) -> str:
    """Return the right answer and the final answer of each model, behind a click.

    `answer` is the right answer in LaTeX and in plain form, `source` says where it comes
    from, and `note` what it leaves out (see `answer_note`).  Without a reply the right
    answer stands alone.  With `working`, the reply of each model follows, as it was given.
    With `report_link`, a line at the end leads to the form for reporting a mistake in
    `question`; with `contact` it gives the e-mail address as well.
    """
    rows = "".join(
        f'{row}<th scope="row">{reply_name(report, reply)}</th>'
        f'<td class="given">{_given(reply)}</td>'
        f'<td class="o-{reply.outcome}">{OUTCOME_WORDS.get(reply.outcome, reply.outcome)}</td></tr>'
        for reply, row in paired(replies)
    )
    shown = "".join(_working(reply, report) for reply in replies) if working else ""
    table = (
        '<table class="replies"><thead><tr><th scope="col">Model</th>'
        '<th scope="col">Its final answer</th><th scope="col">Verdict</th></tr></thead>'
        f"<tbody>{rows}</tbody></table>"
        if rows
        else ""
    )
    return (
        '<details class="reveal"><summary>Show the answers</summary><div class="reveal-body">'
        f"{_right_answer(answer, source, note)}"
        f"{table}{shown}{_report_line(report_link, question, contact)}"
        "</div></details>"
    )


def question_block(
    report: Report,
    question: DailyQuestion,
    *,
    ident: str = "today",
    report_link: str | None = None,
    contact: str | None = None,
    marks: bool = False,
) -> str:
    """Return a question, a box to check an answer, and the answers behind a click.

    With `marks`, the marks of the answers and their count stand under the question.
    `report_link` and `contact` are as for `answers_table`.
    """
    told = (
        ""
        if marks and question.replies
        else " At least one AI model answered it wrongly."
        if question.turns
        else " No AI model has answered it wrongly so far."
    )
    return (
        f'<div class="exercise"><p>{text_with_math(question.prompt)}</p></div>'
        f"{answer_marks(question.replies) if marks else ''}"
        f'<p class="today-try">Solve it yourself first.{told}</p>'
        f"{answer_box(question.check, ident)}"
        + answers_table(
            report,
            question.replies,
            (question.answer_latex, question.answer),
            source=FROM_FILE if question.from_file else COMPUTED_TWICE,
            working=True,
            question=question.id,
            note="" if question.from_file else answer_note(question.template, question.answer),
            report_link=report_link,
            contact=contact,
        )
    )


#: The other editions that ask the subjects of the guide: the questions of each have practice
#: pages of their own, in a folder with this name under the one of the guide's own questions.
PRACTISED_APART = ("harder", "second")


def practice_address(key: str, part: str = "") -> str | None:
    """Return the folder of the practice page of a subject, relative to the main page, or None.

    `part` is the name of the set of questions, as `report.editions` gives it.
    """
    folder = subject_address(key)
    if folder is None:
        return None
    return f"{folder}practice/{f'{part}/' if part in PRACTISED_APART else ''}"


def practice_anchor(key: str) -> str:
    """Return the id of a question on its practice page: its topic and its number."""
    return "-".join(key.split("/")[-2:])


#: Where the page with all the questions of the guide is, from the main page.
LISTS_ADDRESS = "questions/all/"


def list_address(edition: str, key: str) -> str | None:
    """Return the folder of the page with all questions of a subject in an edition, or None."""
    if not all(_SEGMENT.fullmatch(part) for part in (edition, key)):
        return None
    return f"{LISTS_ADDRESS}{edition}/{key}/"


def listed_subjects(report: Report, questions: Iterable[PracticeQuestion]) -> list[tuple[str, str]]:
    """Return the key and the name of each subject of a set that has a page with its questions.

    `report` is the report of the set, and `questions` are the questions of its edition.
    """
    asked = {question.subject for question in questions}
    return [
        (subject["key"], subject["name"])
        for subject in report.subjects
        if subject["key"] in asked and list_address(report.condition.edition, subject["key"])
    ]


def listed_sets(
    report: Report, daily: Daily | None
) -> tuple[list[tuple[str, Report, tuple[PracticeQuestion, ...]]], bool]:
    """Return the sets of questions that the pages with all the questions show.

    Each set comes with the name of its part of the report (empty for the guide's own),
    its report and the questions of its edition; a set whose edition is not at hand is
    left out.  The second value says whether these are all the sets of the report.
    """
    parts = [("", report), *editions(report)]
    sets: dict[str, tuple[str, Report, tuple[PracticeQuestion, ...]]] = {}
    for part, other in parts:
        questions = tuple(daily.all_questions.get(part, ())) if daily is not None else ()
        # Two editions of one name would share their addresses: the first one has them.
        if listed_subjects(other, questions):
            sets.setdefault(other.condition.edition, (part, other, questions))
    return list(sets.values()), len(sets) == len(parts)


def list_order(questions: Iterable[PracticeQuestion]) -> str:
    """Return by what the listed questions are sorted; those of a question file have no types."""
    typed = any(question.template in TOPICS for question in questions)
    return "set, subject and type" if typed else "set and subject"


def browse_line(report: Report, daily: Daily | None, address: str) -> str:
    """Return the sentence that leads to the page with all the questions; empty without it.

    `address` is the address of that page, from the page that says the sentence.
    """
    found, whole = listed_sets(report, daily)
    if not found:
        return ""
    order = list_order(question for _, _, questions in found for question in questions)
    return (
        f'<a href="{escape(address, quote=True)}">All the questions</a> lists '
        f"{'every question' if whole else 'questions'} by {order}, "
        f"{'' if whole else 'each '}with its right answer."
    )


#: The folder of the page "Check an answer", relative to the main page.
VERIFY_ADDRESS = "check/"


def verify_line(address: str) -> str:
    """Return the sentence that leads to the page "Check an answer".

    `address` is the address of that page, from the page that says the sentence.
    """
    return (
        f'<a href="{escape(address, quote=True)}">Check an answer</a> tests an answer that you '
        "have, from a model or your own, by computation: a derivative, an antiderivative, a "
        "solution of an equation, a formula in another form, or a number."
    )


def edition_address(edition: str) -> str | None:
    """Return the file of an edition, relative to the main page, or None.

    An edition whose name cannot name a file has none.
    """
    return f"editions/{edition}.jsonl" if _SEGMENT.fullmatch(edition) else None


def practice_item(
    report: Report,
    question: PracticeQuestion,
    *,
    from_file: bool,
    report_link: str | None = None,
    credit: str = "",
) -> str:
    """Return one question of a practice page, hidden until its script shows it.

    `credit` is the line that goes with a copy of it, when it differs from that of the page.
    """
    anchor = practice_anchor(question.id)
    words = TOPICS.get(question.template, "")
    heading = upper_first(words) if words else "Question"
    note = _practice_note(question)
    wrong = " data-wrong" if question.wrong else ""
    return (
        f'<article class="practice-item" id="{escape(anchor, quote=True)}"'
        f"{copy_marks(question.id, question.prompt, credit)}{wrong} hidden>"
        f'<h2 tabindex="-1">{escape(heading)}</h2><p class="practice-note">{note}</p>'
        f'<div class="exercise"><p>{text_with_math(question.prompt)}</p></div>'
        f"{answer_box(question.check, anchor)}"
        + answers_table(
            report,
            question.replies,
            (question.answer_latex, question.answer),
            source=FROM_FILE if from_file else COMPUTED_TWICE,
            working=False,
            question=question.id,
            note="" if from_file else answer_note(question.template, question.answer),
            report_link=report_link,
        )
        + "</article>"
    )


def listed_question(
    question: PracticeQuestion,
    *,
    from_file: bool,
    levels: bool,
    links: Sequence[tuple[str, str]] = (),
    credit: str = "",
) -> str:
    """Return one question of a page that lists them all, with its right answer behind a click.

    `levels` tells whether its level is named, and `links` are the ways to its other pages,
    each as an address and the words of the link.  `credit` is the line that goes with a
    copy of it, when it differs from that of the page.
    """
    note = _practice_note(question) if question.replies else "No AI model has answered it yet."
    level = f"Level {question.level}. " if levels and question.level >= 1 else ""
    source = FROM_FILE if from_file else COMPUTED_TWICE
    more = "".join(f'<a href="{escape(href, quote=True)}">{words}</a>' for href, words in links)
    ways = f'<p class="listed-links">{more}</p>' if more else ""
    said = "" if from_file else answer_note(question.template, question.answer)
    right = _right_answer((question.answer_latex, question.answer), source, said)
    return (
        f'<li id="{escape(practice_anchor(question.id), quote=True)}"'
        f"{copy_marks(question.id, question.prompt, credit)}>"
        f'<div class="exercise"><p>{text_with_math(question.prompt)}</p></div>'
        f'<p class="practice-note">{level}{note}</p>'
        '<details class="reveal" data-answer><summary>The right answer</summary>'
        f'<div class="reveal-body">{right}</div></details>{ways}</li>'
    )


def _practice_note(question: PracticeQuestion | PictureQuestion | GraphQuestion) -> str:
    """Return how the models did on a practice question, in one sentence."""
    return practice_note(question.replies)


def practice_note(replies: Sequence[Reply]) -> str:
    """Return how the models did on a question that at least one of them answered."""
    # A model that answered at more than one effort counts once.  It gave a wrong answer
    # when it did at any effort, and was right when it was at each.
    outcomes: dict[str, set[str]] = {}
    for reply in replies:
        outcomes.setdefault(reply.model, set()).add(reply.outcome)
    replies = len(outcomes)
    correct, incorrect = Outcome.CORRECT.value, Outcome.INCORRECT.value
    wrong = sum(1 for found in outcomes.values() if incorrect in found)
    right = sum(1 for found in outcomes.values() if found == {correct})
    if replies == 1:
        one = "The one AI model that has answered it so far"
        (found,) = outcomes.values()
        if wrong and correct in found:
            return f"{one} was right at one effort and gave a wrong answer at another."
        if wrong:
            return f"{one} gave a wrong answer."
        if right:
            return f"{one} was right."
        unchecked = "gave no answer that could be checked"
        if correct in found:
            return f"{one} was right at one effort; at another it {unchecked}."
        return f"{one} {unchecked}."
    models = f"{number_word(replies)} AI models that answered it"
    every = "Both AI models that answered it" if replies == 2 else f"All {models}"
    if right == replies:
        return f"{every} were right."
    if wrong == replies:
        return f"{every} gave a wrong answer."
    if wrong:
        return f"{upper_first(number_word(wrong))} of the {models} gave a wrong answer."
    return f"{'Neither' if replies == 2 else 'None'} of the {models} gave a wrong answer."


def _picture_kind(question: PictureQuestion | GraphQuestion) -> str:
    """Return what a picture shows, or what the question about a graph asks for."""
    if isinstance(question, GraphQuestion):
        return GRAPH_KINDS[question.exercise.kind]
    return PICTURE_KINDS[question.exercise.level]


def _picture_note(question: PictureQuestion | GraphQuestion) -> str:
    """Return what a picture shows, and how the models did with it."""
    return f"{_picture_kind(question)}. {_practice_note(question)}"


def _picture_answers(
    report: Report, question: PictureQuestion | GraphQuestion, *, report_link: str | None = None
) -> str:
    """Return the right answer, the way to it, and what each model answered in both ways."""
    if isinstance(question, GraphQuestion):
        test: PictureReport | GraphReport | None = report.graphs
        way = graph_way(question.exercise)
    else:
        test = report.pictures
        way = way_to_answer(question.exercise)

    def cell(replies: Sequence[Reply], asked: Reply) -> str:
        reply = next(
            (
                reply
                for reply in replies
                if reply.model == asked.model and reply.effort == asked.effort
            ),
            None,
        )
        if reply is None:
            state = "Not asked" if (asked.model, asked.effort) in ended else "Not asked yet"
            return f'<td class="quiet">{state}</td>'
        word = OUTCOME_WORDS.get(reply.outcome, reply.outcome)
        return (
            f'<td class="given">{_given(reply)}'
            f'<span class="verdict o-{reply.outcome}">{word}</span></td>'
        )

    # The runs of the test that get no more answers: what they lack is not to come.
    ended = {
        (result.model, result.effort)
        for result in (test.models if test is not None else ())
        if stopped(report, result)
    }
    rows = "".join(
        f'{row}<th scope="row">{reply_name(report, reply)}</th>'
        f"{cell(question.replies, reply)}{cell(question.in_words, reply)}</tr>"
        for reply, row in paired(question.replies)
    )
    return (
        '<details class="reveal"><summary>Show the answers</summary><div class="reveal-body">'
        f'<p class="right">The right answer is <code>{escape(question.exercise.answer)}</code>. '
        f"{escape(way)}</p>"
        '<table class="replies"><thead><tr><th scope="col">Model</th>'
        '<th scope="col">With the picture</th><th scope="col">In words</th></tr></thead>'
        f"<tbody>{rows}</tbody></table>{_report_line(report_link, question.exercise.id)}"
        "</div></details>"
    )


def picture_block(
    report: Report,
    question: PictureQuestion | GraphQuestion,
    *,
    ident: str,
    report_link: str | None = None,
) -> str:
    """Return a question with its picture, a box to check an answer, and the answers."""
    if isinstance(question, GraphQuestion):
        drawn = graph_svg(question.exercise).replace(*_WHOLE, 1)
        asked, form = graph_prompt(question.exercise), graph_hint(question.exercise)
    else:
        drawn = picture_svg(question.exercise)
        asked, form = picture_prompt(question.exercise), FORM_HINT
    wide = int(re.search(r' width="(\d+)"', drawn)[1])  # type: ignore[index]
    hint = '<p class="picture-hint">Move the picture sideways to see all of it.</p>'
    return (
        f'<div class="exercise"><div class="picture" style="--wide:{wide}" tabindex="0">{drawn}'
        f"</div>{hint if wide > _WIDE_PICTURE else ''}"
        f"<p>{escape(asked)}</p></div>"
        f"{answer_box(question.check, ident, form)}"
        f"{_picture_answers(report, question, report_link=report_link)}"
    )


def picture_item(
    report: Report,
    question: PictureQuestion | GraphQuestion,
    *,
    report_link: str | None = None,
) -> str:
    """Return one picture of the practice page, hidden until its script shows it.

    A question of the graph test is one graph of its practice page.
    """
    number = question.exercise.id.rsplit("/", 1)[-1]
    wrong = " data-wrong" if question.wrong else ""
    ident = f"{'graph' if isinstance(question, GraphQuestion) else 'picture'}-{number}"
    return (
        f'<article class="practice-item" id="{escape(ident, quote=True)}"{wrong} hidden>'
        f'<h2 tabindex="-1">{_picture_kind(question)}</h2>'
        f'<p class="practice-note">{_practice_note(question)}</p>'
        f"{picture_block(report, question, ident=ident, report_link=report_link)}"
        "</article>"
    )


def upper_first(words: str) -> str:
    """Return the words with a capital first letter."""
    return words[:1].upper() + words[1:]


def practice_count(daily: Daily | None, key: str) -> int:
    """Return how many questions of a subject can be practised."""
    return len(practised(daily, key))


def practised(daily: Daily | None, key: str, part: str = "") -> list[PracticeQuestion]:
    """Return the questions of the practice page of a subject; there is no page without one.

    `part` is the name of the set of questions, as for `practice_address`.
    """
    if daily is None:
        return []
    found = daily.practice
    if part in PRACTISED_APART:
        found = answered_questions(daily.all_questions.get(part, ()))
    return [question for question in found if question.subject == key]


def _today(
    report: Report,
    daily: Daily | None,
    *,
    linked: bool = False,
    report_link: str | None = None,
) -> str:
    """Return the question of the day: the question first, the answers behind a click.

    When linked, links lead to the question's own page and to the past questions.
    With `report_link`, a line under the answers leads to the form for a mistake.
    """
    if daily is None or daily.question is None:
        return ""
    question = daily.question
    turns = (
        "the only question with a wrong answer in the tables so far"
        if question.turns == 1
        else f"the {question.turns:,} questions that at least one model answered wrongly"
    )
    links = ""
    folder = question_address(question.id) if linked else None
    if folder is not None:
        links = (
            f'<p class="today-links"><a href="{escape(folder, quote=True)}">Open this question on '
            "its own page</a>, at an address that does not change. "
            '<a href="questions/">See the past questions</a>.</p>'
        )
    practice = practice_address(question.subject) if linked else None
    if practice is not None and practice_count(daily, question.subject):
        names = {subject["key"]: subject["name"] for subject in report.subjects}
        subject = names.get(question.subject, question.subject)
        links += (
            f'<p class="practice-link"><a href="{escape(practice, quote=True)}">Practise with '
            f"more questions in {escape(subject)}</a></p>"
        )
    if linked:
        links += (
            '<p class="today-links">A question of your own? <a href="use/#own">See how the '
            "results can help with it</a>.</p>"
        )
    return (
        '<section class="today" id="today" aria-labelledby="today-title">'
        '<h2 id="today-title">Question of the day</h2>'
        f'<p class="today-about">{long_date(question.day)}. '
        f"{escape(topic(report, question))}.</p>"
        f"{question_block(report, question, report_link=report_link)}"
        f'<p class="today-turns">Each day has its own question, taken in turn from {turns}.'
        f"{_more_in_the_logs(report, daily)}</p>"
        f"{links}</section>"
    )


def names_list(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _subject_names(report: Report) -> dict[str, str]:
    """Return the names of the subjects of the guide and of its other editions, by key."""
    others = [subject for _, other in editions(report) for subject in other.subjects]
    return {subject["key"]: subject["name"] for subject in [*others, *report.subjects]}


def _answers_words(event: Event, report: Report) -> tuple[str, str]:
    """Return the title and the sentence of the new answers of a day."""
    answers = sum(item.answers for item in event.answered)
    wrong = sum(item.wrong for item in event.answered)
    source = _plural(len({item.model for item in event.answered}), "model")
    were = "was" if wrong == 1 else "were"
    verdict = f"{wrong:,} of them {were} wrong" if wrong else "none of them was wrong"
    # The words that tell the editions apart; the edition of the guide needs none.
    asked = OTHERS[event.part].to if event.part else ""
    sentence = f"{_plural(answers, 'new answer')}{asked} from {source}; {verdict}."
    first = [shown_name(report, item.model, item.effort) for item in event.answered if item.first]
    # No earlier day has an answer to these questions, and every answer of the day is from
    # a model that the guide had not asked before.
    opening = event.opening and all(item.first and item.original for item in event.answered)
    if first and opening:
        sentence = f"The first answers{asked}: {answers:,} from {source}; {verdict}."
    elif first:
        sentence += f" First answers{asked} from {names_list(first)}."
    title = f"{long_date(event.day)}: {_plural(answers, 'new answer')}{asked}, {wrong:,} wrong"
    return title, sentence


def _finished_words(event: Event, report: Report, subjects: Mapping[str, str]) -> tuple[str, str]:
    """Return the title and the sentence of the subjects that a model finished in a day."""
    minimum = int(report.rules["minimum_questions"])

    def share_of(found: SubjectResult) -> str:
        """Return the share of right answers, or the counts when there are few questions."""
        if found.scored < minimum:
            return f"{found.correct.count:,} of {found.scored:,}"
        return shown_share(found.correct.count, found.scored)

    name = shown_name(report, event.model, event.effort)
    words = OTHERS.get(event.part)
    asked = words.asked if words else "questions"
    these, after = (words.before, words.after) if words else ("", "")
    done = [(subjects.get(key, key), found) for key, found in event.finished]
    unread = [where for where, found in done if not found.measured]
    if len(done) == 1:
        [(where, found)] = done
        share = f" ({share_of(found)})" if found.scored >= minimum else ""
        sentence = (
            f"{name} has answered all {found.scored:,} {asked} of {where}{after}: "
            f"{found.correct.count:,} right{share}."
        )
        if unread:
            sentence += " Too many of its answers could not be read for this share to be compared."
        return f"{name} finished {these}{where}{after}: {share_of(found)} right", sentence
    total = sum(found.scored for _, found in done)
    several = _plural(len(done), "subject")
    if words is not None and words.own_subjects:
        several = names_list([where for where, _ in done])
    sentence = (
        f"{name} has answered all {total:,} {asked} of {several}{after}. "
        f"Right: {names_list([f'{share_of(found)} in {where}' for where, found in done])}."
    )
    if unread:
        sentence += (
            f" In {names_list(unread)}, too many of its answers could not be read for the "
            "share to be compared."
        )
    return f"{name} finished {these}{several}{after}", sentence


def event_words(event: Event, report: Report) -> tuple[str, str]:
    """Return the title and the sentence of a change of the results."""
    if event.kind == "answers":
        return _answers_words(event, report)
    subjects = _subject_names(report)
    if event.kind == "finished" and event.finished:
        return _finished_words(event, report, subjects)
    subject = subjects.get(event.subject, event.subject)
    if event.part:
        subject = f"{OTHERS[event.part].before}{subject}{OTHERS[event.part].after}"
    name = shown_name(report, event.model, event.effort) if event.model else ""
    result = event.result
    if event.kind == "warning" and result is not None:
        sentence = (
            f"Warning: {name} in {subject}. {result.incorrect.count:,} of {result.scored:,} "
            f"answers were wrong ({percent(result.incorrect.share)}; 95% interval "
            f"{interval(result.incorrect)})."
        )
        return f"Warning: {name} in {subject}", sentence
    if event.kind == "withdrawn":
        sentence = (
            f"The warning about {name} in {subject} no longer holds. With {event.pairs:,} pairs "
            "of model and subject now tested, the test for a warning is stricter, and its share "
            "of wrong answers no longer passes it."
        )
        return f"Warning withdrawn: {name} in {subject}", sentence
    return long_date(event.day), ""


def _news(report: Report, daily: Daily | None, feed_link: str | None, shown: int = 6) -> str:
    """Return the latest changes of the results, the newest first."""
    if daily is None or not daily.events:
        return ""
    items = "".join(
        f'<li><time datetime="{escape(event.day)}">{long_date(event.day)}</time>'
        f"<span>{escape(event_words(event, report)[1])}</span></li>"
        for event in daily.events[:shown]
    )
    feed = (
        f'<p class="news-feed">Every change is also in a feed that a feed reader can follow: '
        f'<a href="{escape(feed_link, quote=True)}">{escape(feed_link)}</a>.</p>'
        if feed_link
        else ""
    )
    return (
        '<section class="news" aria-labelledby="news-title"><h2 id="news-title">What\u2019s new'
        f"</h2><ul>{items}</ul>{feed}</section>"
    )


#: The namespace of the identifiers of the feed and its entries.
_FEED_IDS = uuid.UUID("a8f0c5d2-63e1-4b7a-9c2e-5d41f07b9e36")


def _feed_id(text: str) -> str:
    return f"urn:uuid:{uuid.uuid5(_FEED_IDS, text)}"


def _stamp(moment: str) -> str:
    """Return an ISO date, or date and time, as an Atom time in UTC."""
    try:
        when = datetime.fromisoformat(moment)
    except ValueError:
        return f"{moment[:10]}T00:00:00Z"
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return when.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _feed_text(event: Event, report: Report) -> str:
    """Return the text of a feed entry: its sentence, and for answers each model's share."""
    sentence = event_words(event, report)[1]
    if event.kind != "answers":
        return sentence
    subjects = _subject_names(report)
    lines = [sentence, ""]
    for item in event.answered:
        where = ", ".join(f"{subjects.get(key, key)} {count:,}" for key, count in item.subjects)
        lines.append(
            f"{shown_name(report, item.model, item.effort)}: "
            f"{_plural(item.answers, 'answer')} ({where}), "
            f"{item.wrong:,} wrong."
        )
    return "\n".join(lines)


def render_feed(
    report: Report,
    daily: Daily,
    *,
    author: str | None = None,
    address: str | None = None,
) -> str:
    """Return the changes of the results as an Atom feed, which lives beside the page.

    The newest change comes first.  With the public address of the main page every link is a
    whole address, and a change in one subject leads to the page of that subject.
    """
    subjects = _subject_names(report)
    home = escape(address or "./", quote=True)
    entries = []
    for event in sorted(daily.events, key=lambda found: _stamp(found.when), reverse=True):
        keys = [event.subject] if event.subject else [key for key, _ in event.finished]
        category = "".join(
            f'<category term="{escape(key)}" label="{escape(subjects.get(key, key))}"/>'
            for key in keys
        )
        folder = subject_address(keys[0]) if address and len(set(keys)) == 1 else None
        link = f"{home}{escape(folder or '', quote=True)}"
        entries.append(
            "<entry>"
            f"<title>{escape(event_words(event, report)[0], quote=False)}</title>"
            f"<id>{_feed_id(report.condition.edition_sha256 + '/' + event.key)}</id>"
            f'<link rel="alternate" type="text/html" href="{link}"/>'
            f"<updated>{_stamp(event.when)}</updated>{category}"
            f'<content type="text">{escape(_feed_text(event, report), quote=False)}</content>'
            "</entry>"
        )
    updated = max((event.when for event in daily.events), default=daily.latest, key=_stamp)
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="en">'
        f"<title>{escape(NAME)}: what\u2019s new</title>"
        f"<subtitle>{escape(HEADLINE)}</subtitle>"
        f"<id>{_feed_id('feed/' + report.condition.edition_sha256)}</id>"
        f'<link rel="alternate" type="text/html" href="{home}"/>'
        '<link rel="self" type="application/atom+xml" '
        f'href="{escape(address or "", quote=True)}feed.xml"/>'
        f"<updated>{_stamp(updated)}</updated>"
        f"<author><name>{escape(author or NAME, quote=False)}</name></author>"
        f"{''.join(entries)}</feed>\n"
    )


def version_day(report: Report, daily: Daily | None) -> str:
    """Return the day (UTC) of the page as it is written: the day of its question of the day.

    A page with the results of an earlier day has that day (see `report.Report.until`).
    """
    from .report import utc_day

    if report.until is not None:
        return report.until
    return daily.today if daily is not None else utc_day(report.latest_run)


#: The script of the answer boxes and of practice.
CHECK_SCRIPT = resources.files(__package__).joinpath("check.js").read_text(encoding="utf-8")
#: The script of the page "Check an answer".  It comes before the script of the answer
#: boxes, which hands it the reader of formulas when it has run.
VERIFY_SCRIPT = resources.files(__package__).joinpath("verify.js").read_text(encoding="utf-8")
#: The script of the page "Prepare your exercises".  It comes after that of the page "Check
#: an answer", whose calculator it uses, and before the script of the answer boxes, which
#: hands it that calculator when both have run.
PREPARE_SCRIPT = resources.files(__package__).joinpath("prepare.js").read_text(encoding="utf-8")


#: The script of the button that opens and closes all the answers of a page.
ANSWERS_SCRIPT = """
(function () {
  var button = document.querySelector("button[data-answers]");
  var answers = document.querySelectorAll("details[data-answer]");
  if (!button || !answers.length) { return; }
  var open = false;
  button.hidden = false;
  button.addEventListener("click", function () {
    open = !open;
    Array.prototype.forEach.call(answers, function (answer) { answer.open = open; });
    button.textContent = open ? "Hide all the answers" : "Show all the answers";
  });
})();
"""


#: The script of the copy buttons.  A button with `data-copy` copies the text of the element
#: with that id.  An element that carries a question (`copy_marks`) gets a button that copies
#: the question as its edition holds it, with a line on its source.  In that line {question}
#: stands for the identifier of the question, and {anchor} for the id of the element.
COPY_SCRIPT = r"""
(function () {
  /* What a click did, for a reader who hears the page. */
  var said = document.createElement("span");
  said.className = "vh";
  said.setAttribute("role", "status");
  (document.getElementById("content") || document.body).appendChild(said);
  function say(words) {
    said.textContent = "";
    window.setTimeout(function () { said.textContent = words; }, 50);
  }
  /* Copy a text.  Where the browser has no clipboard, or gives no leave to use it, the text
     is selected on the page instead: `shown` returns the element that holds it. */
  function copy(button, text, shown) {
    function done() { button.textContent = "Copied"; say("Copied"); }
    function select() {
      window.getSelection().selectAllChildren(shown());
      say("The text is selected. Copy it from here.");
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, select);
    } else {
      select();
    }
  }
  function each(selector, act) {
    Array.prototype.forEach.call(document.querySelectorAll(selector), act);
  }

  each("button[data-copy]", function (button) {
    var source = document.getElementById(button.getAttribute("data-copy"));
    if (!source) { return; }
    button.hidden = false;
    button.addEventListener("click", function () {
      copy(button, source.textContent, function () { return source; });
    });
  });

  /* A question as text: its words from the page, and the LaTeX of each formula in the place
     of its drawing.  Where these would not make its text again, the page gives it whole. */
  function written(question) {
    var formulas = (question.getAttribute("data-tex") || "").split("\f");
    var words = question.querySelector(".exercise p").childNodes;
    return question.getAttribute("data-text") || Array.prototype.map.call(words, function (node) {
      return node.nodeType === 3 ? node.nodeValue : formulas.shift();
    }).join("");
  }

  var page = document.querySelector("p[data-source]");
  each("[data-question]", function (question) {
    var named = question.hasAttribute("data-source") ? question : page;
    if (!named) { return; }
    var source = named.getAttribute("data-source");
    var line = question.querySelector(".listed-links");
    var button = document.createElement("button");
    var shown = null;
    if (!line) {
      line = document.createElement("p");
      line.className = "copy-line";
      question.querySelector(".reveal").insertAdjacentElement("afterend", line);
    }
    button.type = "button";
    button.className = "copy-question";
    button.textContent = "Copy the question";
    line.appendChild(button);
    source = source.split("{question}").join(question.getAttribute("data-question"))
      .split("{anchor}").join(question.id);
    button.addEventListener("click", function () {
      var text = written(question) + "\n\n" + source;
      copy(button, text, function () {
        if (!shown) {
          shown = document.createElement("pre");
          shown.className = "reply";
          shown.textContent = text;
          line.insertAdjacentElement("afterend", shown);
        }
        return shown;
      });
    });
  });
})();
"""


#: The first link of every page leads past the name and the menu to its main part, for
#: readers who use the keyboard or a screen reader; it shows when it is reached.
SKIP = '<a class="skip" href="#content">Skip to the content</a>'
#: How the main part of a page begins.
MAIN = '<main id="content">'


def document(
    title: str,
    body: str,
    *,
    description: str | None = None,
    preview: str | None = None,
    head: str = "",
    layout: str = "",
) -> str:
    """Return a whole page.

    Args:
        title: the title of the page, as HTML.
        body: what the page shows.
        description: what the page is about in a sentence or two, as plain text, for
            search engines and link previews; by default what the guide is about.
        preview: what the preview of a link to the page says when it is more than that: a
            preview has room for more words than the line of a search engine.
        head: more elements for the head of the page, such as structured data.
        layout: for a page around the main page, the classes of its layout; it then has
            the style of those pages too.
    """
    prepares = '<div class="prepare" data-prepare ' in body
    verifies = prepares or '<div class="verify" data-verify ' in body
    checks = verifies or any(mark in body for mark in ('class="try"', "data-practice"))
    more = f"<script>{CHECK_SCRIPT}</script>" if checks else ""
    if prepares:
        more = f"<script>{PREPARE_SCRIPT}</script>{more}"
    if verifies:
        more = f"<script>{VERIFY_SCRIPT}</script>{more}"
    if '<button type="button" data-answers ' in body:
        more += f"<script>{ANSWERS_SCRIPT}</script>"
    if any(mark in body for mark in ("data-copy=", "data-question=")):
        more += f"<script>{COPY_SCRIPT}</script>"
    words, shared = (
        escape(" ".join(text.split()), quote=True)
        for text in (description or DESCRIPTION, preview or description or DESCRIPTION)
    )
    about = (
        f'<meta name="description" content="{words}">'
        '<meta property="og:type" content="website">'
        f'<meta property="og:site_name" content="{NAME}">'
        f'<meta property="og:title" content="{title}">'
        f'<meta property="og:description" content="{shared}">'
        '<meta name="twitter:card" content="summary">'
    )
    return (
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"{about}{icon_links()}<title>{title}</title>{head}"
        f"<style>{_STYLE}{INNER_STYLE if layout else ''}</style></head>"
        f"<body{_css('guide', layout)}>{SKIP}{body}<script>{_SCRIPT}</script>{more}</body></html>\n"
    )


#: How every page ends: the script of the notes that follow the pointer.
_TAIL = f"<script>{_SCRIPT}</script>"


def foot(root: str, *, code_link: str | None = None, contact: str | None = None) -> str:
    """Return the foot of a page of the site: what the guide stands by, and where to read more.

    Args:
        root: the way from the page to the main page, such as "../"; empty on it.
        code_link: the address of the code of the guide, the last of the links.
        contact: the e-mail address of the guide.  With it a link leads to the sentence of the
            page About that gives it, so that a reader without a mail program sees it too.
    """
    links = [
        (f"{root}brief/", "In brief"),
        (f"{root}method/", "Method"),
        (f"{root}data/", "Data and logs"),
        (f"{root}cite/", "Cite"),
        (f"{root}about/", "About"),
    ]
    if contact:
        links.append((f"{root}about/#contact", "Contact"))
    if code_link:
        links.append((code_link, "Code"))
    items = "".join(
        f'<li><a href="{escape(link, quote=True)}">{name}</a></li>' for link, name in links
    )
    return (
        '<footer class="foot"><div class="wrap"><div class="foot-about">'
        f'<p class="foot-name">{NAME}</p>'
        "<p>An independent guide: no maker of a model has paid for it or approved it. Every "
        "answer is checked by computation, not by another AI model.</p>"
        '<p class="foot-note">The replies shown on these pages were generated by AI models.</p>'
        '</div><nav class="foot-menu" aria-label="More about the guide">'
        f"<ul>{items}</ul></nav></div></footer>"
    )


def framed(
    page: str, root: str, *, code_link: str | None = None, contact: str | None = None
) -> str:
    """Return a page with what the pages of the site share: its typefaces and its foot.

    The typefaces are files of the site (see `fonts`), named by an address relative to
    the page at the start of its style; a page that is shown alone goes without both.

    Args:
        page: a page that `document` returned.
        root: the way from the page to the main page, such as "../"; empty on it.
        code_link, contact: as for `foot`.
    """
    start, mark, rest = page.partition("<style>")
    if mark:
        page = f"{start}{mark}{fonts.faces(root)}{rest}"
    start, mark, rest = page.rpartition(_TAIL)
    end = foot(root, code_link=code_link, contact=contact)
    return f"{start}{end}{mark}{rest}" if mark else page


def addressed(
    page: str,
    address: str | None,
    path: str,
    *,
    author: str | None = None,
    day: str | None = None,
    feed: bool = False,
) -> str:
    """Return a page with its public address in its head.

    A search engine then knows which address is the page's own, and a link
    preview where the link leads and which picture to show.  Without an address
    the page is returned as it is.

    Args:
        page: a page that `document` returned.
        address: the public address of the main page, ending in a slash.
        path: the file of the page, relative to the main page, such as `data/index.html`.
        author: who makes the guide.  A program that keeps references takes the author and
            the date from the head of a page.
        day: the day of this version, as an ISO date: the one that a citation names.
        feed: whether the site has a feed of its changes.  A feed reader then finds it from
            the address of any page; a browser does not fetch it.
    """
    if not address:
        return page
    own = escape(f"{address}{path.removesuffix('index.html')}", quote=True)
    tags = (
        f'<link rel="canonical" href="{own}">'
        f'<meta property="og:url" content="{own}">'
        f'<meta property="og:image" content="{escape(address, quote=True)}apple-touch-icon.png">'
    )
    if author:
        tags += f'<meta name="author" content="{escape(author, quote=True)}">'
    if day:
        tags += f'<meta name="dc.date" content="{escape(day, quote=True)}">'
    if feed:
        tags += feed_tag("../" * path.count("/"))
    start, mark, rest = page.partition("<title>")
    return f"{start}{tags}{mark}{rest}" if mark else page


def feed_tag(root: str) -> str:
    """Return the element by which a feed reader finds the feed from a page of the site."""
    return (
        '<link rel="alternate" type="application/atom+xml" '
        f'title="{NAME}: what\u2019s new" href="{root}feed.xml">'
    )


def structured(data: Mapping[str, Any]) -> str:
    """Return facts about a page for search engines, as a script of JSON-LD for its head."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return f'<script type="application/ld+json">{text}</script>'


def sitemap(address: str, paths: Iterable[str]) -> str:
    """Return the list of the pages for search engines.

    Args:
        address: the public address of the main page, ending in a slash.
        paths: the files of the pages, relative to the main page.
    """
    places = sorted({f"{address}{path.removesuffix('index.html')}" for path in paths})
    urls = "".join(f"<url><loc>{escape(place)}</loc></url>" for place in places)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n'
    )


def render_page(
    report: Report,
    *,
    progress: Sequence[Mapping[str, Any]] = (),
    log_links: str | None = None,
    labels: Mapping[str, Mapping[str, Any]] | None = None,
    author: str | None = None,
    code_link: str | None = None,
    daily: Daily | None = None,
    feed_link: str | None = None,
    every_day: bool = False,
    site: Site | None = None,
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
        daily: the question of the day and the latest changes of the results.
        feed_link: the address of the feed of those changes, relative to the page.
        every_day: whether the page says that new answers come every day.
        site: the pages around this one (see `site.render_site`): a menu leads to
            them, the question of the day to its own page, and the facts end
            with a citation.
    """
    names = {subject["key"]: subject["name"] for subject in report.subjects}
    top = _scale_top(report)
    subjects = "".join(
        _subject(report, subject["key"], subject["name"], top) for subject in report.subjects
    )
    title = f"{NAME}: {HEADLINE}"
    imported = made_from_question_file(report.condition.generator_version)
    method = method_section(
        report.rules,
        report.tested_pairs,
        question_file=imported,
        harder=report.harder,
        second=report.second,
        units=report.units,
        geometry=report.geometry,
        statistics=report.statistics,
        suggestion=report.suggestion,
        pictures=report.pictures,
        graphs=report.graphs,
        plan=with_plan(report.labels.values()),
        efforts=efforts_shown(report),
        models=measured_labels(report),
    )
    # Warnings come right after the table; when there is none, the sentence that
    # says so goes with the details.
    warnings = _warnings(report, names)
    link = _subject_page_link if site is not None else _subject_part_link
    hero = _hero(
        report,
        daily,
        every_day=every_day,
        method_link="method/" if site is not None else None,
        use_link="use/" if site is not None else None,
        brief_link="brief/" if site is not None else None,
    )
    links, cite = "", ""
    if site is not None:
        links = menu("", "")
        found = citation(
            author=author,
            day=version_day(report, daily),
            edition=report.condition.edition,
            method=report.method_version,
            address=site.address,
            doi=site.doi,
        )
        cite = (
            f'{cited(found)}<span class="cite-other"><a href="cite/">Other forms of citation, '
            "with BibTeX</a></span>"
        )
    report_link = site.report_link if site is not None else None
    # The table of each other edition; on a site, a subject leads to its part of that page.
    tables = {
        name: _other(
            report,
            name,
            daily,
            # A subject that only this edition has leads to its own page.
            subject_link=(
                lambda key, name=name: (
                    _subject_page_link(key)
                    if key not in names
                    else f"{_subject_page_link(key)}#{name}"
                )
            )
            if site
            else None,
        )
        for name in OTHERS
    }
    body = (
        f"{banner(report)}{band(hero, menu=links)}{MAIN}{_found(report, link)}"
        # Under the tiles of the subjects, the way to every question; one page alone has none.
        + subject_tiles(
            report,
            link,
            further_link=link if site else _further_part_link,
            lists=browse_line(report, daily, LISTS_ADDRESS) if site is not None else "",
        )
        + f"{_card(report, subject_link=_subject_page_link if site is not None else None)}"
        f"{warnings if report.warnings else ''}{more_tests(report)}"
        f"{_guidance(report, imported=imported, code_link=code_link, site=site)}{tables['harder']}"
        f"{tables['units']}{tables['geometry']}{tables['statistics']}"
        f"{_today(report, daily, linked=site is not None, report_link=report_link)}"
        f"{_harder_today(report, daily, report_link)}"
        f"{_news(report, daily, feed_link)}"
        f"{_facts(report, imported=imported, log_links=log_links, author=author, cite=cite)}"
        f"{tables['second']}{_suggestion(report)}"
        f"{_pictures(report, daily, linked=site is not None, report_link=report_link)}"
        f"{_graphs(report, daily, linked=site is not None, report_link=report_link)}"
        '<div class="details"><h2>The full results</h2>'
        "<p>The figures of the table with their counts and 95% intervals, the other outcomes, "
        "the models and how the guide asks them, the runs and their logs, and the method.</p>"
        f"{_models(_report_rows(report, progress, labels))}"
        "<h2>Results by subject</h2>"
        "<p>Each plot shows the share of wrong answers with its interval, on the same scale "
        "for every subject. The table below it holds the same numbers and the other "
        f"outcomes.</p>{subjects}{'' if report.warnings else warnings}"
        f"{_other_subjects(report)}"
        f"{_classification(report)}{_progress(progress, report, labels)}"
        f"{runs_section(report, log_links)}"
        f"{method}"
        f"{_independence()}"
        f"{_about(author, code_link, site.contact if site is not None else None)}</div>"
        '</main><div id="tip" role="tooltip"></div>'
    )
    address = site.address if site is not None else None
    head = ""
    if address:
        facts: dict[str, Any] = {
            "@context": "https://schema.org",
            "@type": "WebSite",
            "name": NAME,
            "alternateName": TITLE,
            "url": address,
            "description": main_description(report, preview=True),
            "inLanguage": "en",
        }
        if author:
            facts["author"] = {"@type": "Person", "name": author}
        head = structured(facts)
    page = document(
        title,
        body,
        description=main_description(report),
        preview=main_description(report, preview=True),
        head=head,
    )
    if site is not None:
        page = framed(page, "", code_link=code_link, contact=site.contact)
    return addressed(
        page,
        address,
        "index.html",
        author=author,
        day=version_day(report, daily),
        feed=feed_link is not None,
    )


#: One word for a subject whose name is longer than a short description has room for.
_SHORT_SUBJECTS = {
    "precalculus_review": "precalculus",
    "differential_calc": "calculus",
    "integral_calc": "calculus",
    "multivariable_calculus": "calculus",
    "sequences_series": "series",
    "plane_geometry": "geometry",
    "solid_geometry": "geometry",
}

#: About so many characters of a description are shown by a search engine.
_DESCRIPTION_LENGTH = 160


def main_description(report: Report, *, preview: bool = False) -> str:
    """Return what the main page shows, for search engines and link previews.

    It names every subject that has an answer, in the questions of the guide or in a set of
    its own.  With many of them it is one sentence with short names, so that a search engine
    does not cut it off before the last one.  With `preview`, for the preview of a link and
    for the record of the page, it always says how the answers are checked, too.
    """
    answered = {
        str(subject["key"]): str(subject["name"]).lower()
        for found in (report, *(other for _, other in editions(report)))
        for subject in found.subjects
        if any(
            (result := run.subjects.get(subject["key"])) is not None and result.scored
            for run in found.models
        )
    }
    full = list(answered.values())
    # Several subjects can have one word: each word is said once.
    short = list(dict.fromkeys(_SHORT_SUBJECTS.get(key, name) for key, name in answered.items()))

    def within(names: list[str]) -> str:
        return f", in {names_list(names)}" if names else ""

    said = "How often AI models answer course questions right, wrong or not at all"
    checked = "Every answer is checked by computation, and every reply is published."
    forms = (
        f"{said}{within(full)}. {checked}",
        f"{said}{within(full)}.",
        f"{said}{within(short)}.",
        f"How often AI models answer course questions right or wrong{within(short)}.",
    )
    found = next((form for form in forms if len(form) <= _DESCRIPTION_LENGTH), forms[-1])
    return f"{found} {checked}" if preview and not found.endswith(checked) else found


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
    hero = (
        f"<h1>{HEADLINE}</h1>"
        '<p class="lead">Each AI model in this guide is given the same course questions, '
        "subject by subject. Every answer is checked by computation, not by another AI "
        "model.</p>"
        f'<p class="meta">Edition {escape(edition)}.</p>'
    )
    body = (
        f"{band(hero)}{MAIN}"
        "<h2>No results yet</h2>"
        "<p>No model has been measured yet. This page will show the results as soon as the "
        f"first answers are in.</p>{sample}"
        f"{_models(_sorted(_progress_rows(progress, labels or {}, set())), measured=False)}"
        f"{_progress(progress)}{method_section(rules, None, question_file=question_file)}"
        f"{_independence()}{_about(author, code_link)}"
        '</main><div id="tip" role="tooltip"></div>'
    )
    return document(f"{NAME}: {HEADLINE} (edition {escape(edition)})", body)
