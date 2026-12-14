"""Immutable values shared across parsing, verification, and reporting."""

from dataclasses import dataclass
from enum import StrEnum


class ScanError(Exception):
    """Operational failure that prevents a complete audit."""


class Code(StrEnum):
    MISSING = "missing-path"
    CASE = "wrong-case"
    ANCHOR = "missing-anchor"
    OUTSIDE = "outside-root"
    INVALID = "invalid-target"
    SYMLINK = "symlink"
    NOT_DIRECTORY = "not-directory"


@dataclass(frozen=True, slots=True)
class Link:
    line: int
    target: str


@dataclass(frozen=True, slots=True)
class Document:
    links: tuple[Link, ...]
    anchors: frozenset[str]


@dataclass(frozen=True, slots=True)
class Issue:
    file: str
    line: int
    target: str
    code: Code
    message: str
    suggestion: str | None = None


@dataclass(frozen=True, slots=True)
class Report:
    files: int
    links: int
    issues: tuple[Issue, ...]
