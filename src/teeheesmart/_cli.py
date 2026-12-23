"""The `teeheesmart` command."""

import argparse
import logging
import sys
from typing import TYPE_CHECKING

from .constants import LOGGER
from .hex._simulator import SimulatedSwitch
from .hex.io import TcpEndpoint
from .hex.media_switch import MAX_SUPPORTED_INPUTS

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

_MAX_PORT = 65535


def main(argv: Sequence[str] | None = None) -> None:
    """Run the command with `argv`, or the process's arguments if it's None."""
    parser = argparse.ArgumentParser(
        prog="teeheesmart", description="Tools for TESmart media switches."
    )
    subparsers = parser.add_subparsers(
        title="commands", dest="command", metavar="<command>"
    )

    help_text = "Show every command and its options"
    subparsers.add_parser("help", help=help_text, description=f"{help_text}.")
    simulate_parser = _add_simulate_parser(subparsers)

    args = parser.parse_args(argv)
    if args.command == "simulate":
        _simulate(simulate_parser, args)
    else:
        _print_help(parser, subparsers.choices.values())


def _add_simulate_parser(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "simulate",
        help="Run a simulated switch",
        description=(
            "Run a simulated switch that speaks the Hex protocol over TCP, until "
            "stopped with Ctrl+C."
        ),
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="address to listen on (default: %(default)s)",
    )
    parser.add_argument(
        "--port",
        type=_port,
        default=TcpEndpoint.DEFAULT_PORT,
        help="TCP port to listen on; 0 picks a free one (default: %(default)s)",
    )
    parser.add_argument(
        "--inputs",
        type=int,
        choices=range(1, MAX_SUPPORTED_INPUTS + 1),
        default=MAX_SUPPORTED_INPUTS,
        metavar=f"1-{MAX_SUPPORTED_INPUTS}",
        help="number of inputs (default: %(default)s)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="also log requests for the active input",
    )
    return parser


def _port(value: str) -> int:
    port = int(value)
    if not 0 <= port <= _MAX_PORT:
        msg = f"must be between 0 and {_MAX_PORT}"
        raise argparse.ArgumentTypeError(msg)
    return port


def _print_help(
    parser: argparse.ArgumentParser,
    subcommand_parsers: Iterable[argparse.ArgumentParser],
) -> None:
    # argparse's own help lists the subcommands, but not their options
    parser.print_help()
    for subcommand_parser in subcommand_parsers:
        sys.stdout.write("\n")
        subcommand_parser.print_help()


def _simulate(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(message)s",
    )
    try:
        switch = SimulatedSwitch(args.host, args.port, args.inputs)
    except OSError as ex:
        parser.exit(1, f"Can't listen on {args.host}:{args.port}: {ex}\n")

    with switch:
        LOGGER.info(
            "Simulated %dx1 switch listening on %s:%d. Press Ctrl+C to stop.",
            args.inputs,
            args.host,
            switch.port,
        )
        try:
            switch.serve_forever()
        except KeyboardInterrupt:
            LOGGER.info("Stopped")
