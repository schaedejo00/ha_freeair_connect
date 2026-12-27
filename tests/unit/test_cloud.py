"""Requests to the cloud."""

from unittest.mock import patch

from FreeAir import Connect
import pytest

from tests.simulator.cloud import FakeCloud
from tests.simulator.device import COMFORT, SLEEP, TURBO, TURBO_COOL


@pytest.fixture(name="cloud")
def fixture_cloud():
    """Replace freeair-connect.de."""
    cloud = FakeCloud()
    with patch("requests.Session.request", side_effect=cloud):
        yield cloud


@pytest.fixture(name="client")
def fixture_client(cloud):
    """Return a client that has already received data."""
    client = Connect(cloud.device.serial_no, cloud.device.password)
    client.fetch()
    return client


def _state(client):
    return client.data.comfort_level, client.data.operation_mode


def test_requests_have_a_timeout(cloud, client):
    """A server that does not answer must not block forever."""
    client.set_comfort_level(4)
    assert {name for name, _ in cloud.requests} >= {
        "login.php",
        "values.php",
        "button.php",
    }
    assert all(kwargs.get("timeout") for _, kwargs in cloud.requests)


def test_command_is_kept_until_new_data(cloud, client):
    """Old data must not hide a command, but new data wins."""
    client.set_comfort_level(5)
    client.fetch()
    assert _state(client) == (5, COMFORT)
    assert client.data.is_comfort_level_assumed
    assert not client.data.is_operation_mode_assumed

    cloud.device.set_comfort_level(2)
    cloud.upload()
    client.fetch()
    assert _state(client) == (2, COMFORT)
    assert not client.data.is_comfort_level_assumed


def test_command_contains_latest_mode(cloud, client):
    """A change of the level must not repeat an old mode."""
    client.set_operation_mode(SLEEP)
    cloud.device.set_mode(COMFORT)
    cloud.upload()
    client.fetch()
    client.set_comfort_level(4)
    assert cloud.device.commands == [(3, SLEEP), (4, COMFORT)]


@pytest.mark.parametrize(
    ("mode", "minutes"), [(SLEEP, 90), (TURBO, 30), (TURBO_COOL, 180)]
)
def test_mode_ends_without_new_data(cloud, client, mode, minutes):
    """The device ends these modes itself, although the data is still old."""
    with patch("time.monotonic", return_value=1000):
        client.set_operation_mode(mode)
    with patch("time.monotonic", return_value=999 + minutes * 60):
        client.fetch()
        assert _state(client) == (3, mode)
    with patch("time.monotonic", return_value=1000 + minutes * 60):
        client.fetch()
        assert _state(client) == (3, COMFORT)
        client.set_comfort_level(4)
    assert cloud.device.commands == [(3, mode), (4, COMFORT)]


def test_failed_command_is_not_shown(cloud, client):
    """Keep the old value if the cloud did not receive the command."""
    cloud.online = False
    with pytest.raises(OSError):
        client.set_comfort_level(5)
    assert _state(client) == (3, COMFORT)


def test_values_survive_a_failed_request(cloud, client):
    """A command is possible although the last request failed."""
    cloud.online = False
    client.fetch()
    assert client.data is None
    cloud.online = True
    client.set_comfort_level(5)
    assert cloud.device.commands == [(5, COMFORT)]


def test_command_without_any_data(cloud):
    """The other value is unknown, so there is nothing sensible to send."""
    client = Connect(cloud.device.serial_no, cloud.device.password)
    with pytest.raises(Exception, match="No data received"):
        client.set_comfort_level(5)
    assert cloud.device.commands == []


def test_service_mode_is_not_sent(cloud, client):
    """Only modes that a user can select are sent."""
    cloud.device.values.operation_mode = 5
    cloud.upload()
    client.fetch()
    client.set_comfort_level(4)
    assert cloud.device.commands == [(4, COMFORT)]
