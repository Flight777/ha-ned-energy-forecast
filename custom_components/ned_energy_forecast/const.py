"""Constants for the NED Energy Forecast integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "ned_energy_forecast"

ATTRIBUTION: Final = "Data provided by Nationaal Energie Dashboard (ned.nl)"

UPDATE_INTERVAL: Final = timedelta(hours=1)

# NED API identifiers (see https://ned.nl/datacatalogus)
POINT_NETHERLANDS: Final = 0
ACTIVITY_PROVIDING: Final = 1
ACTIVITY_CONSUMING: Final = 2  # ElectricityLoad only answers with this (docs say 1)
CLASSIFICATION_FORECAST: Final = 1
CLASSIFICATION_CURRENT: Final = 2
GRANULARITY_HOUR: Final = 5
GRANULARITY_TZ_UTC: Final = 0

TYPE_WIND_ONSHORE: Final = 1
TYPE_SOLAR: Final = 2
TYPE_WIND_OFFSHORE: Final = 51  # "WindOffshoreC", the series ned.nl itself shows
TYPE_ELECTRICITY_LOAD: Final = 59

# Series fetched from the API, keyed by our own identifier
SOURCE_WIND_ONSHORE: Final = "wind_onshore"
SOURCE_WIND_OFFSHORE: Final = "wind_offshore"
SOURCE_SOLAR: Final = "solar"
SOURCE_LOAD: Final = "load"

# our key -> (NED type id, NED activity id)
SOURCES: Final[dict[str, tuple[int, int]]] = {
    SOURCE_WIND_ONSHORE: (TYPE_WIND_ONSHORE, ACTIVITY_PROVIDING),
    SOURCE_WIND_OFFSHORE: (TYPE_WIND_OFFSHORE, ACTIVITY_PROVIDING),
    SOURCE_SOLAR: (TYPE_SOLAR, ACTIVITY_PROVIDING),
    SOURCE_LOAD: (TYPE_ELECTRICITY_LOAD, ACTIVITY_CONSUMING),
}

# Derived series
SERIES_RENEWABLE: Final = "renewable"
SERIES_RESIDUAL_LOAD: Final = "residual_load"
SERIES_RENEWABLE_SHARE: Final = "renewable_share"

ALL_SERIES: Final = (
    SOURCE_WIND_ONSHORE,
    SOURCE_WIND_OFFSHORE,
    SOURCE_SOLAR,
    SOURCE_LOAD,
    SERIES_RENEWABLE,
    SERIES_RESIDUAL_LOAD,
    SERIES_RENEWABLE_SHARE,
)

# How far back/ahead we request data
HISTORY_DAYS: Final = 1
FORECAST_DAYS: Final = 8

SERVICE_GET_FORECAST: Final = "get_forecast"
ATTR_SERIES: Final = "series"
