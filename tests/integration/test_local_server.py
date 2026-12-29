"""Run the local server and send requests of simulated devices to it."""

import socket
from urllib.error import HTTPError
from urllib.request import urlopen

from homeassistant.config_entries import ConfigEntryState
import pytest

from custom_components.freeair_connect.const import DOMAIN
from tests.simulator.device import CONTROL_PATH, DATA_PATH, FakeDevice

from .conftest import add_entry

pytestmark = pytest.mark.usefixtures("socket_enabled")


@pytest.fixture
def port(unused_tcp_port_factory):
    """Return a free port."""
    return unused_tcp_port_factory()


@pytest.fixture
def url(port):
    """Return the address of the local server."""
    return f"http://127.0.0.1:{port}"


async def _setup(hass, entry):
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_data_is_shown(hass, port, url):
    """Show the values a device sends."""
    await _setup(hass, add_entry(hass, port=port))
    device = FakeDevice()
    device.values.temp_outdoor = -5.0
    await hass.async_add_executor_job(device.push, url)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.freeair_99999_temp_outdoor").state == "-5.0"


@pytest.mark.parametrize(
    "request_path",
    [
        DATA_PATH,
        CONTROL_PATH,
        f"{DATA_PATH}?s=1&b=1",
        f"{DATA_PATH}?s=1x1x99999y2x14x0",
        f"{DATA_PATH}?s=1x1x99999y2x14x0&b=abc",
        f"{DATA_PATH}?s=1x1x99999y2x14x0&b=%C3%A4",
        f"{DATA_PATH}?s=1x1x99999y2x14x0&b=AAAA",
    ],
)
async def test_malformed_requests(hass, port, url, caplog, request_path):
    """Reject malformed requests without an internal error."""
    await _setup(hass, add_entry(hass, port=port))
    with pytest.raises(HTTPError) as error:
        await hass.async_add_executor_job(urlopen, url + request_path)
    assert error.value.code == 400
    assert "Traceback" not in caplog.text


async def test_unknown_device_is_logged_once(hass, port, url, caplog):
    """Do not fill the log with the same message."""
    await _setup(hass, add_entry(hass, port=port))
    device = FakeDevice(serial_no="11111")
    for _ in range(3):
        await hass.async_add_executor_job(device.push, url)
        await hass.async_add_executor_job(device.poll, url)
    assert caplog.text.count("device '11111', which is not set up") == 1


async def test_occupied_port(hass, port, url):
    """Try again later if the port is occupied."""
    entry = add_entry(hass, port=port)
    with socket.socket() as other:
        other.bind(("0.0.0.0", port))
        other.listen()
        await _setup(hass, entry)
        assert entry.state is ConfigEntryState.SETUP_RETRY
        assert str(port) in entry.reason

    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    await hass.async_add_executor_job(FakeDevice().push, url)


async def test_two_devices(hass, port, url):
    """Two devices share the server until the last one is unloaded."""
    first = add_entry(hass, "11111", port)
    second = add_entry(hass, "22222", port)
    # This sets up all devices at the same time, like a start of Home Assistant.
    await _setup(hass, first)
    assert first.state is ConfigEntryState.LOADED
    assert second.state is ConfigEntryState.LOADED

    await hass.config_entries.async_unload(first.entry_id)
    device = FakeDevice(serial_no="22222")
    await hass.async_add_executor_job(device.push, url)

    await hass.config_entries.async_unload(second.entry_id)
    with pytest.raises(OSError):
        await hass.async_add_executor_job(device.push, url)


async def test_different_ports(hass, port, unused_tcp_port_factory, caplog):
    """Tell the user that there is only one port."""
    await _setup(hass, add_entry(hass, "11111", port))
    assert "is ignored" not in caplog.text
    other_port = unused_tcp_port_factory()
    second = add_entry(hass, "22222", other_port)
    await _setup(hass, second)
    assert f"Port {other_port} of device 22222 is ignored" in caplog.text


async def test_fetch_data_keeps_local_data(hass, port, url):
    """The service only refreshes data from the cloud."""
    await _setup(hass, add_entry(hass, port=port))
    await hass.async_add_executor_job(FakeDevice().push, url)
    await hass.services.async_call(DOMAIN, "fetch_data", blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.freeair_99999_temp_supply").state == "18.5"


async def test_command(hass, port, url):
    """Send a command once and answer everything else like the cloud."""
    await _setup(hass, add_entry(hass, port=port))
    device = FakeDevice()

    async def exchange():
        answers = [
            await hass.async_add_executor_job(request, url)
            for request in (device.poll, device.push)
        ]
        await hass.async_block_till_done()
        return answers

    assert await exchange() == ["OK", "OK"]
    assert await exchange() == ["OK", "OK"]

    entity_id = "number.freeair_99999_comfort_level"
    await hass.services.async_call(
        "number", "set_value", {"entity_id": entity_id, "value": 5}, blocking=True
    )
    assert await exchange() == ["heart__beat1151\n", "OK"]
    assert await exchange() == ["OK", "OK"]
    assert device.commands == [(5, 1)]
    assert float(hass.states.get(entity_id).state) == 5

    unknown = FakeDevice(serial_no="11111")
    assert await hass.async_add_executor_job(unknown.poll, url) == "OK"
    assert await hass.async_add_executor_job(unknown.push, url) == "OK"


async def test_wrong_password(hass, port, url):
    """Show no values, and recover if the password is right again."""
    await _setup(hass, add_entry(hass, port=port))
    entity_id = "sensor.freeair_99999_temp_supply"
    device = FakeDevice()
    await hass.async_add_executor_job(device.push, url)
    device.password = "other"
    for expected in ("18.5", "18.5", "unavailable", "unavailable"):
        await hass.async_add_executor_job(device.push, url)
        await hass.async_block_till_done()
        assert hass.states.get(entity_id).state == expected
    device.password = "secret"
    await hass.async_add_executor_job(device.push, url)
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "18.5"


async def test_error_code(hass, port, url):
    """The error code is available for troubleshooting."""
    await _setup(hass, add_entry(hass, port=port))
    device = FakeDevice()
    device.values.error_code = 200
    await hass.async_add_executor_job(device.push, url)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.freeair_99999_error_code").state == "200"


async def test_damper_sensors(hass, port, url):
    """Every damper has its own sensor."""
    await _setup(hass, add_entry(hass, port=port))
    device = FakeDevice()
    device.values.vent_pos_supply = 11
    device.values.vent_pos_extract = 12
    device.values.vent_pos_bath = 13
    device.values.vent_pos_bypass = 14
    device.values.dip_switch = 2
    await hass.async_add_executor_job(device.push, url)
    await hass.async_block_till_done()
    names = ("vent_pos_supply", "vent_pos_extract", "vent_pos_bath", "vent_pos_bypass")
    for name, expected in zip(names, ("11", "12", "13", "14")):
        assert hass.states.get(f"sensor.freeair_99999_{name}").state == expected
    assert hass.states.get("sensor.freeair_99999_air_flow_2nd_room").state == "60"
    assert hass.states.get("sensor.freeair_99999_room_area").state == "20"
