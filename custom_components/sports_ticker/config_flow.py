from __future__ import annotations

import asyncio
import logging
from typing import Any

import aiohttp
import async_timeout

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers import selector

from .cfb_favorites import CFB_TEAM_RESOURCES, combined_cfb_catalog
from .favorite_team_codes import canonical_favorite_team
from .favorites import favorite_names, normalize_favorites
from .league_data import TEAM_LEAGUES, site_resource_url
from .mls_favorites import espn_mls_teams as espn_league_team_options, merge_mls_options as merge_team_options
from .const import (
    CONF_FAVORITE_TEAM_NAMES,
    CONF_FAVORITE_TEAMS,
    CONF_LEAGUES,
    CONF_POLL_INTERVAL,
    CONF_SPOILER_DELAY,
    DEFAULT_SPOILER_DELAY,
    SPOILER_DELAY_OPTIONS,
    CONF_TICKER_SPEED,
    CONF_TICKER_THEME,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_TICKER_SPEED,
    DEFAULT_TICKER_THEME,
    DOMAIN,
    LEAGUE_LABELS,
    LEAGUES,
    TEAM_OPTIONS,
    TICKER_THEME_DARK,
    TICKER_THEME_LIGHT,
)

_LOGGER = logging.getLogger(__name__)

DEFAULT_LEAGUES = ["mlb", "nfl"]
TICKER_SPEED_MIN = 4
TICKER_SPEED_MAX = 60


def _league_options() -> list[selector.SelectOptionDict]:
    """Return league options for setup UI."""
    return [
        {
            "value": league,
            "label": LEAGUE_LABELS.get(league, league.upper()),
        }
        for league in LEAGUES
    ]


async def _async_league_team_choices(
    hass: Any, league: str
) -> list[dict[str, str]]:
    """Fetch current ESPN team choices, including both FBS and FCS.

    Any transient failure retains the contributed/static fallback list. A
    successful response from one CFB subdivision still adds its live teams.
    """
    fallback = TEAM_OPTIONS.get(league, [])
    if league not in TEAM_LEAGUES:
        return list(fallback)

    resources = (
        CFB_TEAM_RESOURCES if league == "cfb"
        else ("teams?groups=50&limit=1000",) if league in ("ncaam", "ncaaw")
        else ("teams?limit=1000",)
    )
    session = async_get_clientsession(hass)

    async def fetch(resource: str) -> dict[str, Any] | None:
        url = site_resource_url(league, resource)
        try:
            async with async_timeout.timeout(5):
                async with session.get(url) as response:
                    if response.status != 200:
                        _LOGGER.debug(
                            "ESPN %s team catalog returned HTTP %s: %s",
                            league, response.status, resource,
                        )
                        return None
                    payload = await response.json()
            return payload if isinstance(payload, dict) else None
        except (aiohttp.ClientError, TimeoutError, ValueError, TypeError) as err:
            _LOGGER.debug(
                "%s favorite-team catalog unavailable for %s: %s",
                league, resource, err,
            )
            return None

    responses = await asyncio.gather(*(fetch(resource) for resource in resources))
    if league == "cfb":
        catalog = combined_cfb_catalog(responses)
    else:
        catalog = next((p for p in responses if isinstance(p, dict)), None)
    return merge_team_options(
        fallback, espn_league_team_options(catalog)
    )


async def _async_picker_options(
    hass: Any, selected_leagues: list[str]
) -> dict[str, list[dict[str, str]]]:
    """Fetch catalog choices concurrently without blocking on one slow league."""
    limit = asyncio.Semaphore(4)

    async def load(league: str) -> tuple[str, list[dict[str, str]]]:
        async with limit:
            return league, await _async_league_team_choices(hass, league)

    return dict(await asyncio.gather(
        *(load(league) for league in selected_leagues if league in TEAM_LEAGUES)
    ))


def _team_options(
    league: str, choices: list[dict[str, str]] | None = None, *, multiple: bool = False
) -> list[selector.SelectOptionDict]:
    """Return favorite team options for a league."""
    options: list[selector.SelectOptionDict] = [] if multiple else [
        {
            "value": "",
            "label": "No favorite team",
        }
    ]

    for team in (choices if choices is not None else TEAM_OPTIONS.get(league, [])):
        options.append(
            {
                "value": team["value"],
                "label": team["label"],
            }
        )

    return options


def _favorite_field(league: str) -> str:
    """Return the dynamic favorite-team field name."""
    return f"favorite_team_{league}"


def _custom_favorite_field(league: str) -> str:
    """Return the optional custom favorite-team field name."""
    return f"custom_favorite_team_{league}"


def _custom_favorite_name_field(league: str) -> str:
    """Return the optional custom favorite-team display-name field name."""
    return f"custom_favorite_team_name_{league}"


def _normalize_leagues(value: Any) -> list[str]:
    """Normalize and validate configured leagues."""
    if isinstance(value, str):
        value = [value]

    return [
        str(league).strip().lower()
        for league in (value or [])
        if str(league).strip().lower() in LEAGUES
    ]


def _settings_schema(current: dict[str, Any]) -> vol.Schema:
    """Build the shared setup/options settings schema."""
    current_leagues = _normalize_leagues(
        current.get(CONF_LEAGUES, DEFAULT_LEAGUES)
    )

    return vol.Schema(
        {
            vol.Required(
                CONF_LEAGUES,
                default=current_leagues or DEFAULT_LEAGUES,
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=_league_options(),
                    multiple=True,
                    mode=selector.SelectSelectorMode.LIST,
                )
            ),
            vol.Optional(
                CONF_POLL_INTERVAL,
                default=current.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=15,
                    max=600,
                    step=15,
                    mode=selector.NumberSelectorMode.BOX,
                    unit_of_measurement="seconds",
                )
            ),
            vol.Optional(
                CONF_SPOILER_DELAY,
                default=str(current.get(CONF_SPOILER_DELAY, DEFAULT_SPOILER_DELAY)),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[
                        {"value": str(seconds), "label": (
                            "Off (live)" if seconds == 0
                            else f"{seconds} seconds"
                        )}
                        for seconds in SPOILER_DELAY_OPTIONS
                    ],
                    multiple=False,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Optional(
                CONF_TICKER_SPEED,
                default=current.get(CONF_TICKER_SPEED, DEFAULT_TICKER_SPEED),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=TICKER_SPEED_MIN,
                    max=TICKER_SPEED_MAX,
                    step=1,
                    mode=selector.NumberSelectorMode.SLIDER,
                    unit_of_measurement="seconds",
                )
            ),
            vol.Optional(
                CONF_TICKER_THEME,
                default=current.get(CONF_TICKER_THEME, DEFAULT_TICKER_THEME),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[
                        {
                            "value": TICKER_THEME_LIGHT,
                            "label": "Light",
                        },
                        {
                            "value": TICKER_THEME_DARK,
                            "label": "Dark",
                        },
                    ],
                    multiple=False,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
        }
    )


def _spoiler_delay_value(user_input: dict[str, Any], current: dict[str, Any]) -> int:
    """Accept only supported hold times; keep older saved entries compatible."""
    raw = user_input.get(
        CONF_SPOILER_DELAY,
        current.get(CONF_SPOILER_DELAY, DEFAULT_SPOILER_DELAY),
    )
    try:
        delay = int(raw)
    except (ValueError, TypeError):
        return DEFAULT_SPOILER_DELAY
    return delay if delay in SPOILER_DELAY_OPTIONS else DEFAULT_SPOILER_DELAY


def _basic_settings(
    user_input: dict[str, Any],
    current: dict[str, Any],
) -> dict[str, Any]:
    """Return normalized common settings from a submitted form."""
    return {
        CONF_LEAGUES: _normalize_leagues(
            user_input.get(
                CONF_LEAGUES,
                current.get(CONF_LEAGUES, DEFAULT_LEAGUES),
            )
        ),
        CONF_POLL_INTERVAL: int(
            user_input.get(
                CONF_POLL_INTERVAL,
                current.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL),
            )
        ),
        CONF_SPOILER_DELAY: _spoiler_delay_value(user_input, current),
        CONF_TICKER_SPEED: int(
            user_input.get(
                CONF_TICKER_SPEED,
                current.get(CONF_TICKER_SPEED, DEFAULT_TICKER_SPEED),
            )
        ),
        CONF_TICKER_THEME: str(
            user_input.get(
                CONF_TICKER_THEME,
                current.get(CONF_TICKER_THEME, DEFAULT_TICKER_THEME),
            )
        ),
    }


def _favorites_schema(
    selected_leagues: list[str],
    current_favorites: dict[str, Any] | None = None,
    current_favorite_names: dict[str, Any] | None = None,
    available_options: dict[str, list[dict[str, str]]] | None = None,
) -> vol.Schema:
    """Build ordered multi-select pickers; keep old saved scalar defaults."""
    favorites = current_favorites if isinstance(current_favorites, dict) else {}
    names = current_favorite_names if isinstance(current_favorite_names, dict) else {}
    schema_dict: dict[Any, Any] = {}

    for league in selected_leagues:
        choices = list((available_options or {}).get(league, TEAM_OPTIONS.get(league, [])))
        # PGA and NASCAR are event-based; they have no favorite-team catalog.
        # Avoid rendering an invalid empty multi-select for either league.
        if not choices:
            continue
        selected = normalize_favorites(league, favorites.get(league))
        saved_names = favorite_names({
            CONF_FAVORITE_TEAMS: favorites,
            CONF_FAVORITE_TEAM_NAMES: names,
        }, league)
        known = {
            str(team.get("value") or "").upper()
            for team in choices if team.get("value")
        }
        # Keep existing saved teams even if a live catalog is unavailable.
        # Custom CFB entries remain editable in the separate text field.
        for code in selected:
            if code not in known and league != "cfb":
                choices.append({"value": code, "label": saved_names.get(code, code)})
                known.add(code)
        default = [code for code in selected if code in known]
        schema_dict[
            vol.Optional(_favorite_field(league), default=default)
        ] = selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=_team_options(league, choices, multiple=True),
                multiple=True,
                mode=selector.SelectSelectorMode.DROPDOWN,
                translation_key=f"favorite_team_{league}",
            )
        )

        if league == "cfb":
            custom = [code for code in selected if code not in known]
            schema_dict[
                vol.Optional(_custom_favorite_field(league), default=", ".join(custom))
            ] = str
            schema_dict[
                vol.Optional(
                    _custom_favorite_name_field(league),
                    default=saved_names.get(custom[0], "") if custom else "",
                )
            ] = str

    return vol.Schema(schema_dict)


def _submitted_favorites(
    selected_leagues: list[str],
    user_input: dict[str, Any],
) -> dict[str, list[str]]:
    """Store distinct selected teams in priority order, by league."""
    favorites: dict[str, list[str]] = {}
    for league in selected_leagues:
        selected = normalize_favorites(league, user_input.get(_favorite_field(league), []))
        if league == "cfb":
            # One or more custom CFB abbreviations can be entered as CSV.
            raw = str(user_input.get(_custom_favorite_field(league), "") or "")
            selected = normalize_favorites(
                league, [*selected, *(code.strip() for code in raw.split(","))]
            )
        if selected:
            favorites[league] = selected
    return favorites


def _submitted_favorite_names(
    selected_leagues: list[str],
    user_input: dict[str, Any],
    favorite_teams: dict[str, list[str]],
    available_options: dict[str, list[dict[str, str]]] | None = None,
    previous_names: dict[str, Any] | None = None,
) -> dict[str, dict[str, str]]:
    """Save per-code labels for all selected teams, including offline ones."""
    names: dict[str, dict[str, str]] = {}
    for league in selected_leagues:
        codes = favorite_teams.get(league, [])
        if not codes:
            continue
        available = (available_options or {}).get(league, TEAM_OPTIONS.get(league, []))
        name_map = {
            str(team.get("value") or "").upper(): str(team.get("label") or "").strip()
            for team in available if team.get("value") and team.get("label")
        }
        # The live catalog can be unavailable at save time. Do not discard
        # display names for previously selected ESPN-discovered clubs.
        previously_saved = (previous_names or {}).get(league)
        if isinstance(previously_saved, dict):
            for code, label in previously_saved.items():
                if isinstance(label, str) and label.strip():
                    name_map.setdefault(str(code).upper(), label.strip())
        elif isinstance(previously_saved, str) and previously_saved.strip() and codes:
            name_map.setdefault(codes[0], previously_saved.strip())
        if league == "cfb":
            raw = str(user_input.get(_custom_favorite_field(league), "") or "")
            custom = normalize_favorites(league, [
                code.strip() for code in raw.split(",")
            ])
            display_name = str(
                user_input.get(_custom_favorite_name_field(league), "") or ""
            ).strip()
            if custom and display_name:
                name_map[custom[0]] = display_name
        stored = {code: name_map[code] for code in codes if code in name_map}
        if stored:
            names[league] = stored
    return names


class SportsTickerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle Sports Ticker config flow."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._selected_leagues: list[str] = []
        self._basic_config: dict[str, Any] = {}
        self._picker_options: dict[str, list[dict[str, str]]] = {}

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Step 1: choose sports, leagues, and display settings."""
        errors: dict[str, str] = {}
        current: dict[str, Any] = {}

        if user_input is not None:
            self._basic_config = _basic_settings(user_input, current)
            self._selected_leagues = self._basic_config[CONF_LEAGUES]

            if not self._selected_leagues:
                errors["base"] = "no_leagues_selected"
            else:
                return await self.async_step_favorites()

        return self.async_show_form(
            step_id="user",
            data_schema=_settings_schema(current),
            errors=errors,
            description_placeholders={
                "step_title": "Choose Sports & Leagues",
            },
        )

    async def async_step_favorites(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Step 2: choose favorite teams."""
        if user_input is None:
            self._picker_options = await _async_picker_options(
                self.hass, self._selected_leagues
            )
        if user_input is not None:
            favorite_teams = _submitted_favorites(
                self._selected_leagues,
                user_input,
            )
            data = {
                **self._basic_config,
                CONF_FAVORITE_TEAMS: favorite_teams,
                CONF_FAVORITE_TEAM_NAMES: _submitted_favorite_names(
                    self._selected_leagues,
                    user_input,
                    favorite_teams,
                    self._picker_options,
                ),
            }

            return self.async_create_entry(
                title="Sports Ticker",
                data=data,
            )

        return self.async_show_form(
            step_id="favorites",
            data_schema=_favorites_schema(
                self._selected_leagues, available_options=self._picker_options
            ),
            description_placeholders={
                "step_title": "Favorite Teams",
            },
        )

    @staticmethod
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> "SportsTickerOptionsFlow":
        """Create the options flow."""
        return SportsTickerOptionsFlow(config_entry)


class SportsTickerOptionsFlow(config_entries.OptionsFlow):
    """Options flow handler."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        """Initialize options flow."""
        self._config_entry = config_entry
        self._selected_leagues: list[str] = []
        self._basic_config: dict[str, Any] = {}
        self._picker_options: dict[str, list[dict[str, str]]] = {}

    async def async_step_init(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Options step 1: choose leagues and display settings."""
        errors: dict[str, str] = {}
        current = {
            **self._config_entry.data,
            **self._config_entry.options,
        }

        if user_input is not None:
            self._basic_config = _basic_settings(user_input, current)
            self._selected_leagues = self._basic_config[CONF_LEAGUES]

            if not self._selected_leagues:
                errors["base"] = "no_leagues_selected"
            else:
                return await self.async_step_favorites()

        return self.async_show_form(
            step_id="init",
            data_schema=_settings_schema(current),
            errors=errors,
            description_placeholders={
                "step_title": "Choose Sports & Leagues",
            },
        )

    async def async_step_favorites(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Options step 2: choose favorite teams."""
        if user_input is None:
            self._picker_options = await _async_picker_options(
                self.hass, self._selected_leagues
            )
        current = {
            **self._config_entry.data,
            **self._config_entry.options,
        }
        current_favorites = current.get(CONF_FAVORITE_TEAMS, {})
        current_favorite_names = current.get(CONF_FAVORITE_TEAM_NAMES, {})

        if not isinstance(current_favorites, dict):
            current_favorites = {}
        if not isinstance(current_favorite_names, dict):
            current_favorite_names = {}

        if user_input is not None:
            favorite_teams = _submitted_favorites(
                self._selected_leagues,
                user_input,
            )
            return self.async_create_entry(
                title="",
                data={
                    **self._basic_config,
                    CONF_FAVORITE_TEAMS: favorite_teams,
                    CONF_FAVORITE_TEAM_NAMES: _submitted_favorite_names(
                        self._selected_leagues,
                        user_input,
                        favorite_teams,
                        self._picker_options,
                        current_favorite_names,
                    ),
                },
            )

        return self.async_show_form(
            step_id="favorites",
            data_schema=_favorites_schema(
                self._selected_leagues,
                current_favorites,
                current_favorite_names,
                self._picker_options,
            ),
            description_placeholders={
                "step_title": "Favorite Teams",
            },
        )
