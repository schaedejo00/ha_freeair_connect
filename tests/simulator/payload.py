"""Encode measurements the way a freeAir device does.

The layout is written down here a second time on purpose. Reusing the decoder of the
integration would hide mistakes, because both sides would contain the same one.
"""

import base64
from dataclasses import dataclass, fields

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

PAYLOAD_SIZE = 48

IV_AES128 = bytes(range(16))
IV_AES256 = b"0123456789012345"

# Field name -> (byte, first bit, number of bits), least significant part first.
LAYOUT = {
    "humidity_outdoor_rel": [(0, 0, 8)],
    "humidity_extract_rel": [(1, 0, 8)],
    "temp_supply": [(2, 0, 7), (29, 0, 4)],
    "temp_outdoor": [(3, 0, 7), (32, 0, 4)],
    "temp_exhaust": [(4, 0, 7), (31, 0, 4)],
    "temp_extract": [(5, 0, 7), (30, 0, 4)],
    "temp_virt_sup_exit": [(6, 0, 7), (33, 0, 4)],
    "fan_speed_extract": [(7, 0, 7), (36, 0, 5)],
    "dip_switch": [(8, 0, 7), (36, 6, 1)],
    "fan_speed_supply": [(9, 0, 7), (37, 0, 5)],
    "co2_extract": [(13, 0, 7), (36, 5, 1)],
    "operating_hours": [(14, 0, 7), (15, 0, 7), (40, 0, 4)],
    "filter_hours": [(16, 0, 7), (17, 0, 7), (40, 4, 2)],
    "board_version": [(22, 0, 8)],
    "error_state": [(24, 0, 5)],
    "error_code": [(12, 0, 7), (40, 6, 1)],
    "vent_pos_supply": [(25, 0, 5)],
    "vent_pos_extract": [(26, 0, 5)],
    "vent_pos_bath": [(27, 0, 5)],
    "vent_pos_bypass": [(28, 0, 5)],
    "comfort_level": [(29, 4, 3)],
    "operation_mode": [(30, 4, 3)],
    "control_auto": [(31, 4, 3)],
    "air_pressure": [(34, 0, 4), (39, 0, 5)],
    "air_flow_avg": [(35, 0, 5)],
    "fan_speed": [(38, 0, 4)],
}


@dataclass
class Values:
    """Measurements in the units shown to the user."""

    humidity_outdoor_rel: int = 80
    humidity_extract_rel: int = 55
    temp_supply: float = 18.5
    temp_outdoor: float = 7.875
    temp_exhaust: float = 9.0
    temp_extract: float = 20.5
    temp_virt_sup_exit: float = 18.5
    fan_speed_extract: int = 1100
    fan_speed_supply: int = 1000
    dip_switch: int = 0
    co2_extract: int = 880
    operating_hours: int = 20000
    filter_hours: int = 2000
    board_version: int = 10
    error_state: int = 0
    error_code: int = 0
    vent_pos_supply: int = 20
    vent_pos_extract: int = 20
    vent_pos_bath: int = 0
    vent_pos_bypass: int = 0
    comfort_level: int = 3
    operation_mode: int = 1
    control_auto: int = 0
    air_pressure: int = 1008
    air_flow_avg: int = 20
    fan_speed: int = 3
    rssi: int = -60


def _to_raw(name, value):
    """Convert a displayed value to the number stored in the payload."""
    if name.startswith("temp_"):
        return int(value * 8)
    if name == "co2_extract":
        return value // 16
    if name == "air_pressure":
        return value - 700
    if name == "comfort_level":
        return value - 1
    return value


def encode(values, aes256=False):
    """Return the unencrypted payload."""
    data = bytearray(PAYLOAD_SIZE)
    for field in fields(values):
        value = getattr(values, field.name)
        if field.name == "rssi":
            # The position depends on the encryption, not on the values.
            data[43 if aes256 else 47] = value & 0xFF
            continue
        raw = _to_raw(field.name, value)
        for byte, first_bit, bits in LAYOUT[field.name]:
            data[byte] |= (raw & ((1 << bits) - 1)) << first_bit
            raw >>= bits
    return bytes(data)


def encrypt(data, password, aes256=False):
    """Encrypt a payload. The password, filled up with "0", is the key."""
    key = password.ljust(32 if aes256 else 16, "0").encode()
    iv = IV_AES256 if aes256 else IV_AES128
    encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    return encryptor.update(data) + encryptor.finalize()


def to_query_value(encrypted):
    """Encode a payload for the URL. The device uses ";" instead of "="."""
    return base64.urlsafe_b64encode(encrypted).decode().replace("=", ";")
