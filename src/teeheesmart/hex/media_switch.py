"""Media switch controlled with the Hex protocol."""

from typing import override

from teeheesmart.constants import LOGGER
from teeheesmart.media_switch import Buzzer, LedTimeout
from teeheesmart.media_switch import MediaSwitch as MediaSwitchProtocol

from .io import Command, ConnectionLostError, Instruction, TcpDevice

MAX_SUPPORTED_INPUTS = 16

# Times to send a status query before giving up, since a reply can be slow
UPDATE_ATTEMPTS = 3

BUZZER_VALUES = {Buzzer.MUTED: 0, Buzzer.UNMUTED: 1}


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
            displays. The next input up is then tried again, in case its answer
            was only slow. Callers that create instances repeatedly should detect it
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
    def select_source(self, source: int) -> None:
        """
        Select the specified video input.

        Args:
          source (int): Input number, from 1 to `input_count`.

        Raises:
          OSError: Communicating with the switch failed, or it didn't change to
            the input.
          ValueError: The switch doesn't have the input. Nothing is sent to it.

        """
        if not 1 <= source <= self.input_count:
            msg = (
                f"source must be between 1 and {self.input_count}, inclusive. "
                f"Received: {source}"
            )
            raise ValueError(msg)
        self._select_source(source)

    @override
    def set_buzzer(self, buzzer: Buzzer) -> None:
        """
        Mute or unmute the buzzer.

        Args:
          buzzer (Buzzer): `Buzzer.MUTED` or `Buzzer.UNMUTED`.

        Raises:
          OSError: Communicating with the switch failed.
          ValueError: The value isn't one of the `Buzzer` values. Nothing is sent
            to the switch.

        """
        # Callers without type checking can pass anything. `Buzzer(buzzer)` would
        # accept `True`, since it equals 1, the value that `auto()` gives `MUTED`.
        if buzzer not in BUZZER_VALUES:
            msg = f"{buzzer!r} is not a valid Buzzer"
            raise ValueError(msg)
        instruction = Instruction(Command.MUTE_BUZZER, BUZZER_VALUES[buzzer])
        self._device.process(instruction)

    @override
    def set_led_timeout(self, led_timeout: LedTimeout) -> None:
        """
        Set how long the LEDs stay on.

        Args:
          led_timeout (LedTimeout): The timeout. `LedTimeout.NEVER` keeps the LEDs
            on permanently.

        Raises:
          OSError: Communicating with the switch failed.
          ValueError: The timeout isn't one of the `LedTimeout` values. Nothing is
            sent to the switch.

        """
        # Callers without type checking can pass anything, which this rejects
        seconds = LedTimeout(led_timeout).value
        instruction = Instruction(Command.LED_TIMEOUT_SECONDS, seconds)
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

    def _select_source(self, source: int) -> None:
        """
        Select an input, without checking that the switch has it.

        Raises:
          OSError: Communicating with the switch failed, or it didn't change to
            the input.

        """
        if self._try_select_source(source) == source:
            return

        # The switch may have changed input without answering in time, so check
        self.update()
        if self.selected_source != source:
            msg = (
                f"Switch didn't change to input {source}. "
                f"Input {self.selected_source} is selected"
            )
            raise OSError(msg)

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
            self._input_count = self._find_highest_input(prev_selected_source)
        finally:
            # Also after an error, so that displays aren't left on another input.
            # The input count may still be unknown, so this can't check against it.
            self._select_source(prev_selected_source)

    def _find_highest_input(self, known_source: int) -> int:
        """
        Return the highest input that the switch has, by selecting inputs.

        The switch only answers requests for inputs it has, but can also be slow
        to answer those, so silence doesn't prove that an input is missing.

        Args:
          known_source (int): Input that the switch is known to have.

        Raises:
          OSError: Communicating with the switch failed, or it didn't answer
            requests for inputs that it should have.

        """
        # The input below the known one gives a slow switch a second chance
        lowest_source = max(known_source - 1, 1)
        for source in range(MAX_SUPPORTED_INPUTS, lowest_source - 1, -1):
            reported_source = self._try_select_source(source)
            # A lower input can be reported when it's selected on the switch itself
            if reported_source is not None and reported_source >= source:
                highest_source = max(reported_source, known_source)
                break
        else:
            msg = (
                "Couldn't detect the number of inputs, because the switch didn't "
                "answer requests to change input. A longer timeout may help"
            )
            raise TimeoutError(msg)

        # Try the inputs above again, in case their answers were only slow
        while highest_source < MAX_SUPPORTED_INPUTS:
            reported_source = self._try_select_source(highest_source + 1)
            if reported_source is None or reported_source <= highest_source:
                break
            highest_source = reported_source
        return highest_source
