"""
Check that the project's Python version settings match its minimum Python.

`requires-python` in `pyproject.toml` sets the Python version everywhere in the
project. This compares its minimum with every setting that has to follow it, and
exits with an error listing the ones that don't:

    python3 tools/check_python_version.py

`script/check --all` and the Check workflow run it.
"""

import re
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

from packaging.specifiers import SpecifierSet
from packaging.version import Version

PROJECT_DIR = Path(__file__).resolve().parent.parent

TOOL_VERSIONS_PYTHON_PATTERN = re.compile(r"^python\s+(?P<version>\S+)", re.MULTILINE)
TOOL_VERSIONS = ".tool-versions"
CLASSIFIER_PATTERN = re.compile(r"Programming Language :: Python :: (\d+\.\d+)")
WORKFLOW_PYTHON_PATTERN = re.compile(
    r"^\s*(?P<key>python-version(?:-file)?):\s*(?P<value>.*?)\s*$", re.MULTILINE
)


@dataclass(frozen=True)
class Mismatch:
    """A setting that doesn't match the project's minimum Python."""

    path: str
    found: str
    expected: str


def minimum_python() -> Version:
    """Lowest Python version that `requires-python` allows."""
    project = tomllib.loads(_read("pyproject.toml"))["project"]
    requires_python = project["requires-python"]
    minimums = [
        Version(spec.version)
        for spec in SpecifierSet(requires_python)
        if spec.operator in {">=", "~="}
    ]
    if not minimums:
        msg = f"requires-python has no minimum: {requires_python}"
        raise ValueError(msg)
    return max(minimums)


def _read(path: str) -> str:
    return (PROJECT_DIR / path).read_text(encoding="utf-8")


def _tool_versions(minimum: Version) -> Mismatch | None:
    path = TOOL_VERSIONS
    expected = f"{minimum.major}.{minimum.minor}.x, at least {minimum}"
    match = TOOL_VERSIONS_PYTHON_PATTERN.search(_read(path))
    if match is None:
        return Mismatch(path, "no python line", expected)
    found = Version(match["version"])
    if found.release[:2] != minimum.release[:2] or found < minimum:
        return Mismatch(path, str(found), expected)
    return None


def _pyrefly(minor: str) -> Mismatch | None:
    path = "pyproject.toml"
    tools = tomllib.loads(_read(path)).get("tool", {})
    found = tools.get("pyrefly", {}).get("python-version")
    if found != minor:
        return Mismatch(f"{path} [tool.pyrefly]", str(found), minor)
    return None


def _classifiers(minor: str) -> Mismatch | None:
    """Compare the lowest version, since later ones may be listed too."""
    path = "pyproject.toml"
    classifiers = tomllib.loads(_read(path))["project"].get("classifiers", [])
    matches = map(CLASSIFIER_PATTERN.fullmatch, classifiers)
    versions = [Version(match[1]) for match in matches if match]
    found = str(min(versions)) if versions else "no Python version"
    if found != minor:
        return Mismatch(f"{path} classifiers", found, minor)
    return None


def _workflows() -> list[Mismatch]:
    expected = f'python-version-file: "{TOOL_VERSIONS}"'
    mismatches: list[Mismatch] = []
    for workflow in sorted((PROJECT_DIR / ".github" / "workflows").glob("*.yml")):
        path = str(workflow.relative_to(PROJECT_DIR))
        for match in WORKFLOW_PYTHON_PATTERN.finditer(
            workflow.read_text(encoding="utf-8")
        ):
            key, value = match["key"], match["value"].strip("\"'")
            if key != "python-version-file" or value != TOOL_VERSIONS:
                mismatches.append(Mismatch(path, f"{key}: {value}", expected))
    return mismatches


def find_mismatches(minimum: Version) -> list[Mismatch]:
    """Every setting that doesn't match `minimum`."""
    minor = f"{minimum.major}.{minimum.minor}"
    checks = [
        _tool_versions(minimum),
        _pyrefly(minor),
        _classifiers(minor),
    ]
    return [mismatch for mismatch in checks if mismatch] + _workflows()


def main() -> int:
    """Print the result and return the exit code."""
    minimum = minimum_python()
    mismatches = find_mismatches(minimum)
    if not mismatches:
        sys.stdout.write(
            f"Python settings match the minimum in pyproject.toml ({minimum}).\n"
        )
        return 0
    sys.stderr.write(
        f"Python settings don't match the minimum in pyproject.toml ({minimum}):\n"
    )
    for mismatch in mismatches:
        sys.stderr.write(
            f"  {mismatch.path}: found {mismatch.found}, expected {mismatch.expected}\n"
        )
    return 1


if __name__ == "__main__":
    sys.exit(main())
