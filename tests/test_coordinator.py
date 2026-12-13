from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
from homeassistant.core import HomeAssistant

from custom_components.meater_local.coordinator import MeaterCoordinator
from custom_components.meater_local.const import TEMP_CHAR_UUID

ADDRESS = "AA:BB:CC:DD:EE:01"


def _pkt(tip: int) -> bytes:
    return tip.to_bytes(2, "little", signed=True) + bytes(6)


class FakeClient:
    def __init__(self, disconnected_callback) -> None:
        self.disconnected_callback = disconnected_callback
        self.notify_callback = None
        self.is_connected = True
        self.disconnect = AsyncMock(side_effect=self._disconnect)

    async def _disconnect(self) -> None:
        self.is_connected = False

    async def start_notify(self, uuid, callback) -> None:
        assert uuid == TEMP_CHAR_UUID
        self.notify_callback = callback

    def emit(self, data: bytes) -> None:
        self.notify_callback(None, bytearray(data))


@pytest.fixture
def connect():
    clients: list[FakeClient] = []

    async def _establish(client_class, device, name, disconnected_callback=None, **kw):
        client = FakeClient(disconnected_callback)
        clients.append(client)
        return client

    with (
        patch(
            "custom_components.meater_local.coordinator.establish_connection",
            side_effect=_establish,
        ) as establish,
        patch(
            "custom_components.meater_local.coordinator.bluetooth.async_ble_device_from_address",
            return_value=BLEDevice(ADDRESS, "MEATER", {}),
        ),
    ):
        establish.clients = clients
        yield establish


async def test_reading_published_on_notify(hass: HomeAssistant, connect) -> None:
    coordinator = MeaterCoordinator(hass, ADDRESS)
    listener = MagicMock()
    coordinator.async_add_listener(listener)

    await coordinator.async_try_connect()
    connect.clients[0].emit(_pkt(376))

    assert coordinator.reading.tip_c == 24.0
    assert coordinator.available is True
    listener.assert_called()


async def test_unavailable_after_90s_without_data(
    hass: HomeAssistant, connect, freezer
) -> None:
    coordinator = MeaterCoordinator(hass, ADDRESS)
    await coordinator.async_try_connect()
    connect.clients[0].emit(_pkt(376))
    listener = MagicMock()
    coordinator.async_add_listener(listener)

    freezer.tick(89)
    assert coordinator.available is True
    freezer.tick(2)
    assert coordinator.available is False
    coordinator.async_check_availability()
    listener.assert_called_once()


async def test_bad_data_marks_unavailable(hass: HomeAssistant, connect) -> None:
    coordinator = MeaterCoordinator(hass, ADDRESS)
    await coordinator.async_try_connect()
    connect.clients[0].emit(_pkt(376))
    connect.clients[0].emit(_pkt(30000))

    assert coordinator.reading is None
    assert coordinator.available is False


async def test_connect_failure_backs_off_30s(
    hass: HomeAssistant, connect, freezer
) -> None:
    connect.side_effect = BleakError("busy")
    coordinator = MeaterCoordinator(hass, ADDRESS)

    await coordinator.async_try_connect()
    await coordinator.async_try_connect()
    assert connect.call_count == 1

    freezer.tick(31)
    await coordinator.async_try_connect()
    assert connect.call_count == 2


async def test_release_disconnects_and_stops_reconnecting(
    hass: HomeAssistant, connect
) -> None:
    coordinator = MeaterCoordinator(hass, ADDRESS)
    await coordinator.async_try_connect()
    connect.clients[0].emit(_pkt(376))

    await coordinator.async_release()
    assert connect.clients[0].disconnect.await_count == 1
    assert coordinator.released is True
    assert coordinator.available is False

    await coordinator.async_try_connect()
    assert connect.call_count == 1

    await coordinator.async_resume()
    await coordinator.async_try_connect()
    assert connect.call_count == 2


async def test_reconnects_after_disconnect(hass: HomeAssistant, connect) -> None:
    coordinator = MeaterCoordinator(hass, ADDRESS)
    await coordinator.async_try_connect()
    first = connect.clients[0]
    first.is_connected = False
    first.disconnected_callback(first)

    await coordinator.async_try_connect()
    assert connect.call_count == 2


async def test_start_registers_advertisement_callback_and_stop_cancels(
    hass: HomeAssistant, connect
) -> None:
    cancel_register = MagicMock()
    with (
        patch(
            "custom_components.meater_local.coordinator.bluetooth.async_register_callback",
            return_value=cancel_register,
        ) as register,
        patch(
            "custom_components.meater_local.coordinator.async_track_time_interval",
            return_value=MagicMock(),
        ) as interval,
    ):
        coordinator = MeaterCoordinator(hass, ADDRESS)
        coordinator.async_start()
        assert register.call_args.args[2]["address"] == ADDRESS
        assert interval.call_count == 1

        await coordinator.async_stop()
        cancel_register.assert_called_once()
