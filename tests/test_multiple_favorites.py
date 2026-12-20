"""Regression tests for ordered multi-favorite settings and event flags.

No Home Assistant imports are needed: execute the actual pure functions from
favorites.py and config_flow.py in lightweight namespaces.
"""
from __future__ import annotations

import ast
import asyncio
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

    def test_primary_and_team_specific_coordinators_read_correct_codes(self):
        tree = ast.parse((ROOT / "next_game.py").read_text())
        klass = next(n for n in tree.body if isinstance(n, ast.ClassDef)
                     and n.name == "FavoriteTeamScheduleCoordinator")
        getter = next(n for n in klass.body if isinstance(n, ast.FunctionDef)
                      and n.name == "favorite_team")
        reduced = ast.ClassDef(name="FavoriteTeamScheduleCoordinator",
                               bases=[], keywords=[], body=[getter],
                               decorator_list=[])
        module = ast.Module(body=[ast.ImportFrom(module="__future__",
            names=[ast.alias(name="annotations")], level=0), reduced],
            type_ignores=[])
        ast.fix_missing_locations(module)
        scope = {
            "favorite_codes": favorite["favorite_codes"],
            "canonical_favorite_team": identity.canonical_favorite_team,
        }
        exec(compile(module, "<favorite-coordinator>", "exec"), scope)
        cls = scope["FavoriteTeamScheduleCoordinator"]
        primary = cls()
        primary.league = "nhl"
        primary.team_code = None
        primary.entry = SimpleNamespace(
            data={"favorite_teams": {"nhl": ["BOS", "DET"]}}, options={}
        )
        second = cls()
        second.league = "nhl"
        second.team_code = "DET"
        second.entry = primary.entry
        self.assertEqual(primary.favorite_team, "BOS")
        self.assertEqual(second.favorite_team, "DET")

    def test_each_favorite_next_game_sensor_has_stable_unique_id(self):
        tree = ast.parse((ROOT / "next_game.py").read_text())
        original = next(n for n in tree.body if isinstance(n, ast.ClassDef)
                        and n.name == "ESPNFavoriteTeamNextGame")
        init = next(n for n in original.body
                    if isinstance(n, ast.FunctionDef) and n.name == "__init__")
        klass = ast.ClassDef(
            name="ESPNFavoriteTeamNextGame",
            bases=[ast.Name(id="DummyBase", ctx=ast.Load())],
            keywords=[], body=[init], decorator_list=[],
        )
        module = ast.Module(body=[ast.ImportFrom(module="__future__",
            names=[ast.alias(name="annotations")], level=0), klass], type_ignores=[])
        ast.fix_missing_locations(module)

        class DummyBase:
            def __init__(self, coordinator):
                self.coordinator = coordinator

        namespace = {
            "DummyBase": DummyBase,
            "canonical_favorite_team": identity.canonical_favorite_team,
        }
        exec(compile(module, "<next-game-sensor>", "exec"), namespace)
        Sensor = namespace["ESPNFavoriteTeamNextGame"]
        coordinator = SimpleNamespace(league="nhl", league_label="NHL")
        self.assertEqual(Sensor(coordinator)._attr_unique_id, "espn_nhl_next_game")
        self.assertEqual(
            Sensor(coordinator, team_code="bos")._attr_unique_id,
            "espn_nhl_next_game_bos",
        )
        self.assertEqual(
            Sensor(coordinator, team_code="DET")._attr_unique_id,
            "espn_nhl_next_game_det",
        )

    def test_picker_requests_selected_espn_leagues_concurrently(self):
        calls = []
        async def fetch(hass, league):
            calls.append(league)
            return [{"value": league.upper(), "label": league.upper()}]

        namespace = functions_from("config_flow.py", {
            "_async_picker_options",
        }, {
            "asyncio": asyncio,
            "TEAM_LEAGUES": {"nhl": {}, "mls": {}, "nfl": {}},
            "_async_league_team_choices": fetch,
        })
        chosen = asyncio.run(namespace["_async_picker_options"](
            object(), ["nhl", "mls", "pga", "nfl"]
        ))
        self.assertEqual(set(chosen), {"nhl", "mls", "nfl"})
        self.assertEqual(set(calls), {"nhl", "mls", "nfl"})

    def test_favorite_name_mapping_handles_old_and_new_storage(self):
        old = {"favorite_teams": {"cfb": "SC"}, "favorite_team_names": {"cfb": "South Carolina"}}
        self.assertEqual(
            favorite["favorite_names"](old, "cfb")["SC"], "South Carolina"
        )
        new = {"favorite_teams": {"mls": ["NE", "MIA"]},
               "favorite_team_names": {"mls": {"NE": "Revolution", "MIA": "Inter Miami CF"}}}
        self.assertEqual(favorite["favorite_names"](new, "mls")["NE"], "Revolution")

    def test_offline_options_save_keeps_names_of_espn_discovered_clubs(self):
        names = picker["_submitted_favorite_names"](
            ["mls"],
            {"favorite_team_mls": ["NEW", "NE"]},
            {"mls": ["NEW", "NE"]},
            {"mls": constants.TEAM_OPTIONS["mls"]},
            {"mls": {"NEW": "New MLS Club", "NE": "Revolution"}},
        )
        self.assertEqual(names["mls"]["NEW"], "New MLS Club")
        # A current catalog label supersedes an older stored label.
        self.assertEqual(names["mls"]["NE"], "New England Revolution")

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
