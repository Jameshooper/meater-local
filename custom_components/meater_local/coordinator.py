"""Connection handling for a MEATER probe over HA's Bluetooth stack."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta

from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import (
    BluetoothCallbackMatcher,
    BluetoothChange,
    BluetoothScanningMode,
    BluetoothServiceInfoBleak,
)
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from .const import TEMP_CHAR_UUID
from .protocol import ProbeReading, parse_temperature

_LOGGER = logging.getLogger(__name__)

AVAILABILITY_TIMEOUT = timedelta(seconds=90)
RECONNECT_BACKOFF = timedelta(seconds=30)
TICK = timedelta(seconds=15)


class MeaterCoordinator:
    """Keeps one connection to the probe and publishes its readings."""

    def __init__(self, hass: HomeAssistant, address: str) -> None:
        self.hass = hass
        self.address = address
        self.reading: ProbeReading | None = None
        self.released = False
        self._client = None
        self._connecting = False
        self._last_update: datetime | None = None
        self._next_attempt: datetime | None = None
        self._last_available = False
        self._listeners: list[Callable[[], None]] = []
        self._cancels: list[CALLBACK_TYPE] = []

    @property
    def available(self) -> bool:
        if self.released or self.reading is None or self._last_update is None:
            return False
        return dt_util.utcnow() - self._last_update < AVAILABILITY_TIMEOUT

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        self._listeners.append(listener)

        @callback
        def _remove() -> None:
            self._listeners.remove(listener)

        return _remove

    @callback
    def _notify(self) -> None:
        self._last_available = self.available
        for listener in list(self._listeners):
            listener()

    @callback
    def async_check_availability(self) -> None:
        if self.available != self._last_available:
            self._notify()

    async def async_try_connect(self) -> None:
        if self.released or self._client is not None or self._connecting:
            return
        now = dt_util.utcnow()
        if self._next_attempt is not None and now < self._next_attempt:
            return
        ble_device = bluetooth.async_ble_device_from_address(
            self.hass, self.address, connectable=True
        )
        if ble_device is None:
            return
        self._connecting = True
        try:
            client = await establish_connection(
                BleakClientWithServiceCache,
                ble_device,
                self.address,
                self._on_disconnect,
            )
            await client.start_notify(TEMP_CHAR_UUID, self._on_notify)
        except (BleakError, TimeoutError, OSError) as err:
            self._next_attempt = now + RECONNECT_BACKOFF
            _LOGGER.debug("MEATER %s connect failed: %s", self.address, err)
            return
        finally:
            self._connecting = False
        self._client = client
        _LOGGER.debug("MEATER %s connected", self.address)

    @callback
    def _on_disconnect(self, _client) -> None:
        self._client = None
        self.reading = None
        self._notify()

    @callback
    def _on_notify(self, _char, data: bytearray) -> None:
        _LOGGER.debug("MEATER %s raw temp: %s", self.address, bytes(data).hex())
        try:
            self.reading = parse_temperature(bytes(data))
        except ValueError as err:
            _LOGGER.warning("MEATER %s bad data: %s", self.address, err)
            self.reading = None
        else:
            self._last_update = dt_util.utcnow()
        self._notify()

    async def async_release(self) -> None:
        self.released = True
        client, self._client = self._client, None
        self.reading = None
        if client is not None:
            await client.disconnect()
        self._notify()

    async def async_resume(self) -> None:
        self.released = False
        self._next_attempt = None
        self._notify()

    @callback
    def async_start(self) -> None:
        self._cancels = [
            bluetooth.async_register_callback(
                self.hass,
                self._async_advertisement,
                BluetoothCallbackMatcher(address=self.address, connectable=True),
                BluetoothScanningMode.ACTIVE,
            ),
            async_track_time_interval(self.hass, self._async_tick, TICK),
        ]

    async def async_stop(self) -> None:
        for cancel in self._cancels:
            cancel()
        self._cancels = []
        client, self._client = self._client, None
        if client is not None:
            await client.disconnect()

    @callback
    def _async_advertisement(
        self, _info: BluetoothServiceInfoBleak, _change: BluetoothChange
    ) -> None:
        self.hass.async_create_task(self.async_try_connect())

    @callback
    def _async_tick(self, _now: datetime) -> None:
        self.async_check_availability()
        self.hass.async_create_task(self.async_try_connect())
