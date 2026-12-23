# teeheesmart

Python library for controlling a [TESmart][tesmart] media switch over a TCP
connection using their un-named [Hex protocol][hex].

It's primarily intended for use as a device driver for a [Home Assistant][ha]
integration.

## USAGE

```py
from teeheesmart import get_media_switch

device_url = "10.0.0.1"
media_switch = get_media_switch(device_url)

media_switch.select_source(3)  # Change to input 3
media_switch.update()  # Refreshes device state
```

See `src/teeheesmart/media_switch.py` for full `MediaSwitch` capabilities.

### Device URL format

The URL takes the form of `<scheme>://<host>:<port>#<protocol>` with all
but `host` being optional.

Default scheme is `tcp`, with a default port of `5000`.

Default protocol is Hex (identifier: `hex`.)

Examples:

+ `10.0.0.1` ->
  Scheme: `tcp`, Host: `10.0.0.1`, Port: `5000`, Protocol: `hex`
+ `localhost:1337` ->
  Scheme: `tcp`, Host: `localhost`, Port: `1337`, Protocol: `hex`
+ `localhost:1337#hex` ->
  Scheme: `tcp`, Host: `localhost`, Port: `1337`, Protocol: `hex`
+ `tcp://10.0.0.1` ->
  Scheme: `tcp`, Host: `10.0.0.1`, Port: `5000`, Protocol: `hex`
+ `tcp://switch.local:8080` ->
  Scheme: `tcp`, Host: `switch.local`, Port: `8080`, Protocol: `hex`

## Limitations

The library was tested and developed using a TESmart [HSW-1601][hsw1601], but
_should_ work for any TESmart switch using their [Hex protocol][hex].

It does _not_ currently support:

+ _Matrix_ switch operations, since I don't have a device to test with
+ Serial communication, since TCP is the more likely control mechanism for home
automation purposes

The library has extension points for adding the support above should an
opportunity or need to do so arise.

## Development workflow

Workflow scripts assume a working Python environment, including `pip`.

```
# Bootstrap your Python virtual environment (.venv/)
script/bootstrap

# Activate virtual environment
.venv/bin/activate

# Install Python dependencies
#
# Also installs the library as an editable path, so that it can be loaded in the
# REPL and `pytest`, and sets up the pre-commit hooks.
script/setup

# Run unit tests
script/test

# Lint, format and type check the code
#
# Fixes what it can. Also lints the scripts if they have changes, which needs
# ShellCheck (https://www.shellcheck.net/) to be installed. With `--all`, it
# always lints them, and checks that the Python version settings match the
# minimum in `pyproject.toml`.
script/check

# Run unit tests and watch for changes
ptw .

# Build distributable
#
# Build artifacts are placed in the `dist` directory.
script/build

# Publish the library.
script/build
script/publish_test # => TestPyPI
script/publish # => PyPI
```

Every pull request runs the unit tests, [Ruff][ruff], [Pyrefly][pyrefly],
ShellCheck and [codespell][codespell]. To check spelling locally, run
`codespell`.

[ha]: https://www.home-assistant.io/
[codespell]: https://github.com/codespell-project/codespell
[pyrefly]: https://pyrefly.org/
[ruff]: https://docs.astral.sh/ruff/
[tesmart]: https://www.tesmart.com/
[hex]: https://support.tesmart.com/hc/en-us/article_attachments/10269851662361
[hsw1601]: https://www.tesmart.com/collections/hdmi-switch/products/hsw1601-e23
