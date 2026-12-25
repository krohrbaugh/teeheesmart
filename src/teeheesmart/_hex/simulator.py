"""
Simulated TESmart switch that speaks the Hex protocol over TCP.

It imitates a working switch, so that clients can be tried without a real one.
Where TESmart's protocol documents are silent or wrong, it follows what a real
HSW-1601 was seen to do. See https://github.com/krohrbaugh/teeheesmart/issues/27.
"""

import socketserver
from typing import override

from teeheesmart._constants import LOGGER
from teeheesmart._media_switch import MAX_INPUT_COUNT

from .io import Command, Instruction, TcpEndpoint

_FRAME_HEADER = b"\xaa\xbb\x03"
_FRAME_FOOTER = b"\xee"

# TESmart documents 0xEE as the last byte of a reply, but real switches send
# this plus the reply's value.
_REPLY_FOOTER_BASE = 0x16

_BUZZER_STATES = {0: "muted", 1: "unmuted"}
_LED_TIMEOUTS = {0: "never", 10: "10 seconds", 30: "30 seconds"}


class SimulatedSwitch(socketserver.ThreadingTCPServer):
    """In-memory switch with a fixed number of inputs."""

    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = TcpEndpoint.DEFAULT_PORT,
        input_count: int = MAX_INPUT_COUNT,
    ) -> None:
        """Listen on `host` and `port`; port 0 picks a free one."""
        super().__init__((host, port), _Handler)
        self.input_count = input_count
        self.selected_source = 1

    @property
    def port(self) -> int:
        """Port the switch listens on."""
        return self.server_address[1]

    def respond(self, frame: bytes) -> bytes | None:
        """Apply a request frame and return the reply, or None to stay silent."""
        if not (frame.startswith(_FRAME_HEADER) and frame.endswith(_FRAME_FOOTER)):
            LOGGER.warning("Ignored malformed message: %s", frame.hex(" "))
            return None

        command, value = frame[3], frame[4]
        match command:
            case Command.SWITCH_VIDEO:
                return self._select_source(value)
            case Command.QUERY_ACTIVE_INPUT:
                LOGGER.debug("Reported input %d", self.selected_source)
                return self._active_input_reply()
            case Command.MUTE_BUZZER if value in _BUZZER_STATES:
                LOGGER.info("Buzzer %s", _BUZZER_STATES[value])
            case Command.LED_TIMEOUT_SECONDS if value in _LED_TIMEOUTS:
                LOGGER.info("LED timeout set to %s", _LED_TIMEOUTS[value])
            case _:
                LOGGER.warning("Ignored unsupported message: %s", frame.hex(" "))
        # Settings never get a reply
        return None

    def _select_source(self, source: int) -> bytes | None:
        if not 1 <= source <= self.input_count:
            LOGGER.info("Ignored request for missing input %d", source)
            return None
        self.selected_source = source
        LOGGER.info("Switched to input %d", source)
        return self._active_input_reply()

    def _active_input_reply(self) -> bytes:
        value = self.selected_source - 1  # Replies count inputs from 0
        return _FRAME_HEADER + bytes(
            (Command.CURRENT_ACTIVE_INPUT, value, _REPLY_FOOTER_BASE + value)
        )


class _Handler(socketserver.BaseRequestHandler):
    """Handles one client connection, which may send several messages."""

    # Narrows the base class's BaseServer; this handler only serves SimulatedSwitch
    server: SimulatedSwitch  # pyrefly: ignore[bad-override-mutable-attribute]

    @override
    def handle(self) -> None:
        buffer = b""
        try:
            while chunk := self.request.recv(Instruction.SIZE_BYTES):
                buffer += chunk
                while len(buffer) >= Instruction.SIZE_BYTES:
                    frame = buffer[: Instruction.SIZE_BYTES]
                    buffer = buffer[Instruction.SIZE_BYTES :]
                    reply = self.server.respond(frame)
                    if reply is not None:
                        self.request.sendall(reply)
        except ConnectionError as ex:
            LOGGER.debug("Client disconnected: %s", ex)
