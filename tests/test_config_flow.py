from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData
from homeassistant import config_entries
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.core import HomeAssistant
from bluetooth_data_tools import monotonic_time_coarse
from homeassistant.data_entry_flow import FlowResultType

from custom_components.meater_local.const import DOMAIN, SERVICE_UUID

ADDRESS = "AA:BB:CC:DD:EE:01"


def _info(address: str = ADDRESS) -> BluetoothServiceInfoBleak:
    device = BLEDevice(address, "MEATER", {})
    adv = AdvertisementData(
        local_name="MEATER",
        manufacturer_data={},
        service_data={},
        service_uuids=[SERVICE_UUID],
        rssi=-60,
        tx_power=None,
        platform_data=(),
    )
    return BluetoothServiceInfoBleak.from_device_and_advertisement_data(
        device, adv, "local", monotonic_time_coarse(), True
    )


async def test_bluetooth_discovery_creates_entry(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_BLUETOOTH}, data=_info()
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "bluetooth_confirm"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"address": ADDRESS}
    assert result["result"].unique_id == ADDRESS


async def test_second_flow_same_address_aborts(hass: HomeAssistant) -> None:
    first = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_BLUETOOTH}, data=_info()
    )
    await hass.config_entries.flow.async_configure(first["flow_id"], {})

    second = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_BLUETOOTH}, data=_info()
    )
    assert second["type"] is FlowResultType.ABORT
    assert second["reason"] == "already_configured"


async def test_user_step_manual_address_creates_entry(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"address": "aa:bb:cc:dd:ee:02"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"address": "AA:BB:CC:DD:EE:02"}
