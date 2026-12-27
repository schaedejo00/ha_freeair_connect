"""Behaviour of a freeAir device in local server mode.

What is modelled here comes from the manual, recorded requests and user reports. It
shows how the integration reacts to a device, not how every firmware behaves.
"""

from dataclasses import dataclass, field
import re
import time
from urllib.request import urlopen

from .payload import Values, encode, encrypt, to_query_value

DATA_PATH = "/apps/data/blucontrol/"
CONTROL_PATH = "/apps/data/blucontrol/control/"

COMFORT, SLEEP, TURBO, TURBO_COOL = 1, 2, 3, 4

# The device returns to comfort mode by itself after this time (seconds).
MODE_DURATION = {SLEEP: 90 * 60, TURBO: 30 * 60, TURBO_COOL: 180 * 60}


@dataclass
class FakeDevice:
    """A device that pushes measurements and asks for commands."""

    serial_no: str = "99999"
    password: str = "secret"
    firmware: str = "2x14x0"
    values: Values = field(default_factory=Values)
    clock: object = time.monotonic
    # Some devices beep whenever they receive a command, even an unchanged one.
    commands: list = field(default_factory=list)
    _mode_ends: float = None

    def set_mode(self, mode):
        """Start an operation mode, like the front button does."""
        self.values.operation_mode = mode
        duration = MODE_DURATION.get(mode)
        self._mode_ends = None if duration is None else self.clock() + duration

    def set_comfort_level(self, level):
        """Change the comfort level, like the front button does."""
        self.values.comfort_level = level

    def _end_timed_mode(self):
        if self._mode_ends is not None and self.clock() >= self._mode_ends:
            self.set_mode(COMFORT)

    def data_url(self):
        """Return path and query of a measurement request."""
        self._end_timed_mode()
        payload = encrypt(encode(self.values), self.password)
        s_value = f"1x1x{self.serial_no}y{self.firmware}"
        return f"{DATA_PATH}?s={s_value}&b={to_query_value(payload)}"

    def control_url(self):
        """Return path and query of a request for commands."""
        s_value = f"1x1x{self.serial_no}y0x0x0y{self.firmware}y0x0x0"
        return f"{CONTROL_PATH}?s={s_value}&b=333"

    def handle_control_response(self, body):
        """Execute a command. Any other answer, such as "OK", is ignored."""
        self._end_timed_mode()
        match = re.match(r"heart__beat11(\d)(\d)", body)
        if match:
            level, mode = int(match[1]), int(match[2])
            self.commands.append((level, mode))
            self.set_comfort_level(level)
            self.set_mode(mode)

    def push(self, base_url):
        """Send the measurements and return the answer."""
        with urlopen(base_url + self.data_url(), timeout=10) as response:
            return response.read().decode()

    def poll(self, base_url):
        """Ask for commands, execute them and return the answer."""
        with urlopen(base_url + self.control_url(), timeout=10) as response:
            body = response.read().decode()
        self.handle_control_response(body)
        return body
