"""Temperature sensors for the MEATER probe."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import MeaterEntity


async def async_setup_entry(
    hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [MeaterTemperature(coordinator, "internal"), MeaterTemperature(coordinator, "ambient")]
    )


class MeaterTemperature(MeaterEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_suggested_display_precision = 1

    @property
    def available(self) -> bool:
        return self.coordinator.available and self.native_value is not None

    @property
    def native_value(self) -> float | None:
        reading = self.coordinator.reading
        if reading is None:
            return None
        return reading.tip_c if self._attr_translation_key == "internal" else reading.ambient_c
