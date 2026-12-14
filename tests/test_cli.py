import json
import subprocess
import sys
from collections.abc import Callable
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

import pytest

from mdtrail.cli import main

Writer = Callable[[str, str], Path]
Capture = pytest.CaptureFixture[str]


def test_default_current_directory(
    tmp_path: Path, write: Writer, monkeypatch: pytest.MonkeyPatch, capsys: Capture
) -> None:
    write("readme.md", "[self](#ok)\n\n# OK")
    monkeypatch.chdir(tmp_path)
    assert main([]) == 0
    out, err = capsys.readouterr()
    assert out == "Files: 1 | Local links: 1 | Issues: 0\n"
    assert err == ""


def test_issue_text(tmp_path: Path, write: Writer, capsys: Capture) -> None:
    write("README.md", "# Setup\n\n[Setup](#setpu)")
    assert main(["--root", str(tmp_path)]) == 1
    out, err = capsys.readouterr()
    assert "README.md:3: missing-anchor: '#setpu'" in out
    assert "did you mean 'setup'?" in out
    assert err == ""


def test_json_contract(tmp_path: Path, write: Writer, capsys: Capture) -> None:
    write("docs/page.md", "intro\n![missing](pic.png)")
    assert main(["docs", "--format", "json", "--root", str(tmp_path)]) == 1
    out, err = capsys.readouterr()
    assert err == ""
    assert json.loads(out) == {
        "schema_version": 1,
        "files": 1,
        "links": 1,
        "issues": [
            {
                "file": "docs/page.md",
                "line": 2,
                "target": "pic.png",
                "code": "missing-path",
                "message": "'pic.png' not found in docs",
                "suggestion": None,
            }
        ],
    }


def test_options_can_be_interleaved(tmp_path: Path, write: Writer, capsys: Capture) -> None:
    write("a.md", "[anchor](#missing)")
    write("docs/index.md", "")
    write("docs/skip.md", "[oops](x)")
    write("docs/archive/old.md", "[oops](y)")
    assert (
        main(
            [
                "--root",
                str(tmp_path),
                "a.md",
                "--exclude",
                "docs/skip.md",
                "docs",
                "--no-anchors",
                "--exclude",
                "docs/archive",
                "--format",
                "json",
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out) == {
        "schema_version": 1,
        "files": 2,
        "links": 1,
        "issues": [],
    }


def test_incomplete_scan_never_emits_partial_json(tmp_path: Path, capsys: Capture) -> None:
    assert main(["--root", str(tmp_path), "--format", "json"]) == 2
    out, err = capsys.readouterr()
    assert out == ""
    assert "no Markdown sources" in err


def test_ignore_only_selected_routes(tmp_path: Path, write: Writer, capsys: Capture) -> None:
    write(
        "docs/a.md",
        "[one](api/client#start) [two](/generated/ref) "
        "[three](API/client) [four](../api/client) [five](./a.md)",
    )
    status = main(
        [
            "--root",
            str(tmp_path),
            "--ignore-target",
            "api/*",
            "--ignore-target",
            "/generated/*",
            "--format",
            "json",
        ]
    )
    assert status == 1
    report = json.loads(capsys.readouterr().out)
    assert report["links"] == 3
    assert [item["target"] for item in report["issues"]] == ["API/client", "../api/client"]


def test_terminal_control_characters_are_escaped(
    tmp_path: Path, write: Writer, capsys: Capture
) -> None:
    write("page.md", '<a href="bad\x1b[0m">link</a>')
    assert main(["--root", str(tmp_path)]) == 1
    output = capsys.readouterr().out
    assert "\x1b" not in output
    assert "invalid-target" in output


@pytest.mark.parametrize(
    ("args", "status"),
    [(["--version"], 0), (["--help"], 0), (["--format", "xml"], 2), (["--bogus"], 2)],
)
def test_argument_exits(args: list[str], status: int) -> None:
    with pytest.raises(SystemExit) as exc:
        main(args)
    assert exc.value.code == status


def test_interrupt(capsys: Capture) -> None:
    with patch("mdtrail.cli.audit", side_effect=KeyboardInterrupt):
        assert main([]) == 130
    assert "interrupted" in capsys.readouterr().err


def test_version_from_installed_metadata(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "mdtrail", "--version"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
    )
    assert result.stdout.strip() == f"mdtrail {version('mdtrail')}"
