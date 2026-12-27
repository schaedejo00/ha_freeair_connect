"""Base class of all entities."""

from homeassistant.helpers.update_coordinator import CoordinatorEntity


class FreeAirEntity(CoordinatorEntity):
    """Entity that shows one value of the device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, id):
        super().__init__(coordinator)
        self._id = id
        self._attr_device_info = coordinator.device_info
        self._attr_unique_id = f"{coordinator.config_entry.unique_id}_{id}"
        self._attr_name = id

    @property
    def available(self):
        return super().available and self.coordinator.data is not None

    @property
    def extra_state_attributes(self):
        return {"timestamp": getattr(self.coordinator.data, "timestamp", None)}

    @property
    def _value(self):
        return getattr(self.coordinator.data, self._id, None)
