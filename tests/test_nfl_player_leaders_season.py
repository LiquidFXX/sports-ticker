"""Regression tests for NFL league-wide leader season selection and failures."""
from __future__ import annotations

import ast
import asyncio
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
import unittest
from urllib.parse import parse_qs, urlparse, urlencode
import logging

ROOT = Path(__file__).parents[1] / "custom_components" / "sports_ticker"
SOURCE = ast.parse((ROOT / "nfl_player_leaders.py").read_text())
FUNCTIONS = [node for node in SOURCE.body if isinstance(node, ast.FunctionDef)
             and node.name in ("nfl_season", "build_nfl_leaders_url")]
COORDINATOR = next(node for node in SOURCE.body if isinstance(node, ast.ClassDef)
                   and node.name == "NFLPlayerLeadersCoordinator")
UPDATE = next(node for node in COORDINATOR.body
              if isinstance(node, ast.AsyncFunctionDef)
              and node.name == "_async_update_data")
CLASS = ast.ClassDef(name="NFLPlayerLeadersCoordinator", bases=[], keywords=[],
                     body=[UPDATE], decorator_list=[])
PROGRAM = ast.Module(body=[ast.ImportFrom(module="__future__",
    names=[ast.alias(name="annotations")], level=0), *FUNCTIONS, CLASS],
    type_ignores=[])
ast.fix_missing_locations(PROGRAM)

SPECS = [
    {"key": key, "label": label, "abbreviation": "YDS",
     "category": category, "sort": sort}
    for key, label, category, sort in [
        ("passing_yards", "Passing Yards", "offense:passing", "passing.passingYards:desc"),
        ("rushing_yards", "Rushing Yards", "offense:rushing", "rushing.rushingYards:desc"),
        ("receiving_yards", "Receiving Yards", "offense:receiving", "receiving.receivingYards:desc"),
        ("sacks", "Sacks", "defense:defensive", "defensive.sacks:desc"),
        ("tackles", "Tackles", "defense:defensive", "defensive.totalTackles:desc"),
    ]
]
SCOPE = {
    "asyncio": asyncio,
    "urlencode": urlencode,
    "NFL_PLAYER_LEADERS_URL": "https://site.web.api.espn.com/apis/common/v3/sports/football/nfl/statistics/byathlete",
    "NFL_PLAYER_LEADERS_LIMIT": 10,
    "NFL_PLAYER_LEADER_CATEGORIES": SPECS,
    "_LOGGER": logging.getLogger(__name__),
    "dt_util": SimpleNamespace(utcnow=lambda: datetime(2027, 1, 2, tzinfo=timezone.utc)),
}
exec(compile(PROGRAM, "<nfl-leaders>", "exec"), SCOPE)


class NFLPlayerLeadersTests(unittest.TestCase):
    def test_january_uses_previous_nfl_season(self):
        season = SCOPE["nfl_season"]
        self.assertEqual(season(datetime(2027, 1, 2)), 2026)
        self.assertEqual(season(datetime(2027, 7, 1)), 2026)
        self.assertEqual(season(datetime(2027, 8, 1)), 2027)

    def test_url_uses_required_espn_group_category_format(self):
        build = SCOPE["build_nfl_leaders_url"]
        for spec in SPECS:
            url = urlparse(build(spec, 2026))
            params = parse_qs(url.query)
            self.assertIn(":", params["category"][0])
            self.assertEqual(params["sort"][0], spec["sort"])
            self.assertEqual(params["season"][0], "2026")
            self.assertEqual(params["seasontype"][0], "2")

    def _coordinator(self, *, cache=None, failures=None):
        obj = SCOPE["NFLPlayerLeadersCoordinator"]()
        obj._last_good = cache or {}
        obj.saved = []
        obj._store = SimpleNamespace(async_save=self._save(obj))
        obj.calls = []
        errors = failures or set()

        async def fetch(spec, season):
            obj.calls.append((spec["key"], season))
            if spec["key"] in errors:
                raise RuntimeError("ESPN temporarily unavailable")
            return [{"rank": 1, "name": "Example Athlete", "value": 123}]
        obj._fetch_category = fetch
        return obj

    @staticmethod
    def _save(obj):
        async def save(data):
            obj.saved.append(data)
        return save

    def test_all_leader_categories_return_season_labels_and_values(self):
        obj = self._coordinator()
        result = asyncio.run(obj._async_update_data())
        self.assertEqual(result["season"], 2026)
        self.assertEqual(len(result["successful_categories"]), len(SPECS))
        self.assertEqual(len(result["categories"]), len(SPECS))
        self.assertEqual(result["categories"]["passing_yards"]["leaders"][0]["value"], 123)
        self.assertEqual(len(obj.saved), 1)

    def test_one_endpoint_failure_does_not_erase_other_categories(self):
        old = {
            "season": 2026,
            "categories": {"sacks": {
                "label": "Sacks", "abbreviation": "SACK",
                "leaders": [{"name": "Prior Leader", "value": 15}],
            }},
            "_sports_ticker_meta": {"last_successful_update": "2026-12-01"},
        }
        obj = self._coordinator(cache=old, failures={"sacks"})
        result = asyncio.run(obj._async_update_data())
        self.assertTrue(result["categories"]["sacks"]["stale"])
        self.assertEqual(result["categories"]["sacks"]["leaders"][0]["name"], "Prior Leader")
        self.assertIn("sacks", result["category_errors"])
        self.assertIn("passing_yards", result["successful_categories"])

    def test_all_failures_do_not_persist_empty_data_over_cache(self):
        cache = {
            "season": 2026,
            "categories": {key["key"]: {
                "leaders": [{"name": "Existing", "value": 1}]
            } for key in SPECS},
            "_sports_ticker_meta": {"last_successful_update": "2026-12-01"},
        }
        obj = self._coordinator(cache=cache, failures={s["key"] for s in SPECS})
        result = asyncio.run(obj._async_update_data())
        self.assertEqual(result["successful_categories"], [])
        self.assertTrue(result["_sports_ticker_meta"]["stale"])
        self.assertEqual(result["_sports_ticker_meta"]["last_successful_update"], "2026-12-01")
        self.assertEqual(len(obj.saved), 0)

    def test_prior_season_values_not_mixed_with_new_season(self):
        obj = self._coordinator(cache={
            "season": 2025,
            "categories": {"sacks": {"leaders": [{"name": "Prior Season"}]}},
            "_sports_ticker_meta": {"last_successful_update": "2025-12-01"},
        }, failures={"sacks"})
        result = asyncio.run(obj._async_update_data())
        self.assertEqual(result["categories"]["sacks"]["leaders"], [])


if __name__ == "__main__":
    unittest.main()
