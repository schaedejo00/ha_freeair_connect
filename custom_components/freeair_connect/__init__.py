import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall

from .const import CONF_LOCAL_SERVER_PORT, DEFAULT_LOCAL_SERVER_PORT, DOMAIN
from .coordinator import FreeAirCoordinator
from .server import BluHomeConnectServer

PLATFORMS = ["sensor", "binary_sensor", "number", "select"]


async def async_setup(hass, config):
    hass.data[DOMAIN] = BluHomeConnectServer()

    async def async_fetch_data(service: ServiceCall) -> None:
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            if not entry.runtime_data.server_mode:
                await entry.runtime_data.async_request_refresh()

    # Register new Service fetch_data
    hass.services.async_register(
        DOMAIN, "fetch_data", async_fetch_data, schema=vol.Schema({})
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up component from a config entry, config_entry contains data from config entry database."""
    coordinator = FreeAirCoordinator(hass, entry)
    entry.runtime_data = coordinator

    if coordinator.server_mode:
        port = entry.options.get(CONF_LOCAL_SERVER_PORT, entry.data.get(CONF_LOCAL_SERVER_PORT, DEFAULT_LOCAL_SERVER_PORT))
        await hass.data[DOMAIN].add_device(coordinator, port)
    else:
        await coordinator.async_config_entry_first_refresh()

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    entry.async_on_unload(coordinator.async_add_listener(coordinator.update_device))
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))

    return True


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry):
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await hass.data[DOMAIN].remove_device(entry.runtime_data)
    return unload_ok
