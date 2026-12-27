"""Entities and the device while data is missing."""

from datetime import timedelta
from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.freeair_connect.const import DOMAIN
from tests.simulator.cloud import FakeCloud
from tests.simulator.device import FakeDevice

from .conftest import add_entry

SENSOR = "sensor.freeair_99999_temp_supply"
NUMBER = "number.freeair_99999_comfort_level"


async def _pass_time(hass, freezer, **kwargs):
    freezer.tick(timedelta(**kwargs))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_cloud(hass, cloud_entry, freezer):
    """The age of the data does not matter as long as the cloud answers."""
    cloud = FakeCloud()
    with patch("requests.Session.request", side_effect=cloud):
        await hass.config_entries.async_setup(cloud_entry.entry_id)
        await hass.async_block_till_done()
        for _ in range(30):
            await _pass_time(hass, freezer, minutes=11)
            assert hass.states.get(SENSOR).state == "18.5"

        cloud.online = False
        await _pass_time(hass, freezer, minutes=11)
        assert hass.states.get(SENSOR).state == "unavailable"
        assert hass.states.get(NUMBER).state == "unavailable"

        cloud.online = True
        await _pass_time(hass, freezer, minutes=11)
        assert hass.states.get(SENSOR).state == "18.5"


async def test_cloud_offline_during_setup(hass, cloud_entry):
    """Home Assistant tries again later."""
    cloud = FakeCloud()
    cloud.online = False
    with patch("requests.Session.request", side_effect=cloud):
        await hass.config_entries.async_setup(cloud_entry.entry_id)
        assert cloud_entry.state is ConfigEntryState.SETUP_RETRY


async def _setup_local(hass, port):
    entry = add_entry(hass, port=port)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return f"http://127.0.0.1:{port}"


async def test_local(hass, socket_enabled, unused_tcp_port, freezer):
    """A local device is unavailable if it stops sending data."""
    url = await _setup_local(hass, unused_tcp_port)
    device = FakeDevice()
    assert hass.states.get(SENSOR).state == "unavailable"

    for _ in range(3):
        await hass.async_add_executor_job(device.push, url)
        await _pass_time(hass, freezer, minutes=14)
        assert hass.states.get(SENSOR).state == "18.5"

    await _pass_time(hass, freezer, minutes=2)
    assert hass.states.get(SENSOR).state == "unavailable"

    # A manual refresh does not help, only the device can send data.
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(SENSOR).state == "unavailable"

    await hass.async_add_executor_job(device.push, url)
    await hass.async_block_till_done()
    assert hass.states.get(SENSOR).state == "18.5"


async def test_versions_of_local_device(hass, socket_enabled, unused_tcp_port):
    """The versions are known as soon as the device has sent data."""
    url = await _setup_local(hass, unused_tcp_port)
    entry = hass.config_entries.async_entries(DOMAIN)[0]

    def get_device():
        registry = dr.async_get(hass)
        return dr.async_entries_for_config_entry(registry, entry.entry_id)[0]

    assert get_device().sw_version is None

    await hass.async_add_executor_job(FakeDevice().push, url)
    await hass.async_block_till_done()
    device = get_device()
    assert device.sw_version == "2.14.0"
    assert device.hw_version == "10"
