from homeassistant.components.number import NumberEntity

from .entity import FreeAirEntity


async def async_setup_entry(hass, config_entry, async_add_entities):
    """Set up platform for a new integration.

    Called by the HA framework after async_setup_platforms has been called
    during initialization of a new integration.
    """
    coordinator = config_entry.runtime_data

    entities = []

    entities.append(ComfortLevelNumberEntity(coordinator))

    async_add_entities(entities)


class ComfortLevelNumberEntity(FreeAirEntity, NumberEntity):
    """Home Assistant sensor containing FreeAir data."""

    _attr_native_min_value = 1
    _attr_native_max_value = 5
    _attr_native_step = 1

    def __init__(self, coordinator):
        super().__init__(coordinator, "comfort_level")

    @property
    def native_value(self):
        return self._value

    @property
    def assumed_state(self):
        return getattr(self.coordinator.data, "is_comfort_level_assumed", False)

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.set_comfort_level(int(value))
