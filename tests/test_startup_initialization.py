"""Regression checks for HA startup sensor platform initialization.

These tests deliberately require no Home Assistant installation.
"""
from __future__ import annotations

import ast
import asyncio
import logging
from pathlib import Path
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).parents[1] / "custom_components" / "sports_ticker"


def function_in(path: str, name: str) -> ast.AsyncFunctionDef:
    tree = ast.parse((ROOT / path).read_text())
    return next(
        node for node in tree.body
        if isinstance(node, ast.AsyncFunctionDef) and node.name == name
    )


class StartupSetupTests(unittest.TestCase):
    def test_sensor_platform_never_performs_network_or_first_refresh(self):
        node = function_in("sensor.py", "async_setup_entry")
        self.assertFalse(any(isinstance(child, ast.Await) for child in ast.walk(node)))
        self.assertFalse(any(
            isinstance(child, ast.Attribute)
            and child.attr in {"async_config_entry_first_refresh", "async_refresh"}
            for child in ast.walk(node)
        ))
        self.assertTrue(any(
            isinstance(child, ast.keyword)
            and child.arg == "update_before_add"
            and isinstance(child.value, ast.Constant)
            and child.value.value is False
            for child in ast.walk(node)
        ))

    def test_parent_refreshes_before_forwarding_platform(self):
        node = function_in("__init__.py", "async_setup_entry")
        source = ast.unparse(node)
        self.assertLess(
            source.index("_async_prepare_auxiliary_coordinators("),
            source.index("async_forward_entry_setups("),
        )
        self.assertLess(
            source.index("async_config_entry_first_refresh("),
            source.index("async_forward_entry_setups("),
        )

    def test_optional_refresh_failure_does_not_abort_sensor_registration(self):
        """Run the production helper with fake coordinator dependencies."""
        node = function_in("__init__.py", "_async_prepare_auxiliary_coordinators")
        module = ast.Module(
            body=[ast.ImportFrom(module="__future__", names=[
                ast.alias(name="annotations")], level=0), node],
            type_ignores=[],
        )
        ast.fix_missing_locations(module)

        class FakeCoordinator:
            instances = []
            def __init__(self, *_args, **_kwargs):
                self.loaded = False
                self.refresh_count = 0
                self.league = next((x for x in _args if isinstance(x, str)), None)
                self.instances.append(self)

            async def async_load_cached_data(self):
                self.loaded = True

            async def async_refresh(self):
                self.refresh_count += 1
                # Mimic a transient failure on one optional ESPN endpoint.
                if self.league == "nfl":
                    raise RuntimeError("ESPN temporarily unavailable")

        namespace = {
            "asyncio": asyncio,
            "LOGGER": logging.getLogger(__name__),
            "TEAM_LEAGUES": {"nfl", "cfb"},
            "GENERIC_STANDINGS_LEAGUES": set(),
            "POSTSEASON_LEAGUES": set(),
            "FavoriteTeamScheduleCoordinator": FakeCoordinator,
            "favorite_codes": lambda settings, league: settings.get(
                "favorite_teams", {}
            ).get(league, []),
            "NFLStandingsCoordinator": FakeCoordinator,
            "NFLFantasyCoordinator": FakeCoordinator,
            "NFLPlayerLeadersCoordinator": FakeCoordinator,
            "CollegeBasketballRankingsCoordinator": FakeCoordinator,
            "MLBStandingsCoordinator": FakeCoordinator,
            "CFBRankingsCoordinator": FakeCoordinator,
        }
        exec(compile(module, "<startup-helper>", "exec"), namespace)
        scoreboard = Mock(leagues=["nfl", "cfb"])
        entry = Mock(data={"favorite_teams": {
            "nfl": ["NE", "BUF"], "cfb": ["CLEM", "SC"],
        }}, options={})
        result = asyncio.run(
            namespace["_async_prepare_auxiliary_coordinators"](
                object(), entry, scoreboard
            )
        )
        self.assertEqual(
            set(result),
            {
                "next_game:nfl", "next_game:nfl:NE", "next_game:nfl:BUF",
                "next_game:cfb", "next_game:cfb:CLEM", "next_game:cfb:SC",
                "nfl_standings", "nfl_fantasy", "nfl_player_leaders", "cfb_rankings",
            },
        )
        self.assertTrue(all(c.refresh_count == 1 for c in result.values()))
        self.assertIs(result["next_game:nfl"], result["next_game:nfl:NE"])
        self.assertIs(result["next_game:cfb"], result["next_game:cfb:CLEM"])
        self.assertIsNot(result["next_game:nfl:NE"], result["next_game:nfl:BUF"])



if __name__ == "__main__":
    unittest.main()
