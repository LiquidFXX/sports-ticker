"""League-scoped multi-team favorites with legacy single-team compatibility.

The config setting `favorite_teams` used to contain one string per league.
New saves contain ordered lists per league. Both formats are accepted without
config-entry migrations or changing the first favorite's entity ID.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .favorite_team_codes import canonical_favorite_team
from .const import CONF_FAVORITE_TEAMS, CONF_FAVORITE_TEAM_NAMES, TEAM_OPTIONS


def normalize_favorites(league: str, raw: Any) -> list[str]:
    """Return ordered, distinct ESPN abbreviations from old or new config."""
    values = raw if isinstance(raw, (list, tuple)) else [raw]
    result: list[str] = []
    for value in values:
        if not isinstance(value, str):
            continue
        code = canonical_favorite_team(league, value)
        if code and code not in result:
            result.append(code)
    return result


def favorite_codes(settings: dict[str, Any], league: str) -> list[str]:
    """Read favorites for one league, not a global abbreviation namespace."""
    saved = settings.get(CONF_FAVORITE_TEAMS, {})
    if not isinstance(saved, dict):
        return []
    return normalize_favorites(league, saved.get(league))


def favorite_names(settings: dict[str, Any], league: str) -> dict[str, str]:
    """Look up names from a multi-name map or a legacy primary-team string."""
    codes = favorite_codes(settings, league)
    names = settings.get(CONF_FAVORITE_TEAM_NAMES, {})
    stored = names.get(league) if isinstance(names, dict) else None
    output: dict[str, str] = {}
    if isinstance(stored, dict):
        output.update({
            str(k).upper(): str(v).strip()
            for k, v in stored.items() if isinstance(v, str) and v.strip()
        })
    elif isinstance(stored, str) and stored.strip() and codes:
        output[codes[0]] = stored.strip()
    # Static labels are preferred only when no explicit name was saved.
    for item in TEAM_OPTIONS.get(league, []):
        code = canonical_favorite_team(league, item.get("value"))
        if code:
            output.setdefault(code, str(item.get("label") or code))
    return output


def mark_favorite_events(events: Any, favorite_teams: list[str]) -> list[Any]:
    """Return safe event copies with competitor and team favorite flags.

    Avoid mutating ESPN coordinator data or releasing live data through a
    delayed entity. The caller supplies the already delayed event snapshot.
    """
    if not isinstance(events, list):
        return []
    codes = set(favorite_teams)
    result = deepcopy(events)
    for event in result:
        if not isinstance(event, dict):
            continue
        event_favorite = False
        competitions = event.get("competitions")
        for competition in competitions if isinstance(competitions, list) else []:
            if not isinstance(competition, dict):
                continue
            competitors = competition.get("competitors")
            for competitor in competitors if isinstance(competitors, list) else []:
                if not isinstance(competitor, dict):
                    continue
                team = competitor.get("team")
                abbr = str(team.get("abbreviation") or "").strip().upper() if isinstance(team, dict) else ""
                is_favorite = abbr in codes
                competitor["favorite"] = is_favorite
                if isinstance(team, dict):
                    team["favorite"] = is_favorite
                event_favorite = event_favorite or is_favorite
        event["favorite"] = event_favorite
    return result


def mark_favorite_standings(data: dict[str, Any], favorite_teams: list[str]) -> None:
    """Update all views of a normalized standings tree in place."""
    codes = set(favorite_teams)
    data["favorite_teams"] = list(favorite_teams)
    data["favorite_team"] = favorite_teams[0] if favorite_teams else None
    for key in ("teams", "table"):
        rows = data.get(key)
        if isinstance(rows, list):
            for row in rows:
                if isinstance(row, dict):
                    row["favorite"] = str(row.get("abbreviation") or "").upper() in codes
    for key in ("groups", "conferences", "leagues", "divisions"):
        groups = data.get(key)
        if isinstance(groups, dict):
            for rows in groups.values():
                if isinstance(rows, list):
                    for row in rows:
                        if isinstance(row, dict):
                            row["favorite"] = str(row.get("abbreviation") or "").upper() in codes
