"""Fakes that stand in for a TESmart device."""

import math
from typing import override

from teeheesmart._hex.io import (
    MAX_TIMEOUT_SEC,
    Instruction,
    TcpDevice,
    TcpEndpoint,
)

# Numbers out of range, and values that aren't numbers, although `True` equals 1
INVALID_TIMEOUTS = [
    0,
    -0.1,
    math.nan,
    math.inf,
    -math.inf,
    MAX_TIMEOUT_SEC + 1,
    10**400,  # Too large for a float
    True,
    False,
    "0.25",
]


#
# Fakes
#
class FakeClock:
    """Clock that only moves when told to, so that tests don't have to wait."""

    def __init__(self) -> None:
        """Create a clock that starts at 0."""
        self.now_sec = 0.0

    def monotonic(self) -> float:
        """Return the current time, in seconds."""
        return self.now_sec

    def advance(self, seconds: float) -> None:
        """Move the time forward."""
        self.now_sec += seconds


class FakeSocket:
    """Socket that records what is sent and plays back a scripted response."""

    FAKE_INSTRUCTION_BYTES = b"\xaa\xbb\x03\x11\x00\x16"

    def __init__(
        self,
        *received: bytes | OSError,
        send_error: OSError | None = None,
    ) -> None:
        """
        Create a socket that plays back what it is given.

        Args:
          *received (bytes | OSError): What each `recv` returns or raises, in
            order. `b""` means that the device closed the connection. Once these
            run out, `recv` times out, as it does when a device stays silent.
          send_error (OSError | None): Error to raise when sending.

        """
        self.received = list(received)
        self.send_error = send_error
        self.request_bytes: list[bytes] = []
        self.timeout: float | None = None
        self.was_closed = False

    def sendall(self, data: bytes) -> None:
        """Record the sent bytes, or raise `send_error`."""
        if self.send_error is not None:
            raise self.send_error
        self.request_bytes.append(data)

    def recv(self, bufsize: int) -> bytes:
        """Return or raise the next scripted item, or time out if none is left."""
        if not self.received:
            raise TimeoutError
        item = self.received.pop(0)
        if isinstance(item, OSError):
            raise item
        if len(item) > bufsize:
            self.received.insert(0, item[bufsize:])
        return item[:bufsize]

    def settimeout(self, value: float | None) -> None:
        """Record the timeout."""
        self.timeout = value

    def close(self) -> None:
        """Record that the socket was closed."""
        self.was_closed = True


class FakeDevice(TcpDevice):
    """Device that records instructions and plays back scripted responses."""

    def __init__(self, *responses: Instruction | OSError | None) -> None:
        """
        Create a device that plays back what it is given.

        Args:
          *responses (Instruction | OSError | None): What each `process` or
            `send` returns or raises, in order. None means that the device
            doesn't answer, and is also used once these run out.

        """
        super().__init__(TcpEndpoint("fake.invalid"))
        self.processed_instructions: list[Instruction] = []
        self.sent_instructions: list[Instruction] = []
        self.responses = list(responses)

    @override
    def process(self, instruction: Instruction) -> Instruction | None:
        self.processed_instructions.append(instruction)
        return self._next_response()

    @override
    def send(self, instruction: Instruction) -> None:
        self.sent_instructions.append(instruction)
        self._next_response()

    def _next_response(self) -> Instruction | None:
        response = self.responses.pop(0) if self.responses else None
        if isinstance(response, OSError):
            raise response
        return response

    def script(self, *responses: Instruction | OSError | None) -> None:
        """Replace the responses, and forget the instructions so far."""
        self.processed_instructions = []
        self.sent_instructions = []
        self.responses = list(responses)
