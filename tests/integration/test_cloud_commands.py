"""Change level and mode of a device that uses the cloud."""

import asyncio
from datetime import timedelta
from unittest.mock import patch

from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from tests.simulator.cloud import FakeCloud
from tests.simulator.device import TURBO

LEVEL = "number.freeair_99999_comfort_level"
MODE = "select.freeair_99999_operation_mode"
MODE_SENSOR = "sensor.freeair_99999_operation_mode_str"


@pytest.fixture(name="cloud")
async def fixture_cloud(hass, cloud_entry):
    """Set up a device that uses the cloud."""
    cloud = FakeCloud()
    with patch("requests.Session.request", side_effect=cloud):
        await hass.config_entries.async_setup(cloud_entry.entry_id)
        await hass.async_block_till_done()
        yield cloud
        await hass.config_entries.async_unload(cloud_entry.entry_id)


async def _set_level(hass, level):
    await hass.services.async_call(
        "number", "set_value", {"entity_id": LEVEL, "value": level}, blocking=True
    )


async def _set_mode(hass, mode):
    await hass.services.async_call(
        "select", "select_option", {"entity_id": MODE, "option": mode}, blocking=True
    )


async def test_data_is_refreshed_before_and_after(hass, cloud):
    """Use a mode that was changed at the device in the meantime."""
    cloud.device.set_mode(TURBO)
    cloud.upload()
    await _set_level(hass, 5)
    await hass.async_block_till_done()
    assert cloud.device.commands == [(5, TURBO)]
    assert float(hass.states.get(LEVEL).state) == 5
    assert hass.states.get(MODE).state == "turbo"
    assert hass.states.get(MODE_SENSOR).state == "turbo"

    cloud.requests.clear()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=61))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert [name for name, _ in cloud.requests] == ["login.php", "values.php"]


async def test_simultaneous_commands(hass, cloud):
    """A scene changes both values at the same time."""
    await asyncio.gather(_set_level(hass, 5), _set_mode(hass, "turbo"))
    assert cloud.device.commands[-1] == (5, TURBO)


async def test_failed_command(hass, cloud):
    """Tell the user why the command was not sent."""
    cloud.online = False
    with pytest.raises(HomeAssistantError, match="Failed to send command"):
        await _set_level(hass, 5)
    cloud.online = True


async def test_unload_cancels_refresh(hass, cloud, cloud_entry):
    """No request after the device was unloaded."""
    await _set_level(hass, 5)
    await hass.config_entries.async_unload(cloud_entry.entry_id)
    cloud.requests.clear()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=61))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert cloud.requests == []
    await hass.config_entries.async_setup(cloud_entry.entry_id)
    await hass.async_block_till_done()
