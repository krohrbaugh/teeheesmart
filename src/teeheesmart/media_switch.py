"""Interface that every media switch implements."""

from typing import Protocol


class MediaSwitch(Protocol):
    """
    Representation of a multi-input, single- or fixed-output media switch.

    For example, a 16x1 HDMI switch.

    Example TESmart devices: HSW1601, HSW801

    Every method raises an `OSError`, such as `TimeoutError`, when communicating
    with the switch fails. A switch never confirms settings, such as buzzer
    muting, so for those no error only means that the connection didn't fail.
    """

    def select_source(self, input: int) -> None:  # noqa: A002
        """Select the specified video input."""

    def set_buzzer_muting(self, mute_buzzer: bool) -> None:  # noqa: FBT001
        """Enable or disable the buzzer."""

    def set_led_timeout_seconds(self, led_timeout_seconds: int) -> None:
        """Set the LED timeout."""

    def set_auto_input_detection(
        self,
        enable_auto_input_detection: bool,  # noqa: FBT001
    ) -> None:
        """Enable or disable input auto-detection."""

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
