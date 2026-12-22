"""Hex protocol instructions, and the TCP connection that carries them."""

import itertools
import socket
from enum import IntEnum, unique
from typing import override

from teeheesmart.constants import LOGGER


@unique
class Command(IntEnum):
    """Enumerates the supported Hex commands."""

    # Command documentation:
    # https://support.tesmart.com/hc/en-us/article_attachments/27716605047961
    NULL_RESPONSE = 0
    SWITCH_VIDEO = 1
    MUTE_BUZZER = 2
    LED_TIMEOUT_SECONDS = 3
    QUERY_ACTIVE_INPUT = 16
    CURRENT_ACTIVE_INPUT = 17
    ENABLE_INPUT_DETECTION = 129

    @classmethod
    def is_supported(cls, cmd_id: int) -> bool:
        """Return whether the command ID is one that the library supports."""
        return cmd_id in cls


# Validation rules: limit I/O values to one byte
_VALUE_MIN = 0
_VALUE_MAX = 255  # Only 8 bits available for data transport
_VALID_RANGE: range = range(_VALUE_MIN, _VALUE_MAX)


def _validated_value(maybe_value: int | None, default_value: int = 0) -> int:
    if maybe_value is None:
        return default_value
    if maybe_value not in _VALID_RANGE:
        msg = (
            f"Valid values are between {_VALUE_MIN} and {_VALUE_MAX - 1}, "
            f"inclusive. Received: {maybe_value}"
        )
        raise ValueError(msg)
    return maybe_value


class Instruction:
    """Encapsulates a fully-formed Hex instruction."""

    # Default name for unsupported/unrecognized commands
    UNSUPPORTED_COMMAND_NAME: str = "UNSUPPORTED"

    # Hex uses 6-byte instructions
    SIZE_BYTES: int = 6

    def __init__(self, cmd: int, data_value: int | None = None) -> None:
        """
        Create instruction from a command ID and its data value.

        Command IDs that the library doesn't support are accepted, so that any
        response from the device can be represented.
        """
        self._command = Command(cmd) if Command.is_supported(cmd) else None
        self._id = cmd if self._command is None else self._command.value
        self._data_value = _validated_value(data_value)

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
        return [0xAA, 0xBB, 0x03, self.id, self.data_value, 0xEE]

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
        """Convert received bytes to an instruction."""
        return Instruction(*cls._decode_message(data))

    @classmethod
    def _encode_message(cls, instruction: Instruction) -> list[int]:
        return instruction.frame

    @classmethod
    def _decode_message(cls, data: bytes) -> list[int]:
        _, _, _, cmd_id, data_value, _ = data
        return [cmd_id, data_value]


class TcpEndpoint:
    """Hex Protocol TCP endpoint location details."""

    DEFAULT_PORT: int = 5000
    DEFAULT_TIMEOUT_SEC: float = 0.250

    def __init__(
        self,
        host: str,
        port: int | None = None,
        timeout_sec: float | None = DEFAULT_TIMEOUT_SEC,
    ) -> None:
        """
        Create endpoint for the device at the specified host.

        Args:
          host (str): Host name or IP address of the device.
          port (int | None): TCP port. Default: None, which uses `DEFAULT_PORT`.
          timeout_sec (float | None): Timeout, in seconds, for connecting and for
            each response. None waits indefinitely.

        """
        self._host = host
        if port is None:
            self._port = TcpEndpoint.DEFAULT_PORT
        else:
            self._port = port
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
    def timeout_sec(self) -> float | None:
        """Timeout, in seconds, or None to wait indefinitely."""
        return self._timeout_sec


class TcpDevice:
    """Manages TCP I/O for a specific Hex Protocol-based device."""

    def __init__(
        self,
        endpoint: TcpEndpoint,
    ) -> None:
        """Create device that is reached at the specified endpoint."""
        self._endpoint = endpoint

    def process(
        self, instructions: list[Instruction] | Instruction
    ) -> list[Instruction]:
        """Send instructions to the device and return its responses."""
        if isinstance(instructions, Instruction):
            # Single instruction provided; wrap it.
            instructions = [instructions]
        results: list[list[Instruction]] = []

        conn = self._create_connection()
        try:
            for instruction in instructions:
                result = self._execute_instruction(instruction, conn)
                results.append(result)
        except Exception as ex:  # noqa: BLE001
            LOGGER.error("Failed communicating with device: %s", ex)
        finally:
            conn.close()

        # Results is a list of lists, so flatten before returning
        return list(itertools.chain.from_iterable(results))

    def _create_connection(self) -> socket.socket:
        conn = socket.create_connection(
            (self._endpoint.host, self._endpoint.port),
            timeout=self._endpoint.timeout_sec,
        )
        conn.settimeout(self._endpoint.timeout_sec)
        return conn

    def _execute_instruction(
        self, instruction: Instruction, conn: socket.socket
    ) -> list[Instruction]:
        req_bytes = Codec.encode(instruction)
        conn.send(req_bytes)

        # Device either returns a single instruction specifying the selected input
        # or no response at all.
        result: list[Instruction] = []
        chunks: list[bytes] = []
        bytes_received = 0
        try:
            while bytes_received < Instruction.SIZE_BYTES:
                chunk = conn.recv(
                    min(Instruction.SIZE_BYTES - bytes_received, Instruction.SIZE_BYTES)
                )
                if chunk == b"":
                    instruction = Instruction(Command.NULL_RESPONSE)
                    result.append(instruction)
                    break
                chunks.append(chunk)
                bytes_received = bytes_received + len(chunk)

            if bytes_received == Instruction.SIZE_BYTES:
                resp_bytes = b"".join(chunks)
                instruction = Codec.decode(resp_bytes)
                result.append(instruction)
        except TimeoutError:
            LOGGER.info(
                "Timed out waiting for response. Ignoring, since device does not "
                "always send a response."
            )

        return result
