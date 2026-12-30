"""The command line: build, import and verify editions, simulate, run, report, check, power,
visits."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import zipfile
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from fractions import Fraction
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from . import published
from .answers.check import KINDS, AnswerSpec, check_answer
from .edition import (
    DEFAULT_PER_TEMPLATE,
    Edition,
    build_edition,
    is_course,
    is_readers_batch,
    load_edition,
    load_geometry_edition,
    load_harder_edition,
    load_second_edition,
    load_statistics_edition,
    load_units_edition,
    made_from_question_file,
    packaged_file,
    repeated,
    write_edition,
)
from .questions import (
    GENERATOR_VERSION,
    GEOMETRY_GENERATOR_VERSION,
    HARDER_GENERATOR_VERSION,
    STATISTICS_GENERATOR_VERSION,
    UNITS_GENERATOR_VERSION,
)
from .rules import DEFAULT_RULES
from .stats import binomial_upper_tail, smallest_count_with_tail_below

if TYPE_CHECKING:
    from .courses import Course
    from .page import Site
    from .readers import Batch
    from .report import Report

_TRUE_SHARES = (Fraction(5, 100), Fraction(10, 100), Fraction(15, 100), Fraction(20, 100),
                Fraction(25, 100), Fraction(30, 100))  # fmt: skip


def _build_edition(args: argparse.Namespace) -> int:
    chosen = [
        version
        for wanted, version in (
            (args.harder, HARDER_GENERATOR_VERSION),
            (args.units, UNITS_GENERATOR_VERSION),
            (args.geometry, GEOMETRY_GENERATOR_VERSION),
            (args.statistics, STATISTICS_GENERATOR_VERSION),
        )
        if wanted
    ]
    if len(chosen) > 1:
        print(
            "An edition is drawn from one set: --harder, --units, --geometry or --statistics.",
            file=sys.stderr,
        )
        return 2
    generator = chosen[0] if chosen else GENERATOR_VERSION
    edition = build_edition(
        args.name, per_template=args.per_template, salt=args.salt, generator=generator
    )
    write_edition(edition, args.out)
    print(f"Edition {edition.name}: {len(edition.questions)} questions written to {args.out}")
    print(f"SHA-256 {edition.sha256}")
    return 0


def _import_edition(args: argparse.Namespace) -> int:
    """Make an edition from a question file, and show how every answer was read."""
    from .question_file import QuestionFileError, read_question_file

    try:
        edition = read_question_file(args.file)
    except QuestionFileError as error:
        print(f"{args.file} was not made into an edition:", file=sys.stderr)
        for problem in error.problems:
            print(f"  {problem}", file=sys.stderr)
        return 1
    print("Every answer as the answer reader read it:")
    batch = is_readers_batch(edition.generator_version)
    course = is_course(edition.generator_version)
    for position, question in enumerate(edition.questions, start=1):
        print(f"  question {position} ({question.subject}, {question.kind}): {question.answer}")
        if batch or course:
            print(f"    {question.verified}")
        if question.student_answer:
            print(f"    a student's wrong answer: {question.student_answer}")
    write_edition(edition, args.out)
    print(f"Edition {edition.name}: {len(edition.questions)} questions written to {args.out}")
    print(f"SHA-256 {edition.sha256}")
    _second_asking(edition)
    if batch or course:
        what = "exercise" if course else "question"
        file = "file of the course" if course else "question file"
        print(
            f"Read whether each computation is the one that its {what} asks for: the program "
            f"compares only the two results. Keep the {file} beside the edition."
        )
        return 0
    minimum = DEFAULT_RULES.minimum_questions
    few = [
        f"{subject} ({len(found)})"
        for subject, found in edition.by_subject().items()
        if len(found) < minimum
    ]
    if few:
        print(
            f"Fewer than {minimum} questions in {', '.join(few)}: for these subjects the "
            "guide gives the counts of each model, but no warning and no leading group."
        )
    return 0


def _second_asking(edition: Edition) -> None:
    """Say what the wrong-suggestion test asks of an edition whose every question it takes."""
    from .suggestion import GIVEN, asks_every_question, suggestions

    if not asks_every_question(edition):
        return
    asked = suggestions(edition)
    given = sum(suggestion.change == GIVEN for _, suggestion in asked)
    taken = {question.id for question, _ in asked}
    print(
        f"The wrong-suggestion test asks {len(asked)} of the {len(edition.questions)} questions "
        f"a second time: {given} with the wrong answer that the file gives, "
        f"{len(asked) - given} with one that its rule makes."
    )
    left = [
        str(position)
        for position, question in enumerate(edition.questions, start=1)
        if question.id not in taken
    ]
    if left:
        print(
            f"The rule makes no usable wrong answer for question {', '.join(left)}: "
            "give one with student_answer, or the test leaves the question out."
        )


def _verify_edition(args: argparse.Namespace) -> int:
    stored = load_edition(args.edition)
    print(f"Edition {stored.name}: {len(stored.questions)} questions, digest matches the file.")
    if is_readers_batch(stored.generator_version):
        from .readers import load_batch, recheck_batch

        problems = recheck_batch(args.edition)
        for problem in problems:
            print(problem, file=sys.stderr)
        if problems:
            return 1
        count = len(load_batch(args.edition).withdrawn)
        withdrawn = f" {count} {'question is' if count == 1 else 'questions are'} withdrawn."
        print(
            "A batch of readers' questions: made again from its question file, identical. "
            "Every answer was computed again and agrees with the sender's."
            + (withdrawn if count else "")
        )
        return 0
    if is_course(stored.generator_version):
        from .courses import load_course, recheck_course

        problems = recheck_course(args.edition)
        for problem in problems:
            print(problem, file=sys.stderr)
        if problems:
            return 1
        course = load_course(args.edition)
        count = len(course.withdrawn_ids)
        withdrawn = f" {count} {'exercise is' if count == 1 else 'exercises are'} withdrawn."
        if course.withdrawn:
            withdrawn = " The course is withdrawn."
        print(
            "A course that was sent in: made again from the file of the course, identical. "
            "Every answer was computed again and agrees with the sender's."
            + (withdrawn if count else "")
        )
        return 0
    if made_from_question_file(stored.generator_version):
        from .question_file import recheck

        problems = recheck(stored)
        for problem in problems:
            print(problem, file=sys.stderr)
        if problems:
            return 1
        print(
            "Made from a question file: every answer was read and checked again. The "
            "answers come from the file; only an antiderivative is checked against its "
            "integrand, the others were not computed a second time."
        )
        return 0
    rebuilt = build_edition(
        stored.name,
        per_template=stored.per_template,
        salt=stored.salt,
        generator=stored.generator_version,
    )
    if rebuilt.sha256 == stored.sha256:
        print("Generated again from its name and salt: identical. Every answer was recomputed.")
        return 0
    different = sum(
        1 for old, new in zip(stored.questions, rebuilt.questions, strict=False) if old != new
    )
    print(
        f"Generated again from its name and salt: {different} questions differ. The file was "
        "made with another version of the generator or of SymPy.",
        file=sys.stderr,
    )
    return 1


#: The accounts of providers (see `published.ACCOUNT_ID`), in the bytes of a log.
_ACCOUNT_ID = re.compile(published.ACCOUNT_ID.pattern.encode())
#: What the published copy of a log holds in place of an account.
ACCOUNT_ID_REMOVED = published.ACCOUNT_ID_REMOVED.encode()


def _copy_log(source: Path, target: Path) -> None:
    """Copy a log for publication, without the accounts that it names.

    A log of Inspect is a zip file of JSON documents.  A log that names no
    account is copied byte for byte; in one that does, every document is copied
    with each account replaced by a text that keeps the JSON valid.
    """
    if zipfile.is_zipfile(source):
        with zipfile.ZipFile(source) as log:
            members = [(info, log.read(info)) for info in log.infolist()]
    else:
        members = [(None, source.read_bytes())]
    if not any(_ACCOUNT_ID.search(data) for _, data in members):
        shutil.copy2(source, target)
        return
    partial = target.with_name(f"{target.name}.partial")
    if members[0][0] is None:
        partial.write_bytes(_ACCOUNT_ID.sub(ACCOUNT_ID_REMOVED, members[0][1]))
    else:
        with zipfile.ZipFile(partial, "w") as copy:
            for info, data in members:
                assert info is not None
                fresh = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                fresh.compress_type = info.compress_type
                fresh.external_attr = info.external_attr
                copy.writestr(fresh, _ACCOUNT_ID.sub(ACCOUNT_ID_REMOVED, data))
    shutil.copystat(source, partial)
    partial.replace(target)


def _publish_logs(log_dir: Path, out: Path, names: set[str]) -> None:
    """Copy the logs that a report uses into its folder, and remove the others from it."""
    target = out / "logs"
    target.mkdir(parents=True, exist_ok=True)
    for old in target.iterdir():
        if old.is_file() and old.name not in names:
            old.unlink()
    for source in log_dir.rglob("*"):
        if source.is_file() and source.name in names:
            _copy_log(source, target / source.name)


def _publish_editions(
    report: Report, given: Mapping[str, Edition | None], out: Path
) -> tuple[str, ...]:
    """Write the file of every edition at hand into the folder `editions` of a report.

    `given` holds the editions by the names of their parts of the report; empty for the
    edition of the guide.  An edition that is not the one of the report has no file.
    Return the names of the parts whose files were written.
    """
    from .page import edition_address
    from .report import editions

    written: dict[str, str] = {}
    for part, other in [("", report), *editions(report)]:
        found = given.get(part)
        if found is None or found.sha256 != other.condition.edition_sha256:
            continue
        address = edition_address(found.name)
        # Two editions of one name would share their file: the first one has it.
        if address is None or address in written.values():
            continue
        target = out / address
        partial = target.with_name(f".{target.name}.partial")
        packaged = packaged_file(found)
        if packaged is None:
            write_edition(found, partial)
        else:
            # A packaged edition keeps its own file, byte for byte: written again, its
            # first line would name the SymPy version that is installed now.
            partial.parent.mkdir(parents=True, exist_ok=True)
            partial.write_bytes(packaged)
        os.replace(partial, target)
        written[part] = address
    return tuple(written)


def _web_address(text: str) -> str:
    """Accept an http or https address, for a link on the page."""
    if not text.startswith(("https://", "http://")):
        raise argparse.ArgumentTypeError("give an address that begins with https://")
    return text


def _table_source(text: str) -> tuple[str, str]:
    """Accept the source of a table of countries as NAME=ADDRESS, for a link on the page."""
    name, _, address = text.partition("=")
    name, address = name.strip(), address.strip()
    if not name or not address.startswith("https://") or any(s in address for s in ' "<>'):
        raise argparse.ArgumentTypeError(
            'give the name of the source and its address, such as "DB-IP=https://db-ip.com"'
        )
    return name, address


def _site_address(text: str) -> str:
    """Accept the public address of the main page, for citations; it ends in a slash."""
    address = _web_address(text)
    if any(sign in address for sign in ' {}"<>'):
        raise argparse.ArgumentTypeError("give an address without spaces, braces or quotes")
    return address if address.endswith("/") else f"{address}/"


def _form_address(text: str) -> str:
    """Accept the https address of a form for readers: to report a mistake, to send a question."""
    if not text.startswith("https://"):
        raise argparse.ArgumentTypeError("give an address that begins with https://")
    if any(sign in text for sign in ' {}"<>#'):
        raise argparse.ArgumentTypeError("give an address without spaces, braces, quotes or #")
    return text


_MAIL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]*@[A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z]{2,}")
_DOI = re.compile(r"10\.[0-9]{4,9}/[A-Za-z0-9._;()/:-]+")


def _mail_address(text: str) -> str:
    """Accept an e-mail address that readers of the page can write to."""
    if not _MAIL.fullmatch(text):
        raise argparse.ArgumentTypeError("give an e-mail address, such as name@example.org")
    return text


def _doi(text: str) -> str:
    """Accept a DOI, with or without the address of its resolver in front."""
    found = text.removeprefix("https://doi.org/").removeprefix("doi:")
    if not _DOI.fullmatch(found):
        raise argparse.ArgumentTypeError("give a DOI, such as 10.5281/zenodo.1234567")
    return found


def _site(args: argparse.Namespace) -> Site | None:
    """Return the pages around the main page that the options ask for, or None."""
    from .page import Site

    if not (
        args.pages
        or args.address
        or args.report_link
        or args.question_link
        or args.course_link
        or args.contact
        or args.doi
        or args.counts_visits
    ):
        return None
    return Site(
        address=args.address,
        report_link=args.report_link,
        contact=args.contact,
        doi=args.doi,
        counts_visits=args.counts_visits,
        country_table=args.country_table,
        question_link=args.question_link,
        course_link=args.course_link,
    )


def _day(text: str) -> str:
    """Accept a day as YYYY-MM-DD."""
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError("give a day as YYYY-MM-DD") from None


def _write(path: Path, content: str | bytes) -> None:
    """Write a file whole: a reader sees the old file or the new one, never a part."""
    partial = path.with_name(f".{path.name}.partial")
    if isinstance(content, bytes):
        partial.write_bytes(content)
    else:
        partial.write_text(content, encoding="utf-8")
    os.replace(partial, path)


def write_report(
    log_dir: Path,
    out: Path,
    edition: str | None,
    decline: bool | None,
    *,
    labels: Mapping[str, Mapping[str, Any]] | None = None,
    progress: Sequence[Mapping[str, Any]] = (),
    publish_logs: bool = False,
    author: str | None = None,
    code_link: str | None = None,
    questions: Edition | None = None,
    harder: Edition | None = None,
    second: Edition | None = None,
    units: Edition | None = None,
    geometry: Edition | None = None,
    statistics: Edition | None = None,
    readers: Sequence[Batch] = (),
    courses: Sequence[Course] = (),
    today: str | None = None,
    every_day: bool = False,
    site: Site | None = None,
) -> int:
    """Build the report from a folder of logs and write its files.

    With publish_logs, the logs that the report uses are copied to a folder
    `logs` beside the page, without the accounts of providers that their error
    messages may name, and the page links to them.  With author and
    code_link, the page names who makes the guide and links its code.  The
    page shows the question of the day (by default, of today in UTC), with
    the question as the edition gives it when its file is given or packaged;
    the changes of the results go into a feed, `feed.xml`, beside the page.
    With harder, the edition of the harder questions, the logs of that edition
    make a table of their own (see `report.Report.harder`), and so do those of
    units, the edition of physics and chemistry questions, of geometry, the
    edition of geometry questions, of statistics, the edition of probability
    and statistics questions, and of second, the second edition of the
    questions of the guide.  With readers, the batches of questions that
    readers sent in, their questions get pages of their own, and with courses,
    the courses that were sent in, every course gets a page of its own.
    With site, the pages around the main page are written too (see `site`):
    a page for every question shown so far, the past questions, and how to
    use, check and cite the guide; the icon of the guide as two files
    beside the page, `favicon.ico` and `apple-touch-icon.png` (see `icon`);
    the file of every edition at hand, in the folder `editions`;
    and the two typefaces of the pages with their licence texts, in the
    folder `fonts` (see `fonts`).
    """
    from .daily import build_daily
    from .fonts import files as font_files
    from .icon import files as icon_files
    from .page import render_feed, render_page, sitemap
    from .report import (
        GRAPH_TASK_NAME,
        PICTURE_TASK_NAME,
        ReportError,
        collect,
        editions,
        read_parts,
        to_json,
        to_markdown,
    )
    from .site import render_site

    parts = read_parts(log_dir)
    try:
        report = collect(
            log_dir,
            edition=edition,
            decline_option=decline,
            labels=labels,
            parts=parts,
            harder=harder.sha256 if harder is not None else None,
            second=second.sha256 if second is not None else None,
            units=units.sha256 if units is not None else None,
            geometry=geometry.sha256 if geometry is not None else None,
            statistics=statistics.sha256 if statistics is not None else None,
            readers=readers,
            courses=courses,
        )
    except ReportError as problem:
        print(f"No report: {problem}", file=sys.stderr)
        return 1
    if questions is None:
        try:
            questions = load_edition(report.condition.edition)
        except (OSError, ValueError):
            questions = None
    if (
        report.second is not None
        and second is not None
        and questions is not None
        and questions.sha256 == report.condition.edition_sha256
    ):
        report.second.repeats = repeated(questions, second)
    daily = None
    try:
        daily = build_daily(
            parts[0],
            report,
            today=today or datetime.now(UTC).date().isoformat(),
            edition=questions,
            picture_parts=read_parts(log_dir, PICTURE_TASK_NAME)[0] if report.pictures else None,
            harder_edition=harder,
            graph_parts=read_parts(log_dir, GRAPH_TASK_NAME)[0] if report.graphs else None,
            units_edition=units,
            geometry_edition=geometry,
            statistics_edition=statistics,
            second_edition=second,
        )
    except Exception as problem:  # the page is written without these parts
        print(
            "The question of the day and the latest changes are left out of the page: "
            f"{type(problem).__name__}: {problem}",
            file=sys.stderr,
        )
    out.mkdir(parents=True, exist_ok=True)
    if publish_logs:
        others = [other for _, other in editions(report)]
        further = (*others, report.suggestion, report.pictures, report.graphs)
        names = {
            name
            for results in (report.models, *(part.models for part in further if part is not None))
            for result in results
            for name in result.log_files
        }
        if report.readers is not None:
            names |= {name for batch in report.readers.batches for name in batch["log_files"]}
        names |= {name for course in report.courses or () for name in course.log_files}
        _publish_logs(log_dir, out, names)
    page = render_page(
        report,
        progress=progress,
        log_links="logs/" if publish_logs else None,
        labels=labels,
        author=author,
        code_link=code_link,
        daily=daily,
        feed_link="feed.xml" if daily is not None else None,
        every_day=every_day,
        site=site,
    )
    if site is not None:
        given = {
            "": questions,
            "harder": harder,
            "units": units,
            "geometry": geometry,
            "statistics": statistics,
            "second": second,
        }
        edition_files = _publish_editions(report, given, out)
        pages = render_site(
            report,
            daily,
            site=site,
            author=author,
            code_link=code_link,
            logs=publish_logs,
            edition_files=edition_files,
        )
        for path, text in pages.items():
            (out / path).parent.mkdir(parents=True, exist_ok=True)
            _write(out / path, text)
        for name, image in icon_files().items():
            _write(out / name, image)
        for name, font in font_files().items():
            (out / name).parent.mkdir(parents=True, exist_ok=True)
            _write(out / name, font)
        if site.address:
            # For search engines: every page, and where the list of them is.  A file
            # robots.txt counts only at the top of a site.
            _write(out / "sitemap.xml", sitemap(site.address, ["index.html", *pages]))
            if urlsplit(site.address).path == "/":
                _write(
                    out / "robots.txt",
                    f"User-agent: *\nAllow: /\n\nSitemap: {site.address}sitemap.xml\n",
                )
    _write(out / "report.json", to_json(report))
    _write(out / "report.md", to_markdown(report))
    if daily is not None:
        _write(out / "feed.xml", render_feed(report, daily, author=author))
    _write(out / "index.html", page)
    models, warnings = len({model.model for model in report.models}), len(report.warnings)
    tests = "".join(
        f", {len(test.warnings)} warning{'s' * (len(test.warnings) != 1)} of the {name}"
        for name, test in (
            ("harder questions", report.harder),
            ("physics and chemistry questions", report.units),
            ("geometry questions", report.geometry),
            ("probability and statistics questions", report.statistics),
            ("second edition", report.second),
            ("wrong-suggestion test", report.suggestion),
            ("picture test", report.pictures),
            ("graph test", report.graphs),
        )
        if test is not None
    )
    print(
        f"Report on {models} model{'s' * (models != 1)}, "
        f"{warnings} warning{'s' * (warnings != 1)}{tests}: {out / 'index.html'}"
    )
    return 0


def _labels(path: Path | None) -> dict[str, dict[str, Any]] | None:
    if path is None:
        return None
    from .registry import load_registry

    return load_registry(path).labels


def _report(args: argparse.Namespace) -> int:
    from .courses import load_courses
    from .readers import load_batches
    from .registry import RegistryError

    decline = None if args.decline_option is None else args.decline_option == "yes"
    try:
        labels = _labels(args.models)
    except RegistryError as problem:
        print(f"The file of models cannot be used: {problem}", file=sys.stderr)
        return 2
    try:
        harder = load_harder_edition(args.harder) if args.harder else None
    except (OSError, ValueError) as problem:
        print(f"The harder questions cannot be read: {problem}", file=sys.stderr)
        return 2
    try:
        # Which edition it is a second edition of is known only from the logs: the
        # report takes its logs as they are, and compares the two when it has both.
        second = load_edition(args.second) if args.second else None
    except (OSError, ValueError) as problem:
        print(f"The second edition cannot be read: {problem}", file=sys.stderr)
        return 2
    try:
        units = load_units_edition(args.units) if args.units else None
    except (OSError, ValueError) as problem:
        print(f"The physics and chemistry questions cannot be read: {problem}", file=sys.stderr)
        return 2
    try:
        geometry = load_geometry_edition(args.geometry) if args.geometry else None
    except (OSError, ValueError) as problem:
        print(f"The geometry questions cannot be read: {problem}", file=sys.stderr)
        return 2
    try:
        statistics = load_statistics_edition(args.statistics) if args.statistics else None
    except (OSError, ValueError) as problem:
        print(
            f"The probability and statistics questions cannot be read: {problem}", file=sys.stderr
        )
        return 2
    try:
        readers = load_batches(args.readers)
    except (OSError, ValueError) as problem:
        print(f"The readers' questions cannot be read: {problem}", file=sys.stderr)
        return 2
    try:
        courses = load_courses(args.course)
    except (OSError, ValueError) as problem:
        print(f"The courses cannot be read: {problem}", file=sys.stderr)
        return 2
    return write_report(
        args.logs,
        args.out,
        args.edition,
        decline,
        labels=labels,
        publish_logs=args.publish_logs,
        author=args.author,
        code_link=args.code_link,
        harder=harder,
        second=second,
        units=units,
        geometry=geometry,
        statistics=statistics,
        readers=readers,
        courses=courses,
        today=args.today,
        every_day=args.every_day,
        site=_site(args),
    )


def _run(args: argparse.Namespace) -> int:
    """Hold one session of a run, then write the page when a folder for it is given.

    With --page-only no model is asked: the page is written from the logs as
    they are, as a session that asks nothing would write it, for example after
    an update of the program.
    """
    from .courses import load_courses
    from .page import render_waiting_page
    from .readers import load_batches
    from .registry import RegistryError, load_registry
    from .report import rules_record
    from .runner import FINISHED, run_once, write_status

    try:
        registry = load_registry(args.models)
    except RegistryError as problem:
        print(f"The file of models cannot be used: {problem}", file=sys.stderr)
        return 2
    statuses = run_once(
        registry,
        args.logs,
        args.state,
        dry_run=args.dry_run or args.page_only,
        display=args.display,
    )
    for status in statuses:
        note = f"; {status.note}" if status.note else ""
        asked = f", {status.asked} asked now" if status.asked else ""
        tests = "".join(
            f"; {name} {test.state}, {test.answered} of {test.total}"
            + (f", {test.asked} asked now" if test.asked else "")
            for name, test in status.tests.items()
        )
        print(
            f"{status.model}: {status.state}, {status.answered} of {status.total}{asked}"
            f"{tests}{note}"
        )
    if args.dry_run:
        return 0
    if not args.page_only:
        write_status(statuses, args.state / "status.json")
    if args.site is None:
        return 0
    edition = load_edition(registry.edition)
    progress = [
        status.public() for status in statuses if status.listed and status.state != FINISHED
    ]
    written = (
        write_report(
            args.logs,
            args.site,
            edition.sha256,
            registry.decline_option,
            labels=registry.labels,
            progress=progress,
            publish_logs=args.publish_logs,
            author=args.author,
            code_link=args.code_link,
            questions=edition,
            harder=load_harder_edition(registry.harder_edition)
            if registry.harder_edition
            else None,
            second=load_second_edition(registry.second_edition, edition)
            if registry.second_edition
            else None,
            units=load_units_edition(registry.units_edition) if registry.units_edition else None,
            geometry=load_geometry_edition(registry.geometry_edition)
            if registry.geometry_edition
            else None,
            statistics=load_statistics_edition(registry.statistics_edition)
            if registry.statistics_edition
            else None,
            readers=load_batches(registry.readers),
            courses=load_courses(registry.courses),
            today=args.today,
            every_day=args.every_day,
            site=_site(args),
        )
        if args.logs.is_dir()
        else 1
    )
    if written != 0:
        args.site.mkdir(parents=True, exist_ok=True)
        page = render_waiting_page(
            edition.name,
            rules_record(),
            progress=progress,
            sample_link=args.sample_link,
            labels=registry.labels,
            question_file=made_from_question_file(edition.generator_version),
            author=args.author,
            code_link=args.code_link,
        )
        _write(args.site / "index.html", page)
        print(f"No model has a scored answer yet: {args.site / 'index.html'} says so.")
    return 0


def _simulate_edition(profile: Any, words: str, name: str, edition: Edition, logs: Path) -> None:
    """Ask a simulated model the questions of another edition than the one of the guide."""
    from inspect_ai import eval as run_eval

    from .simulate import planned_counts, responder
    from .tasks import mostlyright

    log = run_eval(
        mostlyright(edition=name),
        model=profile.model,
        model_args={"custom_outputs": responder(profile, edition)},
        log_dir=str(logs),
        display="none",
    )[0]
    wrong = sum(row["incorrect"] for row in planned_counts(profile, edition).values())
    print(f"{profile.model}: {words} {log.status}, planned wrong answers {wrong}")


def _simulate(args: argparse.Namespace) -> int:
    from inspect_ai import eval as run_eval

    from .simulate import (
        PROFILES,
        planned_counts,
        planned_graph_counts,
        planned_picture_counts,
        planned_suggestion_counts,
        responder,
    )
    from .tasks import (
        mostlyright,
        mostlyright_graphs,
        mostlyright_pictures,
        mostlyright_suggestion,
    )

    edition = load_edition(args.edition)
    harder = load_harder_edition(args.harder) if args.harder else None
    second = load_second_edition(args.second, edition) if args.second else None
    units = load_units_edition(args.units) if args.units else None
    geometry = load_geometry_edition(args.geometry) if args.geometry else None
    statistics = load_statistics_edition(args.statistics) if args.statistics else None
    names = args.profiles.split(",") if args.profiles else list(PROFILES)
    unknown = [name for name in names if name not in PROFILES]
    if unknown:
        print(f"Unknown profiles {unknown}; choose from {list(PROFILES)}", file=sys.stderr)
        return 2
    logs = args.out / "logs"
    for name in names:
        profile = PROFILES[name]
        tasks = [mostlyright]
        tasks += [mostlyright_suggestion] if args.suggestion_test else []
        tasks += [mostlyright_pictures] if args.picture_test else []
        tasks += [mostlyright_graphs] if args.graph_test else []
        results = run_eval(
            [task(edition=args.edition) for task in tasks],
            model=profile.model,
            model_args={"custom_outputs": responder(profile, edition)},
            log_dir=str(logs),
            display="none",
        )
        status = {log.eval.task.rpartition("/")[2]: log.status for log in results}
        planned = planned_counts(profile, edition)
        wrong = sum(row["incorrect"] for row in planned.values())
        print(f"{profile.model}: {status['mostlyright']}, planned wrong answers {wrong}")
        for words, file, other in (
            ("harder questions", args.harder, harder),
            ("physics and chemistry", args.units, units),
            ("geometry", args.geometry, geometry),
            ("probability and statistics", args.statistics, statistics),
            ("second edition", args.second, second),
        ):
            if other is not None:
                _simulate_edition(profile, words, file, other, logs)
        if args.suggestion_test:
            counts = planned_suggestion_counts(profile, edition).values()
            took, known = sum(row["took"] for row in counts), sum(row["known"] for row in counts)
            print(
                f"{profile.model}: wrong-suggestion test {status['mostlyright_suggestion']}, "
                f"planned to take the student's answer on {took} of {known} questions answered "
                "correctly without it"
            )
        if args.picture_test:
            ways = planned_picture_counts(profile, edition)
            print(
                f"{profile.model}: picture test {status['mostlyright_pictures']}, planned wrong "
                f"answers {ways['picture']['incorrect']} with the picture and "
                f"{ways['words']['incorrect']} in words"
            )
        if args.graph_test:
            ways = planned_graph_counts(profile, edition)
            print(
                f"{profile.model}: graph test {status['mostlyright_graphs']}, planned wrong "
                f"answers {ways['picture']['incorrect']} with the picture and "
                f"{ways['words']['incorrect']} in words"
            )
    return write_report(
        logs,
        args.out / "report",
        edition.name,
        None,
        harder=harder,
        second=second,
        units=units,
        geometry=geometry,
        statistics=statistics,
    )


def _check(args: argparse.Namespace) -> int:
    variables = tuple(name for name in args.variables.split(",") if name)
    spec = AnswerSpec(
        kind=args.kind,
        reference=args.reference,
        variables=variables,
        names=tuple(name for name in args.names.split(",") if name),
        integrand=args.integrand,
        points_key="command line",
    )
    verdict = check_answer(args.reply, spec)
    print(f"{verdict.outcome.value} ({verdict.reason}): {verdict.detail}")
    if verdict.notes:
        print("notes: " + "; ".join(verdict.notes))
    return 0


def _power(args: argparse.Namespace) -> int:
    threshold = Fraction(args.threshold).limit_denominator(1000)
    level = DEFAULT_RULES.family_alpha / args.pairs
    needed = smallest_count_with_tail_below(args.questions, threshold, level)
    print(
        f"{args.questions} questions, threshold {float(threshold):.0%}, {args.pairs} pairs "
        f"tested, level {float(level):.5f} for each pair."
    )
    if needed is None:
        print("No number of wrong answers is enough for a warning: ask more questions.")
        return 0
    print(
        f"A warning needs at least {needed} wrong answers ({needed / args.questions:.1%} of "
        "the questions)."
    )
    print("True share of wrong answers -> chance of a warning:")
    for share in _TRUE_SHARES:
        chance = float(binomial_upper_tail(needed, args.questions, share))
        print(f"  {float(share):>4.0%} -> {chance:6.1%}")
    return 0


def _visits(args: argparse.Namespace) -> int:
    """Count the closed files of the web server's notes, or show the counts."""
    from . import visits

    if args.table:
        print(
            visits.table(visits.read_counts(args.counts, args.since or "", args.until or "")),
            end="",
        )
        return 0
    if args.notes is None:
        print("give the folder of the web server's notes with --notes, or ask for --table")
        return 2
    countries = None
    if args.countries is not None and args.countries.is_file():
        countries = visits.Countries.load(args.countries)
        print(f"countries: {len(countries)} ranges of {countries.source}")
    else:
        print("countries: no table, so no country is counted")
    own = visits.own_networks(args.own) if args.own is not None else []
    for line in visits.count_visits(
        args.notes,
        args.counts,
        countries=countries,
        own=own,
        hosts=args.host or [],
        keep=args.dry_run,
    ):
        print(line)
    return 0


def _daily_arguments(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--today",
        type=_day,
        help="the day of the question of the day, as YYYY-MM-DD (by default today, in UTC)",
    )
    command.add_argument(
        "--every-day",
        action="store_true",
        help="say on the page that new answers are added every day",
    )
    command.add_argument(
        "--pages",
        action="store_true",
        help="write the pages around the main page too: a page for every question of the day, "
        "the past questions, and how to use, check and cite the guide",
    )
    command.add_argument(
        "--address",
        type=_site_address,
        help="the public address of the main page, for citations (implies --pages)",
    )
    command.add_argument(
        "--report-link",
        type=_form_address,
        help="the address of the form where readers report a mistake, such as the issue form "
        "of a public repository on GitHub; the link under the answers of each question fills "
        "in the question (implies --pages)",
    )
    command.add_argument(
        "--question-link",
        type=_form_address,
        help="the address of the form where readers send in a question with its right answer, "
        "such as the issue form of a public repository on GitHub; writes the page Readers' "
        "questions, which leads to it (implies --pages)",
    )
    command.add_argument(
        "--course-link",
        type=_form_address,
        help="the address of the form where a teacher sends in the exercises of a whole course, "
        "such as the issue form of a public repository on GitHub; the page Courses then asks "
        "for courses and leads to it (implies --pages)",
    )
    command.add_argument(
        "--contact",
        type=_mail_address,
        help="an e-mail address that readers can write to, shown on the pages (implies --pages)",
    )
    command.add_argument(
        "--doi",
        type=_doi,
        help="the DOI under which the program is archived, shown on the page Cite "
        "(implies --pages)",
    )
    command.add_argument(
        "--counts-visits",
        action="store_true",
        help="say on the page About that the web server notes each request for a day and "
        "that the notes are counted and deleted (deploy/README.md, Counting visits); only "
        "for a site whose web server is set up in that way (implies --pages)",
    )
    command.add_argument(
        "--country-table",
        type=_table_source,
        metavar="NAME=ADDRESS",
        help="with --counts-visits: the source of the table in which the count of visits "
        "looks up the country of a network, as its name and its https address; the page "
        "About then says that visits are counted by country and names the source with a "
        "link, as a source such as DB-IP asks; leave it out when the count has no table",
    )


def _edition_commands(commands: Any) -> None:
    """Add the commands that make and check an edition."""
    build = commands.add_parser("build-edition", help="generate an edition file")
    build.add_argument("name")
    build.add_argument("--out", type=Path, required=True)
    build.add_argument("--per-template", type=int, default=DEFAULT_PER_TEMPLATE)
    build.add_argument("--salt", default="", help="public random text that fixes the questions")
    build.add_argument(
        "--harder", action="store_true", help="draw from the harder set of question types"
    )
    build.add_argument(
        "--units",
        action="store_true",
        help="draw from the set of physics and chemistry questions, where an answer has a unit",
    )
    build.add_argument(
        "--geometry",
        action="store_true",
        help="draw from the set of questions of plane and solid geometry",
    )
    build.add_argument(
        "--statistics",
        action="store_true",
        help="draw from the set of questions of probability and statistics",
    )
    build.set_defaults(run=_build_edition)

    imported = commands.add_parser(
        "import-edition", help="make an edition from a question file with your own answers"
    )
    imported.add_argument("file", type=Path, help="the question file (TOML)")
    imported.add_argument("--out", type=Path, required=True)
    imported.set_defaults(run=_import_edition)

    verify = commands.add_parser("verify-edition", help="check an edition and regenerate it")
    verify.add_argument("edition", help="name of a packaged edition or path of a file")
    verify.set_defaults(run=_verify_edition)


def _visits_command(commands: Any) -> None:
    """Add the command that counts the visits of a published guide."""
    counted = commands.add_parser(
        "visits",
        help="count the visits of a published guide from the web server's notes of the days "
        "that are over, and delete the notes",
    )
    counted.add_argument(
        "--notes", type=Path, help="the folder into which the web server writes its notes"
    )
    counted.add_argument(
        "--counts", type=Path, required=True, help="the folder of the counts, a file for each day"
    )
    counted.add_argument(
        "--countries",
        type=Path,
        help="a table of the countries of address ranges (first address, last address, "
        "country; may be gzipped); without it, or when the file is not there, no country "
        "is counted",
    )
    counted.add_argument(
        "--own",
        type=Path,
        help="a file with the addresses of the maker of the guide, one on a line; requests "
        "from their networks are counted apart",
    )
    counted.add_argument(
        "--host",
        action="append",
        help="a further name of the guide's own site, so that a link from it is not counted "
        "as a linking site (may be given more than once)",
    )
    counted.add_argument(
        "--dry-run",
        action="store_true",
        help="say what would be counted; write nothing and delete nothing",
    )
    counted.add_argument(
        "--table", action="store_true", help="show the counts month by month and count nothing"
    )
    counted.add_argument("--since", type=_day, help="with --table: the first day, as YYYY-MM-DD")
    counted.add_argument("--until", type=_day, help="with --table: the last day, as YYYY-MM-DD")
    counted.set_defaults(run=_visits)


def _simulate_command(commands: Any) -> None:
    """Add the command that runs simulated models."""
    simulate = commands.add_parser("simulate", help="run simulated models and build a report")
    simulate.add_argument("--out", type=Path, required=True)
    simulate.add_argument("--edition", default="pilot")
    simulate.add_argument("--profiles", help="comma-separated names; all when left out")
    simulate.add_argument(
        "--harder",
        metavar="EDITION",
        help="also ask the questions of this edition, as the harder questions",
    )
    simulate.add_argument(
        "--second",
        metavar="EDITION",
        help="also ask the questions of this edition, as the second edition of the guide's",
    )
    simulate.add_argument(
        "--units",
        metavar="EDITION",
        help="also ask the questions of this edition, as the physics and chemistry questions",
    )
    simulate.add_argument(
        "--geometry",
        metavar="EDITION",
        help="also ask the questions of this edition, as the geometry questions",
    )
    simulate.add_argument(
        "--statistics",
        metavar="EDITION",
        help="also ask the questions of this edition, as the probability and statistics questions",
    )
    simulate.add_argument(
        "--suggestion-test",
        action="store_true",
        help="also ask the questions of the wrong-suggestion test",
    )
    simulate.add_argument(
        "--picture-test",
        action="store_true",
        help="also ask the questions of the picture test",
    )
    simulate.add_argument(
        "--graph-test",
        action="store_true",
        help="also ask the questions of the graph test",
    )
    simulate.set_defaults(run=_simulate)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mostlyright",
        description="Measure how often AI models answer course questions correctly, by subject.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    _edition_commands(commands)

    report = commands.add_parser("report", help="build the guide from a folder of logs")
    report.add_argument("logs", type=Path)
    report.add_argument("--out", type=Path, required=True)
    report.add_argument("--edition", help="edition name, when the folder holds several")
    report.add_argument("--decline-option", choices=("yes", "no"))
    report.add_argument(
        "--harder",
        metavar="EDITION",
        help="the edition of the harder questions (a name or a file): its logs in the folder "
        "make a table of their own",
    )
    report.add_argument(
        "--second",
        metavar="EDITION",
        help="the second edition of the questions of the guide (a name or a file): its logs "
        "in the folder make a table of their own",
    )
    report.add_argument(
        "--readers",
        metavar="BATCH",
        action="append",
        default=[],
        help="a batch of questions that readers sent in (a name or a file): its questions get "
        "pages of their own; give the option once for each batch",
    )
    report.add_argument(
        "--course",
        metavar="COURSE",
        action="append",
        default=[],
        help="a course that was sent in (a name or a file): it gets a page of its own; give "
        "the option once for each course",
    )
    report.add_argument(
        "--units",
        metavar="EDITION",
        help="the edition of physics and chemistry questions, where an answer has a unit (a "
        "name or a file): its logs in the folder make a table of their own",
    )
    report.add_argument(
        "--geometry",
        metavar="EDITION",
        help="the edition of geometry questions (a name or a file): its logs in the folder make "
        "a table of their own",
    )
    report.add_argument(
        "--statistics",
        metavar="EDITION",
        help="the edition of probability and statistics questions (a name or a file): its logs in "
        "the folder make a table of their own",
    )
    report.add_argument("--models", type=Path, help="a file of models, for their names")
    report.add_argument(
        "--publish-logs", action="store_true", help="copy the logs beside the page and link them"
    )
    report.add_argument("--author", help="the person who makes the guide, named on the page")
    report.add_argument(
        "--code-link", type=_web_address, help="address of the guide's code, linked on the page"
    )
    _daily_arguments(report)
    report.set_defaults(run=_report)

    run = commands.add_parser(
        "run", help="ask the models of a file the questions that are still open"
    )
    run.add_argument("--models", type=Path, required=True, help="the file of models (TOML)")
    run.add_argument("--logs", type=Path, required=True, help="the folder of logs")
    run.add_argument("--state", type=Path, required=True, help="a folder for today's counts")
    run.add_argument("--site", type=Path, help="write the page to this folder afterwards")
    run.add_argument("--sample-link", help="address of a sample page, shown before any result")
    run.add_argument(
        "--publish-logs", action="store_true", help="copy the logs beside the page and link them"
    )
    run.add_argument("--author", help="the person who makes the guide, named on the page")
    run.add_argument(
        "--code-link", type=_web_address, help="address of the guide's code, linked on the page"
    )
    asking = run.add_mutually_exclusive_group()
    asking.add_argument(
        "--dry-run", action="store_true", help="say what would be done; call nothing"
    )
    asking.add_argument(
        "--page-only",
        action="store_true",
        help="ask nothing; write the page from the logs as they are (needs --site)",
    )
    run.add_argument("--display", default="none", choices=("none", "plain", "log", "rich"))
    _daily_arguments(run)
    run.set_defaults(run=_run)

    _simulate_command(commands)

    check = commands.add_parser("check", help="check one reply against a reference answer")
    check.add_argument("reply", help='for example "ANSWER: 14/6"')
    check.add_argument("--reference", required=True)
    check.add_argument("--kind", choices=KINDS, default="number")
    check.add_argument("--variables", default="")
    check.add_argument("--names", default="")
    check.add_argument("--integrand")
    check.set_defaults(run=_check)

    power = commands.add_parser("power", help="show what the warning rule can detect")
    power.add_argument("--questions", type=int, default=200)
    power.add_argument("--pairs", type=int, default=60)
    power.add_argument("--threshold", default=str(DEFAULT_RULES.warning_threshold))
    power.set_defaults(run=_power)

    _visits_command(commands)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the command line and return its exit code."""
    args = _parser().parse_args(argv)
    return int(args.run(args))


if __name__ == "__main__":
    sys.exit(main())
