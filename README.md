# teeheesmart

Python library for controlling a [TESmart][tesmart] media switch over a TCP
connection using their un-named Hex protocol, which TESmart documents separately for
[16x1][hex-16x1] and [8x1][hex-8x1] switches.

It's primarily intended for use as a device driver for a [Home Assistant][ha]
integration.

## Installation

Requires Python 3.14 or later.

```sh
pip install teeheesmart
```

## Usage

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

`get_media_switch()` returns a `MediaSwitch`, which has:

- `select_source(source)`: changes to an input, numbered from 1.
- `set_buzzer(buzzer)`: mutes or unmutes the buzzer.
- `set_led_timeout(led_timeout)`: sets how long the LEDs stay on.
- `update()`: refreshes the state from the switch.
- `selected_source`: the number of the selected input, as of the last refresh or
  change.
- `input_count`: the number of inputs.
- `output_count`: the number of outputs, which is always 1.

### Public API

Only the names in `teeheesmart.__all__` are supported. Import them from the top level
of the package:

- `get_media_switch`: creates a `MediaSwitch` from a device URL.
- `MediaSwitch`: the type of the media switch, for annotations.
- `Buzzer` and `LedTimeout`: the values for the settings.
- `DEFAULT_TIMEOUT_SEC` and `MAX_INPUT_COUNT`: the default timeout, and the most
  inputs that a switch can have.

Modules and other names that start with an underscore are private, and can change in
any release.

### Input detection

Switches don't report how many inputs they have, so creating a media switch
detects it by selecting inputs from the highest down, then going back to the
original one. This visibly switches the connected displays while it runs.

To skip detection, pass the number of inputs:

```py
media_switch = get_media_switch(device_url, input_count=16)
```

If you don't know the number, detect it once and save `media_switch.input_count` to
pass in the next time.

### Timeout

The library waits up to 0.25 seconds to connect to the switch, and for each reply.
This default is available as `teeheesmart.DEFAULT_TIMEOUT_SEC`. If the switch or
network is slower than that, pass a longer `timeout_sec`:

```py
media_switch = get_media_switch(device_url, timeout_sec=1.0)
```

The timeout must be a finite number above 0. Zero, negative numbers, infinity and NaN
raise a `ValueError` before connecting.

A longer timeout also makes input detection slower, since it takes the whole timeout
for each missing input that it tries. For an 8-input switch, that's about 2 seconds by
default, and 9 seconds with a timeout of 1 second.

Switches never reply to `set_buzzer()` and `set_led_timeout()`. After sending, these
wait for 20% of the timeout, to notice if the connection fails. That's 0.05 seconds by
default, and 0.2 seconds with a timeout of 1 second.

### Async code

Creating a media switch and calling its methods block until the switch answers or the
timeout passes. In async code, run them in a thread:

```py
import asyncio

from teeheesmart import get_media_switch


async def main():
    media_switch = await asyncio.to_thread(get_media_switch, "10.0.0.1", input_count=16)
    lock = asyncio.Lock()

    async with lock:
        await asyncio.to_thread(media_switch.select_source, 3)


asyncio.run(main())
```

Reading properties, such as `selected_source`, doesn't block. A media switch does no
locking of its own, so use one lock for all calls to the same switch.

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
- `update()` and `select_source()` raise if the switch reports an input above
  `media_switch.input_count`, which means that the count is too low. `selected_source`
  keeps its last valid value. To detect the count again, create the media switch
  without `input_count`.
- `set_buzzer()` and `set_led_timeout()` only raise if the connection fails before
  their short wait ends. Switches never confirm these settings, so there's no way to
  tell whether they were applied.

Values that aren't valid raise a `ValueError` instead, and nothing is sent to the
switch. For example, `select_source()` only accepts inputs from 1 to
`media_switch.input_count`, and the optional `input_count` of `get_media_switch()`
can be from 1 to `teeheesmart.MAX_INPUT_COUNT`. Creating a media switch also raises a
`ValueError` if `input_count` is lower than the input that is selected on the switch.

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

IPv6 addresses need brackets, such as `[fe80::1]:5000`.

A malformed URL raises a `ValueError` before connecting, so that a mistake can't
change the input on a different device. That includes a URL with no host, an empty
port or protocol, `tcp:` without the `//`, or parts that device URLs don't use: a
path, a query, or a username and password. Only a single slash at the end, as in
`tcp://10.0.0.1/`, is ignored.

## Limitations

The library was tested and developed using a TESmart [HSW-1601][hsw1601], but
_should_ work for any TESmart switch using their Hex protocol.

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
source .venv/bin/activate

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
# always lints them, and checks that the Python version settings and classifiers
# match the minimum in `pyproject.toml`.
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
[hex-16x1]: https://support.tesmart.com/hc/en-us/article_attachments/10269851662361
[hex-8x1]: https://support.tesmart.com/hc/en-us/article_attachments/27716605047961
[hsw1601]: https://www.tesmart.com/collections/hdmi-switch/products/hsw1601-e23
