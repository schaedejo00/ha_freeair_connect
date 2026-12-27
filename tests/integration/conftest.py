"""Fixtures for tests inside Home Assistant."""

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.freeair_connect.const import (
    CONF_PASSWORD,
    CONF_SERIAL_NO,
    CONF_SERVER_MODE,
    DOMAIN,
)


@pytest.fixture(autouse=True)
def _enable_custom_integrations(enable_custom_integrations):
    """Let Home Assistant load this integration."""


@pytest.fixture
def cloud_entry(hass):
    """Return a device that uses the cloud."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=f"{DOMAIN} 99999",
        data={
            CONF_SERIAL_NO: "99999",
            CONF_PASSWORD: "secret",
            CONF_SERVER_MODE: False,
        },
    )
    entry.add_to_hass(hass)
    return entry
