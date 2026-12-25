"""Tests for device URL parsing."""

import pytest

from teeheesmart._url_parser import (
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
        sut = Endpoint("localhost")

        assert sut.scheme == _DEFAULT_SCHEME

    def test_sets_scheme_as_specified(self) -> None:
        """A given scheme replaces the default."""
        scheme = "udp"

        sut = Endpoint("localhost", scheme=scheme)

        assert sut.scheme == scheme

    # Host
    def test_sets_host_as_specified(self) -> None:
        """The host is used as given."""
        host = "mediaswitch.local"

        sut = Endpoint(host)

        assert sut.host == host

    # Port
    def test_sets_port_default_when_not_specified_and_tcp_scheme(self) -> None:
        """Leaving out the port means the default TCP port when the scheme is TCP."""
        sut = Endpoint("localhost")

        assert sut.port == _DEFAULT_PORT_TCP

    def test_leaves_port_unspecified_for_unknown_schemes(self) -> None:
        """Other schemes don't have a default port."""
        sut = Endpoint("localhost", scheme="udp")

        assert sut.port is None

    def test_sets_port_as_specified(self) -> None:
        """A given port replaces the default."""
        port = 1337

        sut = Endpoint("localhost", port=port)

        assert sut.port == port

    # Protocol
    def test_sets_protocol_default_when_not_specified(self) -> None:
        """Leaving out the protocol means the default protocol."""
        sut = Endpoint("localhost")

        assert sut.protocol == _DEFAULT_PROTOCOL

    def test_sets_protocol_when_specified(self) -> None:
        """A given protocol replaces the default."""
        protocol = "http"

        sut = Endpoint("localhost", protocol=protocol)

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

    @pytest.mark.parametrize(
        ("url", "host", "port"),
        [
            ("[fe80::1]", "fe80::1", _DEFAULT_PORT_TCP),
            ("tcp://[fe80::1]:1337#hex", "fe80::1", 1337),
        ],
    )
    def test_ipv6_address_in_brackets_parses_correctly(
        self, url: str, host: str, port: int
    ) -> None:
        """Brackets keep the colons of the address apart from the port."""
        result = parse_url(url)

        assert result.host == host
        assert result.port == port

    @pytest.mark.parametrize(
        ("url", "port"),
        [
            ("10.0.0.1/", _DEFAULT_PORT_TCP),
            ("tcp://10.0.0.1:1337/", 1337),
            ("tcp://10.0.0.1:1337/#hex", 1337),
        ],
    )
    def test_ignores_single_trailing_slash(self, url: str, port: int) -> None:
        """A slash with nothing after it doesn't change which device is meant."""
        result = parse_url(url)

        assert result.host == "10.0.0.1"
        assert result.port == port

    @pytest.mark.parametrize("url", ["tcp", "tcp://tcp:5000", "tcp.local:5000"])
    def test_accepts_host_that_looks_like_the_scheme(self, url: str) -> None:
        """Only `tcp:` without the slashes is a mistyped scheme."""
        result = parse_url(url)

        assert result.host in ("tcp", "tcp.local")
        assert result.port == _DEFAULT_PORT_TCP

    @pytest.mark.parametrize(
        ("url", "message"),
        [
            ("", "must have a host"),
            ("tcp://", "must have a host"),
            ("tcp:///switch", "must have a host"),
            ("//10.0.0.1", "must have a host"),
            (":5000", "must have a host"),
            ("#hex", "must have a host"),
            ("tcp:", "must have '//'"),
            ("tcp:/", "must have '//'"),
            ("10.0.0.1:", "must have a port"),
            ("10.0.0.1:0", "must have a port"),
            ("10.0.0.1:65536", "is malformed"),
            ("tcp:switch", "must have '//'"),
            ("tcp:5000", "must have '//'"),
            ("TCP:5000", "must have '//'"),
            ("fe80::1", "is malformed"),
            ("[fe80::1", "is malformed"),
            ("tcp:/switch", "must have '//'"),
            ("tcp://10.0.0.1/ignored", "can't have a path"),
            ("tcp://10.0.0.1/;ignored", "can't have a path"),
            ("tcp://10.0.0.1//", "can't have a path"),
            ("tcp://tcp://10.0.0.1", "can't have a path"),
            ("10.0.0.1?input=1", "can't have a query"),
            ("tcp://10.0.0.1/?input=1", "can't have a query"),
            ("10.0.0.1?", "can't have a query"),
            ("10.0.0.1?#hex", "can't have a query"),
            ("10.0.0.1#", "must have a protocol"),
            (" ", "can't contain spaces"),
            ("10.0.0.1 ", "can't contain spaces"),
            ("switch\n.local", "can't contain spaces"),
        ],
    )
    def test_rejects_malformed_url(self, url: str, message: str) -> None:
        """Nothing in a URL is silently ignored or guessed."""
        with pytest.raises(ValueError, match=message) as error:
            parse_url(url)

        assert repr(url) in str(error.value)

    @pytest.mark.parametrize(
        "url",
        [
            "tcp://user:s3cret@10.0.0.1",
            "user:s3cret@10.0.0.1:5000",
            # A `/` or `#` in the password ends the host part early
            "tcp://user:s3cret/@10.0.0.1",
            "tcp://user:s3cret#@10.0.0.1",
        ],
    )
    def test_rejects_credentials_without_repeating_them(self, url: str) -> None:
        """Errors often end up in logs, which shouldn't have passwords in them."""
        with pytest.raises(ValueError, match="username or password") as error:
            parse_url(url)

        assert "s3cret" not in str(error.value)
