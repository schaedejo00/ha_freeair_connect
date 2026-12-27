"""Set up devices and enter a new password in the user interface."""

import asyncio
from datetime import timedelta
import socket
from unittest.mock import patch

from homeassistant.config_entries import SOURCE_REAUTH, SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.freeair_connect.const import DOMAIN
from tests.simulator.cloud import FakeCloud
from tests.simulator.device import FakeDevice

from .conftest import add_entry

SENSOR = "sensor.freeair_99999_temp_supply"
WAIT_SECONDS = "custom_components.freeair_connect.config_flow.WAIT_SECONDS"


@pytest.fixture(name="cloud")
def fixture_cloud():
    """Replace freeair-connect.de."""
    cloud = FakeCloud()
    with patch("requests.Session.request", side_effect=cloud):
        yield cloud


async def _start(hass, **user_input):
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert flow["type"] is FlowResultType.FORM
    data = {"serial_no": "99999", "password": "secret", "server_mode": False}
    return await _submit(hass, flow, **{**data, **user_input})


async def _submit(hass, flow, **user_input):
    return await hass.config_entries.flow.async_configure(flow["flow_id"], user_input)


async def _finish_waiting(hass, flow):
    """Continue like the browser after the end of the progress."""
    await hass.async_block_till_done()
    return await hass.config_entries.flow.async_configure(flow["flow_id"])


async def _pass_time(hass, freezer, minutes):
    freezer.tick(timedelta(minutes=minutes))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)


def _reauth_flows(hass):
    flows = hass.config_entries.flow.async_progress()
    return [flow for flow in flows if flow["context"]["source"] == SOURCE_REAUTH]


async def test_cloud(hass, cloud):
    """Check the password by logging in."""
    flow = await _start(hass, password="wrong")
    assert flow["errors"] == {"base": "invalid_auth"}

    cloud.online = False
    flow = await _submit(
        hass, flow, serial_no="99999", password="secret", server_mode=False
    )
    assert flow["errors"] == {"base": "cannot_connect"}

    cloud.online = True
    flow = await _submit(
        hass, flow, serial_no="99999", password="secret", server_mode=False
    )
    assert flow["type"] is FlowResultType.CREATE_ENTRY
    assert flow["title"] == "FreeAir S/N: 99999"
    # The same data as in previous versions
    assert flow["data"] == {
        "serial_no": "99999",
        "password": "secret",
        "server_mode": False,
        "local_server_port": 80,
    }
    await hass.async_block_till_done()
    assert hass.states.get(SENSOR).state == "18.5"

    flow = await _start(hass)
    assert flow["reason"] == "already_configured"


async def test_local(hass, socket_enabled, unused_tcp_port):
    """Wait for the first data and use it to check the password."""
    port = unused_tcp_port
    url = f"http://127.0.0.1:{port}"
    flow = await _start(
        hass, password="wrong", server_mode=True, local_server_port=port
    )
    assert flow["type"] is FlowResultType.SHOW_PROGRESS
    await asyncio.sleep(0.1)
    await hass.async_add_executor_job(FakeDevice().push, url)
    flow = await _finish_waiting(hass, flow)
    assert flow["step_id"] == "password"
    assert flow["errors"] == {"base": "invalid_auth"}

    flow = await _submit(hass, flow, password="a password that is much too long")
    assert flow["errors"] == {"base": "invalid_auth"}

    flow = await _submit(hass, flow, password="secret")
    assert flow["type"] is FlowResultType.CREATE_ENTRY
    assert flow["data"]["password"] == "secret"
    await hass.async_block_till_done()
    await hass.async_add_executor_job(FakeDevice().push, url)
    await hass.async_block_till_done()
    assert hass.states.get(SENSOR).state == "18.5"


async def test_local_without_data(hass, socket_enabled, unused_tcp_port):
    """The user can keep waiting or save without a check."""
    with patch(WAIT_SECONDS, 0.1):
        flow = await _start(hass, server_mode=True, local_server_port=unused_tcp_port)
        await asyncio.sleep(0.2)
        flow = await _finish_waiting(hass, flow)
        assert flow["type"] is FlowResultType.MENU
        flow = await _submit(hass, flow, next_step_id="wait")
        assert flow["type"] is FlowResultType.SHOW_PROGRESS
        await asyncio.sleep(0.2)
        flow = await _finish_waiting(hass, flow)
        flow = await _submit(hass, flow, next_step_id="save")
    assert flow["type"] is FlowResultType.CREATE_ENTRY


async def test_local_port_in_use(hass, socket_enabled, unused_tcp_port):
    """Show the form again."""
    with socket.socket() as other:
        other.bind(("0.0.0.0", unused_tcp_port))
        other.listen()
        flow = await _start(hass, server_mode=True, local_server_port=unused_tcp_port)
        await asyncio.sleep(0.1)
        flow = await _finish_waiting(hass, flow)
    assert flow["step_id"] == "user"
    assert flow["errors"] == {"local_server_port": "port_in_use"}


async def test_close_dialog_while_waiting(hass, socket_enabled, unused_tcp_port):
    """The server must not keep the port."""
    flow = await _start(hass, server_mode=True, local_server_port=unused_tcp_port)
    await asyncio.sleep(0.1)
    hass.config_entries.flow.async_abort(flow["flow_id"])
    await asyncio.sleep(0.1)
    with socket.socket() as other:
        other.bind(("0.0.0.0", unused_tcp_port))


async def test_cloud_password_changed(hass, cloud, cloud_entry, freezer):
    """Ask for the password after the third rejected login."""
    await hass.config_entries.async_setup(cloud_entry.entry_id)
    await hass.async_block_till_done()
    cloud.device.password = "new"
    for expected in (0, 0, 1):
        await _pass_time(hass, freezer, 11)
        assert len(_reauth_flows(hass)) == expected

    flow = _reauth_flows(hass)[0]
    flow = await _submit(hass, flow, password="wrong")
    assert flow["errors"] == {"base": "invalid_auth"}
    cloud.upload()
    flow = await _submit(hass, flow, password="new")
    assert flow["reason"] == "reauth_successful"
    await hass.async_block_till_done()
    assert cloud_entry.data["password"] == "new"
    assert hass.states.get(SENSOR).state == "18.5"


async def test_cloud_password_wrong_at_start(hass, cloud, cloud_entry):
    """The entry is not loaded, so it must be set up after the new password."""
    cloud.device.password = "new"
    cloud.upload()
    await hass.config_entries.async_setup(cloud_entry.entry_id)
    await hass.async_block_till_done()
    assert cloud_entry.state is ConfigEntryState.SETUP_ERROR
    await _submit(hass, _reauth_flows(hass)[0], password="new")
    await hass.async_block_till_done()
    assert cloud_entry.state is ConfigEntryState.LOADED


async def test_local_password_changed(hass, socket_enabled, unused_tcp_port, freezer):
    """Ask once, even if the device was unavailable before."""
    entry = add_entry(hass, port=unused_tcp_port)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await _pass_time(hass, freezer, 16)

    url = f"http://127.0.0.1:{unused_tcp_port}"
    device = FakeDevice(password="new")
    for expected in (0, 0, 1, 1):
        await hass.async_add_executor_job(device.push, url)
        await hass.async_block_till_done()
        assert len(_reauth_flows(hass)) == expected

    flow = await _submit(hass, _reauth_flows(hass)[0], password="wrong")
    assert flow["errors"] == {"base": "invalid_auth"}
    flow = await _submit(hass, flow, password="new")
    assert flow["reason"] == "reauth_successful"
    await hass.async_block_till_done()
    await hass.async_add_executor_job(device.push, url)
    await hass.async_block_till_done()
    assert hass.states.get(SENSOR).state == "18.5"
