from unittest.mock import patch

import pytest
from homeassistant.components.switch import SERVICE_TURN_OFF, SERVICE_TURN_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.meater_local.const import DOMAIN

ADDRESS = "AA:BB:CC:DD:EE:01"


def _pkt(tip: int, ra: int = 0, oa: int = 0) -> bytearray:
    return bytearray(
        tip.to_bytes(2, "little", signed=True)
        + ra.to_bytes(2, "little")
        + oa.to_bytes(2, "little")
        + bytes(2)
    )


@pytest.fixture
async def entry(hass: HomeAssistant):
    config_entry = MockConfigEntry(
        domain=DOMAIN, data={"address": ADDRESS}, unique_id=ADDRESS
    )
    config_entry.add_to_hass(hass)
    with (
        patch("custom_components.meater_local.coordinator.MeaterCoordinator.async_start"),
        patch(
            "custom_components.meater_local.coordinator.MeaterCoordinator.async_stop"
        ),
    ):
        assert await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()
        yield config_entry


def _entity_id(hass: HomeAssistant, platform: str, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(
        platform, DOMAIN, f"{ADDRESS}-{key}"
    )
    assert entity_id is not None
    return entity_id


async def test_internal_sensor_value_and_unavailable(
    hass: HomeAssistant, entry, freezer
) -> None:
    entity_id = _entity_id(hass, "sensor", "internal")
    assert hass.states.get(entity_id).state == "unavailable"

    coordinator = entry.runtime_data
    coordinator._on_notify(None, _pkt(376))
    assert float(hass.states.get(entity_id).state) == 24.0

    freezer.tick(91)
    coordinator.async_check_availability()
    assert hass.states.get(entity_id).state == "unavailable"


async def test_ambient_sensor_value(hass: HomeAssistant, entry) -> None:
    entity_id = _entity_id(hass, "sensor", "ambient")
    entry.runtime_data._on_notify(None, _pkt(376, ra=148, oa=48))
    assert float(hass.states.get(entity_id).state) == pytest.approx(63.6, abs=0.1)


async def test_switch_off_releases_and_on_resumes(
    hass: HomeAssistant, entry
) -> None:
    entity_id = _entity_id(hass, "switch", "connected")
    assert hass.states.get(entity_id).state == "on"

    await hass.services.async_call(
        "switch", SERVICE_TURN_OFF, {"entity_id": entity_id}, blocking=True
    )
    assert entry.runtime_data.released is True
    assert hass.states.get(entity_id).state == "off"

    await hass.services.async_call(
        "switch", SERVICE_TURN_ON, {"entity_id": entity_id}, blocking=True
    )
    assert entry.runtime_data.released is False
    assert hass.states.get(entity_id).state == "on"


async def test_reload_mid_cook_starts_unavailable_then_recovers(
    hass: HomeAssistant, entry
) -> None:
    entity_id = _entity_id(hass, "sensor", "internal")
    entry.runtime_data._on_notify(None, _pkt(376))
    assert hass.states.get(entity_id).state != "unavailable"

    with (
        patch("custom_components.meater_local.coordinator.MeaterCoordinator.async_start"),
        patch("custom_components.meater_local.coordinator.MeaterCoordinator.async_stop"),
    ):
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "unavailable"

    entry.runtime_data._on_notify(None, _pkt(400))
    assert float(hass.states.get(entity_id).state) == 25.5
