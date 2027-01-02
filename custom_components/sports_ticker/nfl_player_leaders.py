"""NFL league-wide season statistical leaders, separate from fantasy/game leaders.

The ESPN football by-athlete API requires group:category query values. This
coordinator polls much less often than the live scoreboards and never blocks
config-entry startup while loading seven independent leaderboard categories.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any
from urllib.parse import urlencode

import aiohttp
import async_timeout

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import CoordinatorEntity, DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import SportsTickerCoordinator

_LOGGER = logging.getLogger(__name__)
NFL_PLAYER_LEADERS_URL = (
    "https://site.web.api.espn.com/apis/common/v3/sports/football/nfl/statistics/byathlete"
)
NFL_PLAYER_LEADERS_LIMIT = 10
NFL_PLAYER_LEADERS_REFRESH_MINUTES = 30

# ESPN's category is the form "group:category"; sort is "category.stat".
NFL_PLAYER_LEADER_CATEGORIES: tuple[dict[str, str], ...] = (
    {"key": "passing_yards", "label": "Passing Yards", "abbreviation": "YDS",
     "category": "offense:passing", "sort": "passing.passingYards:desc",
     "stat_keys": "passingYards,passing yards,PYDS"},
    {"key": "passing_touchdowns", "label": "Passing Touchdowns", "abbreviation": "TD",
     "category": "offense:passing", "sort": "passing.passingTouchdowns:desc",
     "stat_keys": "passingTouchdowns,passing touchdowns,TD"},
    {"key": "rushing_yards", "label": "Rushing Yards", "abbreviation": "YDS",
     "category": "offense:rushing", "sort": "rushing.rushingYards:desc",
     "stat_keys": "rushingYards,rushing yards,RYDS"},
    {"key": "receiving_yards", "label": "Receiving Yards", "abbreviation": "YDS",
     "category": "offense:receiving", "sort": "receiving.receivingYards:desc",
     "stat_keys": "receivingYards,receiving yards,RECYDS"},
    {"key": "total_touchdowns", "label": "Total Touchdowns", "abbreviation": "TD",
     "category": "scoring:scoring", "sort": "scoring.totalTouchdowns:desc",
     "stat_keys": "totalTouchdowns,total touchdowns,TD"},
    {"key": "sacks", "label": "Sacks", "abbreviation": "SACK",
     "category": "defense:defensive", "sort": "defensive.sacks:desc",
     "stat_keys": "sacks,SACK"},
    {"key": "tackles", "label": "Total Tackles", "abbreviation": "TOT",
     "category": "defense:defensive", "sort": "defensive.totalTackles:desc",
     "stat_keys": "totalTackles,total tackles,TOT"},
)


def nfl_season(now: Any) -> int:
    """NFL season spans two calendar years (January belongs to prior season)."""
    return now.year if now.month >= 8 else now.year - 1


def build_nfl_leaders_url(spec: dict[str, str], season: int) -> str:
    params = {
        "region": "us",
        "lang": "en",
        "contentorigin": "espn",
        "isqualified": "false",
        "category": spec["category"],
        "sort": spec["sort"],
        "season": str(season),
        "seasontype": "2",
        "limit": str(NFL_PLAYER_LEADERS_LIMIT),
    }
    return NFL_PLAYER_LEADERS_URL + "?" + urlencode(params)


class NFLPlayerLeadersCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Cache league-wide season leaders with per-category failure isolation."""

    deferred_first_refresh = True  # avoid slow multi-category work during setup

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.session = async_get_clientsession(hass)
        self._store = Store(
            hass, 1, f"{DOMAIN}.nfl_player_leaders.{entry.entry_id}"
        )
        self._last_good: dict[str, Any] = {}
        super().__init__(
            hass, _LOGGER, name=f"{DOMAIN}_nfl_player_leaders",
            update_interval=timedelta(minutes=NFL_PLAYER_LEADERS_REFRESH_MINUTES),
        )

    async def async_load_cached_data(self) -> None:
        saved = await self._store.async_load()
        if isinstance(saved, dict):
            self._last_good = saved
            self.data = dict(saved)

    async def _fetch_category(self, spec: dict[str, str], season: int) -> list[dict[str, Any]]:
        url = build_nfl_leaders_url(spec, season)
        async with async_timeout.timeout(8):
            response = await self.session.get(url)
            if response.status != 200:
                raise ValueError(f"ESPN NFL leader request returned HTTP {response.status}")
            payload = await response.json()
        if not isinstance(payload, dict):
            raise ValueError("ESPN NFL leader response was not a JSON object")
        leaders = SportsTickerCoordinator._extract_player_leaders(
            payload, spec["stat_keys"].split(","),
            NFL_PLAYER_LEADERS_LIMIT, sort=spec["sort"],
        )
        if not leaders or all(row.get("value") is None for row in leaders):
            raise ValueError("ESPN returned no usable player statistics")
        return leaders

    async def _async_update_data(self) -> dict[str, Any]:
        now = dt_util.utcnow()
        timestamp = now.isoformat()
        season = nfl_season(now)
        prior = self._last_good if self._last_good.get("season") == season else {}
        prior_categories = prior.get("categories", {})
        if not isinstance(prior_categories, dict):
            prior_categories = {}
        gate = asyncio.Semaphore(3)

        async def gather_category(spec: dict[str, str]) -> tuple[str, dict[str, Any]]:
            key = spec["key"]
            async with gate:
                try:
                    leaders = await self._fetch_category(spec, season)
                    return key, {
                        "label": spec["label"], "abbreviation": spec["abbreviation"],
                        "leaders": leaders, "stale": False, "error": None,
                    }
                except Exception as err:
                    _LOGGER.debug("NFL leaderboard %s unavailable: %s", key, err)
                    cached = prior_categories.get(key)
                    if isinstance(cached, dict):
                        result = dict(cached)
                        result.update({"stale": True, "error": str(err)})
                    else:
                        result = {
                            "label": spec["label"],
                            "abbreviation": spec["abbreviation"],
                            "leaders": [], "stale": True, "error": str(err),
                        }
                    return key, result

        results = await asyncio.gather(
            *(gather_category(spec) for spec in NFL_PLAYER_LEADER_CATEGORIES)
        )
        categories = dict(results)
        successful = [
            key for key, item in categories.items()
            if not item["stale"] and item["leaders"]
        ]
        errors = {
            key: item["error"] for key, item in categories.items()
            if item["error"]
        }
        data = {
            "league": "nfl",
            "data_type": "player_leaders",
            "season": season,
            "season_type": 2,
            "limit": NFL_PLAYER_LEADERS_LIMIT,
            "categories": categories,
            "successful_categories": successful,
            "category_errors": errors,
            "_sports_ticker_meta": {
                "stale": any(value["stale"] for value in categories.values()),
                "source": "espn" if successful else "cache",
                "last_attempted_update": timestamp,
                "last_successful_update": timestamp if successful
                else prior.get("_sports_ticker_meta", {}).get("last_successful_update"),
                "last_error": "; ".join(f"{k}: {v}" for k, v in errors.items()) or None,
            },
        }
        if successful:
            self._last_good = data
            await self._store.async_save(data)
        return data


class ESPNNFLPlayerLeadersRaw(CoordinatorEntity[NFLPlayerLeadersCoordinator], SensorEntity):
    """NFL league-wide players ranked by season statistics."""

    _attr_icon = "mdi:account-star-outline"
    _attr_unique_id = "espn_nfl_player_leaders_raw"
    _attr_name = "ESPN NFL Player Leaders Raw"

    def __init__(self, coordinator: NFLPlayerLeadersCoordinator) -> None:
        super().__init__(coordinator)

    @property
    def available(self) -> bool:
        return isinstance(self.coordinator.data, dict)

    @property
    def native_value(self) -> str:
        data = self.coordinator.data or {}
        if not data:
            return "Loading NFL leaders"
        categories = data.get("categories") if isinstance(data.get("categories"), dict) else {}
        populated = sum(
            1 for item in categories.values()
            if isinstance(item, dict) and item.get("leaders")
        )
        stale = bool(data.get("_sports_ticker_meta", {}).get("stale"))
        return f"{data.get('season', 'NFL')} season - {populated} categories" + (
            " (partially cached)" if stale and populated else ""
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        categories = data.get("categories", {})
        meta = data.get("_sports_ticker_meta", {})
        if not isinstance(categories, dict):
            categories = {}
        if not isinstance(meta, dict):
            meta = {}
        return {
            "league": "nfl", "league_name": "NFL",
            "data_type": "player_leaders", "season": data.get("season"),
            "season_type": data.get("season_type"), "limit": data.get("limit"),
            "categories": categories,
            **{key: item.get("leaders", [])
               for key, item in categories.items() if isinstance(item, dict)},
            "successful_categories": data.get("successful_categories", []),
            "category_errors": data.get("category_errors", {}),
            "stale": bool(meta.get("stale", False)),
            "source": meta.get("source"),
            "last_successful_update": meta.get("last_successful_update"),
            "last_attempted_update": meta.get("last_attempted_update"),
            "last_error": meta.get("last_error"),
        }
