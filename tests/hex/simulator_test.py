"""
Tests for the simulated switch.

Expected messages are written out in full from TESmart's protocol documents, so
that a mistake in the library's own encoding can't hide one in the simulator:

+ 16x1: https://support.tesmart.com/hc/en-us/article_attachments/10269851662361
+ 8x1: https://support.tesmart.com/hc/en-us/article_attachments/27716605047961

The docstrings say where the documents don't cover the behavior, or are wrong,
and whether it was seen on a real HSW-1601.
"""

import socket
import threading
from typing import TYPE_CHECKING

import pytest

from teeheesmart import get_media_switch
from teeheesmart.hex._simulator import SimulatedSwitch

if TYPE_CHECKING:
    from collections.abc import Generator

QUERY_ACTIVE_INPUT = "AA BB 03 10 00 EE"


@pytest.fixture
def switch() -> Generator[SimulatedSwitch]:
    """Return a 16-input switch that is listening on a free port."""
    with SimulatedSwitch(port=0) as switch:
        thread = threading.Thread(target=switch.serve_forever, args=(0.01,))
        thread.start()
        yield switch
        switch.shutdown()
        thread.join()


class TestRespond:
    """Tests for `SimulatedSwitch.respond`."""

    @pytest.mark.parametrize(
        ("request_frame", "reply"),
        [
            ("AA BB 03 01 01 EE", "AA BB 03 11 00 16"),
            ("AA BB 03 01 02 EE", "AA BB 03 11 01 17"),
            ("AA BB 03 01 03 EE", "AA BB 03 11 02 18"),
            ("AA BB 03 01 10 EE", "AA BB 03 11 0F 25"),
        ],
    )
    def test_switching_input_replies_with_active_input(
        self, sut: SimulatedSwitch, request_frame: str, reply: str
    ) -> None:
        """
        Switching gets the same reply as a query for the new input.

        The documents don't mention a reply to this request, and say that
        replies end with EE. These replies are from a real switch.
        """
        assert respond(sut, request_frame) == reply
        assert respond(sut, QUERY_ACTIVE_INPUT) == reply

    def test_starts_on_input_1(self, sut: SimulatedSwitch) -> None:
        """A new switch has input 1 active."""
        assert respond(sut, QUERY_ACTIVE_INPUT) == "AA BB 03 11 00 16"

    @pytest.mark.parametrize(
        ("input_count", "request_frame"),
        [
            (16, "AA BB 03 01 00 EE"),
            (16, "AA BB 03 01 11 EE"),
            (8, "AA BB 03 01 09 EE"),
        ],
    )
    def test_ignores_missing_input(self, input_count: int, request_frame: str) -> None:
        """
        A request for an input the switch doesn't have changes nothing.

        Not documented. A real switch ignored input 17; input 0 and switches
        with fewer inputs weren't checked.
        """
        with SimulatedSwitch(port=0, input_count=input_count) as sut:
            respond(sut, "AA BB 03 01 03 EE")

            assert respond(sut, request_frame) is None
            assert respond(sut, QUERY_ACTIVE_INPUT) == "AA BB 03 11 02 18"

    @pytest.mark.parametrize(
        ("request_frame", "message"),
        [
            ("AA BB 03 02 00 EE", "Buzzer muted"),
            ("AA BB 03 02 01 EE", "Buzzer unmuted"),
            ("AA BB 03 03 00 EE", "LED timeout set to never"),
            ("AA BB 03 03 0A EE", "LED timeout set to 10 seconds"),
            ("AA BB 03 03 1E EE", "LED timeout set to 30 seconds"),
        ],
    )
    def test_accepts_settings_without_replying(
        self,
        sut: SimulatedSwitch,
        caplog: pytest.LogCaptureFixture,
        request_frame: str,
        message: str,
    ) -> None:
        """
        Settings are logged, but don't get a reply.

        The documents don't mention a reply. A real switch didn't reply to
        unmuting the buzzer; the other settings weren't checked.
        """
        caplog.set_level("INFO")

        assert respond(sut, request_frame) is None
        assert caplog.messages == [message]

    @pytest.mark.parametrize(
        "request_frame",
        [
            pytest.param("AA BB 03 03 14 EE", id="LED timeout of 20 seconds"),
            pytest.param("AA BB 03 02 02 EE", id="buzzer value"),
            pytest.param("AA BB 03 7F 00 EE", id="command"),
            pytest.param("AA BC 03 01 02 EE", id="header"),
            pytest.param("AA BB 03 01 02 16", id="last byte"),
        ],
    )
    def test_ignores_invalid_messages(
        self,
        sut: SimulatedSwitch,
        caplog: pytest.LogCaptureFixture,
        request_frame: str,
    ) -> None:
        """
        Messages outside the protocol are logged and change nothing.

        Not documented, and not checked on a real switch.
        """
        assert respond(sut, request_frame) is None
        assert request_frame.lower() in caplog.text
        assert respond(sut, QUERY_ACTIVE_INPUT) == "AA BB 03 11 00 16"

    @pytest.fixture
    def sut(self) -> Generator[SimulatedSwitch]:
        """Return a 16-input switch that isn't serving connections."""
        with SimulatedSwitch(port=0) as switch:
            yield switch


class TestServing:
    """Tests for `SimulatedSwitch` over TCP."""

    def test_handles_split_and_joined_messages(self, switch: SimulatedSwitch) -> None:
        """Messages are found in the stream however it's divided up."""
        with socket.create_connection(("127.0.0.1", switch.port), timeout=5) as conn:
            conn.sendall(bytes.fromhex("AA BB 03 01"))
            conn.sendall(bytes.fromhex("02 EE AA BB 03 01 03 EE"))
            with conn.makefile("rb") as replies:
                result = replies.read(12)

        assert result == bytes.fromhex("AA BB 03 11 01 17 AA BB 03 11 02 18")

    def test_works_with_the_library(self, switch: SimulatedSwitch) -> None:
        """The library can control the switch and sees its changes."""
        media_switch = get_media_switch(f"127.0.0.1:{switch.port}", input_count=16)
        assert media_switch.selected_source == 1

        selected = 5
        media_switch.select_source(selected)
        assert switch.selected_source == selected
        assert media_switch.selected_source == selected

        changed_at_switch = 7
        switch.selected_source = changed_at_switch
        media_switch.update()
        assert media_switch.selected_source == changed_at_switch

    def test_library_detects_input_count(self, switch: SimulatedSwitch) -> None:
        """Input detection finds the number of inputs and restores the active one."""
        input_count = 14
        selected = 3
        switch.input_count = input_count
        switch.selected_source = selected

        media_switch = get_media_switch(f"127.0.0.1:{switch.port}")

        assert media_switch.input_count == input_count
        assert switch.selected_source == selected


def respond(switch: SimulatedSwitch, request_frame: str) -> str | None:
    """Send a message written in hex, and return the reply in the same form."""
    reply = switch.respond(bytes.fromhex(request_frame))
    return None if reply is None else reply.hex(" ").upper()
