"""Tests for which names the package makes public."""

import pkgutil

import teeheesmart


class TestPublicApi:
    """Tests for the boundary between the public API and the implementation."""

    def test_only_exposes_names_in_all(self) -> None:
        """Callers can't come to rely on a name that isn't supported."""
        names = {name for name in vars(teeheesmart) if not name.startswith("_")}

        assert names == set(teeheesmart.__all__)

    def test_modules_are_private(self) -> None:
        """Includes modules that importing the package doesn't load."""
        modules = [module.name for module in pkgutil.iter_modules(teeheesmart.__path__)]

        assert modules
        assert [name for name in modules if not name.startswith("_")] == []
