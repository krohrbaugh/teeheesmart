"""Public constants and enums for clients of the library."""

from enum import Enum, unique


@unique
class LedTimeout(Enum):
    """How long a switch's LEDs stay on, with values in seconds."""

    NEVER = 0  # Never time out, so the LEDs stay on permanently
    SECONDS_10 = 10
    SECONDS_30 = 30
