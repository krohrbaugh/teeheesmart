"""Media switch controlled with the Hex protocol."""

from typing import override

from teeheesmart._constants import LOGGER
from teeheesmart._media_switch import MAX_INPUT_COUNT, Buzzer, LedTimeout
from teeheesmart._media_switch import MediaSwitch as MediaSwitchProtocol

from .io import Command, ConnectionLostError, Instruction, TcpDevice

# Times to send a status query before giving up, since a reply can be slow
UPDATE_ATTEMPTS = 3

# Times to request an input during detection while the switch answers with a lower one
SELECT_ATTEMPTS = 3

BUZZER_VALUES = {Buzzer.MUTED: 0, Buzzer.UNMUTED: 1}


def _is_integer_in_range(value: object, highest: int) -> bool:
    """
    Return whether the value is an integer from 1 to `highest`.

    Callers without type checking can pass anything. Booleans are integers in
    Python, so type checkers accept them, but `True` doesn't mean input 1.
    """
    return (
        isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= highest
    )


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
          ValueError: `input_count` isn't an integer in range, or is lower than
            the input that the device reports as active.

        """
        if input_count is not None and not _is_integer_in_range(
            input_count, MAX_INPUT_COUNT
        ):
            msg = (
                f"input_count must be an integer between 1 and {MAX_INPUT_COUNT}, "
                f"inclusive. Received: {input_count!r}"
            )
            raise ValueError(msg)
        self._device = device
        self._selected_source = 0
        self._input_count = 0  # Unknown until the end of this method
        self._output_count = 1  # Matrix switches not currently supported
        self.update()
        if input_count is None:
            self._determine_input_count()
        elif self._selected_source > input_count:
            msg = (
                f"input_count is {input_count}, but the switch reported that input "
                f"{self._selected_source} is selected"
            )
            raise ValueError(msg)
        else:
            self._input_count = input_count

    @override
    def select_source(self, source: int) -> None:
        """
        Select the specified video input.

        Args:
          source (int): Input number, from 1 to `input_count`.

        Raises:
          OSError: Communicating with the switch failed, it didn't change to the
            input, or it reported an input above `input_count`.
          ValueError: The source isn't an integer, or the switch doesn't have the
            input. Nothing is sent to it.

        """
        if not _is_integer_in_range(source, self.input_count):
            msg = (
                f"source must be an integer between 1 and {self.input_count}, "
                f"inclusive. Received: {source!r}"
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
          ValueError: The value isn't a `Buzzer` member. Nothing is sent
            to the switch.

        """
        # Callers without type checking can pass anything, which this rejects
        if type(buzzer) is not Buzzer:
            msg = f"buzzer must be a Buzzer member. Received: {buzzer!r}"
            raise ValueError(msg)
        self._device.send(Instruction(Command.MUTE_BUZZER, BUZZER_VALUES[buzzer]))

    @override
    def set_led_timeout(self, led_timeout: LedTimeout) -> None:
        """
        Set how long the LEDs stay on.

        Args:
          led_timeout (LedTimeout): The timeout. `LedTimeout.NEVER` keeps the LEDs
            on permanently.

        Raises:
          OSError: Communicating with the switch failed.
          ValueError: The timeout isn't a `LedTimeout` member. Nothing is
            sent to the switch.

        """
        # Callers without type checking can pass anything, which this rejects. Looking
        # up the member with `LedTimeout(led_timeout)` would accept equal values, so
        # `False` would keep the LEDs on permanently.
        if type(led_timeout) is not LedTimeout:
            msg = f"led_timeout must be a LedTimeout member. Received: {led_timeout!r}"
            raise ValueError(msg)
        self._device.send(Instruction(Command.LED_TIMEOUT_SECONDS, led_timeout.value))

    @override
    def update(self) -> None:
        """
        Refresh device state.

        Raises:
          OSError: Communicating with the switch failed, it didn't answer, or it
            reported an input above `input_count`.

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
        """
        Return the input that the switch reports, or None if it doesn't.

        Raises:
          OSError: Communicating with the switch failed, or it reported an input
            above the input count, if that's known.

        """
        response = self._device.process(instruction)
        if response is None:
            return None
        if (
            response.id != Command.CURRENT_ACTIVE_INPUT
            or response.data_value >= MAX_INPUT_COUNT
        ):
            LOGGER.warning("Ignored unexpected response: %s", response)
            return None
        source = response.data_value + 1  # Responses count inputs from 0
        if self._input_count and source > self._input_count:
            # A valid answer, so asking again wouldn't help
            msg = (
                f"Switch reported that input {source} is selected, but its "
                f"input_count is {self._input_count}"
            )
            raise OSError(msg)
        return source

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
            input_count = self._find_highest_input(prev_selected_source)
        finally:
            # Also after an error, so that displays aren't left on another input.
            # The input count is still unknown, so this can't check against it.
            self._select_source(prev_selected_source)
        self._input_count = input_count

    def _find_highest_input(self, known_source: int) -> int:
        """
        Return the highest input that the switch has, by selecting inputs.

        The switch only answers requests for inputs it has, but can also be slow
        to answer those, or change input without its reply arriving. So silence
        doesn't prove that an input is missing.

        Args:
          known_source (int): Input that the switch is known to have.

        Raises:
          OSError: Communicating with the switch failed, or it didn't answer
            requests for inputs that it should have, or for its active input.

        """
        highest_source = known_source
        # The input below the known one gives a slow switch a second chance
        lowest_source = max(known_source - 1, 1)
        for source in range(MAX_INPUT_COUNT, lowest_source - 1, -1):
            reported_source = self._try_select_source(source)
            if reported_source is None:
                continue
            highest_source = max(highest_source, reported_source)
            # A lower input can be reported when it's selected on the switch itself.
            # The switch has that input, but could have higher ones.
            if reported_source >= source:
                break
        else:
            msg = (
                "Couldn't detect the number of inputs, because the switch didn't "
                "answer requests to change input. A longer timeout may help"
            )
            raise TimeoutError(msg)

        # Try the inputs above again, in case their answers were only slow
        attempts = 0
        while highest_source < MAX_INPUT_COUNT and attempts < SELECT_ATTEMPTS:
            attempts += 1
            reported_source = self._try_select_source(highest_source + 1)
            was_silent = reported_source is None
            if reported_source is None:
                # The switch may have changed input without its reply arriving
                self.update()
                reported_source = self.selected_source
            if reported_source > highest_source:
                highest_source = reported_source
                attempts = 0
            elif was_silent:
                break
            # Otherwise ask again, since a real HSW-1601 sometimes answers with the
            # input that it's changing from
        return highest_source
