"""Regression coverage for the MLS picker and league-scoped favorite IDs."""

from __future__ import annotations

import ast
import importlib.util
from types import SimpleNamespace
from pathlib import Path
import unittest


ROOT = Path(__file__).parents[1] / "custom_components" / "sports_ticker"


def load_module(filename: str):
    spec = importlib.util.spec_from_file_location(filename, ROOT / (filename + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


choices = load_module("mls_favorites")
codes = load_module("favorite_team_codes")
constants = load_module("const")


class MLSFavoritesTests(unittest.TestCase):
    def test_new_england_revolution_is_available_offline(self):
        options = choices.merge_mls_options(constants.TEAM_OPTIONS["mls"], [])
        by_code = {x["value"]: x["label"] for x in options}
        self.assertEqual(by_code["NE"], "New England Revolution")

    def test_mls_and_nfl_can_both_use_ne(self):
        mls = {t["value"]: t["label"] for t in constants.TEAM_OPTIONS["mls"]}
        nfl = {t["value"]: t["label"] for t in constants.TEAM_OPTIONS["nfl"]}
        self.assertEqual(mls["NE"], "New England Revolution")
        self.assertEqual(nfl["NE"], "New England Patriots")
        self.assertEqual(codes.canonical_favorite_team("mls", "ne"), "NE")
        self.assertEqual(codes.canonical_favorite_team("nfl", "ne"), "NE")
        self.assertEqual(codes.known_soccer_team_id("mls", "NE"), "189")
        self.assertIsNone(codes.known_soccer_team_id("nfl", "NE"))

    def test_current_espn_catalog_exposes_all_teams(self):
        entries = [
            {
                "team": {
                    "id": str(1000 + i),
                    "abbreviation": f"T{i:02d}",
                    "displayName": f"Test Club {i:02d}",
                }
            }
            for i in range(29)
        ]
        entries.append({
            "team": {
                "id": "189", "abbreviation": "NE",
                "displayName": "New England Revolution",
            }
        })
        payload = {"sports": [{"leagues": [{"teams": entries}]}]}
        catalog = choices.espn_mls_teams(payload)
        self.assertEqual(len(catalog), 30)
        combined = choices.merge_mls_options(constants.TEAM_OPTIONS["mls"], catalog)
        by_code = {x["value"]: x["label"] for x in combined}
        self.assertEqual(by_code["NE"], "New England Revolution")
        self.assertTrue(all(f"T{i:02d}" in by_code for i in range(29)))
        self.assertGreaterEqual(len(combined), 30)

    def test_current_catalog_labels_override_old_static_labels(self):
        live = [{"value": "NE", "label": "New England Revolution FC"}]
        combined = choices.merge_mls_options(constants.TEAM_OPTIONS["mls"], live)
        self.assertEqual(
            next(row["label"] for row in combined if row["value"] == "NE"),
            "New England Revolution FC",
        )

    def test_ambiguous_abbreviations_are_not_assigned_to_wrong_clubs(self):
        payload = {"sports": [{"leagues": [{"teams": [
            {"team": {"id": "189", "abbreviation": "NE", "displayName": "New England Revolution"}},
            {"team": {"id": "999", "abbreviation": "NE", "displayName": "Different Club"}},
            {"team": {"id": "555", "abbreviation": "XYZ", "displayName": "Other Club"}},
        ]}]}]}
        parsed = choices.espn_mls_teams(payload)
        self.assertEqual([team["value"] for team in parsed], ["XYZ"])

    def test_offline_config_form_preserves_dynamically_selected_favorite(self):
        source = (ROOT / "config_flow.py").read_text()
        tree = ast.parse(source)
        functions = [
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name in {"_favorites_schema", "_team_options"}
        ]
        module = ast.Module(
            body=[ast.ImportFrom(
                module="__future__", names=[ast.alias(name="annotations")],
                level=0
            ), *functions], type_ignores=[]
        )
        ast.fix_missing_locations(module)

        class FakeVol:
            @staticmethod
            def Optional(key, default=None):
                return (key, tuple(default) if isinstance(default, list) else default)

            @staticmethod
            def Schema(obj):
                return obj

        selector = SimpleNamespace(
            SelectSelectorConfig=lambda **kwargs: kwargs,
            SelectSelector=lambda cfg: cfg,
            SelectSelectorMode=SimpleNamespace(DROPDOWN="dropdown"),
        )
        namespace = {
            "TEAM_OPTIONS": constants.TEAM_OPTIONS,
            "canonical_favorite_team": codes.canonical_favorite_team,
            "normalize_favorites": lambda league, value: [
                codes.canonical_favorite_team(league, v)
                for v in (value if isinstance(value, list) else [value])
                if isinstance(v, str) and v
            ],
            "favorite_names": lambda opts, league: {
                str(k): str(v) for k, v in
                (opts.get("favorite_team_names", {}).get(league, {}) or {}).items()
            } if isinstance(opts.get("favorite_team_names", {}).get(league), dict)
            else {"NEW": str(opts.get("favorite_team_names", {}).get(league, ""))},
            "CONF_FAVORITE_TEAMS": constants.CONF_FAVORITE_TEAMS,
            "CONF_FAVORITE_TEAM_NAMES": constants.CONF_FAVORITE_TEAM_NAMES,
            "vol": FakeVol,
            "selector": selector,
            "_favorite_field": lambda league: f"favorite_team_{league}",
        }
        exec(compile(module, "<config-flow-test>", "exec"), namespace)
        form = namespace["_favorites_schema"](
            ["mls"],
            {"mls": "NEW"},
            {"mls": "New ESPN Club"},
            {"mls": choices.merge_mls_options(constants.TEAM_OPTIONS["mls"], [])},
        )
        ((key, default), config), = form.items()
        self.assertEqual(key, "favorite_team_mls")
        self.assertEqual(default, ("NEW",))
        self.assertIn(
            {"value": "NEW", "label": "New ESPN Club"},
            config["options"],
        )

    def test_invalid_catalog_does_not_replace_offline_list(self):
        fallback = constants.TEAM_OPTIONS["mls"]
        self.assertEqual(choices.espn_mls_teams(None), [])
        self.assertEqual(choices.espn_mls_teams({}), [])
        self.assertEqual(
            choices.merge_mls_options(fallback, choices.espn_mls_teams({})),
            choices.merge_mls_options(fallback, []),
        )


if __name__ == "__main__":
    unittest.main()
