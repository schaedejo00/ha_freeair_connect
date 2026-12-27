"""Change the options of a device."""

from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState

from tests.simulator.cloud import FakeCloud


async def test_switch_to_local_server(
    hass, cloud_entry, socket_enabled, unused_tcp_port
):
    """The device is reloaded with the new options."""
    with patch("requests.Session.request", side_effect=FakeCloud()):
        await hass.config_entries.async_setup(cloud_entry.entry_id)
        await hass.async_block_till_done()
        assert not cloud_entry.runtime_data.server_mode

        flow = await hass.config_entries.options.async_init(cloud_entry.entry_id)
        await hass.config_entries.options.async_configure(
            flow["flow_id"],
            {"server_mode": True, "local_server_port": unused_tcp_port},
        )
        await hass.async_block_till_done()
    assert cloud_entry.state is ConfigEntryState.LOADED
    assert cloud_entry.runtime_data.server_mode
