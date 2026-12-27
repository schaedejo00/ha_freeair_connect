from homeassistant.components.select import SelectEntity

from .entity import FreeAirEntity


MODES = {
    "comfort": 1,
    "sleep": 2,
    "turbo": 3,
    "turbo_cool": 4,
}


async def async_setup_entry(hass, config_entry, async_add_entities):
    """Set up platform for a new integration.

    Called by the HA framework after async_setup_platforms has been called
    during initialization of a new integration.
    """
    coordinator = config_entry.runtime_data

    entities = []

    entities.append(OperationModeSelectEntity(coordinator))

    async_add_entities(entities)


class OperationModeSelectEntity(FreeAirEntity, SelectEntity):
    """Home Assistant sensor containing FreeAir data."""

    _attr_translation_key = "operation_mode"
    _attr_options = list(MODES.keys())

    def __init__(self, coordinator):
        super().__init__(coordinator, "operation_mode")

    @property
    def current_option(self):
        return getattr(self.coordinator.data, "operation_mode_str", None)

    @property
    def assumed_state(self):
        return getattr(self.coordinator.data, "is_operation_mode_assumed", False)

    async def async_select_option(self, option: str) -> None:
        """Change the selected option."""
        await self.coordinator.set_operation_mode(MODES.get(option, 1))
