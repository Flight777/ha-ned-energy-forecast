"""Minimal asynchronous client for the Nationaal Energie Dashboard (NED) API."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import date, datetime
import socket
from typing import Any

from aiohttp import ClientError, ClientResponseError, ClientSession

from .const import (
    ACTIVITY_PROVIDING,
    GRANULARITY_HOUR,
    GRANULARITY_TZ_UTC,
    POINT_NETHERLANDS,
)

BASE_URL = "https://api.ned.nl"
UTILIZATIONS_PATH = "/v1/utilizations"
ITEMS_PER_PAGE = 200
MAX_PAGES = 10


class NedError(Exception):
    """Generic NED API error."""


class NedAuthenticationError(NedError):
    """The API key was rejected."""


class NedConnectionError(NedError):
    """The API could not be reached or answered with an error."""


class NedRateLimitError(NedConnectionError):
    """The API rate limit was exceeded."""


@dataclass(frozen=True, slots=True)
class Utilization:
    """One NED data point."""

    valid_from: datetime
    valid_to: datetime
    capacity_kw: float
    volume_kwh: float


def _members(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the items of a (JSON-LD) collection, with or without hydra prefix."""
    items = payload.get("hydra:member", payload.get("member"))
    return items if isinstance(items, list) else []


def _next_page(payload: dict[str, Any]) -> str | None:
    """Return the relative URL of the next page, if any."""
    view = payload.get("hydra:view", payload.get("view")) or {}
    nxt = view.get("hydra:next", view.get("next"))
    return nxt if isinstance(nxt, str) else None


def _parse(item: dict[str, Any]) -> Utilization | None:
    """Parse one utilization record, skipping malformed ones."""
    try:
        return Utilization(
            valid_from=datetime.fromisoformat(item["validfrom"]),
            valid_to=datetime.fromisoformat(item["validto"]),
            capacity_kw=float(item.get("capacity") or 0),
            volume_kwh=float(item.get("volume") or 0),
        )
    except (KeyError, TypeError, ValueError):
        return None


class NedClient:
    """Client for the NED utilizations endpoint."""

    def __init__(
        self, session: ClientSession, api_key: str, *, request_timeout: float = 30
    ) -> None:
        """Initialize the client."""
        self._session = session
        self._api_key = api_key
        self._timeout = request_timeout

    async def _get(self, url: str, params: dict[str, Any] | None) -> dict[str, Any]:
        headers = {
            "Accept": "application/ld+json",
            "X-AUTH-TOKEN": self._api_key,
            "User-Agent": "HomeAssistant-ned_energy_forecast",
        }
        try:
            async with asyncio.timeout(self._timeout):
                response = await self._session.get(url, params=params, headers=headers)
                if response.status in (401, 403):
                    raise NedAuthenticationError("Invalid or expired NED API key")
                if response.status == 429:
                    raise NedRateLimitError("NED API rate limit exceeded")
                response.raise_for_status()
                return await response.json(content_type=None)
        except TimeoutError as err:
            raise NedConnectionError("Timeout while connecting to NED") from err
        except ClientResponseError as err:
            raise NedConnectionError(f"NED API returned HTTP {err.status}") from err
        except (ClientError, socket.gaierror, ValueError) as err:
            raise NedConnectionError("Error communicating with NED") from err

    async def utilizations(
        self,
        *,
        type_id: int,
        classification: int,
        start: date,
        end: date,
        point: int = POINT_NETHERLANDS,
        activity: int = ACTIVITY_PROVIDING,
        granularity: int = GRANULARITY_HOUR,
        granularity_timezone: int = GRANULARITY_TZ_UTC,
    ) -> list[Utilization]:
        """Return hourly utilizations with validfrom in [start, end)."""
        params: dict[str, Any] | None = {
            "point": point,
            "type": type_id,
            "granularity": granularity,
            "granularitytimezone": granularity_timezone,
            "classification": classification,
            "activity": activity,
            "validfrom[after]": start.isoformat(),
            "validfrom[strictly_before]": end.isoformat(),
            "order[validfrom]": "asc",
            "itemsPerPage": ITEMS_PER_PAGE,
        }
        url = f"{BASE_URL}{UTILIZATIONS_PATH}"
        result: list[Utilization] = []
        for _ in range(MAX_PAGES):
            payload = await self._get(url, params)
            result.extend(p for p in map(_parse, _members(payload)) if p is not None)
            nxt = _next_page(payload)
            if not nxt:
                break
            url, params = f"{BASE_URL}{nxt}", None
        return result
