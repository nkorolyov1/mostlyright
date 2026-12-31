"""A run made in several parts: its logs are joined, and every question counts once."""

from __future__ import annotations

import re
from html import escape
from pathlib import Path

import pytest
from inspect_ai import eval as run_eval
from inspect_ai.model import GenerateConfig, ModelOutput, get_model

from mostlyright import mostlyright
from mostlyright.edition import load_edition
from mostlyright.page import PLAN_IDENTIFIER, PLAN_NOTE, render_page, render_waiting_page
from mostlyright.report import ReportError, collect, rules_record, to_json, to_markdown
from mostlyright.simulate import PROFILES, Profile, responder

SUBJECTS = "algebra,integral_calc"
WEAK = PROFILES["weak-integrals"]


def _ids(edition: str, subjects: str | None) -> list[str]:
    return [str(sample.id) for sample in mostlyright(edition=edition, subjects=subjects).dataset]


def _run(
    profile: Profile,
    log_dir: Path,
    *,
    edition: str = "pilot",
    subjects: str | None = SUBJECTS,
    ids: list[str] | None = None,
    config: GenerateConfig | None = None,
) -> str:
    model = get_model(
        profile.model,
        config=config or GenerateConfig(),
        custom_outputs=responder(profile, load_edition(edition)),
        memoize=False,
    )
    log = run_eval(
        mostlyright(edition=edition, subjects=subjects),
        model=model,
        log_dir=str(log_dir),
        display="none",
        sample_id=ids,
    )[0]
    assert log.status == "success"
    return Path(str(log.location)).name


@pytest.fixture(scope="module")
def whole(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One model on two subjects of the pilot edition, in one log."""
    folder = tmp_path_factory.mktemp("whole")
    _run(WEAK, folder)
    return folder


@pytest.fixture(scope="module")
def in_parts(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, list[str]]:
    """The same model on the same questions, in three logs."""
    folder = tmp_path_factory.mktemp("parts")
    ids = _ids("pilot", SUBJECTS)
    names = [_run(WEAK, folder, ids=chunk) for chunk in (ids[:130], ids[130:310], ids[310:])]
    return folder, names


def test_a_run_in_parts_gives_the_results_of_the_run_in_one_piece(
    whole: Path, in_parts: tuple[Path, list[str]]
) -> None:
    folder, names = in_parts
    one, joined = collect(whole).models[0], collect(folder).models[0]
    assert joined.log_files == names
    assert joined.overall == one.overall
    assert joined.subjects == one.subjects
    assert joined.reasons == one.reasons
    assert joined.tokens == one.tokens
    assert joined.unscored == 0
    assert joined.created <= joined.last_created
    warned = {name: result.warning.warned for name, result in joined.subjects.items()}
    assert warned == {"algebra": False, "integral_calc": True}


def test_the_page_lists_every_log_of_a_run(in_parts: tuple[Path, list[str]]) -> None:
    folder, names = in_parts
    report = collect(folder)
    page = render_page(report)
    assert "<summary>3 log files</summary>" in page
    assert all(name in page for name in names)
    # Without an address for the logs, the page links only to parts of itself.
    assert all(link.startswith("#") for link in re.findall(r'<a href="([^"]*)"', page))
    linked = render_page(report, log_links="logs/")
    assert all(f'<a href="logs/{name}">' in linked for name in names)
    assert all(f"`{name}`" in to_markdown(report) for name in names)


def test_an_unfinished_run_gives_no_decision(
    in_parts: tuple[Path, list[str]], tmp_path: Path
) -> None:
    folder, names = in_parts
    for name in names[:2]:
        (tmp_path / name).write_bytes((folder / name).read_bytes())
    model = collect(tmp_path).models[0]
    assert model.log_files == names[:2]
    assert model.overall.scored == 310
    assert model.subjects["algebra"].complete
    assert not model.subjects["integral_calc"].complete
    assert model.subjects["integral_calc"].warning is None


def test_other_settings_make_another_run(in_parts: tuple[Path, list[str]], tmp_path: Path) -> None:
    """Logs of a model with other settings are not joined; the latest run is the one used."""
    folder, names = in_parts
    for name in names:
        (tmp_path / name).write_bytes((folder / name).read_bytes())
    later = _run(
        WEAK, tmp_path, ids=_ids("pilot", SUBJECTS)[:40], config=GenerateConfig(max_tokens=900)
    )
    report = collect(tmp_path)
    model = report.models[0]
    assert model.log_files == [later]
    assert model.settings == {"max_tokens": 900}
    assert model.overall.scored == 40
    assert {item["log"]: item["why"] for item in report.skipped} == dict.fromkeys(
        names, "an earlier run of the model with other settings"
    )
    assert "max_tokens = 900" in render_page(report)


def test_how_requests_are_sent_does_not_split_a_run(tmp_path: Path) -> None:
    ids = _ids("demo", "algebra")
    first = _run(WEAK, tmp_path, edition="demo", subjects="algebra", ids=ids[:8])
    second = _run(
        WEAK,
        tmp_path,
        edition="demo",
        subjects="algebra",
        ids=ids[8:],
        config=GenerateConfig(max_connections=3, max_retries=2, attempt_timeout=60),
    )
    model = collect(tmp_path).models[0]
    assert model.log_files == [first, second]
    assert model.settings == {}
    assert model.overall.scored == len(ids)


def test_a_failed_question_stays_open_until_a_later_log_answers_it(tmp_path: Path) -> None:
    edition = load_edition("demo")
    ids = _ids("demo", "algebra")
    answer = responder(WEAK, edition)
    broken = {ids[2], ids[5]}
    by_prompt = {
        str(sample.input): str(sample.id)
        for sample in mostlyright(edition="demo", subjects="algebra").dataset
    }

    def failing(input: list, tools: list, tool_choice: object, config: object) -> ModelOutput:
        if by_prompt[input[-1].text] in broken:
            raise RuntimeError("the provider failed")
        return answer(input, tools, tool_choice, config)

    model = get_model(WEAK.model, custom_outputs=failing, memoize=False)
    log = run_eval(
        mostlyright(edition="demo", subjects="algebra"),
        model=model,
        log_dir=str(tmp_path),
        display="none",
        fail_on_error=False,
    )[0]
    assert log.status == "success"
    first = collect(tmp_path).models[0]
    assert (first.overall.scored, first.unscored) == (len(ids) - 2, 2)
    assert not first.subjects["algebra"].complete
    _run(WEAK, tmp_path, edition="demo", subjects="algebra", ids=sorted(broken))
    second = collect(tmp_path).models[0]
    assert (second.overall.scored, second.unscored) == (len(ids), 0)
    assert len(second.log_files) == 2


def test_a_log_that_cannot_be_read_is_set_aside(
    in_parts: tuple[Path, list[str]], tmp_path: Path
) -> None:
    folder, names = in_parts
    (tmp_path / names[0]).write_bytes((folder / names[0]).read_bytes())
    damaged = "2026-12-19T10-00-00-00-00_mostlyright_damaged.eval"
    (tmp_path / damaged).write_bytes((folder / names[1]).read_bytes()[:5000])
    report = collect(tmp_path)
    assert report.models[0].log_files == [names[0]]
    assert [item["log"] for item in report.skipped] == [damaged]
    assert "could not be read" in report.skipped[0]["why"]


def test_only_unreadable_logs_is_an_error(tmp_path: Path) -> None:
    (tmp_path / "2026-12-19T10-00-00-00-00_mostlyright_damaged.eval").write_bytes(b"not a log")
    with pytest.raises(ReportError, match="no log of the task"):
        collect(tmp_path)


def test_labels_name_the_models(whole: Path) -> None:
    labels = {
        WEAK.model: {
            "name": "Model <One>",
            "where": "The free plan of an assistant.",
            "cost": "free",
        },
        "provider/absent": {"name": "Absent", "where": "", "cost": "paid"},
    }
    report = collect(whole, labels=labels)
    assert report.labels == {WEAK.model: labels[WEAK.model]}
    page = render_page(report)
    assert '<h2 id="models">Models in this guide</h2>' in page
    assert "Model &lt;One&gt;" in page
    assert "<img" not in page
    assert f"<code>{WEAK.model}</code>" in page
    assert "The free plan of an assistant." in page
    assert "Free of charge" in page
    assert "<strong>Model &lt;One&gt;</strong> in Integral calculus" in page
    assert f"Model <One> (`{WEAK.model}`)" in to_markdown(report)
    assert '"name": "Model <One>"' in to_json(report)
    assert "Models in this guide" not in render_page(collect(whole))


def test_progress_is_shown_for_unfinished_runs_only(whole: Path) -> None:
    progress = [
        {
            "model": "a/b",
            "name": "Slow <model>",
            "state": "in progress",
            "answered": 250,
            "total": 1200,
        },
        {
            "model": "c/d",
            "name": "Done model",
            "state": "finished",
            "answered": 1200,
            "total": 1200,
        },
    ]
    page = render_page(collect(whole), progress=progress)
    assert "<h2>Runs in progress</h2>" in page
    assert "Slow &lt;model&gt;" in page
    assert "250 of 1,200" in page
    assert "Done model" not in page
    assert "Runs in progress" not in render_page(collect(whole), progress=progress[1:])


def test_the_page_before_any_result() -> None:
    progress = [
        {"model": "a/b", "name": "Model A", "state": "not started", "answered": 0, "total": 1200}
    ]
    page = render_waiting_page("pilot", rules_record(), progress=progress, sample_link="sample/")
    assert page.startswith("<!doctype html>")
    assert "<h2>No results yet</h2>" in page
    assert '<a href="sample/">sample of the guide</a>' in page
    assert "says nothing about any real model" in page
    assert "Model A" in page
    assert "0 of 1,200" in page
    assert "Method in brief" in page
    assert "<h2>Independence</h2>" in page
    assert "http://" not in page
    assert "https://" not in page
    bare = render_waiting_page("pilot", rules_record())
    assert "sample" not in bare
    assert "Runs in progress" not in bare


def test_chat_apps_are_shown_beside_the_models(whole: Path) -> None:
    chat = {
        "checked": "2026-12-21",
        "offers": [
            {"app": "Chat <App>", "plans": "Free plan", "source": "https://example.org/a?b=1&c=2"},
            {"app": "Unsafe", "plans": "", "source": "javascript:alert(1)"},
        ],
    }
    labels = {WEAK.model: {"name": "Model One", "where": "Asked.", "cost": "free", "chat": chat}}
    every = {
        **labels,
        "a/b": {
            "name": "Model Two",
            "where": "Asked.",
            "cost": "paid",
            "chat": {"checked": "2026-12-20", "offers": []},
        },
        "e/f": {"name": "Model Four", "where": "Asked.", "cost": "free"},
    }
    progress = [
        {"model": "a/b", "name": "Model Two", "state": "in progress", "answered": 5, "total": 9},
        {"model": "c/d", "name": "Model Three", "state": "not started", "answered": 0, "total": 9},
        {"model": "e/f", "name": "Model Four", "state": "not started", "answered": 0, "total": 9},
        {"model": "g/h", "name": "Model Five", "state": "finished", "answered": 9, "total": 9},
    ]
    page = render_page(collect(whole, labels=labels), progress=progress, labels=every)
    table = page[
        page.index('<h2 id="models">Models in this guide</h2>') : page.index("Results by subject")
    ]
    assert '<th scope="col">How the guide asks it</th>' in table
    assert '<th scope="col">Chat apps and plans</th>' in table
    assert "Chat &lt;App&gt;: Free plan" in table
    assert '<a class="src" href="https://example.org/a?b=1&amp;c=2" rel="noreferrer">' in table
    assert "<li>Unsafe</li>" in table
    assert "javascript:" not in page
    assert "Checked on 21 December 2026" in table
    # A model of a run under way has a row too, and its day without offers says so.
    assert "<code>a/b</code>" in table
    assert "<li>No chat app found</li>" in table
    assert "Checked on 20 December 2026" in table
    assert ">Not recorded</td>" in table
    assert "Model Three" not in table
    assert "Model Five" not in table
    assert table.index("Model Four") < table.index("Model One") < table.index("Model Two")
    # Without chat apps, the table keeps its four columns.
    plain = render_page(collect(whole, labels={WEAK.model: {"name": "M", "cost": "free"}}))
    assert '<h2 id="models">Models in this guide</h2>' in plain
    assert "Chat apps and plans" not in plain


def test_a_model_asked_with_a_subscription_says_so(whole: Path) -> None:
    labels = {WEAK.model: {"name": "Model One", "where": "Through a program.", "cost": "plan"}}
    page = render_page(collect(whole, labels=labels))
    table = page[
        page.index('<h2 id="models">Models in this guide</h2>') : page.index("Results by subject")
    ]
    assert '<td data-label="Interface">Subscription</td>' in table
    assert "free of charge or paid as shown, unless marked Subscription." in table
    assert f"<p>{escape(PLAN_NOTE)} {escape(PLAN_IDENTIFIER)}</p>" in table
    # The method says it too, with the rule for a reply that was cut off.
    assert f"<li>{escape(PLAN_NOTE)}</li><li>When a reply of such a model is cut off" in page
    # A guide without such a model says nothing about one.
    page = render_page(collect(whole, labels={WEAK.model: {"name": "M", "cost": "free"}}))
    assert "free of charge or paid as shown. A model that this table does not name" in page
    assert "Subscription" not in page
    assert "Claude Code" not in page


def test_the_waiting_page_names_the_models_and_their_chat_apps() -> None:
    progress = [
        {"model": "a/b", "name": "Model A", "state": "not started", "answered": 0, "total": 1200}
    ]
    chat = {
        "checked": "2026-12-21",
        "offers": [{"app": "Some App", "plans": "Free", "source": "https://example.org/"}],
    }
    labels = {"a/b": {"name": "Model A", "where": "Asked.", "cost": "free", "chat": chat}}
    page = render_waiting_page("pilot", rules_record(), progress=progress, labels=labels)
    assert page.index('<h2 id="models">Models in this guide</h2>') < page.index(
        "<h2>Runs in progress</h2>"
    )
    assert "Some App: Free" in page
    assert 'src="' not in page
    assert "url(" not in page
    unknown = render_waiting_page("pilot", rules_record(), progress=progress, labels={})
    assert "Models in this guide" not in unknown
