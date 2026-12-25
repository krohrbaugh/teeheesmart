"""Creates the media switch that matches a device URL."""

from ._constants import PROTOCOL_HEX, SCHEME_TCP
from ._hex import get_tcp_media_switch

# Imported at runtime too, so that tools can resolve the public function's annotations
from ._media_switch import MediaSwitch  # noqa: TC001
from ._url_parser import parse_url


def get_media_switch(
    url: str,
    *,
    timeout_sec: float | None = None,
    input_count: int | None = None,
) -> MediaSwitch:
    """
    Create media switch representation for the device at the specified URL.

    This blocks while communicating with the device, so async code should run it in a
    thread, such as with `asyncio.to_thread`.

    Currently supported:
      + Schemes:
        + TCP (identifier: tcp)
      + Protocols:
        + Hex (identifier: hex)

    Defaults:
      + Default scheme: TCP (identifier: tcp)
      + Default TCP port: 5000
      + Default protocol: Hex (identifier: hex)

    URL format:
      The URL takes the form of `<scheme>://<host>:<port>#<protocol>` with all
      but the host being optional.

      For example:
        + 10.0.0.1 ->
            Scheme: tcp, Host: 10.0.0.1, Port: 5000, Protocol: hex
        + localhost:1337 ->
            Scheme: tcp, Host: localhost, Port: 1337, Protocol: hex
        + localhost:1337#hex->
            Scheme: tcp, Host: localhost, Port: 1337, Protocol: hex
        + tcp://10.0.0.1 ->
            Scheme: tcp, Host: 10.0.0.1, Port: 5000, Protocol: hex
        + tcp://switch.local:8080 ->
            Scheme: tcp, Host: switch.local, Port: 8080, Protocol: hex
        + tcp://localhost:8080#hex
            Scheme: tcp, Host: localhost, Port: 8080, Protocol: hex

      IPv6 addresses need brackets, such as `[2001:db8::1]:5000`. Anything else in
      the URL, such as a path, a query or credentials, is an error. Only a single
      slash at the end is ignored.

    Args:
      url (str): The URL at which the device state can be accessed.
      timeout_sec (float | None): Timeout, in seconds, for each of up to 3 attempts
        to connect to the device, and for each reply. Settings, such as the buzzer,
        wait for 20% of it after sending, since the device never replies to them.
        Must be above 0, and at most `threading.TIMEOUT_MAX`, which is at least
        49 days. Default: None, which uses `DEFAULT_TIMEOUT_SEC`.
      input_count (int | None): Number of inputs on the device, if known, from 1
        to `MAX_INPUT_COUNT`. Default: None, which detects it by selecting inputs
        from the highest down, switching the connected displays while it runs. Pass
        the value from an earlier `MediaSwitch.input_count` to skip detection. A
        value that's too low is only noticed when a higher input is selected.

    Returns:
      MediaSwitch: Representation of the media switch device, including methods for
        controlling it (e.g., selecting sources.)

    Raises:
      OSError: Communicating with the device failed, or it didn't answer.
      ValueError: The URL is malformed or isn't supported, `timeout_sec` isn't a
        number in range, or `input_count` isn't an integer in range, or is lower
        than the input that is selected on the device.

    """
    endpoint = parse_url(url)
    if endpoint.protocol == PROTOCOL_HEX and endpoint.scheme == SCHEME_TCP:
        return get_tcp_media_switch(
            host=endpoint.host,
            port=endpoint.port,
            timeout_sec=timeout_sec,
            input_count=input_count,
        )
    msg = f"Unsupported url specified: {url}"
    raise ValueError(msg)
