"""The part of freeair-connect.de that the integration uses."""

import base64
from datetime import datetime, timedelta
from unittest.mock import Mock

import requests

from .device import FakeDevice
from .payload import encode, encrypt


class FakeCloud:
    """Return old data until the device uploads new data.

    Use it as side effect of a mock for requests.Session.request.
    """

    def __init__(self):
        """Start with one upload of the device."""
        self.device = FakeDevice()
        self.online = True
        self.requests = []
        self._logged_in = False
        self._time = datetime(2026, 1, 2, 3, 4, 5)
        self.upload()

    def upload(self):
        """Store the current data of the device."""
        self.device.data_url()  # ends a mode whose time is over
        self._time += timedelta(minutes=1)
        payload = encode(self.device.values, aes256=True)
        self._entry = {
            "type": 1,
            "log": base64.b64encode(
                encrypt(payload, self.device.password, aes256=True)
            ).decode(),
            "timestamp": self._time.strftime("%Y-%m-%d %H:%M:%S"),
            "versionCC3200": "2x14x0",
            "versionMain": "2x14x0",
        }

    def __call__(self, method, url, **kwargs):
        """Answer a request."""
        name = url.rsplit("/", 1)[1]
        self.requests.append((name, kwargs))
        if not self.online:
            raise requests.ConnectionError("offline")
        if name == "button.php":
            data = kwargs["data"]
            self.device.handle_control_response(
                f"heart__beat11{data['CL']}{data['OM']}"
            )
        if name == "login.php":
            password = kwargs["data"]["serial_password"]
            self._logged_in = password == self.device.password
        answers = {
            "login.php": {"showLogout": self._logged_in, "serverMessage": "denied"},
            "values.php": [self._entry],
        }
        return Mock(ok=True, json=lambda: answers[name])
