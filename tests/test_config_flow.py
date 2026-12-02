"""Config flow tests."""

from __future__ import annotations

from unittest.mock import AsyncMock

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_API_KEY
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ned_energy_forecast.api import (
    NedAuthenticationError,
    NedConnectionError,
)
from custom_components.ned_energy_forecast.const import DOMAIN

from .conftest import API_KEY


async def test_user_flow(hass: HomeAssistant, mock_utilizations: AsyncMock) -> None:
    """A valid key creates the entry."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: f"  {API_KEY} "}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "NED.nl"
    assert result["data"] == {CONF_API_KEY: API_KEY}


@pytest.mark.parametrize(
    ("side_effect", "error"),
    [
        (NedAuthenticationError, "invalid_auth"),
        (NedConnectionError, "cannot_connect"),
        (RuntimeError, "unknown"),
    ],
)
async def test_user_flow_errors(
    hass: HomeAssistant, mock_utilizations: AsyncMock, side_effect: type[Exception], error: str
) -> None:
    """Errors are shown and the flow recovers."""
    original = mock_utilizations.side_effect
    mock_utilizations.side_effect = side_effect
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: API_KEY}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    mock_utilizations.side_effect = original
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: API_KEY}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_single_instance(
    hass: HomeAssistant, mock_utilizations: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """Only one entry is allowed."""
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_reauth(
    hass: HomeAssistant, mock_utilizations: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """Reauth stores the new key."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "new-key"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data[CONF_API_KEY] == "new-key"


async def test_reconfigure(
    hass: HomeAssistant, mock_utilizations: AsyncMock, mock_config_entry: MockConfigEntry
) -> None:
    """Reconfigure replaces the key, rejecting a bad one first."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"

    original = mock_utilizations.side_effect
    mock_utilizations.side_effect = NedAuthenticationError
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "bad"}
    )
    assert result["errors"] == {"base": "invalid_auth"}

    mock_utilizations.side_effect = original
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "other-key"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.data[CONF_API_KEY] == "other-key"
