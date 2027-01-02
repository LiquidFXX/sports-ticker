from __future__ import annotations

import asyncio
import logging
from pathlib import Path

import homeassistant.helpers.config_validation as cv
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.components.lovelace.resources import ResourceStorageCollection
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, PLATFORMS
from .league_data import GENERIC_STANDINGS_LEAGUES, POSTSEASON_LEAGUES, TEAM_LEAGUES
from .next_game import FavoriteTeamScheduleCoordinator
from .favorites import favorite_codes
from .nfl_standings import NFLStandingsCoordinator
from .nfl_fantasy import NFLFantasyCoordinator
from .nfl_player_leaders import NFLPlayerLeadersCoordinator
from .mlb_standings import MLBStandingsCoordinator
from .standings import LeagueStandingsCoordinator
from .cfb_rankings import CFBRankingsCoordinator
from .college_basketball_rankings import CollegeBasketballRankingsCoordinator
from .postseason import PostseasonCoordinator
from .coordinator import SportsTickerCoordinator

LOGGER = logging.getLogger(__name__)

FRONTEND_DIR = Path(__file__).parent / "frontend"
FRONTEND_URL = "/sports-ticker/frontend"
CARD_FILENAME = "sports-ticker-card-v2.js"
EDITOR_FILENAME = "sports-ticker-card-editor-v4.js"
HIGHLIGHTS_FILENAME = "sports-ticker-highlights-card.js"
# Change this whenever bundled frontend JavaScript changes so browsers and
# companion-app WebViews cannot reuse a stale module or cached 404 response.
CARD_VERSION = "0.21.0-beta.1"
CARD_URL = f"{FRONTEND_URL}/{CARD_FILENAME}?v={CARD_VERSION}"
EDITOR_URL = f"{FRONTEND_URL}/{EDITOR_FILENAME}?v={CARD_VERSION}"
HIGHLIGHTS_URL = f"{FRONTEND_URL}/{HIGHLIGHTS_FILENAME}?v={CARD_VERSION}"

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the integration and bundled dashboard cards."""
    hass.data.setdefault(DOMAIN, {})
    await _async_register_frontend(hass)
    return True


async def _async_register_frontend(hass: HomeAssistant) -> None:
    """Serve and load the bundled Sports Ticker dashboard cards."""
    card_path = FRONTEND_DIR / CARD_FILENAME
    editor_path = FRONTEND_DIR / EDITOR_FILENAME
    highlights_path = FRONTEND_DIR / HIGHLIGHTS_FILENAME
    if not card_path.exists():
        LOGGER.warning("Bundled Sports Ticker card was not found at %s; dashboard card will not be available", card_path)
        return

    await hass.http.async_register_static_paths([StaticPathConfig(FRONTEND_URL, str(FRONTEND_DIR), False)])
    resource_urls = [CARD_URL]
    if editor_path.exists():
        resource_urls.append(EDITOR_URL)
    else:
        LOGGER.warning("Bundled Sports Ticker card editor was not found at %s; graphical configuration will not be available", editor_path)

    if highlights_path.exists():
        resource_urls.append(HIGHLIGHTS_URL)
    else:
        LOGGER.warning("Bundled Sports Ticker highlights card was not found at %s; highlights card will not be available", highlights_path)

    await _async_register_lovelace_resources(hass, resource_urls)


async def _async_register_lovelace_resources(hass: HomeAssistant, urls: list[str]) -> None:
    """Register bundled cards as Lovelace module resources when possible."""
    lovelace = hass.data.get(LOVELACE_DATA)
    resources = getattr(lovelace, "resources", None) if lovelace else None

    if isinstance(resources, ResourceStorageCollection):
        await resources.async_get_info()
        existing = list(resources.async_items())

        for url in urls:
            base_url = url.split("?", 1)[0]
            match = next(
                (item for item in existing if item.get("url", "").split("?", 1)[0] == base_url),
                None,
            )
            if match:
                if match.get("url") != url or match.get("res_type") != "module":
                    await resources.async_update_item(
                        match["id"], {"res_type": "module", "url": url}
                    )
                    LOGGER.debug("Updated Sports Ticker Lovelace resource: %s", url)
            else:
                created = await resources.async_create_item(
                    {"res_type": "module", "url": url}
                )
                existing.append(created)
                LOGGER.debug("Registered Sports Ticker Lovelace resource: %s", url)
        return

    # YAML/non-storage resource mode cannot be modified through the resource
    # collection. Keep automatic loading available through the frontend API.
    for url in urls:
        add_extra_js_url(hass, url)
        LOGGER.debug("Registered Sports Ticker frontend module fallback: %s", url)


async def _async_prepare_auxiliary_coordinators(
    hass: HomeAssistant, entry: ConfigEntry, scoreboard: SportsTickerCoordinator
) -> dict[str, object]:
    """Prepare optional sensors before forwarding any Home Assistant platforms.

    A temporary ESPN failure must not abort registration of every scoreboard.
    First refresh uses async_refresh rather than async_config_entry_first_refresh:
    the latter can raise ConfigEntryNotReady from the sensor platform, leaving
    the parent entry in a misleading loaded state.
    """
    coordinators: dict[str, object] = {}
    for league in scoreboard.leagues:
        if league in TEAM_LEAGUES:
            # Keep the existing first-favorite coordinator and add one
            # independent coordinator for each selected team. Entity IDs use
            # league + code to remain stable when selection order changes.
            primary = FavoriteTeamScheduleCoordinator(hass, entry, league)
            coordinators[f"next_game:{league}"] = primary
            opts = {**entry.data, **entry.options}
            for index, code in enumerate(favorite_codes(opts, league)):
                # The legacy and first team-specific sensors share a data
                # coordinator; this prevents fetching that schedule twice.
                coordinators[f"next_game:{league}:{code}"] = (
                    primary if index == 0
                    else FavoriteTeamScheduleCoordinator(hass, entry, league, team_code=code)
                )
        if league in GENERIC_STANDINGS_LEAGUES:
            coordinators[f"standings:{league}"] = LeagueStandingsCoordinator(
                hass, entry, league
            )
        if league in POSTSEASON_LEAGUES:
            coordinators[f"postseason:{league}"] = PostseasonCoordinator(
                hass, entry, league, scoreboard
            )
    if "nfl" in scoreboard.leagues:
        coordinators["nfl_standings"] = NFLStandingsCoordinator(
            hass, entry, scoreboard
        )
        coordinators["nfl_fantasy"] = NFLFantasyCoordinator(hass, entry)
        coordinators["nfl_player_leaders"] = NFLPlayerLeadersCoordinator(hass, entry)
    if "mlb" in scoreboard.leagues:
        coordinators["mlb_standings"] = MLBStandingsCoordinator(hass, entry)
    if "cfb" in scoreboard.leagues:
        coordinators["cfb_rankings"] = CFBRankingsCoordinator(hass, entry)
    for basketball_league in ("ncaam", "ncaaw"):
        if basketball_league in scoreboard.leagues:
            coordinators[f"{basketball_league}_rankings"] = (
                CollegeBasketballRankingsCoordinator(hass, entry, basketball_league)
            )

    # Never block the forwarded sensor platform on multiple sequential ESPN
    # requests. If a transient request fails, preserve cached data if present
    # and let the coordinator's normal update schedule retry it.
    async def prepare(name: str, coordinator: object) -> None:
        try:
            load_cache = getattr(coordinator, "async_load_cached_data", None)
            if load_cache is not None:
                await load_cache()
            if not getattr(coordinator, "deferred_first_refresh", False):
                await coordinator.async_refresh()
        except Exception:
            LOGGER.warning(
                "Initial %s refresh unavailable; sensor will retry normally",
                name,
                exc_info=True,
            )

    # Bound concurrency rather than launching one request per league at once.
    limiter = asyncio.Semaphore(4)

    async def limited_prepare(name: str, coordinator: object) -> None:
        async with limiter:
            await prepare(name, coordinator)

    unique_coordinators: dict[int, tuple[str, object]] = {}
    for name, coordinator in coordinators.items():
        unique_coordinators.setdefault(id(coordinator), (name, coordinator))
    await asyncio.gather(
        *(limited_prepare(name, coordinator) for name, coordinator in unique_coordinators.values())
    )
    return coordinators


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up coordinators before forwarding the sensor platform."""
    scoreboard = SportsTickerCoordinator(hass, entry)
    await scoreboard.async_load_cached_data()
    await scoreboard.async_config_entry_first_refresh()
    auxiliaries = await _async_prepare_auxiliary_coordinators(hass, entry, scoreboard)
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = {
        "scoreboard": scoreboard,
        "auxiliary": auxiliaries,
    }
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        # Pull large season leaderboards only after platforms have registered.
        # Config-entry background tasks are canceled on unload/reload.
        for key in ("nfl_player_leaders", "ncaam_rankings", "ncaaw_rankings"):
            if key in auxiliaries:
                entry.async_create_background_task(
                    hass, auxiliaries[key].async_refresh(),
                    f"sports_ticker_{key}_initial_refresh",
                )
    except Exception:
        hass.data[DOMAIN].pop(entry.entry_id, None)
        raise
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload Sports Ticker."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        runtime = hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
        if runtime:
            await runtime["scoreboard"].async_shutdown()
    return unload_ok


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Handle options update."""
    await hass.config_entries.async_reload(entry.entry_id)
