"""Device URL parsing."""

from urllib.parse import urlsplit

from ._constants import PROTOCOL_HEX, SCHEME_TCP

_DEFAULT_PORT_TCP = 5000
_DEFAULT_PROTOCOL = PROTOCOL_HEX
_DEFAULT_SCHEME = SCHEME_TCP


class Endpoint:
    """Device location, and the protocol used to communicate with it."""

    def __init__(
        self,
        host: str,
        *,
        scheme: str | None = None,
        port: int | None = None,
        protocol: str | None = None,
    ) -> None:
        """Create endpoint, using the default for each optional part left out."""
        self._scheme = scheme or _DEFAULT_SCHEME
        self._host = host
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
    """
    Parse a device URL, filling in defaults for the optional parts it leaves out.

    Rejects anything that would otherwise be ignored or guessed, since that could
    mean connecting to a different device than the caller intended.

    Raises:
      ValueError: The URL is malformed, or has parts that device URLs don't use.

    """
    # Checked first, and without repeating the URL, to keep passwords out of logs.
    # No part of a valid device URL can contain an `@`.
    if "@" in url:
        msg = "Device URL can't contain a username or password, or any other '@'"
        raise ValueError(msg)
    # `urlsplit` silently removes some of these, which can change the host
    if " " in url or not url.isprintable():
        raise _invalid_url(url, "can't contain spaces or control characters")

    # Without the `//`, `tcp` would be taken for the host, as in `tcp:5000`
    prefix = f"{SCHEME_TCP}:"
    if url.lower().startswith(prefix) and not url.lower().startswith(f"{prefix}//"):
        raise _invalid_url(url, f"must have '//' after '{prefix}'")

    normalized_url = url
    if "://" not in url:
        normalized_url = f"{_DEFAULT_SCHEME}://{url}"
    try:
        parsed_url = urlsplit(normalized_url)
        host = parsed_url.hostname
        port = parsed_url.port
    except ValueError as error:
        raise _invalid_url(url, f"is malformed ({error})") from error

    if not host:
        raise _invalid_url(url, "must have a host")
    if parsed_url.path not in ("", "/"):
        raise _invalid_url(url, "can't have a path")
    if port == 0 or parsed_url.netloc.endswith(":"):
        raise _invalid_url(url, "must have a port from 1 to 65535 after the ':'")
    # `urlsplit` doesn't tell an empty query or protocol from one that's left out
    if "?" in url:
        raise _invalid_url(url, "can't have a query")
    if url.endswith("#"):
        raise _invalid_url(url, "must have a protocol after the '#'")

    return Endpoint(
        host,
        scheme=parsed_url.scheme,
        port=port,
        protocol=parsed_url.fragment,
    )


def _invalid_url(url: str, problem: str) -> ValueError:
    return ValueError(f"Device URL {problem}. Received: {url!r}")
