# Contributing to mdtrail

Bug reports, documentation fixes and focused pull requests are welcome.

## Reproduce a problem

For a link-checking issue, include the smallest directory tree and Markdown snippet that demonstrate it. Supply the exact command, observed and expected output, operating system, filesystem case sensitivity if known, and the output of `mdtrail --version` and `python --version`. Replace any private paths or query strings with synthetic examples.

## Set up a checkout

Install [uv](https://docs.astral.sh/uv/) and use Python 3.11 or newer. From the repository root run the following.

```sh
uv sync --locked
uv run mdtrail --help
uv run mdtrail
```

The development group includes Ruff, mypy, pytest and pytest-cov. The locked environment installs the package in editable mode. No global install, credentials, containers or network services are needed for the tests.

## Check a change

```sh
uv run ruff format .
uv run ruff check .
uv run mypy
uv run pytest --cov
uv run mdtrail
uv build
```

The coverage gate is 90% with branches included. To isolate a failing case, use `uv run pytest tests/test_audit.py -k issue_codes -vv`. Some Windows environments require Developer Mode to create symlinks. The symlink test skips when the operating system denies creation.

The [CI workflow](.github/workflows/ci.yml) runs on pushes and pull requests using Python 3.11 through 3.14 on Windows and Linux. It also tests the built wheel in an isolated environment on Linux. For a local smoke test of the 1.0.0 wheel, run `uvx --isolated --from ./dist/mdtrail-1.0.0-py3-none-any.whl mdtrail --format json` after the build.

## Prepare a pull request

1. Create a focused branch. For a bug, add a regression test that fails before the fix. Use temporary directories and synthetic data.
2. Keep parsing, filesystem access, checking and presentation separate. Type all new functions. Keep scans offline and read-only.
3. Preserve report codes and exit statuses. Discuss incompatible JSON changes before implementing them and bump the schema version when required.
4. Update the [README](README.md) for user-visible behavior. For dependency changes, edit [pyproject.toml](pyproject.toml), run `uv lock` and include the reviewed lockfile changes.
5. Run the checks above. In the pull request, describe the problem, how to reproduce it and which platforms you tested.

By submitting a contribution you agree to license it under the project's [MIT License](LICENSE).
