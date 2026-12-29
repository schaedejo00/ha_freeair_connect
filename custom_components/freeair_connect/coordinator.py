"""Coordinator that provides the data of one device to its entities."""

import logging
import threading
from datetime import datetime, timedelta

from homeassistant.core import callback
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import (DataUpdateCoordinator,
                                                      UpdateFailed)
from homeassistant.util import dt as dt_util

from .const import (CONF_PASSWORD, CONF_RECORD_DATA, CONF_RECORD_GENERATIONS,
                    CONF_SERIAL_NO, CONF_SERVER_MODE,
                    DEFAULT_RECORD_GENERATIONS, DOMAIN)
from .FreeAir import Connect, WrongPasswordError
from .recorder import PacketRecorder

_LOGGER = logging.getLogger(__name__)

CLOUD_INTERVAL = timedelta(minutes=10)
CLOUD_REFRESH_AFTER_COMMAND = timedelta(minutes=1)
# In server mode, the device sends data about once per minute.
LOCAL_TIMEOUT = timedelta(minutes=15)


class FreeAirCoordinator(DataUpdateCoordinator):
    """Poll the cloud or receive the data from the local server."""

    def __init__(self, hass, entry):
        self.serial_no = entry.data[CONF_SERIAL_NO]
        self.server_mode = entry.options.get(
            CONF_SERVER_MODE, entry.data.get(CONF_SERVER_MODE, False)
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"freeAir {self.serial_no}",
            update_interval=None if self.server_mode else CLOUD_INTERVAL,
        )
        self._fac = Connect(self.serial_no, entry.data[CONF_PASSWORD], self.server_mode)
        # Keep a running request from overwriting a command with older data.
        self._lock = threading.Lock()
        self._rejected_logins = 0
        self._cancel_timer = None
        entry.async_on_unload(self.cancel_timer)
        self._recorder = None
        if self.server_mode:
            self._start_timer(LOCAL_TIMEOUT, self._handle_timeout)
            if entry.options.get(CONF_RECORD_DATA, False):
                self._recorder = PacketRecorder(
                    hass.config.path(DOMAIN),
                    self.serial_no,
                    entry.options.get(
                        CONF_RECORD_GENERATIONS, DEFAULT_RECORD_GENERATIONS
                    ),
                )

    @property
    def error_text(self):
        return self._fac.error_text

    @property
    def device_info(self):
        info = DeviceInfo(
            identifiers={(DOMAIN, self.serial_no)},
            name=f"freeAir {self.serial_no}",
            manufacturer="bluMartin",
            model="freeAir",
            configuration_url=f"https://freeair-connect.de/?serialnumber={self.serial_no}",
        )
        if self.data:
            info.update(self._versions)
        return info

    @property
    def _versions(self):
        return {
            "sw_version": self.data.version,
            "hw_version": str(self.data.board_version),
        }

    @callback
    def update_device(self):
        """In server mode, the versions are not known before the first data."""
        if not self.data:
            return
        registry = dr.async_get(self.hass)
        entry_id = self.config_entry.entry_id
        for device in dr.async_entries_for_config_entry(registry, entry_id):
            registry.async_update_device(device.id, **self._versions)

    async def _async_update_data(self):
        if self.server_mode:
            # The device sends its data on its own.
            if not self.last_update_success:
                raise UpdateFailed("No data received from the device")
            return self.data

        def update():
            with self._lock:
                self._fac.update()
                return self._fac.data

        try:
            data = await self.hass.async_add_executor_job(update)
        except WrongPasswordError as error:
            # Polling stops until the user has entered a password. Do not rely on a
            # single answer if the password was right before.
            self._rejected_logins += 1
            if self.data is None or self._rejected_logins >= 3:
                raise ConfigEntryAuthFailed(str(error)) from error
            raise UpdateFailed(str(error)) from error
        except Exception as error:
            raise UpdateFailed(str(error)) from error
        self._rejected_logins = 0
        return data

    @callback
    def parse(self, encrypted_bytes, version):
        """Handle data from the local server."""
        was_password_wrong = self._fac.is_password_wrong
        data = self._fac.parse(encrypted_bytes, datetime.now(), version, version)
        if data is None:
            if self._fac.is_password_wrong:
                if not was_password_wrong:
                    self.config_entry.async_start_reauth(self.hass)
                self.async_set_update_error(
                    WrongPasswordError("The password seems to be wrong")
                )
            return
        self._start_timer(LOCAL_TIMEOUT, self._handle_timeout)
        self.async_set_updated_data(data)
        if self._recorder:
            self.hass.async_add_executor_job(
                self._recorder.write, dt_util.now(), version, data.raw_data
            )

    @callback
    def take_command(self):
        return self._fac.take_command()

    async def set_comfort_level(self, value):
        await self._send_command(self._fac.set_comfort_level, value)

    async def set_operation_mode(self, value):
        await self._send_command(self._fac.set_operation_mode, value)

    async def _send_command(self, set_value, value):
        def send_to_cloud():
            with self._lock:
                # The other value may have been changed at the device.
                self._fac.fetch()
                set_value(value)

        try:
            if self.server_mode:
                set_value(value)
            else:
                await self.hass.async_add_executor_job(send_to_cloud)
        except Exception as error:
            raise HomeAssistantError(
                f"Failed to send command to device {self.serial_no}: {error}"
            ) from error

        if self.server_mode:
            self.async_update_listeners()
        else:
            if self._fac.data:
                self.async_set_updated_data(self._fac.data)
            self._start_timer(CLOUD_REFRESH_AFTER_COMMAND, self._handle_refresh)

    @callback
    def _start_timer(self, delay, action):
        self.cancel_timer()
        self._cancel_timer = async_call_later(self.hass, delay, action)

    @callback
    def cancel_timer(self):
        if self._cancel_timer:
            self._cancel_timer()
            self._cancel_timer = None

    @callback
    def _handle_timeout(self, _now):
        self._cancel_timer = None
        self.async_set_update_error(
            TimeoutError(f"No data received for {LOCAL_TIMEOUT}")
        )

    async def _handle_refresh(self, _now):
        self._cancel_timer = None
        await self.async_refresh()
