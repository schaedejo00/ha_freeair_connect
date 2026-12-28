"""Detect a wrong password in local server mode."""

from datetime import datetime
import random

from FreeAir import Connect
import pytest

from tests.simulator.payload import Values, encode, encrypt

ONE_FAULT = Values(co2_extract=0)
TWO_FAULTS = Values(co2_extract=0, humidity_extract_rel=255)


def _parse(client, values=None, password="secret"):
    data = encrypt(encode(values or Values()), password)
    return client.parse(data, datetime.now(), "2x14x0", "2x14x0")


@pytest.fixture(name="client")
def fixture_client():
    """Return a client that has not received any data."""
    return Connect("99999", "secret", True)


def test_right_password(client):
    """The first flawless packet is enough."""
    assert _parse(client) is client.data is not None
    assert not client.is_password_wrong


def test_wrong_password(client):
    """Never show random values."""
    for _ in range(3):
        assert not client.is_password_wrong
        assert _parse(client, password="other") is None
    assert client.is_password_wrong
    assert client.data is None


def test_single_bad_packet(client):
    """Keep the last data."""
    _parse(client)
    data = client.data
    assert _parse(client, TWO_FAULTS) is None
    assert client.data is data
    _parse(client)
    assert not client.is_password_wrong


def test_password_changed_at_the_device(client):
    """Detect it although the password was right before."""
    _parse(client)
    for _ in range(3):
        _parse(client, password="other")
    assert client.is_password_wrong
    # The old password is valid again.
    assert _parse(client) is not None
    assert not client.is_password_wrong


def test_defective_sensor(client):
    """One permanently implausible value does not block the others."""
    assert _parse(client, ONE_FAULT) is None
    assert _parse(client, ONE_FAULT) is None
    assert _parse(client, ONE_FAULT) is not None
    assert _parse(client, ONE_FAULT) is not None


@pytest.mark.parametrize(
    "values",
    [
        Values(temp_outdoor=-89, temp_supply=-60, temp_exhaust=-70),
        Values(temp_extract=80, temp_outdoor=60, error_state=21),
        Values(co2_extract=4080, error_state=20),
        Values(operating_hours=262143, filter_hours=65535),
        Values(air_pressure=700, humidity_outdoor_rel=100, humidity_extract_rel=0),
        Values(fan_speed_supply=0, fan_speed_extract=0, fan_speed=0, error_state=17),
        Values(operation_mode=5, comfort_level=5),
        # Sent by a real device while it was connecting to the WiFi
        Values(rssi=7),
    ],
)
def test_extreme_values_are_plausible(client, values):
    """Extreme but possible values must not look like a wrong password."""
    assert _parse(client, values) is not None


def test_random_passwords():
    """Measure how often wrong passwords are not detected."""
    rng = random.Random(1)
    data = encrypt(encode(Values()), "secret")
    shown = undetected = 0
    for number in range(3000):
        client = Connect("99999", f"wrong{number}", True)
        for _ in range(3):
            # The first block changes the following ones.
            packet = rng.randbytes(16) + data[16:]
            if client.parse(packet, datetime.now(), "2x14x0", "2x14x0"):
                shown += 1
        undetected += not client.is_password_wrong
    assert shown / 9000 < 0.004
    assert undetected / 3000 < 0.08
