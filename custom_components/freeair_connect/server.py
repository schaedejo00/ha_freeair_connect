"""Local server that receives the data of the devices instead of the cloud."""

import asyncio
import base64
import logging
from datetime import datetime

from aiohttp import web
from homeassistant.exceptions import ConfigEntryNotReady

_LOGGER = logging.getLogger(__name__)


class BluHomeConnectServer:
    """One server for all devices. It runs while there is at least one device."""

    def __init__(self):
        self._shells = {}
        self._port = None
        self._runner = None
        # Home Assistant sets up several devices at the same time.
        self._lock = asyncio.Lock()
        self._unknown_devices = set()

    async def add_device(self, shell, port):
        async with self._lock:
            if not self._runner:
                await self._start(port)
            self._shells[shell.serial_no] = shell
        if port != self._port:
            _LOGGER.warning(
                "Port %d of device %s is ignored because the local server already "
                "uses port %d. Set the same port for all devices and restart Home "
                "Assistant",
                port,
                shell.serial_no,
                self._port,
            )

    async def remove_device(self, shell):
        async with self._lock:
            self._shells.pop(shell.serial_no, None)
            if not self._shells and self._runner:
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
        shell, version = self._parse_s_value(request)
        if not shell:
            return web.Response(text="OK")
        try:
            # Device uses ';' as base64 padding instead of '='
            b_value = request.rel_url.query["b"].replace(";", "=")
            encrypted_data = base64.b64decode(b_value, altchars="-_")
        except (KeyError, ValueError):
            raise web.HTTPBadRequest() from None
        if len(encrypted_data) < 48 or len(encrypted_data) % 16:
            raise web.HTTPBadRequest()
        shell.parse(encrypted_data, datetime.now(), version, version)
        return web.Response(text="OK")

    async def blu_home_control(self, request):
        shell, _ = self._parse_s_value(request)
        command = shell.take_command() if shell else None
        if not command:
            return web.Response(text="OK")
        comfort_level, operation_mode = command
        return web.Response(text=f"heart__beat11{comfort_level}{operation_mode}\n")

    def _parse_s_value(self, request):
        """Return the shell of the device (None if unknown) and its version."""
        try:
            parts = request.rel_url.query["s"].split("y")
            serial_no = parts[0].split("x")[2]
            version = parts[1]
        except (KeyError, IndexError):
            raise web.HTTPBadRequest() from None

        shell = self._shells.get(serial_no)
        if not shell and serial_no not in self._unknown_devices:
            self._unknown_devices.add(serial_no)
            _LOGGER.warning(
                "Received data from device %r, which is not set up for the local server",
                serial_no,
            )
        return shell, version
