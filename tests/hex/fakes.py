"""Fakes that stand in for a TESmart device."""

from typing import override

from teeheesmart.hex.io import Instruction, TcpDevice, TcpEndpoint


#
# Fakes
#
class FakeSocket:
    """Socket that records what is sent and returns a canned response."""

    FAKE_INSTRUCTION_BYTES = b"\xaa\xbb\x03\x11\x00\xee"

    def __init__(self) -> None:
        """Create a socket that answers every request with input 1 active."""
        self.request_bytes: list[bytes] = []
        self.response_bytes: bytes = FakeSocket.FAKE_INSTRUCTION_BYTES
        self.response_buffer_size = 0
        self.response_index = 0
        self.timeout: float | None = None

        self.should_timeout = False

        self.send_count = 0
        self.recv_count = 0
        self.close_count = 0
        self.was_closed = False

    def send(self, data: bytes) -> None:
        """Record the sent bytes."""
        self.send_count += 1
        self.request_bytes.append(data)

    def recv(self, bufsize: int) -> bytes:
        """Return the canned response, or time out if `should_timeout` is set."""
        self.recv_count += 1
        self.response_buffer_size = bufsize
        if self.should_timeout:
            raise TimeoutError
        return self.response_bytes

    def settimeout(self, value: float | None) -> None:
        """Record the timeout."""
        self.timeout = value

    def close(self) -> None:
        """Record that the socket was closed."""
        self.close_count += 1
        self.was_closed = True


class FakeDevice(TcpDevice):
    """Device that records instructions and returns canned responses."""

    def __init__(self) -> None:
        """Create a device that has no responses to return."""
        super().__init__(TcpEndpoint("fake.invalid"))
        self.processed_instructions: list[Instruction] = []
        self.response_instructions: list[list[Instruction]] = []

        self.response_index = 0
        self.process_count = 0

    @override
    def process(
        self, instructions: list[Instruction] | Instruction
    ) -> list[Instruction]:
        if isinstance(instructions, Instruction):
            instructions = [instructions]
        self.process_count += 1
        self.processed_instructions.extend(instructions)
        response: list[Instruction] = []
        if len(self.response_instructions) > self.response_index:
            response = self.response_instructions[self.response_index]
            self.response_index += 1
        return response

    def clear_processed_instructions(self) -> None:
        """Forget the instructions processed so far."""
        self.processed_instructions = []

    def clear_response_instructions(self) -> None:
        """Remove all canned responses."""
        self.response_instructions = []
        self.response_index = 0

    def clear_instructions(self) -> None:
        """Forget processed instructions and remove all canned responses."""
        self.clear_processed_instructions()
        self.clear_response_instructions()
