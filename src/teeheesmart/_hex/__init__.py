"""Encapsulates Hex Protocol communication and devices."""

from typing import TYPE_CHECKING

from .io import TcpDevice, TcpEndpoint
from .media_switch import MediaSwitch

if TYPE_CHECKING:
    from teeheesmart._media_switch import MediaSwitch as MediaSwitchProtocol


def get_tcp_media_switch(
    host: str,
    *,
    port: int | None = None,
    timeout_sec: float | None = None,
    input_count: int | None = None,
) -> MediaSwitchProtocol:
    """Create media switch controlled with the Hex protocol over TCP."""
    tcp_device = TcpDevice(TcpEndpoint(host, port, timeout_sec))
    return MediaSwitch(tcp_device, input_count)
