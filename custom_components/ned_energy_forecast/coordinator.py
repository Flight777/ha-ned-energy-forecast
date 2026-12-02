"""Data update coordinator for NED Energy Forecast."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import NedAuthenticationError, NedClient, NedConnectionError, Utilization
from .const import (
    CLASSIFICATION_CURRENT,
    CLASSIFICATION_FORECAST,
    DOMAIN,
    FORECAST_DAYS,
    HISTORY_DAYS,
    SERIES_RENEWABLE,
    SERIES_RENEWABLE_SHARE,
    SERIES_RESIDUAL_LOAD,
    SOURCE_LOAD,
    SOURCE_SOLAR,
    SOURCE_WIND_OFFSHORE,
    SOURCE_WIND_ONSHORE,
    SOURCES,
    UPDATE_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

type NedConfigEntry = ConfigEntry[NedCoordinator]

# hour start (UTC) -> value
type Series = dict[datetime, float]


@dataclass
class NedData:
    """All series known to the integration, hourly, in MW (share in %)."""

    series: dict[str, Series] = field(default_factory=dict)
    # Hours for which a measured ("current") value was used instead of a forecast
    measured: dict[str, set[datetime]] = field(default_factory=dict)
    # Sources that failed in the last refresh (kept from the previous refresh)
    failed_sources: list[str] = field(default_factory=list)
    last_success: datetime | None = None

    def value_at(self, key: str, moment: datetime) -> float | None:
        """Return the value for the hour containing ``moment``."""
        hour = moment.astimezone(dt_util.UTC).replace(minute=0, second=0, microsecond=0)
        return self.series.get(key, {}).get(hour)

    def upcoming(
        self, key: str, start: datetime, end: datetime | None = None
    ) -> list[tuple[datetime, float]]:
        """Return (hour, value) pairs from the hour containing ``start`` onwards."""
        first = start.astimezone(dt_util.UTC).replace(minute=0, second=0, microsecond=0)
        return sorted(
            (hour, value)
            for hour, value in self.series.get(key, {}).items()
            if hour >= first and (end is None or hour < end)
        )


def _to_series(points: list[Utilization]) -> Series:
    """Convert API points (kW) to an hourly series in MW."""
    return {p.valid_from.astimezone(dt_util.UTC): round(p.capacity_kw / 1000, 1) for p in points}


def derive(series: dict[str, Series]) -> dict[str, Series]:
    """Compute renewable total, residual load and renewable share."""
    generation = (SOURCE_WIND_ONSHORE, SOURCE_WIND_OFFSHORE, SOURCE_SOLAR)
    load = series.get(SOURCE_LOAD, {})
    hours = (
        set.intersection(*(set(series.get(k, {})) for k in generation))
        if all(k in series for k in generation)
        else set()
    )

    renewable: Series = {h: round(sum(series[k][h] for k in generation), 1) for h in hours}
    residual: Series = {}
    share: Series = {}
    for hour, value in renewable.items():
        if (demand := load.get(hour)) is None:
            continue
        residual[hour] = round(demand - value, 1)
        if demand > 0:
            share[hour] = round(100 * value / demand, 1)
    return {
        SERIES_RENEWABLE: renewable,
        SERIES_RESIDUAL_LOAD: residual,
        SERIES_RENEWABLE_SHARE: share,
    }


class NedCoordinator(DataUpdateCoordinator[NedData]):
    """Fetch forecasts and recent measurements from NED."""

    config_entry: NedConfigEntry

    def __init__(self, hass: HomeAssistant, entry: NedConfigEntry, client: NedClient) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.client = client

    async def _fetch_source(self, type_id: int, activity: int) -> tuple[Series, Series]:
        """Fetch forecast and measured values for one NED type."""
        today = dt_util.utcnow().date()
        start = today - timedelta(days=HISTORY_DAYS)
        forecast, current = await asyncio.gather(
            self.client.utilizations(
                type_id=type_id,
                activity=activity,
                classification=CLASSIFICATION_FORECAST,
                start=start,
                end=today + timedelta(days=FORECAST_DAYS),
            ),
            self.client.utilizations(
                type_id=type_id,
                activity=activity,
                classification=CLASSIFICATION_CURRENT,
                start=start,
                end=today + timedelta(days=1),
            ),
        )
        return _to_series(forecast), _to_series(current)

    async def _async_update_data(self) -> NedData:
        """Refresh all sources; keep the previous series of a source that fails."""
        previous = self.data or NedData()
        results = await asyncio.gather(
            *(self._fetch_source(type_id, activity) for type_id, activity in SOURCES.values()),
            return_exceptions=True,
        )

        data = NedData()
        errors: list[BaseException] = []
        for key, result in zip(SOURCES, results, strict=True):
            if isinstance(result, NedAuthenticationError):
                raise ConfigEntryAuthFailed(str(result)) from result
            if isinstance(result, BaseException):
                errors.append(result)
                data.failed_sources.append(key)
                if key in previous.series:
                    data.series[key] = previous.series[key]
                    data.measured[key] = previous.measured.get(key, set())
                continue
            forecast, measured = result
            if not forecast and not measured:
                data.failed_sources.append(key)
                _LOGGER.debug("NED returned no data for %s", key)
                continue
            # Measured values win over the forecast for the same hour
            merged = {**forecast, **measured}
            data.series[key] = merged
            data.measured[key] = set(measured)

        if len(errors) == len(SOURCES):
            first = errors[0]
            if isinstance(first, NedConnectionError):
                raise UpdateFailed(f"Error communicating with NED: {first}") from first
            raise UpdateFailed(f"Unexpected error from NED: {first!r}") from first

        for err in errors:
            _LOGGER.debug("Partial NED refresh failure: %s", err)

        data.series.update(derive(data.series))
        data.last_success = dt_util.utcnow()
        return data
