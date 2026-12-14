"""Repository traversal and exact-case lookups, scoped to a single scan."""

import os
import stat
from collections.abc import Sequence
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath

from .model import ScanError

SKIP = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".venv",
        ".tox",
        ".nox",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        "__pycache__",
        "node_modules",
        "venv",
    }
)
EXTENSIONS = frozenset({".md", ".markdown", ".mdown", ".mkd"})


def is_markdown(path: PurePosixPath) -> bool:
    return path.suffix.lower() in EXTENSIONS


def is_link(info: os.stat_result) -> bool:
    # Windows junctions can point outside the checkout, just like symlinks.
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


class Tree:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve(strict=True)
        if not self.root.is_dir():
            raise ScanError(f"root is not a directory: {root}")
        self._listings: dict[PurePosixPath, frozenset[str]] = {}
        self._stats: dict[PurePosixPath, os.stat_result] = {}

    def names(self, folder: PurePosixPath) -> frozenset[str]:
        if folder not in self._listings:
            with os.scandir(self.root / folder) as entries:
                self._listings[folder] = frozenset(entry.name for entry in entries)
        return self._listings[folder]

    def info(self, path: PurePosixPath) -> os.stat_result:
        if path not in self._stats:
            self._stats[path] = (self.root / path).lstat()
        return self._stats[path]

    def _source(self, raw: str) -> PurePosixPath:
        path = Path(raw)
        if path.anchor or ".." in path.parts:
            raise ScanError(f"select a path relative to --root without '..': {raw}")
        current = PurePosixPath()
        for part in path.parts:
            if not stat.S_ISDIR(self.info(current).st_mode) or part not in self.names(current):
                raise ScanError(f"source not found (case-sensitive): {raw}")
            current /= part
            if is_link(self.info(current)):
                raise ScanError(f"cannot scan a symlink or junction: {current}")
        if not stat.S_ISDIR(self.info(current).st_mode) and not (
            stat.S_ISREG(self.info(current).st_mode) and is_markdown(current)
        ):
            raise ScanError(f"expected a Markdown file or directory: {raw}")
        return current

    def discover(self, paths: Sequence[str], excludes: Sequence[str]) -> list[PurePosixPath]:
        pending = [self._source(raw) for raw in paths or (".",)]
        visited: set[PurePosixPath] = set()
        sources: list[PurePosixPath] = []
        while pending:
            path = pending.pop()
            if path in visited:
                continue
            visited.add(path)
            if any(fnmatchcase(path.as_posix(), pattern) for pattern in excludes):
                continue
            info = self.info(path)
            if is_link(info):
                continue
            if stat.S_ISDIR(info.st_mode):
                pending.extend(path / name for name in self.names(path) if name not in SKIP)
            elif stat.S_ISREG(info.st_mode) and is_markdown(path):
                sources.append(path)
        if not sources:
            raise ScanError("no Markdown sources selected")
        return sorted(sources, key=str)
