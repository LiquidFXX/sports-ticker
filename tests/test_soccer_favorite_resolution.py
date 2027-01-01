"""Regression tests for ESPN soccer favorite-team identity resolution.

Keep the tests independent of Home Assistant so they run in the repository's
existing lightweight unittest workflow.
"""
from __future__ import annotations

import ast
import asyncio
from datetime import datetime, timezone
import importlib.util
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
const = load("const")
league_data = load("league_data")
schedule = load("team_schedule")


def coordinator_class():
    """Load the production logic without importing the HA runtime."""
    tree = ast.parse((ROOT / "next_game.py").read_text())
    original = next(
        node for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "FavoriteTeamScheduleCoordinator"
    )
    selected = {
        "favorite_team",
        "_async_update_data",
        "_fetch_schedule",
        "_resolve_team_id",
        "_team_catalog",
        "_find_next_event",
        "_competition",
        "_empty",
    }
    cls = ast.ClassDef(
        name="FavoriteTeamScheduleCoordinator",
        bases=[],
        keywords=[],
        body=[
            node for node in original.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name in selected
        ],
        decorator_list=[],
    )
    module = ast.Module(
        body=[ast.ImportFrom(
            module="__future__", names=[ast.alias(name="annotations")], level=0
        ), cls],
        type_ignores=[],
    )
    ast.fix_missing_locations(module)
    def parse_datetime(value):
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    namespace = {
        "canonical_favorite_team": identity.canonical_favorite_team,
        "known_soccer_team_id": identity.known_soccer_team_id,
        "site_resource_url": league_data.site_resource_url,
        "asyncio": asyncio,
        "CFB_TEAM_RESOURCES": ("teams?groups=80&limit=1000", "teams?groups=81&limit=1000"),
        "TEAM_OPTIONS": const.TEAM_OPTIONS,
        "CONF_FAVORITE_TEAMS": const.CONF_FAVORITE_TEAMS,
        "favorite_codes": lambda opts, league: [
            identity.canonical_favorite_team(league, x)
            for x in (
                opts.get("favorite_teams", {}).get(league)
                if isinstance(opts.get("favorite_teams", {}).get(league), list)
                else [opts.get("favorite_teams", {}).get(league)]
            ) if x
        ],
        "favorite_names": lambda opts, league: {
            **{
                str(t["value"]): str(t["label"])
                for t in const.TEAM_OPTIONS.get(league, [])
            },
            **(
                opts.get("favorite_team_names", {}).get(league, {})
                if isinstance(opts.get("favorite_team_names", {}).get(league), dict)
                else {identity.canonical_favorite_team(
                    league, (opts.get("favorite_teams", {}).get(league) or "")
                ): opts.get("favorite_team_names", {}).get(league)}
                if opts.get("favorite_team_names", {}).get(league)
                else {}
            ),
        },
        "CONF_FAVORITE_TEAM_NAMES": const.CONF_FAVORITE_TEAM_NAMES,
        "normalize_recent_games": schedule.normalize_recent_games,
        "normalize_upcoming_games": schedule.normalize_upcoming_games,
        "recent_form": schedule.recent_form,
        "recent_record": schedule.recent_record,
        "current_streak": schedule.current_streak,
        "dt_util": SimpleNamespace(
            utcnow=lambda: datetime.now(timezone.utc),
            parse_datetime=parse_datetime,
            as_utc=lambda value: value.astimezone(timezone.utc),
        ),
        "_LOGGER": __import__("logging").getLogger(__name__),
    }
    exec(compile(module, "<next-game-coordinator>", "exec"), namespace)
    return namespace["FavoriteTeamScheduleCoordinator"]


COORDINATOR = coordinator_class()


def game(game_id, date, state, favorite_abbr, favorite_id, home_score=None, away_score=None):
    favorite = {
        "homeAway": "home",
        "team": {"id": favorite_id, "abbreviation": favorite_abbr, "displayName": "Manchester United"},
    }
    away = {
        "homeAway": "away",
        "team": {"id": "364", "abbreviation": "LIV", "displayName": "Liverpool"},
    }
    if home_score is not None:
        favorite["score"] = str(home_score)
    if away_score is not None:
        away["score"] = str(away_score)
    return {
        "id": game_id,
        "date": date,
        "competitions": [{
            "date": date,
            "competitors": [away, favorite],
            "status": {"type": {"state": state}},
        }],
    }


def coordinator(league, favorite, response, favorite_name=None):
    obj = COORDINATOR()
    obj.league = league
    obj.profile = league_data.league_profile(league)
    obj.league_label = obj.profile["label"]
    entry_data = {"favorite_teams": {league: favorite}}
    if favorite_name:
        entry_data["favorite_team_names"] = {league: favorite_name}
    obj.entry = SimpleNamespace(data=entry_data, options={})
    obj.team_code = None
    obj._last_good_data = None
    obj._resolved_team_ids = {}
    obj._resolved_team_codes = {}
    obj.calls = []

    async def fetch(url, *, required=False):
        obj.calls.append(url)
        if callable(response):
            return response(url, required)
        return response.get(url)
    obj._try_json = fetch
    return obj


class SoccerFavoriteTests(unittest.TestCase):
    def test_legacy_aliases_are_scoped_to_soccer_leagues(self):
        for league in ("epl", "ucl"):
            self.assertEqual(identity.canonical_favorite_team(league, "mun"), "MAN")
            self.assertEqual(identity.canonical_favorite_team(league, "MCI"), "MNC")
            self.assertEqual(identity.known_soccer_team_id(league, "MUN"), "360")
            self.assertEqual(identity.known_soccer_team_id(league, "MCI"), "382")
        self.assertEqual(identity.canonical_favorite_team("mls", "MUN"), "MUN")
        self.assertEqual(identity.canonical_favorite_team("nfl", "MCI"), "MCI")

    def test_picker_uses_correct_espn_codes(self):
        for league in ("epl", "ucl"):
            values = {team["value"]: team["label"] for team in const.TEAM_OPTIONS[league]}
            self.assertEqual(values["MAN"], "Manchester United")
            self.assertEqual(values["MNC"], "Manchester City")
            self.assertNotIn("MUN", values)
            self.assertNotIn("MCI", values)

    def test_saved_mun_uses_team_360_and_recognizes_fixtures_and_form(self):
        endpoint = league_data.site_resource_url("epl", "teams/360/schedule")
        events = [
            game("future", "2099-02-01T20:00:00Z", "pre", "MAN", "360"),
            game("previous", "2026-10-01T20:00:00Z", "post", "MAN", "360", 2, 1),
        ]
        obj = coordinator("epl", "MUN", {endpoint: {"events": events}})
        result = asyncio.run(obj._async_update_data())
        self.assertEqual(obj.favorite_team, "MAN")
        self.assertEqual(obj.calls, [endpoint])
        self.assertEqual(result["favorite_team"], "MAN")
        self.assertEqual(result["event"]["id"], "future")
        self.assertEqual(result["upcoming_games"][0]["event_id"], "future")
        self.assertEqual(result["recent_games"][0]["event_id"], "previous")
        self.assertEqual(result["recent_record"], "1-0")
        self.assertEqual(result["_sports_ticker_meta"]["endpoint"], endpoint)
        self.assertIsNone(result["_sports_ticker_meta"]["last_error"])

    def test_saved_mci_uses_team_382(self):
        endpoint = league_data.site_resource_url("epl", "teams/382/schedule")
        obj = coordinator("epl", "MCI", {
            endpoint: {"events": [
                game("future", "2099-02-01T20:00:00Z", "pre", "MNC", "382")
            ]}
        })
        result = asyncio.run(obj._async_update_data())
        self.assertEqual(obj.calls, [endpoint])
        self.assertEqual(result["favorite_team"], "MNC")
        self.assertEqual(result["event"]["id"], "future")

    def test_mls_new_england_revolution_uses_id_189_without_nfl_collision(self):
        endpoint = league_data.site_resource_url("mls", "teams/189/schedule")
        events = [
            game("next-mls-match", "2099-02-01T20:00:00Z", "pre", "NE", "189"),
            game("previous-mls-match", "2026-10-01T20:00:00Z", "post", "NE", "189", 2, 1),
        ]
        obj = coordinator("mls", "NE", {endpoint: {"events": events}})
        result = asyncio.run(obj._async_update_data())
        self.assertEqual(obj.favorite_team, "NE")
        self.assertEqual(obj.calls, [endpoint])
        self.assertEqual(result["favorite_team"], "NE")
        self.assertEqual(result["event"]["id"], "next-mls-match")
        self.assertEqual(result["upcoming_games"][0]["event_id"], "next-mls-match")
        self.assertEqual(result["recent_games"][0]["event_id"], "previous-mls-match")
        self.assertEqual(result["_sports_ticker_meta"]["endpoint"], endpoint)
        self.assertIsNone(result["_sports_ticker_meta"]["last_error"])

    def test_other_soccer_picker_codes_resolve_using_unique_full_name(self):
        # WHU is an illustrative mismatched picker code in this fixture;
        # the catalog provides a different ESPN code.
        direct = league_data.site_resource_url("epl", "teams/whu/schedule")
        catalog = league_data.site_resource_url("epl", "teams?limit=1000")
        numeric = league_data.site_resource_url("epl", "teams/371/schedule")
        obj = coordinator("epl", "WHU", {
            direct: None,
            catalog: {"sports": [{"leagues": [{"teams": [
                {"team": {"id": "371", "abbreviation": "WH", "displayName": "West Ham United"}}
            ]}]}]},
            numeric: {"events": [
                game("future", "2099-02-01T20:00:00Z", "pre", "WH", "371")
            ]},
        })
        result = asyncio.run(obj._async_update_data())
        self.assertEqual(obj.calls, [direct, catalog, numeric])
        self.assertEqual(result["event"]["id"], "future")
        self.assertEqual(obj._resolved_team_codes["WHU"], "WH")
        asyncio.run(obj._fetch_schedule("WHU"))
        self.assertEqual(obj.calls[-1], numeric)
        self.assertEqual(obj.calls.count(direct), 1)

    def test_dynamic_mls_favorite_can_resolve_by_saved_name(self):
        direct = league_data.site_resource_url("mls", "teams/old/schedule")
        catalog = league_data.site_resource_url("mls", "teams?limit=1000")
        numeric = league_data.site_resource_url("mls", "teams/735/schedule")
        obj = coordinator("mls", "OLD", {
            direct: None,
            catalog: {"sports": [{"leagues": [{"teams": [{
                "team": {
                    "id": "735",
                    "abbreviation": "NEW",
                    "displayName": "Example New MLS Club",
                },
            }]}]}]},
            numeric: {"events": [
                game("new-match", "2099-03-01T20:00:00Z", "pre", "NEW", "735")
            ]},
        }, favorite_name="Example New MLS Club")
        result = asyncio.run(obj._async_update_data())
        self.assertEqual(obj.calls, [direct, catalog, numeric])
        self.assertEqual(result["event"]["id"], "new-match")
        self.assertEqual(result["upcoming_games"][0]["event_id"], "new-match")
        self.assertEqual(obj._resolved_team_codes["OLD"], "NEW")

    def test_cfb_custom_code_resolves_exact_name_across_fbs_and_fcs(self):
        direct = league_data.site_resource_url("cfb", "teams/chst/schedule")
        fbs = league_data.site_resource_url("cfb", "teams?groups=80&limit=1000")
        fcs = league_data.site_resource_url("cfb", "teams?groups=81&limit=1000")
        numeric = league_data.site_resource_url("cfb", "teams/777/schedule")
        obj = coordinator("cfb", "CHST", {
            direct: None,
            fbs: {"sports": [{"leagues": [{"teams": [
                {"team": {"id": "36", "abbreviation": "CSU",
                          "displayName": "Colorado State Rams"}}
            ]}]}]},
            fcs: {"sports": [{"leagues": [{"teams": [
                {"team": {"id": "777", "abbreviation": "CHI",
                          "displayName": "Chicago State Cougars"}}
            ]}]}]},
            numeric: {"events": [
                game("future", "2099-05-01T20:00:00Z", "pre", "CHI", "777"),
                game("previous", "2026-09-01T20:00:00Z", "post", "CHI", "777", 24, 7),
            ]},
        })
        result = asyncio.run(obj._async_update_data())
        self.assertEqual(obj.calls, [direct, fbs, fcs, numeric])
        self.assertEqual(obj._resolved_team_ids["CHST"], "777")
        self.assertEqual(obj._resolved_team_codes["CHST"], "CHI")
        self.assertEqual(result["event"]["id"], "future")
        self.assertEqual(result["upcoming_games"][0]["event_id"], "future")
        self.assertEqual(result["recent_games"][0]["event_id"], "previous")
        self.assertIsNone(result["_sports_ticker_meta"]["last_error"])

    def test_cfb_resolves_when_one_subdivision_request_fails(self):
        direct = league_data.site_resource_url("cfb", "teams/wof/schedule")
        fbs = league_data.site_resource_url("cfb", "teams?groups=80&limit=1000")
        fcs = league_data.site_resource_url("cfb", "teams?groups=81&limit=1000")
        numeric = league_data.site_resource_url("cfb", "teams/88/schedule")

        def response(url, required):
            if url == fbs:
                raise OSError("FBS temporary outage")
            if url == fcs:
                return {"sports": [{"leagues": [{"teams": [
                    {"team": {"id": "88", "abbreviation": "WOF",
                              "displayName": "Wofford Terriers"}}
                ]}]}]}
            if url == numeric:
                return {"events": [
                    game("upcoming", "2099-05-01T20:00:00Z", "pre", "WOF", "88")
                ]}
            return None

        obj = coordinator("cfb", "WOF", response)
        result = asyncio.run(obj._async_update_data())
        self.assertEqual(result["event"]["id"], "upcoming")
        self.assertIsNone(result["_sports_ticker_meta"]["last_error"])
        self.assertEqual(obj._resolved_team_ids["WOF"], "88")

    def test_cfb_duplicate_codes_are_not_resolved_to_wrong_club(self):
        direct = league_data.site_resource_url("cfb", "teams/zzz/schedule")
        fbs = league_data.site_resource_url("cfb", "teams?groups=80&limit=1000")
        fcs = league_data.site_resource_url("cfb", "teams?groups=81&limit=1000")
        make_team = lambda id_, name: {"team": {
            "id": id_, "abbreviation": "ZZZ", "displayName": name
        }}
        obj = coordinator("cfb", "ZZZ", {
            direct: None,
            fbs: {"sports": [{"leagues": [{"teams": [
                make_team("1", "Example University")
            ]}]}]},
            fcs: {"sports": [{"leagues": [{"teams": [
                make_team("2", "Example College")
            ]}]}]},
        })
        result = asyncio.run(obj._async_update_data())
        self.assertIsNone(result["event"])
        self.assertIn("Could not resolve", result["_sports_ticker_meta"]["last_error"])

    def test_ambiguous_full_name_does_not_guess_team_id(self):
        direct = league_data.site_resource_url("epl", "teams/whu/schedule")
        catalog = league_data.site_resource_url("epl", "teams?limit=1000")
        duplicate = {"team": {"id": "371", "abbreviation": "WH", "displayName": "West Ham United"}}
        obj = coordinator("epl", "WHU", {
            direct: None,
            catalog: {"sports": [{"leagues": [{"teams": [duplicate, {
                "team": {"id": "999", "abbreviation": "WH2", "displayName": "West Ham United"}
            }]}]}]},
        })
        result = asyncio.run(obj._async_update_data())
        self.assertEqual(obj.calls, [direct, catalog])
        self.assertIsNone(result["event"])
        self.assertIn("Could not resolve", result["_sports_ticker_meta"]["last_error"])


if __name__ == "__main__":
    unittest.main()
