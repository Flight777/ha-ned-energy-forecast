"""Fixtures for NED Energy Forecast tests."""

from __future__ import annotations

from collections.abc import Generator
from datetime import date, datetime, timedelta
from unittest.mock import AsyncMock, patch

from homeassistant.const import CONF_API_KEY
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ned_energy_forecast.api import Utilization
from custom_components.ned_energy_forecast.const import (
    CLASSIFICATION_CURRENT,
    DOMAIN,
    TYPE_ELECTRICITY_LOAD,
    TYPE_SOLAR,
    TYPE_WIND_OFFSHORE,
    TYPE_WIND_ONSHORE,
)

API_KEY = "test-api-key"
NOW = datetime(2026, 12, 2, 13, 20, tzinfo=dt_util.UTC)

# Constant MW values per type: forecast / measured
VALUES = {
    TYPE_WIND_ONSHORE: (500.0, 600.0),
    TYPE_WIND_OFFSHORE: (400.0, 450.0),
    TYPE_SOLAR: (1000.0, 1100.0),
    TYPE_ELECTRICITY_LOAD: (15000.0, 15500.0),
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable custom integrations in all tests."""
    return


def fake_points(
    *, type_id: int, classification: int, start: date, end: date, **_
) -> list[Utilization]:
    """Hourly points between start and end; measured ones stop at the current hour."""
    forecast_mw, measured_mw = VALUES[type_id]
    mw = measured_mw if classification == CLASSIFICATION_CURRENT else forecast_mw
    hour = datetime.combine(start, datetime.min.time(), dt_util.UTC)
    stop = datetime.combine(end, datetime.min.time(), dt_util.UTC)
    if classification == CLASSIFICATION_CURRENT:
        stop = min(stop, NOW.replace(minute=0) + timedelta(hours=1))
    points = []
    while hour < stop:
        points.append(Utilization(hour, hour + timedelta(hours=1), mw * 1000, mw * 1000))
        hour += timedelta(hours=1)
    return points


@pytest.fixture
def mock_utilizations() -> Generator[AsyncMock]:
    """Patch the NED client."""
    with patch(
        "custom_components.ned_energy_forecast.api.NedClient.utilizations",
        autospec=True,
    ) as mock:
        mock.side_effect = lambda _self, **kw: fake_points(**kw)
        yield mock


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """A config entry."""
    return MockConfigEntry(
        domain=DOMAIN, title="NED.nl", unique_id=DOMAIN, data={CONF_API_KEY: API_KEY}
    )
