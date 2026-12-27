"""Check the simulated device itself."""

from tests.simulator.device import COMFORT, TURBO, FakeDevice


def test_command_is_executed():
    """A command contains the comfort level and the operation mode."""
    device = FakeDevice()
    device.handle_control_response("heart__beat1153\n")
    assert device.commands == [(5, TURBO)]
    assert device.values.comfort_level == 5
    assert device.values.operation_mode == TURBO


def test_other_answers_are_ignored():
    """The cloud answers with "OK" if there is no command."""
    device = FakeDevice()
    device.handle_control_response("OK")
    device.handle_control_response("")
    assert device.commands == []


def test_turbo_ends():
    """Turbo ends after 30 minutes."""
    now = 0
    device = FakeDevice(clock=lambda: now)
    device.set_mode(TURBO)
    now = 30 * 60 - 1
    device.data_url()
    assert device.values.operation_mode == TURBO
    now = 30 * 60
    device.data_url()
    assert device.values.operation_mode == COMFORT
