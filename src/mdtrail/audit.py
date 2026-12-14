"""Resolve local URL references and validate the selected documents."""

import re
import stat
from collections.abc import Sequence
from difflib import get_close_matches
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from .markdown import make_parser, parse
from .model import Code, Document, Issue, Link, Report, ScanError
from .tree import Tree, is_link, is_markdown

_EXTERNAL = re.compile(r"^(?:[a-zA-Z][a-zA-Z0-9+.-]*:|//)")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def _suggest(value: str, choices: frozenset[str]) -> str | None:
    if len(value) > 256:
        return None
    candidates = sorted(item for item in choices if len(item) <= 256)
    return next(iter(get_close_matches(value, candidates, n=1, cutoff=0.65)), None)


class Audit:
    """Cache document contents and directory metadata only for this run."""

    def __init__(self, tree: Tree) -> None:
        self.tree = tree
        self.parser = make_parser()
        self.documents: dict[PurePosixPath, Document] = {}

    def _document(self, path: PurePosixPath) -> Document:
        if path not in self.documents:
            try:
                text = (self.tree.root / path).read_text(encoding="utf-8-sig")
                self.documents[path] = parse(self.parser, text)
            except UnicodeDecodeError as exc:
                raise ScanError(f"{path}: expected UTF-8 text") from exc
            except (RecursionError, AssertionError, ValueError) as exc:
                raise ScanError(f"{path}: cannot parse Markdown: {exc}") from exc
        return self.documents[path]

    def _check(self, source: PurePosixPath, link: Link, anchors: bool) -> Issue | None:
        def problem(code: Code, message: str, suggestion: str | None = None) -> Issue:
            return Issue(str(source), link.line, link.target, code, message, suggestion)

        url, _, fragment = link.target.partition("#")
        try:
            path = unquote(url.partition("?")[0], errors="strict")
            fragment = unquote(fragment, errors="strict")
        except UnicodeDecodeError:
            return problem(Code.INVALID, "invalid UTF-8 escape")
        if "\\" in path or _CONTROL.search(path) or _CONTROL.search(fragment):
            return problem(Code.INVALID, "control character or backslash in destination")

        # Normalize URL dot segments before looking up repository entries.
        if not path:
            target = source
        else:
            target = PurePosixPath() if path.startswith("/") else source.parent
            for part in path.split("/"):
                if part in {"", "."}:
                    continue
                if part == "..":
                    if not target.parts:
                        return problem(Code.OUTSIDE, "path leaves the repository")
                    target = target.parent
                else:
                    target /= part

        current = PurePosixPath()
        for part in target.parts:
            if not stat.S_ISDIR(self.tree.info(current).st_mode):
                return problem(Code.NOT_DIRECTORY, f"{current} is not a directory")
            names = self.tree.names(current)
            if part not in names:
                matches = sorted(name for name in names if name.casefold() == part.casefold())
                if matches:
                    return problem(
                        Code.CASE, f"wrong case for {part!r} in {current}", matches[0]
                    )
                return problem(
                    Code.MISSING, f"{part!r} not found in {current}", _suggest(part, names)
                )
            current /= part
            if is_link(self.tree.info(current)):
                return problem(Code.SYMLINK, f"refusing to follow {current}")

        mode = self.tree.info(target).st_mode
        if stat.S_ISDIR(mode):
            return None
        if path.endswith(("/", "/.", "/..")):
            return problem(Code.NOT_DIRECTORY, f"{target} is not a directory")
        if not stat.S_ISREG(mode):
            return problem(Code.INVALID, "target is not a regular file or directory")
        if anchors and fragment and is_markdown(target):
            ids = self._document(target).anchors
            if fragment not in ids:
                return problem(
                    Code.ANCHOR, f"anchor not found in {target}", _suggest(fragment, ids)
                )
        return None

    def run(
        self, sources: Sequence[PurePosixPath], anchors: bool, ignore_targets: Sequence[str]
    ) -> Report:
        issues: list[Issue] = []
        checked = 0
        for source in sources:
            for link in self._document(source).links:
                if _EXTERNAL.match(link.target) or any(
                    fnmatchcase(link.target, pattern) for pattern in ignore_targets
                ):
                    continue
                checked += 1
                issue = self._check(source, link, anchors)
                if issue:
                    issues.append(issue)
        return Report(len(sources), checked, tuple(issues))


def audit(
    root: Path,
    paths: Sequence[str] = (),
    *,
    excludes: Sequence[str] = (),
    ignore_targets: Sequence[str] = (),
    anchors: bool = True,
) -> Report:
    """Check root-relative sources, raising ScanError if a complete report is impossible."""
    try:
        tree = Tree(root)
        return Audit(tree).run(tree.discover(paths, excludes), anchors, ignore_targets)
    except (OSError, RuntimeError) as exc:
        raise ScanError(str(exc)) from exc
