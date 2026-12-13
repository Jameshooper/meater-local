"""Switch that hands the probe to the MEATER app."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import MeaterEntity


async def async_setup_entry(
    hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([MeaterConnectedSwitch(entry.runtime_data, "connected")])


class MeaterConnectedSwitch(MeaterEntity, SwitchEntity):
    """On: Home Assistant holds the probe. Off: released for the MEATER app."""

    @property
    def is_on(self) -> bool:
        return not self.coordinator.released

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_release()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_resume()
