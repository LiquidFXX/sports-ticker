from __future__ import annotations

import logging
from typing import Any

import aiohttp
import async_timeout

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers import selector

from .favorite_team_codes import canonical_favorite_team
from .league_data import site_resource_url
from .mls_favorites import espn_mls_teams, merge_mls_options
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


async def _async_mls_team_choices(hass: Any) -> list[dict[str, str]]:
    """Load current MLS teams while keeping an offline-compatible picker."""
    fallback = TEAM_OPTIONS["mls"]
    url = site_resource_url("mls", "teams?limit=1000")
    try:
        async with async_timeout.timeout(8):
            async with async_get_clientsession(hass).get(url) as response:
                if response.status != 200:
                    return merge_mls_options(fallback, [])
                payload = await response.json()
        return merge_mls_options(fallback, espn_mls_teams(payload))
    except (aiohttp.ClientError, TimeoutError, ValueError, TypeError) as err:
        _LOGGER.debug("MLS favorite-team catalog unavailable: %s", err)
        return merge_mls_options(fallback, [])


def _team_options(
    league: str, choices: list[dict[str, str]] | None = None
) -> list[selector.SelectOptionDict]:
    """Return favorite team options for a league."""
    options: list[selector.SelectOptionDict] = [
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
    current_favorites: dict[str, str] | None = None,
    current_favorite_names: dict[str, str] | None = None,
    available_options: dict[str, list[dict[str, str]]] | None = None,
) -> vol.Schema:
    """Build the favorite-team schema for selected leagues."""
    favorites = current_favorites or {}
    favorite_names = current_favorite_names or {}
    schema_dict: dict[Any, Any] = {}

    for league in selected_leagues:
        choices = list((available_options or {}).get(league, TEAM_OPTIONS.get(league, [])))
        current_favorite = canonical_favorite_team(league, favorites.get(league)) or ""
        if (
            league == "mls"
            and current_favorite
            and all(str(team.get("value") or "").upper() != current_favorite for team in choices)
        ):
            # A previously selected live-ESPN team may be absent when offline.
            # Preserve it in the form instead of silently clearing the favorite.
            choices.append({
                "value": current_favorite,
                "label": str(favorite_names.get("mls") or current_favorite),
            })
        known_values = {
            str(team.get("value", "")).strip().upper()
            for team in choices
            if team.get("value")
        }
        dropdown_default = current_favorite if current_favorite in known_values else ""

        schema_dict[
            vol.Optional(
                _favorite_field(league),
                default=dropdown_default,
            )
        ] = selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=_team_options(league, choices),
                multiple=False,
                mode=selector.SelectSelectorMode.DROPDOWN,
                translation_key=f"favorite_team_{league}",
            )
        )

        if league == "cfb":
            is_custom = bool(current_favorite and current_favorite not in known_values)
            schema_dict[
                vol.Optional(
                    _custom_favorite_field(league),
                    default=current_favorite if is_custom else "",
                )
            ] = str
            schema_dict[
                vol.Optional(
                    _custom_favorite_name_field(league),
                    default=str(favorite_names.get(league, "") or "") if is_custom else "",
                )
            ] = str

    return vol.Schema(schema_dict)


def _submitted_favorites(
    selected_leagues: list[str],
    user_input: dict[str, Any],
) -> dict[str, str]:
    """Return selected non-empty favorite teams."""
    favorite_teams: dict[str, str] = {}

    for league in selected_leagues:
        value = user_input.get(_favorite_field(league), "")
        if league == "cfb" and not value:
            custom_value = str(
                user_input.get(_custom_favorite_field(league), "") or ""
            ).strip().upper()
            if custom_value:
                value = custom_value

        if value:
            favorite_teams[league] = canonical_favorite_team(league, str(value)) or ""

    return favorite_teams


def _submitted_favorite_names(
    selected_leagues: list[str],
    user_input: dict[str, Any],
    favorite_teams: dict[str, str],
    available_options: dict[str, list[dict[str, str]]] | None = None,
) -> dict[str, str]:
    """Return custom display names for custom favorite teams."""
    favorite_names: dict[str, str] = {}

    for league in selected_leagues:
        if league == "mls" and league in favorite_teams:
            # Dynamically discovered teams may not have a static display name.
            code = favorite_teams[league]
            for team in (available_options or {}).get("mls", TEAM_OPTIONS["mls"]):
                if team["value"] == code:
                    favorite_names["mls"] = team["label"]
                    break
            continue
        if league != "cfb" or league not in favorite_teams:
            continue

        custom_team = str(
            user_input.get(_custom_favorite_field(league), "") or ""
        ).strip().upper()
        custom_name = str(
            user_input.get(_custom_favorite_name_field(league), "") or ""
        ).strip()

        if custom_team and favorite_teams.get(league) == custom_team and custom_name:
            favorite_names[league] = custom_name

    return favorite_names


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
        if user_input is None and "mls" in self._selected_leagues:
            self._picker_options["mls"] = await _async_mls_team_choices(self.hass)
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
        if user_input is None and "mls" in self._selected_leagues:
            self._picker_options["mls"] = await _async_mls_team_choices(self.hass)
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
