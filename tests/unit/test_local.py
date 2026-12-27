"""Commands in local server mode."""

import base64
from datetime import datetime
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from FreeAir import Connect
import pytest

from tests.simulator.device import COMFORT, TURBO, FakeDevice


class Setup:
    """Connect a client and a device without a server between them."""

    def __init__(self):
        """Start without any data."""
        self.device = FakeDevice()
        self.client = Connect(self.device.serial_no, self.device.password, True)

    def push(self):
        """Send the data of the device and return the shown level and mode."""
        query = urlsplit(self.device.data_url()).query
        value = parse_qs(query)["b"][0].replace(";", "=")
        data = base64.urlsafe_b64decode(value)
        self.client.parse(data, datetime.now(), "2x14x0", "2x14x0")
        return self.client.data.comfort_level, self.client.data.operation_mode

    def poll(self, lost=False):
        """Let the device ask for a command."""
        command = self.client.take_command()
        if command and not lost:
            self.device.handle_control_response("heart__beat11%d%d" % command)


@pytest.fixture(name="setup")
def fixture_setup():
    """Return a client that has already received data."""
    setup = Setup()
    setup.push()
    return setup


def test_no_command_without_a_change(setup):
    """Received data must not be sent back."""
    for _ in range(3):
        setup.poll()
        assert setup.push() == (3, COMFORT)
    assert setup.device.commands == []


def test_command_is_sent_once(setup):
    """A device may beep with every command."""
    setup.client.set_comfort_level(5)
    for _ in range(3):
        setup.poll()
        setup.push()
    assert setup.device.commands == [(5, COMFORT)]


def test_changes_are_combined(setup):
    """Send only the final state."""
    setup.client.set_comfort_level(4)
    setup.client.set_comfort_level(5)
    setup.client.set_operation_mode(TURBO)
    setup.poll()
    assert setup.device.commands == [(5, TURBO)]


def test_command_is_shown_before_it_is_confirmed(setup):
    """Old values must not appear while a command is on its way."""
    setup.client.set_comfort_level(5)
    assert setup.push() == (5, COMFORT)
    assert setup.client.data.is_comfort_level_assumed
    setup.poll()
    assert setup.push() == (5, COMFORT)
    assert not setup.client.data.is_comfort_level_assumed


def test_front_button(setup):
    """Show a change at the device and do not revert it."""
    setup.client.set_comfort_level(5)
    setup.poll()
    setup.push()
    setup.device.set_comfort_level(2)
    setup.device.set_mode(TURBO)
    assert setup.push() == (2, TURBO)
    setup.poll()
    setup.client.set_comfort_level(1)
    setup.poll()
    assert setup.device.commands == [(5, COMFORT), (1, TURBO)]


def test_unconfirmed_command(setup, caplog):
    """Show the real value if the device ignores a command."""
    setup.client.set_comfort_level(5)
    setup.poll(lost=True)
    assert setup.push() == (5, COMFORT)
    assert "did not confirm" not in caplog.text
    assert setup.push() == (3, COMFORT)
    assert "did not confirm" in caplog.text
    setup.poll()
    assert setup.device.commands == []


def test_comfort_reported_as_zero(setup, caplog):
    """The device uses both 0 and 1 for the comfort mode."""
    setup.client.set_comfort_level(5)
    setup.poll()
    setup.device.values.operation_mode = 0
    setup.push()
    assert not setup.client.data.is_comfort_level_assumed
    assert "did not confirm" not in caplog.text


def test_late_turbo_is_not_started(setup):
    """Do not start turbo if the device did not ask for commands for a long time."""
    with patch("time.monotonic", return_value=1000):
        setup.client.set_operation_mode(TURBO)
    with patch("time.monotonic", return_value=1000 + 30 * 60):
        assert setup.push() == (3, COMFORT)
    setup.poll()
    assert TURBO not in [mode for _, mode in setup.device.commands]


def test_invalid_level_is_not_sent(setup):
    """With a wrong password, the data can contain levels that do not exist."""
    setup.device.set_comfort_level(7)
    setup.push()
    with pytest.raises(Exception, match="No valid data"):
        setup.client.set_operation_mode(TURBO)
    setup.poll()
    assert setup.device.commands == []


def test_command_without_any_data():
    """The other value is unknown, so there is nothing sensible to send."""
    setup = Setup()
    with pytest.raises(Exception, match="No valid data"):
        setup.client.set_comfort_level(5)
    setup.poll()
    assert setup.device.commands == []
