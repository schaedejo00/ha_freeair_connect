from homeassistant.components.sensor import (SensorDeviceClass, SensorEntity,
                                             SensorStateClass)
from homeassistant.const import (PERCENTAGE, REVOLUTIONS_PER_MINUTE,
                                 SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
                                 EntityCategory, UnitOfArea, UnitOfPower, UnitOfPressure,
                                 UnitOfTemperature, UnitOfTime,
                                 UnitOfVolumeFlowRate)

from .entity import FreeAirEntity

try:
    from homeassistant.const import UnitOfRatio

    PARTS_PER_MILLION = UnitOfRatio.PARTS_PER_MILLION
except ImportError:
    # Older versions of Home Assistant
    from homeassistant.const import \
        CONCENTRATION_PARTS_PER_MILLION as PARTS_PER_MILLION


class SensorSpec:
    def __init__(
        self,
        id,
        uom=None,
        device_class=None,
        state_class=None,
        entity_category=None,
        translation_key=None,
    ):
        self._id = id
        self._uom = uom
        self._device_class = device_class
        self._state_class = state_class
        self._entity_category = entity_category
        self._translation_key = translation_key

    @property
    def id(self):
        return self._id

    @property
    def uom(self):
        return self._uom

    @property
    def device_class(self):
        return self._device_class

    @property
    def state_class(self):
        return self._state_class

    @property
    def entity_category(self):
        return self._entity_category

    @property
    def translation_key(self):
        return self._translation_key


ENTITY_LIST = [
    SensorSpec(
        id="humidity_outdoor_rel",
        uom=PERCENTAGE,
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorSpec(
        id="humidity_extract_rel",
        uom=PERCENTAGE,
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorSpec(
        id="temp_supply",
        uom=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorSpec(
        id="temp_outdoor",
        uom=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorSpec(
        id="temp_exhaust",
        uom=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorSpec(
        id="temp_extract",
        uom=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorSpec(
        id="temp_virt_sup_exit",
        uom=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorSpec(
        id="co2_extract",
        uom=PARTS_PER_MILLION,
        device_class=SensorDeviceClass.CO2,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorSpec(
        id="air_pressure",
        uom=UnitOfPressure.HPA,
        device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorSpec(id="comfort_level"),
    SensorSpec(
        id="fan_speed",
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorSpec(
        id="fan_speed_supply",
        uom=REVOLUTIONS_PER_MINUTE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorSpec(
        id="filter_status_supply",
    ),
    SensorSpec(
        id="fan_speed_extract",
        uom=REVOLUTIONS_PER_MINUTE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorSpec(
        id="filter_status_extract",
    ),
    #    SensorSpec(
    #        id="error_file_nbr",
    #        entity_category=EntityCategory.DIAGNOSTIC,
    #    ),
    #    SensorSpec(
    #        id="error_line_nbr",
    #        entity_category=EntityCategory.DIAGNOSTIC,
    #    ),
    #    SensorSpec(
    #        id="error_code",
    #        entity_category=EntityCategory.DIAGNOSTIC,
    #    ),
    SensorSpec(
        id="air_flow_avg",
        uom=UnitOfVolumeFlowRate.CUBIC_METERS_PER_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorSpec(
        id="air_flow",
        uom=UnitOfVolumeFlowRate.CUBIC_METERS_PER_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorSpec(
        id="air_flow_2nd_room",
        uom=UnitOfVolumeFlowRate.CUBIC_METERS_PER_HOUR,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorSpec(
        id="room_area",
        uom=UnitOfArea.SQUARE_METERS,
        device_class=SensorDeviceClass.AREA,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    # Damper positions are raw values from 0 to 31.
    SensorSpec(
        id="vent_pos_supply",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorSpec(
        id="vent_pos_extract",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorSpec(
        id="vent_pos_bath",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorSpec(
        id="vent_pos_bypass",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorSpec(
        id="filter_hours",
        uom=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorSpec(
        id="operating_hours",
        uom=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorSpec(
        id="rssi",
        uom=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorSpec(
        id="energy_savings",
        uom=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorSpec(
        id="heat_recovery",
        uom=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorSpec(id="operation_mode_str", translation_key="operation_mode"),
    SensorSpec(id="control_auto_str", translation_key="control_auto"),
    SensorSpec(
        id="timestamp",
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
        entities.append(FreeAirSensorEntity(coordinator, spec))

    entities.append(ErrorStateSensorEntity(coordinator))

    async_add_entities(entities)


class FreeAirSensorEntity(FreeAirEntity, SensorEntity):
    """Home Assistant sensor containing FreeAir data."""

    def __init__(self, coordinator, spec):
        super().__init__(coordinator, spec.id)
        self._attr_device_class = spec.device_class
        self._attr_state_class = spec.state_class
        self._attr_entity_category = spec.entity_category
        self._attr_translation_key = spec.translation_key
        self._attr_native_unit_of_measurement = spec.uom

    @property
    def native_value(self):
        return self._value


class ErrorStateSensorEntity(FreeAirEntity, SensorEntity):
    """Home Assistant sensor containing FreeAir data."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator):
        super().__init__(coordinator, "error_state")

    @property
    def native_value(self):
        return self._value

    @property
    def extra_state_attributes(self):
        language = self.hass.config.language
        return {
            **super().extra_state_attributes,
            "error_text": self.coordinator.error_text.get(language),
        }
