from typing import override

from teeheesmart.hex.io import Instruction, TcpDevice, TcpEndpoint


#
# Fakes
#
class FakeSocket:
    FAKE_INSTRUCTION_BYTES = b"\xaa\xbb\x03\x11\x00\xee"

    def __init__(self) -> None:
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
        self.send_count += 1
        self.request_bytes.append(data)

    def recv(self, bufsize: int) -> bytes:
        self.recv_count += 1
        self.response_buffer_size = bufsize
        if self.should_timeout:
            raise TimeoutError
        return self.response_bytes

    def settimeout(self, value: float | None) -> None:
        self.timeout = value

    def close(self) -> None:
        self.close_count += 1
        self.was_closed = True


class FakeDevice(TcpDevice):
    def __init__(self) -> None:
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
        self.processed_instructions = []

    def clear_response_instructions(self) -> None:
        self.response_instructions = []
        self.response_index = 0

    def clear_instructions(self) -> None:
        self.clear_processed_instructions()
        self.clear_response_instructions()
