"""Tests for device URL parsing."""

from teeheesmart.url_parser import (
    _DEFAULT_HOST,
    _DEFAULT_PORT_TCP,
    _DEFAULT_PROTOCOL,
    _DEFAULT_SCHEME,
    Endpoint,
    parse_url,
)


class TestEndpoint:
    # Scheme
    """Tests for `Endpoint`."""

    def test_sets_tcp_as_default_scheme(self) -> None:
        """Leaving out the scheme means TCP."""
        sut = Endpoint()

        assert sut.scheme == _DEFAULT_SCHEME

    def test_sets_scheme_as_specified(self) -> None:
        """A given scheme replaces the default."""
        scheme = "udp"

        sut = Endpoint(scheme=scheme)

        assert sut.scheme == scheme

    # Host
    def test_sets_host_default_when_not_specified(self) -> None:
        """Leaving out the host means the default host."""
        sut = Endpoint()

        assert sut.host == _DEFAULT_HOST

    def test_sets_host_as_specified(self) -> None:
        """A given host replaces the default."""
        host = "localhost"

        sut = Endpoint(host=host)

        assert sut.host == host

    # Port
    def test_sets_port_default_when_not_specified_and_tcp_scheme(self) -> None:
        """Leaving out the port means the default TCP port when the scheme is TCP."""
        sut = Endpoint()

        assert sut.port == _DEFAULT_PORT_TCP

    def test_leaves_port_unspecified_for_unknown_schemes(self) -> None:
        """Other schemes don't have a default port."""
        sut = Endpoint(scheme="udp")

        assert sut.port is None

    def test_sets_port_as_specified(self) -> None:
        """A given port replaces the default."""
        port = 1337

        sut = Endpoint(port=port)

        assert sut.port == port

    # Protocol
    def test_sets_protocol_default_when_not_specified(self) -> None:
        """Leaving out the protocol means the default protocol."""
        sut = Endpoint()

        assert sut.protocol == _DEFAULT_PROTOCOL

    def test_sets_protocol_when_specified(self) -> None:
        """A given protocol replaces the default."""
        protocol = "http"

        sut = Endpoint(protocol=protocol)

        assert sut.protocol == protocol


class TestParseUrl:
    """Tests for `parse_url`."""

    def test_host_only_parses_correctly(self) -> None:
        """A bare host gets the default scheme, port and protocol."""
        url = "localhost"

        result = parse_url(url)

        assert result.scheme == _DEFAULT_SCHEME
        assert result.host == url
        assert result.port == _DEFAULT_PORT_TCP
        assert result.protocol == _DEFAULT_PROTOCOL

    def test_host_and_port_only_parses_correctly(self) -> None:
        """A host and port get the default scheme and protocol."""
        host = "10.0.0.1"
        port = 1337
        url = f"{host}:{port}"

        result = parse_url(url)

        assert result.scheme == _DEFAULT_SCHEME
        assert result.host == host
        assert result.port == port
        assert result.protocol == _DEFAULT_PROTOCOL

    def test_scheme_and_host_parses_correctly(self) -> None:
        """A scheme other than TCP leaves the port unset."""
        scheme = "udp"
        host = "192.168.0.1"
        url = f"{scheme}://{host}"

        result = parse_url(url)

        assert result.scheme == scheme
        assert result.host == host
        assert result.port is None
        assert result.protocol == _DEFAULT_PROTOCOL

    def test_scheme_host_and_port_parses_correctly(self) -> None:
        """A URL without a fragment gets the default protocol."""
        scheme = "udp"
        host = "192.168.0.1"
        port = 50000
        url = f"{scheme}://{host}:{port}"

        result = parse_url(url)

        assert result.scheme == scheme
        assert result.host == host
        assert result.port == port
        assert result.protocol == _DEFAULT_PROTOCOL

    def test_scheme_host_port_and_protocol_parses_correctly(self) -> None:
        """Every part of a complete URL is used."""
        scheme = "http"
        host = "mediaswitch.local"
        port = 1337
        protocol = "l33tsp34k"
        url = f"{scheme}://{host}:{port}#{protocol}"

        result = parse_url(url)

        assert result.scheme == scheme
        assert result.host == host
        assert result.port == port
        assert result.protocol == protocol

    def test_host_and_protocol_parses_correctly(self) -> None:
        """A host and protocol get the default scheme and port."""
        host = "mediaswitch.local"
        protocol = "l33tsp34k"
        url = f"{host}#{protocol}"

        result = parse_url(url)

        assert result.scheme == _DEFAULT_SCHEME
        assert result.host == host
        assert result.port == _DEFAULT_PORT_TCP
        assert result.protocol == protocol

    def test_host_port_and_protocol_parses_correctly(self) -> None:
        """The scheme is optional even when every other part is given."""
        host = "mediaswitch.local"
        protocol = "l33tsp34k"
        port = 1337
        url = f"{host}:{port}#{protocol}"

        result = parse_url(url)

        assert result.scheme == _DEFAULT_SCHEME
        assert result.host == host
        assert result.port == port
        assert result.protocol == protocol
