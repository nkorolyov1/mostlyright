"""Batches of questions that readers sent in: the file, the computation, the run, the counts.

Every question, sender and address in this module is invented: test data, sent in by nobody.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import pytest
from inspect_ai import eval as run_eval
from inspect_ai.model import ModelOutput, get_model

from mostlyright import runner
from mostlyright.cli import main
from mostlyright.edition import (
    READERS_GENERATOR,
    load_edition,
    load_harder_edition,
    made_from_question_file,
    packaged_editions,
    read_edition,
)
from mostlyright.pacing import DAY_USED, PLAN_USED, Allowance, Stopper
from mostlyright.question_file import Problem, QuestionFileError, parse_question_file
from mostlyright.readers import Batch, computed, load_batch, load_batches, recheck_batch
from mostlyright.registry import Registry, RegistryError, parse_registry
from mostlyright.report import collect, read_parts, to_json, to_markdown
from mostlyright.runner import FINISHED, IN_PROGRESS, NOT_STARTED, run_once
from mostlyright.tasks import mostlyright

ENTRY = "https://github.com/example/guide/issues/"

#: Two batches of invented questions, with every kind of answer.
FIRST = r"""
name = "readers-0001"
added = 2027-01-15

[[question]]
number = 1
entry = "https://github.com/example/guide/issues/11"
sent_by = "teacher"
name = "T. <Example>"
subject = "integral_calc"
prompt = "Find the exact value of $\\int_0^1 \\frac{1}{1+x^2} \\, dx$."
kind = "number"
answer = "pi/4"
computation = "integrate(1/(1 + x**2), (x, 0, 1))"

[[question]]
number = 2
entry = "https://github.com/example/guide/issues/12"
sent_by = "student"
subject = "algebra"
prompt = "Find all eigenvalues of $\\begin{pmatrix} 2 & 1 \\\\ 1 & 2 \\end{pmatrix}$."
kind = "set"
answer = ["1", "3"]
computation = "Matrix([[2, 1], [1, 2]]).eigenvals()"

[[question]]
number = 3
entry = "https://github.com/example/guide/issues/13"
sent_by = "reader"
subject = "algebra"
prompt = "Solve $x + y = 5$, $x - y = 2$. Give the values of $x$, $y$ in this order."
kind = "tuple"
names = ["x", "y"]
answer = ["7/2", "3/2"]
computation = "solve([x + y - 5, x - y - 2], [x, y])"

[[question]]
number = 4
entry = "https://github.com/example/guide/issues/14"
sent_by = "teacher"
subject = "differential_calc"
prompt = "Find the derivative of $f(x) = x^2 \\sin x$ with respect to $x$."
kind = "expression"
variables = ["x"]
answer = "2x sin(x) + x^2 cos(x)"
computation = "diff(x**2*sin(x), x)"

[[question]]
number = 5
entry = "https://github.com/example/guide/issues/15"
sent_by = "student"
subject = "integral_calc"
prompt = "Find the indefinite integral $\\int x e^x \\, dx$."
kind = "antiderivative"
variables = ["x"]
integrand = "x e^x"
answer = "x e^x - e^x"
"""
SECOND = r"""
name = "readers-0002"
added = 2027-02-03
subject = "sequences_series"

[[question]]
number = 6
entry = "https://github.com/example/guide/issues/21"
sent_by = "teacher"
prompt = "Find the sum of the series $\\sum_{n=1}^{\\infty} \\frac{n}{3^n}$."
kind = "number"
answer = "3/4"
computation = "summation(n/3**n, (n, 1, oo))"

[[question]]
number = 7
entry = "https://github.com/example/guide/issues/22"
sent_by = "reader"
prompt = "Find the limit of $\\left(1 + \\frac{2}{n}\\right)^n$ as $n \\to \\infty$."
kind = "number"
answer = "e^2"
computation = "limit((1 + 2/n)**n, n, oo)"
"""


def write_batch(folder: Path, text: str) -> Path:
    """Take a batch in with the command of the program; return the path of its edition."""
    name = re.findall(r'^name = "(readers-[0-9]{4})"$', text, re.MULTILINE)[0]
    folder.mkdir(parents=True, exist_ok=True)
    source, edition = folder / f"{name}.toml", folder / f"{name}.jsonl"
    source.write_text(text, encoding="utf-8")
    assert main(["import-edition", str(source), "--out", str(edition)]) == 0
    return edition


def ask(logs: Path, source: str, model: str, replies: Mapping[int, str], **settings: Any) -> None:
    """Let a simulated model answer a batch: rightly, but for the numbers in `replies`."""
    batch = load_batch(source)
    answers = {
        question.prompt: replies.get(sent.number, question.answer)
        for question, sent in zip(batch.edition.questions, batch.sent, strict=True)
    }

    def reply(input: list[Any], tools: Any, tool_choice: Any, config: Any) -> ModelOutput:
        [answer] = [found for prompt, found in answers.items() if prompt in input[-1].text]
        return ModelOutput.from_content("mockllm", f"ANSWER: {answer}")

    [log] = run_eval(
        mostlyright(edition=batch.source),
        model=get_model(model, custom_outputs=reply, memoize=False),
        log_dir=str(logs),
        display="none",
        **settings,
    )
    assert log.status == "success"


@pytest.fixture(scope="module")
def batches(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    folder = tmp_path_factory.mktemp("batches")
    return write_batch(folder, FIRST), write_batch(folder, SECOND)


@pytest.fixture(scope="module")
def guide(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The logs of one simulated model that has answered the questions of the demo edition."""
    folder = tmp_path_factory.mktemp("guide")
    arguments = ["simulate", "--out", str(folder), "--edition", "demo", "--profiles", "careless"]
    assert main(arguments) == 0
    return folder / "logs"


# --------------------------------------------------------------------------
# The file and its edition
# --------------------------------------------------------------------------


def test_a_batch_is_an_edition_of_its_own(batches: tuple[Path, Path]) -> None:
    batch = load_batch(str(batches[0]))
    assert batch == load_batch(str(batches[0].with_suffix(".toml")))
    assert batch.edition == read_edition(batches[0])
    assert batch.edition.generator_version == READERS_GENERATOR
    assert made_from_question_file(READERS_GENERATOR)
    assert batch.added == "2027-01-15"
    assert [sent.number for sent in batch.sent] == [1, 2, 3, 4, 5]
    assert [sent.sent_by for sent in batch.sent][:3] == ["teacher", "student", "reader"]
    assert [sent.name for sent in batch.sent] == ["T. <Example>", "", "", "", ""]
    assert batch.sent[0].entry == f"{ENTRY}11"
    # The edition holds the questions alone: nothing in it names a sender.
    text = batches[0].read_text(encoding="utf-8")
    assert "Example" not in text and "github.com" not in text
    integral = batch.edition.questions[0]
    assert integral.verified.endswith("to 25 digits: integrate(1/(1 + x**2), (x, 0, 1))")
    assert batch.edition.questions[4].verified.startswith("answer from its sender; its derivative")


def test_a_name_can_change_and_a_question_cannot(tmp_path: Path) -> None:
    path = write_batch(tmp_path, FIRST)
    source, before = path.with_suffix(".toml"), load_batch(str(path))
    source.write_text(FIRST.replace('name = "T. <Example>"\n', ""), encoding="utf-8")
    after = load_batch(str(path))
    assert after.edition == before.edition and not after.sent[0].name
    assert recheck_batch(str(path)) == []
    for old, new in (
        ("Find all eigenvalues", "Find the eigenvalues"),
        ("x**2*sin(x), x)", "sin(x)*x**2, x)"),
        ('subject = "differential_calc"', 'subject = "algebra"'),
    ):
        source.write_text(FIRST.replace(old, new), encoding="utf-8")
        with pytest.raises(ValueError, match="do not hold the same questions"):
            load_batch(str(path))
        assert recheck_batch(str(path)) != []
    # A changed answer is found by the command that makes the edition again.
    source.write_text(FIRST.replace('answer = "x e^x - e^x"', 'answer = "x e^x - e^x + 1"'))
    assert main(["verify-edition", str(path)]) == 1
    source.write_text(FIRST, encoding="utf-8")
    assert main(["verify-edition", str(path)]) == 0


def test_every_packaged_batch_is_what_its_file_gives() -> None:
    # None is packaged yet: the test holds for each one that comes.
    names = [name for name in packaged_editions() if name.startswith("readers-")]
    assert [recheck_batch(name) for name in names] == [[] for _ in names]
    load_batches(names)


@pytest.mark.parametrize(
    ("old", "new", "said"),
    [
        ("number = 2\n", "", "question 2: number must be"),
        ("number = 2\n", "number = 1\n", "question 2 (number 1): another question"),
        ("issues/12", "pull/12", "question 2 (number 2): entry must be"),
        ("https://github.com/example/guide/issues/12", "javascript:1", "entry must be"),
        ('sent_by = "student"\nsubject = "alg', 'sent_by = "nobody"\nsubject = "alg', "sent_by"),
        ('name = "T. <Example>"', 'name = " "', "question 1 (number 1): name must be"),
        ("added = 2027-01-15", "", "added must be the day"),
        ("added = 2027-01-15", 'added = "soon"', "added must be the day"),
        ('computation = "diff(x**2*sin(x), x)"', "", "question 4 (number 4): it has no comp"),
        ('integrand = "x e^x"', 'integrand = "x e^x"\ncomputation = "x"', "leave out computation"),
        ('integrand = "x e^x"', 'integrand = "x"', "the derivative of the answer"),
    ],
)
def test_a_file_with_a_problem_is_refused(old: str, new: str, said: str) -> None:
    assert FIRST.count(old) >= 1
    with pytest.raises(QuestionFileError) as refused:
        parse_question_file(FIRST.replace(old, new, 1))
    assert any(said in problem for problem in refused.value.problems), refused.value.problems


def test_the_keys_of_a_batch_belong_to_a_batch(tmp_path: Path) -> None:
    text = FIRST.replace('name = "readers-0001"', 'name = "my-questions"')
    with pytest.raises(QuestionFileError, match="unknown keys added"):
        parse_question_file(text)
    with pytest.raises(QuestionFileError, match="unknown keys computation, entry"):
        parse_question_file(text.replace("added = 2027-01-15", ""))
    # Every problem is named at once, and nothing is written.
    source, out = tmp_path / "bad.toml", tmp_path / "bad.jsonl"
    source.write_text(FIRST.replace("number = 1\n", "").replace('"7/2"', '"9/2"'))
    assert main(["import-edition", str(source), "--out", str(out)]) == 1
    assert not out.exists()


def test_a_packaged_batch_is_not_made_again(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("mostlyright.readers.packaged_editions", lambda: ["readers-0001"])
    with pytest.raises(QuestionFileError, match="does not change"):
        parse_question_file(FIRST)


def test_a_number_names_one_question(tmp_path: Path, batches: tuple[Path, Path]) -> None:
    other = write_batch(tmp_path, SECOND.replace("number = 7", "number = 2"))
    with pytest.raises(ValueError, match="question number 2 is in the batch readers-0001 and in"):
        load_batches([str(batches[0]), str(other)])
    assert len(load_batches([str(path) for path in batches])) == 2
    with pytest.raises(ValueError, match="not a batch"):
        load_batch("demo")
    with pytest.raises(FileNotFoundError):
        load_batch("readers-9999")
    with pytest.raises(ValueError, match="batch of readers' questions"):
        load_harder_edition(str(batches[0]))


# --------------------------------------------------------------------------
# The second computation
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("old", "new", "said"),
    [
        # number, set, tuple and expression, each with a result that is not the answer
        ("(x, 0, 1))", "(x, 0, 2))", "the computation gives atan(2), the sender's answer is pi/4"),
        ("[1, 2]]).eig", "[1, 3]]).eig", "the sender's answer is 1, 3"),
        ("x - y - 2]", "y - x - 2]", "gives 3/2, 7/2, the sender's answer is (7/2, 3/2)"),
        ("diff(x**2*sin(x), x)", "diff(x**2*cos(x), x)", "the sender's answer is 2*x*sin(x)"),
        # a set with a value too many or too few
        ("Matrix([[2, 1], [1, 2]]).eigenvals()", "[1, 2, 3]", "gives 1, 2, 3"),
        ("Matrix([[2, 1], [1, 2]]).eigenvals()", "[1 + 0*2, 1]", "gives 1, 1"),
        # only the answer again
        ("integrate(1/(1 + x**2), (x, 0, 1))", "pi/4", "only writes the answer down again"),
        ("Matrix([[2, 1], [1, 2]]).eigenvals()", "[3, 1]", "only writes the answer down again"),
        ("solve([x + y - 5, x - y - 2], [x, y])", "(Rational(7, 2), 3/2)", "only writes"),
        # no value, and no end
        ("integrate(1/(1 + x**2), (x, 0, 1))", "integrate(x**x, (x, 0, 1))", "could not finish"),
        ("integrate(1/(1 + x**2), (x, 0, 1))", "integrate(1/x, (x, 0, 1))", "has no value"),
        ("integrate(1/(1 + x**2), (x, 0, 1))", "x + 1", "gives a formula, not a number"),
        ("Matrix([[2, 1], [1, 2]]).eigenvals()", "solveset(sin(x), x)", "no finite list"),
        ("diff(x**2*sin(x), x)", "diff(y**2*sin(y), y)", "which variables does not list"),
    ],
)
def test_a_computation_that_does_not_give_the_answer_is_refused(
    old: str, new: str, said: str
) -> None:
    assert FIRST.count(old) == 1
    with pytest.raises(QuestionFileError) as refused:
        parse_question_file(FIRST.replace(old, new))
    [problem] = refused.value.problems
    assert said in problem and re.match(r"question ([1-5]) \(number \1\): ", problem), problem


def test_a_close_value_is_not_the_answer() -> None:
    # The two numbers agree in their first twenty digits.
    near = "integrate(1/(1 + x**2), (x, 0, 1)) + 1/10**20"
    with pytest.raises(QuestionFileError, match="the sender's answer is pi/4"):
        parse_question_file(FIRST.replace("integrate(1/(1 + x**2), (x, 0, 1))", near))


def test_a_computation_is_exact() -> None:
    assert str(computed("1/2 + 1/3")) == "5/6"
    assert str(computed("-2**2")) == "-4"
    assert str(computed("Matrix([[1, 2], [3, 4]]).det()")) == "-2"
    assert str(computed("solve(x**2 - 5, x)[1]")) == "sqrt(5)"
    assert str(computed("idiff(x**3 + y**3 - 6*x*y, y, x).subs([(x, 3), (y, 3)])")) == "-1"


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("[x]*10**9", "between two values"),
        ("10**9*(1, 2)", "between two values"),
        ("[1] + [2]", "between two values"),
        ("-(1, 2)", "between two values"),
        ("Matrix([[1]]).eigenvals()*2", "between two values"),
        ("((10**1000)**1000)**1000", "a power of over 10,000 digits"),
        ("(1/10**100)**1000", "a power of over 10,000 digits"),
        ("(10**100)**(-1000)", "a power of over 10,000 digits"),
        ("(10**1000*sqrt(2))**1000", "a power of over 10,000 digits"),
        ("(10**1000*x)**1000", "a power of over 10,000 digits"),
        ("2**1001", "an exponent beyond 1000"),
        ("factorial(10**9)", "factorial a number beyond 10,000"),
        ("binomial(10**9, 5*10**8)", "binomial a number beyond 10,000"),
        ("binomial(n, 10001)", "binomial a number beyond 10,000"),
    ],
)
def test_a_computation_that_would_fill_the_memory_is_refused(text: str, said: str) -> None:
    with pytest.raises(Problem, match=re.escape(said)):
        computed(text)


def test_the_limits_leave_room() -> None:
    assert str(computed("x**1000 + (x + 1)**1000")) == "x**1000 + (x + 1)**1000"
    assert computed("10**1000") == 10**1000
    assert str(computed("limit(factorial(n)/n**n, n, oo)")) == "0"
    assert str(computed("binomial(n, k)")) == "binomial(n, k)"
    assert str(computed("binomial(10, 3) + factorial(5)")) == "240"
    assert str(computed("-Matrix([[1, 2]])*2")) == "Matrix([[-2, -4]])"


@pytest.mark.parametrize(
    "text",
    [
        "__import__('os').system('true')",
        "().__class__",
        "sqrt.__globals__",
        "Matrix([[1]]).applyfunc(sqrt)",
        "open(1)",
        "lambda: 1",
        "[x for x in (1, 2)]",
        "integrate(x, (x, 0, 1), meijerg=1)",
        "'pi'",
        "True",
        "0.5",
        "e**2",
        "10**10**10",
        "x if x else y",
        "1 +",
        "1; 2",
        "1" * 501,
        "sqrt(1, 2, 3, 4)",
    ],
)
def test_a_computation_holds_only_what_it_needs(text: str) -> None:
    with pytest.raises(Problem):
        computed(text)


# --------------------------------------------------------------------------
# The file of models
# --------------------------------------------------------------------------


def _registry(batches: tuple[Path, ...], *, extra: str = "", model: str = "") -> Registry:
    names = json.dumps([str(path) for path in batches])
    return parse_registry(
        f'edition = "demo"\nreaders = {names}\n{extra}\n'
        f'[[model]]\nid = "mockllm/open"\nname = "Open"\ncost = "free"\n{model}'
    )


def test_the_file_of_models_names_the_batches() -> None:
    assert parse_registry('edition = "demo"').readers == ()
    assert parse_registry('readers = ["readers-0001"]').readers == ("readers-0001",)
    for text, said in (
        ('readers = "readers-0001"', "must be a list"),
        ("readers = [1]", "must be a list"),
        ('readers = ["readers-0001", "readers-0001"]', "twice"),
        ('edition = "demo"\nreaders = ["demo"]', "other editions"),
        ('edition = "readers-0001"', "named in readers"),
        ('harder_edition = "readers-0001"', "named in readers"),
    ):
        with pytest.raises(RegistryError, match=said):
            parse_registry(text)


# --------------------------------------------------------------------------
# A session
# --------------------------------------------------------------------------


def test_a_session_asks_the_batches_first_and_the_guide_as_well(
    tmp_path: Path, batches: tuple[Path, Path]
) -> None:
    logs, state = tmp_path / "logs", tmp_path / "state"
    [status] = run_once(_registry(batches), logs, state)
    assert (status.state, status.asked, status.note) == (FINISHED, 120, "")
    assert [(name, test.state, test.asked) for name, test in status.tests.items()] == [
        ("readers-0001", FINISHED, 5),
        ("readers-0002", FINISHED, 2),
    ]
    order = [part.condition.edition for part in read_parts(logs)[0]]
    assert order == ["readers-0001", "readers-0002", "demo"]
    # Nothing is asked twice, and a new batch is asked although the guide is finished.
    [again] = run_once(_registry(batches), logs, state)
    assert again.asked == 0 and [test.asked for test in again.tests.values()] == [0, 0]
    assert len(list(logs.iterdir())) == 3


def test_without_a_batch_a_session_is_one_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []
    whole = runner.run_eval
    monkeypatch.setattr(runner, "run_eval", lambda *a, **k: calls.append(1) or whole(*a, **k))
    [status] = run_once(_registry(()), tmp_path / "logs", tmp_path / "state")
    assert calls == [1] and status.tests == {}


def test_a_dry_run_takes_the_batches_off_the_limit_of_the_day(
    tmp_path: Path, batches: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    limit = "[limits.small]\nper_day = 50\nper_minute = 60000\n"
    registry = _registry(batches, extra=limit, model='limit = "small"\n')
    [status] = run_once(registry, tmp_path / "logs", tmp_path / "state", dry_run=True)
    assert status.note == (
        "readers-0001: would ask up to 5 of 5 open questions; "
        "readers-0002: would ask up to 2 of 2 open questions; "
        "would ask up to 38 of 120 open questions"
    )
    assert not (tmp_path / "logs").exists()
    # The session itself does what the dry run said, and the status line shows it.
    [status] = run_once(registry, tmp_path / "logs", tmp_path / "state")
    assert (status.state, status.asked, status.note) == (IN_PROGRESS, 38, DAY_USED)
    models = tmp_path / "models.toml"
    models.write_text(
        f"edition = 'demo'\nreaders = {json.dumps([str(path) for path in batches])}\n"
        "[[model]]\nid = 'mockllm/open'\ncost = 'free'\n"
    )
    arguments = ["run", "--models", str(models), "--logs", str(tmp_path / "logs")]
    capsys.readouterr()
    assert main([*arguments, "--state", str(tmp_path / "other"), "--dry-run"]) == 0
    assert capsys.readouterr().out.startswith(
        "mockllm/open: in progress, 38 of 120; readers-0001 finished, 5 of 5; "
        "readers-0002 finished, 2 of 2; would ask"
    )


def _failing(prompt: str) -> Callable[..., ModelOutput]:
    def reply(input: list[Any], tools: Any, tool_choice: Any, config: Any) -> ModelOutput:
        if prompt in input[-1].text:
            raise RuntimeError("no answer to this one")
        return ModelOutput.from_content("mockllm", "ANSWER: UNKNOWN")

    return reply


def test_a_question_without_an_answer_does_not_hold_the_guide_back(
    tmp_path: Path, batches: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runner, "_declines", _failing("\\frac{n}{3^n}"))
    batch = (batches[1],)
    [status] = run_once(_registry(batch), tmp_path / "logs", tmp_path / "state")
    assert status.state == FINISHED and status.asked == 120
    found = status.tests["readers-0002"]
    assert (found.state, found.answered, found.asked) == (IN_PROGRESS, 1, 2)
    assert status.note.startswith("readers-0002: ")
    [again] = run_once(_registry(batch), tmp_path / "logs", tmp_path / "state")
    assert again.tests["readers-0002"].asked == 1


@pytest.mark.parametrize("how", ["no log", "cancelled"])
def test_an_interrupted_pass_ends_the_session(
    tmp_path: Path, batches: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, how: str
) -> None:
    whole = runner.run_eval

    def interrupted(*args: Any, **kwargs: Any) -> list[Any]:
        logs = whole(*args, **kwargs)
        for log in logs:
            log.status = "cancelled"
        return logs if how == "cancelled" else []

    monkeypatch.setattr(runner, "run_eval", interrupted)
    logs = tmp_path / "logs"
    [status] = run_once(_registry(batches), logs, tmp_path / "state")
    assert len(list(logs.iterdir())) == 1
    assert (status.state, status.asked) == (NOT_STARTED, 0)
    assert status.note.endswith("not asked: the session was interrupted")
    assert [test.answered for test in status.tests.values()] == [5, 0]


def test_a_model_that_is_switched_off_is_not_listed(
    tmp_path: Path, batches: tuple[Path, Path]
) -> None:
    registry = _registry(batches, model="enabled = false\n")
    [status] = run_once(registry, tmp_path / "logs", tmp_path / "state")
    assert not status.listed and status.note == "switched off in the file of models"


def test_the_share_of_a_subscription_goes_on_through_the_passes(tmp_path: Path) -> None:
    registry = parse_registry('edition = "demo"\n[[model]]\nid = "mockllm/open"\ncost = "free"\n')
    session = runner._Session(registry, tmp_path, tmp_path, {}, False, "none", {})
    [entry] = registry.models
    [guide] = runner._question_sets(registry, load_edition("demo"))
    for used, goes_on in ((0.4, True), (0.6, False)):
        allowance = Allowance(0.5)
        status = runner.Status(entry.id, entry.name, NOT_STARTED, 0, 120)
        plan = runner._Plan(entry, set(), None, None, status, guide, allowance)
        plan.stopper = Stopper(set(), allowance=allowance)
        session.used[entry.id] = used
        runner._go_on([plan], session)
        assert allowance.used == used and (plan.stopper is not None) == goes_on
        assert status.note == ("" if goes_on else f"{PLAN_USED}: 60% is used")


# --------------------------------------------------------------------------
# The report
# --------------------------------------------------------------------------


def _copied(guide: Path, target: Path) -> Path:
    target.mkdir()
    for log in guide.iterdir():
        (target / log.name).write_bytes(log.read_bytes())
    return target


def test_the_counts_are_added_up_over_the_batches(
    tmp_path: Path, guide: Path, batches: tuple[Path, Path]
) -> None:
    logs = _copied(guide, tmp_path / "logs")
    first, second = map(str, batches)
    ask(logs, first, "mockllm/one", {1: "pi/3", 2: "UNKNOWN"})
    ask(logs, second, "mockllm/one", {})
    ask(logs, first, "mockllm/two", {3: "no idea at all"})
    loaded = load_batches([second, first])
    before, after = collect(logs, edition="demo"), collect(logs, edition="demo", readers=loaded)
    assert before.readers is None and "readers" not in json.loads(to_json(before))
    found = after.readers
    assert found is not None
    rows = [
        (run.model, run.correct, run.incorrect, run.declined, run.invalid, run.answered)
        for run in found.runs
    ]
    assert rows == [("mockllm/two", 4, 0, 0, 1, 5), ("mockllm/one", 5, 1, 1, 0, 7)]
    # The questions stand in the order of their numbers, the answers in that of the runs.
    assert [question.number for question in found.questions] == [1, 2, 3, 4, 5, 6, 7]
    integral = found.questions[0]
    assert [(answer.model, answer.outcome, answer.given) for answer in integral.answers] == [
        ("mockllm/two", "correct", "pi/4"),
        ("mockllm/one", "incorrect", "pi/3"),
    ]
    assert [answer.model for answer in found.questions[5].answers] == ["mockllm/one"]
    # The tables of the guide stay as they are, and every log is used or said to be unused.
    assert after.models == before.models and after.warnings == before.warnings
    assert (len(before.skipped), after.skipped) == (3, [])
    assert [len(batch["log_files"]) for batch in found.batches] == [1, 2]
    written = json.loads(to_json(after))["readers"]
    assert written["questions"][0]["question"]["answer"] == "pi/4"
    text = to_markdown(after)
    assert (
        "## Readers’ questions\n\nQuestions that readers sent in, each with its right answer, which the guide computed again: 7. They give"
        in text
    )
    assert "| mockllm/one | 5 | 1 | 1 | 7 |" in text
    assert "## Readers’ questions" not in to_markdown(before)


def test_a_large_batch_gets_no_verdict(tmp_path: Path, guide: Path) -> None:
    question = SECOND[SECOND.index("[[question]]\nnumber = 7") :]
    many = SECOND[: SECOND.index("[[question]]")] + "".join(
        question
        .replace("number = 7", f"number = {number}")
        .replace("\\frac{2}{n}", f"\\frac{{{number}}}{{n}}")
        .replace('"e^2"', f'"e^{number}"')
        .replace("2/n", f"{number}/n")
        for number in range(2, 122)
    )
    path = write_batch(tmp_path / "batch", many)
    logs = _copied(guide, tmp_path / "logs")
    ask(logs, str(path), "mockllm/wrong", dict.fromkeys(range(2, 122), "0"))
    report = collect(logs, edition="demo", readers=[load_batch(str(path))])
    assert report.readers is not None and report.readers.runs[0].incorrect == 120
    assert report.warnings == collect(logs, edition="demo").warnings
    assert "mockllm/wrong" not in json.dumps(report.warnings) + json.dumps(report.leading_groups)


def test_a_simulated_model_is_left_out_beside_a_real_one(
    tmp_path: Path, guide: Path, batches: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    logs = _copied(guide, tmp_path / "logs")
    ask(logs, str(batches[1]), "mockllm/one", {})
    ask(logs, str(batches[1]), "mockllm/two", {})
    loaded: list[Batch] = [load_batch(str(batches[1]))]
    # The second model takes the place of a real one.
    parts = read_parts(logs)
    for part in parts[0]:
        if part.model == "mockllm/two":
            part.model = "real/two"
    report = collect(logs, edition="demo", readers=loaded, parts=parts)
    assert report.readers is not None
    assert [run.model for run in report.readers.runs] == ["real/two"]
    assert report.simulated == "some"
    assert [skipped["why"] for skipped in report.skipped] == ["a simulated model among real ones"]
    assert "real/two" in report.efforts
