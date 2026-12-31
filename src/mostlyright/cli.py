"""The command line: build, import and verify editions, simulate, run, report, recheck, fetch,
tables, snapshot, audit, check, power, visits."""

from __future__ import annotations

import argparse
import contextlib
import errno
import gzip
import io
import os
import random
import re
import shutil
import sys
import tempfile
import zipfile
from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from datetime import UTC, date, datetime
from fractions import Fraction
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from . import __version__, published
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
    made_by_first_reader,
    made_from_question_file,
    packaged_file,
    repeated,
    template_order,
    write_edition,
)
from .questions import (
    GENERATOR_VERSION,
    GEOMETRY_GENERATOR_VERSION,
    HARDER_GENERATOR_VERSION,
    STATISTICS_GENERATOR_VERSION,
    TEMPLATE_SETS,
    UNITS_GENERATOR_VERSION,
)
from .rules import DEFAULT_RULES, decide_leading_group
from .stats import binomial_upper_tail, mcnemar_exact, smallest_count_with_tail_below

if TYPE_CHECKING:
    from .courses import Course
    from .page import Site
    from .readers import Batch
    from .report import Part, Report
    from .site import Published

_TRUE_SHARES = (Fraction(5, 100), Fraction(10, 100), Fraction(15, 100), Fraction(20, 100),
                Fraction(25, 100), Fraction(30, 100))  # fmt: skip

#: What `power` takes for the numbers that are not given: the questions of a subject, the
#: pairs tested, and with --leading the chance that a model answers a question right.
_QUESTIONS, _PAIRS, _RIGHT = 200, 60, Fraction(9, 10)

#: How many subjects `power --leading` simulates, and the seed of their random numbers.
_SIMULATED_SUBJECTS = 4000
_SIMULATION_SEED = 20261230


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


def _printable(text: str) -> str:
    r"""Return a text on one line, each sign that has no picture as its escape, such as \x1b."""
    return "".join(sign if sign.isprintable() else repr(sign)[1:-1] for sign in text)


def _import_edition(args: argparse.Namespace) -> int:
    """Make an edition from a question file, and show how every question was read."""
    from .mathml import shown_as_written
    from .question_file import QuestionFileError, read_question_file

    try:
        edition = read_question_file(args.file)
    except QuestionFileError as error:
        print(f"{args.file} was not made into an edition:", file=sys.stderr)
        for problem in error.problems:
            # A problem can name a part of the file, which a stranger may have written.
            print(f"  {_printable(problem)}", file=sys.stderr)
        return 1
    print('Every answer as the answer reader read it, and after "| " the text of its question:')
    batch = is_readers_batch(edition.generator_version)
    course = is_course(edition.generator_version)
    for position, question in enumerate(edition.questions, start=1):
        print(f"  question {position} ({question.subject}, {question.kind}): {question.answer}")
        # Each line of the text is marked: none of them can pass for a line of the program.
        print("    | " + question.prompt.replace("\n", "\n    | "))
        if raw := [" ".join(part.split()) for part in shown_as_written(question.prompt)]:
            print(f"    the pages show this as it is written, not as a formula: {', '.join(raw)}")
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


def _older_latex(stored: Edition) -> str:
    """Say what the comparison of an edition of the first question file reader left out."""
    if not made_by_first_reader(stored.generator_version):
        return ""
    return (
        "The answers in LaTeX were left out of the comparison: an earlier version of the "
        f"program wrote them ({stored.generator_version}). The answer checker marks each of "
        "them correct. "
    )


def _verify_edition(args: argparse.Namespace) -> int:
    try:
        stored = load_edition(args.edition)
    except (OSError, ValueError) as problem:
        print(f"The edition cannot be read: {problem}", file=sys.stderr)
        return 1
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
            f"{_older_latex(stored)}"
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
            f"{_older_latex(stored)}"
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
    if stored.generator_version not in TEMPLATE_SETS:
        print(
            "Its questions cannot be made again: they are of the set of question types "
            f"{stored.generator_version}, which this version of the program does not have. It has "
            f"these sets: {', '.join(TEMPLATE_SETS)}.",
            file=sys.stderr,
        )
        return 1
    rebuilt = build_edition(
        stored.name,
        per_template=stored.per_template,
        salt=stored.salt,
        generator=stored.generator_version,
    )
    if rebuilt.sha256 == stored.sha256:
        print("Generated again from its name and salt: identical. Every answer was recomputed.")
        return 0
    for line in _differences(stored, rebuilt):
        print(line, file=sys.stderr)
    return 1


def _differences(stored: Edition, rebuilt: Edition) -> list[str]:
    """Return sentences on how an edition differs from the one that the program makes again."""
    made = {question.id: question for question in rebuilt.questions}
    held = {(question.subject, question.template) for question in stored.questions}
    order = template_order(stored.generator_version)
    added = ["/".join(found) for found in order if found not in held]
    different = sum(1 for question in stored.questions if made.get(question.id) != question)
    again = "Generated again from its name and salt:"
    said = []
    if added:
        said.append(
            f"The program has {'a question type' if len(added) == 1 else 'question types'} that "
            f"this edition does not have: {', '.join(added)}. A set of types is closed once an "
            "edition of it is published: see docs/ADDING-A-QUESTION-TYPE.md."
        )
    if different:
        said.append(
            f"{again} {different} {'question differs' if different == 1 else 'questions differ'}. "
            "The file was changed, or made with another version of the generator or of SymPy."
        )
    if said:
        return said
    absent = len(made.keys() - {question.id for question in stored.questions})
    if absent:
        return [
            f"{again} the file lacks {absent} of the {len(made)} questions. The questions that it "
            "holds are the same."
        ]
    if len(stored.questions) > len(made):
        return [f"{again} the questions are the same, but the file holds some more than once."]
    return [f"{again} the questions are the same, but their order is not."]


#: The accounts of providers (see `published.ACCOUNT_ID`), in the bytes of a log.
_ACCOUNT_ID = re.compile(published.ACCOUNT_ID.pattern.encode())
#: What every such account holds.  Looking for these texts first takes a tenth of the time.
_ACCOUNT_MARKS = (b"org_", b"org-")
#: What the published copy of a log holds in place of an account.
ACCOUNT_ID_REMOVED = published.ACCOUNT_ID_REMOVED.encode()
#: Why the tables have no answer from a log that was published before and is not in the folder
#: from which a report is made.
_NOT_HERE = "it is not among the logs from which these tables were made"


def _names_account(data: bytes) -> bool:
    """Tell whether a document of a log names an account of a provider."""
    return any(mark in data for mark in _ACCOUNT_MARKS) and _ACCOUNT_ID.search(data) is not None


def _copy_log(source: Path, target: Path) -> dict[str, Any]:
    """Copy a log for publication, without the accounts that it names.

    A log of Inspect is a zip file of JSON documents.  A log that names no
    account is copied byte for byte; in one that does, every document is copied
    with each account replaced by a text that keeps the JSON valid.  Returned is
    what the list of the published logs says of the copy (see `log_files`).

    Raises:
        LogError: the log is damaged, so nobody can tell whether it names an account.
    """
    from .log_files import LogError, documents, listed

    data = source.read_bytes()
    try:
        members = documents(data)
    except LogError as problem:
        raise LogError(
            f"{source} cannot be published: {problem}. Put a whole copy of it in its place, or "
            "take it out of the folder."
        ) from problem
    if any(_names_account(document) for _, document in members):
        members = [
            (info, _ACCOUNT_ID.sub(ACCOUNT_ID_REMOVED, document)) for info, document in members
        ]
        data = members[0][1] if members[0][0] is None else _packed(members)
    partial = target.with_name(f"{target.name}.partial")
    partial.write_bytes(data)
    shutil.copystat(source, partial)
    partial.replace(target)
    return listed(target.name, data, members)


def _packed(members: Sequence[tuple[zipfile.ZipInfo | None, bytes]]) -> bytes:
    """Pack the documents of a log into a zip file, in the way in which each was packed."""
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w") as copy:
        for info, data in members:
            assert info is not None
            fresh = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            fresh.compress_type = info.compress_type
            fresh.external_attr = info.external_attr
            copy.writestr(fresh, data)
    return file.getvalue()


def _publish_logs(log_dir: Path, out: Path, names: Collection[str]) -> list[dict[str, Any]]:
    """Copy the logs that are named into the folder of a report; no log there is ever removed.

    Returned is what the list of the published logs says of every log in the folder, in the
    order of their names (see `log_files.listed`).
    """
    from .log_files import LOG_LIST, is_log, listed

    target = out / "logs"
    target.mkdir(parents=True, exist_ok=True)
    entries = {
        source.name: _copy_log(source, target / source.name)
        for source in log_dir.rglob("*")
        if source.is_file() and source.name in names
    }
    for old in target.iterdir():
        if not old.is_file() or old.name in entries or old.name == LOG_LIST:
            continue
        if is_log(old.name):
            entries[old.name] = listed(old.name, old.read_bytes())
        else:
            old.unlink()
    return [entries[name] for name in sorted(entries)]


def _not_here(log: Path, report: Report) -> str:
    """Say why the tables have no answer from a published log that is no longer at hand.

    A run under another version of the method, for example, would not be in them either way.
    """
    from .log_files import HEADERS, LogError, documents, log_header
    from .report import apart

    try:
        header = log_header(documents(log.read_bytes(), HEADERS))
        return apart(header["eval"].get("metadata") or {}, report) or _NOT_HERE
    except (LogError, KeyError, AttributeError, TypeError):
        return _NOT_HERE


def _publish_answers(report: Report, parts: Sequence[Part], log_dir: Path, out: Path) -> Published:
    """Write what stands behind the tables of a report: its logs, their list and every answer.

    `parts` are the logs of the guide and of its tests as they were read for the report: no
    answer is read from a log again.  Published are the logs that the report uses, and those
    beside them that hold answers too (see `report.left_out_logs`).  A log that was published
    before stays, and the list says why the tables have no answer from it.
    """
    from .log_files import LOG_LIST, log_list
    from .report import ANSWERS_FILE, answer_rows, answers_csv, left_out_logs, used_logs
    from .site import Published

    rows = answer_rows(report, parts)
    counted = Counter(row.log for row in rows)
    used, left_out = used_logs(report), left_out_logs(report, parts)
    whys = {item["log"]: item["why"] for item in report.skipped} | left_out
    entries = _publish_logs(log_dir, out, used | left_out.keys())
    for entry in entries:
        name = str(entry["name"])
        entry["answers"] = counted[name]
        if name in used and not counted[name]:
            entry["not_in_the_tables"] = "its answers are to questions that were withdrawn"
        elif name not in used:
            entry["not_in_the_tables"] = whys.get(name) or _not_here(out / "logs" / name, report)
    _write(out / "logs" / LOG_LIST, log_list(entries))
    packed = gzip.compress(answers_csv(rows).encode("utf-8"), mtime=0)
    # The tenth byte names the system that packed the file, and one Python writes there what
    # another one does not: 255, "unknown", keeps the file the same.
    _write(out / ANSWERS_FILE, packed[:9] + b"\xff" + packed[10:])
    return Published(answers=Counter(row.part for row in rows), logs=entries)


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
_ORCID = re.compile(r"(?:[0-9]{4}-){3}[0-9]{3}[0-9X]")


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


def _orcid(text: str) -> str:
    """Accept an ORCID iD whose check digit is right, with or without its address in front."""
    found = text.removeprefix("https://orcid.org/")
    if not _ORCID.fullmatch(found):
        raise argparse.ArgumentTypeError("give an ORCID iD, such as 0000-0002-1825-0097")
    # The last sign is the check digit of ISO 7064, MOD 11-2; an X stands for ten.
    total = 0
    for digit in found.replace("-", "")[:-1]:
        total = (total + int(digit)) * 2
    check = (12 - total % 11) % 11
    if found[-1] != ("X" if check == 10 else str(check)):
        raise argparse.ArgumentTypeError(
            "the last sign of this ORCID iD does not fit the others: look for a wrong digit"
        )
    return found


def _words(text: str) -> str:
    """Accept a text for a page, on one line and with one space between two words."""
    words = " ".join(text.split())
    if not words:
        raise argparse.ArgumentTypeError("give a text")
    return words


def _site(args: argparse.Namespace) -> Site | None:
    """Return the pages around the main page that the options ask for, or None."""
    from .page import Site

    if not (
        args.pages
        or args.address
        or args.report_link
        or args.question_link
        or args.course_link
        or args.users_link
        or args.contact
        or args.doi
        or args.orcid
        or args.author_note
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
        users_link=args.users_link,
        orcid=args.orcid,
        author_note=args.author_note,
    )


def _day(text: str) -> str:
    """Accept a day as YYYY-MM-DD."""
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError("give a day as YYYY-MM-DD") from None


def _past_day(text: str) -> str:
    """Accept a day as YYYY-MM-DD that is over in UTC: until its end, more logs can be made."""
    day = _day(text)
    if day >= datetime.now(UTC).date().isoformat():
        raise argparse.ArgumentTypeError("give a day that is over in UTC, such as yesterday")
    return day


def _chance(text: str) -> Fraction:
    """Accept a chance, a number from 0 to 1, as a decimal or as a fraction."""
    try:
        chance = Fraction(text)
    except (ValueError, ZeroDivisionError):
        chance = Fraction(-1)
    if not 0 <= chance <= 1:
        raise argparse.ArgumentTypeError("give a number from 0 to 1, such as 0.9")
    return chance


def _write(path: Path, content: str | bytes) -> None:
    """Write a file whole: a reader sees the old file or the new one, never a part.

    When that fails, nothing stays behind, and the error names the file.
    """
    partial = path.with_name(f".{path.name}.partial")
    try:
        if isinstance(content, bytes):
            partial.write_bytes(content)
        else:
            partial.write_text(content, encoding="utf-8")
        os.replace(partial, path)
    except OSError as problem:
        with contextlib.suppress(OSError):
            partial.unlink()
        raise OSError(problem.errno, problem.strerror, str(path)) from None


def _folder_above(path: Path) -> Path:
    """Return the nearest folder above a path that is there already."""
    return next(folder for folder in path.absolute().parents if folder.exists())


def _try_to_write(path: Path, *, folder: bool = False) -> None:
    """Fail now when a file, or a folder, could not be written after long work.

    Nothing stays behind.
    """
    try:
        if path.is_dir() and not folder:
            raise IsADirectoryError(errno.EISDIR, os.strerror(errno.EISDIR))
        with tempfile.TemporaryFile(dir=_folder_above(path)):
            pass
    except OSError as problem:
        raise OSError(problem.errno, problem.strerror, str(path)) from None


def _cannot_publish(log_dir: Path, out: Path) -> str:
    """Say why the logs of a folder cannot be copied beside a report; empty when they can."""
    if not log_dir.is_dir():
        return f"{log_dir} is not a folder. Give the folder that holds the logs."
    if (out / "logs").resolve() == log_dir.resolve():
        return (
            "The published copies of the logs would take the place of the logs themselves: "
            "choose another folder for the report."
        )
    return ""


def _no_report(
    problem: Exception,
    log_dir: Path,
    until: str | None,
    chosen: tuple[str | None, bool | None],
    further: Sequence[Edition],
) -> str:
    """Say why there is no report, and with a last day that is too early which one to give.

    `chosen` is what the report was asked for: the edition, by its name or its digest, and
    whether the models could decline.  `further` are its other editions.
    """
    from .log_files import begun_after
    from .report import TASK_NAME, no_log, read_parts, unread_words, utc_day

    if until is None:
        return f"No report: {problem}"
    edition, decline = chosen
    apart = {found.sha256 for found in further}
    every, unread = read_parts(log_dir)
    begun = [
        utc_day(part.created)
        for part in every
        if part.scored
        and (condition := part.condition).edition_sha256 not in apart
        and (edition in {None, condition.edition} or condition.edition_sha256.startswith(edition))
        and decline in {None, condition.decline_option}
    ]
    why = str(problem)
    # Without a log that suits, the first log of the task still tells that the day is too early.
    first = min(begun or [utc_day(part.created) for part in every], default="")
    if first > until:
        # A log that could not be read may be an earlier one.
        can, note = unread_words([one for one in unread if not begun_after(one["log"], first)])
        what = "with an answer for this report" if begun else f"of the task {TASK_NAME}"
        over = first < datetime.now(UTC).date().isoformat()
        why = (
            f"the first log {what} in {log_dir}{can} was begun on {first}. "
            f"{'Give that day or a later one.' if over else 'Leave --until out.'}{note}"
        )
    elif not every:
        why = no_log(log_dir, every, unread)
    return f"No report from the logs begun by the end of {until} (UTC): {why}"


def _first_runs(
    report: Report, parts: Sequence[Part], test_parts: Callable[[str], Sequence[Part]]
) -> dict[str, datetime]:
    """Return when the first run of each set and of each test began (see `site.first_runs`).

    The report may no longer show that run, so it is looked for in all the logs: `parts` are
    those of the questions, and `test_parts` returns those of a further test, by its task.
    """
    from .report import GRAPH_TASK_NAME, PICTURE_TASK_NAME, SUGGESTION_TASK_NAME
    from .site import first_runs

    tests = (
        ("suggestion", report.suggestion, SUGGESTION_TASK_NAME),
        ("pictures", report.pictures, PICTURE_TASK_NAME),
        ("graphs", report.graphs, GRAPH_TASK_NAME),
    )
    return first_runs(
        report, parts, {part: test_parts(task) for part, test, task in tests if test is not None}
    )


def _write_at_address(out: Path, site: Site, pages: Sequence[str], code_link: str | None) -> None:
    """Write the files that a site has beside its pages when it knows its own address.

    `sitemap.xml` lists every page for search engines.  At the top of a site, where alone a
    browser or a robot looks for them, `robots.txt` says where that list is, and `404.html` is
    the page for an address that does not exist.
    """
    from .page import sitemap
    from .site import MISSING, missing_page

    if not site.address:
        return
    _write(out / "sitemap.xml", sitemap(site.address, pages))
    if urlsplit(site.address).path == "/":
        _write(out / MISSING, missing_page(site, code_link=code_link))
        _write(
            out / "robots.txt",
            f"User-agent: *\nAllow: /\n\nSitemap: {site.address}sitemap.xml\n",
        )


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
    until: str | None = None,
    same_method: bool = False,
) -> int:
    """Build the report from a folder of logs and write its files.

    With publish_logs, the logs that the report uses are copied to a folder
    `logs` beside the page, without the accounts of providers that their error
    messages may name, and the page links to them; beside them comes their list,
    and beside the page a file with every answer that the tables count (see
    `_publish_answers`).  With author and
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
    With until, a day such as 2026-12-24, only the logs begun by the end of
    that day count (see `report.read_parts`), and every page says so; the
    question of the day is then the one of that day, unless today is given.
    With same_method, nothing is written when the verdicts in the logs were
    given under another version of the method than the one of this program,
    which the pages name.
    """
    from .daily import build_daily
    from .fonts import files as font_files
    from .icon import files as icon_files
    from .page import render_feed, render_page, version_day
    from .report import (
        GRAPH_TASK_NAME,
        PICTURE_TASK_NAME,
        TEST_TASK_NAMES,
        ReportError,
        about_guide,
        collect,
        read_parts,
        to_json,
        to_markdown,
    )
    from .site import LICENCE, LICENCE_LINK, render_site

    if publish_logs and (why := _cannot_publish(log_dir, out)):
        print(why, file=sys.stderr)
        return 2

    @cache
    def test_parts(task: str) -> list[Part]:
        return read_parts(log_dir, task, until)[0]

    parts = read_parts(log_dir, until=until)
    try:
        report = collect(
            log_dir,
            edition=edition,
            decline_option=decline,
            labels=labels,
            parts=parts,
            test_parts=test_parts,
            harder=harder.sha256 if harder is not None else None,
            second=second.sha256 if second is not None else None,
            units=units.sha256 if units is not None else None,
            geometry=geometry.sha256 if geometry is not None else None,
            statistics=statistics.sha256 if statistics is not None else None,
            readers=readers,
            courses=courses,
        )
    except ReportError as problem:
        further = [
            *filter(None, (harder, second, units, geometry, statistics)),
            *(sent.edition for sent in (*readers, *courses)),
        ]
        print(_no_report(problem, log_dir, until, (edition, decline), further), file=sys.stderr)
        return 1
    judged = report.condition.method_version
    if same_method and judged != report.method_version:
        print(
            f"No report: the answers in the logs were judged by version {judged or 'unknown'} of "
            f"the method, and this program has version {report.method_version}, whose rules its "
            "pages describe. Use a version of the program that has the method of the logs.",
            file=sys.stderr,
        )
        return 1
    report.until = until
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
            today=today or until or datetime.now(UTC).date().isoformat(),
            edition=questions,
            picture_parts=test_parts(PICTURE_TASK_NAME) if report.pictures else None,
            harder_edition=harder,
            graph_parts=test_parts(GRAPH_TASK_NAME) if report.graphs else None,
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
    report.about = about_guide(
        day=version_day(report, daily),
        author=author,
        address=site.address if site is not None else None,
        # The page of the data puts the results under this licence: without it nothing does.
        licence=(LICENCE, LICENCE_LINK) if site is not None else None,
        code_link=code_link,
        doi=site.doi if site is not None else None,
    )
    out.mkdir(parents=True, exist_ok=True)
    behind = None
    if publish_logs:
        every = [*parts[0], *(part for task in TEST_TASK_NAMES for part in test_parts(task))]
        behind = _publish_answers(report, every, log_dir, out)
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
            began=_first_runs(report, parts[0], lambda task: read_parts(log_dir, task)[0]),
            logs=publish_logs,
            edition_files=edition_files,
            published=behind,
        )
        for path, text in pages.items():
            (out / path).parent.mkdir(parents=True, exist_ok=True)
            _write(out / path, text)
        for name, image in icon_files().items():
            _write(out / name, image)
        for name, font in font_files().items():
            (out / name).parent.mkdir(parents=True, exist_ok=True)
            _write(out / name, font)
        _write_at_address(out, site, ["index.html", *pages], code_link)
    _write(out / "report.json", to_json(report))
    _write(out / "report.md", to_markdown(report))
    if daily is not None:
        address = site.address if site is not None else None
        _write(out / "feed.xml", render_feed(report, daily, author=author, address=address))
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
        until=args.until,
        same_method=True,
    )


def _none_measured(log_dir: Path, site: Path) -> bool:
    """Tell whether no model has been measured yet, as the page of a new guide says.

    One has when a report lies in the folder of the site, or when a log has a scored answer.
    With a log that cannot be read nobody knows, and the page must not say it.
    """
    from .report import TASK_NAME, TEST_TASK_NAMES, read_parts

    if (site / "report.json").is_file():
        return False
    if not log_dir.is_dir():
        return True
    found = [read_parts(log_dir, task) for task in (TASK_NAME, *TEST_TASK_NAMES)]
    return not any(unread or any(part.scored for part in parts) for parts, unread in found)


def _run(args: argparse.Namespace) -> int:
    """Hold one session of a run, then write the page when a folder for it is given.

    With --page-only no model is asked: the page is written from the logs as
    they are, as a session that asks nothing would write it, for example after
    an update of the program.  When the logs give no report although a model was
    measured, the pages stay as they are, and the command does not end with 0.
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
        if not _none_measured(args.logs, args.site):
            why = "" if args.logs.is_dir() else f"There is no folder {args.logs}. "
            print(f"{why}Nothing was written to {args.site}.", file=sys.stderr)
            return written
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


def _left_out(models: int, questions: int, right: Fraction) -> float:
    """Return how often the leading group leaves out a model when all models are equal.

    Each simulated model answers every question right with the same chance, independently
    of the other models and of the other questions.  The rule of the guide decides on each
    simulated subject, and the result is the share of the subjects in which it leaves out
    at least one model.  The seed is fixed: the same command prints the same share.
    """
    # For one seed, random() gives the same numbers in every version of Python.
    draw = random.Random(_SIMULATION_SEED).random
    chance = float(right)
    asked = [str(question) for question in range(questions)]
    names = [str(model) for model in range(models)]
    subjects = 0
    for _ in range(_SIMULATED_SUBJECTS):
        correct = {name: {question: draw() < chance for question in asked} for name in names}
        subjects += any(not found.leading for found in decide_leading_group(correct).values())
    return subjects / _SIMULATED_SUBJECTS


def _power_of_leading(models: int, questions: int, right: Fraction) -> int:
    """Print from which split on the leading group leaves a model out, and how often by chance."""
    if models < 2:
        print("A leading group compares at least two models.")
        return 2
    if questions < DEFAULT_RULES.minimum_questions:
        print(
            f"No leading group is decided on fewer than {DEFAULT_RULES.minimum_questions} "
            "questions: ask more questions."
        )
        return 0
    level = float(DEFAULT_RULES.family_alpha / (models - 1))
    print(
        f"{questions} questions, {models} models, level {level:.5f} for each comparison with "
        "the top model."
    )
    split = 1
    while mcnemar_exact(split, 0) > level:
        split += 1
    print(
        f"The smallest split that puts a model outside the leading group is {split} to 0: "
        f"{split} questions that the top model answered correctly and this model did not, and "
        "none the other way round."
    )
    print(
        f"Equal models, each right with a chance of {100 * float(right):g}% on every question, "
        "independently of each other:"
    )
    print(
        f"  at least one is put outside in {_left_out(models, questions, right):.1%} of "
        f"{_SIMULATED_SUBJECTS:,} simulated subjects."
    )
    return 0


def _power(args: argparse.Namespace) -> int:
    """Print what the warning rule can tell, or with --leading the rule of the leading group."""
    of_warnings = [
        f"--{name}"
        for name in ("questions", "pairs", "threshold")
        if getattr(args, name) is not None
    ]
    if args.leading is not None:
        if of_warnings:
            print(
                f"The option --leading does not go with {' or '.join(of_warnings)}: it takes the "
                "number of models and the number of questions itself, as in --leading 10 200.",
                file=sys.stderr,
            )
            return 2
        right = args.right if args.right is not None else _RIGHT
        return _power_of_leading(*args.leading, right)
    if args.right is not None:
        print(
            "The option --right goes only with --leading, as in --leading 10 200 --right 0.9: the "
            "warning rule does not use it.",
            file=sys.stderr,
        )
        return 2
    questions = args.questions if args.questions is not None else _QUESTIONS
    pairs = args.pairs if args.pairs is not None else _PAIRS
    given = args.threshold if args.threshold is not None else DEFAULT_RULES.warning_threshold
    threshold = Fraction(given).limit_denominator(1000)
    level = DEFAULT_RULES.family_alpha / pairs
    needed = smallest_count_with_tail_below(questions, threshold, level)
    print(
        f"{questions} questions, threshold {float(threshold):.0%}, {pairs} pairs tested, level "
        f"{float(level):.5f} for each pair."
    )
    if needed is None:
        print("No number of wrong answers is enough for a warning: ask more questions.")
        return 0
    print(
        f"A warning needs at least {needed} wrong answers ({needed / questions:.1%} of the "
        "questions)."
    )
    print("True share of wrong answers -> chance of a warning:")
    for share in _TRUE_SHARES:
        chance = float(binomial_upper_tail(needed, questions, share))
        print(f"  {float(share):>4.0%} -> {chance:6.1%}")
    return 0


def _recheck(args: argparse.Namespace) -> int:
    """Judge the replies in logs again; with --report, make their report again too."""
    import json

    from . import recheck

    if not args.logs.exists():
        print(f"There is no {args.logs}.", file=sys.stderr)
        return 2
    if not recheck.can_hold_logs(args.logs):
        print(
            f"{args.logs} is not a log. Give a log, or the folder that holds the logs.",
            file=sys.stderr,
        )
        return 2
    if args.report is not None and not args.logs.is_dir():
        print("A report is made from the folder that holds its logs: give that.", file=sys.stderr)
        return 2
    try:
        published = recheck.read_report(args.report) if args.report is not None else None
    except ValueError as problem:
        print(f"{args.report} cannot be used: {problem}.", file=sys.stderr)
        return 2
    if args.json is not None:
        _try_to_write(args.json)
    print(recheck.FIRST_LINE, flush=True)
    judged = recheck.judge_logs(args.logs, keep_answers=args.box)
    print("\n".join(recheck.judged_lines(judged)), flush=True)
    box = recheck.ask_the_box(judged.answers) if args.box else None
    if args.box:
        print("\n".join(["", *recheck.box_lines(box)]), flush=True)
    remade = None
    if published is not None:
        remade = recheck.make_report(published, args.logs, args.report.parent)
        print("\n".join(["", *recheck.report_lines(remade)]))
    if judged.replies or judged.unread:
        print("\n".join(["", *recheck.last_lines(judged, remade)]), flush=True)
        code = 0 if judged.sound and (remade is None or remade.same) else 1
    else:
        print(f"There is no reply with a verdict in {args.logs}.", file=sys.stderr)
        code = 2
    # Last of all: whatever happens to the file, the lines above have been said.
    if args.json is not None:
        found = recheck.as_data(judged, remade, box)
        args.json.parent.mkdir(parents=True, exist_ok=True)
        _write(args.json, json.dumps(found, ensure_ascii=False, indent=2) + "\n")
    return code


def _fetch(args: argparse.Namespace) -> int:
    """Download the published logs of a guide and its results."""
    from .fetch import FetchError, fetch

    try:
        count = fetch(args.address, args.out, print)
    except FetchError as problem:
        print(problem, file=sys.stderr)
        return 1
    except OSError as problem:
        print(_not_usable(problem), file=sys.stderr)
        return 1
    print(f"{count:,} log{'s' * (count != 1)} in {args.out / 'logs'}, each as the list gives it.")
    return 0


def _tables(args: argparse.Namespace) -> int:
    """Write the tables of a published report into a folder."""
    from .tables import table_files

    try:
        files = table_files(args.report)
    except (OSError, ValueError) as problem:
        why = getattr(problem, "strerror", None) or problem
        print(f"No tables from {args.report}: {why}.", file=sys.stderr)
        return 1
    except (KeyError, TypeError, AttributeError, IndexError) as problem:
        why = "it lacks something that this program writes into a report"
        print(f"No tables from {args.report}: {why} ({problem}).", file=sys.stderr)
        return 1
    args.out.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        _write(args.out / name, content)
    print(f"{len(files)} files, the first of them with all tables: {args.out / next(iter(files))}")
    return 0


def _snapshot(args: argparse.Namespace) -> int:
    """Write the results with their logs and questions into one folder, to be archived.

    The guide is written into a folder of its own near it, by the same code as `report`, and
    what holds its results is moved from there.  When anything is refused, nothing stays.
    """
    from .snapshot import DIGESTS, SnapshotError, freeze, not_as_listed

    out: Path = args.out.resolve()
    if not args.logs.is_dir():
        print(
            f"No snapshot: {args.logs} is not a folder. Give the folder that holds the logs.",
            file=sys.stderr,
        )
        return 1
    if out.exists() and not (out.is_dir() and not any(out.iterdir())):
        print(f"No snapshot: {args.out} is there already and not empty.", file=sys.stderr)
        return 1
    if out.is_relative_to(args.logs.resolve()):
        print(f"No snapshot: {args.out} lies in the folder of the logs.", file=sys.stderr)
        return 1
    try:
        wrong = not_as_listed(args.logs, args.until)
    except ValueError as problem:
        wrong = [f"the list cannot be read: {problem}"]
    if wrong:
        print("No snapshot: the logs are not as the list beside them says.", file=sys.stderr)
        print("".join(f"  {line}\n" for line in wrong), end="", file=sys.stderr)
        return 1
    _try_to_write(out, folder=True)
    # Folders that are missing above the new one are made at the end, when it is complete.
    with tempfile.TemporaryDirectory(prefix=f".{out.name}-", dir=_folder_above(out)) as folder:
        guide, made = Path(folder) / "guide", Path(folder) / "snapshot"
        # With its pages, a guide also writes the files of its editions and names its licence.
        asked = {"out": guide, "publish_logs": True, "pages": True, "today": None}
        with contextlib.redirect_stdout(io.StringIO()):
            code = _report(argparse.Namespace(**(vars(args) | asked)))
        if code:
            return code
        try:
            found = freeze(guide, made)
        except SnapshotError as problem:
            print(f"No snapshot: {problem}.", file=sys.stderr)
            return 1
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.exists():
            out.rmdir()
        made.rename(out)
    print(
        f"{found.logs:,} log{'s' * (found.logs != 1)} and the {found.answers:,} "
        f"answer{'s' * (found.answers != 1)} that the results count: {args.out}. To check its "
        f"files: sha256sum -c {DIGESTS}"
    )
    if found.left_out:
        print(
            f"Not in it: {found.left_out:,} of the logs at hand, from which the results have no "
            "answer (see skipped in its report.json). An edition is taken only when it is named, "
            "for example with --harder."
        )
    return 0


def _seed(text: str) -> str:
    """Accept the text from which a sample is drawn, without the spaces around it."""
    if not text.strip():
        raise argparse.ArgumentTypeError("give a text")
    return text.strip()


def _page_file(text: str) -> Path:
    """Accept the name of a page.  Another name can be the one of the marks that it saved."""
    if not text.endswith(".html"):
        raise argparse.ArgumentTypeError("give a name that ends in .html")
    return Path(text)


def _positive(text: str) -> int:
    """Accept a whole number above zero."""
    if not (text.isascii() and text.isdigit() and int(text)):
        raise argparse.ArgumentTypeError("give a whole number above zero")
    return int(text)


def _audit(args: argparse.Namespace) -> int:
    """Write the sheet of verdicts for a reading by hand."""
    from .audit import AuditError, as_page, draw

    _try_to_write(args.out)
    try:
        sheet = draw(args.logs, args.seed, args.sample)
    except AuditError as problem:
        print(f"No sheet: {problem}.", file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    _write(args.out, as_page(sheet))
    others, group = len(sheet.not_correct), sheet.other_text
    print(
        f"{len(sheet.rows):,} of {sheet.verdicts:,} verdict{'s' * (sheet.verdicts != 1)}: "
        f"{args.out}. The sheet has the {others:,} that {'is' if others == 1 else 'are'} not "
        f'"correct" and {len(sheet.drawn):,} of the {group:,} correct one{"s" * (group != 1)} '
        "whose final answer is not the text of the reference. Open it in a browser."
    )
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
        "--users-link",
        type=_form_address,
        help="the address of the form where a teacher, a researcher or an office says how they "
        "use the guide, such as the issue form of a public repository on GitHub; the pages How "
        "to use it and Cite then ask for such a note and lead to it (implies --pages)",
    )
    command.add_argument(
        "--contact",
        type=_mail_address,
        help="an e-mail address that readers can write to, shown on the pages (implies --pages)",
    )
    command.add_argument(
        "--doi",
        type=_doi,
        help="the DOI under which the program is archived, shown on the page Cite and in every "
        "citation (implies --pages)",
    )
    command.add_argument(
        "--orcid",
        type=_orcid,
        help="with --author: the ORCID iD of that person, shown as a link beside the name on the "
        "pages Cite and About and given in the record of the data for search engines (implies "
        "--pages)",
    )
    command.add_argument(
        "--author-note",
        type=_words,
        metavar="TEXT",
        help="a few sentences of the author about themselves, shown as they are under Who makes "
        "it on the page About (implies --pages)",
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
    build.add_argument(
        "--out", type=Path, required=True, help="the file to write, with one question on a line"
    )
    build.add_argument(
        "--per-template",
        type=int,
        default=DEFAULT_PER_TEMPLATE,
        help=f"how many questions of each type (by default {DEFAULT_PER_TEMPLATE})",
    )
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


def _recheck_commands(commands: Any) -> None:
    """Add the commands that download the published logs and check the results again."""
    again = commands.add_parser(
        "recheck",
        help="judge every reply in a folder of logs again and compare the verdicts with those "
        "in the logs; no model is asked",
    )
    again.add_argument("logs", type=Path, help="a folder of logs, or one log")
    again.add_argument(
        "--report",
        type=Path,
        metavar="REPORT_JSON",
        help="also make this report again from the logs, with the editions, the options and the "
        "names of models that it gives, compare the two, and list the questions that no model "
        "has answered as their reference says",
    )
    again.add_argument(
        "--box",
        action="store_true",
        help="also give every final answer to the answer box of the pages and say how often it "
        "agrees with the checker (needs Node.js)",
    )
    again.add_argument(
        "--json", type=Path, metavar="FILE", help="write everything that was found to this file"
    )
    again.set_defaults(run=_recheck)

    fetched = commands.add_parser(
        "fetch", help="download the published logs of a guide, checked against their list"
    )
    fetched.add_argument(
        "address", type=_site_address, help="the address of the main page of the guide"
    )
    fetched.add_argument(
        "--out",
        type=Path,
        required=True,
        help="the folder for the results; the logs go into its folder logs",
    )
    fetched.set_defaults(run=_fetch)


def _archive_commands(commands: Any, report: argparse.ArgumentParser) -> None:
    """Add the commands that make files of the results for a paper and for an archive.

    `report` is the parser of the command `report`, whose options a snapshot takes too.
    """
    tables = commands.add_parser(
        "tables",
        help="write the tables of a published report.json as Markdown and CSV, for a paper; no "
        "log is read",
    )
    tables.add_argument("report", type=Path, metavar="REPORT_JSON", help="the published report")
    tables.add_argument("--out", type=Path, required=True, help="the folder for the tables")
    tables.set_defaults(run=_tables)

    snapshot = commands.add_parser(
        "snapshot",
        parents=[report],
        add_help=False,
        help="write the results, the logs and the questions into one folder with a list of "
        "digests, to be archived; nothing is sent anywhere",
        description="Write the reports, every answer, the logs and the questions into one new "
        "folder, with a README.txt that says what it is and how it was made, and with the "
        "SHA-256 digest of every other file. The options are those of the command report, which "
        "makes the reports; what only the pages show changes nothing here, and neither does "
        "--today. When a log or the questions of an edition are missing, nothing is written.",
    )
    snapshot.set_defaults(run=_snapshot)


def _audit_command(commands: Any) -> None:
    """Add the command that draws verdicts for a reading by hand."""
    audit = commands.add_parser(
        "audit",
        help='write a sheet for a reading by hand: every verdict that is not "correct", and a '
        "random sample of the correct ones",
        description="Write a page for a browser with every verdict in the logs that is not "
        '"correct", and with a simple random sample of the correct ones whose final answer is '
        "not the text of the reference. Each has the question, the reference, the end of the "
        "reply and room for a mark and a remark, which the page saves to a file. The same logs, "
        "the same seed and the same number to draw give the same sheet.",
    )
    audit.add_argument("logs", type=Path, help="the folder of the published logs")
    audit.add_argument(
        "--seed",
        type=_seed,
        required=True,
        metavar="TEXT",
        help="the text from which the sample is drawn",
    )
    audit.add_argument(
        "--out", type=_page_file, required=True, metavar="FILE", help="the page, a name in .html"
    )
    audit.add_argument(
        "--sample",
        type=_positive,
        default=300,
        metavar="N",
        help="how many correct verdicts are drawn (default: %(default)s)",
    )
    audit.set_defaults(run=_audit)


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


def _power_command(commands: Any) -> None:
    power = commands.add_parser("power", help="show what the two rules can tell")
    power.add_argument(
        "--questions",
        type=int,
        help=f"for the warning rule: how many questions a subject has (by default {_QUESTIONS})",
    )
    power.add_argument(
        "--pairs",
        type=int,
        help=f"for the warning rule: how many pairs are tested (by default {_PAIRS})",
    )
    power.add_argument(
        "--threshold",
        help="for the warning rule: the share of wrong answers that must be exceeded (by default "
        f"{DEFAULT_RULES.warning_threshold})",
    )
    power.add_argument(
        "--leading",
        nargs=2,
        type=int,
        metavar=("MODELS", "QUESTIONS"),
        help="show the leading group instead of the warning rule: the smallest split that "
        "puts a model outside it, and how often it leaves out one of so many equal models",
    )
    power.add_argument(
        "--right",
        type=_chance,
        help="with --leading: the chance that each model answers a question right (by default "
        f"{float(_RIGHT):g})",
    )
    power.set_defaults(run=_power)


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
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    _edition_commands(commands)

    report = commands.add_parser("report", help="build the guide from a folder of logs")
    report.add_argument("logs", type=Path, help="the folder that holds the logs")
    report.add_argument(
        "--out",
        type=Path,
        required=True,
        help="the folder for what is written; a snapshot needs one that is new or empty",
    )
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
        "--until",
        type=_past_day,
        metavar="DAY",
        help="build the results of an earlier day, given as YYYY-MM-DD: use only the logs that "
        "were begun by the end of this day, in UTC. Such a log counts whole, with the answers "
        "given after midnight. The question of the day is then the one of this day, unless "
        "--today is given",
    )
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
    _recheck_commands(commands)
    _archive_commands(commands, report)
    _audit_command(commands)

    check = commands.add_parser("check", help="check one reply against a reference answer")
    check.add_argument("reply", help='for example "ANSWER: 14/6"')
    check.add_argument("--reference", required=True)
    check.add_argument("--kind", choices=KINDS, default="number")
    check.add_argument("--variables", default="")
    check.add_argument("--names", default="")
    check.add_argument("--integrand")
    check.set_defaults(run=_check)

    _power_command(commands)
    _visits_command(commands)
    return parser


def _not_usable(problem: OSError) -> str:
    """Say in one line which file or folder a command cannot use, and why."""
    if problem.filename is None or problem.strerror is None:
        return str(problem)
    return f"{problem.filename} cannot be used: {problem.strerror}. Give another file or folder."


def main(argv: list[str] | None = None) -> int:
    """Run the command line and return its exit code.

    A log that is damaged ends a command with one line that names it.  So does a file that
    cannot be read or written, but for `run`: it asks models on its own, and what it leaves
    behind has to tell everything about such an error.
    """
    args = _parser().parse_args(argv)
    try:
        return int(args.run(args))
    except ValueError as problem:
        from .log_files import LogError  # loads Inspect, which most commands do without

        if not isinstance(problem, LogError):
            raise
        print(problem, file=sys.stderr)
        return 1
    except OSError as problem:
        if args.command == "run" or isinstance(problem, BrokenPipeError):
            raise
        print(_not_usable(problem), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
