"""Unload and reload the integration."""

from datetime import timedelta
from unittest.mock import patch

from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

FETCH = "custom_components.freeair_connect.FreeAir.Connect.fetch"


@pytest.fixture
def fetch():
    """Count the requests to the cloud."""
    with patch(FETCH) as mock:
        yield mock


async def _wait_for_next_poll(hass):
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=11))
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_polling(hass, cloud_entry, fetch):
    """A device is polled every ten minutes."""
    assert await hass.config_entries.async_setup(cloud_entry.entry_id)
    await hass.async_block_till_done()
    assert fetch.call_count == 1
    await _wait_for_next_poll(hass)
    assert fetch.call_count == 2


async def test_unload_stops_polling(hass, cloud_entry, fetch):
    """An unloaded device is not polled any more."""
    assert await hass.config_entries.async_setup(cloud_entry.entry_id)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(cloud_entry.entry_id)
    fetch.reset_mock()
    await _wait_for_next_poll(hass)
    assert fetch.call_count == 0


async def test_reload_does_not_add_a_second_poll(hass, cloud_entry, fetch):
    """There is still only one request per interval after a reload."""
    assert await hass.config_entries.async_setup(cloud_entry.entry_id)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(cloud_entry.entry_id)
    await hass.async_block_till_done()
    fetch.reset_mock()
    await _wait_for_next_poll(hass)
    assert fetch.call_count == 1
