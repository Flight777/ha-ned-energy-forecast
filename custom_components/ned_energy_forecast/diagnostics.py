"""Diagnostics for NED Energy Forecast."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant

from .coordinator import NedConfigEntry

TO_REDACT = {CONF_API_KEY}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: NedConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    data = entry.runtime_data.data
    return {
        "entry": async_redact_data(entry.as_dict(), TO_REDACT),
        "last_success": data.last_success.isoformat() if data.last_success else None,
        "failed_sources": data.failed_sources,
        "series": {
            key: {
                "hours": len(series),
                "measured_hours": len(data.measured.get(key, ())),
                "first": min(series).isoformat() if series else None,
                "last": max(series).isoformat() if series else None,
            }
            for key, series in data.series.items()
        },
    }
