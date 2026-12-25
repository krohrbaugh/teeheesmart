"""Tests for Hex protocol instructions and TCP communication."""

import re
import socket
import time
from typing import cast

import pytest

from teeheesmart import DEFAULT_TIMEOUT_SEC
from teeheesmart._hex.io import (
    MAX_TIMEOUT_SEC,
    Codec,
    Command,
    ConnectionLostError,
    Instruction,
    TcpDevice,
    TcpEndpoint,
)

from .fakes import INVALID_TIMEOUTS, FakeClock, FakeSocket

# Supported command IDs and names, written out so that these tests don't depend on
# the enumeration being right
SUPPORTED_COMMANDS = [
    (1, "SWITCH_VIDEO"),
    (2, "MUTE_BUZZER"),
    (3, "LED_TIMEOUT_SECONDS"),
    (16, "QUERY_ACTIVE_INPUT"),
    (17, "CURRENT_ACTIVE_INPUT"),
]

# IDs at the limits and next to supported ones, and 129 (0x81), which is TESmart's
# auto input detection command
UNSUPPORTED_COMMAND_IDS = [0, 4, 15, 18, 129, 255]


class TestCommand:
    """Tests for `Command`."""

    def test_is_supported_returns_true_only_for_known_command_ids(self) -> None:
        """Every byte value, and one on either side, is recognized correctly."""
        expected = [cmd_id for cmd_id, _ in SUPPORTED_COMMANDS]

        result = [cmd_id for cmd_id in range(-1, 257) if Command.is_supported(cmd_id)]

        assert result == expected


class TestInstruction:
    """Tests for `Instruction`."""

    @pytest.mark.parametrize(("cmd_id", "name"), SUPPORTED_COMMANDS)
    def test_supported_command_has_its_id_and_name(
        self, cmd_id: int, name: str
    ) -> None:
        """A supported instruction has its command's ID and name."""
        result = Instruction(cmd_id)

        assert result.id == cmd_id
        assert result.name == name
        assert result.is_supported

    @pytest.mark.parametrize("cmd_id", UNSUPPORTED_COMMAND_IDS)
    def test_unsupported_command_keeps_id_and_has_placeholder_name(
        self, cmd_id: int
    ) -> None:
        """An unsupported instruction keeps its ID, but has no name of its own."""
        result = Instruction(cmd_id)

        assert result.id == cmd_id
        assert result.name == "UNSUPPORTED"
        assert not result.is_supported

    @pytest.mark.parametrize("cmd_id", [0, 254, 255])
    def test_accepts_command_id_that_fits_in_a_byte(self, cmd_id: int) -> None:
        """Command IDs at the limits are kept, although they aren't supported."""
        result = Instruction(cmd_id)

        assert result.id == cmd_id
        assert not result.is_supported

    @pytest.mark.parametrize("cmd_id", [-1, 256])
    def test_rejects_command_id_that_does_not_fit_in_a_byte(self, cmd_id: int) -> None:
        """An invalid command ID is reported on creation, not when encoding."""
        with pytest.raises(
            ValueError, match=rf"Command ID must be between 0 and 255.*: {cmd_id}$"
        ):
            Instruction(cmd_id)

    @pytest.mark.parametrize("data_value", [0, 254, 255])
    def test_accepts_data_value_that_fits_in_a_byte(self, data_value: int) -> None:
        """Data values at the limits are kept as is."""
        result = Instruction(Command.SWITCH_VIDEO, data_value)

        assert result.data_value == data_value

    @pytest.mark.parametrize("data_value", [-1, 256])
    def test_rejects_data_value_that_does_not_fit_in_a_byte(
        self, data_value: int
    ) -> None:
        """An invalid data value is reported on creation, not when encoding."""
        with pytest.raises(
            ValueError, match=rf"Data value must be between 0 and 255.*: {data_value}$"
        ):
            Instruction(Command.SWITCH_VIDEO, data_value)

    @pytest.mark.parametrize("cmd_id", [cmd_id for cmd_id, _ in SUPPORTED_COMMANDS])
    def test_frame_returns_list_of_data(self, cmd_id: int) -> None:
        """The frame wraps the command ID and data value in the header and footer."""
        instruction = Instruction(cmd_id, 5)

        result = instruction.frame

        assert result == [0xAA, 0xBB, 0x03, cmd_id, 5, 0xEE]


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

    @pytest.mark.parametrize(
        "data",
        [
            b"\xaa\xbb\x03\x01\x01\xee",
            b"\xaa\xbb\x03\x00\x01\xee",
            b"\xaa\xbb\x03\xfe\x01\xee",
            b"\xaa\xbb\x03\xff\x01\xee",
            b"\xaa\xbb\x03\x01\x00\xee",
            b"\xaa\xbb\x03\x01\xfe\xee",
            b"\xaa\xbb\x03\x01\xff\xee",
        ],
        ids=lambda data: data[3:5].hex(" "),
    )
    def test_decode_encode_returns_starting_value(self, data: bytes) -> None:
        """Decoding and then encoding gives back the same bytes."""
        cmd = Codec.decode(data)

        result = Codec.encode(cmd)

        assert result == data

    def test_encode_decode_returns_starting_value(self) -> None:
        """Encoding and then decoding gives back an equal instruction."""
        instruction = Instruction(Command.QUERY_ACTIVE_INPUT)
        req_bytes = Codec.encode(instruction)

        result = Codec.decode(req_bytes)

        assert result == instruction

    def test_decode_ignores_last_byte(self) -> None:
        """A real HSW-1601 ends replies differently from TESmart's documents."""
        expected = Instruction(Command.CURRENT_ACTIVE_INPUT, 15)

        result = Codec.decode(b"\xaa\xbb\x03\x11\x0f\x25")

        assert result == expected

    @pytest.mark.parametrize(
        "data",
        [
            b"\xab\xbb\x03\x11\x00\x16",
            b"\xaa\xbc\x03\x11\x00\x16",
            b"\xaa\xbb\x04\x11\x00\x16",
            b"\xaa\xbb\x03\x11\x00",
        ],
        ids=["first byte", "second byte", "third byte", "too short"],
    )
    def test_decode_raises_when_invalid(self, data: bytes) -> None:
        """Bytes with a wrong header or length are rejected."""
        with pytest.raises(ValueError, match="Not a Hex instruction"):
            Codec.decode(data)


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
        expected = 1337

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

        sut = TcpEndpoint(self._host, 1337, expected)

        assert sut.timeout_sec == expected

    def test_timeout_returns_default_when_none_provided(self) -> None:
        """A timeout of None means the default, as it does for the port."""
        sut = TcpEndpoint(self._host, 1337, None)

        assert sut.timeout_sec == DEFAULT_TIMEOUT_SEC

    def test_timeout_returns_default_when_elided(self) -> None:
        """Leaving out the timeout means the default timeout."""
        sut = TcpEndpoint(self._host, 1337)

        assert sut.timeout_sec == DEFAULT_TIMEOUT_SEC

    @pytest.mark.parametrize("timeout_sec", [0.001, 1, 3600.0, MAX_TIMEOUT_SEC])
    def test_accepts_timeout_in_range(self, timeout_sec: float) -> None:
        """Short, whole and long timeouts are used as given."""
        sut = TcpEndpoint(self._host, timeout_sec=timeout_sec)

        assert sut.timeout_sec == timeout_sec

    def test_sockets_accept_highest_timeout(self) -> None:
        """The limit is low enough that a socket never raises an OverflowError."""
        with socket.socket() as sut:
            sut.settimeout(MAX_TIMEOUT_SEC)

            assert sut.gettimeout() == MAX_TIMEOUT_SEC

    @pytest.mark.parametrize("timeout_sec", INVALID_TIMEOUTS)
    def test_rejects_invalid_timeout(self, timeout_sec: object) -> None:
        """A timeout that isn't a number in range is reported with its value."""
        with pytest.raises(
            ValueError,
            match=rf"number of seconds above 0.*: {re.escape(repr(timeout_sec))}$",
        ):
            TcpEndpoint(self._host, timeout_sec=cast("float", timeout_sec))


class TestTcpDevice:
    """Tests for `TcpDevice`."""

    def test_creates_connection_using_specified_endpoint_details(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The endpoint's timeout applies to connecting and to sending."""
        expected_host = "10.0.0.1"
        expected_port = 1337
        expected_timeout = 0.101
        captured_host: str | None = None
        captured_port: int | None = None
        captured_connect_timeout: float | None = None
        captured_send_timeout: float | None = None
        fake_socket = FakeSocket()

        def capture_create_connection(
            host_port_tuple: tuple[str, int], timeout: float | None = None
        ) -> FakeSocket:
            nonlocal captured_host, captured_port, captured_connect_timeout
            captured_host = host_port_tuple[0]
            captured_port = host_port_tuple[1]
            captured_connect_timeout = timeout
            return fake_socket

        def capture_sendall(_: bytes) -> None:
            nonlocal captured_send_timeout
            captured_send_timeout = fake_socket.timeout

        monkeypatch.setattr(socket, "create_connection", capture_create_connection)
        monkeypatch.setattr(fake_socket, "sendall", capture_sendall)
        endpoint = TcpEndpoint(expected_host, expected_port, expected_timeout)
        sut = TcpDevice(endpoint)

        sut.process(Instruction(Command.QUERY_ACTIVE_INPUT))

        assert captured_host == expected_host
        assert captured_port == expected_port
        assert captured_connect_timeout == expected_timeout
        assert captured_send_timeout == expected_timeout

    def test_process_sends_instruction(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The encoded instruction is sent to the device."""
        fake_socket = self.stub_socket(monkeypatch, FakeSocket())
        sut = self.create_device()

        sut.process(Instruction(Command.SWITCH_VIDEO, 2))

        assert fake_socket.request_bytes == [b"\xaa\xbb\x03\x01\x02\xee"]

    def test_process_returns_response(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The device's response is returned as an instruction."""
        self.stub_socket(monkeypatch, FakeSocket(b"\xaa\xbb\x03\x11\x05\x1b"))
        sut = self.create_device()

        result = sut.process(Instruction(Command.QUERY_ACTIVE_INPUT))

        assert result == Instruction(Command.CURRENT_ACTIVE_INPUT, 5)

    def test_process_joins_response_that_arrives_in_pieces(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A real HSW-1601 sends 4 bytes, and then the other 2."""
        self.stub_socket(monkeypatch, FakeSocket(b"\xaa\xbb\x03\x11", b"\x05\x1b"))
        sut = self.create_device()

        result = sut.process(Instruction(Command.QUERY_ACTIVE_INPUT))

        assert result == Instruction(Command.CURRENT_ACTIVE_INPUT, 5)

    @pytest.mark.parametrize(
        "received",
        [
            [b"\x00\x16\xaa\xbb\x03\x11", b"\x05\x1b"],
            [b"\x00\x16", b"\xaa\xbb\x03\x11", b"\x05\x1b"],
            [b"\x16\xaa", b"\xbb\x03\x11\x05\x1b"],
            [b"\xaa\xaa\xbb\x03\x11\x05", b"\x1b"],
            [b"\xaa\xbb\x04\x11\x00\x16", b"\xaa\xbb\x03\x11\x05\x1b"],
        ],
        ids=[
            "in one piece",
            "separate",
            "header in pieces",
            "looks like a header",
            "wrong header",
        ],
    )
    def test_process_skips_end_of_earlier_response(
        self, monkeypatch: pytest.MonkeyPatch, received: list[bytes]
    ) -> None:
        """A real HSW-1601 can send it to the next connection."""
        self.stub_socket(monkeypatch, FakeSocket(*received))
        sut = self.create_device()

        result = sut.process(Instruction(Command.QUERY_ACTIVE_INPUT))

        assert result == Instruction(Command.CURRENT_ACTIVE_INPUT, 5)

    @pytest.mark.parametrize(
        ("delays_sec", "expected_timeouts", "expected"),
        [
            ([0.25, 0.125], [0.5, 0.25], Instruction(Command.CURRENT_ACTIVE_INPUT, 5)),
            ([0.25, 0.125, 0.25], [0.5, 0.25, 0.125], None),
            ([0.25, 0.25, 0.125], [0.5, 0.25], None),
        ],
        ids=["in time", "too late", "deadline between pieces"],
    )
    def test_process_applies_timeout_to_whole_response(
        self,
        monkeypatch: pytest.MonkeyPatch,
        delays_sec: list[float],
        expected_timeouts: list[float],
        expected: Instruction | None,
    ) -> None:
        """Pieces share one timeout, even if each arrives quickly enough by itself."""
        clock = FakeClock()
        monkeypatch.setattr(time, "monotonic", clock.monotonic)
        fake_socket = self.stub_socket(monkeypatch, FakeSocket())
        response = b"\xaa\xbb\x03\x11\x05\x1b"
        piece_size = len(response) // len(delays_sec)
        pieces = [
            (delay_sec, response[i * piece_size : (i + 1) * piece_size])
            for i, delay_sec in enumerate(delays_sec)
        ]
        timeouts: list[float] = []

        def recv(_: int) -> bytes:
            assert fake_socket.timeout is not None
            timeouts.append(fake_socket.timeout)
            delay_sec, piece = pieces.pop(0)
            if delay_sec > fake_socket.timeout:
                clock.advance(fake_socket.timeout)
                raise TimeoutError
            clock.advance(delay_sec)
            return piece

        monkeypatch.setattr(fake_socket, "recv", recv)
        sut = TcpDevice(TcpEndpoint("localhost", timeout_sec=0.5))

        result = sut.process(Instruction(Command.QUERY_ACTIVE_INPUT))

        assert result == expected
        assert timeouts == expected_timeouts
        assert fake_socket.was_closed

    @pytest.mark.parametrize(
        "received",
        [
            [],
            [b"\xaa\xbb\x03\x11"],
            [b"\xaa\xbb\x04\x11\x05\x1b"],
            [b"\x05\x1b"],
        ],
        ids=["silence", "partial", "wrong header", "only leftovers"],
    )
    def test_process_returns_none_without_valid_response(
        self, monkeypatch: pytest.MonkeyPatch, received: list[bytes]
    ) -> None:
        """The caller decides whether a missing response is a failure."""
        fake_socket = self.stub_socket(monkeypatch, FakeSocket(*received))
        sut = self.create_device()

        result = sut.process(Instruction(Command.QUERY_ACTIVE_INPUT))

        assert result is None
        assert fake_socket.was_closed

    @pytest.mark.parametrize(
        "fake_socket",
        [
            FakeSocket(send_error=BrokenPipeError()),
            FakeSocket(send_error=TimeoutError()),
            FakeSocket(ConnectionResetError()),
            FakeSocket(b""),
            FakeSocket(b"\xaa\xbb\x03\x11", b""),
        ],
        ids=[
            "sending fails",
            "sending times out",
            "reset",
            "closed",
            "closed partway through response",
        ],
    )
    def test_process_raises_when_connection_is_lost(
        self, monkeypatch: pytest.MonkeyPatch, fake_socket: FakeSocket
    ) -> None:
        """Losing the connection is an error, unlike silence."""
        self.stub_socket(monkeypatch, fake_socket)
        sut = self.create_device()

        with pytest.raises(ConnectionLostError, match="Lost connection to localhost"):
            sut.process(Instruction(Command.MUTE_BUZZER, 0))

        assert fake_socket.was_closed

    @pytest.mark.parametrize(
        ("timeout_sec", "wait_sec"), [(0.2, 0.04), (0.25, 0.05), (0.5, 0.1)]
    )
    def test_send_waits_for_part_of_the_timeout(
        self, monkeypatch: pytest.MonkeyPatch, timeout_sec: float, wait_sec: float
    ) -> None:
        """The full timeout only applies until the instruction is sent."""
        fake_socket = FakeSocket()
        timeouts: dict[str, float | None] = {}

        def create_connection(_: object, timeout: float | None) -> FakeSocket:
            timeouts["connect"] = timeout
            return fake_socket

        def sendall(data: bytes) -> None:
            timeouts["send"] = fake_socket.timeout
            fake_socket.request_bytes.append(data)

        def recv(_: int) -> bytes:
            timeouts["wait"] = fake_socket.timeout
            raise TimeoutError

        monkeypatch.setattr(socket, "create_connection", create_connection)
        monkeypatch.setattr(fake_socket, "sendall", sendall)
        monkeypatch.setattr(fake_socket, "recv", recv)
        sut = TcpDevice(TcpEndpoint("localhost", timeout_sec=timeout_sec))

        sut.send(Instruction(Command.MUTE_BUZZER, 0))

        assert timeouts == {
            "connect": timeout_sec,
            "send": timeout_sec,
            "wait": pytest.approx(wait_sec),
        }
        assert fake_socket.request_bytes == [b"\xaa\xbb\x03\x02\x00\xee"]
        assert fake_socket.was_closed

    def test_send_ignores_unexpected_response(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A response isn't expected, but shows that the instruction arrived."""
        fake_socket = self.stub_socket(
            monkeypatch, FakeSocket(FakeSocket.FAKE_INSTRUCTION_BYTES)
        )
        sut = self.create_device()

        sut.send(Instruction(Command.MUTE_BUZZER, 0))

        assert fake_socket.was_closed

    @pytest.mark.parametrize(
        "fake_socket",
        [
            FakeSocket(send_error=BrokenPipeError()),
            FakeSocket(send_error=TimeoutError()),
            FakeSocket(ConnectionResetError()),
            FakeSocket(b""),
        ],
        ids=["sending fails", "sending times out", "reset", "closed"],
    )
    def test_send_raises_when_connection_is_lost(
        self, monkeypatch: pytest.MonkeyPatch, fake_socket: FakeSocket
    ) -> None:
        """Losing the connection while sending or waiting is an error."""
        self.stub_socket(monkeypatch, fake_socket)
        sut = self.create_device()

        with pytest.raises(ConnectionLostError, match="Lost connection to localhost"):
            sut.send(Instruction(Command.MUTE_BUZZER, 0))

        assert fake_socket.was_closed

    @pytest.mark.parametrize("timeout_count", [1, 2])
    def test_process_connects_again_after_timeout(
        self, monkeypatch: pytest.MonkeyPatch, timeout_count: int
    ) -> None:
        """A switch that misses a connection usually accepts the next one."""
        fake_socket = FakeSocket(FakeSocket.FAKE_INSTRUCTION_BYTES)
        connect_timeouts = self.stub_connecting(
            monkeypatch, *[TimeoutError()] * timeout_count, fake_socket
        )
        sut = TcpDevice(TcpEndpoint("localhost", timeout_sec=0.5))

        assert sut.process(Instruction(Command.QUERY_ACTIVE_INPUT)) is not None

        assert connect_timeouts == [0.5] * (timeout_count + 1)
        assert len(fake_socket.request_bytes) == 1

    def test_send_connects_again_after_timeout(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Settings are sent once, on the connection that the switch accepts."""
        fake_socket = FakeSocket()
        self.stub_connecting(monkeypatch, TimeoutError(), fake_socket)
        sut = self.create_device()

        sut.send(Instruction(Command.MUTE_BUZZER, 0))

        assert len(fake_socket.request_bytes) == 1

    def test_process_raises_when_connecting_keeps_timing_out(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A switch that can't be reached is reported after the third attempt."""
        connect_timeouts = self.stub_connecting(
            monkeypatch, *[TimeoutError()] * 3, FakeSocket()
        )
        sut = self.create_device()

        with pytest.raises(TimeoutError):
            sut.process(Instruction(Command.QUERY_ACTIVE_INPUT))

        assert connect_timeouts == [DEFAULT_TIMEOUT_SEC] * 3

    @pytest.mark.parametrize("error", [ConnectionRefusedError(), socket.gaierror()])
    def test_process_does_not_retry_other_errors_when_connecting(
        self, monkeypatch: pytest.MonkeyPatch, error: OSError
    ) -> None:
        """Only a timeout is worth another attempt. Other errors are raised as is."""
        connect_timeouts = self.stub_connecting(monkeypatch, error, FakeSocket())
        sut = self.create_device()

        with pytest.raises(type(error)):
            sut.process(Instruction(Command.QUERY_ACTIVE_INPUT))

        assert len(connect_timeouts) == 1

    def test_process_does_not_hide_unexpected_errors(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """An error that isn't about communication is raised as is."""
        fake_socket = self.stub_socket(monkeypatch, FakeSocket())

        def fail(_: int) -> bytes:
            msg = "bug"
            raise RuntimeError(msg)

        monkeypatch.setattr(fake_socket, "recv", fail)
        sut = self.create_device()

        with pytest.raises(RuntimeError, match="bug"):
            sut.process(Instruction(Command.QUERY_ACTIVE_INPUT))

        assert fake_socket.was_closed

    def test_process_closes_connection_when_complete(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The connection is closed after the response is received."""
        fake_socket = self.stub_socket(
            monkeypatch, FakeSocket(FakeSocket.FAKE_INSTRUCTION_BYTES)
        )
        sut = self.create_device()

        sut.process(Instruction(Command.QUERY_ACTIVE_INPUT))

        assert fake_socket.was_closed

    def stub_socket(
        self, patch: pytest.MonkeyPatch, fake_socket: FakeSocket
    ) -> FakeSocket:
        """Replace new connections with the fake socket, and return it."""

        def create_connection(*_: object, **__: object) -> FakeSocket:
            return fake_socket

        patch.setattr(socket, "create_connection", create_connection)
        return fake_socket

    def stub_connecting(
        self, patch: pytest.MonkeyPatch, *results: FakeSocket | OSError
    ) -> list[float | None]:
        """
        Return or raise the results, in order, when connecting.

        Returns the list that each attempt adds its timeout to.
        """
        remaining = list(results)
        timeouts: list[float | None] = []

        def create_connection(_: object, timeout: float | None) -> FakeSocket:
            timeouts.append(timeout)
            result = remaining.pop(0)
            if isinstance(result, OSError):
                raise result
            return result

        patch.setattr(socket, "create_connection", create_connection)
        return timeouts

    def create_device(self) -> TcpDevice:
        """Return a device whose endpoint is localhost."""
        return TcpDevice(TcpEndpoint("localhost"))
