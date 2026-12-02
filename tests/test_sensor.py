"""Sensor, action, diagnostics and setup tests."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import AsyncMock

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.ned_energy_forecast.api import (
    NedAuthenticationError,
    NedConnectionError,
)
from custom_components.ned_energy_forecast.const import (
    DOMAIN,
    SERVICE_GET_FORECAST,
    TYPE_SOLAR,
    UPDATE_INTERVAL,
)
from custom_components.ned_energy_forecast.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .conftest import API_KEY, NOW, fake_points


@pytest.fixture
async def setup_entry(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_utilizations: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> MockConfigEntry:
    """Set up the integration at a fixed moment."""
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    freezer.move_to(NOW)
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    return mock_config_entry


async def test_sensors(hass: HomeAssistant, setup_entry: MockConfigEntry) -> None:
    """Current hour uses measured values; derived series are computed."""
    assert setup_entry.state is ConfigEntryState.LOADED

    wind = hass.states.get("sensor.ned_nl_wind_onshore")
    assert wind is not None
    assert float(wind.state) == 600.0  # measured wins over forecast (500)
    assert wind.attributes["source"] == "measured"
    assert wind.attributes["unit_of_measurement"] == "MW"
    forecast = wind.attributes["forecast"]
    assert forecast[0]["datetime"] == "2026-12-02T13:00:00+00:00"
    assert forecast[1]["value"] == 500.0  # next hour: forecast only
    assert len(forecast) > 24 * 6

    assert float(hass.states.get("sensor.ned_nl_wind_and_solar").state) == 2150.0
    residual = hass.states.get("sensor.ned_nl_residual_load")
    assert float(residual.state) == 15500.0 - 2150.0
    assert residual.attributes["forecast"][1]["value"] == 15000.0 - 1900.0
    daily = residual.attributes["daily"]
    assert [d["date"] for d in daily[:2]] == ["2026-12-02", "2026-12-03"]
    assert daily[0]["max"] == 13350.0  # today mixes measured and forecast hours
    assert daily[1] == {
        "date": "2026-12-03",
        "min": 13100.0,
        "mean": 13100.0,
        "max": 13100.0,
        "hours": 24,
    }

    share = hass.states.get("sensor.ned_nl_wind_and_solar_share")
    assert float(share.state) == round(100 * 2150 / 15500, 1)


async def test_get_forecast_action(hass: HomeAssistant, setup_entry: MockConfigEntry) -> None:
    """The action returns hourly values in local time."""
    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_GET_FORECAST,
        {"series": ["residual_load", "solar"], "end": "2026-12-02T18:00:00"},
        blocking=True,
        return_response=True,
    )
    assert set(response) == {"residual_load", "solar"}
    assert response["solar"][0] == {"datetime": "2026-12-02T14:00:00+01:00", "value": 1100.0}
    assert len(response["solar"]) == 4  # 14:00..17:00 local


async def test_diagnostics(hass: HomeAssistant, setup_entry: MockConfigEntry) -> None:
    """Diagnostics redact the API key."""
    diag = await async_get_config_entry_diagnostics(hass, setup_entry)
    assert diag["entry"]["data"][CONF_API_KEY] == "**REDACTED**"
    assert API_KEY not in str(diag)
    assert diag["series"]["load"]["measured_hours"] > 0
    assert diag["failed_sources"] == []


async def test_partial_failure_keeps_previous(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    setup_entry: MockConfigEntry,
    mock_utilizations: AsyncMock,
) -> None:
    """When one source fails, its previous data is kept and the rest updates."""

    def fail_solar(_self, **kw):
        if kw["type_id"] == TYPE_SOLAR:
            raise NedConnectionError("boom")
        return fake_points(**kw)

    mock_utilizations.side_effect = fail_solar
    freezer.tick(UPDATE_INTERVAL + timedelta(minutes=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)

    # previous solar series is kept; the new hour only has a forecast value
    assert float(hass.states.get("sensor.ned_nl_solar").state) == 1000.0
    diag = await async_get_config_entry_diagnostics(hass, setup_entry)
    assert diag["failed_sources"] == ["solar"]


async def test_total_failure_marks_unavailable(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    setup_entry: MockConfigEntry,
    mock_utilizations: AsyncMock,
) -> None:
    """When everything fails, entities become unavailable."""
    mock_utilizations.side_effect = NedConnectionError("down")
    freezer.tick(UPDATE_INTERVAL + timedelta(minutes=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("sensor.ned_nl_electricity_load").state == "unavailable"


async def test_auth_failure_starts_reauth(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_utilizations: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """A rejected key during setup starts a reauth flow."""
    freezer.move_to(NOW)
    mock_utilizations.side_effect = NedAuthenticationError("bad key")
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert any(f["context"]["source"] == SOURCE_REAUTH for f in flows)


async def test_unload(hass: HomeAssistant, setup_entry: MockConfigEntry) -> None:
    """The entry unloads cleanly."""
    assert await hass.config_entries.async_unload(setup_entry.entry_id)
    await hass.async_block_till_done()
    assert setup_entry.state is ConfigEntryState.NOT_LOADED
