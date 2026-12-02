"""Config flow for NED Energy Forecast."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_API_KEY
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .api import NedAuthenticationError, NedClient, NedConnectionError
from .const import CLASSIFICATION_FORECAST, DOMAIN, TYPE_SOLAR

_LOGGER = logging.getLogger(__name__)

API_KEY_SCHEMA = vol.Schema(
    {vol.Required(CONF_API_KEY): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))}
)


class NedConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for NED Energy Forecast."""

    VERSION = 1

    async def _validate(self, api_key: str) -> str | None:
        """Return an error key, or None when the key works."""
        client = NedClient(async_get_clientsession(self.hass), api_key)
        today = dt_util.utcnow().date()
        try:
            await client.utilizations(
                type_id=TYPE_SOLAR,
                classification=CLASSIFICATION_FORECAST,
                start=today,
                end=today + timedelta(days=1),
            )
        except NedAuthenticationError:
            return "invalid_auth"
        except NedConnectionError:
            return "cannot_connect"
        except Exception:
            _LOGGER.exception("Unexpected error validating NED API key")
            return "unknown"
        return None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the API key."""
        errors: dict[str, str] = {}
        if user_input is not None:
            api_key = user_input[CONF_API_KEY].strip()
            if not (error := await self._validate(api_key)):
                await self.async_set_unique_id(DOMAIN)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="NED.nl", data={CONF_API_KEY: api_key})
            errors["base"] = error
        return self.async_show_form(step_id="user", data_schema=API_KEY_SCHEMA, errors=errors)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Start reauthentication after the key was rejected."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new API key."""
        errors: dict[str, str] = {}
        if user_input is not None:
            api_key = user_input[CONF_API_KEY].strip()
            if not (error := await self._validate(api_key)):
                return self.async_update_reload_and_abort(
                    self._get_reauth_entry(), data_updates={CONF_API_KEY: api_key}
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="reauth_confirm", data_schema=API_KEY_SCHEMA, errors=errors
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Replace the API key."""
        errors: dict[str, str] = {}
        if user_input is not None:
            api_key = user_input[CONF_API_KEY].strip()
            if not (error := await self._validate(api_key)):
                return self.async_update_reload_and_abort(
                    self._get_reconfigure_entry(), data_updates={CONF_API_KEY: api_key}
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="reconfigure", data_schema=API_KEY_SCHEMA, errors=errors
        )
