"""Tests for the functions that create media switches."""

import pytest

from teeheesmart import get_media_switch
from teeheesmart.hex import get_tcp_media_switch


class TestGetMediaSwitch:
    """Tests for `get_media_switch`."""

    def test_requires_names_for_optional_arguments(self) -> None:
        """A number after the URL is rejected, since it's unclear what it sets."""
        with pytest.raises(TypeError, match="positional argument"):
            get_media_switch("127.0.0.1", 16)  # pyrefly: ignore[bad-argument-count]


class TestGetTcpMediaSwitch:
    """Tests for `get_tcp_media_switch`."""

    def test_requires_names_for_optional_arguments(self) -> None:
        """A number after the host is rejected, even though it could be a port."""
        with pytest.raises(TypeError, match="positional argument"):
            get_tcp_media_switch("127.0.0.1", 5000)  # pyrefly: ignore[bad-argument-count]
