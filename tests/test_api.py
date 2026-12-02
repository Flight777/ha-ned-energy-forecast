"""Tests for the NED API client."""

from __future__ import annotations

from datetime import date

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.ned_energy_forecast.api import (
    BASE_URL,
    UTILIZATIONS_PATH,
    NedAuthenticationError,
    NedClient,
    NedConnectionError,
    NedRateLimitError,
)

URL = f"{BASE_URL}{UTILIZATIONS_PATH}"


def record(hour: int, kw: float) -> dict:
    return {
        "@type": "Utilization",
        "capacity": kw,
        "volume": kw,
        "validfrom": f"2026-12-03T{hour:02d}:00:00+00:00",
        "validto": f"2026-12-03T{hour + 1:02d}:00:00+00:00",
    }


async def test_pagination(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Pages are followed through hydra:next."""
    aioclient_mock.get(
        URL,
        params={"page": "2"},
        json={"hydra:member": [record(2, 3000), {"broken": True}]},
    )
    aioclient_mock.get(
        URL,
        json={
            "hydra:member": [record(0, 1000), record(1, 2000)],
            "hydra:view": {"hydra:next": f"{UTILIZATIONS_PATH}?page=2"},
        },
    )
    client = NedClient(async_get_clientsession(hass), "key")
    points = await client.utilizations(
        type_id=1, classification=1, start=date(2026, 12, 3), end=date(2026, 12, 4)
    )
    assert [p.capacity_kw for p in points] == [1000, 2000, 3000]
    first_call = aioclient_mock.mock_calls[0]
    assert first_call[3]["X-AUTH-TOKEN"] == "key"


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, NedAuthenticationError),
        (403, NedAuthenticationError),
        (429, NedRateLimitError),
        (500, NedConnectionError),
    ],
)
async def test_errors(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status: int, error: type[Exception]
) -> None:
    """HTTP errors map to the right exceptions."""
    aioclient_mock.get(URL, status=status)
    client = NedClient(async_get_clientsession(hass), "key")
    with pytest.raises(error):
        await client.utilizations(
            type_id=1, classification=1, start=date(2026, 12, 3), end=date(2026, 12, 4)
        )


async def test_timeout(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """A timeout becomes a connection error."""
    aioclient_mock.get(URL, exc=TimeoutError)
    client = NedClient(async_get_clientsession(hass), "key")
    with pytest.raises(NedConnectionError):
        await client.utilizations(
            type_id=1, classification=1, start=date(2026, 12, 3), end=date(2026, 12, 4)
        )
