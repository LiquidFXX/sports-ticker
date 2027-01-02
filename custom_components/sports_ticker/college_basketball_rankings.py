"""NCAA Division I men's and women's basketball AP/Coaches rankings.

Reuse the established College Football poll normalization without changing
its entity ID, cache, or fetch behavior. Each NCAA league has an independent
Home Assistant storage key and nonblocking initial refresh.
"""
from __future__ import annotations

from typing import Any

import aiohttp
import async_timeout
from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .cfb_rankings import CFBRankingsCoordinator, ESPNCFBRankings
from .const import DOMAIN
from .league_data import site_resource_url

COLLEGE_BASKETBALL_RANKINGS_LEAGUES = ("ncaam", "ncaaw")


class CollegeBasketballRankingsCoordinator(CFBRankingsCoordinator):
    """Normalize both NCAA basketball polls using the proven CFB parser."""

    deferred_first_refresh = True

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, league: str
    ) -> None:
        if league not in COLLEGE_BASKETBALL_RANKINGS_LEAGUES:
            raise ValueError(f"Unsupported college basketball rankings league: {league}")
        super().__init__(hass, entry)
        self.league = league
        self._store = Store(
            hass, 1, f"{DOMAIN}.{league}_rankings.{entry.entry_id}"
        )

    async def _fetch_json(self) -> dict[str, Any]:
        url = site_resource_url(self.league, "rankings")
        async with async_timeout.timeout(12):
            response = await self.session.get(url)
            if response.status != 200:
                raise aiohttp.ClientResponseError(
                    request_info=response.request_info,
                    history=response.history, status=response.status,
                    message=f"ESPN {self.league} rankings returned HTTP {response.status}",
                    headers=response.headers,
                )
            payload = await response.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("rankings"), list):
            raise ValueError(f"ESPN {self.league} rankings response is invalid")
        return payload

    async def _async_update_data(self) -> dict[str, Any]:
        data = await super()._async_update_data()
        data["league"] = self.league
        meta = data.get("_sports_ticker_meta", {})
        if isinstance(meta, dict):
            meta["league"] = self.league
        if data.get("polls") and not meta.get("stale", True):
            # Parent saves after normalization. Persist correct league metadata.
            await self._store.async_save(data)
        return data


class ESPNCollegeBasketballRankings(ESPNCFBRankings):
    """Rankings from ESPN for NCAA men's or women's basketball."""

    def __init__(self, coordinator: CollegeBasketballRankingsCoordinator) -> None:
        super().__init__(coordinator)
        league = coordinator.league
        self._attr_unique_id = f"espn_{league}_rankings"
        label = "Men's" if league == "ncaam" else "Women's"
        self._attr_name = f"ESPN NCAA {label} Basketball Rankings"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        attrs = super().extra_state_attributes
        league = self.coordinator.league
        attrs["league"] = league
        attrs["league_name"] = (
            "NCAA Men's Basketball" if league == "ncaam"
            else "NCAA Women's Basketball"
        )
        # CFB-specific CFP is never a valid college basketball poll.
        attrs.pop("cfp", None)
        attrs.pop("cfp_dropped_out", None)
        return attrs
