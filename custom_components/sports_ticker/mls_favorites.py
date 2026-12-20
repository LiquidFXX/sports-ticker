"""Build league-scoped MLS favorite choices from ESPN's current team catalog.

The static favorites are retained when ESPN is offline and as compatibility
choices for older configurations. NFL selections are never consulted.
"""

from __future__ import annotations

from typing import Any


def espn_mls_teams(payload: dict[str, Any] | None) -> list[dict[str, str]]:
    """Read ESPN Site API v2 team choices, rejecting ambiguous abbreviations."""
    if not isinstance(payload, dict):
        return []
    by_code: dict[str, dict[str, str]] = {}
    ambiguous: set[str] = set()
    for sport in payload.get("sports", []):
        if not isinstance(sport, dict):
            continue
        for league in sport.get("leagues", []):
            if not isinstance(league, dict):
                continue
            for wrapper in league.get("teams", []):
                if not isinstance(wrapper, dict):
                    continue
                team = wrapper.get("team", wrapper)
                if not isinstance(team, dict) or not team.get("id"):
                    continue
                code = str(team.get("abbreviation") or "").strip().upper()
                name = str(team.get("displayName") or "").strip()
                if not code or not name:
                    continue
                team_id = str(team["id"])
                existing = by_code.get(code)
                if existing and existing["team_id"] != team_id:
                    ambiguous.add(code)
                elif code not in ambiguous:
                    by_code[code] = {
                        "value": code, "label": name, "team_id": team_id
                    }
    return sorted(
        ({"value": row["value"], "label": row["label"]}
         for code, row in by_code.items() if code not in ambiguous),
        key=lambda row: row["label"].casefold(),
    )


def merge_mls_options(
    fallback: list[dict[str, str]], current: list[dict[str, str]]
) -> list[dict[str, str]]:
    """Prefer ESPN's up-to-date roster but preserve prior saved codes."""
    options = {
        str(team["value"]).strip().upper(): {
            "value": str(team["value"]).strip().upper(),
            "label": str(team["label"]),
        }
        for team in fallback if team.get("value") and team.get("label")
    }
    for team in current:
        code = str(team.get("value") or "").strip().upper()
        name = str(team.get("label") or "").strip()
        if code and name:
            options[code] = {"value": code, "label": name}
    return sorted(options.values(), key=lambda row: row["label"].casefold())
