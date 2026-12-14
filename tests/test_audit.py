from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

import pytest

from mdtrail.audit import audit
from mdtrail.markdown import parse
from mdtrail.model import Code, Report, ScanError

Writer = Callable[[str, str], Path]


@pytest.mark.parametrize(
    "target",
    [
        "../Guide%20v2.md#caf%C3%A9",
        "/Guide%20v2.md?utm=1#caf%C3%A9",
        "#self",
        "?v=2#self",
        "../",
        ".",
        "/",
        "/assets/pic.svg#shape",
        "../subdir/../assets/pic.svg",
        "/assets/a%23b.png",
        "/assets/100%25.png",
        "/assets/a+b.png",
        "/assets/file(2).png",
        "../Guide%20v2.md#",
        "",
    ],
)
def test_local_urls(tmp_path: Path, write: Writer, target: str) -> None:
    write("Guide v2.md", "\ufeff# Café")
    for name in ("pic.svg", "a#b.png", "100%.png", "a+b.png", "file(2).png"):
        write("assets/" + name, "")
    write("docs/Page.md", f"# Self\n\n[link]({target})")
    assert audit(tmp_path, ["docs"]) == Report(1, 1, ())


@pytest.mark.parametrize(
    ("target", "code"),
    [
        ("unknown.md", Code.MISSING),
        ("docs/ref.md", Code.CASE),
        ("Docs/Ref.md", Code.CASE),
        ("Docs/ref.md#missing", Code.ANCHOR),
        ("#gone", Code.ANCHOR),
        ("../secret", Code.OUTSIDE),
        ("%2e%2e%2fsecret", Code.OUTSIDE),
        ("/docs/../../x", Code.OUTSIDE),
        ("%FF", Code.INVALID),
        ("a%00b", Code.INVALID),
        ("foo%5Cbar", Code.INVALID),
        ("Docs/ref.md/more", Code.NOT_DIRECTORY),
        ("Docs/ref.md/", Code.NOT_DIRECTORY),
    ],
)
def test_issue_codes(tmp_path: Path, write: Writer, target: str, code: Code) -> None:
    write("Docs/ref.md", "# Existing")
    write("a.md", f"line one\n[link]({target})")
    report = audit(tmp_path)
    assert report.links == 1
    (issue,) = report.issues
    assert (issue.file, issue.line, issue.code) == ("a.md", 2, code)


def test_suggestions_are_local_to_the_failing_component(tmp_path: Path, write: Writer) -> None:
    write("docs/Guide.md", "# Installation")
    write("index.md", "[a](docs/guide.md) [b](docs/Giude.md) [c](docs/Guide.md#installtion)")
    assert [i.suggestion for i in audit(tmp_path).issues] == [
        "Guide.md",
        "Guide.md",
        "installation",
    ]


def test_schemes_and_protocol_relative_urls_are_ignored(tmp_path: Path, write: Writer) -> None:
    write(
        "a.md",
        "[e](HTTPS://example.org) [mail](mailto:test@example.org) "
        "![img](//cdn.example.org/a) [chat](slack://app) <https://example.org>",
    )
    assert audit(tmp_path) == Report(1, 0, ())


def test_excluded_sources_can_still_supply_anchors(tmp_path: Path, write: Writer) -> None:
    write("a.md", "[see](vendor/b.md#typo) [other](vendor/b.md#real)")
    write("vendor/b.md", "# Real\n\n[unrelated](missing)")
    (issue,) = audit(tmp_path, excludes=["vendor/*"]).issues
    assert issue.code == Code.ANCHOR and issue.file == "a.md"
    assert audit(tmp_path, ["a.md"], anchors=False) == Report(1, 2, ())


def test_each_document_parsed_once_even_with_cycles(tmp_path: Path, write: Writer) -> None:
    write("a.md", "# A\n\n[first](b.md#b) [second](b.md#b)")
    write("b.md", "# B\n\n[back](a.md#a)")
    with patch("mdtrail.audit.parse", wraps=parse) as spy:
        assert audit(tmp_path) == Report(2, 3, ())
        assert spy.call_count == 2


def test_sorted_deduplicated_discovery(tmp_path: Path, write: Writer) -> None:
    for name in (
        "z.MD",
        "docs/a.markdown",
        ".github/b.mkd",
        "docs/c.mdown",
        "docs/a.txt",
        "node_modules/x.md",
        ".git/x.md",
        ".venv/x.md",
    ):
        write(name, "[x](missing)")
    result = audit(tmp_path, ["docs", ".", "z.MD"])
    assert [issue.file for issue in result.issues] == [
        ".github/b.mkd",
        "docs/a.markdown",
        "docs/c.mdown",
        "z.MD",
    ]


def test_linked_non_utf8_is_read_only_for_anchor_validation(
    tmp_path: Path, write: Writer
) -> None:
    write("a.md", "[bad](binary.md#no)")
    (tmp_path / "binary.md").write_bytes(b"\xff")
    assert audit(tmp_path, ["a.md"], anchors=False) == Report(1, 1, ())
    with pytest.raises(ScanError, match=r"binary\.md: expected UTF-8"):
        audit(tmp_path, ["a.md"])


def test_symlink_is_skipped_and_never_traversed(tmp_path: Path, write: Writer) -> None:
    write("sub/a.md", "[x](alias/hidden.md#hidden)")
    write("outside/hidden.md", "# Hidden")
    try:
        (tmp_path / "sub/alias").symlink_to(tmp_path / "outside", target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"symlinks unavailable: {exc}")
    report = audit(tmp_path / "sub")
    assert report.files == 1
    assert report.issues[0].code == Code.SYMLINK
    with pytest.raises(ScanError, match="symlink"):
        audit(tmp_path / "sub", ["alias/hidden.md"])


@pytest.mark.parametrize("source", ["../outside", "missing", "a.txt", "a.txt/path", "A.MD"])
def test_bad_source_selection(tmp_path: Path, write: Writer, source: str) -> None:
    write("a.txt", "")
    write("a.md", "")
    with pytest.raises(ScanError):
        audit(tmp_path, [source])


def test_invalid_root(tmp_path: Path, write: Writer) -> None:
    with pytest.raises(ScanError, match="not a directory"):
        audit(write("file.md", ""))
    with pytest.raises(ScanError):
        audit(tmp_path / "absent")


def test_parse_error_has_source_context(tmp_path: Path, write: Writer) -> None:
    write("page.md", "content")
    with (
        patch("mdtrail.audit.parse", side_effect=RecursionError),
        pytest.raises(ScanError, match=r"page\.md: cannot parse Markdown"),
    ):
        audit(tmp_path)


def test_long_fragment_skips_fuzzy_matching(tmp_path: Path, write: Writer) -> None:
    write("page.md", "# Title\n\n[bad](#" + "a" * 1000 + ")")
    (issue,) = audit(tmp_path).issues
    assert issue.code == Code.ANCHOR and issue.suggestion is None
