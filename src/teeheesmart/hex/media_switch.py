"""Media switch controlled with the Hex protocol."""

from typing import override

from teeheesmart.constants import LOGGER
from teeheesmart.media_switch import MediaSwitch as MediaSwitchProtocol

from .io import Command, ConnectionLostError, Instruction, TcpDevice

MAX_SUPPORTED_INPUTS = 16

# Times to send a status query before giving up, since a reply can be slow
UPDATE_ATTEMPTS = 3


class MediaSwitch(MediaSwitchProtocol):
    """Media switch controlled with the Hex protocol."""

    def __init__(self, device: TcpDevice, input_count: int | None = None) -> None:
        """
        Create media switch and load its state from the device.

        Args:
          device (TcpDevice): Device to communicate with.
          input_count (int | None): Number of inputs, if already known. When
            omitted, it is detected by selecting inputs from the highest down
            until the device accepts one, which visibly switches the connected
            displays. Callers that create instances repeatedly should detect it
            once and pass it in.

        Raises:
          OSError: Communicating with the device failed, or it didn't answer.

        """
        if input_count is not None and not 1 <= input_count <= MAX_SUPPORTED_INPUTS:
            msg = (
                f"input_count must be between 1 and {MAX_SUPPORTED_INPUTS}, "
                f"inclusive. Received: {input_count}"
            )
            raise ValueError(msg)
        self._device = device
        self._selected_source = 0
        self._input_count = 0
        self._output_count = 1  # Matrix switches not currently supported
        self.update()
        if input_count is None:
            self._determine_input_count()
        else:
            self._input_count = input_count

    @override
    def select_source(self, input: int) -> None:
        """
        Select the specified video input.

        Values outside the switch's range select its first or last input.

        Raises:
          OSError: Communicating with the switch failed, or it didn't change to
            the input.

        """
        normalized_input = input
        if normalized_input < 1:
            normalized_input = 1
        elif self.input_count > 0 and normalized_input > self.input_count:
            normalized_input = self.input_count

        if self._try_select_source(normalized_input) == normalized_input:
            return

        # The switch may have changed input without answering in time, so check
        self.update()
        if self.selected_source != normalized_input:
            msg = (
                f"Switch didn't change to input {normalized_input}. "
                f"Input {self.selected_source} is selected"
            )
            raise OSError(msg)

    @override
    def set_buzzer_muting(self, mute_buzzer: bool) -> None:
        """
        Enable or disable the buzzer.

        Raises:
          OSError: Communicating with the switch failed.

        """
        instruction = Instruction(Command.MUTE_BUZZER, not mute_buzzer)
        self._device.process(instruction)

    @override
    def set_led_timeout_seconds(self, led_timeout_seconds: int) -> None:
        """
        Set the LED timeout.

        Raises:
          OSError: Communicating with the switch failed.

        """
        normalized_timeout = led_timeout_seconds
        if normalized_timeout not in [0, 10, 30]:
            normalized_timeout = 0
        instruction = Instruction(Command.LED_TIMEOUT_SECONDS, normalized_timeout)
        self._device.process(instruction)

    @override
    def set_auto_input_detection(self, enable_auto_input_detection: bool) -> None:
        """Enable or disable input auto-detection."""
        instruction = Instruction(
            Command.ENABLE_INPUT_DETECTION, enable_auto_input_detection
        )
        self._device.process(instruction)

    @override
    def update(self) -> None:
        """
        Refresh device state.

        Raises:
          OSError: Communicating with the switch failed, or it didn't answer.

        """
        error: OSError | None = None
        for _ in range(UPDATE_ATTEMPTS):
            try:
                source = self._request_source(Instruction(Command.QUERY_ACTIVE_INPUT))
            except ConnectionLostError as ex:
                error = ex
                continue
            if source is not None:
                self._selected_source = source
                return
            error = None

        if error is None:
            msg = "Switch didn't send a valid response to a status query"
            error = TimeoutError(msg)
        raise error

    @property
    @override
    def selected_source(self) -> int:
        """Returns the input number of the selected source."""
        return self._selected_source

    @property
    @override
    def input_count(self) -> int:
        """The number of inputs the switch has."""
        return self._input_count

    @property
    @override
    def output_count(self) -> int:
        """The number of outputs the switch has."""
        return self._output_count

    def _request_source(self, instruction: Instruction) -> int | None:
        """Return the input that the switch reports, or None if it doesn't."""
        response = self._device.process(instruction)
        if response is None:
            return None
        if (
            response.id != Command.CURRENT_ACTIVE_INPUT
            or response.data_value >= MAX_SUPPORTED_INPUTS
        ):
            LOGGER.warning("Ignored unexpected response: %s", response)
            return None
        return response.data_value + 1  # Responses count inputs from 0

    def _try_select_source(self, source: int) -> int | None:
        """
        Request an input, and return the one that the switch reports.

        Returns None if it doesn't answer, as when it doesn't have the input.
        """
        reported_source = self._request_source(
            Instruction(Command.SWITCH_VIDEO, source)
        )
        if reported_source is not None:
            self._selected_source = reported_source
        return reported_source

    def _determine_input_count(self) -> None:
        prev_selected_source = self.selected_source
        try:
            # The switch only answers requests for inputs it has, so the first
            # answer is from the highest one
            for source in range(MAX_SUPPORTED_INPUTS, 0, -1):
                reported_source = self._try_select_source(source)
                if reported_source is not None:
                    self._input_count = reported_source
                    break
        finally:
            # Also after an error, so that displays aren't left on another input
            self.select_source(prev_selected_source)
