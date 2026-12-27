"""Requests to the cloud."""

import base64
from unittest.mock import Mock, patch

from FreeAir import Connect

from tests.simulator.payload import Values, encode, encrypt

PASSWORD = "secret"


def _cloud(method, url, **kwargs):
    """Answer like freeair-connect.de for a device that reports an error."""
    values = encode(Values(error_state=13), aes256=True)
    answers = {
        "login.php": {"showLogout": True},
        "values.php": [
            {
                "type": 1,
                "log": base64.b64encode(encrypt(values, PASSWORD, aes256=True)),
                "timestamp": "2026-01-02 03:04:05",
                "versionCC3200": "2x14x0",
                "versionMain": "2x14x0",
            }
        ],
        "error.php": {"en": {"long": "damper"}, "de": {"long": "Klappe"}},
        "button.php": None,
    }
    return Mock(ok=True, json=lambda: answers[url.rsplit("/", 1)[1]])


def test_requests_have_a_timeout():
    """A server that does not answer must not block forever."""
    client = Connect("99999", PASSWORD)
    with patch("requests.Session.request", side_effect=_cloud) as request:
        client.fetch()
        client.set_comfort_level(4)
    called = {call.args[1].rsplit("/", 1)[1] for call in request.call_args_list}
    assert called >= {"login.php", "values.php", "button.php"}
    assert all(call.kwargs.get("timeout") for call in request.call_args_list)
