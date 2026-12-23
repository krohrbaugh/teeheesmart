"""Tests for Hex protocol instructions and TCP communication."""

import logging
import random
import socket

import pytest

from teeheesmart.hex.io import (
    _VALID_RANGE,
    Codec,
    Command,
    Instruction,
    TcpDevice,
    TcpEndpoint,
)

from .fakes import FakeSocket


class TestCommand:
    """Tests for `Command`."""

    def test_is_supported_returns_true_for_known_command_id(self) -> None:
        """A command in the enumeration is supported."""
        valid_cmd = gen_valid_cmd()

        result = Command.is_supported(valid_cmd)

        assert result is True

    def test_is_supported_returns_false_for_unknown_command_id(self) -> None:
        """An ID outside the enumeration is not supported."""
        invalid_cmd_id = gen_invalid_cmd_id()

        result = Command.is_supported(invalid_cmd_id)

        assert result is False


class TestInstruction:
    """Tests for `Instruction`."""

    def test_name_returns_command_name_for_supported_commands(self) -> None:
        """A supported instruction is named after its command."""
        valid_cmd = gen_valid_cmd()

        result = Instruction(valid_cmd)

        assert result.name == valid_cmd.name

    def test_name_returns_unsupported_for_unsupported_commands(self) -> None:
        """An unsupported instruction has a placeholder name."""
        invalid_cmd_id = gen_invalid_cmd_id()

        result = Instruction(invalid_cmd_id)

        assert result.name == Instruction.UNSUPPORTED_COMMAND_NAME

    def test_id_returns_command_id_for_supported_commands(self) -> None:
        """A supported instruction has its command's ID."""
        valid_cmd = gen_valid_cmd()

        result = Instruction(valid_cmd)

        assert result.id == valid_cmd.value

    def test_id_returns_unsupported_command_id_for_unsupported_commands(self) -> None:
        """An unsupported instruction keeps the ID it was created with."""
        invalid_cmd_id = gen_invalid_cmd_id()

        result = Instruction(invalid_cmd_id)

        assert result.id == invalid_cmd_id

    def test_data_value_returns_value_when_valid(self) -> None:
        """A data value in the valid range is kept as is."""
        valid_cmd = gen_valid_cmd()
        data_value = gen_valid_io_value()

        result = Instruction(valid_cmd, data_value)

        assert result.data_value == data_value

    def test_data_value_raises_exception_when_invalid(self) -> None:
        """A data value above the valid range is rejected."""
        valid_cmd = gen_valid_cmd()
        data_value = gen_invalid_io_value()

        with pytest.raises(ValueError, match="Valid values are between"):
            Instruction(valid_cmd, data_value)

    def test_frame_returns_list_of_data(self) -> None:
        """The frame wraps the command ID and data value in the header and footer."""
        valid_cmd = gen_valid_cmd()
        data_value = gen_valid_io_value()
        expected = [0xAA, 0xBB, 0x03, valid_cmd, data_value, 0xEE]
        instruction = Instruction(valid_cmd, data_value)

        result = instruction.frame

        assert result == expected


class TestCodec:
    """Tests for `Codec`."""

    def test_encode_generates_valid_bytes(self) -> None:
        """An instruction is encoded as its six-byte frame."""
        expected = b"\xaa\xbb\x03\x10\x00\xee"
        cmd = Instruction(Command.QUERY_ACTIVE_INPUT)

        result = Codec.encode(cmd)

        assert result == expected

    def test_decode_hydrates_from_bytes(self) -> None:
        """The command ID and data value are read from a frame."""
        req_bytes = b"\xaa\xbb\x03\x11\x03\xee"
        expected = Instruction(Command.CURRENT_ACTIVE_INPUT, 3)

        result = Codec.decode(req_bytes)

        assert result == expected

    def test_decode_encode_returns_starting_value(self) -> None:
        """Decoding and then encoding gives back the same bytes."""
        data = b"\xaa\xbb\x03\x01\x01\xee"
        cmd = Codec.decode(data)

        result = Codec.encode(cmd)

        assert result == data

    def test_encode_decode_returns_starting_value(self) -> None:
        """Encoding and then decoding gives back an equal instruction."""
        instruction = Instruction(Command.QUERY_ACTIVE_INPUT)
        req_bytes = Codec.encode(instruction)

        result = Codec.decode(req_bytes)

        assert result == instruction


class TestTcpEndpoint:
    """Tests for `TcpEndpoint`."""

    _host = "localhost"

    def test_host_returns_specified_value(self) -> None:
        """The host is kept as given."""
        expected = self._host

        sut = TcpEndpoint(expected)

        assert sut.host == expected

    def test_port_returns_specified_value_when_provided(self) -> None:
        """A given port replaces the default."""
        expected = gen_port()

        sut = TcpEndpoint(self._host, expected)

        assert sut.port == expected

    def test_port_returns_default_value_when_not_provided(self) -> None:
        """A port of None means the default port."""
        port = None

        sut = TcpEndpoint(self._host, port)

        assert sut.port == TcpEndpoint.DEFAULT_PORT

    def test_timeout_returns_specified_value_when_provided(self) -> None:
        """A given timeout replaces the default."""
        expected = 0.5

        sut = TcpEndpoint(self._host, gen_port(), expected)

        assert sut.timeout_sec == expected

    def test_timeout_returns_none_when_none_provided(self) -> None:
        """A timeout of None is kept, rather than replaced by the default."""
        sut = TcpEndpoint(self._host, gen_port(), None)

        assert sut.timeout_sec is None

    def test_timeout_returns_default_when_elided(self) -> None:
        """Leaving out the timeout means the default timeout."""
        sut = TcpEndpoint(self._host, gen_port())

        assert sut.timeout_sec == TcpEndpoint.DEFAULT_TIMEOUT_SEC


class TestTcpDevice:
    """Tests for `TcpDevice`."""

    def test_creates_connection_using_specified_endpoint_details(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The endpoint's timeout applies to connecting and to later socket calls."""
        expected_host = "10.0.0.1"
        expected_port = 1337
        expected_timeout = 0.101
        captured_host: str | None = None
        captured_port: int | None = None
        captured_connect_timeout: float | None = None
        fake_socket = FakeSocket()

        def capture_create_connection(
            host_port_tuple: tuple[str, int], timeout: float | None = None
        ) -> FakeSocket:
            nonlocal captured_host, captured_port, captured_connect_timeout
            captured_host = host_port_tuple[0]
            captured_port = host_port_tuple[1]
            captured_connect_timeout = timeout
            return fake_socket

        monkeypatch.setattr(socket, "create_connection", capture_create_connection)
        endpoint = TcpEndpoint(expected_host, expected_port, expected_timeout)
        sut = TcpDevice(endpoint)

        sut.process(Instruction(Command.QUERY_ACTIVE_INPUT))

        assert captured_host == expected_host
        assert captured_port == expected_port
        assert captured_connect_timeout == expected_timeout
        assert fake_socket.timeout == expected_timeout

    def test_process_dispatches_single_instruction(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A single instruction doesn't need to be in a list."""
        instruction = Instruction(Command.QUERY_ACTIVE_INPUT)
        expected_bytes = Codec.encode(instruction)
        fake_socket = self.stub_socket(monkeypatch)
        sut = self.create_device()

        sut.process(instruction)

        assert fake_socket.request_bytes[0] == expected_bytes

    def test_process_dispatches_multiple_instruction(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Instructions are sent one at a time, in order."""
        instruction1 = Instruction(Command.QUERY_ACTIVE_INPUT)
        expected_bytes1 = Codec.encode(instruction1)
        instruction2 = Instruction(Command.SWITCH_VIDEO, 1)
        expected_bytes2 = Codec.encode(instruction2)
        instruction3 = Instruction(Command.MUTE_BUZZER, data_value=True)
        expected_bytes3 = Codec.encode(instruction3)
        instructions = [instruction1, instruction2, instruction3]
        fake_socket = self.stub_socket(monkeypatch)
        sut = self.create_device()

        sut.process(instructions)

        assert fake_socket.send_count == len(instructions)
        assert fake_socket.request_bytes[0] == expected_bytes1
        assert fake_socket.request_bytes[1] == expected_bytes2
        assert fake_socket.request_bytes[2] == expected_bytes3

    def test_process_continues_without_erroring_when_no_response_received(
        self, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A timeout is logged, and the remaining instructions are still sent."""
        caplog.set_level(logging.INFO)
        instruction1 = Instruction(Command.QUERY_ACTIVE_INPUT)
        instruction2 = Instruction(Command.SWITCH_VIDEO)
        instruction3 = Instruction(Command.MUTE_BUZZER, data_value=True)
        instructions = [instruction1, instruction2, instruction3]
        fake_socket = self.stub_socket(monkeypatch)
        fake_socket.should_timeout = True
        sut = self.create_device()

        result = sut.process(instructions)

        assert "Timed out" in caplog.text
        assert fake_socket.send_count == len(instructions)
        assert len(result) == 0

    def test_process_returns_response_instructions(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The device's response is returned as an instruction."""
        response_bytes = b"\xaa\xbb\x03\x11\x05\xee"
        instruction = Instruction(Command.QUERY_ACTIVE_INPUT)
        expected_results = [
            Instruction(Command.CURRENT_ACTIVE_INPUT, 5),
        ]
        fake_socket = self.stub_socket(monkeypatch)
        fake_socket.response_bytes = response_bytes
        sut = self.create_device()

        results = sut.process(instruction)

        assert results == expected_results

    def test_process_closes_connection_when_complete(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The connection is closed after the instructions are sent."""
        instruction = Instruction(Command.QUERY_ACTIVE_INPUT)
        fake_socket = self.stub_socket(monkeypatch)
        sut = self.create_device()

        sut.process(instruction)

        assert fake_socket.was_closed

    def stub_socket(self, patch: pytest.MonkeyPatch) -> FakeSocket:
        """Replace new connections with a fake socket, and return it."""
        fake_socket = FakeSocket()

        def create_connection(*_: object, **__: object) -> FakeSocket:
            return fake_socket

        patch.setattr(socket, "create_connection", create_connection)
        return fake_socket

    def create_device(self) -> TcpDevice:
        """Return a device whose endpoint is localhost."""
        return TcpDevice(TcpEndpoint("localhost"))


#
# Helpers
#
def gen_invalid_cmd_id() -> int:
    """Return a random command ID that isn't supported."""
    return random.randrange(64, 128)


def gen_valid_cmd() -> Command:
    """Return a random supported command."""
    return random.choice(list(Command))


def gen_valid_io_value() -> int:
    """Return a random data value in the valid range."""
    return random.choice(_VALID_RANGE)


def gen_invalid_io_value() -> int:
    """Return a random data value above the valid range."""
    max_valid = _VALID_RANGE.stop
    return random.randrange(max_valid, max_valid + 100)


def gen_port() -> int:
    """Return a random port from the dynamic range."""
    return random.randrange(49152, 65535)
