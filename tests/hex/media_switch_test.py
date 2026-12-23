"""Tests for the Hex protocol media switch."""

import pytest

from teeheesmart.hex.io import Command, Instruction
from teeheesmart.hex.media_switch import MediaSwitch

from .fakes import FakeDevice


class TestMediaSwitch:
    """Tests for `MediaSwitch`."""

    def test_initializes_state_from_device(self) -> None:
        """The input count is the highest input that the device accepts."""
        input_count = 14
        output_count = 1
        selected_source = 3
        fake_device = FakeDevice()
        response_instructions = [
            [Instruction(Command.CURRENT_ACTIVE_INPUT, selected_source - 1)],
            [],  # SWITCH_VIDEO: 16
            [],  # SWITCH_VIDEO: 15
            [Instruction(Command.CURRENT_ACTIVE_INPUT, input_count - 1)],
            [Instruction(Command.CURRENT_ACTIVE_INPUT, selected_source - 1)],
        ]
        fake_device.response_instructions = response_instructions

        (sut, _) = self.create_media_switch(device=fake_device)

        assert sut.input_count == input_count
        assert sut.output_count == output_count
        assert sut.selected_source == selected_source

    def test_update_reloads_state_from_device(self) -> None:
        """Updating picks up a source that was changed on the device."""
        input_count = 16
        output_count = 1
        selected_source = 3
        selected_source2 = 12
        fake_device = FakeDevice()
        response_instructions = [
            [Instruction(Command.CURRENT_ACTIVE_INPUT, selected_source - 1)],
            [Instruction(Command.CURRENT_ACTIVE_INPUT, input_count - 1)],
            [Instruction(Command.CURRENT_ACTIVE_INPUT, selected_source - 1)],
            [Instruction(Command.CURRENT_ACTIVE_INPUT, selected_source2 - 1)],
        ]
        fake_device.response_instructions = response_instructions

        (sut, _) = self.create_media_switch(device=fake_device)

        assert sut.input_count == input_count
        assert sut.output_count == output_count
        assert sut.selected_source == selected_source

        # Device state changed
        sut.update()

        assert sut.input_count == input_count
        assert sut.output_count == output_count
        assert sut.selected_source == selected_source2

    def test_selected_source_sends_switch_video_instruction(self) -> None:
        """Selecting a source sends only the instruction to switch to it."""
        input_count = 16
        selected_source = 3
        fake_device = FakeDevice()
        response_instructions = [
            [Instruction(Command.CURRENT_ACTIVE_INPUT, selected_source - 1)],
            [Instruction(Command.CURRENT_ACTIVE_INPUT, input_count - 1)],
            [Instruction(Command.CURRENT_ACTIVE_INPUT, selected_source - 1)],
        ]
        expected = [Instruction(Command.SWITCH_VIDEO, selected_source)]
        fake_device.response_instructions = response_instructions

        (sut, _) = self.create_media_switch(device=fake_device)
        fake_device.clear_instructions()

        sut.select_source(selected_source)

        assert sut.selected_source == selected_source
        assert fake_device.processed_instructions == expected

    def test_selected_source_normalizes_negative_value_to_1(self) -> None:
        """A source below 1 selects the first input."""
        input_count = 8
        selected_source = -5
        expected_source = 1
        fake_device = FakeDevice()
        response_instructions = [
            [Instruction(Command.CURRENT_ACTIVE_INPUT, expected_source - 1)],
            [Instruction(Command.CURRENT_ACTIVE_INPUT, input_count - 1)],
            [Instruction(Command.CURRENT_ACTIVE_INPUT, expected_source - 1)],
        ]
        expected = [Instruction(Command.SWITCH_VIDEO, expected_source)]
        fake_device.response_instructions = response_instructions

        (sut, _) = self.create_media_switch(device=fake_device)
        fake_device.clear_instructions()

        sut.select_source(selected_source)

        assert sut.selected_source == expected_source
        assert fake_device.processed_instructions == expected

    def test_selected_source_normalizes_sources_above_max_to_last_input(self) -> None:
        """A source above the input count selects the last input."""
        input_count = 16
        initial_source = 3
        selected_source = 17
        expected_source = 16
        fake_device = FakeDevice()
        response_instructions = [
            [Instruction(Command.CURRENT_ACTIVE_INPUT, initial_source - 1)],
            [Instruction(Command.CURRENT_ACTIVE_INPUT, input_count - 1)],
            [Instruction(Command.CURRENT_ACTIVE_INPUT, initial_source - 1)],
        ]
        expected = [Instruction(Command.SWITCH_VIDEO, expected_source)]
        fake_device.response_instructions = response_instructions

        (sut, _) = self.create_media_switch(device=fake_device)
        fake_device.clear_instructions()
        fake_device.response_instructions = [
            [Instruction(Command.CURRENT_ACTIVE_INPUT, expected_source - 1)],
        ]

        sut.select_source(selected_source)

        assert sut.selected_source == expected_source
        assert fake_device.processed_instructions == expected

    def test_detection_does_not_select_input_1_when_initial_input_unknown(self) -> None:
        """Detection has no input to restore if the device didn't report one."""
        input_count = 4
        expected_video_switches = list(range(16, input_count - 1, -1))
        fake_device = FakeDevice()
        fake_device.response_instructions = [
            [],  # QUERY_ACTIVE_INPUT: no answer, so the starting input is unknown
            *[[] for _ in range(16 - input_count)],  # SWITCH_VIDEO: 16..5 rejected
            [Instruction(Command.CURRENT_ACTIVE_INPUT, input_count - 1)],
        ]

        sut = MediaSwitch(fake_device)

        assert sut.input_count == input_count
        actual_video_switches = [
            i.data_value
            for i in fake_device.processed_instructions
            if i.id == Command.SWITCH_VIDEO
        ]
        assert actual_video_switches == expected_video_switches

    def test_known_input_count_skips_detection(self) -> None:
        """A given input count is used without switching inputs to detect it."""
        input_count = 8
        selected_source = 3
        fake_device = FakeDevice()
        fake_device.response_instructions = [
            [Instruction(Command.CURRENT_ACTIVE_INPUT, selected_source - 1)],
        ]

        sut = MediaSwitch(fake_device, input_count=input_count)

        assert sut.input_count == input_count
        assert sut.selected_source == selected_source
        # Only the status query; no SWITCH_VIDEO probing
        assert fake_device.processed_instructions == [
            Instruction(Command.QUERY_ACTIVE_INPUT)
        ]

    @pytest.mark.parametrize("input_count", [0, 17, -1])
    def test_invalid_input_count_raises(self, input_count: int) -> None:
        """An input count outside the supported range is rejected."""
        with pytest.raises(ValueError, match="input_count must be between"):
            MediaSwitch(FakeDevice(), input_count=input_count)

    def create_media_switch(self, device: FakeDevice) -> tuple[MediaSwitch, FakeDevice]:
        """Return a media switch that uses the device, along with the device."""
        return (MediaSwitch(device), device)
