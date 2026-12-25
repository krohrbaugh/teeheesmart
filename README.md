# teeheesmart

Python library for controlling a [TESmart][tesmart] media switch over TCP, using
TESmart's Hex protocol (documented for [16x1][hex-16x1] and [8x1][hex-8x1] switches).

It's primarily intended as a device driver for a [Home Assistant][ha] integration.

## Installation

Requires Python 3.14 or later.

```sh
pip install teeheesmart
```

## Usage

```py
from teeheesmart import Buzzer, LedTimeout, get_media_switch

media_switch = get_media_switch("10.0.0.1")

media_switch.select_source(3)  # Change to input 3
media_switch.set_buzzer(Buzzer.MUTED)  # Or UNMUTED
media_switch.set_led_timeout(LedTimeout.SECONDS_10)  # Or SECONDS_30, or NEVER

media_switch.update()  # Refresh the state from the switch
print(media_switch.selected_source, media_switch.input_count)
```

Only the names that you can import directly from `teeheesmart` are supported. Anything
that starts with an underscore can change in any release. Minor releases can add to
`MediaSwitch`, so if you implement it yourself, such as for a test fake, you may need to
update your version.

### Device URL

The device URL takes the form `<scheme>://<host>:<port>#<protocol>`. Only the host is
required, so `10.0.0.1` is the same as `tcp://10.0.0.1:5000#hex`. `tcp` and `hex` are
the only supported scheme and protocol.

IPv6 addresses need brackets, such as `[2001:db8::1]:5000`.

### Input detection

Switches don't report how many inputs they have, so `get_media_switch()` detects it by
selecting inputs from the highest down, then going back to the original one. This
visibly switches the connected displays.

To skip detection, pass the number of inputs, such as a saved
`media_switch.input_count`:

```py
media_switch = get_media_switch("10.0.0.1", input_count=16)
```

A number that's too low causes an error once a higher input is selected on the switch.

### Timeout

The library waits up to 0.25 seconds (`DEFAULT_TIMEOUT_SEC`) to connect, and for each
reply. If connecting times out, it tries up to 3 times in total, since switches
occasionally miss one. For a slower switch or network, pass a longer timeout:

```py
media_switch = get_media_switch("10.0.0.1", timeout_sec=1.0)
```

This also slows down input detection, which waits out the timeout for each missing
input that it tries.

### Async code

`get_media_switch()` and the methods of a media switch block, so run them in a thread.
There's no built-in locking, so use one lock for all calls to the same switch, and take
it inside the thread:

```py
lock = threading.Lock()


def select_source(source: int) -> None:
    with lock:
        media_switch.select_source(source)


await asyncio.to_thread(select_source, 3)
```

Cancelling doesn't stop a call that has started. An `asyncio.Lock` would be released
right away, and let another call start before that one ends.

Reading properties, such as `selected_source`, doesn't block.

### Errors

`get_media_switch()` and the methods of a media switch raise:

- `OSError`, such as `TimeoutError`, if communicating with the switch fails, or it
  doesn't change to the input.
- `ValueError` if a value isn't valid, such as a malformed URL or an input that the
  switch doesn't have.

Switches never confirm the buzzer and LED settings, so there's no way to tell whether
they were applied.

### Simulated switch

To try things out without a real switch, run a simulated one:

```sh
# Runs on 127.0.0.1:5000 with 16 inputs, unless you pass --port or --inputs
teeheesmart simulate
```

It always works properly, so it doesn't replace testing with a real switch.
`teeheesmart help` shows every command and its options.

## Limitations

The library was developed and tested with a TESmart [HSW-1601][hsw1601], but _should_
work for any TESmart switch that uses the Hex protocol. It doesn't support matrix
switches or serial communication.

## Contributing

See [CONTRIBUTING.md][contributing] for how to set up the project and make a release.

[contributing]: https://github.com/krohrbaugh/teeheesmart/blob/main/CONTRIBUTING.md
[ha]: https://www.home-assistant.io/
[hex-16x1]: https://support.tesmart.com/hc/en-us/article_attachments/10269851662361
[hex-8x1]: https://support.tesmart.com/hc/en-us/article_attachments/27716605047961
[hsw1601]: https://www.tesmart.com/collections/hdmi-switch/products/hsw1601-e23
[tesmart]: https://www.tesmart.com/
