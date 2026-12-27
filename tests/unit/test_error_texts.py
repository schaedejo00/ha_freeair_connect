"""Error texts are part of the integration."""

from datetime import datetime
from unittest.mock import patch

from FreeAir import Connect
import pytest

from tests.simulator.cloud import FakeCloud
from tests.simulator.payload import Values, encode, encrypt


def _local_client(error_state):
    client = Connect("99999", "secret", True)
    data = encrypt(encode(Values(error_state=error_state)), "secret")
    client.parse(data, datetime.now(), "2x14x0", "2x14x0")
    return client


def test_local_mode_needs_no_internet():
    """A request would block Home Assistant while it handles the data."""
    with patch("requests.Session.request", side_effect=AssertionError) as request:
        client = _local_client(13)
        assert client.error_text == {
            "en": "Flap extract air 2nd room",
            "de": "Klappe Abluft Zweitraum",
        }
    assert request.call_count == 0


@pytest.mark.parametrize("error_state", [0, 3, 19, 22, 31])
def test_no_text(error_state):
    """These numbers have no text."""
    assert _local_client(error_state).error_text == {}


def test_without_data():
    """There is no error before the first data."""
    assert Connect("99999", "secret").error_text == {}


def test_cloud():
    """The cloud is only asked for the data."""
    cloud = FakeCloud()
    cloud.device.values.error_state = 1
    cloud.upload()
    with patch("requests.Session.request", side_effect=cloud):
        client = Connect("99999", "secret")
        client.fetch()
    assert "8.700" in client.error_text["en"]
    assert [name for name, _ in cloud.requests] == ["login.php", "values.php"]
