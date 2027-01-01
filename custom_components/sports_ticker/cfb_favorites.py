"""ESPN Division I college-football team catalog helpers.

ESPN treats FBS (group 80) and FCS (group 81) as separate team catalogs.
Query both at setup, keeping the contributed 2026 fallback when unavailable.
"""

from __future__ import annotations

from typing import Any

CFB_TEAM_RESOURCES = (
    "teams?groups=80&limit=1000",  # Football Bowl Subdivision
    "teams?groups=81&limit=1000",  # Football Championship Subdivision
)


def combined_cfb_catalog(payloads: list[dict[str, Any] | None]) -> dict[str, Any]:
    """Combine valid ESPN team catalogs for both subdivisions.

    Preserve the ESPN Site API's documented nested teams shape. De-duplicate
    IDs returned in both groups, but leave distinct-ID abbreviation conflicts
    intact so downstream choice parsing can reject ambiguous codes.
    """
    teams: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for payload in payloads:
        if not isinstance(payload, dict):
            continue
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
                    if not isinstance(team, dict):
                        continue
                    team_id = str(team.get("id") or "").strip()
                    if not team_id or team_id in seen_ids:
                        continue
                    seen_ids.add(team_id)
                    teams.append({"team": team})
    return {"sports": [{"leagues": [{"teams": teams}]}]}
