"""Tests for the Hex protocol media switch."""

import re
from typing import TYPE_CHECKING, cast

import pytest

from teeheesmart import MAX_INPUT_COUNT, Buzzer, LedTimeout
from teeheesmart._hex.io import Command, ConnectionLostError, Instruction
from teeheesmart._hex.media_switch import (
    SELECT_ATTEMPTS,
    UPDATE_ATTEMPTS,
    MediaSwitch,
)

from .fakes import FakeDevice

if TYPE_CHECKING:
    from collections.abc import Callable

QUERY = Instruction(Command.QUERY_ACTIVE_INPUT)

INPUT_COUNT = 8
ORIGINAL_SOURCE = 3
NEW_SOURCE = 4

# Responses that don't report a valid active input
INVALID_RESPONSES = [
    None,
    Instruction(Command.SWITCH_VIDEO, 3),
    Instruction(Command.CURRENT_ACTIVE_INPUT, 16),
    Instruction(Command.CURRENT_ACTIVE_INPUT, 0xFF),
]
INVALID_RESPONSE_IDS = ["silence", "wrong command", "input 17", "highest value"]

# Values that aren't integers, although some of them compare like one
NON_INTEGERS = [True, False, 2.0, 2.5, "2"]


def active_input(source: int) -> Instruction:
    """Return the response that reports the input as active."""
    return Instruction(Command.CURRENT_ACTIVE_INPUT, source - 1)


def switch_to(source: int) -> Instruction:
    """Return the request to change to the input."""
    return Instruction(Command.SWITCH_VIDEO, source)


def create_media_switch() -> tuple[MediaSwitch, FakeDevice]:
    """Return a media switch, and its device with no responses left."""
    fake_device = FakeDevice(active_input(ORIGINAL_SOURCE))
    sut = MediaSwitch(fake_device, input_count=INPUT_COUNT)
    fake_device.script()
    return (sut, fake_device)


class TestCreation:
    """Tests for creating a `MediaSwitch`, including input detection."""

    def test_initializes_state_from_device(self) -> None:
        """The input count is the highest input that the device accepts."""
        input_count = 14
        fake_device = FakeDevice(
            active_input(ORIGINAL_SOURCE),
            None,  # SWITCH_VIDEO: 16
            None,  # SWITCH_VIDEO: 15
            active_input(input_count),
            None,  # SWITCH_VIDEO: 15, again
            active_input(input_count),  # QUERY_ACTIVE_INPUT
            active_input(ORIGINAL_SOURCE),
        )

        sut = MediaSwitch(fake_device)

        assert sut.input_count == input_count
        assert sut.output_count == 1
        assert sut.selected_source == ORIGINAL_SOURCE
        assert fake_device.processed_instructions == [
            QUERY,
            switch_to(16),
            switch_to(15),
            switch_to(input_count),
            switch_to(15),
            QUERY,
            switch_to(ORIGINAL_SOURCE),
        ]

    @pytest.mark.parametrize("slow_count", [1, 2, 3])
    def test_slow_answers_do_not_change_input_count(self, slow_count: int) -> None:
        """Inputs that didn't answer in time are tried again."""
        slow_sources = range(16, 16 - slow_count, -1)
        fake_device = FakeDevice(
            active_input(ORIGINAL_SOURCE),
            *[None for _ in slow_sources],
            active_input(16 - slow_count),
            *[active_input(source) for source in reversed(slow_sources)],
            active_input(ORIGINAL_SOURCE),
        )

        sut = MediaSwitch(fake_device)

        assert sut.input_count == MAX_INPUT_COUNT
        assert sut.selected_source == ORIGINAL_SOURCE
        assert fake_device.processed_instructions == [
            QUERY,
            *[switch_to(source) for source in slow_sources],
            switch_to(16 - slow_count),
            *[switch_to(source) for source in reversed(slow_sources)],
            switch_to(ORIGINAL_SOURCE),
        ]

    def test_report_of_lower_input_is_not_an_answer(self) -> None:
        """An input selected on the switch itself isn't taken for the highest."""
        fake_device = FakeDevice(
            active_input(ORIGINAL_SOURCE),
            active_input(NEW_SOURCE),  # SWITCH_VIDEO: 16
            active_input(15),
            active_input(16),
            active_input(ORIGINAL_SOURCE),
        )

        sut = MediaSwitch(fake_device)

        assert sut.input_count == MAX_INPUT_COUNT
        assert sut.selected_source == ORIGINAL_SOURCE

    def test_input_count_includes_original_input(self) -> None:
        """The original input exists, even if only the one below it answers."""
        original_source = 15
        fake_device = FakeDevice(
            active_input(original_source),
            None,  # SWITCH_VIDEO: 16
            None,  # SWITCH_VIDEO: 15
            active_input(14),
            None,  # SWITCH_VIDEO: 16, again
            active_input(14),  # QUERY_ACTIVE_INPUT
            active_input(original_source),
        )

        sut = MediaSwitch(fake_device)

        assert sut.input_count == original_source
        assert sut.selected_source == original_source
        assert fake_device.processed_instructions == [
            QUERY,
            *[switch_to(source) for source in (16, 15, 14, 16)],
            QUERY,
            switch_to(original_source),
        ]

    def test_input_count_includes_every_reported_input(self) -> None:
        """An input selected on the switch itself exists, even if it goes silent."""
        reported_source = 8
        fake_device = FakeDevice(
            active_input(ORIGINAL_SOURCE),
            active_input(reported_source),  # SWITCH_VIDEO: 16
            *[None] * 8,  # SWITCH_VIDEO: 15 to 8
            active_input(7),
            None,  # SWITCH_VIDEO: 9
            active_input(7),  # QUERY_ACTIVE_INPUT
            active_input(ORIGINAL_SOURCE),
        )

        sut = MediaSwitch(fake_device)

        assert sut.input_count == reported_source
        assert sut.selected_source == ORIGINAL_SOURCE
        assert fake_device.processed_instructions == [
            QUERY,
            *[switch_to(source) for source in range(16, 6, -1)],
            switch_to(9),
            QUERY,
            switch_to(ORIGINAL_SOURCE),
        ]

    def test_missing_replies_do_not_change_input_count(self) -> None:
        """A real HSW-1601 can change input without its reply arriving."""
        fake_device = FakeDevice(
            active_input(ORIGINAL_SOURCE),
            None,  # SWITCH_VIDEO: 16
            active_input(15),
            None,  # SWITCH_VIDEO: 16, again
            active_input(16),  # QUERY_ACTIVE_INPUT
            active_input(ORIGINAL_SOURCE),
        )

        sut = MediaSwitch(fake_device)

        assert sut.input_count == MAX_INPUT_COUNT
        assert sut.selected_source == ORIGINAL_SOURCE
        assert fake_device.processed_instructions == [
            QUERY,
            *[switch_to(source) for source in (16, 15, 16)],
            QUERY,
            switch_to(ORIGINAL_SOURCE),
        ]

    def test_replies_naming_lower_input_do_not_change_input_count(self) -> None:
        """A real HSW-1601 sometimes answers with the input it's changing from."""
        fake_device = FakeDevice(
            active_input(ORIGINAL_SOURCE),
            None,  # SWITCH_VIDEO: 16
            active_input(15),
            active_input(15),  # SWITCH_VIDEO: 16, again
            active_input(15),  # SWITCH_VIDEO: 16, again
            active_input(16),
            active_input(ORIGINAL_SOURCE),
        )

        sut = MediaSwitch(fake_device)

        assert sut.input_count == MAX_INPUT_COUNT
        assert sut.selected_source == ORIGINAL_SOURCE

    def test_detection_stops_when_replies_keep_naming_lower_input(self) -> None:
        """A switch could answer requests for missing inputs with the active one."""
        fake_device = FakeDevice(
            active_input(ORIGINAL_SOURCE),
            *[active_input(ORIGINAL_SOURCE)] * 8,  # SWITCH_VIDEO: 16 to 9
            active_input(8),
            *[active_input(8)] * SELECT_ATTEMPTS,  # SWITCH_VIDEO: 9
            active_input(ORIGINAL_SOURCE),
        )

        sut = MediaSwitch(fake_device)

        assert sut.input_count == 8  # noqa: PLR2004
        assert fake_device.processed_instructions == [
            QUERY,
            *[switch_to(source) for source in range(16, 7, -1)],
            *[switch_to(9)] * SELECT_ATTEMPTS,
            switch_to(ORIGINAL_SOURCE),
        ]

    def test_raises_when_highest_input_cannot_be_confirmed(self) -> None:
        """Silence is an error rather than a guess, and the input is restored."""
        fake_device = FakeDevice(
            active_input(ORIGINAL_SOURCE),
            None,  # SWITCH_VIDEO: 16
            active_input(15),
            None,  # SWITCH_VIDEO: 16, again
            *[None] * UPDATE_ATTEMPTS,
            active_input(ORIGINAL_SOURCE),
        )

        with pytest.raises(TimeoutError, match="status query"):
            MediaSwitch(fake_device)

        assert fake_device.processed_instructions == [
            QUERY,
            *[switch_to(source) for source in (16, 15, 16)],
            *[QUERY] * UPDATE_ATTEMPTS,
            switch_to(ORIGINAL_SOURCE),
        ]

    @pytest.mark.parametrize(
        ("original_source", "lowest_source"), [(16, 15), (7, 6), (2, 1), (1, 1)]
    )
    def test_raises_when_no_input_is_accepted(
        self, original_source: int, lowest_source: int
    ) -> None:
        """Detection stops one below the original input, and restores it."""
        requests = [switch_to(source) for source in range(16, lowest_source - 1, -1)]
        fake_device = FakeDevice(
            active_input(original_source),
            *[None for _ in requests],
            active_input(original_source),
        )

        with pytest.raises(TimeoutError, match="number of inputs"):
            MediaSwitch(fake_device)

        assert fake_device.processed_instructions == [
            QUERY,
            *requests,
            switch_to(original_source),
        ]

    def test_raises_without_switching_inputs_when_device_does_not_answer(self) -> None:
        """Detection doesn't run, since it couldn't restore the original input."""
        fake_device = FakeDevice()

        with pytest.raises(TimeoutError):
            MediaSwitch(fake_device)

        assert fake_device.processed_instructions == [QUERY] * UPDATE_ATTEMPTS

    def test_detection_restores_input_when_connection_is_lost(self) -> None:
        """An error during detection doesn't leave another input selected."""
        fake_device = FakeDevice(
            active_input(ORIGINAL_SOURCE),
            None,  # SWITCH_VIDEO: 16
            ConnectionLostError(),
            active_input(ORIGINAL_SOURCE),
        )

        with pytest.raises(ConnectionLostError):
            MediaSwitch(fake_device)

        assert fake_device.processed_instructions == [
            QUERY,
            switch_to(16),
            switch_to(15),
            switch_to(ORIGINAL_SOURCE),
        ]

    def test_known_input_count_skips_detection(self) -> None:
        """A given input count is used without switching inputs to detect it."""
        fake_device = FakeDevice(active_input(ORIGINAL_SOURCE))

        sut = MediaSwitch(fake_device, input_count=INPUT_COUNT)

        assert sut.input_count == INPUT_COUNT
        assert sut.selected_source == ORIGINAL_SOURCE
        assert fake_device.processed_instructions == [QUERY]

    @pytest.mark.parametrize("input_count", [0, 17, -1, *NON_INTEGERS])
    def test_invalid_input_count_raises(self, input_count: object) -> None:
        """Rejects a count that isn't an integer in range, and sends nothing."""
        fake_device = FakeDevice()

        with pytest.raises(
            ValueError,
            match=rf"integer between 1 and 16, .* {re.escape(repr(input_count))}$",
        ):
            MediaSwitch(fake_device, input_count=cast("int", input_count))

        assert fake_device.processed_instructions == []

    def test_input_count_can_equal_active_input(self) -> None:
        """The last input can be the active one."""
        fake_device = FakeDevice(active_input(INPUT_COUNT))

        sut = MediaSwitch(fake_device, input_count=INPUT_COUNT)

        assert sut.selected_source == INPUT_COUNT

    def test_input_count_below_active_input_raises(self) -> None:
        """The error names both numbers, and the switch is only asked once."""
        fake_device = FakeDevice(active_input(12))

        with pytest.raises(ValueError, match=r"input_count is 4, .* input 12 is"):
            MediaSwitch(fake_device, input_count=4)

        assert fake_device.processed_instructions == [QUERY]

    def test_detected_input_count_limits_later_reports(self) -> None:
        """A detected count is checked in the same way as a given one."""
        fake_device = FakeDevice(
            active_input(1),
            *[None] * 14,  # SWITCH_VIDEO: 16 to 3
            active_input(2),
            None,  # SWITCH_VIDEO: 3, again
            active_input(2),  # QUERY_ACTIVE_INPUT
            active_input(1),
        )
        sut = MediaSwitch(fake_device)
        assert sut.input_count == 2  # noqa: PLR2004
        fake_device.script(active_input(3))

        with pytest.raises(OSError, match="input_count is 2"):
            sut.update()

        assert sut.selected_source == 1

    def test_restoring_input_accepts_reports_above_detected_count(self) -> None:
        """An input selected on the switch meanwhile doesn't stop the restore."""
        fake_device = FakeDevice(
            active_input(ORIGINAL_SOURCE),
            None,  # SWITCH_VIDEO: 16
            active_input(15),
            None,  # SWITCH_VIDEO: 16, again
            active_input(15),  # QUERY_ACTIVE_INPUT
            active_input(16),  # SWITCH_VIDEO: original input
            active_input(ORIGINAL_SOURCE),
        )

        sut = MediaSwitch(fake_device)

        assert sut.selected_source == ORIGINAL_SOURCE


class TestUpdate:
    """Tests for `MediaSwitch.update`."""

    def test_reloads_state_from_device(self) -> None:
        """Updating picks up a source that was changed on the device."""
        (sut, fake_device) = create_media_switch()
        fake_device.script(active_input(NEW_SOURCE))

        sut.update()

        assert sut.selected_source == NEW_SOURCE
        assert fake_device.processed_instructions == [QUERY]

    @pytest.mark.parametrize(
        "failure",
        [*INVALID_RESPONSES, ConnectionLostError()],
        ids=[*INVALID_RESPONSE_IDS, "connection lost"],
    )
    def test_retries_after_failure(self, failure: Instruction | OSError | None) -> None:
        """One slow or invalid response, or lost connection, isn't an error."""
        (sut, fake_device) = create_media_switch()
        fake_device.script(failure, active_input(NEW_SOURCE))

        sut.update()

        assert sut.selected_source == NEW_SOURCE

    @pytest.mark.parametrize("response", INVALID_RESPONSES, ids=INVALID_RESPONSE_IDS)
    def test_raises_without_valid_response(self, response: Instruction | None) -> None:
        """The state is unchanged when the device never answers properly."""
        (sut, fake_device) = create_media_switch()
        fake_device.script(*[response] * UPDATE_ATTEMPTS, active_input(NEW_SOURCE))

        with pytest.raises(TimeoutError, match="valid response"):
            sut.update()

        assert sut.selected_source == ORIGINAL_SOURCE
        assert fake_device.processed_instructions == [QUERY] * UPDATE_ATTEMPTS

    def test_raises_when_connection_keeps_failing(self) -> None:
        """The last lost connection is reported."""
        (sut, fake_device) = create_media_switch()
        fake_device.script(*[ConnectionLostError()] * UPDATE_ATTEMPTS)

        with pytest.raises(ConnectionLostError):
            sut.update()

        assert sut.selected_source == ORIGINAL_SOURCE
        assert fake_device.processed_instructions == [QUERY] * UPDATE_ATTEMPTS

    def test_does_not_retry_when_connecting_fails(self) -> None:
        """A device that can't be reached is reported right away."""
        (sut, fake_device) = create_media_switch()
        fake_device.script(ConnectionRefusedError())

        with pytest.raises(ConnectionRefusedError):
            sut.update()

        assert fake_device.processed_instructions == [QUERY]

    def test_raises_for_input_above_input_count(self) -> None:
        """The state is unchanged, and a valid answer isn't asked for again."""
        (sut, fake_device) = create_media_switch()
        fake_device.script(active_input(INPUT_COUNT + 1), active_input(NEW_SOURCE))

        with pytest.raises(OSError, match=r"input 9 is selected, .* input_count is 8"):
            sut.update()

        assert sut.selected_source == ORIGINAL_SOURCE
        assert fake_device.processed_instructions == [QUERY]


class TestSelectSource:
    """Tests for `MediaSwitch.select_source`."""

    @pytest.mark.parametrize("source", [1, NEW_SOURCE, INPUT_COUNT])
    def test_selects_input(self, source: int) -> None:
        """Every input from the first to the last can be selected."""
        (sut, fake_device) = create_media_switch()
        fake_device.script(active_input(source))

        sut.select_source(source)

        assert sut.selected_source == source
        assert fake_device.processed_instructions == [switch_to(source)]

    @pytest.mark.parametrize("source", [-5, 0, INPUT_COUNT + 1, *NON_INTEGERS, None])
    def test_rejects_invalid_source(self, source: object) -> None:
        """The error gives the valid range, and nothing is sent."""
        (sut, fake_device) = create_media_switch()

        with pytest.raises(
            ValueError,
            match=rf"integer between 1 and 8, .* {re.escape(repr(source))}$",
        ):
            sut.select_source(cast("int", source))

        assert sut.selected_source == ORIGINAL_SOURCE
        assert fake_device.processed_instructions == []

    @pytest.mark.parametrize(
        "response",
        [*INVALID_RESPONSES, active_input(1)],
        ids=[*INVALID_RESPONSE_IDS, "another input"],
    )
    def test_succeeds_when_query_shows_that_input_changed(
        self, response: Instruction | None
    ) -> None:
        """The switch can change input without confirming it in time."""
        (sut, fake_device) = create_media_switch()
        fake_device.script(response, active_input(NEW_SOURCE))

        sut.select_source(NEW_SOURCE)

        assert sut.selected_source == NEW_SOURCE
        assert fake_device.processed_instructions == [switch_to(NEW_SOURCE), QUERY]

    def test_raises_when_query_shows_another_input(self) -> None:
        """The error names both inputs, and the state is what was reported."""
        (sut, fake_device) = create_media_switch()
        reported_source = 2
        fake_device.script(None, active_input(reported_source))

        with pytest.raises(OSError, match=r"change to input 4\. Input 2 is selected"):
            sut.select_source(NEW_SOURCE)

        assert sut.selected_source == reported_source

    def test_raises_when_switch_stays_silent(self) -> None:
        """Silence after both the request and the queries is an error."""
        (sut, _) = create_media_switch()

        with pytest.raises(TimeoutError):
            sut.select_source(NEW_SOURCE)

        assert sut.selected_source == ORIGINAL_SOURCE

    @pytest.mark.parametrize(
        "earlier_responses", [[], [None]], ids=["to the request", "to the query"]
    )
    def test_raises_for_input_above_input_count(
        self, earlier_responses: list[Instruction | None]
    ) -> None:
        """The state is unchanged, whichever answer reports the input."""
        (sut, fake_device) = create_media_switch()
        fake_device.script(*earlier_responses, active_input(INPUT_COUNT + 1))

        with pytest.raises(OSError, match=r"input 9 is selected, .* input_count is 8"):
            sut.select_source(NEW_SOURCE)

        assert sut.selected_source == ORIGINAL_SOURCE
        assert (
            fake_device.processed_instructions
            == [switch_to(NEW_SOURCE), QUERY][: len(earlier_responses) + 1]
        )

    def test_raises_when_connection_is_lost(self) -> None:
        """The request isn't sent again."""
        (sut, fake_device) = create_media_switch()
        fake_device.script(ConnectionLostError())

        with pytest.raises(ConnectionLostError):
            sut.select_source(NEW_SOURCE)

        assert sut.selected_source == ORIGINAL_SOURCE
        assert fake_device.processed_instructions == [switch_to(NEW_SOURCE)]


def mute_buzzer(sut: MediaSwitch) -> None:
    """Mute the buzzer."""
    sut.set_buzzer(Buzzer.MUTED)


def unmute_buzzer(sut: MediaSwitch) -> None:
    """Unmute the buzzer."""
    sut.set_buzzer(Buzzer.UNMUTED)


def set_led_timeout(sut: MediaSwitch) -> None:
    """Set the LED timeout to 30 seconds."""
    sut.set_led_timeout(LedTimeout.SECONDS_30)


@pytest.mark.parametrize(
    ("change_setting", "instruction"),
    [
        (mute_buzzer, Instruction(Command.MUTE_BUZZER, 0)),
        (unmute_buzzer, Instruction(Command.MUTE_BUZZER, 1)),
        (set_led_timeout, Instruction(Command.LED_TIMEOUT_SECONDS, 30)),
    ],
    ids=["mute buzzer", "unmute buzzer", "LED timeout"],
)
class TestSettings:
    """Tests for the settings, which a switch never responds to."""

    def test_accepts_silence(
        self, change_setting: Callable[[MediaSwitch], None], instruction: Instruction
    ) -> None:
        """A setting is sent once, and needs no response."""
        (sut, fake_device) = create_media_switch()

        change_setting(sut)

        assert fake_device.sent_instructions == [instruction]

    def test_raises_when_connection_is_lost(
        self, change_setting: Callable[[MediaSwitch], None], instruction: Instruction
    ) -> None:
        """The setting may not have reached the switch."""
        (sut, fake_device) = create_media_switch()
        fake_device.script(ConnectionLostError())

        with pytest.raises(ConnectionLostError):
            change_setting(sut)

        assert fake_device.sent_instructions == [instruction]


class TestSetBuzzer:
    """Tests for the values that `MediaSwitch.set_buzzer` accepts."""

    @pytest.mark.parametrize("buzzer", [True, False, 0, 1, None, "muted", "unmuted"])
    def test_rejects_other_values(self, buzzer: object) -> None:
        """Includes booleans, since `True` used to mean mute, and members' values."""
        (sut, fake_device) = create_media_switch()

        with pytest.raises(ValueError, match="must be a Buzzer member"):
            sut.set_buzzer(cast("Buzzer", buzzer))

        assert fake_device.sent_instructions == []


class TestSetLedTimeout:
    """Tests for the values that `MediaSwitch.set_led_timeout` accepts."""

    @pytest.mark.parametrize(
        ("led_timeout", "seconds"),
        [
            (LedTimeout.NEVER, 0),
            (LedTimeout.SECONDS_10, 10),
            (LedTimeout.SECONDS_30, 30),
        ],
    )
    def test_sends_seconds(self, led_timeout: LedTimeout, seconds: int) -> None:
        """Each timeout is sent as the number of seconds, with 0 for never."""
        (sut, fake_device) = create_media_switch()

        sut.set_led_timeout(led_timeout)

        assert fake_device.sent_instructions == [
            Instruction(Command.LED_TIMEOUT_SECONDS, seconds)
        ]

    @pytest.mark.parametrize(
        "led_timeout",
        [-1, 20, None, False, True, 0.0, 10.0, 30.0, 0, 10, 30],
    )
    def test_rejects_other_values(self, led_timeout: object) -> None:
        """Nothing is sent, so the LEDs aren't left on permanently by mistake."""
        (sut, fake_device) = create_media_switch()

        with pytest.raises(ValueError, match="must be a LedTimeout member"):
            sut.set_led_timeout(cast("LedTimeout", led_timeout))

        assert fake_device.sent_instructions == []
