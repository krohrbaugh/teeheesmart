"""Tests for the `teeheesmart` command."""

import logging
import socket
from typing import Self
from unittest.mock import patch

import pytest

from teeheesmart import _cli

USAGE_ERROR = 2  # argparse's exit code for invalid arguments


class TestHelp:
    """Tests for `teeheesmart help`."""

    @pytest.mark.parametrize("argv", [["help"], []])
    def test_lists_every_command_and_its_options(
        self, capsys: pytest.CaptureFixture[str], argv: list[str]
    ) -> None:
        """Help covers all commands, and is shown when no command is given."""
        _cli.main(argv)

        output = capsys.readouterr().out
        assert "usage: teeheesmart help" in output
        assert "usage: teeheesmart simulate" in output
        for option in ("--host", "--port", "--inputs", "--verbose"):
            assert f"\n  {option}" in output


class TestSimulate:
    """Tests for `teeheesmart simulate`."""

    def test_uses_defaults(self, fake_switch: FakeSwitch) -> None:
        """Without options, a 16-input switch listens locally on port 5000."""
        _cli.main(["simulate"])

        assert fake_switch.created_with == ("127.0.0.1", 5000, 16)

    def test_passes_options_to_switch(self, fake_switch: FakeSwitch) -> None:
        """The options set where the switch listens and its number of inputs."""
        _cli.main(["simulate", "--host", "10.0.0.1", "--port", "1337", "--inputs", "8"])

        assert fake_switch.created_with == ("10.0.0.1", 1337, 8)

    @pytest.mark.parametrize(
        ("options", "level"), [([], logging.INFO), (["--verbose"], logging.DEBUG)]
    )
    @pytest.mark.usefixtures("fake_switch")
    def test_verbose_logs_debug_messages(self, options: list[str], level: int) -> None:
        """Status queries are only logged with `--verbose`."""
        with patch.object(logging, "basicConfig") as basic_config:
            _cli.main(["simulate", *options])

        assert basic_config.call_args.kwargs["level"] == level

    @pytest.mark.usefixtures("fake_switch")
    def test_stops_cleanly_on_ctrl_c(self, caplog: pytest.LogCaptureFixture) -> None:
        """Ctrl+C ends the command without an error."""
        caplog.set_level(logging.INFO)

        _cli.main(["simulate"])

        assert caplog.messages[-1] == "Stopped"

    @pytest.mark.parametrize(
        "options",
        [
            ["--port", "65536"],
            ["--port", "-1"],
            ["--port", "http"],
            ["--inputs", "0"],
            ["--inputs", "17"],
        ],
    )
    def test_rejects_invalid_options(
        self, capsys: pytest.CaptureFixture[str], options: list[str]
    ) -> None:
        """Values out of range are reported with the option's name."""
        with pytest.raises(SystemExit) as error:
            _cli.main(["simulate", *options])

        assert error.value.code == USAGE_ERROR
        assert f"argument {options[0]}" in capsys.readouterr().err

    def test_reports_port_in_use(self, capsys: pytest.CaptureFixture[str]) -> None:
        """A port that's taken gives a readable error."""
        with socket.create_server(("127.0.0.1", 0)) as server:
            port = server.getsockname()[1]
            with pytest.raises(SystemExit) as error:
                _cli.main(["simulate", "--port", str(port)])

        assert error.value.code == 1
        assert f"Can't listen on 127.0.0.1:{port}" in capsys.readouterr().err


class FakeSwitch:
    """Stand-in for `SimulatedSwitch` that is stopped as soon as it serves."""

    port = 5000

    def __init__(self) -> None:
        """Create a switch that records how it's created."""
        self.created_with: tuple[str, int, int] | None = None

    def __call__(self, host: str, port: int, input_count: int) -> Self:
        """Record the arguments, in place of the constructor."""
        self.created_with = (host, port, input_count)
        return self

    def __enter__(self) -> Self:
        """Do nothing, since there's no socket."""
        return self

    def __exit__(self, *args: object) -> None:
        """Do nothing, since there's no socket."""

    def serve_forever(self) -> None:
        """Act as if Ctrl+C was pressed."""
        raise KeyboardInterrupt


@pytest.fixture
def fake_switch(monkeypatch: pytest.MonkeyPatch) -> FakeSwitch:
    """Replace the simulated switch with a fake."""
    fake = FakeSwitch()
    monkeypatch.setattr(_cli, "SimulatedSwitch", fake)
    return fake
