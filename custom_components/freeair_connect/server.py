"""Local server that receives the data of the devices instead of the cloud."""

import asyncio
import base64
import logging

from aiohttp import web
from homeassistant.core import callback
from homeassistant.exceptions import ConfigEntryNotReady

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


@callback
def get_server(hass):
    """Return the server. The config flow needs it before the first setup."""
    if DOMAIN not in hass.data:
        hass.data[DOMAIN] = BluHomeConnectServer()
    return hass.data[DOMAIN]


class BluHomeConnectServer:
    """One server for all devices. It runs while there is at least one device."""

    def __init__(self):
        self._coordinators = {}
        self._port = None
        self._runner = None
        # Home Assistant sets up several devices at the same time.
        self._lock = asyncio.Lock()
        self._unknown_devices = set()
        # The config flow waits for the first data of a device.
        self._waiting = {}
        self._last_packets = {}

    async def add_device(self, coordinator, port):
        async with self._lock:
            if not self._runner:
                await self._start(port)
            self._coordinators[coordinator.serial_no] = coordinator
        if port != self._port:
            _LOGGER.warning(
                "Port %d of device %s is ignored because the local server already "
                "uses port %d. Set the same port for all devices and restart Home "
                "Assistant",
                port,
                coordinator.serial_no,
                self._port,
            )

    async def remove_device(self, coordinator):
        async with self._lock:
            self._coordinators.pop(coordinator.serial_no, None)
            self._last_packets.pop(coordinator.serial_no, None)
            await self._stop_if_unused()

    def get_last_packet(self, serial_no):
        """Return the last encrypted data of a device that is set up."""
        return self._last_packets.get(serial_no)

    async def wait_for_packet(self, serial_no, port):
        """Return the next encrypted data of a device that is not set up yet."""
        future = asyncio.get_running_loop().create_future()
        async with self._lock:
            if not self._runner:
                await self._start(port)
            self._waiting[serial_no] = future
        try:
            return await future
        finally:
            async with self._lock:
                if self._waiting.get(serial_no) is future:
                    del self._waiting[serial_no]
                await self._stop_if_unused()

    async def _stop_if_unused(self):
        if self._runner and not self._coordinators and not self._waiting:
            await self._runner.cleanup()
            self._runner = None
            _LOGGER.info("Stopped HTTP server")

    async def _start(self, port):
        app = web.Application()
        app.add_routes([web.get("/apps/data/blucontrol/", self.blu_home_index)])
        app.add_routes([web.get("/apps/data/blucontrol/control/", self.blu_home_control)])
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        site = web.TCPSite(runner, port=port)
        try:
            await site.start()
        except OSError as error:
            await runner.cleanup()
            raise ConfigEntryNotReady(
                f"Failed to start HTTP server on port {port}: {error}"
            ) from error
        self._runner = runner
        self._port = port
        _LOGGER.info("Started HTTP server on port %s", port)

    async def blu_home_index(self, request):
        serial_no, version = self._parse_s_value(request)
        try:
            # Device uses ';' as base64 padding instead of '='
            b_value = request.rel_url.query["b"].replace(";", "=")
            encrypted_data = base64.b64decode(b_value, altchars="-_")
        except (KeyError, ValueError):
            raise web.HTTPBadRequest() from None
        if len(encrypted_data) < 48 or len(encrypted_data) % 16:
            raise web.HTTPBadRequest()

        coordinator = self._coordinators.get(serial_no)
        if coordinator:
            self._last_packets[serial_no] = encrypted_data
            coordinator.parse(encrypted_data, version)
        elif serial_no in self._waiting:
            if not self._waiting[serial_no].done():
                self._waiting[serial_no].set_result(encrypted_data)
        elif serial_no not in self._unknown_devices:
            self._unknown_devices.add(serial_no)
            _LOGGER.warning(
                "Received data from device %r, which is not set up for the local server",
                serial_no,
            )
        return web.Response(text="OK")

    async def blu_home_control(self, request):
        serial_no, _ = self._parse_s_value(request)
        coordinator = self._coordinators.get(serial_no)
        command = coordinator.take_command() if coordinator else None
        if not command:
            return web.Response(text="OK")
        comfort_level, operation_mode = command
        return web.Response(text=f"heart__beat11{comfort_level}{operation_mode}\n")

    def _parse_s_value(self, request):
        """Return the serial number of the device and its version."""
        try:
            parts = request.rel_url.query["s"].split("y")
            return parts[0].split("x")[2], parts[1]
        except (KeyError, IndexError):
            raise web.HTTPBadRequest() from None
