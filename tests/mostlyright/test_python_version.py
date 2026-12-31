"""One version of Python: the one that the program is written, tested and run with."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))


def _text(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def _version() -> str:
    """Return the version for which uv builds the environment."""
    return _text(".python-version").strip()


def test_the_package_needs_the_version_it_is_tested_with() -> None:
    assert re.fullmatch(r"3\.\d+", _version())
    assert tomllib.loads(_text("pyproject.toml"))["project"]["requires-python"] == f">={_version()}"
    assert tomllib.loads(_text("uv.lock"))["requires-python"] == f">={_version()}"


def test_the_checks_at_github_ask_for_no_other_version() -> None:
    assert WORKFLOWS
    for path in WORKFLOWS:
        text = path.read_text(encoding="utf-8")
        assert "python-version" not in text.replace(".python-version", ""), path.name
        assert "--python" not in text, path.name


def test_the_documents_name_no_other_version() -> None:
    for name in ("README.md", "CONTRIBUTING.md", "deploy/README.md"):
        assert set(re.findall(r"Python\s+(3\.\d+)", _text(name))) == {_version()}, name


def test_the_install_script_refuses_an_older_version() -> None:
    script = _text("deploy/install.sh")
    assert set(re.findall(r"Python (3\.\d+) or newer", script)) == {_version()}
    [asked] = re.findall(r"sys\.version_info < \((\d+), (\d+)\)", script)
    assert ".".join(asked) == _version()
    # It asks before it changes anything.
    assert script.index("sys.version_info") < script.index("mkdir -p")
