"""Command-line adapter and versioned, machine-readable output."""

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path

from .audit import audit
from .model import Report, ScanError


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mdtrail",
        description="Check local Markdown links, images and heading anchors offline.",
        epilog="Exit codes: 0 clean, 1 broken links, 2 usage or scan error.",
        allow_abbrev=False,
    )
    parser.add_argument(
        "paths",
        metavar="PATH",
        nargs="*",
        help="files or directories relative to --root (default: .)",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("."),
        help="repository root (default: working directory)",
    )
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="GLOB",
        help="skip matching root-relative source paths (repeatable)",
    )
    parser.add_argument(
        "--ignore-target",
        action="append",
        default=[],
        metavar="GLOB",
        help="skip destinations matching a pattern, e.g. 'api/*' (repeatable)",
    )
    parser.add_argument(
        "--no-anchors", action="store_true", help="skip Markdown fragment checks"
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="report format (default: text)",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {version('mdtrail')}")
    return parser


def _safe(text: str) -> str:
    """Do not let control characters in paths or URLs affect the terminal."""
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in text)


def _render(report: Report, *, as_json: bool) -> str:
    if as_json:
        return json.dumps({"schema_version": 1, **asdict(report)}, indent=2)
    rows: list[str] = []
    for issue in report.issues:
        hint = f" (did you mean {issue.suggestion!r}?)" if issue.suggestion else ""
        rows.append(
            _safe(
                f"{issue.file}:{issue.line}: {issue.code}: {issue.target!r} - {issue.message}{hint}"
            )
        )
    rows.append(
        f"Files: {report.files} | Local links: {report.links} | Issues: {len(report.issues)}"
    )
    return "\n".join(rows)


def _print(text: str) -> None:
    # Legacy Windows pipes may not support all characters in a repository.
    encoding = sys.stdout.encoding or "utf-8"
    print(text.encode(encoding, errors="backslashreplace").decode(encoding))


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_intermixed_args(argv)
    try:
        report = audit(
            args.root,
            args.paths,
            excludes=args.exclude,
            ignore_targets=args.ignore_target,
            anchors=not args.no_anchors,
        )
        _print(_render(report, as_json=args.format == "json"))
        return 1 if report.issues else 0
    except ScanError as exc:
        print(f"mdtrail: {_safe(str(exc))}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("mdtrail: interrupted", file=sys.stderr)
        return 130
