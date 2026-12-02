"""Actions for NED Energy Forecast."""

from __future__ import annotations

from datetime import datetime

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .const import ALL_SERIES, ATTR_SERIES, DOMAIN, SERVICE_GET_FORECAST
from .coordinator import NedConfigEntry

ATTR_START = "start"
ATTR_END = "end"

SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_SERIES): vol.All(cv.ensure_list, [vol.In(ALL_SERIES)]),
        vol.Optional(ATTR_START): cv.datetime,
        vol.Optional(ATTR_END): cv.datetime,
    }
)


def _loaded_entry(hass: HomeAssistant) -> NedConfigEntry:
    entries: list[NedConfigEntry] = [
        e for e in hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED
    ]
    if not entries:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")
    return entries[0]


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=dt_util.get_default_time_zone())


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration's actions."""

    async def get_forecast(call: ServiceCall) -> ServiceResponse:
        data = _loaded_entry(hass).runtime_data.data
        start = _aware(call.data.get(ATTR_START)) or dt_util.utcnow()
        end = _aware(call.data.get(ATTR_END))
        return {
            series: [
                {"datetime": dt_util.as_local(hour).isoformat(), "value": value}
                for hour, value in data.upcoming(series, start, end)
            ]
            for series in call.data[ATTR_SERIES]
        }

    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_FORECAST,
        get_forecast,
        schema=SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
