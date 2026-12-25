# Contributing

## Development workflow

Run these from a working Python environment that includes `pip`:

```sh
script/bootstrap           # Create a virtual environment in .venv/
source .venv/bin/activate  # Activate it
script/setup               # Install dependencies, the library and pre-commit hooks

script/test                # Run unit tests
ptw .                      # Run unit tests on every change
script/check               # Lint, format and type check, fixing what it can
script/build               # Build the package into dist/
```

`script/check` needs [ShellCheck][shellcheck] to lint changed scripts. With `--all`, it
always lints them, and checks that the Python version settings and classifiers match
the minimum in `pyproject.toml`.

Every pull request runs the unit tests, [Ruff][ruff], [Pyrefly][pyrefly], ShellCheck and
[codespell][codespell], and builds the package. To check spelling locally, run
`codespell`.

## Releasing

Publishing a GitHub release builds the package and uploads it to [PyPI][pypi], with
[attestations][attestations] that link the files to the workflow run that built them.

1. Set the new `version` in `pyproject.toml` in a pull request, and merge it. For a
   pre-release, use a version such as `1.0.0b1`.
2. [Draft a new release][new-release] from `main`, with a new tag that is the version
   with a `v` in front, such as `v1.0.0b1`. For a pre-release, also select _Set as a
   pre-release_.
3. Publish the release, which starts the _Release_ workflow.

The workflow uploads nothing if the tag doesn't match the version or the unit tests
fail. PyPI never accepts the same version twice, so to fix a release that was already
uploaded, release a new version.

`pip` only installs a pre-release when asked for it, such as with
`pip install teeheesmart==1.0.0b1`.

[attestations]: https://docs.pypi.org/attestations/
[codespell]: https://github.com/codespell-project/codespell
[new-release]: https://github.com/krohrbaugh/teeheesmart/releases/new
[pypi]: https://pypi.org/project/teeheesmart/
[pyrefly]: https://pyrefly.org/
[ruff]: https://docs.astral.sh/ruff/
[shellcheck]: https://www.shellcheck.net/
