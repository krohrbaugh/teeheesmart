"""Encapsulates Hex Protocol communication and devices."""

from typing import TYPE_CHECKING

from .io import TcpDevice, TcpEndpoint
from .media_switch import MediaSwitch

if TYPE_CHECKING:
    from teeheesmart.media_switch import MediaSwitch as MediaSwitchProtocol


def get_tcp_media_switch(
    host: str,
    *,
    port: int | None = None,
    timeout_sec: float | None = None,
    input_count: int | None = None,
) -> MediaSwitchProtocol:
    """Create media switch controlled with the Hex protocol over TCP."""
    if timeout_sec is None:
        # Let `TcpEndpoint` manage timeout
        endpoint = TcpEndpoint(host, port)
    else:
        endpoint = TcpEndpoint(host, port, timeout_sec)
    tcp_device = TcpDevice(endpoint)
    return MediaSwitch(tcp_device, input_count)
