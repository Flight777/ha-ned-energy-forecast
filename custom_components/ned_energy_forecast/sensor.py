"""Sensors for NED Energy Forecast."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import (
    ATTRIBUTION,
    DOMAIN,
    SERIES_RENEWABLE,
    SERIES_RENEWABLE_SHARE,
    SERIES_RESIDUAL_LOAD,
    SOURCE_LOAD,
    SOURCE_SOLAR,
    SOURCE_WIND_OFFSHORE,
    SOURCE_WIND_ONSHORE,
)
from .coordinator import NedConfigEntry, NedCoordinator

# The coordinator handles all updates; entities never poll on their own.
PARALLEL_UPDATES = 0

ATTR_FORECAST = "forecast"
ATTR_DAILY = "daily"
ATTR_SOURCE = "source"


@dataclass(frozen=True, kw_only=True)
class NedSensorDescription(SensorEntityDescription):
    """Describes a NED sensor."""

    series: str
    daily_summary: bool = False


POWER = {
    "device_class": SensorDeviceClass.POWER,
    "state_class": SensorStateClass.MEASUREMENT,
    "native_unit_of_measurement": UnitOfPower.MEGA_WATT,
    "suggested_display_precision": 0,
}

SENSORS: tuple[NedSensorDescription, ...] = (
    NedSensorDescription(
        key=SOURCE_WIND_ONSHORE,
        translation_key=SOURCE_WIND_ONSHORE,
        series=SOURCE_WIND_ONSHORE,
        **POWER,
    ),
    NedSensorDescription(
        key=SOURCE_WIND_OFFSHORE,
        translation_key=SOURCE_WIND_OFFSHORE,
        series=SOURCE_WIND_OFFSHORE,
        **POWER,
    ),
    NedSensorDescription(
        key=SOURCE_SOLAR, translation_key=SOURCE_SOLAR, series=SOURCE_SOLAR, **POWER
    ),
    NedSensorDescription(key=SOURCE_LOAD, translation_key=SOURCE_LOAD, series=SOURCE_LOAD, **POWER),
    NedSensorDescription(
        key=SERIES_RENEWABLE, translation_key=SERIES_RENEWABLE, series=SERIES_RENEWABLE, **POWER
    ),
    NedSensorDescription(
        key=SERIES_RESIDUAL_LOAD,
        translation_key=SERIES_RESIDUAL_LOAD,
        series=SERIES_RESIDUAL_LOAD,
        daily_summary=True,
        **POWER,
    ),
    NedSensorDescription(
        key=SERIES_RENEWABLE_SHARE,
        translation_key=SERIES_RENEWABLE_SHARE,
        series=SERIES_RENEWABLE_SHARE,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        daily_summary=True,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NedConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up NED sensors."""
    coordinator = entry.runtime_data
    async_add_entities(NedSensor(coordinator, description) for description in SENSORS)


class NedSensor(CoordinatorEntity[NedCoordinator], SensorEntity):
    """A NED value for the current hour, with the hourly forecast as attribute."""

    entity_description: NedSensorDescription
    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION
    # The forecast is large and changes every refresh; keep it out of the recorder.
    _unrecorded_attributes = frozenset({ATTR_FORECAST, ATTR_DAILY})

    def __init__(self, coordinator: NedCoordinator, description: NedSensorDescription) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name="NED.nl",
            manufacturer="Nationaal Energie Dashboard",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://ned.nl",
        )

    @property
    def available(self) -> bool:
        """Available when there is a value for the current hour."""
        return super().available and self.native_value is not None

    @property
    def native_value(self) -> float | None:
        """Value for the current hour (measured where available, else forecast)."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.value_at(self.entity_description.series, dt_util.utcnow())

    @property
    def extra_state_attributes(self) -> Mapping[str, Any] | None:
        """Hourly forecast from the current hour onward, plus daily summary."""
        data = self.coordinator.data
        if data is None:
            return None
        series = self.entity_description.series
        now = dt_util.utcnow()
        attrs: dict[str, Any] = {
            ATTR_SOURCE: "measured"
            if now.replace(minute=0, second=0, microsecond=0) in data.measured.get(series, set())
            else "forecast",
            ATTR_FORECAST: [
                {"datetime": hour.isoformat(), "value": value}
                for hour, value in data.upcoming(series, now)
            ],
        }
        if self.entity_description.daily_summary:
            attrs[ATTR_DAILY] = daily_summary(data.upcoming(series, dt_util.start_of_local_day()))
        return attrs


def daily_summary(points: list[tuple[Any, float]]) -> list[dict[str, Any]]:
    """Summarize hourly points per local calendar day (complete days only)."""
    days: dict[str, list[float]] = {}
    for hour, value in points:
        days.setdefault(dt_util.as_local(hour).date().isoformat(), []).append(value)
    return [
        {
            "date": day,
            "min": min(values),
            "mean": round(sum(values) / len(values), 1),
            "max": max(values),
            "hours": len(values),
        }
        for day, values in days.items()
        if len(values) >= 20
    ]
