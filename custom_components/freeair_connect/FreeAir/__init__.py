import base64
import logging
import math
import time
from datetime import datetime

import requests
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .error_texts import ERROR_TEXTS

_LOGGER = logging.getLogger(__name__)


class _BitSlice:
    def __init__(self, bytepos, bitoffset, length):
        self._bytepos = bytepos
        self._bitoffset = bitoffset
        self._length = length  # in bits

    def get_bit_string(self, bitstr):
        bits = "{:0{}b}".format(bitstr[self._bytepos], 8)
        offset = 8 - self._bitoffset - self._length
        return bits[offset : offset + self._length]


_OperationModeMap = {
    0: "comfort",
    1: "comfort",
    2: "sleep",
    3: "turbo",
    4: "turbo_cool",
    5: "service",
    6: "test",
    7: "manufacturer",
}

# The device returns to comfort mode by itself after this time (seconds).
_OPERATION_MODE_DURATION = {2: 90 * 60, 3: 30 * 60, 4: 180 * 60}

_ControlAutoMap = {
    0: "min_ventilation",
    1: "humidity_reduction_rel",
    2: "humidity_reduction_abs",
    3: "active_cooling",
    4: "co2_reduction",
    5: "water_insertion",
    6: "outdoor_temp_lt_22_degc",
    7: "humidity_input",
}


class Data:
    def __init__(self, rawdata, timestamp, version, version_fa100, crypt256):
        self._data = rawdata
        self._timestamp = timestamp
        self._version = version
        self._version_fa100 = version_fa100
        # Encryption actually used for this payload.
        self._crypt256 = crypt256
        self._assumed_states = {}

    def set_comfort_level(self, value):
        self._assumed_states["comfort_level"] = value

    @property
    def is_comfort_level_assumed(self):
        return "comfort_level" in self._assumed_states

    def set_operation_mode(self, value):
        self._assumed_states["operation_mode"] = value

    @property
    def is_operation_mode_assumed(self):
        return "operation_mode" in self._assumed_states

    @property
    def raw_data(self):
        """Decrypted data as sent by the device."""
        return self._data

    @property
    def timestamp(self):
        return self._timestamp

    @property
    def version(self):
        return self._version.replace("x", ".")

    @property
    def version_fa100(self):
        return self._version_fa100.replace("x", ".")

    @property
    def humidity_outdoor_rel(self):
        return self._data[0]

    @property
    def humidity_extract_rel(self):
        return self._data[1]

    @property
    def s1(self):
        return self._data[41]

    @property
    def s2(self):
        return self._data[42]

    @property
    def s3(self):
        return self._data[43]

    @property
    def s4(self):
        return self._data[44]

    @property
    def s5(self):
        return self._data[45]

    @property
    def s6(self):
        return self._data[46]

    @property
    def temp_supply(self):
        val = self._extract([_BitSlice(29, 0, 4), _BitSlice(2, 0, 7)])
        return self._as_signed(val, 11) / 8

    @property
    def temp_outdoor(self):
        val = self._extract([_BitSlice(32, 0, 4), _BitSlice(3, 0, 7)])
        return self._as_signed(val, 11) / 8

    @property
    def temp_exhaust(self):
        val = self._extract([_BitSlice(31, 0, 4), _BitSlice(4, 0, 7)])
        return self._as_signed(val, 11) / 8

    @property
    def temp_extract(self):
        val = self._extract([_BitSlice(30, 0, 4), _BitSlice(5, 0, 7)])
        return self._as_signed(val, 11) / 8

    @property
    def temp_virt_sup_exit(self):
        val = self._extract([_BitSlice(33, 0, 4), _BitSlice(6, 0, 7)])
        return self._as_signed(val, 11) / 8

    @property
    def co2_extract(self):
        return self._extract([_BitSlice(36, 5, 1), _BitSlice(13, 0, 7)]) * 16

    @property
    def air_pressure(self):
        return self._extract([_BitSlice(39, 0, 5), _BitSlice(34, 0, 4)]) + 700

    @property
    def comfort_level(self):
        return self._assumed_states.get(
            "comfort_level", self._extract([_BitSlice(29, 4, 3)]) + 1
        )

    @property
    def operation_mode(self):  # = "State"
        return self._assumed_states.get(
            "operation_mode", self._extract([_BitSlice(30, 4, 3)])
        )

    @property
    def operation_mode_str(self):
        return _OperationModeMap.get(self.operation_mode)

    @property
    def humidity_reduction_mode(self):
        return bool(self._extract([_BitSlice(37, 5, 1)]))

    @property
    def fan_lim_2nd_room(self):
        return bool(self._extract([_BitSlice(35, 6, 1)]))

    @property
    def b_2nd_room_only_20(self):
        return bool(self._extract([_BitSlice(35, 5, 1)]))

    @property
    def summer_cooling(self):
        return bool(self._extract([_BitSlice(37, 6, 1)]))

    @property
    def error_state(self):
        return self._extract([_BitSlice(24, 0, 5)])

    @property
    def fan_speed(self):
        return self._extract([_BitSlice(38, 0, 4)])

    @property
    def fan_speed_supply(self):  # TODO: is this supply?
        return self._extract([_BitSlice(37, 0, 5), _BitSlice(9, 0, 7)])

    @property
    def fan_speed_extract(self):
        return self._extract([_BitSlice(36, 0, 5), _BitSlice(7, 0, 7)])

    @property
    def air_flow_avg(self):
        return self._extract([_BitSlice(35, 0, 5)])

    @property
    def air_flow(self):
        return self.fan_speed * 10 if self.fan_speed > 2 else self.air_flow_avg

    @property
    def filter_supply_full(self):
        return bool(self._extract([_BitSlice(34, 5, 1)]))

    @property
    def filter_extract_full(self):
        return bool(self._extract([_BitSlice(34, 6, 1)]))

    @property
    def vent_pos_extract(self):
        return self._extract([_BitSlice(26, 0, 5)])

    @property
    def vent_pos_bath(self):
        return self._extract([_BitSlice(27, 0, 5)])

    @property
    def vent_pos_supply(self):
        return self._extract([_BitSlice(25, 0, 5)])

    @property
    def vent_pos_bypass(self):
        return self._extract([_BitSlice(28, 0, 5)])

    @property
    def control_auto(self):
        return self._extract([_BitSlice(31, 4, 3)])

    @property
    def control_auto_str(self):
        return _ControlAutoMap.get(self.control_auto)

    @property
    def dip_switch(self):
        return self._extract([_BitSlice(36, 6, 1), _BitSlice(8, 0, 7)])

    @property
    def room_area(self):
        """Area of the room as set with the DIP switches."""
        return (20, 25, 35, 45, 60, 75, 30, 50)[self.dip_switch >> 4 & 7]

    @property
    def air_flow_2nd_room(self):
        """Air flow from the second room as set with the DIP switches."""
        return (0, 30, 60, 100)[self.dip_switch & 3]

    @property
    def defrost_exhaust(self):
        return self._extract([_BitSlice(24, 5, 2)])

    @property
    def control_set_supply_vent(self):
        return self._extract([_BitSlice(25, 5, 2)])

    @property
    def control_set_ext_vent(self):
        return self._extract([_BitSlice(26, 5, 2)])

    @property
    def control_set_2nd_vent(self):
        return self._extract([_BitSlice(27, 5, 2)])

    @property
    def control_set_bypass_vent(self):
        return self._extract([_BitSlice(28, 5, 2)])

    @property
    def error_file_nbr(self):
        return self._extract([_BitSlice(23, 0, 6)])

    @property
    def error_line_nbr(self):
        return self._extract(
            [_BitSlice(39, 5, 2), _BitSlice(10, 0, 7), _BitSlice(11, 0, 7)]
        )

    @property
    def error_code(self):
        return self._extract([_BitSlice(40, 6, 1), _BitSlice(12, 0, 7)])

    @property
    def filter_hours(self):
        return self._extract(
            [_BitSlice(40, 4, 2), _BitSlice(17, 0, 7), _BitSlice(16, 0, 7)]
        )

    @property
    def operating_hours(self):
        return self._extract(
            [_BitSlice(40, 0, 4), _BitSlice(15, 0, 7), _BitSlice(14, 0, 7)]
        )

    @property
    def board_version(self):
        return self._data[22]

    @property
    def deicing(self):
        return bool(self._extract([_BitSlice(23, 6, 1)]))

    @property
    def fsc(self):
        return self._extract([_BitSlice(38, 4, 1), _BitSlice(18, 0, 7)])

    @property
    def fec(self):
        return self._extract([_BitSlice(38, 5, 1), _BitSlice(19, 0, 7)])

    @property
    def csu(self):
        return self._extract([_BitSlice(38, 6, 1), _BitSlice(20, 0, 7)])

    @property
    def cfa(self):
        return self._extract([_BitSlice(34, 4, 1), _BitSlice(21, 0, 7)])

    @property
    def rssi(self):
        # AES-256 firmware stores RSSI at byte 43; AES-128 at byte 47
        byte_pos = 43 if self._crypt256 else 47
        return self._as_signed(self._data[byte_pos], 8)

    @property
    def filter_status_supply(self):
        filter_rpms = [
            [20, 870, 1510],
            [30, 1e3, 1640],
            [40, 1230, 1870],
            [50, 1460, 2100],
            [60, 1690, 2410],
            [70, 1910, 2630],
            [85, 2230, 2950],
            [100, 2540, 3260],
            [0, 0, 0],
        ]
        return self._filter_status(self.fan_speed_supply, filter_rpms)

    @property
    def filter_status_extract(self):
        filter_rpms = [
            [20, 920, 1560],
            [30, 1040, 1680],
            [40, 1260, 1900],
            [50, 1480, 2200],
            [60, 1700, 2420],
            [70, 1910, 2710],
            [85, 2210, 2930],
            [100, 2480, 3200],
            [0, 0, 0],
        ]
        return self._filter_status(self.fan_speed_extract, filter_rpms)

    @property
    def energy_savings(self):
        if self.temp_extract - self.temp_outdoor < 2:
            return 0

        return self._round(self.air_flow * (self.temp_supply - self.temp_outdoor) / 3)

    @property
    def heat_recovery(self):
        if self.air_flow == 0:
            return 0

        if self.temp_extract - self.temp_outdoor < 2:
            return 100

        return self._round(
            100
            * (self.temp_supply - self.temp_outdoor)
            / (self.temp_extract - self.temp_outdoor)
        )

    def _round(self, value):
        """Round to an integer like the device does."""
        return math.floor(value + 0.5)

    def count_implausible_values(self):
        """Count values that a device cannot send.

        The data has no checksum. After decryption with a wrong password, it
        consists of random values.
        """
        plausible = [
            0 <= self.humidity_outdoor_rel <= 100,
            0 <= self.humidity_extract_rel <= 100,
            -90 <= self.temp_supply <= 100,
            -90 <= self.temp_outdoor <= 100,
            -90 <= self.temp_exhaust <= 100,
            -90 <= self.temp_virt_sup_exit <= 100,
            -50 <= self.temp_extract <= 100,
            250 <= self.co2_extract <= 4080,
            700 <= self.air_pressure <= 1085,
            1 <= self.comfort_level <= 5,
            0 <= self.operation_mode <= 5,
            0 <= self.fan_speed <= 10,
            0 <= self.fan_speed_supply <= 3600,
            0 <= self.fan_speed_extract <= 3600,
            self.filter_hours <= self.operating_hours,
            self.error_state in ERROR_TEXTS or self.error_state in (0, 22),
        ]
        return plausible.count(False)

    def _as_signed(self, value, potenz):
        maxUn = 2**potenz
        if value >= maxUn / 2:
            value = value - maxUn
        return value

    def _extract(self, bitslicelist):
        result = ""
        for s in bitslicelist:
            result += s.get_bit_string(self._data)
        return int(result, 2)

    def _filter_status(self, fan_rpm, filter_rpms):
        fan_speed = self.fan_speed * 10
        for e in filter_rpms:
            if e[0] < fan_speed:
                continue
            diff = e[2] - e[1]
            if fan_rpm < e[1] - diff / 2:
                return 0
            if fan_rpm < e[1] + diff * 0.4:
                return 1
            if fan_rpm < e[1] + diff * 0.7:
                return 2
            if fan_rpm < e[1] + diff * 0.95:
                return 3
            return 4
        return None


_BASE_URL = "https://freeair-connect.de/api"

_TIMEOUT = 30  # seconds

_IV_AES128 = bytes(range(16))
_IV_AES256 = b"0123456789012345"

_DEFAULT_HEADERS = {
    "Accept-Encoding": "gzip, deflate",
}


class WrongPasswordError(Exception):
    pass


class Connect:
    def __init__(self, serial_no, password, server_mode=False):
        self._serial_no = serial_no
        self._password = password
        self._server_mode = server_mode
        self._fetchtime = None
        self._fad = None
        self._session = requests.Session()
        self._session.headers.update(_DEFAULT_HEADERS)
        # Latest known values, either from the device or from a newer command.
        self._comfort_level = None
        self._operation_mode = None
        self._operation_mode_since = None
        # Server mode: a command waits until the device asks for it.
        self._command_pending = False
        self._packets_until_confirmation = 0
        # Server mode: consecutive packets with plausible or implausible data
        self._good_packets = 0
        self._bad_packets = 0
        self._password_confirmed = False

    @property
    def fetchtime(self):
        """Return last fetch time."""
        return self._fetchtime

    @property
    def data(self):
        return self._fad

    @property
    def error_text(self):
        if self._fad is None:
            return {}
        return ERROR_TEXTS.get(self._fad.error_state, {})

    def login(self):
        r = self._session.post(
            f"{_BASE_URL}/login.php",
            data={"serialnumber": self._serial_no, "serial_password": self._password},
            timeout=_TIMEOUT,
        )
        r.raise_for_status()
        response = r.json()
        if not response.get("showLogout"):
            raise WrongPasswordError(f"Login failed: {response.get('serverMessage', 'unknown error')}")

    def fetch(self):
        """Like update, but log errors instead of raising them."""
        try:
            self.update()
        except Exception as error:
            self._fad = None
            _LOGGER.error(f"fetch failed for SN {self._serial_no}: {error}")

    def update(self):
        """Get the latest data from the cloud."""
        self.login()
        entry = self._fetch_data()
        if entry is None:
            raise Exception("No data received")

        encrypted_data = entry["log"]
        timestamp = datetime.strptime(entry["timestamp"], "%Y-%m-%d %H:%M:%S")
        version = entry["versionCC3200"]
        version_fa100 = entry["versionMain"]

        fad = self._parse(encrypted_data, timestamp, version, version_fa100)
        if timestamp != self._fetchtime:
            self._set_latest(fad.comfort_level, fad.operation_mode)
            self._fetchtime = timestamp
        else:
            # The cloud returns the same data until the device sends new data.
            self._apply_latest(fad)
        self._fad = fad

    def _set_latest(self, comfort_level, operation_mode):
        self._comfort_level = comfort_level
        self._operation_mode = operation_mode
        self._operation_mode_since = time.monotonic()

    def _apply_latest(self, fad):
        """Replace outdated values by the latest known ones."""
        duration = _OPERATION_MODE_DURATION.get(self._operation_mode)
        if duration and time.monotonic() - self._operation_mode_since >= duration:
            self._operation_mode = 1

        if fad.comfort_level != self._comfort_level:
            fad.set_comfort_level(self._comfort_level)
        if fad.operation_mode != self._operation_mode:
            fad.set_operation_mode(self._operation_mode)

    def _fetch_data(self):
        r = self._session.get(
            f"{_BASE_URL}/values.php",
            params={"serialnumber": self._serial_no},
            timeout=_TIMEOUT,
        )
        r.raise_for_status()
        entries = r.json()
        return next((e for e in entries if e.get("type") == 1), None)

    def parse(self, encrypted_bytes, timestamp, version, version_fa100):
        """Decrypt and parse raw bytes pushed by the device (server mode).

        Return None if the password seems to be wrong.
        """
        # Server mode always uses AES-128 regardless of firmware version
        data = self._decrypt(encrypted_bytes, crypt256=False)
        fad = Data(data, timestamp, version, version_fa100, crypt256=False)
        if not self._check_password(fad):
            return None

        self._update_latest(fad)
        self._fad = fad
        self._fetchtime = timestamp

        return self._fad

    def is_password_plausible(self, encrypted_bytes):
        """Check the password with a single packet (server mode)."""
        data = self._decrypt(encrypted_bytes, crypt256=False)
        fad = Data(data, None, "", "", crypt256=False)
        return fad.count_implausible_values() <= 1

    def _check_password(self, fad):
        """Decide whether the data can be used.

        About 0.3 % of all packets with a wrong password look flawless, and
        2.2 % have only one implausible value. A single one is tolerated
        because it can also be caused by a defective sensor.
        """
        implausible_values = fad.count_implausible_values()
        if implausible_values > 1:
            self._good_packets = 0
            self._bad_packets += 1
            if self._bad_packets >= 3:
                self._password_confirmed = False
            return False

        self._bad_packets = 0
        self._good_packets += 1
        if implausible_values == 0 or self._good_packets >= 3:
            self._password_confirmed = True
        return self._password_confirmed

    @property
    def is_password_wrong(self):
        """Server mode: a single bad packet can be a transmission error."""
        return self._bad_packets >= 3

    def _update_latest(self, fad):
        """Take over the values of the device unless a command is on its way."""
        if self._command_pending:
            self._apply_latest(fad)
            return

        if self._packets_until_confirmation:
            command = (self._comfort_level, self._operation_mode)
            if (fad.comfort_level, fad.operation_mode or 1) != command:
                self._packets_until_confirmation -= 1
                if self._packets_until_confirmation:
                    self._apply_latest(fad)
                    return
                _LOGGER.warning(
                    f"Device {self._serial_no} did not confirm the last command"
                )
            self._packets_until_confirmation = 0

        self._set_latest(fad.comfort_level, fad.operation_mode)

    def take_command(self):
        """Return level and mode once after a change, otherwise None (server mode).

        Some devices beep with every command they receive, even without a change.
        """
        if not self._command_pending:
            return None
        self._command_pending = False
        self._packets_until_confirmation = 2
        return self._comfort_level, self._operation_mode

    def _parse(self, encrypted_data, timestamp, version, version_fa100):
        major, minor = (int(part) for part in version.split("x")[:2])
        crypt256 = not (major == 2 and (minor <= 13 or minor in (20, 21)))
        data = self._decrypt(base64.b64decode(encrypted_data), crypt256)
        return Data(data, timestamp, version, version_fa100, crypt256)

    def _decrypt(self, encrypted_bytes, crypt256):
        # The password, filled up with "0", is the key.
        size = 32 if crypt256 else 16
        key = self._password.encode().ljust(size, b"0")[:size]
        iv = _IV_AES256 if crypt256 else _IV_AES128
        decryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
        return decryptor.update(encrypted_bytes) + decryptor.finalize()

    def set_comfort_level(self, value):
        assert value >= 1 and value <= 5
        self.set_cl_and_om(value, self._operation_mode)

    def set_operation_mode(self, value):
        assert value >= 1 and value <= 4
        self.set_cl_and_om(self._comfort_level, value)

    def set_cl_and_om(self, comfort_level, operation_mode):
        if comfort_level not in (1, 2, 3, 4, 5) or operation_mode is None:
            # A command always contains both values.
            raise Exception("No valid data received from the device yet")
        if operation_mode not in (1, 2, 3, 4):
            operation_mode = 1
        if self._server_mode:
            self._command_pending = True
        else:
            data = {
                "serialnumber": self._serial_no,
                "CL": comfort_level,
                "OM": operation_mode,
            }
            r = self._session.post(
                f"{_BASE_URL}/button.php", data=data, timeout=_TIMEOUT
            )
            r.raise_for_status()
        self._set_latest(comfort_level, operation_mode)
        if self._fad:
            self._fad.set_comfort_level(comfort_level)
            self._fad.set_operation_mode(operation_mode)
