"""Tests for the functions that create media switches."""

import socket
import time
from typing import cast

import pytest

from teeheesmart import DEFAULT_TIMEOUT_SEC, get_media_switch
from teeheesmart._hex import get_tcp_media_switch

from .hex.fakes import INVALID_TIMEOUTS, FakeClock, FakeSocket


class TestGetMediaSwitch:
    """Tests for `get_media_switch`."""

    def test_requires_names_for_optional_arguments(self) -> None:
        """A number after the URL is rejected, since it's unclear what it sets."""
        with pytest.raises(TypeError, match="positional argument"):
            get_media_switch("127.0.0.1", 16)  # pyrefly: ignore[bad-argument-count]

    def test_uses_default_timeout_when_elided(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Without a timeout, the default applies to connecting and to replies."""
        fake_socket = FakeSocket(FakeSocket.FAKE_INSTRUCTION_BYTES)
        connect_timeouts: list[float | None] = []

        def create_connection(_: object, timeout: float | None) -> FakeSocket:
            connect_timeouts.append(timeout)
            return fake_socket

        monkeypatch.setattr(socket, "create_connection", create_connection)
        monkeypatch.setattr(time, "monotonic", FakeClock().monotonic)

        get_media_switch("127.0.0.1", input_count=16)

        assert connect_timeouts == [DEFAULT_TIMEOUT_SEC]
        assert fake_socket.timeout == DEFAULT_TIMEOUT_SEC

    @pytest.mark.parametrize("timeout_sec", INVALID_TIMEOUTS)
    def test_rejects_invalid_timeout_before_connecting(
        self, monkeypatch: pytest.MonkeyPatch, timeout_sec: object
    ) -> None:
        """An invalid timeout is an error in the call, not a connection failure."""
        connections: list[object] = []

        def create_connection(address: object, **_: object) -> FakeSocket:
            connections.append(address)
            return FakeSocket(FakeSocket.FAKE_INSTRUCTION_BYTES)

        monkeypatch.setattr(socket, "create_connection", create_connection)

        with pytest.raises(ValueError, match="Timeout must be"):
            get_media_switch(
                "127.0.0.1", timeout_sec=cast("float", timeout_sec), input_count=16
            )

        assert connections == []

    @pytest.mark.parametrize(
        "url",
        [
            "",
            "tcp:///switch",
            "tcp:/switch",
            "tcp:/",
            "tcp:5000",
            "tcp://127.0.0.1/ignored",
            "127.0.0.1?input=1",
            "user:password@127.0.0.1",
            "127.0.0.1:0",
            "127.0.0.1\n",
            "http://127.0.0.1",
            "127.0.0.1#other",
        ],
    )
    def test_rejects_invalid_url_before_connecting(
        self, monkeypatch: pytest.MonkeyPatch, url: str
    ) -> None:
        """An invalid URL never reaches a device, so it can't change its input."""
        connections: list[object] = []

        def create_connection(address: object, **_: object) -> FakeSocket:
            connections.append(address)
            return FakeSocket(FakeSocket.FAKE_INSTRUCTION_BYTES)

        monkeypatch.setattr(socket, "create_connection", create_connection)

        with pytest.raises(ValueError, match=r"Device URL|Unsupported url"):
            get_media_switch(url, input_count=16)

        assert connections == []

    @pytest.mark.parametrize(
        ("url", "address"),
        [
            ("10.0.0.1", ("10.0.0.1", 5000)),
            ("localhost:1337", ("localhost", 1337)),
            ("localhost:1337#hex", ("localhost", 1337)),
            ("tcp://10.0.0.1", ("10.0.0.1", 5000)),
            ("tcp://switch.local:8080", ("switch.local", 8080)),
            ("tcp://localhost:8080#hex", ("localhost", 8080)),
        ],
    )
    def test_connects_to_documented_urls(
        self, monkeypatch: pytest.MonkeyPatch, url: str, address: tuple[str, int]
    ) -> None:
        """Every form in the documentation connects to the host and port it names."""
        connections: list[object] = []

        def create_connection(address: object, **_: object) -> FakeSocket:
            connections.append(address)
            return FakeSocket(FakeSocket.FAKE_INSTRUCTION_BYTES)

        monkeypatch.setattr(socket, "create_connection", create_connection)

        get_media_switch(url, input_count=16)

        assert connections == [address]


class TestGetTcpMediaSwitch:
    """Tests for `get_tcp_media_switch`."""

    def test_requires_names_for_optional_arguments(self) -> None:
        """A number after the host is rejected, even though it could be a port."""
        with pytest.raises(TypeError, match="positional argument"):
            get_tcp_media_switch("127.0.0.1", 5000)  # pyrefly: ignore[bad-argument-count]
