"""Hex protocol instructions, and the TCP connection that carries them."""

import contextlib
import socket
import threading
import time
from enum import IntEnum, unique
from typing import TYPE_CHECKING, override

from teeheesmart._constants import LOGGER
from teeheesmart._media_switch import DEFAULT_TIMEOUT_SEC

if TYPE_CHECKING:
    from collections.abc import Generator


@unique
class Command(IntEnum):
    """Enumerates the supported Hex commands."""

    # Command documentation:
    # https://support.tesmart.com/hc/en-us/article_attachments/27716605047961
    SWITCH_VIDEO = 1
    MUTE_BUZZER = 2
    LED_TIMEOUT_SECONDS = 3
    QUERY_ACTIVE_INPUT = 16
    CURRENT_ACTIVE_INPUT = 17

    @classmethod
    def is_supported(cls, cmd_id: int) -> bool:
        """Return whether the command ID is one that the library supports."""
        return cmd_id in cls


# Command IDs and data values are each sent as one byte. TESmart's documents don't
# reserve any value, so this allows them all. `MediaSwitch` checks what each command
# accepts.
_BYTE_RANGE: range = range(256)


def _validated_byte(field: str, value: int) -> int:
    if value not in _BYTE_RANGE:
        msg = (
            f"{field} must be between {_BYTE_RANGE[0]} and {_BYTE_RANGE[-1]}, "
            f"inclusive. Received: {value}"
        )
        raise ValueError(msg)
    return value


class Instruction:
    """Encapsulates a fully-formed Hex instruction."""

    # Default name for unsupported/unrecognized commands
    UNSUPPORTED_COMMAND_NAME: str = "UNSUPPORTED"

    # First bytes of every instruction, sent or received
    HEADER: bytes = b"\xaa\xbb\x03"

    # Hex uses 6-byte instructions
    SIZE_BYTES: int = 6

    def __init__(self, cmd: int, data_value: int | None = None) -> None:
        """
        Create instruction from a command ID and its data value.

        Command IDs that the library doesn't support are accepted, so that any
        response from the device can be represented.

        Args:
          cmd (int): Command ID, from 0 to 255.
          data_value (int | None): Value to send with the command, from 0 to 255.
            Default: None, which means 0.

        Raises:
          ValueError: The command ID or data value doesn't fit in one byte.

        """
        cmd = _validated_byte("Command ID", cmd)
        self._command = Command(cmd) if Command.is_supported(cmd) else None
        self._id = cmd if self._command is None else self._command.value
        self._data_value = _validated_byte(
            "Data value", 0 if data_value is None else data_value
        )

    @property
    def id(self) -> int:
        """Command ID."""
        return self._id

    @property
    def name(self) -> str:
        """Command name, or `UNSUPPORTED_COMMAND_NAME` if it isn't supported."""
        if self._command is not None:
            return self._command.name
        return Instruction.UNSUPPORTED_COMMAND_NAME

    @property
    def data_value(self) -> int:
        """Value sent with the command."""
        return self._data_value

    @property
    def is_supported(self) -> bool:
        """Whether the library supports the command."""
        return self._command is not None

    @property
    def frame(self) -> list[int]:
        """Instruction as the list of byte values sent over the wire."""
        return [*self.HEADER, self.id, self.data_value, 0xEE]

    @override
    def __str__(self) -> str:
        """Return a readable description of the instruction."""
        return (
            f"<Instruction id: {self.id} name: {self.name} "
            f"data_value: {self.data_value}>"
        )

    @override
    def __repr__(self) -> str:
        """Return a compact description of the instruction for debugging."""
        return f"Instruction<{self.name}>({self.id}, {self.data_value})"

    @override
    def __eq__(self, other: object) -> bool:
        """Return whether both instructions have the same command and value."""
        if not isinstance(other, Instruction):
            return NotImplemented
        return self.frame == other.frame

    @override
    def __hash__(self) -> int:
        """Return a hash that matches equality."""
        return hash((self.id, self.data_value))


class Codec:
    """Bidirectionally converts between Instruction and bytes."""

    @classmethod
    def encode(cls, instruction: Instruction) -> bytes:
        """Convert an instruction to the bytes to send."""
        return bytes(cls._encode_message(instruction))

    @classmethod
    def decode(cls, data: bytes) -> Instruction:
        """
        Convert received bytes to an instruction.

        The last byte isn't checked. TESmart documents it as 0xEE, but real
        switches send other values.

        Raises:
          ValueError: The bytes aren't a valid instruction.

        """
        return Instruction(*cls._decode_message(data))

    @classmethod
    def _encode_message(cls, instruction: Instruction) -> list[int]:
        return instruction.frame

    @classmethod
    def _decode_message(cls, data: bytes) -> list[int]:
        if len(data) != Instruction.SIZE_BYTES or not data.startswith(
            Instruction.HEADER
        ):
            msg = f"Not a Hex instruction: {data.hex(' ')}"
            raise ValueError(msg)
        _, _, _, cmd_id, data_value, _ = data
        return [cmd_id, data_value]


# Highest timeout that is accepted, since sockets raise an `OverflowError` if it's too
# high. Python has no constant for their limit. This one is for locks, and is just below
# it on Linux and macOS (292 years), and well below it on Windows (49 days).
MAX_TIMEOUT_SEC: float = threading.TIMEOUT_MAX


def _is_valid_timeout(value: object) -> bool:
    """
    Return whether the value is a number above 0 that sockets accept as a timeout.

    Callers without type checking can pass anything. Booleans are integers in
    Python, so type checkers accept them, but `True` doesn't mean 1 second.
    """
    return (
        isinstance(value, int | float)
        and not isinstance(value, bool)
        and 0 < value <= MAX_TIMEOUT_SEC
    )


class TcpEndpoint:
    """Hex Protocol TCP endpoint location details."""

    DEFAULT_PORT: int = 5000

    def __init__(
        self,
        host: str,
        port: int | None = None,
        timeout_sec: float | None = None,
    ) -> None:
        """
        Create endpoint for the device at the specified host.

        Args:
          host (str): Host name or IP address of the device.
          port (int | None): TCP port. Default: None, which uses `DEFAULT_PORT`.
          timeout_sec (float | None): Timeout, in seconds, for each attempt to
            connect and for each response. Default: None, which uses
            `DEFAULT_TIMEOUT_SEC`.

        Raises:
          ValueError: The timeout isn't a number above 0, or is higher than
            `MAX_TIMEOUT_SEC`.

        """
        if timeout_sec is not None and not _is_valid_timeout(timeout_sec):
            msg = (
                "Timeout must be a number of seconds above 0, and at most "
                f"{MAX_TIMEOUT_SEC:.0f}. Received: {timeout_sec!r}"
            )
            raise ValueError(msg)
        self._host = host
        if port is None:
            self._port = TcpEndpoint.DEFAULT_PORT
        else:
            self._port = port
        if timeout_sec is None:
            self._timeout_sec = DEFAULT_TIMEOUT_SEC
        else:
            self._timeout_sec = timeout_sec

    @property
    def host(self) -> str:
        """Host name or IP address of the device."""
        return self._host

    @property
    def port(self) -> int:
        """TCP port of the device."""
        return self._port

    @property
    def timeout_sec(self) -> float:
        """Timeout, in seconds, for each attempt to connect and each response."""
        return self._timeout_sec


class ConnectionLostError(ConnectionError):
    """The connection to the device failed after it was opened."""


class TcpDevice:
    """
    Manages TCP I/O for a specific Hex Protocol-based device.

    Each call uses its own connection, so a late response can't be mistaken for
    the response to a later instruction.
    """

    # Part of the timeout to keep the connection open for after sending an
    # instruction that the device never responds to. It's how a lost connection is
    # noticed, since sending succeeds before the device has received anything.
    SEND_WAIT_RATIO: float = 0.2

    # A real HSW-1601 occasionally doesn't accept a connection in time, but does accept
    # the next one
    CONNECT_ATTEMPTS: int = 3

    def __init__(
        self,
        endpoint: TcpEndpoint,
    ) -> None:
        """Create device that is reached at the specified endpoint."""
        self._endpoint = endpoint

    def process(self, instruction: Instruction) -> Instruction | None:
        """
        Send an instruction to the device and return its response.

        Returns:
          Instruction | None: The device's response, or None if it didn't send a
            valid one in time. That isn't always a failure: the device never
            responds to a request for an input it doesn't have.

        Raises:
          ConnectionLostError: The connection failed after it was opened.
          OSError: Connecting to the device failed, or timed out
            `CONNECT_ATTEMPTS` times.

        """
        with self._connection_for(instruction) as conn:
            conn.sendall(Codec.encode(instruction))
            data = self._receive(conn)

        if data is None:
            LOGGER.debug("No response to %s", instruction)
            return None
        return Codec.decode(data)

    def send(self, instruction: Instruction) -> None:
        """
        Send an instruction that the device never responds to, such as a setting.

        This waits for `SEND_WAIT_RATIO` of the endpoint's timeout after sending.
        No error doesn't mean that the device applied the instruction.

        Raises:
          ConnectionLostError: The connection failed while sending, or during the
            wait. A later failure isn't noticed.
          OSError: Connecting to the device failed, or timed out
            `CONNECT_ATTEMPTS` times.

        """
        with self._connection_for(instruction) as conn:
            conn.sendall(Codec.encode(instruction))
            conn.settimeout(self._endpoint.timeout_sec * self.SEND_WAIT_RATIO)
            with contextlib.suppress(TimeoutError):
                self._receive_chunk(conn, Instruction.SIZE_BYTES)

    @contextlib.contextmanager
    def _connection_for(self, instruction: Instruction) -> Generator[socket.socket]:
        """Open a connection, and raise a `ConnectionLostError` if it then fails."""
        with contextlib.closing(self._create_connection()) as conn:
            try:
                yield conn
            except OSError as ex:
                msg = (
                    f"Lost connection to {self._endpoint.host}:{self._endpoint.port} "
                    f"while sending {instruction.name}: {ex}"
                )
                raise ConnectionLostError(msg) from ex

    def _create_connection(self) -> socket.socket:
        """Connect, trying again only after a timeout. Nothing has been sent yet."""
        for _ in range(self.CONNECT_ATTEMPTS - 1):
            try:
                return self._connect_once()
            except TimeoutError:
                LOGGER.debug("Connecting to %s timed out", self._endpoint.host)
        return self._connect_once()

    def _connect_once(self) -> socket.socket:
        conn = socket.create_connection(
            (self._endpoint.host, self._endpoint.port),
            timeout=self._endpoint.timeout_sec,
        )
        conn.settimeout(self._endpoint.timeout_sec)
        return conn

    def _receive(self, conn: socket.socket) -> bytes | None:
        """Return a response with a valid header, or None if none arrives in time."""
        # Responses can arrive in pieces, which share one timeout
        deadline = time.monotonic() + self._endpoint.timeout_sec
        data = b""
        while len(data) < Instruction.SIZE_BYTES:
            remaining_sec = deadline - time.monotonic()
            # A socket timeout of 0 would mean not waiting, rather than timing out
            if remaining_sec <= 0:
                return None
            conn.settimeout(remaining_sec)
            try:
                data += self._receive_chunk(conn, Instruction.SIZE_BYTES - len(data))
            except TimeoutError:
                return None
            data = self._skip_leftovers(data)
        return data

    @staticmethod
    def _skip_leftovers(data: bytes) -> bytes:
        """
        Drop bytes from the front until the rest can be the start of a response.

        A real HSW-1601 can send the end of a late response to the next connection.
        """
        start = 0
        while not data.startswith(Instruction.HEADER[: len(data) - start], start):
            start += 1
        if start:
            LOGGER.debug("Skipped leftover bytes: %s", data[:start].hex(" "))
        return data[start:]

    @staticmethod
    def _receive_chunk(conn: socket.socket, max_bytes: int) -> bytes:
        """Return the next bytes to arrive, or raise if the device disconnects."""
        chunk = conn.recv(max_bytes)
        if not chunk:
            msg = "the device closed the connection"
            raise ConnectionAbortedError(msg)
        return chunk
