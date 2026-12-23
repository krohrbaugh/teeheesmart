"""
Check that a release tag matches the version in `pyproject.toml`.

A tag is the version with a `v` in front, such as `v1.0.0` or `v1.0.0b1`:

    python3 tools/check_release_tag.py v1.0.0

The Release workflow runs it before building the package.
"""

import sys
import tomllib
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
USAGE_ERROR = 2


def expected_tag() -> str:
    """Tag that a release of the current version must have."""
    pyproject = (PROJECT_DIR / "pyproject.toml").read_text(encoding="utf-8")
    version = tomllib.loads(pyproject)["project"]["version"]
    return f"v{version}"


def main(args: list[str]) -> int:
    """Print the result and return the exit code."""
    if len(args) != 1:
        sys.stderr.write("Usage: python3 tools/check_release_tag.py <tag>\n")
        return USAGE_ERROR
    tag = args[0]
    expected = expected_tag()
    if tag != expected:
        sys.stderr.write(
            f"Release tag is {tag}, but the version in pyproject.toml needs"
            f" {expected}.\n"
        )
        return 1
    sys.stdout.write(f"Release tag {tag} matches the version in pyproject.toml.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
