"""Fixtures for tests inside Home Assistant."""

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.freeair_connect.const import (
    CONF_LOCAL_SERVER_PORT,
    CONF_PASSWORD,
    CONF_SERIAL_NO,
    CONF_SERVER_MODE,
    DOMAIN,
)


@pytest.fixture(autouse=True)
def _enable_custom_integrations(enable_custom_integrations):
    """Let Home Assistant load this integration."""


def add_entry(hass, serial_no="99999", port=None):
    """Add a device. It uses the local server if a port is given."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=f"{DOMAIN} {serial_no}",
        data={
            CONF_SERIAL_NO: serial_no,
            CONF_PASSWORD: "secret",
            CONF_SERVER_MODE: port is not None,
            CONF_LOCAL_SERVER_PORT: port or 80,
        },
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def cloud_entry(hass):
    """Return a device that uses the cloud."""
    return add_entry(hass)
