"""Regression tests for ordered multi-favorite settings and event flags.

No Home Assistant imports are needed: execute the actual pure functions from
favorites.py and config_flow.py in lightweight namespaces.
"""
from __future__ import annotations

import ast
import importlib.util
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).parents[1] / "custom_components" / "sports_ticker"


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


identity = load("favorite_team_codes")
constants = load("const")


def functions_from(path, names, namespace):
    tree = ast.parse((ROOT / path).read_text())
    funcs = [n for n in tree.body
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
             and n.name in names]
    assert len(funcs) == len(names)
    module = ast.Module(
        body=[ast.ImportFrom(module="__future__", names=[
            ast.alias(name="annotations")], level=0), *funcs],
        type_ignores=[],
    )
    ast.fix_missing_locations(module)
    exec(compile(module, f"<{path}>", "exec"), namespace)
    return namespace


favorite = functions_from("favorites.py", {
    "normalize_favorites", "favorite_codes", "favorite_names",
    "mark_favorite_events", "mark_favorite_standings",
}, {
    "canonical_favorite_team": identity.canonical_favorite_team,
    "CONF_FAVORITE_TEAMS": constants.CONF_FAVORITE_TEAMS,
    "CONF_FAVORITE_TEAM_NAMES": constants.CONF_FAVORITE_TEAM_NAMES,
    "TEAM_OPTIONS": constants.TEAM_OPTIONS,
    "deepcopy": deepcopy,
})


class FakeVol:
    @staticmethod
    def Optional(key, default=None):
        return (key, tuple(default) if isinstance(default, list) else default)

    @staticmethod
    def Schema(schema):
        return schema


picker = functions_from("config_flow.py", {
    "_team_options", "_favorites_schema",
    "_submitted_favorites", "_submitted_favorite_names",
}, {
    "vol": FakeVol,
    "selector": SimpleNamespace(
        SelectSelectorConfig=lambda **kwargs: kwargs,
        SelectSelector=lambda config: config,
        SelectSelectorMode=SimpleNamespace(DROPDOWN="dropdown"),
    ),
    "TEAM_OPTIONS": constants.TEAM_OPTIONS,
    "normalize_favorites": favorite["normalize_favorites"],
    "favorite_names": favorite["favorite_names"],
    "CONF_FAVORITE_TEAMS": constants.CONF_FAVORITE_TEAMS,
    "CONF_FAVORITE_TEAM_NAMES": constants.CONF_FAVORITE_TEAM_NAMES,
    "_favorite_field": lambda league: f"favorite_team_{league}",
    "_custom_favorite_field": lambda league: f"custom_favorite_team_{league}",
    "_custom_favorite_name_field": lambda league: f"custom_favorite_team_name_{league}",
})


class MultipleFavoritesTests(unittest.TestCase):
    def test_legacy_scalar_remains_first_favorite(self):
        settings = {"favorite_teams": {"nhl": "BOS", "epl": "MUN"}}
        self.assertEqual(favorite["favorite_codes"](settings, "nhl"), ["BOS"])
        self.assertEqual(favorite["favorite_codes"](settings, "epl"), ["MAN"])
        self.assertEqual(favorite["favorite_codes"](settings, "nfl"), [])

    def test_ordered_lists_are_canonical_and_deduplicated_by_league(self):
        settings = {
            "favorite_teams": {
                "nhl": ["bos", "DET", "BOS", "", None],
                "epl": ["MUN", "MAN", "MCI", "MNC"],
                "nfl": "NE",
                "mls": ["NE", "MIA"],
            }
        }
        self.assertEqual(favorite["favorite_codes"](settings, "nhl"), ["BOS", "DET"])
        self.assertEqual(favorite["favorite_codes"](settings, "epl"), ["MAN", "MNC"])
        self.assertEqual(favorite["favorite_codes"](settings, "nfl"), ["NE"])
        self.assertEqual(favorite["favorite_codes"](settings, "mls"), ["NE", "MIA"])

    def test_multi_select_preserves_legacy_default_and_multi_order(self):
        schema = picker["_favorites_schema"](
            ["nhl", "epl"],
            {"nhl": "BOS", "epl": ["MUN", "MCI"]},
        )
        rows = {key: (default, value) for (key, default), value in schema.items()}
        self.assertEqual(rows["favorite_team_nhl"][0], ("BOS",))
        self.assertEqual(rows["favorite_team_epl"][0], ("MAN", "MNC"))
        self.assertTrue(rows["favorite_team_nhl"][1]["multiple"])
        self.assertNotIn("", [
            item["value"] for item in rows["favorite_team_epl"][1]["options"]
        ])

    def test_submitting_multi_select_saves_lists_and_custom_college_favorites(self):
        submitted = picker["_submitted_favorites"](
            ["nhl", "cfb", "epl", "mls"], {
                "favorite_team_nhl": ["BOS", "DET", "BOS"],
                "favorite_team_cfb": ["ALA", "CLEM"],
                "custom_favorite_team_cfb": "SC, UGA, SC",
                "favorite_team_epl": ["MUN", "MCI"],
                "favorite_team_mls": ["NE", "MIA"],
            },
        )
        self.assertEqual(submitted["nhl"], ["BOS", "DET"])
        self.assertEqual(submitted["cfb"], ["ALA", "CLEM", "SC", "UGA"])
        self.assertEqual(submitted["epl"], ["MAN", "MNC"])
        self.assertEqual(submitted["mls"], ["NE", "MIA"])

    def test_favorite_name_mapping_handles_old_and_new_storage(self):
        old = {"favorite_teams": {"cfb": "SC"}, "favorite_team_names": {"cfb": "South Carolina"}}
        self.assertEqual(
            favorite["favorite_names"](old, "cfb")["SC"], "South Carolina"
        )
        new = {"favorite_teams": {"mls": ["NE", "MIA"]},
               "favorite_team_names": {"mls": {"NE": "Revolution", "MIA": "Inter Miami CF"}}}
        self.assertEqual(favorite["favorite_names"](new, "mls")["NE"], "Revolution")

    def test_game_flags_for_every_favorite_without_mutating_espn_snapshot(self):
        raw = [
            {"id": "one", "competitions": [{"competitors": [
                {"team": {"abbreviation": "BOS"}},
                {"team": {"abbreviation": "DET"}},
            ]}]},
            {"id": "two", "competitions": [{"competitors": [
                {"team": {"abbreviation": "TOR"}},
                {"team": {"abbreviation": "NYR"}},
            ]}]},
        ]
        before = deepcopy(raw)
        events = favorite["mark_favorite_events"](raw, ["BOS", "DET"])
        self.assertEqual(raw, before)
        self.assertTrue(events[0]["favorite"])
        self.assertTrue(events[0]["competitions"][0]["competitors"][0]["favorite"])
        self.assertTrue(events[0]["competitions"][0]["competitors"][1]["team"]["favorite"])
        self.assertFalse(events[1]["favorite"])

    def test_favorite_flags_in_every_standings_view_update_when_order_changes(self):
        rows = [{"abbreviation": "BOS", "favorite": False},
                {"abbreviation": "DET", "favorite": False},
                {"abbreviation": "NYR", "favorite": True}]
        data = {
            "teams": deepcopy(rows), "table": deepcopy(rows),
            "conferences": {"EAST": deepcopy(rows)},
            "divisions": {"ATLANTIC": deepcopy(rows)},
        }
        apply = favorite["mark_favorite_standings"]
        apply(data, ["BOS", "DET"])
        self.assertEqual(data["favorite_team"], "BOS")
        self.assertEqual(data["favorite_teams"], ["BOS", "DET"])
        for view in (data["teams"], data["table"], *data["conferences"].values(),
                     *data["divisions"].values()):
            self.assertEqual([r["favorite"] for r in view], [True, True, False])
        apply(data, [])
        self.assertEqual(data["favorite_team"], None)
        self.assertFalse(any(r["favorite"] for r in data["teams"]))


if __name__ == "__main__":
    unittest.main()
