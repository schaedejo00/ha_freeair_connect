"""Record the original data in Home Assistant."""

import base64
from pathlib import Path

import pytest

from tests.simulator.device import FakeDevice
from tests.simulator.payload import encode

from .conftest import add_entry

pytestmark = pytest.mark.usefixtures("socket_enabled")


@pytest.fixture(autouse=True)
def _config_dir(hass, tmp_path):
    hass.config.config_dir = str(tmp_path)


async def _push(hass, port, password="secret"):
    device = FakeDevice(password=password)
    await hass.async_add_executor_job(device.push, f"http://127.0.0.1:{port}")
    # The file is written in the background.
    await hass.async_block_till_done(wait_background_tasks=True)
    return device


def _lines(tmp_path):
    files = list(Path(tmp_path).glob("freeair_connect/99999/freeair_99999_*.csv"))
    return files[0].read_text().splitlines()[1:] if files else []


async def test_off_by_default_and_switched_on(hass, unused_tcp_port, tmp_path):
    """Nothing is recorded until the option is switched on."""
    entry = add_entry(hass, port=unused_tcp_port)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await _push(hass, unused_tcp_port)
    assert _lines(tmp_path) == []

    flow = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        flow["flow_id"],
        {"server_mode": True, "local_server_port": unused_tcp_port, "record_data": True},
    )
    await hass.async_block_till_done()
    assert entry.options["record_generations"] == 24

    device = await _push(hass, unused_tcp_port)
    (line,) = _lines(tmp_path)
    assert base64.b64decode(line.split(";")[2]) == encode(device.values)


async def test_wrong_password_is_not_recorded(hass, unused_tcp_port, tmp_path):
    """Random values are useless."""
    entry = add_entry(hass, port=unused_tcp_port)
    hass.config_entries.async_update_entry(entry, options={"record_data": True})
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await _push(hass, unused_tcp_port, password="other")
    assert _lines(tmp_path) == []
