"""TESmart HDMI switch control library."""

from ._factory import get_media_switch
from ._media_switch import (
    DEFAULT_TIMEOUT_SEC,
    MAX_INPUT_COUNT,
    Buzzer,
    LedTimeout,
    MediaSwitch,
)

__all__ = [
    "DEFAULT_TIMEOUT_SEC",
    "MAX_INPUT_COUNT",
    "Buzzer",
    "LedTimeout",
    "MediaSwitch",
    "get_media_switch",
]
