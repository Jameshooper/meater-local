"""MEATER (local Bluetooth) integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import MeaterCoordinator

PLATFORMS = [Platform.SENSOR, Platform.SWITCH]

type MeaterConfigEntry = ConfigEntry[MeaterCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: MeaterConfigEntry) -> bool:
    coordinator = MeaterCoordinator(hass, entry.data["address"])
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.async_start()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MeaterConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_stop()
    return unloaded
