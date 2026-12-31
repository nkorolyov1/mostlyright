"""The command line."""

from __future__ import annotations

from pathlib import Path

import pytest

from mostlyright.cli import main


def test_a_code_link_must_be_a_web_address(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["report", "logs", "--out", "out", "--code-link", "javascript:alert(1)"])
    assert "give an address that begins with https://" in capsys.readouterr().err


def test_power(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["power"]) == 0
    output = capsys.readouterr().out
    assert "A warning needs at least 35 wrong answers" in output
    assert "20% ->" in output


def test_power_with_too_few_questions(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["power", "--questions", "3"]) == 0
    assert "ask more questions" in capsys.readouterr().out


def test_check(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check", "ANSWER: 14/6", "--reference", "7/3"]) == 0
    assert capsys.readouterr().out.startswith("correct (equal)")
    arguments = ["check", "ANSWER: x^2 + C", "--reference", "x**2", "--kind", "antiderivative"]
    assert main([*arguments, "--variables", "x", "--integrand", "2*x"]) == 0
    assert capsys.readouterr().out.startswith("correct (equal)")


def test_build_and_verify_an_edition(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "tiny.jsonl"
    assert main(["build-edition", "tiny", "--out", str(path), "--per-template", "1"]) == 0
    assert "24 questions" in capsys.readouterr().out
    assert main(["verify-edition", str(path)]) == 0
    assert "identical" in capsys.readouterr().out


def test_an_edition_that_cannot_be_read_is_named_with_the_reason(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A name that is not there, a file that was changed, and one that is no edition."""
    path = tmp_path / "tiny.jsonl"
    arguments = ["build-edition", "tiny", "--geometry", "--per-template", "1", "--out", str(path)]
    assert main(arguments) == 0
    changed, other = tmp_path / "changed.jsonl", tmp_path / "other.jsonl"
    changed.write_text(path.read_text("utf-8").replace('"level":1', '"level":2', 1), "utf-8")
    other.write_text('{"type": "something else"}\n', "utf-8")
    capsys.readouterr()
    for edition, reason in (
        ("no-such-edition", "There is no edition 'no-such-edition'. Packaged editions: "),
        (str(changed), f"{changed} does not match its digest: the file was changed"),
        (str(other), f"{other} is not an edition file of format 1"),
    ):
        assert main(["verify-edition", edition]) == 1
        shown = capsys.readouterr()
        assert not shown.out
        assert shown.err.startswith(f"The edition cannot be read: {reason}")


def test_simulate_writes_a_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    arguments = ["simulate", "--out", str(tmp_path), "--edition", "demo", "--profiles", "steady"]
    assert main(arguments) == 0
    assert "Report on 1 model, 0 warnings" in capsys.readouterr().out
    for name in ("index.html", "report.json", "report.md"):
        assert (tmp_path / "report" / name).is_file()
    assert main(["report", str(tmp_path / "logs"), "--out", str(tmp_path / "again")]) == 0
    first = (tmp_path / "report" / "report.json").read_text(encoding="utf-8")
    assert (tmp_path / "again" / "report.json").read_text(encoding="utf-8") == first


def test_report_without_logs(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["report", str(tmp_path), "--out", str(tmp_path / "out")]) == 1
    assert "No report" in capsys.readouterr().err


def test_unknown_profile(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    arguments = ["simulate", "--out", str(tmp_path), "--edition", "demo", "--profiles", "nobody"]
    assert main(arguments) == 2
    assert "Unknown profiles" in capsys.readouterr().err
