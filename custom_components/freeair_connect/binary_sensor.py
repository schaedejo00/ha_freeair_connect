from homeassistant.components.binary_sensor import BinarySensorEntity

from .entity import FreeAirEntity


class SensorSpec:
    def __init__(self, id, device_class=None):
        self._id = id
        self._device_class = device_class

    @property
    def id(self):
        return self._id

    @property
    def device_class(self):
        return self._device_class


ENTITY_LIST = [
    SensorSpec(
        id="humidity_reduction_mode",
    ),
    SensorSpec(
        id="fan_lim_2nd_room",
    ),
    SensorSpec(
        id="b_2nd_room_only_20",
    ),
    SensorSpec(
        id="summer_cooling",
    ),
    SensorSpec(
        id="filter_supply_full",
    ),
    SensorSpec(
        id="filter_extract_full",
    ),
    SensorSpec(
        id="deicing",
    ),
]


async def async_setup_entry(hass, config_entry, async_add_entities):
    """Set up platform for a new integration.

    Called by the HA framework after async_setup_platforms has been called
    during initialization of a new integration.
    """
    coordinator = config_entry.runtime_data

    entities = []

    for spec in ENTITY_LIST:
        entities.append(FreeAirBinarySensorEntity(coordinator, spec))

    async_add_entities(entities)


class FreeAirBinarySensorEntity(FreeAirEntity, BinarySensorEntity):
    """Home Assistant sensor containing FreeAir data."""

    def __init__(self, coordinator, spec):
        super().__init__(coordinator, spec.id)
        self._attr_device_class = spec.device_class

    @property
    def is_on(self):
        return self._value
