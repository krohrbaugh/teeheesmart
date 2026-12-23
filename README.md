# teeheesmart

Python library for controlling a [TESmart][tesmart] media switch over a TCP
connection using their un-named [Hex protocol][hex].

It's primarily intended for use as a device driver for a [Home Assistant][ha]
integration.

## USAGE

```py
from teeheesmart import Buzzer, LedTimeout, get_media_switch

device_url = "10.0.0.1"
media_switch = get_media_switch(device_url)

media_switch.select_source(3)  # Change to input 3
media_switch.update()  # Refreshes device state

# Turn the LEDs off after 10 seconds. The other options are SECONDS_30, and
# NEVER, which keeps them on permanently.
media_switch.set_led_timeout(LedTimeout.SECONDS_10)

media_switch.set_buzzer(Buzzer.MUTED)  # Buzzer.UNMUTED turns it back on
```

See `src/teeheesmart/media_switch.py` for full `MediaSwitch` capabilities.

### Errors

Creating a media switch and calling its methods raise an `OSError`, such as
`TimeoutError`, when communicating with the switch fails:

```py
try:
    media_switch.select_source(3)
except OSError as error:
    print(f"Couldn't change input: {error}")
```

- `update()`, and creating a media switch, raise if the switch doesn't answer after
  three tries.
- `select_source()` raises if the switch didn't change to the input.
- `set_buzzer()` and `set_led_timeout()` only raise if the connection
  fails. Switches never confirm these settings, so there's no way to tell whether they
  were applied.

Values that aren't valid raise a `ValueError` instead, and nothing is sent to the
switch. For example, `select_source()` only accepts inputs from 1 to
`media_switch.input_count`, and the optional `input_count` of `get_media_switch()`
can be from 1 to `teeheesmart.MAX_INPUT_COUNT`.

### Simulated switch

Installing the library also adds a `teeheesmart` command, which can run a
simulated switch to try things out without a real one:

```sh
# Run a 16-input switch on 127.0.0.1:5000, until stopped with Ctrl+C
teeheesmart simulate

# Choose the port and number of inputs
teeheesmart simulate --port 5001 --inputs 8

# Show every command and its options
teeheesmart help
```

The simulated switch only imitates a real one, and always works properly. It
doesn't replace testing with a real switch.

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
```

Every pull request runs the unit tests, [Ruff][ruff], [Pyrefly][pyrefly],
ShellCheck and [codespell][codespell], and builds the package. To check spelling
locally, run `codespell`.

## Releasing

Publishing a GitHub release builds the package and uploads it to
[PyPI][pypi], with [attestations][attestations] that link the files to the
workflow run that built them.

1. Set the new `version` in `pyproject.toml` in a pull request, and merge it. For
   a pre-release, use a version such as `1.0.0b1`.
2. [Draft a new release][new-release] from `main`, with a new tag that is the
   version with a `v` in front, such as `v1.0.0b1`. For a pre-release, also
   select _Set as a pre-release_.
3. Publish the release, which starts the _Release_ workflow.

The workflow uploads nothing if the tag doesn't match the version or the unit
tests fail. PyPI never accepts the same version twice, so to fix a release that
was already uploaded, release a new version.

`pip` only installs a pre-release when asked for it, such as with
`pip install teeheesmart==1.0.0b1`.

[attestations]: https://docs.pypi.org/attestations/
[ha]: https://www.home-assistant.io/
[codespell]: https://github.com/codespell-project/codespell
[new-release]: https://github.com/krohrbaugh/teeheesmart/releases/new
[pypi]: https://pypi.org/project/teeheesmart/
[pyrefly]: https://pyrefly.org/
[ruff]: https://docs.astral.sh/ruff/
[tesmart]: https://www.tesmart.com/
[hex]: https://support.tesmart.com/hc/en-us/article_attachments/10269851662361
[hsw1601]: https://www.tesmart.com/collections/hdmi-switch/products/hsw1601-e23
