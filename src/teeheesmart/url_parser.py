"""Device URL parsing."""

from urllib.parse import urlparse

from ._constants import PROTOCOL_HEX, SCHEME_TCP

_DEFAULT_HOST = "localhost"
_DEFAULT_PORT_TCP = 5000
_DEFAULT_PROTOCOL = PROTOCOL_HEX
_DEFAULT_SCHEME = SCHEME_TCP


class Endpoint:
    """Device location, and the protocol used to communicate with it."""

    def __init__(
        self,
        scheme: str | None = None,
        host: str | None = None,
        port: int | None = None,
        protocol: str | None = None,
    ) -> None:
        """Create endpoint, using the default for each missing or empty part."""
        self._scheme = scheme or _DEFAULT_SCHEME
        self._host = host or _DEFAULT_HOST
        self._port = self._default_port(self._scheme) if port is None else port
        self._protocol = protocol or _DEFAULT_PROTOCOL

    @property
    def scheme(self) -> str:
        """URL scheme, such as `tcp`."""
        return self._scheme

    @property
    def host(self) -> str:
        """Host name or IP address of the device."""
        return self._host

    @property
    def port(self) -> int | None:
        """Port, or None if it isn't given and the scheme has no default."""
        return self._port

    @property
    def protocol(self) -> str:
        """Protocol identifier, such as `hex`."""
        return self._protocol

    def _default_port(self, scheme: str) -> int | None:
        if scheme == SCHEME_TCP:
            return _DEFAULT_PORT_TCP
        return None


def parse_url(url: str) -> Endpoint:
    """Parse a device URL, filling in defaults for the parts it leaves out."""
    normalized_url = url
    if "://" not in url:
        normalized_url = f"{_DEFAULT_SCHEME}://{url}"
    parsed_url = urlparse(normalized_url)
    return Endpoint(
        scheme=parsed_url.scheme,
        host=parsed_url.hostname,
        port=parsed_url.port,
        protocol=parsed_url.fragment,
    )
