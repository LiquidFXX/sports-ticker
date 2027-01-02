"""NCAA men's and women's basketball feature and compatibility checks."""
from __future__ import annotations

import ast
import importlib.util
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).parents[1] / "custom_components" / "sports_ticker"


def load_module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / f"{name}.py")
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


constants = load_module("const")
profiles = load_module("league_data")
favorites = load_module("favorite_team_codes")

SPORTS = {
    "ncaam": "mens-college-basketball",
    "ncaaw": "womens-college-basketball",
}


class CollegeBasketballTests(unittest.TestCase):
    def test_full_division_one_scoreboards_are_separate_from_nba_wnba(self):
        for league, slug in SPORTS.items():
            scoreboard = constants.LEAGUES[league]
            self.assertIn(f"/basketball/{slug}/scoreboard", scoreboard)
            self.assertIn("groups=50", scoreboard)
            self.assertIn("limit=500", scoreboard)
            self.assertIn(league, constants.LEAGUE_LABELS)
            self.assertNotEqual(scoreboard, constants.LEAGUES["nba"])
            self.assertNotEqual(scoreboard, constants.LEAGUES["wnba"])

    def test_team_catalog_and_individual_schedule_paths(self):
        for league, slug in SPORTS.items():
            self.assertEqual(profiles.TEAM_LEAGUES[league]["espn_slug"], slug)
            self.assertIn(league, profiles.TEAM_LEAGUES)
            self.assertIn(
                f"/basketball/{slug}/teams?groups=50&limit=1000",
                profiles.site_resource_url(league, "teams?groups=50&limit=1000"),
            )
            self.assertIn(
                f"/basketball/{slug}/teams/2579/schedule",
                profiles.site_resource_url(league, "teams/2579/schedule"),
            )
            self.assertIn(
                f"/basketball/{slug}/rankings",
                profiles.site_resource_url(league, "rankings"),
            )

    def test_basketball_favorite_codes_are_league_scoped(self):
        for league in SPORTS:
            self.assertTrue(constants.TEAM_OPTIONS[league])
            self.assertIn("SC", {row["value"] for row in constants.TEAM_OPTIONS[league]})
            self.assertEqual(favorites.canonical_favorite_team(league, "sc"), "SC")

    def test_basketball_rankings_setup_keeps_cfb_entities_unchanged(self):
        source = (ROOT / "college_basketball_rankings.py").read_text()
        self.assertIn('COLLEGE_BASKETBALL_RANKINGS_LEAGUES = ("ncaam", "ncaaw")', source)
        self.assertIn('f"espn_{league}_rankings"', source)
        self.assertIn('f"{DOMAIN}.{league}_rankings.{entry.entry_id}"', source)
        self.assertIn("deferred_first_refresh = True", source)
        # No changes to original CFB unique_id or its cache filename.
        football = (ROOT / "cfb_rankings.py").read_text()
        self.assertIn('f"{DOMAIN}.cfb_rankings.{entry.entry_id}"', football)
        self.assertIn('self._attr_unique_id = "espn_cfb_rankings"', football)

    def test_game_card_has_both_new_sports_and_nfl_preset(self):
        card = (ROOT / "frontend" / "sports-ticker-card-v2.js").read_text()
        for league in SPORTS:
            self.assertIn(f'{league}: {{ label:', card)
        self.assertIn('family: "nfl_leaders"', card)
        self.assertIn('family: "cfb_rankings"', card)
        self.assertIn('label: "NCAA Basketball — Rankings"', card)


if __name__ == "__main__":
    unittest.main()
