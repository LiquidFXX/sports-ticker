// Rendering regressions for the Hush NFL leaders and NCAA rankings presets.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const { test } = require("node:test");

const registry = new Map();
const context = {
  HTMLElement: class HTMLElement {},
  customElements: {
    get: (name) => registry.get(name),
    define: (name, constructor) => registry.set(name, constructor),
  },
  window: { customCards: [] },
  console: { info() {} },
};
const source = path.resolve(__dirname,
  "../custom_components/sports_ticker/frontend/sports-ticker-card-v2.js");
vm.runInNewContext(fs.readFileSync(source, "utf8"), context);
const HushCard = registry.get("sports-ticker-card");

function card(preset, entity, attrs, options = {}) {
  const instance = Object.create(HushCard.prototype);
  instance._config = { preset, entity, ...options };
  instance._hass = { states: {
    [entity]: { state: "Ready", attributes: attrs, last_updated: "2027-01-01T00:00:00Z" },
  } };
  instance.shadowRoot = { innerHTML: "" };
  instance._styles = () => "";
  instance._message = (message) => `<div class="empty">${message}</div>`;
  return instance;
}

test("NFL leaderboards render available categories, names and values", () => {
  const instance = card("nfl_leaders", "sensor.espn_nfl_player_leaders_raw", {
    league: "nfl", season: 2026,
    categories: {
      passing_yards: { label: "Passing Yards", stale: false,
        leaders: [{ rank: 1, name: "Test Quarterback", team: "PHI", value: "4800" }] },
      sacks: { label: "Sacks", stale: true,
        leaders: [{ rank: 1, name: "Test Edge", team: "DET", value: 16 }] },
    },
  }, { leader_category: "all" });
  instance._render();
  const html = instance.shadowRoot.innerHTML;
  assert.match(html, /SEASON PLAYER LEADERS/);
  assert.match(html, /Test Quarterback/);
  assert.match(html, /Test Edge/);
  assert.match(html, /4800/);
  assert.match(html, /CACHED/);
});

test("single leader category never displays other categories", () => {
  const instance = card("nfl_leaders", "sensor.espn_nfl_player_leaders_raw", {
    league: "nfl", season: 2026,
    categories: {
      passing_yards: { label: "Passing Yards",
        leaders: [{ name: "One QB", value: 4999 }] },
      sacks: { label: "Sacks",
        leaders: [{ name: "One Defender", value: 20 }] },
    },
  }, { leader_category: "sacks" });
  instance._render();
  assert.match(instance.shadowRoot.innerHTML, /One Defender/);
  assert.doesNotMatch(instance.shadowRoot.innerHTML, /One QB/);
});

test("leaderboard escapes athlete text supplied by ESPN", () => {
  const instance = card("nfl_leaders", "sensor.espn_nfl_player_leaders_raw", {
    season: 2026,
    categories: {
      passing_yards: { label: "Passing Yards",
        leaders: [{ name: "<script>alert(1)</script>", value: 2 }] },
    },
  });
  instance._render();
  assert.match(instance.shadowRoot.innerHTML, /&lt;script&gt;/);
  assert.doesNotMatch(instance.shadowRoot.innerHTML, /<script>/);
});

test("NCAA basketball ranking card identifies women's league", () => {
  const instance = card("college_rankings", "sensor.espn_ncaaw_rankings", {
    league: "ncaaw", season: 2027, primary_poll: "ap_top_25",
    polls: { ap_top_25: { name: "AP Top 25",
      ranks: [{ rank: 1, abbreviation: "SC", nickname: "Gamecocks", record: "20-0" }],
    } },
  });
  instance._render();
  assert.match(instance.shadowRoot.innerHTML, /NCAA WOMEN&#039;S BASKETBALL/);
  assert.match(instance.shadowRoot.innerHTML, /COLLEGE BASKETBALL RANKINGS/);
  assert.match(instance.shadowRoot.innerHTML, /Gamecocks/);
  assert.doesNotMatch(instance.shadowRoot.innerHTML, /COLLEGE FOOTBALL RANKINGS/);
});
