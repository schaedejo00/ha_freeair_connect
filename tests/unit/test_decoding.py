"""Decode payloads of the simulated device."""

import base64
from dataclasses import asdict
from datetime import datetime

from FreeAir import Connect, Data
import pytest

from tests.simulator.payload import Values, encode, encrypt

NOW = datetime(2026, 1, 2, 3, 4, 5)
PASSWORD = "secret"


def decode_local(values):
    """Decode a payload received in local server mode, even with impossible values."""
    client = Connect("99999", PASSWORD, server_mode=True)
    encrypted = encrypt(encode(values), PASSWORD)
    data = client._decrypt(encrypted, crypt256=False)
    return Data(data, NOW, "2x14x0", "2x14x0", crypt256=False)


def decode_cloud(values, version, aes256):
    """Decode a payload received from the cloud."""
    client = Connect("99999", PASSWORD)
    encrypted = encrypt(encode(values, aes256), PASSWORD, aes256)
    return client._parse(base64.b64encode(encrypted), NOW, version, version)


def assert_values(data, values):
    """Compare all values, not only the first difference."""
    expected = asdict(values)
    assert {name: getattr(data, name) for name in expected} == expected


def test_payload_layout():
    """Check single bytes by hand, so that the simulator itself is verified."""
    data = encode(Values(temp_outdoor=-5.0, comfort_level=3, air_pressure=1008))
    # -5.0 * 8 = -40 = 0b1111_1011000 in 11 bits
    assert data[3] == 0b1011000
    assert data[32] == 0b1111
    # 1008 - 700 = 308 = 0b10011_0100
    assert data[34] == 0b0100
    assert data[39] == 0b10011
    # Level 3 is stored as 2 above the four bits of the supply temperature.
    assert data[29] >> 4 == 2


def test_local():
    """Local server mode always uses AES-128."""
    values = Values()
    assert_values(decode_local(values), values)


@pytest.mark.parametrize("error_code", [1, 127, 128, 255])
def test_error_code(error_code):
    """The error code is split into two parts."""
    values = Values(error_code=error_code)
    assert_values(decode_local(values), values)


@pytest.mark.parametrize(
    ("version", "aes256"),
    [("2x9x0", False), ("2x13x0", False), ("2x14x0", True), ("2x24x0", True)],
)
def test_cloud(version, aes256):
    """The firmware version selects the encryption."""
    values = Values()
    assert_values(decode_cloud(values, version, aes256), values)


@pytest.mark.parametrize("temperature", [-89.125, -0.125, 0.0, 56.75, 85.0])
def test_temperatures(temperature):
    """Decode negative and extreme temperatures."""
    values = Values(
        temp_supply=temperature,
        temp_outdoor=temperature,
        temp_exhaust=temperature,
        temp_extract=temperature,
        temp_virt_sup_exit=temperature,
    )
    assert_values(decode_local(values), values)


def test_largest_values():
    """Use all bits of the values that are split over several bytes."""
    values = Values(
        fan_speed_extract=4095,
        fan_speed_supply=4095,
        dip_switch=255,
        co2_extract=4080,
        operating_hours=262143,
        filter_hours=65535,
        air_pressure=1211,
        vent_pos_supply=31,
        vent_pos_extract=30,
        vent_pos_bath=29,
        vent_pos_bypass=28,
        rssi=-128,
    )
    assert_values(decode_local(values), values)


def test_trailing_zeros():
    """Zero is a normal value and not a padding."""
    values = Values(rssi=0)
    assert_values(decode_local(values), values)


def test_all_fields_are_readable():
    """Read every value, like test.py does."""
    data = decode_cloud(Values(), "2x14x0", True)
    for name in dir(data):
        if not name.startswith("_"):
            getattr(data, name)


@pytest.mark.parametrize(
    ("dip_switch", "air_flow"), [(0, 0), (1, 30), (2, 60), (3, 100), (255, 100)]
)
def test_air_flow_2nd_room(dip_switch, air_flow):
    """The other DIP switches do not matter."""
    data = decode_local(Values(dip_switch=dip_switch))
    assert data.air_flow_2nd_room == air_flow


@pytest.mark.parametrize(
    ("code", "area"),
    [(0, 20), (1, 25), (2, 35), (3, 45), (4, 60), (5, 75), (6, 30), (7, 50)],
)
def test_room_area(code, area):
    """The other DIP switches do not matter."""
    for others in (0, 0b10001111):
        data = decode_local(Values(dip_switch=code << 4 | others))
        assert data.room_area == area


@pytest.mark.parametrize(
    ("fan_speed", "temp_supply", "heat_recovery", "energy_savings"),
    [(4, 18.0, 80, 107), (4, 18.25, 83, 110), (6, 18.125, 81, 163), (0, 18.0, 0, 0)],
)
def test_heat_recovery(fan_speed, temp_supply, heat_recovery, energy_savings):
    """Calculate the same integers as the device."""
    values = Values(
        temp_extract=20.0,
        temp_outdoor=10.0,
        temp_supply=temp_supply,
        fan_speed=fan_speed,
        air_flow_avg=0,
    )
    data = decode_local(values)
    assert data.heat_recovery == heat_recovery
    assert data.energy_savings == energy_savings
