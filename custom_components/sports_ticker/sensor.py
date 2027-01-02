from __future__ import annotations

from typing import Any, Callable

from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .favorites import favorite_codes, favorite_names, mark_favorite_events
from .cfb_rankings import CFBRankingsCoordinator, ESPNCFBRankings
from .college_basketball_rankings import ESPNCollegeBasketballRankings
from .const import DOMAIN, CONF_LEAGUES, CONF_FAVORITE_TEAMS, CONF_FAVORITE_TEAM_NAMES, LEAGUES, LEAGUE_LABELS, TEAM_OPTIONS, CONF_TICKER_SPEED, DEFAULT_TICKER_SPEED, CONF_TICKER_THEME, DEFAULT_TICKER_THEME, CONF_SPOILER_DELAY, DEFAULT_SPOILER_DELAY, SPOILER_DELAY_OPTIONS
from .coordinator import MLB_PLAYER_LEADERS_KEY, SportsTickerCoordinator
from .league_data import GENERIC_STANDINGS_LEAGUES, POSTSEASON_LEAGUES, TEAM_LEAGUES
from .mlb_standings import ESPNMLBStandingsRaw, MLBStandingsCoordinator
from .next_game import ESPNFavoriteTeamNextGame, FavoriteTeamScheduleCoordinator
from .nfl_fantasy import ESPNNFLFantasyRaw, NFLFantasyCoordinator
from .nfl_player_leaders import ESPNNFLPlayerLeadersRaw
from .nfl_standings import ESPNNFLStandingsRaw, NFLStandingsCoordinator
from .postseason import ESPNPostseason, PostseasonCoordinator
from .standings import ESPNLeagueStandingsRaw, LeagueStandingsCoordinator
from .spoiler_delay import DelayedScoreboardBuffer


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    """Register preinitialized sensors without network calls or retry exceptions."""
    runtime = hass.data[DOMAIN][entry.entry_id]
    coordinator: SportsTickerCoordinator = runtime["scoreboard"]
    auxiliary = runtime["auxiliary"]
    leagues = coordinator.leagues
    entities: list[SensorEntity] = [
        ESPNRawScoreboard(coordinator, league) for league in leagues
    ]

    settings = {**entry.data, **entry.options}
    try:
        spoiler_delay = int(settings.get(CONF_SPOILER_DELAY, DEFAULT_SPOILER_DELAY))
    except (TypeError, ValueError):
        spoiler_delay = DEFAULT_SPOILER_DELAY
    if spoiler_delay in SPOILER_DELAY_OPTIONS and spoiler_delay > 0:
        entities.extend(
            ESPNDelayedScoreboard(coordinator, league, spoiler_delay)
            for league in leagues
        )

    for league in leagues:
        next_game = auxiliary.get(f"next_game:{league}")
        if next_game is not None:
            entities.append(ESPNFavoriteTeamNextGame(next_game))
        for code in favorite_codes(settings, league):
            team_next_game = auxiliary.get(f"next_game:{league}:{code}")
            if team_next_game is not None:
                entities.append(
                    ESPNFavoriteTeamNextGame(team_next_game, team_code=code)
                )

    if "nfl" in leagues:
        entities.append(ESPNNFLStandingsRaw(auxiliary["nfl_standings"]))
        entities.append(ESPNNFLFantasyRaw(auxiliary["nfl_fantasy"]))
        entities.append(ESPNNFLPlayerLeadersRaw(auxiliary["nfl_player_leaders"]))

    if "mlb" in leagues:
        entities.append(ESPNMLBStandingsRaw(auxiliary["mlb_standings"]))
        entities.append(ESPNMLBPlayerLeaders(coordinator))

    for league in leagues:
        standings = auxiliary.get(f"standings:{league}")
        if standings is not None:
            entities.append(ESPNLeagueStandingsRaw(standings))

    if "cfb" in leagues:
        entities.append(ESPNCFBRankings(auxiliary["cfb_rankings"]))
    for basketball_league in ("ncaam", "ncaaw"):
        if basketball_league in leagues:
            entities.append(
                ESPNCollegeBasketballRankings(
                    auxiliary[f"{basketball_league}_rankings"]
                )
            )

    for league in leagues:
        postseason = auxiliary.get(f"postseason:{league}")
        if postseason is not None:
            entities.append(ESPNPostseason(postseason))

    async_add_entities(entities, update_before_add=False)


class ESPNRawScoreboard(CoordinatorEntity[SportsTickerCoordinator], SensorEntity):
    """Raw ESPN scoreboard sensor."""
    _attr_icon = "mdi:scoreboard-outline"

    def __init__(self, coordinator: SportsTickerCoordinator, league: str) -> None:
        super().__init__(coordinator); self.league = league; self.league_name = LEAGUE_LABELS.get(league, league.upper()); self._attr_unique_id = f"espn_{league}_scoreboard_raw"; self._attr_name = f"ESPN {self.league_name} Scoreboard Raw"

    def _get_data(self) -> dict[str, Any]:
        """Return this entity's snapshot, never another entity's state."""
        data = self.coordinator.data.get(self.league) if self.coordinator.data else None
        return data if isinstance(data, dict) else {}

    @property
    def available(self) -> bool:
        return bool(self._get_data())

    @property
    def native_value(self) -> str:
        data = self._get_data()
        if not data: return "No data"
        events = data.get("events", []) if isinstance(data.get("events"), list) else []; meta = data.get("_sports_ticker_meta", {})
        return f"Cached - {len(events)} games" if isinstance(meta, dict) and meta.get("stale") else f"{len(events)} games"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self._get_data()
        opts = {**self.coordinator.entry.data, **self.coordinator.entry.options}; meta = data.get("_sports_ticker_meta", {})
        if not isinstance(meta, dict): meta = {}
        codes = favorite_codes(opts, self.league)
        favorite = codes[0] if codes else None
        attrs = {
            "league": self.league,
            "league_name": self.league_name,
            # Legacy scalar attributes remain unchanged for existing cards.
            "favorite_team": favorite,
            "favorite_team_name": self._favorite_team_name(favorite),
            "favorite_teams": codes,
            "has_favorite_team": bool(codes),
            "stale": bool(meta.get("stale", False)),
            "source": meta.get("source"),
            "last_successful_update": meta.get("last_successful_update"),
            "last_attempted_update": meta.get("last_attempted_update"),
            "last_error": meta.get("last_error"),
            "events": mark_favorite_events(data.get("events", []), codes),
            "leagues": data.get("leagues"),
            "day": data.get("day"),
            "season": data.get("season"),
            "next": data.get("next"),
            "ticker_speed": int(opts.get(CONF_TICKER_SPEED, DEFAULT_TICKER_SPEED)),
            "ticker_theme": str(opts.get(CONF_TICKER_THEME, DEFAULT_TICKER_THEME)),
        }
        return attrs

    def _favorite_team_name(self, favorite_team: str | None) -> str | None:
        if not favorite_team:
            return None
        opts = {**self.coordinator.entry.data, **self.coordinator.entry.options}
        return favorite_names(opts, self.league).get(favorite_team, favorite_team)


class ESPNDelayedScoreboard(ESPNRawScoreboard):
    """An optional scoreboard that never reads live scores at render time."""

    _attr_icon = "mdi:clock-outline"

    def __init__(
        self, coordinator: SportsTickerCoordinator, league: str, delay_seconds: int
    ) -> None:
        super().__init__(coordinator, league)
        self._attr_unique_id = f"espn_{league}_scoreboard_delayed"
        self._attr_name = f"ESPN {self.league_name} Scoreboard Delayed"
        self._buffer = DelayedScoreboardBuffer(delay_seconds)
        self._delayed_data: dict[str, Any] | None = None
        self._cancel_release: Callable[[], None] | None = None

    def _get_data(self) -> dict[str, Any]:
        # Never fall back to the coordinator's current data, even on startup or
        # after a failed fetch; doing so would reveal scores before the delay.
        return self._delayed_data if self._delayed_data is not None else {}

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # Coordinator may have completed its initial refresh before entities
        # were added. Treat that payload as newly observed, not historical.
        self._handle_coordinator_update()

    async def async_will_remove_from_hass(self) -> None:
        if self._cancel_release is not None:
            self._cancel_release()
            self._cancel_release = None
        await super().async_will_remove_from_hass()

    def _handle_coordinator_update(self) -> None:
        """Queue independent copies of coordinator data, not references."""
        if not self.hass or not self.coordinator.data:
            return
        snapshot = self.coordinator.data.get(self.league)
        if not isinstance(snapshot, dict):
            return
        self._buffer.enqueue(snapshot, dt_util.utcnow())
        self._schedule_next_release()

    def _schedule_next_release(self) -> None:
        if self._cancel_release is not None:
            return
        next_due = self._buffer.next_due
        if next_due is None:
            return
        seconds = max(0.0, (next_due - dt_util.utcnow()).total_seconds())
        self._cancel_release = async_call_later(self.hass, seconds, self._release_ready)

    def _release_ready(self, _now: Any) -> None:
        self._cancel_release = None
        ready = self._buffer.take_ready(dt_util.utcnow())
        if ready is not None:
            self._delayed_data = ready
            self.async_write_ha_state()
        self._schedule_next_release()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        attrs = super().extra_state_attributes
        attrs["spoiler_delay_seconds"] = self._buffer.delay_seconds
        return attrs


class ESPNMLBPlayerLeaders(CoordinatorEntity[SportsTickerCoordinator], SensorEntity):
    """Raw ESPN MLB player leaders sensor."""
    _attr_icon = "mdi:account-star-outline"; _attr_unique_id = "espn_mlb_player_leaders_raw"; _attr_name = "ESPN MLB Player Leaders Raw"

    def __init__(self, coordinator: SportsTickerCoordinator) -> None: super().__init__(coordinator)

    @property
    def available(self) -> bool: return bool(self.coordinator.data) and isinstance(self.coordinator.data.get(MLB_PLAYER_LEADERS_KEY), dict)

    @property
    def native_value(self) -> str:
        if not self.coordinator.data: return "No data"
        data = self.coordinator.data.get(MLB_PLAYER_LEADERS_KEY, {})
        if not isinstance(data, dict): return "No data"
        categories = data.get("categories", {}) if isinstance(data.get("categories"), dict) else {}; meta = data.get("_sports_ticker_meta", {})
        return f"Cached - {len(categories)} categories" if isinstance(meta, dict) and meta.get("stale") else f"{len(categories)} categories"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data.get(MLB_PLAYER_LEADERS_KEY, {}) if self.coordinator.data else {}
        if not isinstance(data, dict): data = {}
        meta = data.get("_sports_ticker_meta", {}) if isinstance(data.get("_sports_ticker_meta"), dict) else {}; categories = data.get("categories", {}) if isinstance(data.get("categories"), dict) else {}
        return {"league": "mlb", "league_name": "MLB", "data_type": "player_leaders", "limit": data.get("limit"), "categories": categories, "home_runs": categories.get("home_runs", {}).get("leaders", []), "rbi": categories.get("rbi", {}).get("leaders", []), "hits": categories.get("hits", {}).get("leaders", []), "stolen_bases": categories.get("stolen_bases", {}).get("leaders", []), "wins": categories.get("wins", {}).get("leaders", []), "era": categories.get("era", {}).get("leaders", []), "strikeouts": categories.get("strikeouts", {}).get("leaders", []), "saves": categories.get("saves", {}).get("leaders", []), "stale": bool(meta.get("stale", False)), "source": meta.get("source"), "last_successful_update": meta.get("last_successful_update"), "last_attempted_update": meta.get("last_attempted_update"), "last_error": meta.get("last_error")}
