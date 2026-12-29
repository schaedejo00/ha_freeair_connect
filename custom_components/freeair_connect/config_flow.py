"""Config flow for FreeAir component.

Used by UI to setup integration.
"""
import asyncio

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.selector import (TextSelector, TextSelectorConfig,
                                            TextSelectorType)

from .const import (CONF_LOCAL_SERVER_PORT, CONF_PASSWORD, CONF_RECORD_DATA,
                    CONF_RECORD_GENERATIONS, CONF_SERIAL_NO, CONF_SERVER_MODE,
                    DEFAULT_LOCAL_SERVER_PORT, DEFAULT_RECORD_GENERATIONS, DOMAIN)
from .FreeAir import Connect, WrongPasswordError
from .server import get_server

PORT_SCHEMA = vol.All(vol.Coerce(int), vol.Range(min=1, max=65535))
GENERATIONS_SCHEMA = vol.All(vol.Coerce(int), vol.Range(min=1, max=1200))
PASSWORD_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
PASSWORD_SCHEMA = vol.Schema({vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR})

# In server mode, the device sends data about once per minute.
WAIT_SECONDS = 90


class FreeAirOptionsFlowHandler(config_entries.OptionsFlowWithReload):
    """Options flow to change settings after initial setup."""

    async def async_step_init(self, user_input=None):
        current_server_mode = self.config_entry.options.get(
            CONF_SERVER_MODE,
            self.config_entry.data.get(CONF_SERVER_MODE, False),
        )
        current_port = self.config_entry.options.get(
            CONF_LOCAL_SERVER_PORT,
            self.config_entry.data.get(CONF_LOCAL_SERVER_PORT, DEFAULT_LOCAL_SERVER_PORT),
        )
        current_record_data = self.config_entry.options.get(CONF_RECORD_DATA, False)
        current_generations = self.config_entry.options.get(
            CONF_RECORD_GENERATIONS, DEFAULT_RECORD_GENERATIONS
        )
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_SERVER_MODE, default=current_server_mode): bool,
                    vol.Optional(CONF_LOCAL_SERVER_PORT, default=current_port): PORT_SCHEMA,
                    vol.Optional(CONF_RECORD_DATA, default=current_record_data): bool,
                    vol.Optional(CONF_RECORD_GENERATIONS, default=current_generations): GENERATIONS_SCHEMA,
                }
            ),
        )


class FreeAirConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):  # type: ignore
    """Component config flow."""

    VERSION = 1

    def __init__(self):
        self._input = {}
        self._errors = {}
        self._packet = None
        self._wait_task = None

    @staticmethod
    def async_get_options_flow(config_entry):
        return FreeAirOptionsFlowHandler()

    async def async_step_user(self, user_input=None):
        """Handle the start of the config flow.

        Called after integration has been selected in the 'add integration
        UI'. The user_input is set to None in this case. We will open a config
        flow form then.
        This function is also called if the form has been submitted. user_input
        contains a dict with the user entered values then.
        """
        if user_input is not None:
            self._input = user_input
            await self.async_set_unique_id(f"{DOMAIN} {user_input[CONF_SERIAL_NO]}")
            self._abort_if_unique_id_configured()

            if user_input[CONF_SERVER_MODE]:
                return await self.async_step_wait()
            self._errors = await self._check_cloud_password()
            if not self._errors:
                return await self.async_step_save()

        data_schema = vol.Schema(
            {
                vol.Required(CONF_SERIAL_NO): str,
                vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
                vol.Optional(CONF_SERVER_MODE, default=False): bool,
                vol.Optional(CONF_LOCAL_SERVER_PORT, default=DEFAULT_LOCAL_SERVER_PORT): PORT_SCHEMA,
            },
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(data_schema, self._input),
            errors=self._errors,
        )

    async def _check_cloud_password(self):
        fac = Connect(self._input[CONF_SERIAL_NO], self._input[CONF_PASSWORD])
        try:
            await self.hass.async_add_executor_job(fac.login)
        except WrongPasswordError:
            return {"base": "invalid_auth"}
        except Exception:
            return {"base": "cannot_connect"}
        return {}

    async def async_step_wait(self, user_input=None):
        """Wait for data, because only the device knows the password."""
        if not self._wait_task:
            self._wait_task = self.hass.async_create_task(self._wait_for_packet())
        if not self._wait_task.done():
            return self.async_show_progress(
                step_id="wait",
                progress_action="wait",
                progress_task=self._wait_task,
            )

        task, self._wait_task = self._wait_task, None
        try:
            self._packet = task.result()
        except TimeoutError:
            return self.async_show_progress_done(next_step_id="no_data")
        except ConfigEntryNotReady:
            self._errors = {CONF_LOCAL_SERVER_PORT: "port_in_use"}
            return self.async_show_progress_done(next_step_id="retry")
        return self.async_show_progress_done(next_step_id="password")

    async def _wait_for_packet(self):
        async with asyncio.timeout(WAIT_SECONDS):
            return await get_server(self.hass).wait_for_packet(
                self._input[CONF_SERIAL_NO], self._input[CONF_LOCAL_SERVER_PORT]
            )

    async def async_step_retry(self, user_input=None):
        """Show the first form again."""
        return await self.async_step_user()

    async def async_step_no_data(self, user_input=None):
        """Let the user decide if the device did not send any data."""
        return self.async_show_menu(step_id="no_data", menu_options=["wait", "save"])

    async def async_step_password(self, user_input=None):
        """Check the password, and ask for another one if it is wrong."""
        if user_input is not None:
            self._input = {**self._input, **user_input}
        fac = Connect(self._input[CONF_SERIAL_NO], self._input[CONF_PASSWORD], True)
        if fac.is_password_plausible(self._packet):
            return await self.async_step_save()
        return self.async_show_form(
            step_id="password",
            data_schema=PASSWORD_SCHEMA,
            errors={"base": "invalid_auth"},
        )

    async def async_step_save(self, user_input=None):
        """Create the config entry."""
        return self.async_create_entry(
            title=f"FreeAir S/N: {self._input[CONF_SERIAL_NO]}", data=self._input
        )

    @callback
    def async_remove(self):
        """Stop waiting if the user closes the dialog."""
        if self._wait_task:
            self._wait_task.cancel()

    async def async_step_reauth(self, entry_data):
        """Ask for the password if it is wrong or was changed at the device."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        entry = self._get_reauth_entry()
        errors = {}
        if user_input is not None:
            self._input = {**entry.data, **user_input}
            if entry.options.get(CONF_SERVER_MODE, entry.data.get(CONF_SERVER_MODE, False)):
                packet = get_server(self.hass).get_last_packet(entry.data[CONF_SERIAL_NO])
                fac = Connect(self._input[CONF_SERIAL_NO], self._input[CONF_PASSWORD], True)
                if packet and not fac.is_password_plausible(packet):
                    errors = {"base": "invalid_auth"}
            else:
                errors = await self._check_cloud_password()

            if not errors:
                return self.async_update_reload_and_abort(entry, data=self._input)

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=PASSWORD_SCHEMA,
            description_placeholders={"serial_no": entry.data[CONF_SERIAL_NO]},
            errors=errors,
        )
