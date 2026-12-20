"""ESPN soccer team identifiers and backwards-compatible favorite codes.

The public ESPN soccer feeds do not always use the abbreviation shown in
the Sports Ticker favorite-team picker in older releases. Team IDs are the
stable schedule lookup keys for known mismatches.
"""

from __future__ import annotations

# These mappings are explicitly verified against ESPN team IDs for the same
# clubs in Premier League and UEFA Champions League feeds.
_ESPN_SOCCER_ALIASES: dict[str, dict[str, str]] = {
    "epl": {"MUN": "MAN", "MCI": "MNC"},
    "ucl": {"MUN": "MAN", "MCI": "MNC"},
}

_ESPN_SOCCER_IDS: dict[str, dict[str, str]] = {
    "mls": {"NE": "189"},
    "epl": {"MAN": "360", "MNC": "382"},
    "ucl": {"MAN": "360", "MNC": "382"},
}


def canonical_favorite_team(league: str, favorite: str | None) -> str | None:
    """Map old picker codes to ESPN abbreviations without rewriting config."""
    code = str(favorite or "").strip().upper()
    if not code:
        return None
    return _ESPN_SOCCER_ALIASES.get(str(league).lower(), {}).get(code, code)


def known_soccer_team_id(league: str, favorite: str | None) -> str | None:
    """Return an ESPN team ID only for verified, league-specific aliases."""
    canonical = canonical_favorite_team(league, favorite)
    if canonical is None:
        return None
    return _ESPN_SOCCER_IDS.get(str(league).lower(), {}).get(canonical)
