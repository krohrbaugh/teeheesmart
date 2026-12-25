"""Tests for which names the package makes public."""

import pkgutil

import teeheesmart

# Written out, since callers break if a name is removed from the package
SUPPORTED_NAMES = {
    "DEFAULT_TIMEOUT_SEC",
    "MAX_INPUT_COUNT",
    "Buzzer",
    "LedTimeout",
    "MediaSwitch",
    "get_media_switch",
}


class TestPublicApi:
    """Tests for the boundary between the public API and the implementation."""

    def test_only_exposes_supported_names(self) -> None:
        """Adding, renaming or removing a name needs a deliberate change here."""
        names = {name for name in vars(teeheesmart) if not name.startswith("_")}

        assert names == SUPPORTED_NAMES
        assert set(teeheesmart.__all__) == SUPPORTED_NAMES

    def test_modules_are_private(self) -> None:
        """Includes modules that importing the package doesn't load."""
        modules = [module.name for module in pkgutil.iter_modules(teeheesmart.__path__)]

        assert modules
        assert [name for name in modules if not name.startswith("_")] == []
