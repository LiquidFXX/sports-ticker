// Integration-independent regression tests for the bundled ticker card.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const { test } = require("node:test");
const path = require("node:path");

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
const Ticker = registry.get("sports-ticker-card");

function event(id, away, home) {
  return {
    id,
    status: { type: { state: "post", completed: true, shortDetail: "Final" } },
    competitions: [{
      competitors: [
        { homeAway: "away", team: { abbreviation: away, displayName: away },
          score: "2" },
        { homeAway: "home", team: { abbreviation: home, displayName: home },
          score: "3" },
      ],
    }],
  };
}

function card(config = {}, favorites = ["BOS", "DET"]) {
  const el = Object.create(Ticker.prototype);
  el._config = {
    preset: "ticker", sports: ["nhl"], show_logos: false,
    ticker_max_games_per_sport: 20, ticker_pin_favorites: true,
    ticker_favorites_only: false, ...config,
  };
  el._hass = { states: {
    "sensor.espn_nhl_scoreboard_raw": {
      state: "2 games",
      attributes: {
        league: "nhl",
        favorite_team: favorites[0] || null,
        favorite_teams: favorites,
        events: [
          event("regular", "TOR", "NYR"),
          event("favorite", "BOS", "DET"),
        ],
      },
    },
  } };
  el._tickerEpoch = Date.now();
  el.shadowRoot = { innerHTML: "" };
  el._styles = () => "";
  el._message = (message) => message;
  return el;
}

test("favorite games are pinned ahead of non-favorites", () => {
  const el = card();
  el._renderTicker();
  const html = el.shadowRoot.innerHTML;
  assert.ok(html.includes('ticker-game favorite'));
  assert.ok(html.indexOf("BOS") < html.indexOf("TOR"));
});

test("favorites-only hides all non-favorite games", () => {
  const el = card({ ticker_favorites_only: true });
  el._renderTicker();
  const html = el.shadowRoot.innerHTML;
  assert.ok(html.includes("BOS"));
  assert.ok(!html.includes("TOR"));
});

test("favorites-only with no favorites returns a clear empty state", () => {
  const el = card({ ticker_favorites_only: true }, []);
  el._renderTicker();
  assert.match(el.shadowRoot.innerHTML, /No games involving your selected favorite teams/);
});

test("legacy scalar favorite works without favorites array", () => {
  const el = card({ ticker_favorites_only: true }, []);
  el._hass.states["sensor.espn_nhl_scoreboard_raw"].attributes.favorite_team = "BOS";
  el._renderTicker();
  assert.ok(el.shadowRoot.innerHTML.includes("BOS"));
  assert.ok(!el.shadowRoot.innerHTML.includes("TOR"));
});

test("pinning can be disabled to retain ESPN event order", () => {
  const el = card({ ticker_pin_favorites: false });
  el._renderTicker();
  assert.ok(el.shadowRoot.innerHTML.indexOf("TOR")
    < el.shadowRoot.innerHTML.indexOf("BOS"));
});


const highlightsSource = path.resolve(__dirname,
  "../custom_components/sports_ticker/frontend/sports-ticker-highlights-card.js");
vm.runInNewContext(fs.readFileSync(highlightsSource, "utf8"), context);
const Highlights = registry.get("sports-ticker-highlights-card");

test("Highlights favorite matching accepts multiple selected teams", () => {
  const el = Object.create(Highlights.prototype);
  const game = {
    away: { team: { abbreviation: "DET" } },
    home: { team: { abbreviation: "NYR" } },
  };
  assert.ok(el._isFavoriteGame(game, ["BOS", "DET"]));
  assert.ok(!el._isFavoriteGame(game, ["BOS", "TOR"]));
});

test("Highlights favorite-only mode selects either configured favorite", () => {
  const el = Object.create(Highlights.prototype);
  el._config = { favorite_only: true, prefer_favorite: true };
  const games = [
    { favorite: false, event: { id: "regular" } },
    { favorite: true, event: { id: "detroit" } },
  ];
  assert.equal(el._selectGame(games, ["BOS", "DET"]).game.event.id, "detroit");
  assert.match(el._selectGame(games, []).error, /No favorite team/);
});
