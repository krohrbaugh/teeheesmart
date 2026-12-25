"""Interface that every media switch implements."""

from enum import IntEnum, StrEnum, auto, unique
from typing import Protocol

# Inputs on the largest switch that TESmart makes
MAX_INPUT_COUNT = 16

# Seconds to wait for each attempt to connect to a switch, and for each reply, when
# the caller doesn't pass a timeout
DEFAULT_TIMEOUT_SEC = 0.25


@unique
class Buzzer(StrEnum):
    """Whether a switch's buzzer makes a sound."""

    MUTED = auto()
    UNMUTED = auto()


@unique
class LedTimeout(IntEnum):
    """How long a switch's LEDs stay on, with values in seconds."""

    NEVER = 0  # Never time out, so the LEDs stay on permanently
    SECONDS_10 = 10
    SECONDS_30 = 30


class MediaSwitch(Protocol):
    """
    Representation of a multi-input, single- or fixed-output media switch.

    For example, a 16x1 HDMI switch.

    Example TESmart devices: HSW1601, HSW801

    This describes what `get_media_switch` returns. Minor releases can add to it, so
    other implementations of it, such as test fakes, may need to be updated.

    Methods block while communicating with the switch, so async code should run them
    in a thread, such as with `asyncio.to_thread`. Reading properties doesn't block.
    There is no locking, so callers that share an instance should use a lock to make
    one call at a time.

    Methods raise a `ValueError` for a value that isn't valid, without sending
    anything to the switch.

    Every method raises an `OSError`, such as `TimeoutError`, when communicating
    with the switch fails, or when the switch reports an input above `input_count`.
    After an error, `selected_source` is the last valid input that the switch
    reported, which can be from earlier in the same call. A switch never confirms
    settings, such as the buzzer, so for those no error only means that no failure
    was noticed shortly after sending.
    """

    def select_source(self, source: int) -> None:
        """
        Select the specified video input.

        Args:
          source (int): Input number, from 1 to `input_count`.

        Raises:
          ValueError: The source isn't an integer, or the switch doesn't have the
            input.

        """

    def set_buzzer(self, buzzer: Buzzer) -> None:
        """
        Mute or unmute the buzzer.

        Args:
          buzzer (Buzzer): `Buzzer.MUTED` or `Buzzer.UNMUTED`.

        Raises:
          ValueError: The value isn't a `Buzzer` member.

        """

    def set_led_timeout(self, led_timeout: LedTimeout) -> None:
        """
        Set how long the LEDs stay on.

        Args:
          led_timeout (LedTimeout): The timeout. `LedTimeout.NEVER` keeps the LEDs
            on permanently.

        Raises:
          ValueError: The timeout isn't a `LedTimeout` member.

        """

    def update(self) -> None:
        """Refresh device state."""

    @property
    def selected_source(self) -> int:
        """Returns the input number of the selected source."""

    @property
    def input_count(self) -> int:
        """Returns the number of inputs the switch has."""

    @property
    def output_count(self) -> int:
        """Returns the number of outputs the switch has."""
