"""Config flow for Enigma2 (MarCor)."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PASSWORD, CONF_PORT, CONF_TIMEOUT, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers import aiohttp_client
from homeassistant.helpers.selector import NumberSelector, NumberSelectorConfig, NumberSelectorMode

from .api import Enigma2CannotConnect, Enigma2Client, Enigma2InvalidAuth
from .const import (
    CONF_BOUQUET,
    CONF_PICON_MODE,
    CONF_SCAN_INTERVAL,
    DEFAULT_BOUQUET,
    DEFAULT_NAME,
    DEFAULT_PASSWORD,
    DEFAULT_PICON_MODE,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TIMEOUT,
    DEFAULT_USERNAME,
    DOMAIN,
    PICON_MODES,
)

_LOGGER = logging.getLogger(__name__)


class Enigma2ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Enigma2 (MarCor)."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = user_input[CONF_PORT]
            session = aiohttp_client.async_get_clientsession(self.hass)
            client = Enigma2Client(
                session=session,
                host=host,
                port=port,
                username=user_input.get(CONF_USERNAME, DEFAULT_USERNAME),
                password=user_input.get(CONF_PASSWORD, DEFAULT_PASSWORD),
                timeout=user_input.get(CONF_TIMEOUT, DEFAULT_TIMEOUT),
            )

            try:
                await client.async_get_powerstate(raise_on_error=True)
                about = await client.async_get_about()
            except Enigma2InvalidAuth:
                errors["base"] = "invalid_auth"
            except Enigma2CannotConnect:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error validating Enigma2 receiver")
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(f"{host}:{port}")
                self._abort_if_unique_id_configured()
                title = user_input.get(CONF_NAME) or about.get("model") or DEFAULT_NAME
                user_input[CONF_HOST] = host
                user_input[CONF_NAME] = title
                return self.async_create_entry(title=title, data=user_input)

        data_schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default=DEFAULT_NAME): str,
                vol.Required(CONF_HOST): str,
                vol.Optional(CONF_PORT, default=DEFAULT_PORT): vol.Coerce(int),
                vol.Optional(CONF_USERNAME, default=DEFAULT_USERNAME): str,
                vol.Optional(CONF_PASSWORD, default=DEFAULT_PASSWORD): str,
                vol.Optional(CONF_TIMEOUT, default=DEFAULT_TIMEOUT): NumberSelector(
                    NumberSelectorConfig(
                        min=3,
                        max=60,
                        step=1,
                        unit_of_measurement="s",
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Optional(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): NumberSelector(
                    NumberSelectorConfig(
                        min=5,
                        max=120,
                        step=1,
                        unit_of_measurement="s",
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Optional(CONF_PICON_MODE, default=DEFAULT_PICON_MODE): vol.In(PICON_MODES),
                vol.Optional(CONF_BOUQUET, default=DEFAULT_BOUQUET): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=data_schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Create the options flow."""
        return Enigma2OptionsFlow()


class Enigma2OptionsFlow(OptionsFlow):
    """Handle options flow for Enigma2 (MarCor)."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Manage options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        current = {**self.config_entry.data, **self.config_entry.options}
        options_schema = vol.Schema(
            {
                vol.Optional(CONF_USERNAME, default=current.get(CONF_USERNAME, DEFAULT_USERNAME)): str,
                vol.Optional(CONF_PASSWORD, default=current.get(CONF_PASSWORD, DEFAULT_PASSWORD)): str,
                vol.Optional(CONF_TIMEOUT, default=current.get(CONF_TIMEOUT, DEFAULT_TIMEOUT)): NumberSelector(
                    NumberSelectorConfig(
                        min=3,
                        max=60,
                        step=1,
                        unit_of_measurement="s",
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Optional(
                    CONF_SCAN_INTERVAL, default=current.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=5,
                        max=120,
                        step=1,
                        unit_of_measurement="s",
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Optional(CONF_PICON_MODE, default=current.get(CONF_PICON_MODE, DEFAULT_PICON_MODE)): vol.In(
                    PICON_MODES
                ),
                vol.Optional(CONF_BOUQUET, default=current.get(CONF_BOUQUET, DEFAULT_BOUQUET)): str,
            }
        )
        return self.async_show_form(step_id="init", data_schema=options_schema)
