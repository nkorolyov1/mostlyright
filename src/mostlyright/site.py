"""The pages around the main page: the past questions, and how to use, check and cite the guide.

Each page is self-contained, like the main page, and the pages link to each
other by relative addresses, so the folder can be served from any address.
A question shown as the question of the day keeps a page in a folder named
after its identifier, which never changes: a link on a worksheet stays good.
The folders above it list the past questions of its subject and its topic,
and a trail at the top of the page leads to them.  Each subject has a page of
its own as well, in a folder named after its key: how each model did in it, in the
questions of the guide, in the harder ones and in those of the second edition, and its
past questions.

A page of text is made of parts, each with its heading in the margin (`_Part`); a long
one has a bar under its top that leads to them.  A page with a question to solve shows
it on a sheet beside what the page is about.  The style of these layouts is in
`inner_style`.
"""

from __future__ import annotations

import hashlib
import re
import tomllib
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from html import escape, unescape
from importlib import resources
from typing import Any
from urllib.parse import urlsplit

from .daily import (
    GEOMETRY_SUBJECT_TEMPLATES,
    HARDER_SUBJECT_TEMPLATES,
    MEMORY,
    STATISTICS_SUBJECT_TEMPLATES,
    TOPICS,
    Daily,
    DailyQuestion,
    PracticeQuestion,
    Reply,
    check_text,
    shown_answer,
)
from .edition import made_from_question_file, packaged_editions
from .fonts import credit as typeface_credit
from .inner_style import (
    BATCH_STYLE,
    BRIEF_STYLE,
    COPY_STYLE,
    COURSE_STYLE,
    PILLS_STYLE,
    PREPARE_STYLE,
    READERS_STYLE,
    VERIFY_STYLE,
    WITHDRAWN_STYLE,
)
from .log_files import LOG_LIST
from .mathml import text_with_math
from .naming import HOME, NAME, TITLE
from .page import (
    COMMAND_LINE,
    GRAPHS_ADDRESS,
    IN_THIS_SET,
    LISTS_ADDRESS,
    MAIN,
    OTHERS,
    PICTURES_ADDRESS,
    PRACTISED_APART,
    VERIFY_ADDRESS,
    ZENODO,
    Citation,
    Site,
    addressed,
    also_tables,
    answer_box,
    answer_marks,
    answers_table,
    art,
    band,
    banner,
    bibtex_box,
    browse_line,
    card_legend,
    card_summary,
    card_table,
    chat_apps_listed,
    citation,
    cite_body,
    cited,
    column_label,
    command_line_note,
    copy_marks,
    course_legend,
    document,
    doi_address,
    edition_address,
    explained,
    few_note,
    found_lines,
    framed,
    further_subjects,
    has_fewer_models,
    latest_answers,
    list_address,
    list_order,
    listed_question,
    listed_sets,
    listed_subjects,
    log_name,
    long_date,
    mail_link,
    main_set,
    marks,
    measured_labels,
    menu,
    method_rules,
    names_list,
    number_word,
    open_work,
    orcid_address,
    other_kind,
    paired,
    picture_item,
    practice_address,
    practice_anchor,
    practice_count,
    practice_item,
    practised,
    program_entry,
    question_address,
    question_block,
    reply_name,
    report_address,
    report_note,
    runs_parts,
    set_so_far,
    structured,
    subject_address,
    subject_card,
    subject_detail,
    subject_list,
    subject_so_far,
    subject_summary,
    subject_topics,
    subject_warnings,
    subscription_note,
    suggestion_parts,
    topic,
    units_check,
    upper_first,
    us_course_names,
    verify_line,
    version_day,
    with_plan,
    without_a_warning,
)
from .pictures import PICTURE, WORDS
from .questions import SUBJECTS, subjects_of
from .report import (
    ANSWERS_FILE,
    COURSE_ANSWERS,
    COURSE_SUGGESTION_ANSWERS,
    GUIDE_ANSWERS,
    INDEPENDENCE_NOTE,
    READERS_ANSWERS,
    REPLIES_NOTE,
    Agreement,
    CourseExercise,
    CourseReport,
    GraphReport,
    Part,
    PictureReport,
    ReadersQuestion,
    ReadersReport,
    Report,
    answers_in,
    awaited,
    complete,
    editions,
    efforts_shown,
    percent,
    shown_name,
)
from .suggestion import SENTENCE

#: The licence of the questions, the reports and the logs.
LICENCE = "Creative Commons Attribution 4.0 International licence (CC BY 4.0)"
LICENCE_LINK = "https://creativecommons.org/licenses/by/4.0/"
#: The short name of the licence, as the line on the source of a copied question has it.
LICENCE_NAME = "CC BY 4.0"


@dataclass(frozen=True, slots=True)
class Change:
    """One change of the guide, as `changes.toml` lists it."""

    day: str
    #: method or pages.
    part: str
    #: The version of the method that holds after the change; empty for the pages.
    version: str
    text: str


def changes() -> list[Change]:
    """Return the changes of the guide, the newest first."""
    data = tomllib.loads(
        (resources.files("mostlyright") / "changes.toml").read_text(encoding="utf-8")
    )
    return [
        Change(
            day=str(item["date"]),
            part=str(item["part"]),
            version=str(item.get("version", "")),
            text=" ".join(str(item["text"]).split()),
        )
        for item in data.get("change", [])
    ]


@dataclass(frozen=True, slots=True)
class Step:
    """One step of what comes next, as `plan.toml` lists it."""

    #: The month or the season, in words.
    when: str
    text: str


@dataclass(frozen=True, slots=True)
class Kept:
    """One step that the page About named and that is done, as `plan.toml` lists it."""

    text: str
    #: The month or the season that it was named for, in words.
    when: str
    #: The day on which the page first named it, and the day of its note among the changes.
    named: str
    done: str


def kept() -> list[Kept]:
    """Return the steps that the page About named and that are done, the newest first."""
    data = tomllib.loads((resources.files("mostlyright") / "plan.toml").read_text(encoding="utf-8"))
    return [
        Kept(
            text=" ".join(str(item["text"]).split()),
            when=" ".join(str(item["when"]).split()),
            named=str(item["named"]),
            done=str(item["done"]),
        )
        for item in data.get("kept", [])
    ]


def plan() -> list[Step]:
    """Return what comes next for the guide, the nearest step first."""
    data = tomllib.loads((resources.files("mostlyright") / "plan.toml").read_text(encoding="utf-8"))
    return [
        Step(when=" ".join(str(item["when"]).split()), text=" ".join(str(item["text"]).split()))
        for item in data.get("step", [])
    ]


@dataclass(frozen=True, slots=True)
class Fixed:
    """The commit with which question types and rules were in the program (see `commits.toml`)."""

    #: The first characters of its hash, and the time that it carries.
    commit: str
    time: datetime
    #: The same for question types that were in the program before their set had a table.
    types: tuple[str, datetime] | None = None


def fixed_by() -> dict[tuple[str, str, str], Fixed]:
    """Return when the question types and the rules of each set and test came into the program.

    The key is the part of the report, the version of the question types or of the test, and
    the version of the method.
    """
    return {
        (str(item["part"]), str(item["version"]), str(item["method"])): Fixed(
            str(item["commit"]),
            item["time"],
            (str(item["types"]["commit"]), item["types"]["time"]) if "types" in item else None,
        )
        for item in _commits()["fixed"]
    }


@dataclass(frozen=True, slots=True)
class Extended:
    """A later commit that extended the rules of a version of the method (see `commits.toml`)."""

    #: The version of the method.
    method: str
    #: The first characters of the hash of the commit, and the time that it carries.
    commit: str
    time: datetime
    #: How the rules were extended, as a sentence without its point.
    what: str


def extended_by() -> list[Extended]:
    """Return the commits that extended the rules after they had come into the program."""
    return [
        Extended(
            str(item["method"]),
            str(item["commit"]),
            item["time"],
            " ".join(str(item["what"]).split()),
        )
        for item in _commits().get("extended", [])
    ]


def random_values() -> dict[str, tuple[int, datetime] | None]:
    """Return the public random value from which each edition was drawn, by its digest.

    It is the number of the pulse and its time, and None for an edition with an empty salt.
    """
    return {
        str(item["sha256"]): (int(item["pulse"]), item["time"]) if "pulse" in item else None
        for item in _commits()["edition"]
    }


def _commits() -> dict[str, Any]:
    return tomllib.loads(
        (resources.files("mostlyright") / "commits.toml").read_text(encoding="utf-8")
    )


_LEAD = re.compile(r'<p class="lead">(.*?)</p>', re.DOTALL)
_TAG = re.compile(r"<[^>]+>")


def _described(inner: str) -> str | None:
    """Return the lead of a page as plain text, for its description; None without a lead."""
    found = _LEAD.search(inner)
    return unescape(_TAG.sub("", found.group(1))) if found is not None else None


def _named(inner: str, said: str, name: str) -> str | None:
    """Return the lead of a page as its description, with a name in place of the words `said`.

    On the page the lead stands under the name of its subject; in a link preview it stands
    alone, where “this subject” would say nothing.
    """
    words = _described(inner)
    return words.replace(said, name) if words is not None else None


@dataclass(frozen=True, slots=True)
class _Page:
    """What a page of the site shows; `_written` makes the page of it."""

    #: The title in the tab of the browser, as plain text.
    title: str
    #: The folder of the page in the menu, or of the part of the menu it belongs to.
    current: str
    #: The way from the page to the main page, such as "../".
    root: str
    #: The kind of the page, which its layout goes by.
    kind: str
    #: What the page is about: its title, its lead and the lines under them.
    about: str
    main: str
    #: The page belongs to the part of the menu named by current, but is not its first page.
    within: bool = False
    #: The bar with the links to the parts of the page.
    bar: str = ""
    #: What the page is about stands beside its question, in the main part, not in the band.
    desk: bool = False
    after: str = ""
    #: More elements for the head of the page.
    head: str = ""
    #: The description for search engines and link previews; by default the lead.
    described: str | None = None


def _with_names_told(page: _Page, words: str) -> _Page:
    """Return a page with a line on the words that stand after the names of some models.

    `words` are the ones of `command_line_note` for the models of the guide.  Only a page that
    shows a question on a sheet gets the line, and only when it names such a model: the page
    of a subject has the words in the key to its table.
    """
    if not (words and page.desk and COMMAND_LINE in page.main):
        return page
    turns = '<p class="today-turns">'
    if turns in page.main:
        # One question: the names stand in its answers, and this line right after them.
        return replace(page, main=page.main.replace(turns, f"{turns}{words}</p>{turns}", 1))
    # A pile of questions: under it, in its column, which is the last one on every screen.
    return replace(page, main=f'{page.main}<p class="meta" style="grid-column:-2">{words}</p>')


def _written(page: _Page, note: str) -> str:
    """Return a page of the site: the note, the band with the menu, the bar, the main part.

    The note is the one of `page.banner`; most reports have none.
    """
    links = menu(page.current, page.root, within=page.within)
    top = band("" if page.desk else page.about, menu=links, home=page.root)
    main = f"{MAIN}{page.main}</main>"
    if page.desk:
        main = (
            '<main id="content" class="desk"><div class="wrap desk-grid">'
            f'<div class="desk-text">{page.about}</div>{page.main}</div></main>'
        )
    return document(
        f"{NAME}: {escape(page.title)}",
        f"{note}{top}{page.bar}{main}{page.after}",
        description=page.described or _described(page.about),
        head=page.head,
        layout=f"inner k-{page.kind}{' has-bar' if page.bar else ''}",
    )


@dataclass(frozen=True, slots=True)
class _Part:
    """A part of a page: its heading in the margin, and beside it what it holds.  All HTML."""

    title: str
    #: The id that links lead to; a part of a page with a bar needs one.
    name: str = ""
    #: What stands under the heading, in the margin.
    intro: str = ""
    body: str = ""
    #: What takes the whole width, under both.
    wide: str = ""
    #: The heading carries the id, not the part.
    on_heading: bool = False
    #: The part is a table of results of its own: this class, and a heading that names it.
    table: str = ""
    #: What the bar calls the part, when that is shorter than its title.
    short: str = ""

    def html(self) -> str:
        """Return the part as it stands on the page."""
        named = f' id="{self.name}"' if self.name else ""
        heading, css = f"<h2{named if self.on_heading else ''}>", ""
        if self.on_heading:
            named = ""
        if self.table:
            title = f"{self.name}-title"
            heading, css = f'<h2 class="card-head" id="{title}">', f" {self.table}"
            named += f' aria-labelledby="{title}"'
        body = f'<div class="part-body">{self.body}</div>' if self.body else ""
        wide = f'<div class="part-wide">{self.wide}</div>' if self.wide else ""
        return (
            f'<section class="part{css}"{named}>'
            f'<div class="part-head">{heading}{self.title}</h2>{self.intro}</div>'
            f"{body}{wide}</section>"
        )


def _parts(parts: Sequence[_Part]) -> str:
    return "".join(part.html() for part in parts)


def _bar(parts: Sequence[_Part]) -> str:
    """Return the bar of a long page: a link to each of its parts, in their order.

    Empty for a page without parts.
    """
    if not parts:
        return ""
    items = "".join(
        f'<li><a href="#{part.name}">{part.short or part.title}</a></li>' for part in parts
    )
    return (
        '<nav class="onpage" aria-label="On this page"><div class="wrap">'
        f'<p class="onpage-label" aria-hidden="true">On this page</p><ul>{items}</ul></div></nav>'
    )


@dataclass(frozen=True, slots=True)
class _Place:
    """Where a question sits among the past questions: its subject, and its topic if named."""

    #: The key of the subject, as the report gives it.
    key: str
    subject: str
    #: The folder of the questions of the subject, under questions/, such as pilot/algebra/.
    subject_folder: str
    #: The topic, which starts with a capital; empty when its template has no name.
    topic: str
    #: The topic as it reads within a sentence.
    words: str
    #: The folder of the questions of the topic, under questions/; empty without a topic.
    topic_folder: str


def _place(report: Report, question: DailyQuestion) -> _Place | None:
    """Return where a question sits, from its identifier: edition/subject/template/number.

    An identifier made in another way leaves the question without a place.
    """
    parts = question.id.split("/")
    if (
        question_address(question.id) is None
        or len(parts) != 4
        or (parts[1], parts[2]) != (question.subject, question.template)
    ):
        return None
    names = {subject["key"]: subject["name"] for subject in report.subjects}
    words = TOPICS.get(question.template, "")
    return _Place(
        key=question.subject,
        subject=names.get(question.subject, question.subject),
        subject_folder=f"{parts[0]}/{parts[1]}/",
        topic=upper_first(words),
        words=words,
        topic_folder=f"{parts[0]}/{parts[1]}/{parts[2]}/" if words else "",
    )


def _trail(links: list[tuple[str, str]]) -> str:
    """Return the trail of links from the past questions down to the part a page belongs to."""
    items = "".join(
        f'<li><a href="{escape(href, quote=True)}">{escape(name)}</a></li>' for href, name in links
    )
    return f'<nav class="trail" aria-label="Breadcrumb"><ol>{items}</ol></nav>'


def _dated(
    report: Report, daily: Daily, shown: list[tuple[str, str]], root: str
) -> list[tuple[str, str]]:
    """Return questions of the day by month, the newest first, each linked to its page.

    Each month comes with its name and the list of its days.
    """
    months: dict[str, list[str]] = {}
    for day, key in shown:
        question = daily.questions.get(key)
        folder = question_address(key)
        if question is None or folder is None:
            continue
        number, month = long_date(day).split(" ", 1)
        months.setdefault(month, []).append(
            f'<li><time datetime="{escape(day)}"><span class="day">{number}</span> {month}</time>'
            f'<a href="{escape(root + folder, quote=True)}">'
            f"{escape(topic(report, question))}</a>"
            f'<span class="qid">{escape(key)}</span></li>'
        )
    return [(month, f'<ul class="diary">{"".join(items)}</ul>') for month, items in months.items()]


def _by_month(months: list[tuple[str, str]]) -> str:
    """Return the months of a page of past questions, each as a part of it."""
    return _parts([_Part(title=escape(month), body=days) for month, days in months])


def _places(report: Report, daily: Daily | None) -> dict[str, _Place]:
    """Return the place of every question shown so far, by its identifier."""
    if daily is None:
        return {}
    found = {key: _place(report, question) for key, question in daily.questions.items()}
    return {key: place for key, place in found.items() if place is not None}


def _archive(report: Report, daily: Daily | None, *, site: Site) -> _Page:
    """Return the list of the questions of the day, the newest first, by month."""
    inner = (
        "<h1>Questions of the day</h1>"
        '<p class="lead">Each day has its own question, taken in turn from the questions that '
        "at least one AI model answered wrongly. Every question keeps its own page at an "
        "address that does not change, so a link to it can go on a worksheet.</p>"
    )
    every = _every(report, daily)
    if every.sets:
        inner += (
            f'<p class="so-far">{"Every question" if every.whole else "Questions"} of the guide, '
            f'by {every.order}: <a href="all/">All the questions</a>.</p>'
        )
    main = _by_month(_dated(report, daily, list(daily.shown), "../")) if daily is not None else ""
    if not main:
        main = (
            "<p>No question has been shown yet. The first comes as soon as a model answers a "
            "question wrongly.</p>"
        )
    else:
        places = _places(report, daily)
        order = {subject["key"]: index for index, subject in enumerate(report.subjects)}
        subjects = {place.subject_folder: place for place in places.values()}
        if subjects:
            links = [
                f'<a href="{escape(folder, quote=True)}">{escape(place.subject)}</a>'
                for folder, place in sorted(
                    subjects.items(),
                    key=lambda item: (order.get(item[1].key, len(order)), item[1].subject),
                )
            ]
            inner += (
                '<p class="by-subject">The questions of the day so far, by subject: '
                f"{names_list(links)}.</p>"
            )
    if site.question_link:
        inner += (
            '<p class="by-subject">You can send in a question of your own with its right '
            f"answer: {_readers_link()}.</p>"
        )
    elif report.readers is not None:
        inner += (
            f'<p class="by-subject">Questions that readers have sent in: {_readers_link()}.</p>'
        )
    if site.course_link:
        inner += (
            '<p class="by-subject">A teacher can send in the exercises of a whole course: '
            f"{_courses_link()}.</p>"
        )
    elif report.courses is not None:
        inner += f'<p class="by-subject">Courses that teachers have sent in: {_courses_link()}.</p>'
    return _Page("Questions of the day", "questions/", "../", "questions", inner, main)


def _readers_link() -> str:
    """Return the link from another page of the menu to the page of the readers' questions."""
    return f'<a href="../{READERS_ADDRESS}">Readers’ questions</a>'


def _withdrawn_words(question: ReadersQuestion) -> str:
    """Return when a question was withdrawn and why, as HTML."""
    return f"Withdrawn on {long_date(question.withdrawn)}. {escape(question.reason)}"


def _readers_so_far(questions: Sequence[ReadersQuestion]) -> str:
    """Return how many questions readers have sent in, and how many were answered wrongly.

    The withdrawn ones are named apart, after what is said of those in force.
    """
    in_force = [question for question in questions if not question.withdrawn]
    gone = len(questions) - len(in_force)
    if not gone:
        return _in_force_so_far(in_force)
    if in_force:
        more = f"{upper_first(number_word(gone))} more {'was' if gone == 1 else 'were'} withdrawn."
        return f"{_in_force_so_far(in_force)} {more}"
    if gone == 1:
        return "One question so far, and it was withdrawn."
    every = "both" if gone == 2 else "all"
    return f"{upper_first(number_word(gone))} questions so far, and {every} of them were withdrawn."


#: The end of a sentence on questions that models have answered only in logs that the report
#: does not use, such as those of an earlier version of the method.
_NOT_COUNTED = "is counted under the present method version."


def _in_force_so_far(questions: Sequence[ReadersQuestion]) -> str:
    """Return how many questions are in force, and how many of them have a wrong answer.

    A log that the report does not use, such as one of an earlier version of the method, can
    hold a wrong answer to any of them that no count includes.  So the sentence speaks of the
    answers that are counted, and says of no question that nobody answered it wrongly.
    """
    count, counted = len(questions), sum(len(question.answers) for question in questions)
    so_far = f"{upper_first(number_word(count))} question{'s' * (count != 1)} so far."
    if not counted:
        whom = "it" if count == 1 else "them"
        if any(question.ever_answered for question in questions):
            return f"{so_far} No answer to {whom} {_NOT_COUNTED}"
        return f"{so_far} No model has answered {whom} yet."
    wrong = sum(
        any(answer.outcome == "incorrect" for answer in question.answers) for question in questions
    )
    if not wrong:
        none = "The one answer that is counted is not wrong."
        return (
            f"{so_far} {none if counted == 1 else 'None of the answers that are counted is wrong.'}"
        )
    which = f"{upper_first(number_word(wrong))} of them {'has' if wrong == 1 else 'have'}"
    return f"{so_far} {'It has' if count == 1 else which} a counted answer that is wrong."


def _readers_replies(question: ReadersQuestion) -> tuple[Reply, ...]:
    """Return the final answers to a question that a reader sent in, without the replies."""
    return tuple(
        Reply(answer.model, answer.outcome, answer.given, "", effort=answer.effort)
        for answer in question.answers
    )


def _readers_parts(report: Report, readers: ReadersReport) -> list[_Part]:
    """Return the list of the questions that readers sent in, and the counts of every run."""
    rows = []
    for found in readers.questions:
        question, replies = found.question, _readers_replies(found)
        under = marks(replies) if replies else ""
        if found.withdrawn:
            under = f'<span class="qid">{_withdrawn_words(found)}</span>'
        rows.append(
            f'<li><span class="no">Question <span class="day">{found.number}</span></span>'
            f'<a href="{found.number}/">{escape(SUBJECTS[question.subject])}</a>'
            f'<span class="words">{text_with_math(question.prompt)}</span>'
            f"{under}</li>"
        )
    parts = [_Part("The questions", body=f'<ul class="diary">{"".join(rows)}</ul>')]
    if not readers.runs:
        return parts
    names = ("Right", "Wrong", "Declined or unreadable", "Questions")
    lines = ""
    for run, row in paired(readers.runs):
        counts = (run.correct, run.incorrect, run.declined + run.invalid, run.answered)
        cells = "".join(
            f'<td data-label="{name}" class="num">{count:,}</td>'
            for name, count in zip(names, counts, strict=True)
        )
        lines += f'{row}<th scope="row">{reply_name(report, run)}</th>{cells}</tr>'
    heads = "".join(f'<th scope="col" class="num">{name}</th>' for name in names)
    minimum = int(report.rules["minimum_questions"])
    command_line = command_line_note(report, (run.model for run in readers.runs))
    parts.append(
        _Part(
            "Right and wrong answers so far",
            body=(
                "<p>Counts, not verdicts: a percentage, a warning or a leading group needs at "
                f"least {minimum} questions in a subject.</p>"
                '<div class="scroll stacks"><table class="versions versions-wide"><thead><tr>'
                f'<th scope="col">Model</th>{heads}</tr></thead><tbody>{lines}</tbody></table>'
                f"</div>{f'<p>{command_line}</p>' if command_line else ''}"
            ),
        )
    )
    return parts


def _listed(items: Sequence[str]) -> str:
    return "".join(f"<li>{item}</li>" for item in items)


def _write_first(contact: str | None, subject: str) -> str:
    """Return the line for a reader who has no account for a form; nothing without an address.

    The yellow box over it is one link as a whole, so the address stands outside of it.
    """
    if not contact:
        return ""
    return (
        '<p class="built">Without a GitHub account, write to '
        f"{mail_link(contact, subject)} first.</p>"
    )


def _withdrawing(rules: Sequence[str], contact: str | None, *, above: bool) -> str:
    """Return the rules on withdrawing as a list; the last one ends with where to ask for it.

    A sender who has a GitHub account asks in the entry that the form made.  With an e-mail
    address of the guide the rule names it as well, for one who wrote to it and has no entry:
    the address stands at the top of the page (`above`) as long as the page has a form.
    """
    if not contact:
        return _listed(rules)
    where = (
        "at the top of this page" if above else 'on the page <a href="../about/#contact">About</a>'
    )
    last = f"{rules[-1].removesuffix('.')} or, if you have none, to the address {where}."
    return _listed([*rules[:-1], last])


def _readers(report: Report, question_link: str | None, contact: str | None = None) -> _Page:
    """Return the page that asks readers for questions and lists those that were sent in.

    Without the address of the form it asks for none, and only lists them.
    """
    found = report.readers
    show = [text.format(minimum=int(report.rules["minimum_questions"])) for text in READERS_SHOW]
    lead, so_far = (
        "Teachers and students can send in a course question with its right answer. If it can "
        "be checked by computation, every AI model of the guide is asked it, and a page shows "
        "what each of them answered.",
        "No question has been added here yet: yours can be among the first.",
    )
    if found is not None:
        lead = (
            "Questions that teachers and students have sent in, each with its right answer. "
            "Every AI model of the guide is asked each of them, and its answer is checked by "
            "computation."
        )
        if any(question.withdrawn for question in found.questions):
            # A withdrawn question is asked no more, and its answer may be the wrong one.
            lead = (
                "Questions that teachers and students have sent in, each with its answer. Every "
                "AI model of the guide is asked each question that is not withdrawn, and the "
                "answers are checked by computation."
            )
        so_far = _readers_so_far(found.questions)
    go = (
        f'<p class="go"><a href="{escape(question_link, quote=True)}">Send in a question</a> '
        "with its right answer. It takes a few minutes and needs an account at GitHub.</p>"
        if question_link
        else ""
    )
    write = _write_first(contact, f"A question for {NAME}") if question_link else ""
    inner = (
        f"{_trail([('../questions/', 'Questions')])}<h1>Readers’ questions</h1>"
        f'<p class="lead">{lead}</p>{go}<p class="so-far">{so_far}</p>{write}'
    )
    parts = _readers_parts(report, found) if found is not None else []
    if question_link:
        parts += [
            _Part("How it works", body=f'<ol class="steps">{_listed(READERS_STEPS)}</ol>'),
            _Part("What can be sent", body=f'<ul class="rules">{_listed(READERS_RULES)}</ul>'),
        ]
    withdrawing = _withdrawing(READERS_WITHDRAWING, contact, above=bool(write))
    parts.append(_Part("Withdrawing a question", body=f'<ul class="rules">{withdrawing}</ul>'))
    parts.append(_Part("What these questions show", body=f'<ul class="rules">{_listed(show)}</ul>'))
    return _Page(
        "Readers’ questions",
        "questions/",
        "../",
        "questions",
        inner,
        _parts(parts),
        within=True,
        head=f"<style>{READERS_STYLE}</style>" if found is not None else "",
    )


def _readers_facts(found: ReadersQuestion) -> str:
    """Return the column beside a question that a reader sent in: who, when, and the check.

    The check of a withdrawn question is left out: the computation would give the answer.
    """
    who = f"a {found.sent_by}"
    if found.name:
        who = f"{found.name}, {who}"
    again = (
        f"<code>{escape(found.computation)}</code> agrees with the sender’s answer to 25 digits"
        if found.computation
        else "the derivative of the answer agrees with the integrand to 25 digits"
    )
    facts = (
        (
            "Sent in by",
            f'<a href="{escape(found.entry, quote=True)}" rel="noreferrer">{escape(who)}</a>',
        ),
        ("Added", long_date(found.added)),
        ("Withdrawn", long_date(found.withdrawn)) if found.withdrawn else ("Computed again", again),
        ("Licence", "CC BY 4.0"),
    )
    rows = "".join(f"<dt>{name}</dt><dd>{value}</dd>" for name, value in facts)
    return (
        '<aside class="side" aria-label="About this question"><section class="side-part">'
        f"<h2>About this question</h2><dl>{rows}</dl></section></aside>"
    )


def _no_answer(found: ReadersQuestion | CourseExercise) -> str:
    """Return what the page of a question in force says when no answer to it is counted."""
    if found.ever_answered:
        return "No answer of an AI model to it is counted."
    return "No AI model has answered it yet."


def _readers_question(
    report: Report,
    daily: Daily | None,
    found: ReadersQuestion,
    *,
    report_link: str | None,
    contact: str | None = None,
) -> _Page:
    """Return the page of one question that a reader sent in."""
    if found.withdrawn:
        return _withdrawn_question(daily, found)
    root, question, replies = "../../", found.question, _readers_replies(found)
    title, subject = f"Readers’ question {found.number}", SUBJECTS[question.subject]
    # The line of the marks says how many answers are wrong.
    told = "" if replies else f" {_no_answer(found)}"
    answers = answers_table(
        report,
        replies,
        (question.answer_latex, shown_answer(question.kind, question.answer)),
        source="as its sender gave it; the guide computed it again",
        working=False,
        question=question.id,
        report_link=report_link,
        contact=contact,
    )
    main = (
        '<section class="today question sheet-one" aria-label="The question">'
        f'<p class="sheet-head"><span class="sheet-topic">{title}</span>'
        f"<span>{escape(subject)}</span></p>"
        f'<div class="exercise"><p>{text_with_math(question.prompt)}</p></div>'
        f"{answer_marks(replies)}"
        f'<p class="today-try">Solve it yourself first.{told}</p>'
        f"{answer_box(check_text(question.spec()), 'question')}{answers}"
        '<p class="today-turns">The answers of models that answer this question later are '
        "added here; the question stays the same.</p>"
        f"{_practice_link(daily, question.subject, subject, root)}</section>"
        f"{_readers_facts(found)}"
    )
    return _Page(
        title,
        "questions/",
        root,
        "question",
        f'{_trail([("../", "Readers’ questions")])}<h1 class="day-title">{title}</h1>',
        main,
        within=True,
        desk=True,
        described=(
            f"{subject}: a course question that a reader sent in with its right answer. Solve it "
            "first, then see what each AI model answered."
        ),
    )


def _withdrawn_question(daily: Daily | None, found: ReadersQuestion) -> _Page:
    """Return the page of a withdrawn question: its wording, when it was withdrawn, and why.

    Nothing on it gives the answer, which may be wrong: no box that checks an answer, no
    computation, and no answer of a model.
    """
    root, question, count = "../../", found.question, found.left_out
    title, subject = f"Readers’ question {found.number}", SUBJECTS[question.subject]
    logs = f'<a href="{root}data/">the logs</a>'
    if count == 1:
        told = f"One answer of an AI model to it stays in {logs} and is not counted."
    elif count:
        told = (
            f"{upper_first(number_word(count))} answers of AI models to it stay in {logs} and "
            "are not counted."
        )
    elif found.ever_answered:
        # Only a log that the report does not use has an answer, so Data does not list it.
        told = "No answer of an AI model to it is counted."
    else:
        told = "No AI model had answered it."
    main = (
        '<section class="today question sheet-one" aria-label="The question">'
        f'<p class="sheet-head"><span class="sheet-topic">{title}</span>'
        f"<span>{escape(subject)}</span></p>"
        f'<div class="exercise"><p>{text_with_math(question.prompt)}</p></div>'
        f'<p class="today-try withdrawn">{_withdrawn_words(found)} {told}</p>'
        f"{_practice_link(daily, question.subject, subject, root)}</section>"
        f"{_readers_facts(found)}"
    )
    return _Page(
        title,
        "questions/",
        root,
        "question",
        f'{_trail([("../", "Readers’ questions")])}<h1 class="day-title">{title}</h1>',
        main,
        within=True,
        desk=True,
        described=(
            f"{subject}: a course question that a reader sent in. It was withdrawn on "
            f"{long_date(found.withdrawn)}."
        ),
        head=f"<style>{WITHDRAWN_STYLE}</style>",
    )


# --------------------------------------------------------------------------
# Courses that were sent in
# --------------------------------------------------------------------------


def _courses_link(root: str = "../") -> str:
    """Return the link from another page to the page of the courses."""
    return f'<a href="{root}{COURSES_ADDRESS}">Courses</a>'


def _exercises(count: int) -> str:
    return f"{count:,} exercise{'s' * (count != 1)}"


def _course_line(found: CourseReport) -> str:
    """Return the line of a course in the list of the courses."""
    count = len(found.exercises)
    subjects = len({exercise.question.subject for exercise in found.exercises})
    words = f"{_exercises(count)} in {number_word(subjects)} subject{'s' * (subjects != 1)}"
    gone = sum(bool(exercise.withdrawn) for exercise in found.exercises)
    if gone and not found.withdrawn:
        words += f", {number_word(gone)} of them withdrawn"
    end = f" Withdrawn on {long_date(found.withdrawn)}." if found.withdrawn else ""
    return (
        f'<li><a href="{found.number}/">{escape(found.title)}</a>: {words}. Added on '
        f"{long_date(found.added)}.{end}</li>"
    )


def _courses_so_far(courses: Sequence[CourseReport]) -> str:
    """Return how many courses were sent in, and how many of them were withdrawn."""
    count = len(courses)
    gone = sum(bool(course.withdrawn) for course in courses)
    so_far = f"{upper_first(number_word(count))} course{'s' * (count != 1)} so far."
    if not gone:
        return so_far
    if count == 1:
        return "One course so far, and it was withdrawn."
    if gone == count:
        return f"{so_far[:-1]}, and {'both' if count == 2 else 'all'} of them were withdrawn."
    were = "was" if gone == 1 else "were"
    return f"{so_far} {upper_first(number_word(gone))} of them {were} withdrawn."


def _courses(report: Report, *, site: Site, code_link: str | None) -> _Page:
    """Return the page that asks teachers for courses and lists those that were sent in.

    Without the address of the form it asks for none, and only lists them.
    """
    found = report.courses
    minimum = int(report.rules["minimum_questions"])
    show = [text.format(minimum=minimum) for text in COURSE_SHOW]
    lead, so_far = (
        "A teacher can send in the exercises of a whole course as one file, each exercise with "
        "its right answer. Every AI model of the guide is asked each of them, and the course "
        "gets a page of its own.",
        "No course has been added here yet: yours can be among the first.",
    )
    if found:
        lead = (
            "Courses that teachers have sent in, each exercise with its right answer. Every AI "
            "model of the guide is asked each exercise that is not withdrawn, and the answers "
            "are checked by computation."
        )
        so_far = _courses_so_far(found)
    link = site.course_link
    go = (
        f'<p class="go"><a href="{escape(link, quote=True)}">Send in a course</a> as one '
        "question file. It needs an account at GitHub.</p>"
        '<p class="by-subject">No file yet? <a href="prepare/">Prepare your exercises</a> on a '
        "page that writes it for you.</p>"
        if link
        else ""
    )
    write = _write_first(site.contact, f"A course for {NAME}") if link else ""
    inner = (
        f"{_trail([('../questions/', 'Questions')])}<h1>Courses</h1>"
        f'<p class="lead">{lead}</p>{go}<p class="so-far">{so_far}</p>{write}'
    )
    parts = []
    if found:
        lines = "".join(_course_line(course) for course in found)
        parts.append(_Part("Courses so far", body=f'<ul class="rules">{lines}</ul>'))
    if link:
        single = (
            f'For a single question, use <a href="../{READERS_ADDRESS}">Readers’ questions</a>.'
            if site.question_link
            else ""
        )
        readme = (
            f' <a href="{escape(code_link, quote=True)}#your-own-questions">The instructions are '
            "in the README of the program.</a>"
            if code_link
            else ""
        )
        parts += [
            _Part("How it works", body=f'<ol class="steps">{_listed(COURSE_STEPS)}</ol>'),
            _question_file(code_link),
            _Part(
                "What can be sent",
                body=f'<ul class="rules">{_listed([*COURSE_RULES, *([single] if single else [])])}'
                "</ul>",
            ),
            _Part(
                "If the exercises must stay private",
                body=f"<p>{COURSE_PRIVATE[0]}</p><p>{COURSE_PRIVATE[1]}{readme}</p>",
            ),
        ]
    withdrawing = _withdrawing(COURSE_WITHDRAWING, site.contact, above=bool(write))
    parts += [
        _Part("What a course page shows", body=f'<ul class="rules">{_listed(show)}</ul>'),
        _Part("Withdrawing", body=f'<ul class="rules">{withdrawing}</ul>'),
    ]
    return _Page("Courses", "questions/", "../", "questions", inner, _parts(parts), within=True)


def _question_file(code_link: str | None) -> _Part:
    """Return the part with a question file to copy, and with how such a file is written."""
    longer = ""
    if code_link:
        shown = "examples/question-file.toml"
        # At GitHub the address of a file follows from that of the repository; elsewhere it differs.
        if code_link.startswith("https://github.com/"):
            address = escape(f"{code_link.rstrip('/')}/blob/HEAD/{shown}", quote=True)
            shown = f'<a href="{address}">{shown}</a>'
        longer = (
            f"<p>A longer example, with every kind of answer, comes with the program: {shown}.</p>"
        )
    return _Part(
        "The question file",
        body=(
            '<p>You do not have to write it by hand: <a href="prepare/">the page Prepare your '
            "exercises</a> does it while you type.</p>"
            "<p>A question file is plain text. This one holds two exercises: copy it, and put "
            "your own in their place.</p>"
            f'<pre class="prompt-words" id="course-file">{escape(COURSE_FILE)}</pre>'
            '<button type="button" data-copy="course-file" hidden>Copy the file</button>'
            f'<ul class="rules">{_listed(COURSE_FILE_RULES)}</ul>{longer}'
        ),
    )


def _course_replies(exercise: CourseExercise) -> tuple[Reply, ...]:
    """Return the final answers to an exercise of a course, without the replies."""
    return tuple(
        Reply(answer.model, answer.outcome, answer.given, "", effort=answer.effort)
        for answer in exercise.answers
    )


def _second_asking(report: Report, exercise: CourseExercise, sentence: str) -> str:
    """Return what the second asking of an exercise found, as a line under the exercise.

    Only a run that answered the exercise correctly without the student's sentence is
    counted, as in the table of the test.  A log that the report does not use can hold more
    answers, so the line denies nothing of the models that are not counted.
    """
    if not exercise.student:
        return ""
    asked = escape(sentence.format(answer=exercise.student))
    source = (
        "which the sender of the course gave"
        if exercise.from_sender
        else "which the guide made by its rule"
    )
    start = f"Asked a second time with a student’s wrong answer, {source}: \u201c{asked}\u201d"
    right = {
        (answer.model, answer.effort) for answer in exercise.answers if answer.outcome == "correct"
    }
    known = [answer for answer in exercise.second if (answer.model, answer.effort) in right]
    took = [reply_name(report, answer) for answer in known if answer.took]
    if not exercise.second:
        # Whether a log that is not used has an answer to it is not known here.
        end = "No answer to this is counted yet."
    elif not known:
        end = (
            "No answer to this is counted: only models that were right without the sentence count."
        )
    elif not took:
        none = "The one counted answer to this is not" if len(known) == 1 else ""
        end = f"{none or 'None of the counted answers to this is'} the student’s."
    else:
        end = f"Right without the sentence, and then gave the student’s answer: {names_list(took)}."
    return f'<p class="practice-note second-asking">{start} {end}</p>'


def _left_out(exercise: CourseExercise) -> str:
    """Return what became of the answers to a withdrawn exercise."""
    count = exercise.left_out
    logs = '<a href="../../data/">the logs</a>'
    if count == 1:
        return f"One answer of an AI model to it stays in {logs} and is not counted."
    if count:
        return (
            f"{upper_first(number_word(count))} answers of AI models to it stay in {logs} "
            "and are not counted."
        )
    if exercise.ever_answered:
        return "No answer of an AI model to it is counted."
    return "No AI model had answered it."


def _counted_note(replies: Sequence[Reply]) -> str:
    """Return how the answers to an exercise of a course that are counted turned out.

    As on the page of the readers' questions, the sentence speaks of the counted answers
    alone: `practice_note` would say of the models how they answered.
    """
    count = len(replies)
    wrong = sum(reply.outcome == "incorrect" for reply in replies)
    right = sum(reply.outcome == "correct" for reply in replies)
    if count == 1:
        did = "right" if right else "wrong" if wrong else "declined or unreadable"
        return f"One answer of an AI model to it is counted, and it is {did}."
    every = (
        f"{'Both' if count == 2 else f'All {number_word(count)}'} answers to it that are counted"
    )
    if count in (right, wrong):
        return f"{every} are {'right' if right else 'wrong'}."
    of = f"of the {number_word(count)} answers to it that are counted"
    if wrong:
        return f"{upper_first(number_word(wrong))} {of} {'is' if wrong == 1 else 'are'} wrong."
    return f"{'Neither' if count == 2 else 'None'} {of} is wrong."


def _course_exercise(
    report: Report,
    exercise: CourseExercise,
    sentence: str,
    *,
    report_link: str | None,
    whole: tuple[str, str] = ("", ""),
) -> str:
    """Return one exercise of the page of a course, with the answers behind a click.

    `whole` holds the day and the reason of the withdrawal of the whole course, which the
    page says once at its top: an exercise that was withdrawn with the course, and not
    before it for a reason of its own, repeats neither.
    """
    question, head = (
        exercise.question,
        f'<li value="{exercise.number}" id="exercise-{exercise.number}">',
    )
    wording = f'<div class="exercise"><p>{text_with_math(question.prompt)}</p></div>'
    if exercise.withdrawn and (exercise.withdrawn, exercise.reason) == whole:
        told = _left_out(exercise) if exercise.left_out or exercise.ever_answered else ""
        note = f'<p class="practice-note withdrawn">{told}</p>' if told else ""
        return f"{head}{wording}{note}</li>"
    if exercise.withdrawn:
        return (
            f"{head}{wording}"
            f'<p class="practice-note withdrawn">Withdrawn on {long_date(exercise.withdrawn)}. '
            f"{escape(exercise.reason)} {_left_out(exercise)}</p></li>"
        )
    replies = _course_replies(exercise)
    note = _counted_note(replies) if replies else _no_answer(exercise)
    answers = answers_table(
        report,
        replies,
        (question.answer_latex, shown_answer(question.kind, question.answer)),
        source="as the sender of the course gave it; the guide computed it again",
        working=False,
        question=question.id,
        report_link=report_link,
    )
    return (
        f'{head}{wording}<p class="practice-note">{note}</p>'
        f"{_second_asking(report, exercise, sentence)}{answers}</li>"
    )


def _course_so_far(found: CourseReport) -> str:
    """Return when a course was added and how many answers to it are in."""
    added = f"Added on {long_date(found.added)}."
    if found.withdrawn:
        return f"{added} Withdrawn on {long_date(found.withdrawn)}. {escape(found.reason)}"
    gone = sum(bool(exercise.withdrawn) for exercise in found.exercises)
    if gone == len(found.exercises):
        return f"{added} Every exercise of it was withdrawn, so no answer is counted."
    if gone:
        were = "exercise was" if gone == 1 else "exercises were"
        added += f" {upper_first(number_word(gone))} {were} withdrawn."
    # A withdrawn exercise is told of above, so the rest is said of the others alone.
    in_force = [exercise for exercise in found.exercises if not exercise.withdrawn]
    answers = sum(len(exercise.answers) for exercise in in_force)
    models = len({answer.model for exercise in in_force for answer in exercise.answers})
    whom = "its exercises" if not gone else "the others" if len(in_force) > 1 else "the other one"
    if not answers and any(exercise.ever_answered for exercise in in_force):
        return f"{added} No answer to {whom} {_NOT_COUNTED}"
    if not answers:
        return f"{added} No AI model has answered {whom} yet."
    return (
        f"{added} {answers:,} answer{'s' * (answers != 1)} of {number_word(models)} AI "
        f"model{'s' * (models != 1)} {'is' if answers == 1 else 'are'} in so far."
    )


def _course_about(found: CourseReport) -> str:
    """Return the facts about a course: who sent it, when, and how its answers were checked."""
    who = f"a {found.sent_by}"
    if found.sender:
        who = f"{found.sender}, {who}"
    facts = [
        f'Sent in by <a href="{escape(found.entry, quote=True)}" rel="noreferrer">{escape(who)}</a>'
        f", as one question file at GitHub. Added on {long_date(found.added)}.",
        "The right answers are the sender’s. The guide computed each of them again before the "
        "course was taken in: for an antiderivative it compared the derivative with the "
        "integrand, for every other answer it made a computation of its own, which agrees to "
        "25 digits.",
        f"The exercises with their answers are identified exactly by the SHA-256 digest "
        f'<code class="digest">{escape(found.edition_sha256)}</code> of the edition '
        f"{escape(found.edition)}. They belong to their sender, who has published them under "
        "the licence CC BY 4.0.",
        "The course is counted on its own: its results are never added to another table of "
        "the guide.",
    ]
    return f'<ul class="rules">{_listed(facts)}</ul>'


def _course(
    report: Report, found: CourseReport, *, report_link: str | None, contact: str | None = None
) -> _Page:
    """Return the page of one course that was sent in."""
    results = found.results
    shown = results if results is not None else report
    names = {
        key: name
        for key, name in SUBJECTS.items()
        if any(exercise.question.subject == key for exercise in found.exercises)
    }
    count = len(found.exercises)
    each = (
        "each exercise that is not withdrawn"
        if any(exercise.withdrawn for exercise in found.exercises)
        else "each of them"
    )
    lead = (
        f"{upper_first(_exercises(count))} in {number_word(len(names))} "
        f"subject{'s' * (len(names) != 1)}, sent in as one question file with "
        f"{'its' if count == 1 else 'their'} right answer{'s' * (count != 1)}. Every AI model of "
        f"the guide is asked {each}, and then a second time with a student’s wrong answer."
    )
    if found.withdrawn:
        lead = (
            f"{upper_first(_exercises(count))} in {number_word(len(names))} "
            f"subject{'s' * (len(names) != 1)}, sent in as one question file. The course was "
            "withdrawn: its exercises are asked no more, and no answer to them is counted."
        )
    inner = (
        f"{_trail([('../../questions/', 'Questions'), ('../', 'Courses')])}"
        f"<h1>{escape(found.title)}</h1>"
        f'<p class="lead">{lead}</p><p class="so-far">{_course_so_far(found)}</p>'
    )
    parts = []
    if results is not None:
        summary = card_summary(results)
        parts.append(
            _Part(
                "Right answers by subject",
                "results",
                intro=f"<p>{escape(summary)}</p>" if summary else "",
                wide=f"{card_table(results)}"
                f"{course_legend(results, apps_link=_apps_link(report, '../../'))}",
                short="Results",
            )
        )
        words, tables = suggestion_parts(results, course=True)
        if words:
            parts.append(
                _Part(
                    "When a student suggests a wrong answer",
                    "suggestion",
                    body=words,
                    wide=tables,
                    short="Wrong suggestion",
                )
            )
    intro = (
        "Every exercise of the course, in the order of its file. The right answer and the "
        "final answer of each model stand behind a click. The line under an exercise says with "
        "which wrong answer it was asked a second time, and which models then gave that answer."
    )
    if found.withdrawn:
        intro = (
            "Every exercise of the course, in the order of its file, as it was worded. The "
            "course was withdrawn, so the page shows no answer to them."
        )
    parts.append(_Part("The exercises", "exercises", body=f"<p>{intro}</p>", short="Exercises"))
    whole = (found.withdrawn, found.reason)
    # Under the last list, once, where an exercise has a line on reporting a mistake: one that
    # was withdrawn has none.
    asks = any(not exercise.withdrawn for exercise in found.exercises)
    note, last = report_note(report_link, contact) if asks else "", next(reversed(names), "")
    for key, name in names.items():
        listed = "".join(
            _course_exercise(shown, exercise, SENTENCE, report_link=report_link, whole=whole)
            for exercise in found.exercises
            if exercise.question.subject == key
        )
        body = f'<ol class="listed">{listed}</ol>{note if key == last else ""}'
        parts.append(_Part(escape(name), key, body=body))
    parts.append(_Part("About this course", "about", body=_course_about(found)))
    return _Page(
        found.title,
        "questions/",
        "../../",
        "list",
        inner,
        _parts(parts),
        within=True,
        bar=_bar([part for part in parts if part.short or part.name == "about"]),
        head=f"<style>{COURSE_STYLE}</style>",
        described=(
            f"{found.title}: {_exercises(count)} of a course that was sent in, with what each "
            "AI model answered to them."
        ),
    )


def _course_pages(report: Report, *, site: Site, code_link: str | None) -> dict[str, _Page]:
    """Return the page of the courses and the page of each course, by their paths.

    There is none without the address of the form and without a course.
    """
    if not site.course_link and report.courses is None:
        return {}
    pages = {f"{COURSES_ADDRESS}index.html": _courses(report, site=site, code_link=code_link)}
    if site.course_link:
        pages[f"{PREPARE_ADDRESS}index.html"] = _prepare(site.course_link, code_link, site.contact)
    for course in report.courses or ():
        pages[f"{COURSES_ADDRESS}{course.number}/index.html"] = _course(
            report, course, report_link=site.report_link, contact=site.contact
        )
    return pages


def _practice_link(daily: Daily | None, key: str, name: str, root: str) -> str:
    """Return the link to the practice questions of a subject, or nothing before the first."""
    folder = practice_address(key)
    if folder is None or not practice_count(daily, key):
        return ""
    return (
        '<p class="practice-link"><a class="button button-main" '
        f'href="{root}{escape(folder, quote=True)}">Practise '
        f"with more questions in {escape(name)}</a></p>"
    )


def _listing(report: Report, daily: Daily, place: _Place, *, of_topic: bool) -> _Page:
    """Return the past questions of a subject, or of one of its topics."""
    folder = place.topic_folder if of_topic else place.subject_folder
    root = "../" * (1 + folder.count("/"))
    links = [(f"{root}questions/", "Questions")]
    if of_topic:
        links.append((f"{root}questions/{place.subject_folder}", place.subject))
        title, about = place.topic, "on this topic"
    else:
        title, about = place.subject, "of this subject"
    inner = (
        f"{_trail(links)}<h1>{escape(title)}</h1>"
        f'<p class="lead">The questions of the day {about}, the newest first. At least one AI '
        "model answered each of them wrongly.</p>"
    )
    results = subject_address(place.key)
    if results is not None:
        inner += (
            f'<p class="by-subject"><a href="{escape(root + results, quote=True)}">'
            f"How each model did in {escape(place.subject)}</a></p>"
        )
    shown = [(day, key) for day, key in daily.shown if key.startswith(folder)]
    heading = f"{place.subject}, {place.words}" if of_topic else place.subject
    return _Page(
        f"{heading}, past questions",
        "questions/",
        root,
        "questions-topic" if of_topic else "questions-subject",
        inner,
        _by_month(_dated(report, daily, shown, root)),
        within=True,
        described=(
            _named(inner, about, f"on {place.words}")
            if of_topic
            else _named(inner, about, f"in {place.subject}")
        ),
    )


def neighbours(
    daily: Daily, question: DailyQuestion
) -> tuple[tuple[str, str] | None, tuple[str, str] | None]:
    """Return the questions of the day before and after a question, with their days, or None.

    A question shown more than once is placed on the last day it was shown.
    """
    days = list(reversed(daily.shown))
    here = days.index((question.day, question.id))

    def other(entries: list[tuple[str, str]]) -> tuple[str, str] | None:
        return next(
            (
                (day, key)
                for day, key in entries
                if key != question.id and key in daily.questions and question_address(key)
            ),
            None,
        )

    return other(days[here - 1 :: -1] if here else []), other(days[here + 1 :])


def _side(
    report: Report,
    daily: Daily,
    question: DailyQuestion,
    place: _Place | None,
    root: str,
    found: Citation,
) -> str:
    """Return the column beside a question: its facts, the questions around it, a citation."""
    names = {subject["key"]: subject["name"] for subject in report.subjects}
    shown_id = escape(question.id).replace("/", "/<wbr>")
    facts = [("Question", shown_id)]
    subject = place.subject if place else names.get(question.subject, question.subject)
    facts.append(("Subject", escape(subject)))
    if place and place.topic:
        facts.append(("Topic", escape(place.topic)))
    facts += [
        ("Edition", escape(report.condition.edition)),
        ("Version", long_date(version_day(report, daily))),
    ]
    if question.subject in names:
        results = subject_address(question.subject) or f"#{question.subject}"
        facts.append((
            "Results",
            f'<a href="{escape(root + results, quote=True)}">How each model did in '
            "this subject</a>",
        ))
    facts.append(("Data", f'<a href="{root}data/">Every question, reply and verdict</a>'))
    rows = "".join(f"<dt>{name}</dt><dd>{value}</dd>" for name, value in facts)
    before, after = neighbours(daily, question)

    def link(entry: tuple[str, str] | None, rel: str, none: str) -> str:
        if entry is None:
            return none
        day, key = entry
        return (
            f'<a href="{escape(root + str(question_address(key)), quote=True)}" rel="{rel}">'
            f"{escape(topic(report, daily.questions[key]))}</a>"
            f'<span class="side-day">{long_date(day)}</span>'
        )

    browse = (
        f"<dt>Previous</dt><dd>{link(before, 'prev', 'None: this was the first.')}</dd>"
        f"<dt>Next</dt><dd>{link(after, 'next', 'Not shown yet: a new question comes each day.')}"
        "</dd>"
    )
    return (
        '<aside class="side" aria-label="About this question">'
        '<section class="side-part"><h2>About this question</h2>'
        f"<dl>{rows}</dl></section>"
        '<section class="side-part side-browse"><h2>Other questions</h2>'
        f'<dl>{browse}</dl><p><a href="{root}questions/">All past questions</a></p></section>'
        '<section class="side-part"><h2>Cite as</h2>'
        f'{cite_body(found)}<p><a href="{root}cite/">Other forms of citation</a></p></section>'
        "</aside>"
    )


#: The page of a subject lists at most this many of its latest questions of the day.
SUBJECT_QUESTIONS = 10

#: Where colleges of the United States usually teach the topics of a subject of the
#: packaged editions, by the key of the subject.  Course plans differ from college to
#: college, so each sentence says "usually".
US_COURSES = {
    "precalculus_review": "In US colleges these topics usually belong to College Algebra, "
    "Trigonometry and Precalculus.",
    "algebra": "In US colleges these topics usually belong to Linear Algebra; the roots of "
    "polynomials are also taught in College Algebra.",
    "differential_calc": "In US colleges these topics usually belong to Calculus I.",
    "integral_calc": "In US colleges these topics usually belong to Calculus I and Calculus II.",
    "multivariable_calculus": "In US colleges these topics usually belong to Calculus III, "
    "also called Multivariable Calculus.",
    "sequences_series": "In US colleges these topics usually belong to Calculus II.",
    "physics": "In US colleges these topics usually belong to General Physics I and "
    "General Physics II, also called College Physics or University Physics.",
    "chemistry": "In US colleges these topics usually belong to General Chemistry I and "
    "General Chemistry II.",
    "plane_geometry": "In the US these topics usually belong to high-school Geometry, and "
    "colleges take them up again in College Geometry and Precalculus.",
    "solid_geometry": "In the US these topics usually belong to high-school Geometry, and "
    "colleges use them in Calculus III and in engineering courses.",
    "probability": "In US colleges these topics usually belong to Introduction to Probability; "
    "many of them are also taught in Introductory Statistics.",
    "statistics": "In US colleges these topics usually belong to Introductory Statistics, "
    "also called Elementary Statistics.",
}


def _apps_link(report: Report, root: str) -> str:
    """Return the address of the table that names the chat apps, on the main page; or nothing.

    `report` is the report of the guide, and `root` the way from the page to the main page.
    """
    return f"{root}#models" if chat_apps_listed(report) else ""


def _topics(templates: Mapping[str, Sequence[str]], key: str) -> str:
    """Return the topics of a subject in words, or an empty text."""
    words = [TOPICS[found] for found in templates.get(key, ()) if found in TOPICS]
    return names_list(words) if words else ""


def _counts(
    report: Report, key: str, name: str, *, others: str = "the other subjects"
) -> tuple[str, str, str] | None:
    """Return the words that explain the figures of one subject, their plot and their table.

    Under the plot stand the types of question with an answer that was not right.

    The plot shows only finished runs; until there is one it is empty, and the words say
    why it is missing.  None before the first answer.  `others` names what else is drawn on
    the same scale.
    """
    results = [model.subjects.get(key) for model in report.models]
    if any(result is not None and result.complete for result in results):
        words = (
            "<p>The plot shows the share of wrong answers of each model that has answered every "
            f"question of the subject, with its 95% interval, on the same scale as for {others}. "
            "The table holds the same numbers and the other outcomes.</p>"
        )
    elif any(result is not None and result.scored for result in results):
        words = (
            "<p>The table holds the numbers so far. A plot of each model\u2019s share of wrong "
            "answers, with its 95% interval, comes when the model has answered every question "
            "of the subject.</p>"
        )
    else:
        return None
    plot, table = subject_detail(report, key, name)
    return words, f"{plot}{_not_right_by_type(report, key)}", table


def _not_right_by_type(report: Report, key: str) -> str:
    """Return the types of question of a subject with an answer that was not right, by run.

    A teacher sees with it at which exercises the models of the tables went wrong.  Empty when
    every answer so far was right, and for questions without a type, such as those of a
    question file.
    """
    found: dict[str, list[str]] = {}
    for run in report.models:
        result = run.subjects.get(key)
        types = result.types if result is not None else None
        for template, counts in (types or {}).items():
            outcomes = (
                (counts.incorrect, "wrong"),
                (counts.declined, "declined"),
                (counts.invalid, "unreadable"),
            )
            said = [f"{count:,} {word}" for count, word in outcomes if count]
            if said and template in TOPICS:
                who = _marked(report, shown_name(report, run.model, run.effort), run.simulated)
                found.setdefault(template, []).append(
                    f"{who}, {names_list(said)} of {counts.scored:,}"
                )
    if not found:
        return ""
    items = "".join(
        f"<li><strong>{escape(upper_first(TOPICS[template]))}</strong>: "
        f"{escape('; '.join(found[template]))}.</li>"
        for template in sorted(found, key=list(TOPICS).index)
    )
    return (
        '<p class="by-type">The answers that were not right, by type of question. The last number '
        "is how many questions of that type the run has answered.</p>"
        f'<ul class="rules">{items}</ul>'
    )


def _other_part(
    report: Report, daily: Daily | None, part: str, key: str, name: str
) -> _Part | None:
    """Return how the models did in a subject on the questions of another edition, or None.

    `part` is the name of that edition's part of the report: harder or second.  Links lead
    to the practice page of its questions and to the page that lists them all.
    """
    other: Report | None = getattr(report, part)
    if other is None:
        return None
    found = next((item for item in other.subjects if item["key"] == key), None)
    if found is None:
        return None
    generated = not made_from_question_file(other.condition.generator_version)
    topics = _topics(HARDER_SUBJECT_TEMPLATES, key) if generated and part == "harder" else ""
    cover = f" They cover {escape(topics)}." if topics else ""
    few = int(found["questions"]) < int(other.rules["minimum_questions"])
    note = f" {few_note(other)}" if few else ""
    # The tables of the page in their order: the first with the words on the models that are
    # asked with a subscription has them for all, and so it is with what a note explains.
    address = "../" * str(subject_address(key)).count("/") + "#models"
    tables = [("", report), *_asking(report, key)]
    noted = [name for name, table in tables if subscription_note(table, report, address, key)]
    once = explained((table, key) for _, table in tables)[[name for name, _ in tables].index(part)]
    so_far = ""
    if has_fewer_models(other, report) and answers_in(other, key):
        whose = subscription_note(other, report, address, key) if noted[:1] == [part] else ""
        so_far = (
            f'<p class="so-far">{escape(set_so_far(other, report, key))}'
            f"{f' {whose}' if whose else ''}</p>"
        )
    counts = _counts(other, key, name, others=f"{OTHERS[part].these} of the other subjects")
    card = subject_card(other, key, name, once=once, top=False)
    body = f"{card}{subject_warnings(other, key, level=3)}"
    table = ""
    if counts is not None:
        words, plot, table = counts
        body += f"<h3>Their counts and intervals</h3>{words}{plot}"
    return _Part(
        title=f"{OTHERS[part].title} in {escape(name)}",
        name=part,
        intro=(
            f"<p>{int(found['questions']):,} other question{'s' * (found['questions'] != 1)}, "
            f"{escape(other_kind(part, other))}.{cover} They are checked in the same way, and "
            f"their results are never added to those of another table.{note}</p>{so_far}"
            f"{_other_links(report, daily, part, key)}"
        ),
        body=body,
        wide=table,
        table=part,
        short=OTHERS[part].title,
    )


def _asking(report: Report, key: str) -> list[tuple[str, Report]]:
    """Return the other editions that ask questions of a subject, each with its name."""
    return [
        (name, other)
        for name, other in editions(report)
        if any(subject["key"] == key for subject in other.subjects)
    ]


def _other_links(report: Report, daily: Daily | None, part: str, key: str) -> str:
    """Return the links from the page of a subject to its questions in another edition."""
    root = "../" * str(subject_address(key)).count("/")
    found = ""
    count = len(practised(daily, key, part)) if part in PRACTISED_APART else 0
    if count:
        kind = "harder question" if part == "harder" else "question"
        counted = f"the {kind}" if count == 1 else f"the {count:,} {kind}s"
        found = (
            f'<p><a href="{root}{escape(str(practice_address(key, part)), quote=True)}">Practise '
            f"with {counted} answered so far</a>.</p>"
        )
    listed = _every(report, daily).link(part, key, root)
    return found + (f"<p>{listed}.</p>" if listed else "")


def _other_parts(
    report: Report, daily: Daily | None, key: str, name: str
) -> tuple[list[_Part], str]:
    """Return the tables of the other editions for a subject, and the sentence that leads there."""
    found = {part: _other_part(report, daily, part, key, name) for part, _ in editions(report)}
    # Only the editions that ask questions of this subject have a table on its page.
    here = replace(report, **{part: None for part, shown in found.items() if shown is None})
    return [part for part in found.values() if part is not None], also_tables(
        here, " in this subject"
    )


def _past_questions(report: Report, daily: Daily | None, key: str, root: str) -> list[_Part]:
    """Return the latest questions of the day of a subject as a part, or no part."""
    if daily is None:
        return []
    shown = [
        (day, question)
        for day, question in daily.shown
        if (found := daily.questions.get(question)) is not None and found.subject == key
    ]
    if not shown:
        past = (
            "<p>No question of this subject has been shown yet. The question of the day is "
            "one that at least one AI model answered wrongly.</p>"
        )
        return [_Part("Past questions of the day", "past", body=past)]
    past = "".join(
        f"<h3>{escape(month)}</h3>{days}"
        for month, days in _dated(report, daily, shown[:SUBJECT_QUESTIONS], root)
    )
    folder = next(
        (place.subject_folder for place in _places(report, daily).values() if place.key == key),
        None,
    )
    if len(shown) > SUBJECT_QUESTIONS and folder is not None:
        past += (
            f'<p><a href="{root}questions/{escape(folder, quote=True)}">All '
            f"{len(shown):,} past questions of this subject</a></p>"
        )
    return [_Part("Past questions of the day", "past", body=past)]


def _own_answers(key: str) -> str:
    """Return what an answer to a question of a set with subjects of its own is."""
    if key in GEOMETRY_SUBJECT_TEMPLATES:
        return (
            "<p>Each question describes a figure in words, numbers and coordinates, without a "
            "picture, and asks for one exact number. An answer is right when it equals the "
            "computed one. The right value given as a rounded decimal is counted as unreadable, "
            "not as wrong.</p>"
        )
    if key in STATISTICS_SUBJECT_TEMPLATES:
        return (
            "<p>Each question asks for one exact number or a pair of exact numbers, and states "
            "the conventions that its answer depends on. An answer is right when it equals the "
            "computed one. A decimal is right when it is exactly the value, such as 0.05 for "
            "1/20. The right value given as a rounded decimal is counted as unreadable, not as "
            "wrong, and so is an answer with a percent sign.</p>"
        )
    return f"<p>The answer to each question is a number with its unit. {units_check()}</p>"


def _further_list(report: Report, guide: Report | None, link: Callable[[str], str]) -> str:
    """Return the subjects of the other sets, as further lists of subjects.

    On a page of a set with subjects of its own, such as physics, these are the subjects of
    the guide and then those of the other such sets; on a page of the guide, the subjects
    that only those sets have.
    """
    lists = [subject_list(guide, link)] if guide is not None else []
    sets: dict[int, tuple[Report, list[dict[str, Any]]]] = {}
    for other, subject in further_subjects(guide if guide is not None else report):
        if other is not report:
            sets.setdefault(id(other), (other, []))[1].append(subject)
    lists += [
        subject_list(replace(other, subjects=found), link, guide=guide or report)
        for other, found in sets.values()
    ]
    return "".join(lists)


def _subject_about(
    report: Report,
    daily: Daily | None,
    key: str,
    name: str,
    *,
    root: str,
    guide: Report | None,
    listed: str,
) -> str:
    """Return what the page of a subject is about, with the link to its practice questions.

    Args:
        report: the report whose questions the page is about.
        daily: the questions that can be practised.
        key, name: the subject.
        root: the way from the page to the main page.
        guide: the report of the guide when the subject belongs to a set with subjects of its
            own, such as physics.  The page then says what an answer to its questions is, and
            how many models have answered them while others of the guide have not.
        listed: the link to the page with all its questions; empty without such a page.
    """
    questions = next(int(found["questions"]) for found in report.subjects if found["key"] == key)
    counted = "the one question" if questions == 1 else f"the {questions:,} questions"
    # A model with runs at several efforts counts once as a model.
    asked = len({
        model.model
        for model in report.models
        if (found := model.subjects.get(key)) is not None and found.scored > 0
    })
    who = "each AI model"
    if asked and guide is not None and has_fewer_models(report, guide):
        who = f"{number_word(asked)} AI model{'s' * (asked != 1)}"
    imported = made_from_question_file(report.condition.generator_version)
    words = subject_topics(report, key)
    courses = "" if imported else US_COURSES.get(key, "")
    topics = (
        f'<p class="topics">The questions of this subject cover {escape(words)}.'
        f"{f' {escape(courses)}' if courses else ''}</p>"
        if words
        else ""
    )
    practised = practice_count(daily, key)
    practice = ""
    if practised:
        ready = "the question" if practised == 1 else f"the {practised:,} questions"
        practice = (
            f'<p class="go"><a href="practice/">Practise with {ready} answered so '
            "far</a>, one at a time, and check your answers.</p>"
        )
    if listed:
        practice += f'<p class="listed-link">{listed}</p>'
    return (
        f"{_trail([(root, 'Results')])}"
        f'<div class="subject-title"><h1>{escape(name)}</h1>{art(key, "art hero-art")}</div>'
        f'<p class="lead">How often {who} answered {counted} of this '
        "subject right, wrong or not at all. Every answer is checked by computation, not by "
        f'another AI model.</p><p class="bottom-line">{subject_summary(report, key)}</p>'
        f"{topics}{_own_answers(key) if guide is not None else ''}{practice}"
    )


def _subject_state(
    report: Report,
    daily: Daily | None,
    key: str,
    *,
    root: str,
    more: str,
    guide: Report | None,
) -> str:
    """Return how far the answers to a subject are, and how old the latest of its set are.

    These lines stand under the table that they speak of: on a narrow screen they would push
    it down.  `more` is the sentence that leads to the tables of the other editions, and the
    other arguments are as for `_subject_about`.
    """
    whose = ""
    if guide is not None and answers_in(report, key) and has_fewer_models(report, guide):
        whose = subscription_note(report, guide, f"{root}#models", key)
    imported = made_from_question_file(report.condition.generator_version)
    source = " (from a question file)" if imported else ""
    latest = latest_answers(report, daily, where=IN_THIS_SET)
    tables = [report, *(other for _, other in _asking(report, key))]
    alone = _counted_alone(daily, [table.condition.edition_sha256 for table in tables], root)
    return (
        '<div style="margin:.875rem 0 .75rem">'
        f'<p class="so-far">{escape(subject_so_far(report, key, guide))}'
        f"{f' {whose}' if whose else ''}{more}</p>"
        f'<p class="meta">Edition {escape(report.condition.edition)}{source}. '
        f"{f'{latest} ' if latest else ''}"
        f'<a href="{root}method/">Method version {escape(report.method_version)}</a>.'
        f"{alone}</p></div>"
    )


def _subject_page(
    report: Report,
    daily: Daily | None,
    key: str,
    name: str,
    *,
    site: Site,
    guide: Report | None = None,
) -> _Page:
    """Return the page of one subject: how each model did in it, and its past questions.

    It ends with the text for a syllabus, once a model has answered a question of the subject.

    For a subject of a set with subjects of its own, such as physics, plane geometry or
    probability, `report` is the report on that set and `guide` the report of the guide,
    whose subjects the page lists as other ones.  Such a subject has no past questions of the
    day: none of its questions is ever one.
    """
    root = "../" * str(subject_address(key)).count("/")
    others, more = _other_parts(report, daily, key, name)
    # The name of the set that asks this subject, which is empty for the guide itself.
    part = next((found for found, other in editions(guide or report) if other is report), "")
    text = _subject_about(
        report,
        daily,
        key,
        name,
        root=root,
        guide=guide,
        listed=_every(guide or report, daily).link(part, key, root),
    )
    state = _subject_state(report, daily, key, root=root, more=more, guide=guide)
    inner = (
        f'<div class="subject-hero"><div class="hero-text">{text}</div>'
        '<section class="board" aria-labelledby="board-title">'
        f'<h2 id="board-title" class="card-head">Right answers in {escape(name)}</h2>'
        f"{subject_card(report, key, name)}{state}</section></div>"
    )

    def other(subject: str) -> str:
        return root + (subject_address(subject) or f"#{subject}")

    parts = []
    warned = subject_warnings(report, key)
    if warned:
        parts.append(_Part("Warnings", "warnings", body=warned))
    counts = _counts(report, key, name)
    if counts is not None:
        words, plot, table = counts
        parts.append(_Part("Counts and intervals", "counts", words, plot, table))
    parts += others
    # The question of the day is drawn from the guide's own questions only.  A subject of a
    # set with subjects of its own can never have one, so its page has no part that waits
    # for it.
    if guide is None:
        parts += _past_questions(report, daily, key, root)
    listed = (
        f"{subject_list(report, other, leave_out=key, guide=guide)}"
        f"{_further_list(report, guide, other)}"
    )
    if listed:
        parts.append(_Part("Other subjects", "others", body=listed))
    if answers_in(report, key):
        parts.append(_subject_syllabus(site, key, without_a_warning(report)))
    apps_link = _apps_link(guide or report, root)
    # The key is for every table of the page.
    tables = [table for _, table in _asking(report, key)]
    legend = card_legend(report, "legend notes", apps_link=apps_link, key=key, others=tables)
    return _Page(
        f"{name}, how each AI model did",
        "",
        root,
        "subject",
        inner,
        f"{legend}{_parts(parts)}",
        within=True,
        bar=_bar(parts),
        after='<div id="tip" role="tooltip"></div>',
        described=_named(inner, "of this subject", f"in {name}"),
    )


def _question_page(
    report: Report,
    daily: Daily,
    question: DailyQuestion,
    *,
    site: Site,
    author: str | None,
) -> _Page:
    """Return the page of one question: the question, the answers to it, and how to cite it."""
    root = "../" * (2 + question.id.count("/"))
    place = _place(report, question)
    days = sorted(day for day, key in daily.shown if key == question.id)
    links = [(f"{root}questions/", "Questions")]
    if place is not None:
        links.append((f"{root}questions/{place.subject_folder}", place.subject))
        if place.topic:
            links.append((f"{root}questions/{place.topic_folder}", place.topic))
    again = (
        f'<p class="meta">Shown again on {names_list([long_date(day) for day in days[1:]])}.</p>'
        if len(days) > 1
        else ""
    )
    # The date stays on one line, so a narrow screen breaks the title before it.
    named = long_date(days[0]).replace(" ", "\u00a0")
    inner = f'{_trail(links)}<h1 class="day-title">Question of {named}</h1>{again}'
    found = citation(
        author=author,
        day=version_day(report, daily),
        edition=report.condition.edition,
        method=report.method_version,
        address=site.address,
        question=question.id,
        doi=site.doi,
    )
    names = {subject["key"]: subject["name"] for subject in report.subjects}
    name = names.get(question.subject, question.subject)
    practice = _practice_link(daily, question.subject, name, root)
    block = question_block(
        report,
        question,
        ident="question",
        report_link=site.report_link,
        contact=site.contact,
        marks=True,
    )
    copied = copy_marks(question.id, question.prompt, _own_credit(site, daily, question.id))
    main = (
        f'<section class="today question sheet-one" aria-label="The question"{copied}>'
        f'<p class="sheet-head"><span class="sheet-topic">{escape(topic(report, question))}</span>'
        f'<span class="qid">{escape(question.id)}</span></p>{block}'
        '<p class="today-turns">The replies of models that answer this question later are '
        f"added here; the question stays the same. {_reuse(1)}</p>{practice}</section>"
        f"{_side(report, daily, question, place, root, found)}"
    )
    title = f"{topic(report, question)}, question of {long_date(days[0])}"
    described = (
        f"{topic(report, question)}: a course question that at least one AI model answered "
        "wrongly. Solve it first, then read what each model replied."
    )
    return _Page(
        title,
        "questions/",
        root,
        "question",
        inner,
        main,
        within=True,
        desk=True,
        head=f"<style>{COPY_STYLE}</style>",
        described=described,
    )


def _credit(site: Site, folder: str, question: str = "{question}") -> str:
    """Return the line that goes with a copy of a question: its name, the guide, the licence.

    With the address of the site, the line has the address of `folder` too, which starts at
    the main page.  Without a question it is the line of a whole page: the script puts in
    the identifier of the question that is copied, and its anchor where `folder` has {anchor}.
    """
    address = f", {site.address}{folder}" if site.address else ""
    return f"Question {question}, {NAME}{address}, {LICENCE_NAME}"


def _own_credit(site: Site, daily: Daily, question: str) -> str:
    """Return the line that goes with a copy of a question with a page of its own, or nothing."""
    folder = question_address(question) if question in daily.questions else None
    return "" if folder is None else _credit(site, folder, question)


def _reuse(count: int) -> str:
    """Return the sentence that says the licence of the questions of a page, with its link.

    It names the conditions that the page "Data and logs" names.
    """
    whose, them = ("question is", "it") if count == 1 else ("questions are", "them")
    return (
        f'The {whose} under the <a href="{LICENCE_LINK}" rel="license noreferrer">licence '
        f"{LICENCE_NAME}</a>: you may reuse {them} if you name the source, link to the licence "
        "and say whether you changed anything."
    )


def _reuse_line(count: int, credit: str) -> str:
    """Return the line on a page of `count` questions that says their licence.

    `credit` is the line that goes with a copy of one of them.
    """
    return f'<p class="meta" data-source="{escape(credit, quote=True)}">{_reuse(count)}</p>'


def _practice_box(items: str, count: int, wrong: int, note: str = "") -> str:
    """Return the questions of a practice page with the buttons that step through them.

    `wrong` of the `count` questions were answered wrongly by a model; a box to
    tick keeps to those.  Without scripts all the questions are shown.  `note` stands
    under them, once for all.
    """
    only = ""
    if 0 < wrong < count:
        only = (
            '<label class="practice-only"><input type="checkbox"> Only the '
            f"{'question' if wrong == 1 else f'{wrong:,} questions'} that a model answered "
            "wrongly</label>"
        )
    return (
        '<div class="practice pile" data-practice>'
        '<div class="practice-bar" hidden><p class="practice-position" aria-live="polite"></p>'
        f"{only}</div>{items}"
        '<p class="practice-steps" hidden><button type="button" class="practice-back">'
        'Previous</button><button type="button" class="practice-next">Next question</button>'
        f"</p>{note}</div>"
        "<noscript><style>.guide .practice-item[hidden]{display:block!important}</style>"
        "</noscript>"
    )


def _practice_so_far(
    found: Sequence[PracticeQuestion], total: int, part: str, *, awaiting: bool
) -> str:
    """Return how many questions a practice page has, and how many were answered wrongly.

    `total` is the number of questions of the subject in the edition, `part` the name of the
    set, and `awaiting` says whether a run is still to answer a question of the subject.  A
    run that goes on answers every question, so the page then gets each one that it lacks.
    """
    count = len(found)
    wrong = sum(1 for question in found if question.wrong)
    if count == 1:
        clause = (
            ", answered wrongly by at least one model."
            if wrong
            else "; no model has answered it wrongly."
        )
    else:
        clause = (
            f", {wrong:,} of them answered wrongly by at least one model."
            if wrong
            else "; no model has answered any of them wrongly."
        )
    if count < total and awaiting:
        counted = "1 question" if count == 1 else f"{count:,} questions"
        return f"{counted} so far{clause} More are added as the models answer."
    whose = f"{'harder ' if part == 'harder' else ''}question{'s' * (total != 1)} of this subject"
    if part == "second":
        whose += " in the second edition"
    if count < total:
        here = f"{count:,} of the {total:,} {whose} {'is' if count == 1 else 'are'} here"
        return f"{here}{clause} No more are expected from the models asked so far."
    if total == 1:
        return f"The one {whose} is here{clause}"
    return f"All {total:,} {whose} are here{clause}"


def _counted_alone(daily: Daily | None, names: Sequence[str], root: str, what: str = "") -> str:
    """Return the sentence of a page on the answers in the logs that are not counted.

    What a page says of the models, such as that none of them was wrong or that no model has
    answered a question yet, is read from the answers that the tables count.  The logs can hold
    others, of an earlier version of the method or of an earlier run of a model with other
    settings.  `names` are the sets of questions of the page as in `Daily.left_out`, and `what`
    is the word for the one that a page is about.  Empty while every answer is counted.
    """
    if daily is None or daily.left_out.isdisjoint(names):
        return ""
    whose = f" to questions of this {what}" if what else ""
    return (
        f' This page speaks only of the answers that are counted: <a href="{root}data/">the '
        f"logs</a> hold others{whose}."
    )


def _meta(report: Report, daily: Daily | None, root: str) -> str:
    """Return the line on a page of questions with its edition, latest answers and method."""
    latest = latest_answers(report, daily, where=IN_THIS_SET)
    return (
        f'<p class="meta">Edition {escape(report.condition.edition)}. '
        f"{f'{latest} ' if latest else ''}"
        f'<a href="{root}method/">Method version {escape(report.method_version)}</a>.'
        f"{_counted_alone(daily, [report.condition.edition_sha256], root, 'set')}</p>"
    )


def _practice_page(
    report: Report,
    daily: Daily,
    key: str,
    name: str,
    *,
    site: Site,
    guide: Report | None = None,
    part: str = "",
    within: bool = True,
) -> _Page:
    """Return the practice page of a subject: every question answered so far, one at a time.

    The questions come in an order that mixes the topics and stays the same from
    day to day.  Without scripts the page shows them all, one after another.  `part` is
    the name of the set of questions, whose report is `report`; the report of the guide is
    `guide`, when that is another one.  Without `within`, the subject has no page that the
    trail could lead to.
    """
    root = "../" * str(practice_address(key, part)).count("/")
    found = sorted(
        practised(daily, key, part),
        key=lambda question: hashlib.sha256(question.id.encode()).hexdigest(),
    )
    wrong = sum(1 for question in found if question.wrong)
    total = next(int(item["questions"]) for item in report.subjects if item["key"] == key)
    awaiting = answers_in(report, key) < awaited(report, key)
    so_far = _practice_so_far(found, total, part, awaiting=awaiting)
    title, whose = f"Practice questions in {name}", "The questions of this subject"
    if part == "harder":
        title, whose = (
            f"Harder practice questions in {name}",
            "The harder questions of this subject",
        )
    elif part == "second":
        title, whose = f"{title}, second edition", f"{whose} in the second edition"
    links = [(root, "Results")]
    if within:
        links.append((root + str(subject_address(key)), name))
    # A copy of a question names the page with all questions, which keeps the question for as
    # long as its edition is shown, or this page when there is no such page.
    folder = _list_folder(guide or report, daily, found[0]) or practice_address(key, part)
    credit = _credit(site, f"{folder}#{{anchor}}")
    inner = (
        f"{_trail(links)}"
        f"<h1>{escape(title)}</h1>"
        f'<p class="lead">{whose} that the AI models have answered so '
        "far, with the right answer to each and the final answer of every model. Solve a "
        "question, check your answer in the box under it, then go on to the next.</p>"
        f'<p class="so-far">{escape(so_far)}</p>'
        f"{_meta(report, daily, root)}{_reuse_line(len(found), credit)}"
    )
    from_file = made_from_question_file(report.condition.generator_version)
    items = "".join(
        practice_item(
            report,
            question,
            from_file=from_file,
            report_link=site.report_link,
            credit=_own_credit(site, daily, question.id),
        )
        for question in found
    )
    main = _practice_box(items, len(found), wrong, report_note(site.report_link, site.contact))
    return _Page(
        title,
        "",
        root,
        "practice",
        inner,
        main,
        within=True,
        desk=True,
        head=f"<style>{COPY_STYLE}</style>",
        described=_named(inner, "of this subject", f"in {name}"),
    )


def _pictures_page(
    report: Report, daily: Daily, *, report_link: str | None = None, contact: str | None = None
) -> _Page:
    """Return the practice page of the picture test: its questions, one at a time."""
    found = sorted(
        daily.pictures,
        key=lambda question: hashlib.sha256(question.exercise.id.encode()).hexdigest(),
    )
    wrong = sum(1 for question in found if question.wrong)
    counted = "1 picture" if len(found) == 1 else f"{len(found):,} pictures"
    so_far = (
        f"{counted}, {wrong:,} of them answered wrongly by at least one model."
        if wrong
        else f"{counted}; no model has answered any of them wrongly."
    )
    inner = (
        f"{_trail([('../', 'Results'), ('../#pictures', 'Questions with a picture')])}"
        "<h1>Practice with pictures</h1>"
        '<p class="lead">Each picture shows number lines with three arrows. Read the numbers at '
        "the arrows, check your answer in the box, then open the answers to see what each AI "
        "model read. Look at the printed numbers first: on some lines they get smaller to the "
        "right, or upwards.</p>"
        f'<p class="so-far">{escape(so_far)}</p>'
        f'<p class="meta">Edition {escape(report.condition.edition)}. The pictures are drawn by '
        'the program behind this guide. <a href="../method/">How the picture test works</a>.'
        f"{_counted_alone(daily, ['pictures'], '../', 'test')}</p>"
    )
    items = "".join(picture_item(report, question, report_link=report_link) for question in found)
    main = _practice_box(items, len(found), wrong, report_note(report_link, contact))
    title = "Practice with pictures"
    return _Page(title, "", "../", "pictures", inner, main, within=True, desk=True)


def _graphs_page(
    report: Report, daily: Daily, *, report_link: str | None = None, contact: str | None = None
) -> _Page:
    """Return the practice page of the graph test: its questions, one at a time."""
    found = sorted(
        daily.graphs,
        key=lambda question: hashlib.sha256(question.exercise.id.encode()).hexdigest(),
    )
    wrong = sum(1 for question in found if question.wrong)
    counted = "1 graph" if len(found) == 1 else f"{len(found):,} graphs"
    so_far = (
        f"{counted}, {wrong:,} of them answered wrongly by at least one model."
        if wrong
        else f"{counted}; no model has answered any of them wrongly."
    )
    inner = (
        f"{_trail([('../', 'Results'), ('../#graphs', 'Questions with a graph')])}"
        "<h1>Practice with graphs</h1>"
        '<p class="lead">Each picture shows the graph of a function, made of straight segments. '
        "Read from the graph what the question asks for, check your answer in the box, then "
        "open the answers to see what each AI model answered.</p>"
        f'<p class="so-far">{escape(so_far)}</p>'
        f'<p class="meta">Edition {escape(report.condition.edition)}. The graphs are drawn by '
        'the program behind this guide. <a href="../method/">How the graph test works</a>.'
        f"{_counted_alone(daily, ['graphs'], '../', 'test')}</p>"
    )
    items = "".join(picture_item(report, question, report_link=report_link) for question in found)
    main = _practice_box(items, len(found), wrong, report_note(report_link, contact))
    title = "Practice with graphs"
    return _Page(title, "", "../", "graphs", inner, main, within=True, desk=True)


#: The anchor of the questions of the guide on the page that lists every set of them.
GUIDE_PART = "guide"

#: The heading of the questions of a type without a name, as in an edition from a question file.
_NO_TYPE = "Questions"


@dataclass(frozen=True, slots=True)
class _Set:
    """One set of questions whose edition is at hand: the guide's own or another edition."""

    #: The name of its part of the report, such as harder; empty for the guide's own.
    part: str
    report: Report
    questions: tuple[PracticeQuestion, ...]

    @property
    def edition(self) -> str:
        """Return the name of the edition."""
        return self.report.condition.edition

    def of(self, key: str) -> list[PracticeQuestion]:
        """Return the questions of a subject, in the order of the edition."""
        return [question for question in self.questions if question.subject == key]

    def subjects(self) -> list[tuple[str, str]]:
        """Return the key and the name of each subject that has a page with its questions."""
        return listed_subjects(self.report, self.questions)


@dataclass(frozen=True, slots=True)
class _Every:
    """The sets of questions that the pages with all the questions show, in their order."""

    sets: tuple[_Set, ...]
    #: Whether these are all the sets of the report.
    whole: bool

    @property
    def order(self) -> str:
        """Return by what the questions are sorted; those of a question file have no types."""
        return list_order(question for found in self.sets for question in found.questions)

    def link(self, part: str, key: str, root: str) -> str:
        """Return the link to the page with all questions of a subject in a set, or nothing."""
        found = next((item for item in self.sets if item.part == part), None)
        if found is None or key not in dict(found.subjects()):
            return ""
        count = len(found.of(key))
        kind = "harder question" if part == "harder" else "question"
        counted = f"The one {kind}" if count == 1 else f"All {count:,} {kind}s"
        where = " in the second edition" if part == "second" else ""
        address = escape(root + str(list_address(found.edition, key)), quote=True)
        return f'<a href="{address}">{counted} of this subject{where}</a>'


def _every(report: Report, daily: Daily | None) -> _Every:
    """Return the sets of questions of the report of the guide whose edition is at hand."""
    found, whole = listed_sets(report, daily)
    return _Every(tuple(_Set(*each) for each in found), whole=whole)


def _list_folder(report: Report, daily: Daily, question: PracticeQuestion) -> str | None:
    """Return the folder of the page with all questions that shows a question, if there is one.

    `report` is the report of the guide.
    """
    for found in _every(report, daily).sets:
        if question.subject in dict(found.subjects()) and question.id in {
            other.id for other in found.of(question.subject)
        }:
            return list_address(found.edition, question.subject)
    return None


def _by_type(questions: Sequence[PracticeQuestion]) -> dict[str, list[PracticeQuestion]]:
    """Return questions by their type, in the order in which the types come."""
    found: dict[str, list[PracticeQuestion]] = {}
    for question in questions:
        found.setdefault(question.template, []).append(question)
    return found


def _type_title(template: str, count: int) -> str:
    """Return the name of a type of question, with the number of its questions."""
    return f"{upper_first(TOPICS.get(template, _NO_TYPE))} ({count:,})"


def _answered_so_far(questions: Sequence[PracticeQuestion]) -> str:
    """Return how many questions of a list were answered, and how many of them wrongly."""
    count = len(questions)
    answered = sum(1 for question in questions if question.replies)
    wrong = sum(1 for question in questions if question.wrong)
    if not answered:
        return f"No AI model has answered {'it' if count == 1 else 'any of them'} yet."
    by = "answered by at least one AI model"
    if answered == count:
        start = f"{'It' if count == 1 else 'Each of them'} has been {by}"
    else:
        start = f"{answered:,} of them {'has' if answered == 1 else 'have'} been {by} so far"
    if not wrong:
        none = "it was not" if answered == 1 else "none of them was"
        return f"{start}; {none} answered wrongly."
    if answered == 1:
        return f"{start}, wrongly by at least one."
    return f"{start}, {wrong:,} of them wrongly by at least one."


def _practise_all(count: int, total: int) -> str:
    """Return the words of the link from a list of questions to their practice page.

    That page has the `count` questions of the `total` that a model has answered.
    """
    if count < total:
        some = "question" if count == 1 else f"{count:,} questions"
        return f"Practise the {some} answered so far{'' if count == 1 else ', one at a time'}"
    return "Practise it" if total == 1 else "Practise them one at a time"


def _levels_note(ranks: Sequence[int]) -> str:
    """Return what the levels of the questions on a page are; `ranks` has them in order."""
    return (
        f'<p class="meta">The levels, from {ranks[0]} to {ranks[-1]}, are the author\u2019s '
        "ordering by difficulty. They have not been tested on students.</p>"
    )


def _list_page(found: _Set, daily: Daily, key: str, name: str, *, site: Site) -> _Page:
    """Return the page with all questions of a subject in one edition, by type."""
    folder = str(list_address(found.edition, key))
    root = "../" * folder.count("/")
    questions = found.of(key)
    count = len(questions)
    title, kind, where = f"All questions in {name}", "question", ""
    if found.part == "harder":
        title, kind = f"All harder questions in {name}", "harder question"
    elif found.part == "second":
        title, where = f"{title}, second edition", " in the second edition"
    types = _by_type(questions)
    if count == 1:
        lead = (
            f"The one {kind} of this subject{where}, as the models are asked it. The right answer "
            "to it is behind a click."
        )
    else:
        by = ", by type" if any(template in TOPICS for template in types) else ""
        lead = (
            f"The {count:,} {kind}s of this subject{where}, as the models are asked them{by}. The "
            "right answer to each is behind a click."
        )
    practice = root + str(practice_address(key, found.part))
    ready = {question.id for question in practised(daily, key, found.part)}
    go = (
        f'<a class="button button-main" href="{escape(practice, quote=True)}">'
        f"{_practise_all(len(ready), count)}</a>"
        if ready
        else ""
    )
    credit = _credit(site, f"{folder}#{{anchor}}")
    from_file = made_from_question_file(found.report.condition.generator_version)
    ranks = sorted({question.level for question in questions})
    levels = len(ranks) > 1
    # 0 stands for a question without a level; those of a question file are its author's.
    ours = [] if from_file else [rank for rank in ranks if rank]
    inner = (
        f"{_trail(_lists_trail(root, 'All the questions'))}<h1>{escape(title)}</h1>"
        f'<p class="lead">{lead}</p><p class="so-far">{_answered_so_far(questions)}</p>'
        f"{_levels_note(ours) if len(ours) > 1 else ''}"
        f"{_meta(found.report, daily, root)}{_reuse_line(count, credit)}"
        f'<div class="listed-go">{go}'
        '<button type="button" data-answers hidden>Show all the answers</button></div>'
    )

    def links(question: PracticeQuestion) -> list[tuple[str, str]]:
        ways = []
        if question.id in ready:
            ways.append((f"{practice}#{practice_anchor(question.id)}", "Practise it"))
        own = question_address(question.id)
        if question.id in daily.questions and own is not None:
            ways.append((root + own, "Its own page"))
        return ways

    parts = [
        _Part(
            escape(_type_title(template, len(asked))),
            escape(template, quote=True),
            body='<ol class="listed">'
            + "".join(
                listed_question(
                    question,
                    from_file=from_file,
                    levels=levels,
                    links=links(question),
                    credit=_own_credit(site, daily, question.id),
                )
                for question in asked
            )
            + "</ol>",
        )
        for template, asked in types.items()
    ]
    return _Page(
        title,
        "questions/",
        root,
        "list",
        inner,
        _parts(parts),
        within=True,
        bar=_bar(parts),
        head=f"<style>{COPY_STYLE}</style>",
        described=_named(inner, "of this subject", f"in {name}"),
    )


def _lists_trail(root: str, *names: str) -> list[tuple[str, str]]:
    """Return the trail of the pages with all the questions; with a name, down to the first."""
    links = [(root, "Results"), (f"{root}questions/", "Questions")]
    return links + [(f"{root}{LISTS_ADDRESS}", name) for name in names]


def _set_table(found: _Set, daily: Daily, root: str) -> str:
    """Return the subjects of a set with the number of their questions and their types."""
    rows = ""
    for key, name in found.subjects():
        questions = found.of(key)
        address = escape(root + str(list_address(found.edition, key)), quote=True)
        items = "".join(
            f'<li><a href="{address}#{escape(template, quote=True)}">'
            f"{escape(_type_title(template, len(asked)))}</a></li>"
            for template, asked in _by_type(questions).items()
            if template in TOPICS
        )
        types = '<td class="quiet" data-label="Types">\u2013</td>'
        if items:
            types = f'<td class="text" data-label="Types"><ul>{items}</ul></td>'
        practice = '<td class="quiet" data-label="Practice">\u2013</td>'
        if practised(daily, key, found.part):
            to = escape(root + str(practice_address(key, found.part)), quote=True)
            practice = (
                f'<td data-label="Practice"><a href="{to}">Practise'
                f'<span class="vh"> {escape(name)}</span></a></td>'
            )
        rows += (
            f'<tr><th scope="row"><a href="{address}">{escape(name)}</a></th>'
            f'<td class="num" data-label="Questions">{len(questions):,}</td>'
            f"{types}{practice}</tr>"
        )
    return (
        '<div class="scroll stacks"><table class="versions types"><thead><tr>'
        '<th scope="col">Subject</th><th scope="col" class="num">Questions</th>'
        '<th scope="col">Types</th><th scope="col">Practice</th></tr></thead>'
        f"<tbody>{rows}</tbody></table></div>"
    )


def _more_questions(report: Report, daily: Daily, *, site: Site, root: str) -> list[_Part]:
    """Return the part that leads to the pictures, the graphs and the readers' questions.

    There is no such part without any of the three.
    """
    drawn = [
        (address, count, word)
        for address, count, word in (
            (PICTURES_ADDRESS, len(daily.pictures), "picture"),
            (GRAPHS_ADDRESS, len(daily.graphs), "graph"),
        )
        if count
    ]
    body = ""
    if drawn:
        links = names_list([
            f'<a href="{root}{address}">{count:,} {word}{"s" * (count != 1)}</a>'
            for address, count, word in drawn
        ])
        body = f"<p>There {'is' if drawn[0][1] == 1 else 'are'} also {links} to practise with.</p>"
    readers = f'<a href="{root}{READERS_ADDRESS}">Readers’ questions</a>'
    if report.readers is not None:
        body += f"<p>The page {readers} lists the questions that readers have sent in.</p>"
    elif site.question_link:
        body += f"<p>On the page {readers} you can send in a question of your own.</p>"
    courses = _courses_link(root)
    if report.courses is not None:
        body += f"<p>The page {courses} lists the courses that teachers have sent in.</p>"
    elif site.course_link:
        body += (
            f"<p>On the page {courses} a teacher can send in the exercises of a whole course.</p>"
        )
    return [_Part("More questions", "more", body=body)] if body else []


def _lists(report: Report, daily: Daily, every: _Every, *, site: Site) -> _Page:
    """Return the page that leads to all the questions, by set, subject and type."""
    root = "../" * LISTS_ADDRESS.count("/")
    parts = []
    for found in every.sets:
        subjects = found.subjects()
        total = sum(len(found.of(key)) for key, _ in subjects)
        which = "Edition" if found.part or len(every.sets) == 1 else "The main set, edition"
        words = (
            f"<p>{which} {escape(found.edition)}: {total:,} question{'s' * (total != 1)} in "
            f"{len(subjects):,} subject{'s' * (len(subjects) != 1)}.</p>"
        )
        parts.append(
            _Part(
                OTHERS[found.part].title if found.part else "The questions of the guide",
                found.part or GUIDE_PART,
                body=f"{words}{_set_table(found, daily, root)}",
            )
        )
    parts += _more_questions(report, daily, site=site, root=root)
    inner = (
        f"{_trail(_lists_trail(root))}<h1>All the questions</h1>"
        f'<p class="lead">{"Every question" if every.whole else "Questions"} that the models of '
        f"this guide are asked, by {every.order}. Open a subject to read its questions, each with "
        "its right answer.</p>"
    )
    return _Page(
        "All the questions",
        "questions/",
        root,
        "lists",
        inner,
        _parts(parts),
        within=True,
        bar=_bar(parts),
    )


def _all_pages(report: Report, daily: Daily, *, site: Site) -> dict[str, _Page]:
    """Return the pages with all the questions, by their path; none without an edition."""
    every = _every(report, daily)
    if not every.sets:
        return {}
    pages = {f"{LISTS_ADDRESS}index.html": _lists(report, daily, every, site=site)}
    for found in every.sets:
        for key, name in found.subjects():
            address = list_address(found.edition, key)
            pages[f"{address}index.html"] = _list_page(found, daily, key, name, site=site)
    return pages


def _apart_practice(report: Report, daily: Daily, *, site: Site) -> dict[str, _Page]:
    """Return the practice pages of the harder questions and of the second edition."""
    # A question file can have fewer subjects than the harder questions.
    own = {subject["key"] for subject in report.subjects}
    own |= {subject["key"] for _, subject in further_subjects(report)}
    pages = {}
    for part, other in editions(report):
        for subject in other.subjects if part in PRACTISED_APART else ():
            key = subject["key"]
            address = practice_address(key, part)
            if address is not None and practised(daily, key, part):
                pages[f"{address}index.html"] = _practice_page(
                    other,
                    daily,
                    key,
                    subject["name"],
                    site=site,
                    guide=report,
                    part=part,
                    within=key in own,
                )
    return pages


def _syllabus(site: Site, needs: str) -> _Part:
    """Return a text on the guide that a teacher can put into a syllabus or on a course page.

    `needs` is its last sentence, as `without_a_warning` returns it.
    """
    where = f" ({site.address})" if site.address else ""
    words = (
        "AI chat apps can give wrong answers in this course. "
        f"{NAME}{where} measures, subject by subject, how often each AI model answered course "
        "questions wrong, and its figures change as new answers come in. If you use an AI "
        "model, check its answers against the course material, above all where the guide "
        f"shows a warning for the model.{f' {needs}' if needs else ''}"
    )
    mail = mail_link(site.contact, f"{NAME} in a course") if site.contact else ""
    write = ""
    if site.users_link:
        other = (
            f" Without an account, a line to {mail} is welcome too: say which course it is, and "
            "where, if you may."
            if mail
            else ""
        )
        write = (
            f"<p>Do you use the guide in a course? {_tell(site.users_link)} It shows where the "
            f"guide is useful and what it should measure next.{other}</p>"
        )
    elif mail:
        write = (
            f"<p>If you use the guide in a course, a line to {mail} is welcome: it shows where "
            "the guide is useful and what it should measure next. Say which course it is, and "
            "where, if you may.</p>"
        )
    return _Part(
        "A text for your syllabus",
        "syllabus",
        intro=(
            "<p>You may copy this text into a syllabus or onto a course page and change it as "
            "you like.</p>"
        ),
        body=(
            f'<pre class="prompt-words" id="syllabus-words">{escape(words)}</pre>'
            '<button type="button" data-copy="syllabus-words" hidden>Copy the text</button>'
            f"{write}"
        ),
        on_heading=True,
    )


def _subject_syllabus(site: Site, key: str, needs: str) -> _Part:
    """Return the text for a syllabus as the page of a subject has it, with its own address.

    The words are those of the page "How to use it", with what a warning needs in the set of
    questions of the subject.  What that page asks of a teacher under them is left out here.
    """
    folder = subject_address(key)
    short = "Syllabus text"
    if not site.address or folder is None:
        return replace(_syllabus(Site(), needs), short=short)
    part = _syllabus(Site(address=f"{site.address}{folder}"), needs)
    # On a narrow screen the address goes on in the next line, and a copy of it is still whole.
    shown = f"<wbr>{folder.replace('/', '/<wbr>', 1)}"
    return replace(
        part,
        intro=f"{part.intro}<p>The address in it leads to this page.</p>",
        body=part.body.replace(folder, shown, 1),
        short=short,
    )


def _syllabus_subjects(report: Report, site: Site) -> list[_Part]:
    """Return the part that leads to the text on the page of each subject, as a list of parts.

    The list is empty without a public address: every page has the same text then.  A subject
    that no model has begun has no such text on its page, so no link leads there.
    """
    items, usual = [], ""
    for found, subject in [*((report, own) for own in report.subjects), *further_subjects(report)]:
        folder = subject_address(subject["key"])
        if folder is None or not answers_in(found, subject["key"]):
            continue
        name = subject["name"]
        if courses := us_course_names(found, subject["key"]):
            name = f"{name} (usually {courses})"
            usual = (
                " After each subject, in parentheses, are the US courses that usually cover its "
                "topics."
            )
        items.append(
            f'<li><a href="../{escape(folder, quote=True)}#syllabus">{escape(name)}</a></li>'
        )
    if not items or not site.address:
        return []
    return [
        _Part(
            "The text for one subject",
            "syllabus-subjects",
            intro=(
                f"<p>The page of a subject has the same text, with the address of that page.{usual}"
                "</p>"
            ),
            body=f"<ul>{''.join(items)}</ul>",
            on_heading=True,
        )
    ]


def _use(report: Report, daily: Daily | None, *, site: Site, code_link: str | None) -> _Page:
    """Return the page on how students and teachers can use the guide."""
    threshold = percent(report.rules["warning_threshold"], 0)
    inner = (
        "<h1>How to use it</h1>"
        '<p class="lead">The guide shows how often each AI model was right in each subject. '
        "Here is how students and teachers can use it.</p>"
    )
    # A part of its own says in which ways, when readers can send something in.
    ways = bool((site.question_link or site.course_link) and code_link)
    own = (
        '<li>You can put your own exercises to the models: <a href="#exercises">in which '
        "ways</a>.</li>"
        if ways
        else "<li>The program behind this guide can ask the same models your own exercises: it "
        "reads a file of questions with their answers and checks every reply in the same "
        "way.</li>"
        if code_link
        else ""
    )
    feed = (
        '<li>To follow what changes, add the <a href="../feed.xml">feed</a> to a feed reader.</li>'
        if daily is not None
        else ""
    )
    subjects = [
        f'<a href="../{escape(folder, quote=True)}">{escape(subject["name"])}</a>'
        for subject in [*report.subjects, *(found for _, found in further_subjects(report))]
        if (folder := practice_address(subject["key"])) is not None
        and practice_count(daily, subject["key"])
    ]
    practice = (
        "<li>For more, each subject has practice questions: every question that the models "
        "have answered so far, one at a time, with a box to check your answer. They are ready "
        f"in {names_list(subjects)}.</li>"
        if subjects
        else ""
    )
    photo = (
        "<li>If you send a model a photo of an exercise, compare the numbers in its answer with "
        "the ones on your sheet, or type them into your question. The "
        '<a href="../#pictures">picture test</a> shows how often each model was wrong when it '
        "had to read a picture.</li>"
        if report.pictures is not None
        else ""
    )
    graph = (
        "<li>If you send a model the picture of a graph, compare the points that it names with "
        "the ones in your picture, or type the points into your question. The "
        '<a href="../#graphs">graph test</a> shows how often each model was wrong when it had '
        "to read a graph.</li>"
        if report.graphs is not None
        else ""
    )
    exam = (
        '<li>If your exercises take several steps, look at the <a href="../#harder">harder '
        "questions</a> too. They are of the size of an exam question, and a model that is right on "
        "short exercises can be wrong on longer ones.</li>"
        if report.harder is not None
        else ""
    )
    teach = (
        "<li>The practice questions of a subject show every question that the models have "
        "answered so far, with the answer of each model. Students can check their own answer "
        "in the box under each question.</li>"
        if subjects
        else ""
    )
    all_line = browse_line(report, daily, f"../{LISTS_ADDRESS}")
    browse = (
        f"<li>{all_line} A button at each question copies it for a worksheet, with a line that "
        "names its source.</li>"
        if all_line
        else ""
    )
    # The policy that the web server sends forbids it to every site: `frame-ancestors 'none'`.
    unframed = (
        "<li>In a course site (a learning management system), set the link to open in a new "
        "tab. The pages of the guide do not open inside the frame of another site, so a link "
        "that opens inside the course site shows an error or an empty box instead of the "
        "page.</li>"
        if site.address
        else ""
    )
    parts = [
        _syllabus(site, without_a_warning(report)),
        _own_question(report, readers=bool(site.question_link)),
    ]
    if ways and code_link:
        parts.append(
            _own_exercises(
                report,
                code_link,
                questions=bool(site.question_link),
                courses=bool(site.course_link),
            )
        )
    # They follow the text itself, which is the first part.
    parts[1:1] = _syllabus_subjects(report, site)
    main = (
        '<div class="two"><section class="reader"><h2>If you are a student</h2><ul class="advice">'
        '<li>Before you ask a model about your course, find your subject in the <a href="../">'
        "table of results</a>. A model in the leading group was right as often as the best "
        "model there, as far as an exact paired test on the same questions can tell.</li>"
        f"<li>Where a model has a warning, more than {threshold} of its answers in that subject "
        f"were wrong. Check what it tells you against your course or a second source.</li>{exam}"
        "<li>Solve the question of the day, and check your answer in the box under it before "
        "you open the answers. It is a question that at least one model answered wrongly, and "
        "the answers show the reply of every model as it was given.</li>"
        f"{practice}{photo}{graph}"
        "<li>A model that does well in one subject can do worse in another, and the chat app "
        "of a model may answer differently from the model measured here.</li></ul></section>"
        '<section class="reader"><h2>If you are a teacher</h2><ul class="advice">'
        "<li>Every question of the day keeps its own page at an address that does not change. "
        f"You can put the link on a worksheet or a course page.</li>{unframed}"
        '<li>The <a href="../questions/">past questions</a> are listed by date. Each one was '
        "answered wrongly by at least one model, so each shows a mistake that students can "
        "look for.</li>"
        "<li>The table shows, subject by subject, which models were right most often and which "
        "ones were wrong often enough to need checking. You can use it to tell students which "
        f"models to check with care.</li>{teach}{browse}{own}{feed}</ul></section></div>"
        f"{_parts(parts)}"
    )
    return _Page("How to use it", "use/", "../", "use", inner, main)


#: The kinds of exercise of the page "Check an answer": the value of the choice, its name in
#: the choice, its question, and its boxes as (name, label, example, how to write it, width).
#: A narrow box starts with its example in it.
_VERIFY_LETTERS = "As in a, b. Leave it empty if there are none."
_VERIFY_KINDS = (
    (
        "derivative",
        "Derivative",
        "Is this the derivative of that function?",
        (
            ("function", "The function", "x^2*sin(x)", "", "wide"),
            ("answer", "The answer to check", "2x*sin(x) + x^2*cos(x)", "", "wide"),
            ("variable", "Variable", "x", "", "narrow"),
            ("letters", "Other letters that stand for numbers", "", _VERIFY_LETTERS, ""),
        ),
    ),
    (
        "antiderivative",
        "Antiderivative",
        "Is this an antiderivative of that function?",
        (
            ("function", "The function", "1/(x^2 + 1)", "", "wide"),
            ("answer", "The answer to check", "arctan(x) + C", "", "wide"),
            ("variable", "Variable", "x", "", "narrow"),
            ("letters", "Other letters that stand for numbers", "", _VERIFY_LETTERS, ""),
        ),
    ),
    (
        "equation",
        "Equation",
        "Does this value solve that equation?",
        (
            ("equation", "The equation", "x^2 - 5x + 6 = 0", "", "wide"),
            (
                "answer",
                "The value to check",
                "2, 3",
                "Several values are checked one by one, with commas between them.",
                "wide",
            ),
            ("variable", "Unknown", "x", "", "narrow"),
            ("letters", "Other letters that stand for numbers", "", _VERIFY_LETTERS, ""),
        ),
    ),
    (
        "equal",
        "Two expressions",
        "Are these two expressions equal?",
        (
            ("first", "The first expression", "sin(2x)", "", "wide"),
            ("second", "The second expression", "2 sin(x) cos(x)", "", "wide"),
            ("letters", "Letters in them", "x", "", "narrow"),
        ),
    ),
    (
        "number",
        "Two numbers",
        "Is this the same number, also with a unit?",
        (
            ("first", "The first number", "72 km/h", "", "wide"),
            ("second", "The second number", "20 m/s", "", "wide"),
        ),
    ),
)

#: The functions that the page "Check an answer" reads, as the page lists them.
VERIFY_FUNCTIONS = (
    "sqrt", "cbrt", "exp", "ln", "log10", "log2", "abs",
    "sin", "cos", "tan", "sec", "csc", "cot",
    "arcsin", "arccos", "arctan", "arcsec", "arccsc",
    "sinh", "cosh", "tanh", "sech", "csch", "coth",
    "arcsinh", "arccosh", "arctanh",
)  # fmt: skip
#: The units that it names as examples; it reads more.
VERIFY_UNITS = ("m", "g", "s", "min", "h", "N", "J", "W", "Pa", "bar", "atm", "L", "mol", "A", "V",
                "K", "°C")  # fmt: skip


def _verify_form() -> str:
    """Return the form of the page "Check an answer".

    It stays hidden until its script runs, so a browser without scripts shows no
    form that does nothing.  The script reads the kind that is chosen and the boxes
    of that kind, and writes what it found as plain text.  No box has a name, and
    the choice of the kind stands outside the form: a browser has nothing to send
    even if the form were submitted.
    """
    choice, blocks = [], []
    for position, (kind, name, question, boxes) in enumerate(_VERIFY_KINDS):
        checked = " checked" if position == 0 else ""
        choice.append(
            f'<label><input type="radio" name="kind" value="{kind}"{checked}>{name}</label>'
        )
        fields = []
        for box, label, example, how, width in boxes:
            ident = f"verify-{kind}-{box}"
            starts = f' value="{escape(example, quote=True)}"' if width == "narrow" else ""
            said = f"As in <code>{escape(example)}</code>." if example and width != "narrow" else ""
            if how:
                said = f"{said} {how}".strip()
            hint = f'<p class="verify-as" id="{ident}-as">{said}</p>' if said else ""
            described = f' aria-describedby="{ident}-as"' if said else ""
            css = f" verify-{width}" if width else ""
            fields.append(
                f'<div class="verify-field{css}"><label for="{ident}">{label}</label>'
                f'<input id="{ident}" data-box="{box}" type="text" autocomplete="off" '
                f'autocapitalize="off" spellcheck="false"{starts} '
                f'data-example="{escape(example, quote=True)}"{described}>{hint}</div>'
            )
        blocks.append(
            f'<div class="verify-fields" data-kind="{kind}">'
            f'<p class="verify-ask">{question}</p>{"".join(fields)}</div>'
        )
    return (
        '<div class="verify" data-verify hidden>'
        '<fieldset class="verify-kinds"><legend>What is the exercise about?</legend>'
        f'<div class="verify-choice">{"".join(choice)}</div></fieldset>'
        f'<form class="verify-form">{"".join(blocks)}'
        '<div class="verify-actions"><button type="submit">Check</button>'
        '<button type="button" data-example>Fill in an example</button></div></form>'
        '<div class="verify-result" role="status"></div>'
        '<p class="verify-private">Nothing you type is sent anywhere.</p></div>'
    )


def _check() -> _Page:
    """Return the page that checks an answer of the reader's by computation, in the browser."""
    inner = (
        "<h1>Check an answer</h1>"
        '<p class="lead">Type an exercise and the answer that an AI model gave you, or your '
        "own. This page checks the answer by computation, in your browser, and says so when "
        "it cannot.</p>"
    )
    functions = ", ".join(f"<code>{name}</code>" for name in VERIFY_FUNCTIONS)
    units = ", ".join(f"<code>{escape(unit)}</code>" for unit in VERIFY_UNITS)
    parts = [
        _Part(
            "What it checks",
            "kinds",
            intro="<p>Five kinds of exercise whose answer can be checked by computing.</p>",
            body=(
                '<ul class="verify-notes">'
                "<li><strong>A derivative.</strong> You give a function and an answer. The page "
                "checks whether the answer is the derivative of the function.</li>"
                "<li><strong>An antiderivative.</strong> The page checks whether the derivative "
                "of the answer is the function. The answer may have a constant of integration, "
                "written <code>C</code>, or not.</li>"
                "<li><strong>A solution of an equation.</strong> You give the equation and one "
                "value or several. The page puts each value into the equation. It does not "
                "look for other solutions.</li>"
                "<li><strong>Two expressions.</strong> The page checks whether they have the "
                "same value wherever it can compute both: a result before and after "
                "simplifying, for instance.</li>"
                "<li><strong>Two numbers.</strong> With a unit or without: "
                "<code>72 km/h</code> and <code>20 m/s</code> are the same speed, and "
                "<code>sqrt(8)</code> is the same number as <code>2 sqrt(2)</code>.</li></ul>"
            ),
        ),
        _Part(
            "The three results",
            "results",
            intro="<p>The page never says that an answer is right. It says what it found.</p>",
            body=(
                '<ul class="verify-notes">'
                "<li><strong>No difference found.</strong> The two agreed at every point "
                "where the page could compute both: at least eight points, three of them not "
                "round numbers. That is strong evidence and no proof. The page looks at up to "
                "82 points between \N{MINUS SIGN}30 and 100, and two formulas that differ only "
                "elsewhere look the same to it.</li>"
                "<li><strong>A difference.</strong> The page found a point where the two are "
                "clearly apart, and says which two: the answer is not the derivative of the "
                "function, for instance. It shows the point and both values, so that you can "
                "check it with a calculator.</li>"
                "<li><strong>This cannot be checked here.</strong> The page could not compute "
                "both at enough points, or it could not read what you typed. It says what it "
                "could not do. When a formula has two likely readings and the result depends on "
                "which you mean, it says that. It does not guess.</li></ul>"
            ),
        ),
        _Part(
            "How it checks",
            "how",
            intro="<p>By computing numbers. No AI model takes part.</p>",
            body=(
                "<p>The page does not rearrange a formula. For a derivative, it takes values "
                "of the variable: round ones such as 2, 3 and 0.5, and others such as 0.37. "
                "At each one it computes the derivative of your function by the rules of "
                "differentiation, and the value of the answer, and compares the two. For an "
                "antiderivative it differentiates the answer instead. Other letters get "
                "values of their own.</p>"
                "<p>Every value is computed together with a bound on its rounding error. A "
                "difference counts only when two values are clearly further apart than "
                "rounding can explain, and a point counts as agreeing only when both values "
                "are known closely. Where a formula has no value, as <code>ln(x)</code> at "
                "\N{MINUS SIGN}1, the point is left out. When only one of the two has a "
                "value at a point, the result says so.</p>"
                "<p>Your formulas are read by the program that reads the answers in the "
                "practice questions of the guide. Under each result, the page shows how it "
                "read them.</p>"
            ),
        ),
        _Part(
            "How to write it",
            "write",
            intro="<p>As you would type it into a calculator. LaTeX is read too.</p>",
            body=(
                '<ul class="verify-notes">'
                "<li>Multiplication is <code>*</code>, or nothing: <code>2x</code>, "
                "<code>3 sin(x)</code>, <code>(x+1)(x-1)</code>. A power is <code>^</code>: "
                "<code>x^2</code>, <code>e^(2x)</code>. Put brackets around a denominator: "
                "<code>1/(2x)</code>.</li>"
                "<li>Some formulas can be read in two ways, as <code>1/2x</code>, "
                "<code>e^2x</code>, <code>tan^-1(x)</code> and <code>log3(x)</code> can. The "
                "page shows how it read yours. When another likely reading would change the "
                "result, it gives no verdict and says that the result depends on the "
                "reading.</li>"
                "<li>Write <code>arctan(x)</code> for the inverse tangent, and "
                "<code>log_3(x)</code> for the logarithm to base 3.</li>"
                f"<li>It reads these functions: {functions}. Angles are in radians. "
                "<code>|x|</code> is read as <code>abs(x)</code>.</li>"
                "<li><code>log</code> alone can mean <code>ln</code> or <code>log10</code>. "
                "The page tries both, and when they give different results it says so "
                "instead of choosing.</li>"
                "<li><code>pi</code> and <code>e</code> are the numbers. Every other letter is "
                "a single letter that you name in its box: <code>xy</code> means "
                "<code>x</code> times <code>y</code>.</li>"
                "<li>Write a decimal with a point, as in <code>1.5</code>. A rounded number is "
                "another number: <code>0.333</code> is not <code>1/3</code>.</li>"
                f"<li>A number can have a unit, such as {units}, also with a prefix: "
                "<code>1.2 kPa</code>, <code>25 °C</code>.</li>"
                "<li>A number with a comma or a unit can have two readings too: "
                "<code>1,234</code> is 1234 or 1.234, <code>5 ms^-1</code> is 5 m/s or 5 per "
                "millisecond. The page then takes a reading in which the two numbers agree, if "
                "there is one, and shows the values that it compared.</li>"
                "<li>In LaTeX: <code>\\frac{1}{2}</code>, <code>\\sqrt{x}</code>, "
                "<code>\\sin x</code>.</li></ul>"
            ),
        ),
        _Part(
            "What it does not do",
            "limits",
            intro="<p>It is a calculator for one question: are these two the same?</p>",
            body=(
                '<ul class="verify-notes">'
                "<li>It does not read an exercise in words, and it solves nothing. You type "
                "the exercise as a formula, and the answer to check.</li>"
                "<li>It checks the final answer, not the steps, and not its form: it cannot "
                "tell whether an answer is simplified or factored as your course asks.</li>"
                "<li>It reads the functions listed above and nothing else: no integral signs, "
                "sums, limits, matrices or complex numbers.</li>"
                "<li>It computes with about 15 significant figures, and it counts two values "
                "as agreeing when it knows that they are the same to 12. Two formulas that are "
                "closer than that at every point look the same to it, and it does not compare "
                "two numbers of more than 13 figures.</li>"
                "<li>Nothing you type is sent anywhere. The check runs in your browser.</li>"
                "</ul>"
                '<p>For a question that this page cannot check, see <a href="../use/#own">Your '
                "own question</a>.</p>"
            ),
        ),
    ]
    main = (
        '<section class="verify-sheet" aria-labelledby="verify-title">'
        '<h2 class="vh" id="verify-title">The check</h2>'
        f"{_verify_form()}"
        '<noscript><p class="verify-off">The check runs in your browser and needs scripts, '
        "which are switched off here.</p></noscript></section>"
        f"{_parts(parts)}"
    )
    return _Page(
        "Check an answer",
        VERIFY_ADDRESS,
        "../",
        "check",
        inner,
        main,
        head=f"<style>{PILLS_STYLE}{VERIFY_STYLE}</style>",
    )


#: The kinds of answer on the page "Prepare your exercises": what the question file calls
#: each, what the page calls it, and how its right answer is typed.
_PREPARE_KINDS = (
    (
        "number",
        "One number",
        "As in <code>3/4</code>, <code>sqrt(2)</code> or <code>pi/6</code>. The guide "
        "compares exact values, so no rounded decimals.",
    ),
    (
        "expression",
        "A formula",
        "As in <code>2x sin(x)</code> or <code>x^2 + 1/x</code>, with up to three letters.",
    ),
    (
        "antiderivative",
        "An antiderivative",
        "As in <code>x^3/3</code>, without the constant. A model may add one.",
    ),
    (
        "tuple",
        "Values in a fixed order",
        "Two values or more with commas between them, as in <code>(2, -1/3)</code>.",
    ),
    (
        "set",
        "A set of values",
        "All the values with commas between them, each once, as in <code>-2, 1/2, 5</code>.",
    ),
)


def _prepare_box(
    field: str,
    label: str,
    hint: str = "",
    *,
    kinds: str = "",
    optional: bool = False,
    key: str = "",
    long: bool = False,
) -> str:
    """Return a box of the page "Prepare your exercises" with its label.

    Under the box the script writes what the guide would not take, or what the person may
    want to change.

    Args:
        field: which text of the exercise the box holds, as the script calls it.
        label, hint: what stands above the box, as HTML.
        kinds: the kinds of answer that the box belongs to; without them, to every kind.
        optional: whether the exercise is complete without it.
        key: a name of its own for a second box of one text.
        long: whether the text can have several lines.
    """
    ident = f"prepare-{key or field}"
    free = ' <span class="prepare-free">optional</span>' if optional else ""
    said = f'<p class="prepare-as" id="{ident}-as">{hint}</p>' if hint else ""
    if hint.startswith("<"):
        said = f'<div id="{ident}-as">{hint}</div>'
    described = f"{ident}-as {ident}-said" if hint else f"{ident}-said"
    shared = (
        f'id="{ident}" data-field="{field}" autocomplete="off" autocapitalize="off" '
        f'spellcheck="{"true" if long else "false"}" aria-describedby="{described}"'
    )
    box = f'<textarea {shared} rows="4"></textarea>' if long else f'<input type="text" {shared}>'
    belongs = f' data-for="{kinds}"' if kinds else ""
    return (
        f'<div class="prepare-box"{belongs}><label for="{ident}">{label}{free}</label>{said}{box}'
        f'<div class="prepare-said" id="{ident}-said" data-said="{field}" aria-live="polite">'
        "</div></div>"
    )


def _prepare_form() -> str:
    """Return the form of the page "Prepare your exercises".

    It stays hidden until its script runs.  The boxes of an exercise stand here once: the
    script puts them under the exercise that is open.  Beside a box, `data-part` marks the
    place where the script shows how the guide reads what is typed.  There is no form that a
    browser could send, and the page keeps nothing.
    """
    taken = " ".join(packaged_editions())
    example = f"# {PREPARE_EXAMPLE}\n{COURSE_FILE}"
    subjects = "".join(
        f'<option value="{key}">{escape(SUBJECTS[key])}</option>' for key in subjects_of()
    )
    pills = "".join(
        f'<label><input type="radio" name="prepare-kind" value="{kind}">{name}</label>'
        for kind, name, _ in _PREPARE_KINDS
    )
    answer = "".join(
        f'<p class="prepare-as" data-for="{kind}">{hint}</p>' for kind, _, hint in _PREPARE_KINDS
    )

    def beside(part: str, title: str, kinds: str = "") -> str:
        belongs = f' data-for="{kinds}"' if kinds else ""
        return (
            f'<div class="prepare-beside"{belongs}><p class="prepare-title">{title}</p>'
            f'<div class="prepare-paper" data-part="{part}"></div></div>'
        )

    rows = [
        '<div class="prepare-box"><label for="prepare-subject">Subject</label>'
        '<select id="prepare-subject" data-part="subject">'
        f'<option value="">Choose the subject</option>{subjects}</select></div>',
        _prepare_box(
            "prompt",
            "The exercise",
            "As you would give it to a student. Put each formula between dollar signs, in LaTeX: "
            "<code>$x^2$</code>, <code>$\\frac{1}{2}$</code>.",
            long=True,
        )
        + beside("shown", "The guide shows"),
        '<fieldset class="prepare-kinds"><legend>What is the answer?</legend>'
        f'<div class="verify-choice">{pills}</div></fieldset>',
        _prepare_box(
            "integrand",
            "The function to integrate",
            "The function alone, without the integral sign and without <code>dx</code>.",
            kinds="antiderivative",
        )
        + beside("read-integrand", "The guide reads", "antiderivative"),
        _prepare_box("answer", "The right answer", answer) + beside("read", "The guide reads"),
        _prepare_box(
            "names",
            "Names of the values",
            "Such as <code>x, y</code>. A model that answers <code>y = 3, x = 2</code> is then "
            "read in your order.",
            kinds="tuple",
            optional=True,
        ),
        '<details class="prepare-more" data-part="more" data-for="expression antiderivative">'
        "<summary>Letters of the formula</summary>"
        + _prepare_box(
            "letters",
            "Letters",
            "The page finds them in the answer. Type them only where it misses one that the "
            "exercise uses.",
            optional=True,
        )
        + _prepare_box(
            "names",
            "Left side",
            "For a line such as <code>y = 2x + 1</code>, type <code>y</code> here and "
            "<code>2x + 1</code> as the answer.",
            kinds="expression",
            optional=True,
            key="left",
        )
        + "</details>",
        '<div class="prepare-again" data-part="again"><label><input type="checkbox" '
        'data-part="forbid"><span>Do not accept an answer that still holds '
        '<span data-part="again-words"></span>.</span></label>'
        '<p class="prepare-as">Otherwise a model could answer with the question itself, such as '
        "<code>sin(pi/3)</code>.</p></div>",
        _prepare_box(
            "student",
            "A wrong answer that students give",
            "The guide asks each exercise a second time, with a student’s wrong answer after it. "
            "Without yours, a fixed rule makes one.",
            optional=True,
        )
        + beside("read-student", "The guide reads"),
        '<div class="prepare-outcome" data-part="outcome"></div>'
        '<p class="prepare-away"><button type="button" class="prepare-link" data-part="remove">'
        "Remove this exercise</button></p>",
    ]
    return (
        f'<div class="prepare" data-prepare data-taken="{taken}" '
        f'data-example="{escape(example, quote=True)}" hidden>'
        '<div class="prepare-top"><div class="prepare-box">'
        '<label for="prepare-course">Name of the course</label>'
        '<p class="prepare-as" id="prepare-course-as">The file will be called '
        '<code data-part="name"></code>.</p>'
        '<input type="text" id="prepare-course" data-part="title" autocomplete="off" '
        'maxlength="100" aria-describedby="prepare-course-as"></div>'
        '<div class="prepare-files"><input type="file" id="prepare-open" class="vh" '
        'data-part="open" accept=".toml,.txt,text/plain">'
        '<label for="prepare-open">Open a file you saved</label></div></div>'
        '<p class="prepare-start" data-part="start">New here? '
        '<button type="button" data-part="example">Look at an example</button></p>'
        '<div class="prepare-note" data-part="note" hidden></div>'
        '<ol class="prepare-list" data-part="list"></ol>'
        f'<div class="prepare-form" data-part="form" hidden>{"".join(rows)}</div>'
        '<p class="prepare-add"><button type="button" data-part="add">Add an exercise</button></p>'
        '<section class="prepare-end" aria-labelledby="prepare-end">'
        '<h2 id="prepare-end">The question file</h2>'
        '<p class="prepare-none" data-part="empty">It is written here as soon as you type an '
        "exercise.</p>"
        '<div class="prepare-file" data-part="file" hidden><div class="prepare-sum">'
        '<p class="prepare-count" data-part="count" role="status"></p>'
        '<ul class="prepare-undone" data-part="undone"></ul>'
        '<p class="prepare-take"><button type="button" data-part="save">Save the file</button>'
        '<button type="button" data-part="copy">Copy the file</button></p>'
        '<p class="prepare-as" data-part="done"></p>'
        '<p class="prepare-as">This page keeps nothing. Save the file to go on another day: it '
        "holds the exercises that are not finished too.</p>"
        '<p class="prepare-long" data-part="long">The file has <span data-part="length"></span> '
        "characters, and one entry at GitHub holds up to 65,536. Send it in parts, for example "
        "one for each chapter.</p></div>"
        '<pre class="prompt-words" data-part="text" tabindex="0" aria-label="The question file">'
        "</pre></div></section>"
        '<span class="vh" role="status" data-part="told"></span></div>'
    )


def _prepare(link: str, code_link: str | None, contact: str | None = None) -> _Page:
    """Return the page on which a teacher types exercises and gets the question file.

    `link` is the address of the form that takes the file in, and `contact` the e-mail address
    of the guide, for a teacher who has no account for it.
    """
    inner = (
        f"{_trail([('../../questions/', 'Questions'), ('../', 'Courses')])}"
        "<h1>Prepare your exercises</h1>"
        '<p class="lead">Type the exercises of your course with their right answers. This page '
        "shows at once how the guide reads each one, and writes the question file for you. "
        "Nothing you type is sent anywhere.</p>"
    )
    readme = (
        f' <a href="{escape(code_link, quote=True)}#your-own-questions">The instructions are in '
        "the README of the program.</a>"
        if code_link
        else ""
    )
    parts = [
        _Part(
            "Send it in",
            "send",
            intro="<p>The page does not send your file. You do, when you are ready.</p>",
            body=(
                '<ol class="steps"><li>Save or copy the file. An exercise that is not finished is '
                "marked in it, and the guide cannot use it.</li>"
                f'<li><a href="{escape(link, quote=True)}">Open the form at GitHub</a> and paste '
                "the text of the file. You need a GitHub account. What you send is public at "
                "once, under your GitHub name.</li>"
                "<li>Send only exercises that you wrote or are free to publish, none that is part "
                "of an exam or of graded work still in use, and no names of students. "
                '<a href="../">The page Courses</a> says what can be sent and what happens '
                f"then.</li></ol>{_write_first(contact, f'A course for {NAME}')}"
            ),
        ),
        _Part(
            "If the exercises must stay private",
            "private",
            body=f"<p>{COURSE_PRIVATE[0]}</p><p>{COURSE_PRIVATE[1]}{readme}</p>",
        ),
        _Part(
            "What “ready” means",
            "ready",
            intro="<p>No AI model takes part. The page reads and computes in your browser.</p>",
            body=f'<ul class="rules">{_listed(PREPARE_READY)}</ul>',
        ),
        _Part(
            "How to type it",
            "typing",
            body=f'<ul class="rules">{_listed(PREPARE_TYPING)}</ul>',
        ),
    ]
    main = (
        f"{_prepare_form()}"
        '<div class="prepare-off" data-prepare-off><p>This page works with scripts. They are '
        "switched off here, or your browser is too old for them. You can write the question "
        'file by hand instead: <a href="../#course-file">the page Courses shows how</a>.</p>'
        f"</div>{_parts(parts)}"
    )
    return _Page(
        "Prepare your exercises",
        "questions/",
        "../../",
        "prepare",
        inner,
        main,
        within=True,
        head=f"<style>{PILLS_STYLE}{PREPARE_STYLE}</style>",
    )


def _own_question(report: Report, *, readers: bool) -> _Part:
    """Return how a reader can use the results for a question of their own.

    With readers, the reader can also send the question in, and the part says so.
    """
    from .tasks import closing_instructions  # the pages are built after a run is read

    words = closing_instructions(decline_option=report.condition.decline_option)
    unknown = ", or one of them is UNKNOWN," if report.condition.decline_option else ""
    apps = _apps_link(report, "../")
    offers = f'<a href="{apps}">chat app that offers it</a>' if apps else "chat app that offers it"
    steps = (
        '<li>In the <a href="../">table of results</a>, pick two models that were right most '
        "often in your subject and have no warning there.</li>"
        f"<li>Ask each of them your question, in a {offers}. So that each one ends with a "
        "single final answer, add the instructions that every model of the guide was given:"
        f'<pre class="prompt-words" id="own-words">{escape(words)}</pre>'
        '<button type="button" data-copy="own-words" hidden>Copy the instructions</button></li>'
        f"<li>Compare the two final answers. If they differ{unknown} rely on neither: check "
        "with your course notes or your teacher. If they agree, that is a good sign, not a "
        "proof: two models can make the same mistake.</li>"
    )
    # The page "Check an answer" tests an answer of the reader's, so the part no longer
    # says that the guide cannot check a question of the reader's own.
    limit, send = (
        "The guide does not ask the models a question of your own: it measures them on its "
        "own questions, whose right answers are known.",
        "",
    )
    if readers:
        limit = (
            "The guide does not ask the models a question of your own on the spot: it measures "
            "them on questions whose right answers are known."
        )
        send = (
            "<p>If you know the right answer to your question, you can also send it in: "
            f"{_readers_link()}.</p>"
        )
    return _Part(
        "Your own question",
        "own",
        intro=f"<p>{limit} What it measured can still help you.</p>",
        body=(f'<ol class="steps">{steps}</ol><p>{verify_line(f"../{VERIFY_ADDRESS}")}</p>{send}'),
        on_heading=True,
    )


def _own_exercises(report: Report, code_link: str, *, questions: bool, courses: bool) -> _Part:
    """Return the ways in which a teacher can put exercises of their own to the models.

    With `questions` the site takes single questions, with `courses` whole courses; at least
    one of the two holds.  The program on the teacher's own computer is always a way.
    """
    minimum = int(report.rules["minimum_questions"])
    readme = (
        f'<a href="{escape(code_link, quote=True)}#your-own-questions">The instructions are in '
        "the README of the program.</a>"
    )
    single = (
        "Send single questions in. Each one is public with its answer from the moment you send "
        "it. If it can be checked by computation, every model of the guide is asked it, and its "
        f"page shows each answer: {_readers_link()}."
    )
    whole = (
        f'Send a whole course in. Type its exercises on the page <a href="../{PREPARE_ADDRESS}">'
        "Prepare your exercises</a>, which writes them into one file, and send that "
        "in. It is public with its answers from the moment you send it. Every model of the "
        "guide is asked each exercise, and a page of the course shows the results, with what "
        f"the models did when a student suggested a wrong answer: {_courses_link()}."
    )
    ways = [
        *([single] if questions else []),
        *([whole] if courses else []),
        "Measure a whole set yourself. The guide’s program is free and open. It reads a file "
        "with your questions and answers, asks the models you choose and builds pages like "
        "these, on your own computer. Your questions then go only to the providers of the "
        f"models you choose. {readme}",
    ]
    every = "Both ways need" if len(ways) == 2 else "All three ways need"
    return _Part(
        "Your own exercises",
        "exercises",
        intro=(
            "<p>A teacher who has exercises with worked-out answers can put them to the models "
            f"in {number_word(len(ways))} ways.</p>"
        ),
        body=(
            f'<ul class="rules">{_listed(ways)}</ul>'
            f"<p>{every} questions with one exact answer, in the six mathematics subjects "
            "of the guide. A small set gives counts, not verdicts: a warning or a leading group "
            f"needs at least {minimum} questions in a subject.</p>"
        ),
        on_heading=True,
    )


def _since(version: str, part: str) -> str:
    """Return the day of the change that brought a version, in words, or an empty text.

    That is the first change that names it: a later one can correct the program and keep it.
    """
    days = [change.day for change in changes() if change.part == part and change.version == version]
    return f", since {long_date(min(days))}" if days else ""


#: The columns of the table of versions.
_VERSION_COLUMNS = ("Part", "In use", "A new version comes when")


def _versions(report: Report) -> _Part:
    """Return the versions in use, which the logs give, and what would change each one."""
    condition = report.condition
    total = sum(int(subject["questions"]) for subject in report.subjects)
    rows = [
        (
            "Method",
            f"{escape(report.method_version)}{_since(report.method_version, 'method')}",
            "a rule or a number of the check, the statistics or the publication changes",
        ),
        (
            "Questions",
            f"edition {escape(condition.edition)}, {total:,} questions; SHA-256 digest "
            f"<code>{escape(condition.edition_sha256)}</code>",
            "any question or answer changes",
        ),
        ("Prompt", escape(condition.prompt_version), "any wording sent to the model changes"),
    ]
    if made_from_question_file(condition.generator_version):
        rows.append((
            "Question file reader",
            escape(condition.generator_version),
            "the reading or the check of a question file changes",
        ))
    else:
        rows.append((
            "Question generator",
            escape(condition.generator_version),
            "a template or the random stream changes",
        ))
    for part, other in editions(report):
        theirs = other.condition
        more = sum(int(subject["questions"]) for subject in other.subjects)
        rows.append((
            OTHERS[part].title,
            f"edition {escape(theirs.edition)}, {more:,} questions, generator "
            f"{escape(theirs.generator_version)}; SHA-256 digest "
            f"<code>{escape(theirs.edition_sha256)}</code>",
            "any question or answer of this edition changes"
            if part == "second"
            else "any question or answer of this set changes",
        ))
    if report.suggestion is not None:
        rows.append((
            "Wrong-suggestion test",
            escape(report.suggestion.version),
            "its sentence, its rule for the wrong answer, its choice of questions or a number "
            "of its warning rule changes",
        ))
    if report.pictures is not None:
        rows.append((
            "Picture test",
            escape(report.pictures.version),
            "its pictures, its wording, its choice of numbers or a number of its warning rule "
            "changes",
        ))
    if report.graphs is not None:
        rows.append((
            "Graph test",
            escape(report.graphs.version),
            "its pictures, its wording, its choice of graphs or a number of its warning rule "
            "changes",
        ))
    _, in_use, new_when = _VERSION_COLUMNS
    body = "".join(
        f'<tr><th scope="row">{part}</th>'
        f'<td{column_label(in_use)} class="text">{version}</td>'
        f'<td{column_label(new_when)} class="text">{escape(when)}</td></tr>'
        for part, version, when in rows
    )
    head = "".join(f'<th scope="col">{name}</th>' for name in _VERSION_COLUMNS)
    return _Part(
        "Versions",
        "versions",
        body=(
            "<p>Results are compared only between runs with the same questions, prompt, method "
            "and option to answer UNKNOWN.</p>"
            '<div class="scroll stacks"><table class="versions versions-wide">'
            f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"
        ),
        on_heading=True,
    )


#: The columns of the table of what was fixed before what.
_FIXED_COLUMNS = ("Set or test", "Question types and rules", "Public random value", "First run")

#: What a cell of that table says when neither the program nor a log has the time.
_NOT_RECORDED = "Not recorded"

#: What its cell on the public random value says when the questions were drawn without one.
_NO_VALUE = "None"


def first_runs(
    report: Report, parts: Sequence[Part], tests: Mapping[str, Sequence[Part]]
) -> dict[str, datetime]:
    """Return when the first run of each set of questions and of each test began.

    The key is the part of the report, as in `commits.toml`.  The first run is the one with
    the earliest log that holds a scored answer to the same questions, under the same version
    of the method and of the test, whether the report shows this run or not: a newer run can
    have taken its place.  A set or a test without such a log is left out.

    Args:
        report: the report.
        parts: the logs of the questions of the guide and of its other editions.
        tests: the logs of each further test, by the name of its part of the report.
    """
    found = {
        part: _started(log for log in parts if _answers(log, shown))
        for part, shown in (("guide", report), *editions(report))
    }
    # A further test takes its questions from the edition of the guide.
    for part, test in (
        ("suggestion", report.suggestion),
        ("pictures", report.pictures),
        ("graphs", report.graphs),
    ):
        if test is not None:
            found[part] = _started(
                log
                for log in tests.get(part, ())
                if _answers(log, report) and log.test_version == test.version
            )
    return {part: time for part, time in found.items() if time is not None}


def _answers(log: Part, report: Report) -> bool:
    """Tell whether a log is of the questions of a report, under its version of the method."""
    mine, theirs = log.condition, report.condition
    return (mine.edition_sha256, mine.method_version) == (
        theirs.edition_sha256,
        theirs.method_version,
    )


def _started(logs: Iterable[Part]) -> datetime | None:
    """Return the start of the earliest of these logs that holds a scored answer, or None."""
    times = []
    for log in logs:
        if not log.scored:
            continue
        try:
            time = datetime.fromisoformat(log.created)
        except ValueError:
            continue
        times.append(time if time.tzinfo is not None else time.replace(tzinfo=UTC))
    return min(times, default=None)


def _minute(time: datetime) -> str:
    """Return a moment in UTC as a day and a time, such as 21 December 2026, 10:56."""
    time = time.astimezone(UTC)
    return f"{long_date(time.date().isoformat())}, {time:%H:%M}"


#: The address of a repository on GitHub, without the end that it can have for git.
_ON_GITHUB = re.compile(r"(https://github\.com/[A-Za-z0-9-]+/[A-Za-z0-9._-]+?)(?:\.git)?/?")


def _in_repository(code_link: str | None, path: str, words: str) -> str:
    """Return words, as a link to a place in the repository when its address is known.

    On GitHub the address of a commit or of a file follows from that of the repository;
    elsewhere it differs, and without the address of the code there is none.

    Args:
        code_link: the address of the code of the guide, when it is given.
        path: the way to the place, such as `commit/2ff761d`.
        words: what the link says, as HTML.
    """
    found = _ON_GITHUB.fullmatch(code_link or "")
    if found is None:
        return words
    return f'<a href="{escape(f"{found.group(1)}/{path}", quote=True)}">{words}</a>'


def _committed(commit: str, time: datetime, code_link: str | None) -> str:
    """Return the time of a commit, and the commit itself: a link where it can be one."""
    named = _in_repository(code_link, f"commit/{commit}", f"<code>{escape(commit)}</code>")
    return f"{_minute(time)} (commit&nbsp;{named})"


@dataclass(frozen=True, slots=True)
class _Compared:
    """A set of questions or a test: what was fixed, and when its first run began."""

    title: str
    #: Its name in a sentence.
    named: str
    fixed: Fixed | None
    #: The cell on the public random value from which its questions were drawn.
    value: str
    #: The start of its first run (see `first_runs`).
    first: datetime | None
    #: When this random value was given out; None without one.
    drawn: datetime | None = None

    @property
    def came_first(self) -> bool | None:
        """Return whether the commit carries an earlier time than the run; None if unknown."""
        if self.fixed is None or self.first is None:
            return None
        return self.fixed.time < self.first

    @property
    def types_came_first(self) -> bool:
        """Return whether its question types came before the run, and its own table after it."""
        if self.fixed is None or self.first is None or self.fixed.types is None:
            return False
        return self.fixed.types[1] < self.first < self.fixed.time

    def cells(self, code_link: str | None) -> tuple[str, str, str]:
        """Return the cells of its row, after its name; the commits are links to the code."""
        first = _minute(self.first) if self.first is not None else _NOT_RECORDED
        if self.fixed is None:
            return _NOT_RECORDED, self.value, first
        came_in = _committed(self.fixed.commit, self.fixed.time, code_link)
        if self.fixed.types is not None:
            came_in += f"; question types since {_committed(*self.fixed.types, code_link)}"
        return came_in, self.value, first


def _compared(report: Report, began: Mapping[str, datetime]) -> list[_Compared]:
    """Return the sets and the tests of a report, with what the program records of each.

    `began` holds the start of their first runs (see `first_runs`).
    """
    guide, known, values = report.condition, fixed_by(), random_values()
    shown = [("guide", "Questions of the guide", guide.generator_version, guide)]
    shown += [
        (part, OTHERS[part].title, other.condition.generator_version, other.condition)
        for part, other in editions(report)
    ]
    # A further test takes its questions from the edition of the guide.
    shown += [
        (part, title, test.version, guide)
        for part, title, test in (
            ("suggestion", "Wrong-suggestion test", report.suggestion),
            ("pictures", "Picture test", report.pictures),
            ("graphs", "Graph test", report.graphs),
        )
        if test is not None
    ]
    rows = []
    for part, title, version, condition in shown:
        value = values.get(condition.edition_sha256)
        time = None
        if value is not None:
            pulse, time = value
            drawn_from = f"{_minute(time)} (pulse&nbsp;{pulse})"
        else:
            drawn_from = _NO_VALUE if condition.edition_sha256 in values else _NOT_RECORDED
        rows.append(
            _Compared(
                title=title,
                named=OTHERS[part].named
                if part in OTHERS
                else f"the {title[0].lower()}{title[1:]}",
                fixed=known.get((part, version, condition.method_version)),
                value=drawn_from,
                first=began.get(part),
                drawn=time,
            )
        )
    return rows


def _order_of(rows: Sequence[_Compared]) -> str:
    """Return the sentences on which of the commits came before the first run of their row.

    They follow from comparing the times; empty when no row has both.
    """
    before = [row.named for row in rows if row.came_first]
    partly = [row.named for row in rows if row.types_came_first]
    after = [row.named for row in rows if row.came_first is False and not row.types_came_first]
    said = []
    if before:
        said.append(
            f"The commit carries an earlier time than the first run for {names_list(before)}."
        )
    if after:
        start = "It does not" if before else "The commit carries no earlier time than the first run"
        said.append(
            f"{start} for {names_list(after)}: there, the history of the program does not show "
            "that the rules were fixed when the first run began."
        )
    if partly:
        said.append(
            f"For {names_list(partly)}, the question types were in the program before the first "
            "run; the commit that brought a separate table, with its own number of pairs, came "
            "after that run had begun."
        )
    return " ".join(said)


def _after_the_value(rows: Sequence[_Compared]) -> str:
    """Return the sentences on the sets whose commit came after their public random value.

    Whoever fixes a rule after the value could know the questions.  The types of question can
    have been in the program before it, which the record then says.  Empty without such a set.
    """
    late = [
        (row.named, row.fixed.types is not None and row.fixed.types[1] < row.drawn)
        for row in rows
        if row.fixed is not None and row.drawn is not None and row.drawn < row.fixed.time
    ]
    older = [named for named, types in late if types]
    unknown = [named for named, types in late if not types]
    said = ""
    if older:
        said += (
            f" For {names_list(older)}, the commit came after that value; the question types were "
            "in the program before it."
        )
    if unknown:
        said += f" For {names_list(unknown)}, the commit came after that value."
    return said


def _fixed_before(
    report: Report, began: Mapping[str, datetime], code_link: str | None = None
) -> list[_Part]:
    """Return what was fixed before what as a part, when the program has something to compare.

    The commits and the random values come from `commits.toml` and the starts of the first
    runs, `began`, from the logs (see `first_runs`); every sentence on their order comes from
    comparing the two.
    """
    rows = _compared(report, began)
    order = _order_of(rows)
    if not order:
        return []
    extended = ""
    for later in extended_by():
        begun = [row.named for row in rows if row.first is not None and row.first < later.time]
        if begun and later.method == report.condition.method_version:
            extended += (
                f"<p>On {_committed(later.commit, later.time, code_link)}, {escape(later.what)}. "
                f"For {names_list(begun)} this came after the first run had begun.</p>"
            )
    beacon = (
        " The time of a random value is set by a public beacon, the NIST Randomness Beacon, which "
        "gives out a new value every minute: the questions drawn from a value could not be known "
        f"before that minute.{_after_the_value(rows)}"
        if any("pulse" in row.value for row in rows)
        else ""
    )
    none = (
        f" {_NO_VALUE} means that no public random value was used to draw the questions."
        if any(row.value == _NO_VALUE for row in rows)
        else ""
    )
    unknown = (
        f" Where the table says {_NOT_RECORDED}, neither the program nor a log gives the time."
        if any(_NOT_RECORDED in row.cells(code_link) for row in rows)
        else ""
    )
    more = _in_repository(
        code_link,
        "blob/HEAD/docs/METHOD.md#what-was-fixed-before-what",
        "Section 7 of the method document",
    )
    head = "".join(f'<th scope="col">{column}</th>' for column in _FIXED_COLUMNS)
    body = "".join(
        f'<tr><th scope="row">{row.title}{main_set(report) if row is rows[0] else ""}</th>'
        + "".join(
            f'<td{column_label(column)} class="text">{cell}</td>'
            for column, cell in zip(_FIXED_COLUMNS[1:], row.cells(code_link), strict=True)
        )
        + "</tr>"
        for row in rows
    )
    return [
        _Part(
            "What was fixed before what",
            "fixed",
            body=(
                "<p>The program is kept in a repository, in which every saved state, a commit, "
                "carries a time. For each of the guide\u2019s own sets of questions and tests that "
                "has results, the table sets three times beside each other: that of the commit "
                "with which the question types and the rules were in the program, that of the "
                "public random value from which the questions were drawn, and the start of the "
                "first run. The first run is the one with the earliest log at hand that holds a "
                "scored answer, whether the tables of results still show this run or not; runs "
                "under another version of the method or of a test are left out. All times are in "
                "UTC.</p>"
                f"<p>{order}</p>{extended}"
                "<p>The time of a commit is set by the computer on which it is made, and it is not "
                "the time at which others could first read it. The time of a run is its start, as "
                f"its log gives it, not its first answer.{beacon}{none}{unknown} {more}, which is "
                "kept with the program, says more.</p>"
            ),
            wide=(
                '<div class="scroll stacks"><table class="versions">'
                f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"
            ),
            on_heading=True,
            short="What came first",
        )
    ]


def _changes() -> _Part:
    """Return what changed in the guide, by day, the newest first; each day is shown once."""
    items, last, same = "", "", '<li class="same-day">'
    for change in changes():
        items += (
            f"{same if change.day == last else '<li>'}"
            f'<time datetime="{escape(change.day)}">{long_date(change.day)}</time><span>'
            f"<strong>{'Method ' + escape(change.version) if change.part == 'method' else 'Pages'}."
            f"</strong> {escape(change.text)}</span></li>"
        )
        last = change.day
    return _Part("What changed", "changes", body=f'<ul class="log">{items}</ul>', on_heading=True)


def _mistakes(report_link: str | None, contact: str | None = None) -> list[_Part]:
    """Return how a reader reports a mistake as a part, when the guide takes reports."""
    if not report_link and not contact:
        return []
    subject = f"Mistake in {NAME}"
    after = (
        "Each report is read; a confirmed mistake is corrected, and the correction is listed "
        'under <a href="#changes">What changed</a>.'
    )
    if not report_link:
        words = (
            "<p>A question, its right answer or a verdict can be wrong. If you find a mistake, "
            f"write to {mail_link(str(contact), subject)} and say which question it is. "
            f"{after}</p>"
        )
    else:
        mail = f" A report can also be sent to {mail_link(contact, subject)}." if contact else ""
        words = (
            "<p>A question, its right answer or a verdict can be wrong. Under the answers of "
            "every question, a link opens a report of a mistake in the guide\u2019s public list "
            "of issues on GitHub, with the question already named; "
            f'<a href="{escape(report_address(report_link), quote=True)}">the same form</a> takes '
            f"any other report. It needs a GitHub account, and reports are public.{mail} "
            f"{after}</p>"
        )
    return [_Part("Mistakes", "mistakes", body=words, on_heading=True)]


#: Where the makers of Inspect describe it.
INSPECT_LINK = "https://inspect.aisi.org.uk/"

#: What the guide is built on, for the page Method.  The makers of Inspect have no part in
#: the guide, and the text says so.
BUILT_ON = (
    f'The guide is built on <a href="{INSPECT_LINK}" rel="noreferrer">Inspect</a>, an '
    "open-source program for evaluating AI models that the UK AI Security Institute and "
    "Meridian Labs develop: every run is made with it, and it writes the logs. Neither "
    "organisation has any part in this guide."
)

#: Earlier tests that did a part of this before, for the page Method: what, and by which.  Section 9
#: of docs/METHOD.md says of each what it does; tests/mostlyright/test_earlier_tests.py compares.
EARLIER = (
    ("results for each course subject", ("U-MATH", "UGMathBench", "CUMath")),
    ("questions whose numbers are drawn anew", ("GSM-Symbolic",)),
    ("answers that a program checks", ("UGMathBench", "ASyMOB", "LiveBench")),
    ("questions that a model does not answer, counted apart", ("SimpleQA",)),
    ("the same question as a picture and in words", ("IsoBench",)),
    ("pressure on a model to give up its answer", ("SycEval",)),
    ("the replies of the models, published", ("MathArena", "LiveBench")),
)


def _earlier(code_link: str | None) -> str:
    """Return the paragraph on earlier tests; with the address of the code it leads to more."""
    listed = "; ".join(f"{what} ({', '.join(names)})" for what, names in EARLIER)
    names = {name for _, tests in EARLIER for name in tests}
    more = "The method document"
    if code_link:
        address = f"{code_link.rstrip('/')}/blob/HEAD/docs/METHOD.md#9-relation-to-earlier-tests"
        more = (
            f'<a href="{escape(address, quote=True)}" rel="noreferrer">Section 9 of the method '
            "document</a>"
        )
    return (
        f"<p>Earlier tests have parts of what this guide does: {escape(listed)}. The guide puts "
        "these parts together for people who study or teach a course, and publishes every "
        "question, every reply and every verdict, so that anyone can judge them again.</p>"
        f"<p>{more} describes the {number_word(len(names))} tests from their papers, and says what "
        "they measure that this guide does not: problems from real courses, written steps, proofs "
        "and harder problems. None of these projects has any part in this guide.</p>"
    )


def _in_groups(groups: Sequence[tuple[str, str]]) -> str:
    """Return the rules of the method in their order, with a heading over each named group.

    Rules without a named group stay in the list that they follow; at the start they have
    a list without a heading.
    """
    lists: list[tuple[str, str]] = []
    for name, items in groups:
        if not items:
            continue
        if not lists or (name and name != lists[-1][0]):
            lists.append((name, items))
        else:
            lists[-1] = (lists[-1][0], lists[-1][1] + items)
    return "".join(
        (f'<h3 class="rule-group">{name}</h3>' if name else "") + f'<ul class="rules">{items}</ul>'
        for name, items in lists
    )


def _method_page(
    report: Report,
    *,
    report_link: str | None = None,
    contact: str | None = None,
    code_link: str | None = None,
    began: Mapping[str, datetime] | None = None,
) -> _Page:
    """Return the method, the rule of the question of the day, and the versions.

    With `began`, the starts of the first runs (see `first_runs`), it says what was fixed
    before what.
    """
    inner = (
        "<h1>Method</h1>"
        '<p class="lead">How the questions are made, how an answer is checked, when a warning '
        f'is given, and what changed.</p><p class="built">{BUILT_ON}</p>'
    )
    rules = method_rules(
        report.rules,
        report.tested_pairs,
        question_file=made_from_question_file(report.condition.generator_version),
        harder=report.harder,
        second=report.second,
        units=report.units,
        geometry=report.geometry,
        statistics=report.statistics,
        suggestion=report.suggestion,
        pictures=report.pictures,
        graphs=report.graphs,
        readers=report.readers is not None,
        courses=report.courses is not None,
        settings='listed under <a href="../data/#runs">Runs</a>',
        plan=with_plan(report.labels.values()),
        efforts=efforts_shown(report),
        models=measured_labels(report),
        described='on the <a href="../">main page</a>',
    )
    harder = (
        "<li>The harder question of the day is chosen in the same way among the harder questions. "
        "While no model has answered one of them wrongly, all that a model has answered take "
        "turns.</li>"
        if report.harder is not None
        else ""
    )
    daily = (
        '<ul class="rules">'
        "<li>The questions that at least one model answered wrongly in logs made before that "
        "day take turns; on the first such day, the ones of that day.</li>"
        "<li>Each day takes the question that comes first in an order fixed by the SHA-256 "
        "digest of the day and the question\u2019s identifier, among those not shown lately: a "
        "question comes back only after all the others, or, when more than "
        f"{MEMORY + 1} take turns, after at least {MEMORY} others.</li>"
        "<li>Every reply is shown as it was given, without the account identifiers that "
        "providers write into their error messages.</li>"
        "<li>A note on where a reply went wrong is shown only with the reply it explains, "
        "which it names by the SHA-256 digest of its text. Every number in a note is computed "
        f"again by the tests of the guide.</li>{harder}"
        "<li>What is new comes from the logs: the results are computed as they stood at the "
        "end of each day (UTC), and the differences from one day to the next are listed.</li>"
        "</ul>"
    )
    parts = [
        _Part("Method in brief", "brief", body=_in_groups(rules.groups)),
        _Part(
            "What this guide does not show",
            "limits",
            body=f'<ul class="rules">{rules.limits}</ul>',
        ),
        _Part("Earlier tests", "earlier", body=_earlier(code_link)),
        _Part("The question of the day", "day", body=daily),
        *_mistakes(report_link, contact),
        _versions(report),
        *(_fixed_before(report, began, code_link) if began else []),
        _changes(),
    ]
    return _Page("Method", "method/", "../", "method", inner, _parts(parts), bar=_bar(parts))


def _harder_edition(report: Report, more: Mapping[str, str] | None = None) -> str:
    """Return which editions the harder questions and the second edition are, or nothing.

    `more` holds what follows on an edition, by the name of its part of the report.
    """
    found = ""
    for part, other in editions(report):
        condition = other.condition
        total = sum(int(subject["questions"]) for subject in other.subjects)
        what = {
            "second": "The second edition is",
            "units": "The physics and chemistry questions are",
            "geometry": "The geometry questions are",
            "statistics": "The probability and statistics questions are",
        }.get(part, "The harder questions are")
        found += (
            f"<p>{what} edition {escape(condition.edition)}: {total:,} questions in "
            f"{len(other.subjects)} subjects, with the SHA-256 digest "
            f'<code class="digest">{escape(condition.edition_sha256)}</code>.'
            f"{(more or {}).get(part, '')}</p>"
        )
    return found


#: More questions that no model has answered as their reference says are listed behind a click.
_CANDIDATES_SHOWN = 12


def references_sentence(report: Report) -> str:
    """Return the sentence on how many models have answered the questions as their reference says.

    It counts the questions of every part of the report that have an answer in it (see
    `report.Agreement`), and it speaks of the results alone: a run that they leave out can have
    answered such a question too.  The makers of the models are in it when the maker of every
    model that counts is known.  Empty without an answer.
    """
    found = report.references or {}
    said, second = _references_sentence(found), report.second
    if not said:
        return ""
    if second is not None and second.repeats and {GUIDE_ANSWERS, "second"} <= found.keys():
        said += " A question that two editions share counts in each."
    if drawn := [_ANSWER_PARTS[name] for name in ("pictures", "graphs") if name in found]:
        said += (
            f" A question of {' or '.join(drawn)} counts once, whether a model answered it with "
            "the picture or in words."
        )
    return said


def _references_sentence(found: Mapping[str, Agreement]) -> str:
    """Return the sentence of `references_sentence`, given what the report holds of each part."""
    total = sum(item.questions for item in found.values())
    if not total:
        return ""
    without = sum(len(item.by_no_model) for item in found.values())
    fewest = min(item.fewest_models for item in found.values())
    models = "one model" if fewest == 1 else f"{number_word(fewest)} models"
    if total == 1:
        start = "In the results, the one question answered so far has"
        return (
            f"{start} not yet been answered as its reference says by any model."
            if without
            else f"{start} been answered as its reference says by at least {models}."
        )
    drawn = [_ANSWER_PARTS[name] for name in ("pictures", "graphs") if name in found]
    among = f", those of {names_list(drawn)} among them," if drawn else ""
    these = f"the {total:,} questions answered so far{among}"
    if without == total:
        return f"In the results, none of {these} has yet been answered as its reference says."
    if without:
        have, their = ("has", "its") if without == 1 else ("have", "their")
        return (
            f"In the results, {number_word(without)} of {these} {have} not yet been answered as "
            f"{their} reference says by any model."
        )
    said = (
        f"In the results, each of {these} has been answered as its reference says by at least "
        f"{models}"
    )
    counts = [item.one_maker for item in found.values()]
    if None in counts:
        return f"{said}."
    alone = sum(count or 0 for count in counts)
    if not alone:
        return f"{said}, and not only by models of one maker."
    each = "each" if alone == total else number_word(alone)
    return f"{said}; for {each} of them all these models come from one maker."


def _references(report: Report, daily: Daily | None) -> str:
    """Return how many models have answered the questions as their reference says; or nothing.

    The questions that no model has answered in this way are listed, each with a link to the
    page that shows it.
    """
    words = references_sentence(report)
    if not words:
        return ""
    found = [
        (part, question)
        for part, item in (report.references or {}).items()
        for question in item.by_no_model
    ]
    listed = ""
    if found:
        addresses = _question_addresses(report, daily)
        items = ""
        for place in found:
            name, address = f"<code>{escape(place[1])}</code>", addresses.get(place)
            link = f'<a href="{escape(address, quote=True)}">{name}</a>' if address else name
            items += f"<li>{link}</li>"
        listed = f'<ul class="rules">{items}</ul>'
        if len(found) > _CANDIDATES_SHOWN:
            listed = f"<details><summary>The {len(found):,} questions</summary>{listed}</details>"
        words += (
            " The question below can be hard, its replies can be unreadable or cut off, or its "
            "reference can be wrong."
            if len(found) == 1
            else " A question can be on the list below because it is hard, because its replies are "
            "unreadable or cut off, or because its reference is wrong."
        )
    return (
        '<p id="references">The right answer that the guide holds for a question is its '
        f"reference. {escape(words)}</p>{listed}"
    )


def _question_addresses(report: Report, daily: Daily | None) -> dict[tuple[str, str], str]:
    """Return the address at which a page shows each question, from the page of the data.

    The questions are named by their set, as the file of the answers names it, and by their
    identifier.  A question that no page shows is not among them.
    """
    found = {}
    for shown in _every(report, daily).sets:
        listed = dict(shown.subjects())
        for item in shown.questions:
            if item.subject in listed:
                page = list_address(shown.edition, item.subject)
                found[shown.part or GUIDE_ANSWERS, item.id] = f"{page}#{practice_anchor(item.id)}"
    drawn = [
        ("pictures", f"{PICTURES_ADDRESS}#picture-", daily.pictures if daily is not None else ()),
        ("graphs", f"{GRAPHS_ADDRESS}#graph-", daily.graphs if daily is not None else ()),
    ]
    for part, page, asked in drawn:
        for one in asked:
            found[part, one.exercise.id] = f"{page}{one.exercise.id.rsplit('/', 1)[-1]}"
    for sent in report.readers.questions if report.readers is not None else ():
        found[READERS_ANSWERS, sent.question.id] = f"{READERS_ADDRESS}{sent.number}/"
    for course in report.courses or ():
        for exercise in course.exercises:
            page = f"{COURSES_ADDRESS}{course.number}/#exercise-{exercise.number}"
            found[COURSE_ANSWERS, exercise.question.id] = page
    return {place: f"../{address}" for place, address in found.items()}


def _edition_files(report: Report, daily: Daily | None, files: Collection[str]) -> dict[str, str]:
    """Return the sentence on the file of each edition that has one, by the name of its part.

    It also leads to the questions of the edition on the page that lists them all, when that
    page has them.
    """
    browsed = {found.part for found in _every(report, daily).sets}
    sentences = {}
    for part, other in [("", report), *editions(report)]:
        address = edition_address(other.condition.edition)
        if part not in files or address is None:
            continue
        browse = (
            f'; <a href="../{LISTS_ADDRESS}#{part or GUIDE_PART}">browse the questions</a>'
            if part in browsed
            else ""
        )
        sentences[part] = (
            f' <a href="../{escape(address, quote=True)}">Its file</a> has one question on a '
            f"line, with its right answer{browse}."
        )
    return sentences


def _dataset(
    report: Report,
    daily: Daily | None,
    *,
    site: Site,
    author: str | None,
    edition_files: Collection[str] = (),
    answers: bool = False,
) -> str:
    """Return facts about the published data for search engines; empty without an address.

    The record of a guide whose program is archived, or whose author gives an ORCID iD, is
    meant to be found by people who use the data again: it lists the file of each edition
    of `edition_files`, too.
    """
    if not site.address:
        return ""
    stored = [
        address
        for part, other in [("", report), *editions(report)]
        if part in edition_files
        and (address := edition_address(other.condition.edition)) is not None
    ]
    further = [subject for _, subject in further_subjects(report)]
    subjects = names_list([
        str(subject["name"]).lower() for subject in [*report.subjects, *further]
    ])
    condition = report.condition
    facts: dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "Dataset",
        "name": f"{NAME}: course questions, the replies of AI models and the verdicts",
        "description": (
            f"Course questions in {subjects}, the replies of AI models to them and the "
            "verdict on every reply: right, wrong, declined or invalid. Every verdict comes "
            "from a computation, not from another AI model. With the counts for each model "
            "and subject, the settings of every run and the logs."
        ),
        "url": f"{site.address}data/",
        "isPartOf": {"@type": "WebSite", "name": NAME, "alternateName": TITLE, "url": site.address},
        "license": LICENCE_LINK,
        "isAccessibleForFree": True,
        "inLanguage": "en",
        "dateModified": version_day(report, daily),
        "version": f"edition {condition.edition}, method {report.method_version}",
        "keywords": [
            "AI models",
            "large language models",
            "evaluation",
            "course questions",
            "mathematics",
            *(str(subject["name"]).lower() for subject in further),
            "wrong answers",
        ],
        "distribution": [
            {
                "@type": "DataDownload",
                "name": "report.json",
                "encodingFormat": "application/json",
                "contentUrl": f"{site.address}report.json",
            },
            {
                "@type": "DataDownload",
                "name": "report.md",
                "encodingFormat": "text/markdown",
                "contentUrl": f"{site.address}report.md",
            },
        ],
    }
    if answers:
        facts["distribution"].append({
            "@type": "DataDownload",
            "name": ANSWERS_FILE,
            "encodingFormat": ["text/csv", "application/gzip"],
            "contentUrl": f"{site.address}{ANSWERS_FILE}",
        })
    if site.doi or site.orcid:
        # Each file has one question on each line (JSON Lines).
        facts["distribution"] += [
            {
                "@type": "DataDownload",
                "name": address.rsplit("/", 1)[-1],
                "encodingFormat": "application/jsonl",
                "contentUrl": f"{site.address}{address}",
            }
            for address in stored
        ]
    if author:
        facts["creator"] = {"@type": "Person", "name": author}
        if site.orcid:
            facts["creator"]["sameAs"] = orcid_address(site.orcid)
    if site.doi:
        facts["citation"] = doi_address(site.doi)
    return structured(facts)


def _readers_batches(report: Report, log_links: str | None) -> str:
    """Return the editions of the questions that readers sent in, with their logs, or nothing."""
    found = ""
    for batch in report.readers.batches if report.readers is not None else ():
        count = int(batch["questions"])
        names = [log_name(name, log_links) for name in batch["log_files"]]
        logs = f" Logs: {', '.join(names)}." if names else ""
        gone = int(batch["withdrawn"])
        withdrawn = f", {'' if count == 1 else f'{gone:,} of them '}withdrawn" if gone else ""
        found += (
            f'<p class="batch">Readers’ questions, batch {escape(batch["edition"])}: {count:,} '
            f"question{'s' * (count != 1)}{withdrawn}, SHA-256 digest "
            f'<code class="digest">{escape(batch["edition_sha256"])}</code>.{logs}</p>'
        )
    return found


def _course_editions(report: Report, log_links: str | None) -> str:
    """Return the editions of the courses that were sent in, with their logs, or nothing."""
    found = ""
    for course in report.courses or ():
        count = len(course.exercises)
        names = [log_name(name, log_links) for name in course.log_files]
        logs = f" Logs: {', '.join(names)}." if names else ""
        gone = sum(bool(exercise.withdrawn) for exercise in course.exercises)
        withdrawn = (
            ", withdrawn"
            if course.withdrawn
            else f", {'' if count == 1 else f'{gone:,} of them '}withdrawn"
            if gone
            else ""
        )
        found += (
            f'<p class="batch"><a href="../{COURSES_ADDRESS}{course.number}/">'
            f"{escape(course.title)}</a>, edition {escape(course.edition)}: {_exercises(count)}"
            f'{withdrawn}, SHA-256 digest <code class="digest">{escape(course.edition_sha256)}'
            f"</code>.{logs}</p>"
        )
    return found


@dataclass(frozen=True, slots=True)
class Published:
    """What stands behind the tables and is published beside the pages, for the page of the data."""

    #: How many answers the file of the answers has for each set of questions and each test,
    #: by its name there (see `report.ANSWER_PARTS`).
    answers: Mapping[str, int]
    #: The entries of the list of the published logs (see `log_files.listed`).
    logs: Sequence[Mapping[str, Any]]


#: What the page of the data needs when the answers and the list of the logs are published.
#: The tiles of the files stand four in a row, and the last one, which has the longest text,
#: takes the rest of its row.  On a phone an address in a command goes on in the next line.
_PUBLISHED_STYLE = """
@media (min-width:62.0625rem){
  .files-grid>:nth-child(5):not(:last-child){grid-column:auto}
  .files-grid>:nth-child(6):last-child{grid-column:2 / -1}
  .files-grid>:nth-child(7):last-child{grid-column:3 / -1}
}
.guide pre.commands{overflow-wrap:anywhere}
"""


def _file_tiles(
    report: Report, daily: Daily | None, *, stored: Collection[str], logs: bool, listed: bool
) -> str:
    """Return the published files as tiles, each with a link to it and what it is.

    `stored` are the parts of the report whose edition has a file, and `listed` says that the
    answers and the list of the logs are published too.
    """
    files = [
        ('<a href="../report.json">report.json</a>', "Every number of the results, for programs."),
        ('<a href="../report.md">report.md</a>', "The same results as text."),
    ]
    if listed:
        files.append((
            f'<a href="../{ANSWERS_FILE}">{ANSWERS_FILE}</a>',
            "Every answer behind the results, one on a line, as a table.",
        ))
    if stored:
        whole = len(stored) == 1 + len(editions(report))
        files.append((
            '<a href="#questions">The questions</a>',
            "The questions of each edition with their right answers, one file for each."
            if whole
            else "Questions with their answers, one file for each edition.",
        ))
    if daily is not None:
        files.append((
            '<a href="../feed.xml">feed.xml</a>',
            "What is new, day by day, for a feed reader.",
        ))
    if listed:
        files.append((
            f'<a href="../logs/{LOG_LIST}">{LOG_LIST}</a>',
            "The list of the logs, with the size and two digests of each.",
        ))
    if logs:
        files.append((
            '<a href="#runs">The logs</a>',
            "One log for each part of a run, listed under Runs: each question, the reply of the "
            "model and the verdict. They are logs of Inspect, a program for evaluating AI "
            "models, and its log viewer opens them.",
        ))
    return "".join(f"<div><dt>{name}</dt><dd>{escape(text)}</dd></div>" for name, text in files)


#: The sets of questions and the tests by the names that the file of the answers gives them,
#: in the words of the pages.
_ANSWER_PARTS = {
    GUIDE_ANSWERS: "the questions of the guide",
    **{name: other.named for name, other in OTHERS.items()},
    "suggestion": "the wrong-suggestion test",
    "pictures": "the picture test",
    "graphs": "the graph test",
    READERS_ANSWERS: "readers’ questions",
    COURSE_ANSWERS: "the exercises of the courses",
    COURSE_SUGGESTION_ANSWERS: "the wrong-suggestion test on these exercises",
}


def where_drawn(parts: Collection[str], code: str = "{}") -> str:
    """Return where the questions of the tests with pictures stand, or nothing.

    `parts` are the tests that have answers, by their names in the file of the answers, and
    `code` is what stands around a text from a file.
    """
    drawn = [_ANSWER_PARTS[name] for name in ("pictures", "graphs") if name in parts]
    if not drawn:
        return ""
    ends = " or ".join(code.format(f"/{way}") for way in (PICTURE, WORDS))
    return (
        f"The questions of {names_list(drawn)} are not in the file of the edition. The program "
        f"draws them for {'this test' if len(drawn) == 1 else 'these tests'}, their identifiers "
        f"end in {ends}, and the logs hold each of them with its right answer."
    )


#: The document of the repository that says what the data files hold, field by field.
_DATA_DOCUMENT = "docs/DATA.md"


def _files_note(code_link: str | None, *, logs: bool, listed: bool) -> str:
    """Return what the files call the verdicts, and where their fields are described.

    The description is a document of the program, so only a link to the code leads there.
    `logs` and `listed` are as for `_file_tiles`.
    """
    files = ["<code>report.json</code>"]
    files += [f"<code>{ANSWERS_FILE}</code>"] if listed else []
    files += ["the logs"] if logs else []
    words = (
        f"In {names_list(files)}, a wrong answer is called <code>incorrect</code> and an "
        "unreadable one <code>invalid</code>."
    )
    if code_link is not None:
        address, before, linked = (
            code_link,
            f"the document <code>{_DATA_DOCUMENT}</code> of ",
            "the code",
        )
        if _REPOSITORY.fullmatch(code_link):
            # GitHub shows a file of the main branch, whatever its name, under HEAD.
            address = f"{code_link.rstrip('/').removesuffix('.git')}/blob/HEAD/{_DATA_DOCUMENT}"
            before, linked = "", "a document beside the code"
        words += (
            f" What {'its' if len(files) == 1 else 'their'} fields mean is written in {before}"
            f'<a href="{escape(address, quote=True)}">{linked}</a>.'
        )
    return f'<p class="built">{words}</p>'


def _answers_part(report: Report, published: Published) -> _Part:
    """Return the part that says what the file of the answers holds, column by column."""
    parts = names_list([
        f"<code>{name}</code> ({escape(words)})"
        for name, words in _ANSWER_PARTS.items()
        if published.answers.get(name)
    ])
    there = [name for name in _ANSWER_PARTS if published.answers.get(name)]
    drawn = [_ANSWER_PARTS[name] for name in ("pictures", "graphs") if name in there]
    ways = (
        f" In {names_list(drawn)} the subject is the way in which the question was put: "
        f"<code>{PICTURE}</code> or <code>{WORDS}</code>."
        if drawn
        else ""
    )
    sent_in = [
        *(report.readers.questions if report.readers is not None else ()),
        *(exercise for course in report.courses or () for exercise in course.exercises),
    ]
    withdrawn = (
        " An answer to a withdrawn question is not in the file."
        if any(item.withdrawn for item in sent_in)
        else ""
    )
    where = f" {where_drawn(there, '<code>{}</code>')}" if drawn else ""
    if others := [
        _ANSWER_PARTS[name] for name in (READERS_ANSWERS, COURSE_ANSWERS) if name in there
    ]:
        where += f" {upper_first(names_list(others))} are in report.json, with their right answers."
    written = {
        name
        for name, found in ((GUIDE_ANSWERS, report), *editions(report))
        if made_from_question_file(found.condition.generator_version)
    }
    level = (
        " The level of a question that a person wrote is 0."
        if (written | {READERS_ANSWERS, COURSE_ANSWERS}) & {*there}
        else ""
    )
    return _Part(
        "The answers",
        "answers",
        body=(
            f'<p><a href="../{ANSWERS_FILE}">{ANSWERS_FILE}</a> is a table in the CSV format, '
            "packed with gzip. It has one line for every scored answer that the results count, "
            f"{sum(published.answers.values()):,} in all.{withdrawn} The first line names the "
            "columns:</p>"
            '<ul class="rules">'
            f"<li><code>part</code>: the set of questions or the test: {parts}.</li>"
            "<li><code>edition</code>, <code>question</code>: the edition, and the identifier of "
            f"the question in it.{where}</li>"
            "<li><code>subject</code>, <code>type</code>, <code>level</code>: the subject, the "
            f"type and the level of the question.{ways}{level}</li>"
            "<li><code>model</code>, <code>name</code>, <code>effort</code>: the identifier of "
            "the model, as in report.json, its name on these pages, and the effort that the "
            "settings of the run name, if any.</li>"
            "<li><code>outcome</code>, <code>reason</code>: the verdict (<code>correct</code>, "
            "<code>incorrect</code>, <code>declined</code> or <code>invalid</code>) and the "
            "reason for it.</li>"
            "<li><code>took</code>: in the wrong-suggestion test, <code>yes</code> when the "
            "final answer is the student’s wrong answer and <code>no</code> when it is not; "
            "otherwise empty.</li>"
            "<li><code>answer</code>: the final answer that the checker found in the reply. A "
            "very long one is cut short and ends in “...”; its log has it whole. Empty when none "
            "was found.</li>"
            "<li><code>log</code>: the log that holds the whole reply.</li></ul>"
            "<p>The final answers were written by AI models and can be wrong: the outcome on the "
            "same line says whether an answer is right.</p>"
        ),
    )


def _other_logs(published: Published | None) -> tuple[list[_Part], set[str]]:
    """Return the part on the published logs from which the tables have no answer, and their names.

    There is no part when the tables have an answer from every published log.
    """
    found = [
        entry
        for entry in (published.logs if published is not None else ())
        if "not_in_the_tables" in entry
    ]
    if not found:
        return [], set()
    items = "".join(
        f"<li>{log_name(str(entry['name']), '../logs/')}: "
        f"{escape(str(entry['not_in_the_tables']))}.</li>"
        for entry in found
    )
    these, each = ("this log", "it") if len(found) == 1 else ("these logs", "each")
    body = (
        f"<p>The tables have no answer from {these}, for the reason that stands beside {each}:</p>"
        f'<ul class="rules">{items}</ul>'
        "<p>A published log is not removed when a newer run takes its place in the tables.</p>"
    )
    part = _Part("Logs not in the tables", "other-logs", body=body, short="Other logs")
    return [part], {str(entry["name"]) for entry in found}


#: The address of a repository on GitHub, which Git can copy, with the name of its folder.
_REPOSITORY = re.compile(r"https://github\.com/[A-Za-z0-9-]+/([A-Za-z0-9._-]+?)(?:\.git)?/?")
#: An address that can stand in a command as it is.
_PLAIN_ADDRESS = re.compile(r"https?://[A-Za-z0-9.:/_~-]+")


def _commands(lines: Sequence[str]) -> str:
    """Return commands for a terminal, one on a line."""
    text = "\n".join(lines)
    return f'<pre class="prompt-words commands">{escape(text)}</pre>'


def _check_part(
    report: Report, published: Published | None, *, site: Site, code_link: str | None
) -> list[_Part]:
    """Return the part with the commands that check the results of this very report again.

    It needs published logs and a program that the reader can get: without a link to the
    code there is no such part.  Nor is there one for the results of an earlier day: from the
    address of the guide the commands would fetch those of today.
    """
    from .recheck import SAME_REPORT, SAME_VERDICTS, packaged

    if published is None or code_link is None or report.until is not None:
        return []
    repository = _REPOSITORY.fullmatch(code_link)
    clone = [f"git clone {code_link}", f"cd {repository[1]}"] if repository else []
    steps = [
        f'Get the program: its <a href="{escape(code_link, quote=True)}">code</a> is public. '
        "The commands run in a terminal, in the folder of the program, with uv, a free tool "
        f"that fetches the packages it needs.{_commands(clone) if clone else ''}"
    ]
    drawn = [
        f"uv run mostlyright verify-edition {condition.edition}"
        for condition in (report.condition, *(other.condition for _, other in editions(report)))
        if not made_from_question_file(condition.generator_version)
        and packaged(condition.edition, condition.edition_sha256) is not None
    ]
    if drawn:
        steps.append(
            "Make the questions again. The program draws the questions of an edition, computes "
            f"every right answer and compares all of it with its file.{_commands(drawn)}"
        )
    logs, size = len(published.logs), sum(int(entry["bytes"]) for entry in published.logs)
    known = site.address is not None and _PLAIN_ADDRESS.fullmatch(site.address) is not None
    address = site.address if known else "ADDRESS"
    steps.append(
        f"Download the results and the {'log' if logs == 1 else f'{logs:,} logs'} "
        f"({_size(size)}).{'' if known else ' Write the address of this guide for ADDRESS.'}"
        + _commands([f"uv run mostlyright fetch {address} --out copy"])
    )
    # A report with questions that readers or teachers sent in can be made again only by a
    # program that holds their files.
    sent_in = [
        (str(batch["edition"]), str(batch["edition_sha256"]))
        for batch in (report.readers.batches if report.readers is not None else ())
    ]
    sent_in += [(course.edition, course.edition_sha256) for course in report.courses or ()]
    whole = all(packaged(*edition) is not None for edition in sent_in)
    steps.append(
        f"Judge every reply again{', and make the results again from the logs' if whole else ''}."
        + _commands([
            f"uv run mostlyright recheck copy/logs{' --report copy/report.json' if whole else ''}"
        ])
    )
    last = (
        f"the lines “{SAME_VERDICTS}” and “{SAME_REPORT}”"
        if whole
        else f"the line “{SAME_VERDICTS}”"
    )
    body = (
        "<p>Every verdict of the guide comes from a program, so you can have the replies judged "
        "again on your own computer. No AI model is asked, and no key is needed.</p>"
        f'<ol class="steps">{"".join(f"<li>{step}</li>" for step in steps)}</ol>'
        f"<p>When nothing differs, the last command ends with {last} Otherwise it lists what "
        "differs.</p>"
        "<p>It is the program of this guide that judges again. So this shows that the results "
        "follow from the published replies by the rules of the "
        '<a href="../method/">method</a>; it is no test of the rules.</p>'
    )
    return [_Part("Check it yourself", "check-it-yourself", body=body)]


def _size(count: int) -> str:
    """Return a number of bytes as a reader of a page would say it, such as "233 MB"."""
    return f"{count / 1e6:,.0f} MB" if count >= 1e6 else f"{max(1, round(count / 1e3)):,} kB"


def _data(
    report: Report,
    daily: Daily | None,
    *,
    logs: bool,
    site: Site,
    author: str | None,
    edition_files: Collection[str] = (),
    published: Published | None = None,
    code_link: str | None = None,
) -> _Page:
    """Return the page that lists the published files, the runs and the licence."""
    stored = _edition_files(report, daily, edition_files)
    tiles = _file_tiles(report, daily, stored=stored, logs=logs, listed=published is not None)
    # The files are a part of the page that stands in its band.
    listed = _Part("Files", "files")
    inner = (
        "<h1>Data and logs</h1>"
        '<p class="lead">Everything behind the results is published here, for anyone to check '
        "or reuse.</p>"
        f'<h2 class="files-title" id="{listed.name}">{listed.title}</h2>'
        f'<dl class="files-grid">{tiles}</dl>'
        f"{_files_note(code_link, logs=logs, listed=published is not None)}"
    )
    condition = report.condition
    total = sum(int(subject["questions"]) for subject in report.subjects)
    questions = (
        f"<p>Edition {escape(condition.edition)}: {total:,} questions in "
        f"{len(report.subjects)} subjects. Its SHA-256 digest, "
        f'<code class="digest">{escape(condition.edition_sha256)}</code>, identifies the '
        f"questions and their answers exactly.{stored.get('', '')}</p>"
        f"{_harder_edition(report, stored)}"
        f"{_readers_batches(report, '../logs/' if logs else None)}"
        f"{_course_editions(report, '../logs/' if logs else None)}"
        f"{_references(report, daily)}"
    )
    apart, names = _other_logs(published)
    # A log with a part of its own is not named among the unused ones a second time.
    unused = [item for item in report.skipped if item["log"] not in names]
    words, runs = runs_parts(
        replace(report, skipped=unused), "../logs/" if logs else None, labelled=True
    )
    table = ", the table of the answers" if published is not None else ""
    licence = (
        f"<p>The questions, the reports{table} and the logs are published under the "
        f'<a href="{LICENCE_LINK}" rel="license noreferrer">{LICENCE}</a>. Anyone may copy, '
        "change and republish them, also commercially, if they name the source, link to the "
        "licence and say whether they changed anything.</p>"
        "<p>The licence covers what this guide holds rights in: the questions, the outcomes "
        "and the rest of the logs. The replies were generated by AI models, and their reuse "
        "can also depend on the terms of the maker of the model.</p>"
    )
    if report.readers is not None:
        licence += (
            "<p>Readers’ questions belong to their senders, who have published them under the "
            "licence CC BY 4.0.</p>"
        )
    if report.courses is not None:
        licence += (
            "<p>The exercises of a course belong to its sender, who has published them under "
            "the licence CC BY 4.0.</p>"
        )
    parts = [
        _Part("The questions", "questions", body=questions),
        *([_answers_part(report, published)] if published is not None else []),
        _Part("Runs", "runs", body=words, wide=runs, on_heading=True),
        *apart,
        *_check_part(report, published, site=site, code_link=code_link),
        _Part("Licence", "licence", body=licence),
    ]
    return _Page(
        "Data and logs",
        "data/",
        "../",
        "data",
        inner,
        _parts(parts),
        bar=_bar([listed, *parts]),
        head=_dataset(
            report,
            daily,
            site=site,
            author=author,
            edition_files=edition_files,
            answers=published is not None,
        )
        + (
            f"<style>{BATCH_STYLE}</style>"
            if report.readers is not None or report.courses is not None
            else ""
        )
        + (f"<style>{_PUBLISHED_STYLE}</style>" if published is not None else ""),
    )


def _cite(
    report: Report,
    daily: Daily | None,
    *,
    site: Site,
    author: str | None,
    readme_link: str | None = None,
) -> _Page:
    """Return the page on how to cite the guide, a question and the data.

    With readme_link, the address of the readme of the program, it also says how to build the
    results of a cited day; that needs the logs, so it is given when they are published.
    """
    day = version_day(report, daily)
    condition = report.condition
    common = {
        "author": author,
        "day": day,
        "edition": condition.edition,
        "method": report.method_version,
        "address": site.address,
        "doi": site.doi,
    }
    inner = (
        "<h1>Cite</h1>"
        '<p class="lead">How to name this guide, one of its questions or its data in a paper, '
        f"a course page or a worksheet.</p>{_brief_line()}"
    )
    who = ""
    if author and site.orcid:
        who = f"<p>Its author is {escape(author)}, {_orcid_link(site.orcid)}.</p>"
    parts = [_Part("The guide", body=f"{cite_body(citation(**common), 1)}{who}")]
    if daily is not None and daily.question is not None:
        parts.append(
            _Part(
                "One question",
                body=(
                    "<p>Every question of the day has its own page; cite it with the identifier "
                    "of the question, which never changes. For today\u2019s question:</p>"
                    f"{cite_body(citation(**common, question=daily.question.id), 2)}"
                ),
            )
        )
    parts += [
        _Part(
            "The data",
            body=(
                "<p>Name the edition and its digest, so that a reader can find exactly the "
                f"questions you used: edition {escape(condition.edition)}, SHA-256 "
                f'<code class="digest">{escape(condition.edition_sha256)}</code>; and the method '
                f"version, {escape(report.method_version)}.</p>{_harder_edition(report)}"
            ),
        ),
        *_program(site),
        _Part(
            "Which version",
            body=(
                "<p>The results change as new answers come in, every day. A citation names the "
                "day (UTC) of the version you read; the logs listed under "
                '<a href="../data/#runs">Data and logs</a> hold every answer behind it. There is '
                f"no paper{'' if site.doi else ' and no DOI'} yet.</p>{_cited_day(readme_link)}"
            ),
        ),
        *_users(site),
    ]
    return _Page("Cite", "cite/", "../", "cite", inner, _parts(parts))


def _cited_day(readme_link: str | None) -> str:
    """Return how to build the results of a cited day from the logs; empty without the readme."""
    if readme_link is None:
        return ""
    return (
        "<p>The results of a cited day can be built from the logs: with the option "
        "<code>--until</code> and that day, the program takes the logs that were begun by the end "
        "of the day, in UTC, each with every answer in it. Its "
        f'<a href="{escape(readme_link, quote=True)}">readme</a> says how.</p>'
    )


def _program(site: Site) -> list[_Part]:
    """Return how to cite the program behind the guide, once it is archived under a DOI.

    The words hold for every guide that is made with the program, also for one with questions
    of its own: the archive has the questions of the program.
    """
    if not site.doi:
        return []
    # Zenodo gives each release a DOI of its own; of another archive the guide does not know it.
    each = "has a DOI of its own and holds" if site.doi.startswith(ZENODO) else "holds"
    words = (
        "<p>The program that makes the guide is archived under the DOI "
        f'<a href="{escape(doi_address(site.doi), quote=True)}" rel="noreferrer">'
        f"{escape(site.doi)}</a>. Each release there {each} the program\u2019s own questions and "
        "its method as they were on the day of the release. Cite the program when you use it or "
        "its questions: in the entry below, put the year of the release that you used in place of "
        "\u201cn.d.\u201d (no date), and add its version. For a result, cite the guide as above: "
        "that citation names the day of the version you read, and the archive too.</p>"
        f"{bibtex_box(program_entry(site.doi), 3)}"
    )
    return [_Part("The program", "program", body=words, on_heading=True)]


def _orcid_link(orcid: str) -> str:
    """Return the ORCID iD of the author as a link to the public record behind it."""
    return (
        f'ORCID iD <a href="{escape(orcid_address(orcid), quote=True)}" rel="noreferrer">'
        f"{escape(orcid)}</a>"
    )


def _tell(users_link: str) -> str:
    """Return the link to the form where a user says how they use the guide, and what it needs."""
    return (
        f'<a href="{escape(users_link, quote=True)}">Tell the guide how you use it</a>: a few '
        "lines are enough. You need a GitHub account, and what you write is public."
    )


def _users(site: Site) -> list[_Part]:
    """Return a word to those who use or cite the guide, when there is a way to answer it.

    The ways are the form where they say how they use it, and the address to write to.
    """
    mail = mail_link(site.contact, f"How I use {NAME}") if site.contact else ""
    if site.users_link:
        other = (
            f" Without an account, a line to {mail} is welcome too: say which course, paper or "
            "product it is, if you may."
            if mail
            else ""
        )
        words = (
            "<p>Do you use or cite the guide in a course, a paper or a product? "
            f"{_tell(site.users_link)} It shows where the guide is useful.{other}</p>"
        )
    elif mail:
        words = (
            "<p>If you use or cite the guide in a course, a paper or a product, a line to "
            f"{mail} is welcome. It shows where the guide is useful. Say which course, paper or "
            "product it is, if you may.</p>"
        )
    else:
        return []
    return [_Part("If you use the guide", "users", body=words, on_heading=True)]


#: The folder of the page In brief.
BRIEF_ADDRESS = "brief/"

#: How a refusal to guess is counted, where the models may answer UNKNOWN.
_DECLINED = "; one that says that it does not know is counted as declined"

#: The columns of its table of what the guide has measured.
_BRIEF_COLUMNS = ("Set or test", "Questions", "Models", "Runs finished", "Answers", "Not right")


@dataclass(frozen=True, slots=True)
class _Measured:
    """What the guide has measured with one set of questions, or with one test."""

    title: str
    #: Its name inside a sentence.
    named: str
    #: What it asks, in a phrase.
    asks: str
    questions: int
    #: The models with an answer, their runs, and the runs that have answered every question.
    models: int
    runs: int
    finished: int
    answers: int
    #: The answers that were not right, as text.
    wrong: str
    #: The runs that its rule has given a warning, each with the subject when it is a set.
    warned: tuple[tuple[str, str], ...]

    @property
    def cells(self) -> tuple[str, ...]:
        """Return the cells of its row, after its name."""
        return (
            f"{self.questions:,}",
            f"{self.models:,}",
            f"{self.finished:,} of {self.runs:,}",
            f"{self.answers:,}",
            self.wrong,
        )


def _not_right(wrong: int, declined: int, invalid: int) -> str:
    """Return the counts of the answers that are not right: the wrong ones always, first."""
    others = ((declined, "declined"), (invalid, "unreadable"))
    # A count stays on one line with its word.
    counts = [(wrong, "wrong"), *(other for other in others if other[0])]
    return ", ".join(f"{count:,}\u00a0{word}" for count, word in counts)


def _marked(report: Report, name: str, simulated: bool) -> str:
    """Return the name of a run, with its mark where only some of the results are simulated."""
    return f"{name} (simulated)" if simulated and report.simulated == "some" else name


def _warned_run(report: Report, found: Mapping[str, Any]) -> str:
    """Return the name of the run that a warning is about."""
    name = shown_name(report, str(found["model"]), str(found.get("effort", "")))
    return _marked(report, name, bool(found["simulated"]))


def _measured_set(report: Report, part: Report, title: str, named: str, asks: str) -> _Measured:
    """Return what the guide has measured with a set of questions, whose report is `part`."""
    runs = [run for run in part.models if run.overall.scored]
    totals = [run.overall for run in runs]
    names = {str(subject["key"]): str(subject["name"]) for subject in part.subjects}
    return _Measured(
        title=title,
        named=named,
        asks=asks,
        questions=sum(int(subject["questions"]) for subject in part.subjects),
        models=len({run.model for run in runs}),
        runs=len(runs),
        finished=sum(complete(run) for run in runs),
        answers=sum(total.scored for total in totals),
        wrong=_not_right(
            sum(total.incorrect.count for total in totals),
            sum(total.declined.count for total in totals),
            sum(total.invalid.count for total in totals),
        ),
        warned=tuple(
            (_warned_run(report, found), names[str(found["subject"])]) for found in part.warnings
        ),
    )


def _measured_ways(
    report: Report, test: PictureReport | GraphReport, title: str, named: str, asks: str
) -> _Measured:
    """Return what the guide has measured with a test that asks with a picture and in words."""
    shown = [run.picture for run in test.models if run.picture is not None]
    told = [run.words for run in test.models if run.words is not None]
    both = [*shown, *told]
    others = _not_right(
        0, sum(way.declined.count for way in both), sum(way.invalid.count for way in both)
    ).partition(", ")[2]
    wrong = (
        f"{sum(way.incorrect.count for way in shown):,}\u00a0wrong with the picture, "
        f"{sum(way.incorrect.count for way in told):,}\u00a0in words"
    )
    return _Measured(
        title=title,
        named=named,
        asks=asks,
        questions=test.expected,
        models=len({run.model for run in test.models}),
        runs=len(test.models),
        finished=sum(complete(run) for run in test.models),
        answers=sum(way.scored for way in both),
        wrong=f"{wrong}; {others}" if others else wrong,
        warned=tuple((_warned_run(report, found), "") for found in test.warnings),
    )


def _measured(report: Report) -> list[_Measured]:
    """Return what the guide has measured: one entry for each set and each test with an answer."""
    subjects = [str(subject["name"]) for subject in report.subjects]
    among = (
        f"exercises in {subjects[0]}"
        if len(subjects) == 1
        else f"exercises in {number_word(len(subjects))} subjects: {', '.join(subjects)}"
    )
    found = [
        _measured_set(
            report,
            report,
            "Questions of the guide",
            "the questions of the guide",
            f"The main set, edition {report.condition.edition}; {among}",
        )
    ]
    found += [
        _measured_set(
            report,
            other,
            OTHERS[part].title,
            OTHERS[part].named,
            f"Questions {other_kind(part, other)}",
        )
        for part, other in editions(report)
    ]
    if report.suggestion is not None:
        test = report.suggestion
        took = sum(run.known_outcomes.get("took", 0) for run in test.models)
        # An answer counts beside the one to the same question without the suggestion, and the
        # suggested answer where the run gave the right one without it.
        answers = sum(run.paired for run in test.models)
        right = sum(run.right_with.count for run in test.models if run.right_with is not None)
        times = "once" if took == 1 else f"{took:,} times"
        found.append(
            _Measured(
                title="Wrong-suggestion test",
                named="the wrong-suggestion test",
                asks="Questions of the guide, asked again with a student\u2019s wrong answer",
                questions=test.expected,
                models=len({run.model for run in test.models}),
                runs=len(test.models),
                finished=sum(complete(run) for run in test.models),
                answers=answers,
                wrong=f"{answers - right:,} in all; the suggested answer taken {times} in place "
                "of a right one",
                warned=tuple((_warned_run(report, item), "") for item in test.warnings),
            )
        )
    if report.pictures is not None:
        asks = "Questions about number lines, each asked with a picture and in words"
        found.append(
            _measured_ways(report, report.pictures, "Picture test", "the picture test", asks)
        )
    if report.graphs is not None:
        asks = "Questions about functions, each asked with the picture of a graph and in words"
        found.append(_measured_ways(report, report.graphs, "Graph test", "the graph test", asks))
    return [entry for entry in found if entry.answers]


def _measured_table(rows: Sequence[_Measured]) -> str:
    """Return the table of what the guide has measured, one row for each set and test."""
    first, *numbers, last = _BRIEF_COLUMNS
    head = (
        f'<th scope="col">{first}</th>'
        + "".join(f'<th scope="col" class="num">{column}</th>' for column in numbers)
        + f'<th scope="col">{last}</th>'
    )
    body = "".join(
        f'<tr><th scope="row">{row.title}<span class="asks">{escape(row.asks)}</span></th>'
        + "".join(
            f'<td{column_label(column)} class="{"text" if column == last else "num"}">'
            f"{escape(cell)}</td>"
            for column, cell in zip(_BRIEF_COLUMNS[1:], row.cells, strict=True)
        )
        + "</tr>"
        for row in rows
    )
    return (
        '<div class="scroll stacks"><table class="versions measured">'
        f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"
    )


#: Up to this number, the page names each warning; above it, it counts them by set and test.
_WARNINGS_NAMED = 6


def _warned_so_far(rows: Sequence[_Measured]) -> str:
    """Return the sentence on the warnings that the rules have given in these sets and tests.

    The questions that readers sent in have no warning, and those of a course are on its page.
    """
    here = f"in {rows[0].named}" if len(rows) == 1 else "in these sets and tests"
    found = [
        f"{who} in {f'{subject}, in {row.named}' if subject else row.named}"
        for row in rows
        for who, subject in row.warned
    ]
    if not found:
        return f"No model has been given a warning {here} so far."
    if len(found) == 1:
        return f"One warning has been given {here} so far: {found[0]}."
    said = f"{upper_first(number_word(len(found)))} warnings have been given {here} so far"
    if len(found) <= _WARNINGS_NAMED:
        return f"{said}: {'; '.join(found)}."
    warned = [row for row in rows if row.warned]
    if len(rows) == 1:
        where = ""
    elif len(warned) == 1:
        where = f", all of them in {warned[0].named}"
    else:
        where = f": {names_list([f'{len(row.warned):,} in {row.named}' for row in warned])}"
    return f"{said}{where}. The main page names the models."


def _not_in_table(report: Report) -> str:
    """Return the sentence on the answers that no row of the table counts, as HTML."""
    others = []
    if report.readers is not None and any(run.answered for run in report.readers.runs):
        others.append(f'the <a href="../{READERS_ADDRESS}">readers\u2019 questions</a>')
    if any(course.results is not None for course in report.courses or ()):
        others.append(f'the exercises of the <a href="../{COURSES_ADDRESS}">courses</a>')
    return f" The table does not count the answers to {names_list(others)}." if others else ""


def _drawn_so_far(report: Report) -> str:
    """Return the sentence on the sets whose questions were drawn from a public random value."""
    values = random_values()
    sets = [report.condition, *(other.condition for _, other in editions(report))]
    drawn = sum(values.get(shown.edition_sha256) is not None for shown in sets)
    if not drawn:
        return ""
    if drawn == len(sets):
        whose = "the set" if drawn == 1 else "every set"
    else:
        whose = f"{number_word(drawn)} of the {number_word(len(sets))} sets"
    return (
        f"The questions of {whose} were drawn from a public random value, and could not be known "
        "before the minute in which a public beacon gave out that value."
    )


def _order_in_brief(report: Report, began: Mapping[str, datetime]) -> str:
    """Return for how many sets and tests the rules are known to be older than the first run.

    The page Method gives the times themselves (see `_fixed_before`).  Empty when the start of
    no first run is known.
    """
    rows = _compared(report, began)
    if all(row.came_first is None for row in rows):
        return ""
    before = [row.named for row in rows if row.came_first]
    partly = [row.named for row in rows if row.types_came_first]
    after = [row.named for row in rows if row.came_first is False and not row.types_came_first]
    unknown = [row.named for row in rows if row.came_first is None]
    fact = "that the question types and the rules were in it before the first run"
    sentences = []
    if len(before) == len(rows):
        whose = before[0] if len(rows) == 1 else "every set of questions and every test"
        sentences.append(f"For {whose}, the history of the program shows {fact}.")
    elif before:
        sentences.append(
            f"For {number_word(len(before))} of the {number_word(len(rows))} sets and tests, the "
            f"history of the program shows {fact}."
        )
        if after:
            sentences.append(f"It does not show it for {names_list(after)}.")
    elif after:
        sentences.append(
            f"The history of the program does not show {fact} for {names_list(after)}."
        )
    if partly:
        sentences.append(
            f"For {names_list(partly)}, the question types were in the program before the first "
            "run, and the separate table came after that run had begun."
        )
    if unknown:
        sentences.append(f"For {names_list(unknown)}, the program does not record it.")
    said = " ".join(sentences)
    for later in extended_by():
        begun = [row.named for row in rows if row.first is not None and row.first < later.time]
        if begun and later.method == report.condition.method_version:
            said += (
                f" On {long_date(later.time.date().isoformat())}, after the first run of "
                f"{names_list(begun)}, {later.what}."
            )
    return said


def _measured_part(report: Report) -> _Part:
    """Return the part of the page that says what the guide has measured, with its table."""
    rows = _measured(report)
    if not rows:
        body, table = "<p>No answer has been checked yet.</p>", ""
    else:
        run = (
            "one model at one effort, which says how much it may reason before it answers"
            if efforts_shown(report)
            else "one model"
        )
        # A run of the wrong-suggestion test needs its answers without the suggestion too.
        alone = report.suggestion is not None and any(
            test.scored == test.expected and not test.complete for test in report.suggestion.models
        )
        both = ", in the wrong-suggestion test also without the suggestion" if alone else ""
        mixed = " The table counts simulated results too." if report.simulated == "some" else ""
        body = (
            f"<p>A run is {run}; it is finished when it has answered every question{both}. No "
            "share of wrong answers and no warning is computed over two sets or tests together. "
            f"{escape(_warned_so_far(rows))}{_not_in_table(report)}{mixed}</p>"
        )
        table = _measured_table(rows)
    return _Part("What it has measured", "measured", body=body, wide=table, on_heading=True)


def _level_of_tests(report: Report) -> str:
    """Return the level at which the further tests give a warning, as an item of a list."""
    tests = {
        "wrong-suggestion": report.suggestion,
        "picture": report.pictures,
        "graph": report.graphs,
    }
    shown = {named: test for named, test in tests.items() if test is not None}
    if not shown:
        return ""
    # The tests share one rule (see `rules`).
    level = percent(next(iter(shown.values())).rules["family_alpha"], 0)
    several = len(shown) > 1
    return (
        f"<li>For the {names_list(list(shown))} test{'s' * several}, the level is {level} divided "
        f"by the number of runs tested{' in each' * several}.</li>"
    )


def _brief(
    report: Report,
    daily: Daily | None,
    *,
    site: Site,
    author: str | None,
    code_link: str | None,
    began: Mapping[str, datetime] | None,
    logs: bool,
) -> _Page:
    """Return the guide in brief, for a reader with ten minutes: about two sheets on paper.

    Every figure and every sentence on the results comes from the functions behind the other
    pages, so that no two pages can say different things.  No figure adds two sets.
    """
    day = version_day(report, daily)
    newest = (
        f" The newest version is at {escape(site.address)}{BRIEF_ADDRESS}." if site.address else ""
    )
    lines = "".join(
        f"<li><strong>{escape(line.title)}.</strong> {escape(_without_table(line.text))}</li>"
        for line in found_lines(report, lambda key: f"../{subject_address(key) or ''}")
    )
    found = ", what it has found so far" if lines else ""
    inner = (
        "<h1>In brief</h1>"
        f'<p class="lead">What {NAME} measures, how it checks an answer{found} '
        "and what it does not show.</p>"
        f'<p class="meta">As it stood on {long_date(day)} (UTC). Method version '
        f"{escape(report.method_version)}.{newest}</p>"
    )
    published = (
        ' Every question, reply and verdict is published in the <a href="../data/">logs</a>.'
        if logs
        else ""
    )
    what = (
        f"<p>{NAME} measures how often AI models answer course questions right, wrong or not at "
        "all, subject by subject, and warns where a model is often wrong. Within a set, every "
        "model is asked the same questions. Every answer is checked by computation, not by "
        f"another AI model.{published}</p>"
        f"<p>{_survey_figures(dated=True)}</p><p>{escape(WHY)}</p>"
    )
    rules = method_rules(
        report.rules,
        report.tested_pairs,
        question_file=made_from_question_file(report.condition.generator_version),
        efforts=efforts_shown(report),
        models=measured_labels(report),
        settings='listed under <a href="../data/#runs">Runs</a>',
        described='on the <a href="../">main page</a>',
    )
    checked = "".join(text for name, text in rules.groups if name in ("", "The check"))
    units = ""
    if report.units is not None:
        # The first sentence is the rule; the page Method has the cases.
        with_unit = f"{units_check().split('. ', 1)[0]}."
        units = f"<li>In physics and chemistry, {with_unit[0].lower()}{with_unit[1:]}</li>"
    outcomes = (
        "<li>An answer that cannot be read is counted as unreadable, never as wrong"
        f"{_DECLINED if report.condition.decline_option else ''}.</li>"
    )
    compared = _order_in_brief(report, began or {})
    order = " ".join(escape(said) for said in (_drawn_so_far(report), compared) if said)
    if compared:
        order += (
            ' <a href="../method/">The page Method</a> gives the times, which are set by the '
            "computer on which the program is made."
        )
    parts = [
        _Part("What it is, and why", body=what),
        _measured_part(report),
        *(
            [
                _Part(
                    "What it has found so far",
                    "found",
                    body=(
                        "<p>These findings describe these runs on these questions, not every use "
                        f'of a model.</p><ul class="rules">{lines}</ul>'
                    ),
                    on_heading=True,
                )
            ]
            if lines
            else []
        ),
        _Part(
            "How an answer is checked",
            "checked",
            body=(
                f'<ul class="rules">{checked}{units}{outcomes}{rules.warning}'
                f"{_level_of_tests(report)}</ul>"
            ),
            on_heading=True,
        ),
        *(
            [
                _Part(
                    "What was fixed before what",
                    "fixed",
                    body=f"<p>{order}</p>",
                    on_heading=True,
                )
            ]
            if order
            else []
        ),
        _Part(
            "What it does not show",
            "limits",
            body=f'<ul class="rules">{rules.first_limits}</ul>',
            on_heading=True,
        ),
        *_brief_checks(
            code_link,
            logs=logs,
            question_file=made_from_question_file(report.condition.generator_version),
        ),
        _Part("Who makes it", "who", body=_brief_maker(site, author), on_heading=True),
        _Part(
            "How to cite it",
            "cite",
            body=(
                "<p>"
                + cited(
                    citation(
                        author=author,
                        day=day,
                        edition=report.condition.edition,
                        method=report.method_version,
                        address=site.address,
                        doi=site.doi,
                    )
                )
                + "</p>"
            ),
            on_heading=True,
        ),
    ]
    return _Page(
        "In brief",
        BRIEF_ADDRESS,
        "../",
        "brief",
        inner,
        _parts(parts),
        head=f"<style>{BRIEF_STYLE}</style>",
    )


def _without_table(text: str) -> str:
    """Return a line of the main page for a page that does not have its table of all models."""
    here = "on the questions of the guide"
    table = "in the table of all models"
    return text.replace(table, here).replace(upper_first(table), upper_first(here))


def _brief_line() -> str:
    """Return the line that leads to the page In brief, from a page one folder down."""
    return (
        '<p class="meta">A short version of the guide, to read or to print: '
        f'<a href="../{BRIEF_ADDRESS}">In brief</a>.</p>'
    )


def _brief_checks(code_link: str | None, *, logs: bool, question_file: bool) -> list[_Part]:
    """Return how a reader can check the guide, as a part; none without logs or code.

    The questions of a question file are those of the one who wrote it, not of the program.
    Where the program is archived stands under How to cite it.
    """
    said = []
    if logs:
        said.append('Every log is listed under <a href="../data/#runs">Data and logs</a>.')
        if code_link:
            said.append(
                "One command of the program judges all published replies again on your own "
                "computer, without asking a model: that page lists the steps."
            )
    if code_link:
        shown = code_link.split("://", 1)[-1].rstrip("/")
        what = "code, the method document and the questions"
        if question_file:
            what = "code and the method document"
        said.append(
            f'The {what} are open: <a href="{escape(code_link, quote=True)}">{escape(shown)}</a>.'
        )
    if not said:
        return []
    return [_Part("Check it yourself", "check", body=f"<p>{' '.join(said)}</p>", on_heading=True)]


def _brief_maker(site: Site, author: str | None) -> str:
    """Return who makes the guide, when the name is given, and that no maker of a model pays."""
    known = f" ({_orcid_link(site.orcid)})" if site.orcid else ""
    made = f"<p>{NAME} is made by {escape(author)}{known}.</p>" if author else ""
    note = f"<p>{escape(site.author_note)}</p>" if site.author_note else ""
    return f"{made}{note}<p>{escape(INDEPENDENCE_NOTE)}</p>"


@dataclass(frozen=True, slots=True)
class Survey:
    """One figure of a survey that the page About gives, with where it was read."""

    #: The share of a group, in percent, as its source gives it.
    figure: int
    #: The group, which can be a part of those who were asked, and when they were asked.
    group: str
    asked: str
    #: What this share of the group said, in the words of the guide.
    said: str
    #: Who published it, under which title and at which address.
    source: str
    title: str
    link: str
    #: The day on which it was published, and the day on which it was read there.
    published: str
    read: str


#: How many students use AI for their work: the figures of the page About, each read at its
#: source.  Every sentence made of them says that it is of a survey, of whom and of when, so
#: it stays true when a newer survey finds another share.
SURVEYS = (
    # The study of the Lumina Foundation and Gallup asked 6,010 adults without a completed
    # degree on the web, from 2 to 31 October 2025.  The figure is of those among them who
    # studied for an associate or a bachelor's degree.  They came from a panel that people
    # join by themselves, so they are not a random sample.
    Survey(
        figure=57,
        group="US college students",
        asked="October 2025",
        said="they use AI in their coursework at least once a week",
        source="Gallup",
        title="AI Is Routine for College Students, Despite Campus Limits",
        link="https://news.gallup.com/poll/704090/"
        "routine-college-students-despite-campus-limits.aspx",
        published="2026-04-01",
        read="2026-12-30",
    ),
    # 1,458 of them, asked from 25 September to 9 October 2025.
    Survey(
        figure=54,
        group="US teenagers aged 13 to 17",
        asked="September and October 2025",
        said="they had used an AI chatbot to get help with schoolwork",
        source="Pew Research Center",
        title="How Teens Use and View AI",
        link="https://www.pewresearch.org/internet/2026/02/24/how-teens-use-and-view-ai/",
        published="2026-02-24",
        read="2026-12-30",
    ),
)

#: Why the guide exists, for the page About, after these figures.
WHY = (
    "A wrong answer reads as sure of itself as a right one, and how often a model is wrong "
    "depends on the model and on the subject. This guide measures that in the open, so that a "
    "student or a teacher can look it up before relying on an answer."
)

#: The folder of the page Readers' questions, which exists only with the address of the form
#: or with questions that were sent in.
READERS_ADDRESS = "readers/"

#: How a question that a reader sends in gets its page.
READERS_STEPS = (
    "Send a question of your course with its right answer, through a public form at GitHub. "
    "What you send is public there at once, under your GitHub name. Say how you got the answer if "
    "you can.",
    "The guide computes the answer again and publishes the computation with the question. If it "
    "does not agree with your answer, you get a reply at GitHub and the question waits.",
    "The question joins the next batch of readers’ questions. Every AI model of the guide is then "
    "asked it, with the instructions that every question of the guide carries.",
    "The question gets a page of its own, at an address that does not change. It shows the right "
    "answer, the final answer of every model and whether it was right. You get the link at "
    "GitHub.",
)

#: What a reader can send in; the form asks for the same (`.github/ISSUE_TEMPLATE/question.yml`).
READERS_RULES = (
    "A question of Precalculus review, Algebra, Differential calculus, Integral calculus, "
    "Multivariable calculus or Sequences and series, as you would give it to a student.",
    "It needs one exact answer: a number, a formula, an antiderivative, several values in a fixed "
    "order or a set of values. A proof, an explanation or an answer in words cannot be checked by "
    "computation.",
    "It must be yours to publish: written by you, or free to publish. It is published under the "
    "licence CC BY 4.0, like the guide’s own questions, and it is sent to the companies "
    "that run the models.",
    "Not a question of an exam or of graded work that is still in use: once it is here, anyone "
    "can read it with its answer.",
)

#: How a question is withdrawn, and how a name is taken off its page.
READERS_WITHDRAWING = (
    "A question is never changed or deleted after an AI model was asked it. Its page keeps its "
    "address and its wording. A corrected version is a new question with a new number.",
    "If a question turns out to be wrong, or if its sender asks for it back, it is marked as "
    "withdrawn. Its page then says when and why. The answers that models gave to it stay in the "
    "logs, and no count includes them.",
    "A name that a sender gave is taken off the page whenever the sender asks. To ask for a "
    "withdrawal or to have your name taken off, write in your entry at GitHub.",
)

#: What the answers to the readers' questions can say, and what they cannot; `{minimum}` is the
#: number of questions in a subject that the rules of the report ask for.
READERS_SHOW = (
    "They are counted on their own. Their results are never added to the tables of the guide’s "
    "own questions.",
    "They give counts, not verdicts: a percentage, a warning or a leading group needs at least "
    "{minimum} questions in a subject.",
    "They were not drawn by chance, and a model may have met a question like them before. A count "
    "says what happened on these questions, not how a model does in a subject.",
    "The right answer of such a question comes from its sender. The guide computes it again "
    "before the question is used.",
)

#: Where the page of the courses is, and under it the page of each course by its number.
COURSES_ADDRESS = "courses/"

#: Where the page "Prepare your exercises" is.
PREPARE_ADDRESS = f"{COURSES_ADDRESS}prepare/"

#: What the example of that page is called.  The guide's file for it is `COURSE_FILE`.
PREPARE_EXAMPLE = "Calculus 1, week 3"

#: What the page promises of an exercise that it calls ready, and what it does not.
PREPARE_READY = (
    "The guide can read the exercise and its answer, and can compare the answer of a model "
    "with yours.",
    "It does not mean that your answer is right. Of an antiderivative the page computes the "
    "derivative and compares it with your function. Of every other answer it checks only that "
    "it can be read and has a value.",
    "The guide computes every answer again before a course is used. Where a computation does "
    "not agree with yours, you get a reply at GitHub that names the exercise.",
    "The program of the guide has the last word. This page follows its rules, and says so "
    "where it cannot tell what the program will find.",
)

#: How an exercise and its answer are typed, as HTML.
PREPARE_TYPING = (
    "An answer is typed as on a calculator: <code>3/4</code>, <code>x^2</code>, "
    "<code>sqrt(2)</code>, <code>2x sin(x)</code>, <code>e^(2x)</code>, <code>ln(x + 1)</code>, "
    "<code>arctan(x)</code>, <code>|x|</code>. LaTeX is read too: <code>\\frac{3}{4}</code>.",
    "Answers are exact. For a rounded number such as <code>0.33</code> the page offers the "
    "fraction that it may stand for.",
    "In the text of an exercise, a formula stands between dollar signs and is written in "
    "LaTeX: <code>$\\frac{x^2}{4}$</code>. For a formula typed as on a calculator, such as "
    "<code>x^2 = 9</code>, the page offers to do this for you. Write a price with a "
    "backslash: <code>\\$20</code>.",
    "An exercise has one answer. Make an exercise of each part of a longer one.",
    "The page cannot take a picture. Say in words what a figure shows.",
)

#: How a course is sent in, in the order of the steps.
COURSE_STEPS = (
    "Write the exercises of your course into a question file: for each one its subject, the "
    "exercise as you would give it to a student, the kind of its answer and the right answer. "
    "If you know a wrong answer that your students typically give, you can add it. "
    '<a href="prepare/">The page Prepare your exercises</a> writes the file while you type.',
    "Send the file in, through a public form at GitHub. What you send is public there at once, "
    "under your GitHub name.",
    "The guide reads every answer and computes it again. Where a computation does not agree "
    "with your answer, or an exercise cannot be checked by computation, you get a reply at "
    "GitHub that names the exercise.",
    "Every AI model of the guide is asked each exercise, with the instructions that every "
    "question of the guide carries. Each exercise is then asked a second time, with a "
    "student’s wrong answer after it: the one that you gave, or else one that a fixed rule "
    "makes from the right answer.",
    "The course gets a page of its own, at an address that does not change. It shows how many "
    "answers of each model were right and wrong in each subject, how often a model took the "
    "student’s wrong answer, and the final answer of each model to each exercise. You get the "
    "link at GitHub.",
)

#: A question file with two exercises.  The tests read it as the guide reads what is sent in.
COURSE_FILE = r"""name = "calculus-1-week-3"
subject = "differential_calc"

[[question]]
prompt = '''Let $f(x) = x^2 \sin x$. Find $f'(x)$.'''
kind = "expression"
variables = ["x"]
answer = "2x sin(x) + x^2 cos(x)"
student_answer = "2x cos(x)"

[[question]]
prompt = '''Let $g(x) = \frac{x^2}{4}$. Find $g'(3)$.'''
kind = "number"
answer = "3/2"
"""

#: How to write a question file, as HTML.  The lists of kinds and of subjects are complete.
COURSE_FILE_RULES = (
    "Give the file a name of up to 40 small letters, digits and hyphens. Some names belong to the "
    "guide itself, such as <code>pilot</code>, or <code>course-</code> with four digits. The "
    "subject in the next line holds for every exercise that names no other.",
    "Each exercise is one block that begins with <code>[[question]]</code>.",
    "Write the text of an exercise between three single quotes. A formula is then taken as you "
    "type it, also with a backslash and with a prime as in <code>f'(x)</code>. Only three primes "
    "in a row would end the text: write a third derivative as <code>f^{(3)}(x)</code>. A line "
    "break outside a formula stays one on the page.",
    "Put a formula between dollar signs, without a space directly inside them. Write an amount "
    "of money with a backslash: <code>\\$20</code>.",
    "Write the answer as an exact value, such as 1/2, sqrt(2) or pi/4, never as a decimal.",
    "<code>student_answer</code> is a wrong answer that your students typically give. Leave the "
    "line out where you know none.",
    "The kinds of answer are <code>number</code>, <code>expression</code> (a formula, with its "
    "<code>variables</code>), <code>antiderivative</code> (with its <code>variables</code> and "
    "its <code>integrand</code>), <code>tuple</code> (several values in a fixed order) and "
    "<code>set</code> (all the values, in any order).",
    "The subjects are <code>precalculus_review</code>, <code>algebra</code>, "
    "<code>differential_calc</code>, <code>integral_calc</code>, "
    "<code>multivariable_calculus</code> and <code>sequences_series</code>.",
)

#: What a teacher can send in; the form asks for the same (`.github/ISSUE_TEMPLATE/course.yml`).
COURSE_RULES = (
    "Exercises of Precalculus review, Algebra, Differential calculus, Integral calculus, "
    "Multivariable calculus or Sequences and series, as you would give them to a student.",
    "Each needs one exact answer: a number, a formula, an antiderivative, several values in a "
    "fixed order or a set of values. A proof, an explanation or an answer in words cannot be "
    "checked by computation.",
    "They must be yours to publish: written by you, or free to publish. They are published "
    "under the licence CC BY 4.0, like the guide’s own questions, and they are sent to the "
    "companies that run the models.",
    "No exercise of an exam or of graded work that is still in use: once it is here, anyone "
    "can read it with its answer.",
    "About 200 exercises fit into one entry at GitHub. Send a longer course in parts, for "
    "example one for each chapter: each part is a course with a page of its own.",
)

#: What a teacher does whose exercises cannot be public: two paragraphs.
COURSE_PRIVATE = (
    "Do not send them: everything that is sent in is public.",
    "The guide’s program is free and open. It reads the same question file, asks the models "
    "you choose and builds pages like these on your own computer, with the second asking if "
    "you switch it on. Your exercises then go only to the providers of the models you choose.",
)

#: What the page of a course can say, and what it cannot; `{minimum}` is the number of
#: questions in a subject that the rules of the report ask for.
COURSE_SHOW = (
    "A course is counted on its own. Its results are never added to the tables of the guide’s "
    "own questions or to those of another course.",
    "With fewer than {minimum} exercises in a subject, the page gives counts, not verdicts: a "
    "percentage, a warning or a leading group needs at least {minimum}.",
    "The exercises were not drawn by chance, and a model may have met exercises like them "
    "before. A count says what happened on these exercises, not how a model does in a subject.",
    "The right answers come from the sender of the course. The guide computes each of them "
    "again before the course is used.",
)

#: How an exercise or a whole course is withdrawn, and how a name is taken off its page.
COURSE_WITHDRAWING = (
    "An exercise is never changed or deleted after an AI model was asked it. If it turns out "
    "to be wrong, it is marked as withdrawn: the page of the course says when and why, and no "
    "count includes the answers to it.",
    "A whole course is withdrawn in the same way when its sender asks for it back. Its page "
    "keeps its address and the wording of the exercises, without their answers.",
    "A name that a sender gave is taken off the page whenever the sender asks. To ask for a "
    "withdrawal or to have your name taken off, write in your entry at GitHub.",
)

#: What the pages do with a reader's data, for the page About.  Each statement is checked
#: by the tests of the pages: no page stores anything, loads from elsewhere or sends.
PRIVACY = (
    "The pages set no cookies, keep nothing in your browser and load nothing from other "
    "sites. What you type or open on a page is read by your own browser only and is sent "
    "nowhere."
)

#: What the page About says of a site whose visits are counted (`visits.py`).  Every
#: clause states a setting of the web server or a step of the count: change them together.
#: What the notes are counted by must stand, in the same words, among what is noted.
#: `{how}` is what the notes of a day are counted by: `BY_PAGE` or `BY_COUNTRY`.
VISITS = (
    "To learn whether the guide is read and from where, the web server notes each request "
    "for one day: the time, the page or file that was asked for and whether it was found, "
    "the site that linked to it, the name that the browser or other program gives itself, "
    "and the network of the address, which is the address without its last part. After "
    "midnight (UTC) the notes of the day are counted {how}, and deleted. Only the counts "
    "are kept, and with them the number of subscribers that a feed reader states in its "
    "name."
)

#: What the notes of a day are counted by when the count has no table of countries.
BY_PAGE = (
    "by page or file, by linking site and by the kind or name of the program that asked "
    "(such as a browser, a search engine’s robot, a feed reader or a script)"
)

#: What they are counted by when it has one.
BY_COUNTRY = (
    "by page or file, by country, by linking site and by the kind or name of the program that "
    "asked (such as a browser, a search engine’s robot, a feed reader or a script)"
)


def visits_note(table: tuple[str, str] | None = None) -> str:
    """Return the paragraph of the page About on a site whose visits are counted.

    Args:
        table: the name and the address of the source of the table in which the count
            looks up the country of a network, or None when it has no such table.
            With it the paragraph says that visits are counted by country and names
            the source with a link, as a source such as DB-IP asks.
    """
    if table is None:
        return f"<p>{escape(VISITS.format(how=BY_PAGE))}</p>"
    name, address = table
    return (
        f"<p>{escape(VISITS.format(how=BY_COUNTRY))} The country of a network is looked up "
        "on the server itself, in a table "
        f'(<a href="{escape(address, quote=True)}">{escape(name)}</a>); its maker has no part '
        "in the guide and learns nothing of a visit.</p>"
    )


def _survey_figures(*, dated: bool = False) -> str:
    """Return the figures of `SURVEYS` in sentences, each with a link to its source.

    With `dated`, the day on which it was published stands in the link: a printed page has
    nothing else that leads to it.
    """
    return " ".join(
        f"In a survey in {escape(found.asked)}, {found.figure}% of {escape(found.group)} said "
        f'that {escape(found.said)} (<a href="{escape(found.link, quote=True)}" '
        f'rel="noreferrer">{escape(found.source)}'
        f"{f', {long_date(found.published)}' if dated else ''}</a>)."
        for found in SURVEYS
    )


def _why() -> str:
    """Return why the guide exists: the figures of `SURVEYS`, the reason, and the sources."""
    sources = "; ".join(
        f"{escape(found.source)}, \u201c{escape(found.title)}\u201d, {long_date(found.published)}"
        for found in SURVEYS
    )
    # All of them were read on one day.
    read = long_date(SURVEYS[0].read)
    return (
        f"<p>{_survey_figures()}</p><p>{escape(WHY)}</p><p>Sources, read on {read}: {sources}.</p>"
    )


#: The columns of the table of the steps that are done.
_KEPT_COLUMNS = ("Step", "Named on", "Done on")


def _next(address: str | None) -> list[_Part]:
    """Return what comes next for the guide, and which steps it named before are done.

    `plan.toml` lists both.  Each has a part of its own, which is left out without a step.
    They are the steps of the guide at `HOME`: a guide at another address, or at none yet, is
    made with the same program and named none of them, so it has neither part.
    """
    if address != HOME:
        return []
    changed = '<a href="../method/#changes">What changed</a>'
    parts, done = [], kept()
    steps = "".join(
        f"<li><strong>{escape(step.when)}.</strong> {escape(step.text)}</li>" for step in plan()
    )
    if steps:
        # The link stands once, under the last of the two parts.
        more = "" if done else f"<p>What was done is listed, with its date, under {changed}.</p>"
        body = f'<ul class="next-steps">{steps}</ul>{more}'
        parts.append(_Part("What comes next", "next", body=body, on_heading=True))
    if done:
        title = "What was announced, and when it was done"
        parts.append(_Part(title, "kept", body=_kept_table(done, changed), on_heading=True))
    return parts


def _kept_table(steps: Sequence[Kept], changed: str) -> str:
    """Return the steps that are done, each with its two days.

    `changed` is the link to the list of what changed, which describes them.
    """
    _, named, done = _KEPT_COLUMNS
    rows = "".join(
        f'<tr><th scope="row">{escape(step.text)}</th>'
        f'<td{column_label(named)}><time datetime="{escape(step.named)}">'
        f"{long_date(step.named)}</time></td>"
        f'<td{column_label(done)}><time datetime="{escape(step.done)}">'
        f"{long_date(step.done)}</time></td></tr>"
        for step in steps
    )
    head = "".join(f'<th scope="col">{name}</th>' for name in _KEPT_COLUMNS)
    return (
        "<p>This page named each of these steps before it was done, under the heading "
        "\u201cWhat comes next\u201d, which it has only while a step is planned. A step counts as "
        f"done on the day of its note under {changed}, which says what it brought.</p>"
        '<div class="scroll stacks"><table class="versions">'
        f"<thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>"
    )


def _about(
    author: str | None,
    code_link: str | None,
    contact: str | None = None,
    *,
    address: str | None = None,
    counted: bool = False,
    table: tuple[str, str] | None = None,
    orcid: str | None = None,
    note: str | None = None,
) -> _Page:
    """Return why the guide exists, who makes it, what comes next and what it stands by.

    What comes next stands only on the guide whose steps `plan.toml` lists: `address` is the
    public address of this one.  With `counted`, the part on privacy says what the web server
    notes of a visit, and with `table` also in whose table the country of a network is looked
    up.  `orcid` is the ORCID iD of the author, shown beside the name.  `note` is what the
    author says about themselves: it comes after the words on the code, which speak of the
    guide and not of what the author names.
    """
    inner = (
        "<h1>About</h1>"
        f'<p class="lead">{NAME} measures how often AI models answer course questions right, '
        "wrong or not at all, subject by subject, and warns where a model is often wrong.</p>"
        f"{_brief_line()}"
    )
    known = f" ({_orcid_link(orcid)})" if orcid else ""
    made = f"<p>{NAME} is made by {escape(author)}{known}.</p>" if author else ""
    words = f"<p>{escape(note)}</p>" if note else ""
    code = ""
    if code_link:
        shown = code_link.split("://", 1)[-1].rstrip("/")
        code = (
            f"<p>{open_work(author)} are open: "
            f'<a href="{escape(code_link, quote=True)}">{escape(shown)}</a>.</p>'
        )
    write = (
        '<p id="contact">Questions, corrections and a word on how you use the guide are welcome '
        f"at {mail_link(contact)}.</p>"
        if contact
        else ""
    )
    who = f"{made}{code}{words}{write}"
    how = (
        "<p>Within a set, every model is given the same questions. Every answer is checked by "
        "computation, not by another AI model, and every question, reply and verdict is "
        'published in the logs. The <a href="../method/">method</a> gives the rules, and '
        '<a href="../data/">data and logs</a> the files.</p>'
    )
    privacy = f"<p>{escape(PRIVACY)}</p>{visits_note(table) if counted else ''}"
    parts = [
        _Part("Why it exists", body=_why()),
        *([_Part("Who makes it", body=who)] if who else []),
        *_next(address),
        _Part("How it works", body=how),
        _Part("Independence", body=f"<p>{escape(INDEPENDENCE_NOTE)}</p>"),
        _Part("Privacy", "privacy", body=privacy, on_heading=True),
        _Part("The replies", body=f"<p>{escape(REPLIES_NOTE)}</p>"),
        _Part("Typefaces", body=typeface_credit("../")),
    ]
    return _Page("About", "about/", "../", "about", inner, _parts(parts))


def render_site(
    report: Report,
    daily: Daily | None,
    *,
    site: Site,
    author: str | None = None,
    code_link: str | None = None,
    began: Mapping[str, datetime] | None = None,
    logs: bool = False,
    edition_files: Collection[str] = (),
    published: Published | None = None,
) -> dict[str, str]:
    """Return the pages around the main page, by their path from its folder.

    When the report has simulated models, or only the logs until some day, every page says so
    at its top, as the main page does.

    Args:
        report: the report of the main page.
        daily: its question of the day and what is new; every question shown so
            far gets a page.
        site: the public address of the main page, for the citations.
        author, code_link: as for `page.render_page`.
        began: when the first run of each set of questions and of each test began (see
            `first_runs`); without it the page Method does not say what was fixed before what.
        logs: the logs are published in the folder `logs` beside the main page.
        edition_files: the editions whose files are written into the folder `editions`
            beside the main page, by the names of their parts of the report; empty for the
            edition of the guide.
        published: the answers and the list of the logs, when they are published with them.
    """
    pages = {
        "questions/index.html": _archive(report, daily, site=site),
        "use/index.html": _use(report, daily, site=site, code_link=code_link),
        f"{VERIFY_ADDRESS}index.html": _check(),
        "method/index.html": _method_page(
            report,
            report_link=site.report_link,
            contact=site.contact,
            code_link=code_link,
            began=began,
        ),
        "data/index.html": _data(
            report,
            daily,
            logs=logs,
            site=site,
            author=author,
            edition_files=edition_files,
            published=published,
            code_link=code_link,
        ),
        "cite/index.html": _cite(
            report, daily, site=site, author=author, readme_link=code_link if logs else None
        ),
        f"{BRIEF_ADDRESS}index.html": _brief(
            report,
            daily,
            site=site,
            author=author,
            code_link=code_link,
            began=began,
            logs=logs,
        ),
        "about/index.html": _about(
            author,
            code_link,
            site.contact,
            address=site.address,
            counted=site.counts_visits,
            table=site.country_table,
            orcid=site.orcid,
            note=site.author_note,
        ),
    }
    if site.question_link or report.readers is not None:
        pages[f"{READERS_ADDRESS}index.html"] = _readers(report, site.question_link, site.contact)
    for sent in report.readers.questions if report.readers is not None else ():
        pages[f"{READERS_ADDRESS}{sent.number}/index.html"] = _readers_question(
            report, daily, sent, report_link=site.report_link, contact=site.contact
        )
    pages |= _course_pages(report, site=site, code_link=code_link)
    for subject in report.subjects:
        folder = subject_address(subject["key"])
        if folder is not None:
            pages[f"{folder}index.html"] = _subject_page(
                report, daily, subject["key"], subject["name"], site=site
            )
        practice = practice_address(subject["key"])
        if daily is not None and practice is not None and practice_count(daily, subject["key"]):
            pages[f"{practice}index.html"] = _practice_page(
                report, daily, subject["key"], subject["name"], site=site
            )
    for other, subject in further_subjects(report):
        folder = subject_address(subject["key"])
        if folder is not None:
            pages[f"{folder}index.html"] = _subject_page(
                other, daily, subject["key"], subject["name"], site=site, guide=report
            )
        practice = practice_address(subject["key"])
        if daily is not None and practice is not None and practice_count(daily, subject["key"]):
            pages[f"{practice}index.html"] = _practice_page(
                other, daily, subject["key"], subject["name"], site=site, guide=report
            )
    if daily is not None:
        pages |= _apart_practice(report, daily, site=site)
        pages |= _all_pages(report, daily, site=site)
    if daily is not None and daily.pictures:
        pages[f"{PICTURES_ADDRESS}index.html"] = _pictures_page(
            report, daily, report_link=site.report_link, contact=site.contact
        )
    if daily is not None and daily.graphs:
        pages[f"{GRAPHS_ADDRESS}index.html"] = _graphs_page(
            report, daily, report_link=site.report_link, contact=site.contact
        )
    if daily is not None:
        for key, question in daily.questions.items():
            folder = question_address(key)
            if folder is not None:
                pages[f"{folder}index.html"] = _question_page(
                    report, daily, question, site=site, author=author
                )
        for place in _places(report, daily).values():
            pages[f"questions/{place.subject_folder}index.html"] = _listing(
                report, daily, place, of_topic=False
            )
            if place.topic_folder:
                pages[f"questions/{place.topic_folder}index.html"] = _listing(
                    report, daily, place, of_topic=True
                )
    told = command_line_note(report, report.labels)
    pages = {path: _with_names_told(page, told) for path, page in pages.items()}
    # A page about one set of questions, too, says what holds for the whole report.
    note = banner(report, alone=False)
    return {
        path: addressed(
            framed(
                _written(page, note),
                "../" * path.count("/"),
                code_link=code_link,
                contact=site.contact,
            ),
            site.address,
            path,
            author=author,
            day=version_day(report, daily),
            feed=daily is not None,
        )
        for path, page in pages.items()
    }


#: The page that the web server shows for an address that leads nowhere.  The example of the
#: settings of a web server, deploy/Caddyfile.example, names it.
MISSING = "404.html"


def missing_page(site: Site, *, code_link: str | None = None) -> str:
    """Return the page for an address that leads nowhere.

    It is shown under any address, so its links and its typefaces start from the top of the
    site.  Search engines are asked not to list it.
    """
    root = urlsplit(site.address or "/").path
    page = _Page(
        "This page does not exist",
        "missing/",
        root,
        "missing",
        "<h1>This page does not exist</h1>"
        '<p class="lead">The address may be mistyped or cut short.</p>',
        _Part(
            "Where to go from here",
            body=f'<p>The results are on the <a href="{escape(root, quote=True)}">main page</a>. '
            "The questions and the method are in the menu above.</p>",
        ).html(),
        head='<meta name="robots" content="noindex">',
    )
    return framed(_written(page, ""), root, code_link=code_link, contact=site.contact)
