# mdtrail

![Python 3.11 or newer](https://img.shields.io/badge/python-3.11%2B-3776AB)
[![License MIT](https://img.shields.io/badge/license-MIT-2D7D46)](LICENSE)
[![Type checking with mypy](https://img.shields.io/badge/mypy-strict-24496B)](pyproject.toml)
[![CI](https://github.com/Tuffblockm32/mdtrail/actions/workflows/ci.yml/badge.svg)](https://github.com/Tuffblockm32/mdtrail/actions/workflows/ci.yml)

**Catch broken documentation links before merging a rename.** Move a guide, change a heading, or capitalize a filename and an old link can quietly break. On a case-insensitive laptop, even clicking the link may look fine.

Run `mdtrail` at the root of a checkout to find bad local links, images and heading anchors. It reports the source line, checks each path component's spelling and suggests close matches. The scan reads files locally, makes no HTTP requests and leaves your working tree untouched.

[Install](#install) · [Try it](#try-it) · [CLI reference](#cli-reference) · [JSON output](#json-output) · [Contribute](CONTRIBUTING.md)

## Install

Use Python 3.11 or newer. Install directly from GitHub with uv or pipx.

```sh
uv tool install git+https://github.com/Tuffblockm32/mdtrail.git
```

Or use pipx.

```sh
pipx install git+https://github.com/Tuffblockm32/mdtrail.git
```

From a local checkout or extracted repository archive, run `uv tool install .` or `pipx install .` instead. Verify the installation with `mdtrail --version` from any directory. To try the tool from this checkout without installing a persistent command, run `uvx --from . mdtrail --help`. Installation may download dependencies. Once installed, the command works offline and needs no Git executable or account.

## Try it

Scan this repository from its root.

```sh
mdtrail
mdtrail README.md CONTRIBUTING.md --format json
```

For a reproducible failure, put these three lines in a file named `demo.md` in an empty directory.

```md
# Installation

[Start here](#instalation)
```

Run `mdtrail demo.md` there. The command exits with code `1`.

```text
demo.md:3: missing-anchor: '#instalation' - anchor not found in demo.md (did you mean 'installation'?)
Files: 1 | Local links: 1 | Issues: 1
```

Change the destination to `#installation` and rerun. The command exits with code `0`. For repository-wide changes, scan the entire checkout to catch references in files untouched by the change.

## CLI reference

```text
mdtrail [--root DIR] [--exclude GLOB]... [--ignore-target GLOB]...
        [--no-anchors] [--format text|json] [PATH ...]
```

| Argument | Behavior |
| --- | --- |
| `PATH ...` | Select Markdown files or directories relative to the root. Defaults to `.`. Overlapping inputs are deduplicated. Absolute paths and `..` components are rejected. |
| `--root DIR` | Set the repository boundary. Defaults to the working directory. A leading `/` in a link starts here. |
| `--exclude GLOB` | Skip matching source paths. Repeat to add patterns. Quote patterns to keep the shell from expanding them. |
| `--ignore-target GLOB` | Skip matching destinations in any source. Repeat for multiple route patterns. |
| `--no-anchors` | Check paths only. Useful for documentation generators with their own slugs. |
| `--format text` | Print one line per issue and a summary. This is the default. |
| `--format json` | Write one versioned report to stdout. |
| `--help`, `--version` | Show help or the installed version and exit. |

For a project with a `docs` tree, examples include the following.

```sh
mdtrail README.md docs
mdtrail --root ../my-project docs --exclude 'docs/generated' --exclude '*.draft.md'
mdtrail --no-anchors docs
mdtrail docs --ignore-target 'api/*' --ignore-target '/generated/*'
mdtrail --format json > links.json
```

### What gets checked

- Discovery includes `.md`, `.markdown`, `.mdown` and `.mkd` in any letter case. Files must be UTF-8, with or without a BOM. Hidden paths such as `.github` are included.
- Recursion skips `.git`, `.hg`, `.svn`, `.venv`, `venv`, `.tox`, `.nox`, `.mypy_cache`, `.pytest_cache`, `.ruff_cache`, `__pycache__` and `node_modules`. Discovery is independent of `.gitignore`.
- Exclusions use case-sensitive Python `fnmatch` on root-relative paths with forward slashes. A `*` can match across directories. Matching a directory prunes that walk. Excluded files can still be link targets and supply anchors.
- Use `--ignore-target` for routes that only exist after a site build. The pattern matches the parser's destination including query and fragment, before percent-decoding or resolving relative paths. For example, `api/*` matches `api/client#start` but leaves `../api/client` and `API/client` in scope. Skipped targets do not count toward the link total.
- CommonMark inline links, images, resolved reference links, tables and simple HTML `a[href]` and `img[src]` are checked. Code spans, code blocks, unused reference definitions and unresolved reference text are ignored. Lines refer to the opening delimiter at the use site.
- Destinations resolve from the source's parent directory. Query strings are ignored. Paths and fragments are percent-decoded once as UTF-8. A bare fragment targets the current file. Empty destinations refer to the current document. Directories are valid destinations.
- Paths are compared to actual directory entries with exact case on every platform. URL dot segments are normalized. Traversal above the root is reported. Discovery skips symlinks and Windows reparse points. A link through one is reported.
- Only Markdown files get fragment checks. Matching is case-sensitive. Explicit HTML `id` attributes and `<a name="…">` anchors count. Heading IDs approximate [GitHub's section links](https://docs.github.com/en/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/basic-writing-and-formatting-syntax#section-links). Text is lowercased, spaces become hyphens, letters, marks, numbers, underscores and hyphens survive, and repeated IDs gain `-1`, `-2` and so on.

### Limits

URLs with a scheme and protocol-relative URLs (`//host/path`) are skipped. The checker does not render a site, evaluate templates, resolve extensionless routes, validate remote destinations or check fragments in HTML, PDFs or source files. Raw HTML support is limited to tags identified by the Markdown parser. Some Unicode, emoji and custom heading conventions differ between renderers. Run against a stable checkout because directory entries and parsed documents are cached during a scan.

## JSON output

For the broken `demo.md` above, `mdtrail demo.md --format json` produces this report.

```json
{
  "schema_version": 1,
  "files": 1,
  "links": 1,
  "issues": [
    {
      "file": "demo.md",
      "line": 3,
      "target": "#instalation",
      "code": "missing-anchor",
      "message": "anchor not found in demo.md",
      "suggestion": "installation"
    }
  ]
}
```

`files` counts selected sources. `links` counts local occurrences, including images and repeated references. Issues follow root-relative filename order and source order. Each has a one-based line and the parser's normalized destination. A suggestion names the affected component or anchor, or is `null`. Use `code` for automation. Message wording can change.

| Code | Meaning |
| --- | --- |
| `missing-path` | A path component could not be found. |
| `wrong-case` | A differently capitalized entry exists. |
| `missing-anchor` | The Markdown target has no matching heading or explicit anchor. |
| `not-directory` | A file was used as a directory. |
| `outside-root` | A parent segment would leave the root. |
| `symlink` | A symlink or Windows reparse point blocks the lookup. |
| `invalid-target` | Invalid UTF-8 escape, control character, backslash in a path, or unsupported file type. |

### Exit codes and CI

| Status | Meaning |
| --- | --- |
| `0` | Clean scan, help or version. |
| `1` | One or more issues. The complete report is on stdout. |
| `2` | Invalid arguments, no sources, unreadable files or another incomplete scan. The error goes to stderr without a partial report. |
| `130` | Interrupted during the scan. |

After installing the tool in CI, use `mdtrail --format json > links.json` as a step. Preserve its exit status so broken links fail the job. This repository's [workflow](.github/workflows/ci.yml) also runs lint, strict type checks, tests, a self-scan and a wheel smoke test.

## Architecture

The CLI is a thin adapter around a read-only Python API.

```python
from pathlib import Path

from mdtrail.audit import audit

report = audit(Path("."), ["README.md"])
for issue in report.issues:
    print(issue.file, issue.line, issue.code)
```

1. [tree.py](src/mdtrail/tree.py) selects sources and caches directory listings and metadata.
2. [markdown.py](src/mdtrail/markdown.py) uses [markdown-it-py](https://github.com/executablebooks/markdown-it-py) tokens to collect link locations and anchor IDs.
3. [audit.py](src/mdtrail/audit.py) normalizes URLs, checks paths and loads target documents on demand. It parses each document at most once. A target's outgoing links are checked only when it is a selected source.
4. [model.py](src/mdtrail/model.py) defines immutable results and `ScanError` for incomplete scans. [cli.py](src/mdtrail/cli.py) handles arguments, presentation and exit status.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for environment setup, test commands and review guidelines. The project is distributed under the [MIT License](LICENSE).
