"""Division I College Football favorite picker regression tests (FBS + FCS)."""

from __future__ import annotations

import ast
import asyncio
import importlib.util
import logging
from pathlib import Path
from types import SimpleNamespace
import unittest


ROOT = Path(__file__).parents[1] / "custom_components" / "sports_ticker"


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


constants = load("const")
catalog = load("cfb_favorites")
legacy = load("mls_favorites")
league_data = load("league_data")


def team(team_id, code, label):
    return {"team": {
        "id": str(team_id), "abbreviation": code, "displayName": label,
    }}


def payload(*wrappers):
    return {"sports": [{"leagues": [{"teams": list(wrappers)}]}]}


class FakeResponse:
    def __init__(self, status, body):
        self.status = status
        self.body = body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    async def json(self):
        return self.body


class FakeSession:
    def __init__(self, mapping):
        self.mapping = mapping
        self.requested = []

    def get(self, url):
        self.requested.append(url)
        status, body = self.mapping.get(url, (503, None))
        if isinstance(body, Exception):
            raise body
        return FakeResponse(status, body)


class FakeTimeout:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False


def isolated_picker():
    """Execute the real config flow fetcher without HA installed."""
    source = ast.parse((ROOT / "config_flow.py").read_text())
    function = next(node for node in source.body
                    if isinstance(node, ast.AsyncFunctionDef)
                    and node.name == "_async_league_team_choices")
    module = ast.Module(
        body=[ast.ImportFrom(module="__future__", names=[
            ast.alias(name="annotations")], level=0), function],
        type_ignores=[],
    )
    ast.fix_missing_locations(module)

    namespace = {
        "TEAM_OPTIONS": constants.TEAM_OPTIONS,
        "TEAM_LEAGUES": league_data.TEAM_LEAGUES,
        "CFB_TEAM_RESOURCES": catalog.CFB_TEAM_RESOURCES,
        "combined_cfb_catalog": catalog.combined_cfb_catalog,
        "asyncio": asyncio,
        "aiohttp": SimpleNamespace(ClientError=OSError),
        "async_timeout": SimpleNamespace(timeout=lambda _: FakeTimeout()),
        "site_resource_url": league_data.site_resource_url,
        "espn_league_team_options": legacy.espn_mls_teams,
        "merge_team_options": legacy.merge_mls_options,
        "_LOGGER": logging.getLogger(__name__),
        "async_get_clientsession": lambda hass: hass,
    }
    exec(compile(module, "<college-picklist>", "exec"), namespace)
    return namespace["_async_league_team_choices"]


PICKER = isolated_picker()


class CollegeFootballCatalogTests(unittest.TestCase):
    def test_contributed_fallback_contains_2026_fbs_and_fcs_clubs(self):
        options = constants.TEAM_OPTIONS["cfb"]
        by_code = {team["value"]: team["label"] for team in options}
        self.assertEqual(len(options), 266)
        self.assertEqual(len(by_code), 266)
        self.assertEqual(by_code["SC"], "South Carolina Gamecocks")
        self.assertEqual(by_code["CLEM"], "Clemson Tigers")
        self.assertEqual(by_code["WOF"], "Wofford Terriers")
        self.assertEqual(by_code["CIT"], "The Citadel Bulldogs")
        self.assertEqual(by_code["CHST"], "Chicago State Cougars")

    def test_group_resources_request_both_subdivisions(self):
        self.assertEqual(
            catalog.CFB_TEAM_RESOURCES,
            ("teams?groups=80&limit=1000", "teams?groups=81&limit=1000"),
        )

    def test_combine_catalog_removes_same_id_not_other_clubs(self):
        combined = catalog.combined_cfb_catalog([
            payload(team("100", "FBS", "FBS University")),
            payload(team("100", "FBS", "FBS University"),
                    team("200", "FCS", "FCS College")),
        ])
        choices = legacy.espn_mls_teams(combined)
        self.assertEqual(
            {option["value"]: option["label"] for option in choices},
            {"FBS": "FBS University", "FCS": "FCS College"},
        )

    def test_conflicting_abbreviations_are_excluded_from_live_data(self):
        combined = catalog.combined_cfb_catalog([
            payload(team("100", "ABC", "First University")),
            payload(team("200", "ABC", "Second University"),
                    team("300", "XYZ", "Different College")),
        ])
        self.assertEqual(
            [option["value"] for option in legacy.espn_mls_teams(combined)],
            ["XYZ"],
        )

    def test_current_picker_fetches_fbs_and_fcs(self):
        urls = [league_data.site_resource_url("cfb", resource)
                for resource in catalog.CFB_TEAM_RESOURCES]
        session = FakeSession({
            urls[0]: (200, payload(team("101", "FBSX", "FBS Example"))),
            urls[1]: (200, payload(team("201", "FCSX", "FCS Example"))),
        })
        results = asyncio.run(PICKER(session, "cfb"))
        self.assertEqual(set(session.requested), set(urls))
        by_code = {x["value"]: x["label"] for x in results}
        self.assertEqual(by_code["FBSX"], "FBS Example")
        self.assertEqual(by_code["FCSX"], "FCS Example")
        self.assertEqual(by_code["SC"], "South Carolina Gamecocks")

    def test_one_failed_subdivision_does_not_hide_other(self):
        urls = [league_data.site_resource_url("cfb", resource)
                for resource in catalog.CFB_TEAM_RESOURCES]
        session = FakeSession({
            urls[0]: (503, {}),
            urls[1]: (200, payload(team("201", "FCSX", "FCS Example"))),
        })
        results = asyncio.run(PICKER(session, "cfb"))
        by_code = {x["value"]: x["label"] for x in results}
        self.assertEqual(by_code["FCSX"], "FCS Example")
        self.assertEqual(by_code["SC"], "South Carolina Gamecocks")

    def test_both_failed_subdivisions_fall_back_to_contributed_list(self):
        session = FakeSession({})
        results = asyncio.run(PICKER(session, "cfb"))
        self.assertEqual(len(results), 266)
        self.assertEqual(
            {x["value"] for x in results},
            {x["value"] for x in constants.TEAM_OPTIONS["cfb"]},
        )

    def test_non_cfb_leagues_still_make_one_catalog_call(self):
        url = league_data.site_resource_url("nhl", "teams?limit=1000")
        session = FakeSession({
            url: (200, payload(team("6", "BOS", "Boston Bruins")))
        })
        results = asyncio.run(PICKER(session, "nhl"))
        self.assertEqual(session.requested, [url])
        self.assertIn("BOS", {x["value"] for x in results})


if __name__ == "__main__":
    unittest.main()
