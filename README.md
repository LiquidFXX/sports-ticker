<div align="center">

# 🟣 Hush Sports Ticker for Home Assistant

### Turn ESPN sports data into live Home Assistant scoreboards, tickers, game cards, rankings, standings, highlights, and team-focused dashboards.



[![Latest Release](https://img.shields.io/github/v/release/LiquidFXX/sports-ticker?label=Latest%20Release&cacheSeconds=300)](https://github.com/LiquidFXX/sports-ticker/releases/latest)
[![Total Downloads](https://img.shields.io/github/downloads/LiquidFXX/sports-ticker/total?label=Downloads)](https://github.com/LiquidFXX/sports-ticker/releases)
[![HACS](https://img.shields.io/badge/HACS-Custom-41BDF5?logo=homeassistant&logoColor=white)](#installation)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-Custom%20Integration-41BDF5?logo=homeassistant&logoColor=white)](https://www.home-assistant.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/LiquidFXX/sports-ticker/blob/main/LICENSE)

**Stable release:** `v0.20.5`  
**Feature preview:** `v0.21.0-beta.1` (prerelease)

</div>

---

## See it in action

Hush Sports Ticker gives Home Assistant a reusable ESPN-powered sports data layer plus native dashboard cards for live games, highlights, scrolling scoreboards, and College Football rankings. The existing Lovelace examples remain available for users who want fully custom layouts.

<a href="https://github.com/LiquidFXX/sports-ticker/blob/main/examples/images/Recording%202026-09-15%20100745.gif">
  <img src="https://github.com/LiquidFXX/sports-ticker/blob/main/examples/images/Recording%202026-09-15%20100745.gif" width="100%">
</a>

</p>

---

## What Sports Ticker can do

| Feature | What you get |
| :--- | :--- |
| 🏟️ **Live scoreboards** | ESPN scoreboard data for enabled leagues, including events, teams, scores, status, venue, broadcasts, and game metadata where available |
| 🧩 **Built-in Game card** | Standard and compact matchup layouts using Sports Ticker scoreboard entities |
| 🎬 **Built-in Game Highlights card** | Playable ESPN game highlights with favorite-team-only and prefer-favorite selection options |
| 📺 **Built-in Multi-Sport Ticker** | Responsive scrolling scoreboard across supported leagues with configurable speed, game count, logos, and pause behavior |
| 🏈 **Built-in CFB Rankings card** | Responsive AP Top 25 / Coaches / CFP rankings with logos, records, poll points, movement, Top 5 strip, cache state, and visual-editor controls |
| ⭐ **Multiple favorite teams** | Follow several clubs per league, with independent next-game sensors, standings flags, and favorite-first ticker filtering |
| 📅 **Next-game sensors** | Legacy first-favorite sensor plus a separate next-game entity for every favorite team in enabled team leagues |
| 🏆 **College Football rankings** | AP Top 25, Coaches Poll, CFP rankings, previous rank, trend, records, votes, points, logos, and dropped-out teams |
| 🏈 **NFL standings & playoff picture** | Normalized AFC/NFC standings, divisions, playoff seeds, wild cards, cut-line helpers, clinch data, favorite-team highlighting, and flat team lists |
| 🏈 **NFL season player leaders** | Dedicated `sensor.espn_nfl_player_leaders_raw` with passing, rushing, receiving, touchdowns, sacks, and tackles across the league |
| 🏀 **NCAA basketball** | Men's and women's Division I scoreboards, multiple favorites, per-team schedules, and AP/Coaches rankings |
| 🧩 **Hush Dashboard 2.0 (beta)** | Native NFL season-leaders and NCAA rankings presets alongside the existing game, ticker, highlights, and CFB rankings cards |
| 🏈 **NFL fantasy data** | Weekly and season-to-date fantasy leaders, ESPN projections, roster/start percentages, roster movement, player stats, and fantasy-relevant injuries |
| 📊 **Player / team leaders** | MLB player leader sensors plus NFL per-team game leaders for passing, rushing, receiving, sacks, and tackles |
| ⏱️ **Optional spoiler delay** | Hold scoreboard snapshots 30–180 seconds behind ESPN retrieval in separate delayed entities; live scoreboard sensors are unchanged |
| 💾 **Failure-resistant data** | Last-good caching keeps cards populated when ESPN temporarily times out or returns bad data |

Sports Ticker remains a reusable sports-data layer. Built-in cards are additive; existing sensors, entity IDs, YAML examples, `custom:button-card`, `card-mod`, Mushroom, and custom dashboards remain supported.

---

## Hush v0.21.0 beta preview

**Compatibility:** The Home Assistant integration domain remains `sports_ticker`.
Existing sensor entity IDs, YAML cards, integrations, and automations continue
working. The public name becomes **Hush Sports Ticker**, while the GitHub
repository remains `LiquidFXX/sports-ticker`.

This is an **opt-in beta**, not a replacement for the stable `v0.20.5`
release. Upgrade through HACS with prereleases enabled, restart Home Assistant,
and refresh the browser or mobile dashboard cache before trying the new cards.

### NFL season player leaders

Enabling the NFL creates:

```text
sensor.espn_nfl_player_leaders_raw
```

This is separate from `sensor.espn_nfl_fantasy_raw` (fantasy points)
and `sensor.espn_nfl_scoreboard_raw` (game-by-game team leaders).
It fetches regular-season league-wide passing yards, passing TDs, rushing yards,
receiving yards, total TDs, sacks, and tackles from ESPN's by-athlete statistics
API at a **30-minute** interval. Each category is separately cached so one
ESPN endpoint failure does not blank other categories.

The new visual card editor offers **NFL Player Leaders**, or use YAML:

```yaml
type: custom:sports-ticker-card
preset: nfl_leaders
entity: sensor.espn_nfl_player_leaders_raw
leader_category: all
max_leaders: 5
```

Choose one category (`passing_yards`, `passing_touchdowns`,
`rushing_yards`, `receiving_yards`, `total_touchdowns`, `sacks`,
or `tackles`) or `all`. NCAA and NFL statistical data is dependent
on ESPN availability; the new leaderboard API is still being validated with
real Home Assistant installations.

### NCAA Division I men's and women's basketball

Enable the **NCAA Men's Basketball** and/or **NCAA Women's Basketball**
leagues in Hush Sports Ticker's integration settings:

```text
sensor.espn_ncaam_scoreboard_raw
sensor.espn_ncaaw_scoreboard_raw
sensor.espn_ncaam_next_game
sensor.espn_ncaaw_next_game
sensor.espn_ncaam_rankings
sensor.espn_ncaaw_rankings
```

The scoreboard reads ESPN's Division I group `50` for both leagues,
rather than only the featured games. Multi-team favorites and individual
`*_next_game_<team>` sensors work the same way as existing team leagues.
The `*_rankings` entities expose available AP Top 25 / Coaches polls.

The **NCAA Rankings** preset can show either men's or women's polls,
or use:

```yaml
type: custom:sports-ticker-card
preset: college_rankings
entity: sensor.espn_ncaaw_rankings
poll: ap_top_25
max_teams: 25
```

This beta includes scores, favorite-team schedules and rankings. Full
conference standings, brackets, and NCAA basketball player leaders are
not yet part of this release. The rankings and NFL player-leader sensors
may show loading or cached data immediately after startup while their
background refresh finishes.

## Built-in Sports Ticker cards

Sports Ticker bundles its own Home Assistant dashboard frontend. The integration serves and loads the card JavaScript automatically, so users do not need to manually add Lovelace resources.

### Game

<img width="470"  alt="image" src="https://github.com/user-attachments/assets/b21b7b24-d0a3-4530-ac9d-050c0464414a" />

Use the main Sports Ticker card for a single matchup. The visual editor includes **Standard** and **Compact** layouts with options for league label, team logos, records, venue, and broadcast information.

```yaml
type: custom:sports-ticker-card
entity: sensor.espn_nfl_scoreboard_raw
preset: game
```

### Game Highlights
<img width="470" alt="image" src="https://github.com/user-attachments/assets/efb164f8-8d22-4c0e-ac38-54c57a590c35" />

The Highlights card reads playable ESPN video metadata directly from the selected raw scoreboard sensor.

It supports:

- **Favorite teams only** — never falls back to another team's highlight.
- **Prefer favorite team** — chooses a favorite-team highlight first when one is available, then falls back to another playable game.
- Optional recap text.
- Optional ESPN link.
- Large centered play control for touch-friendly dashboards.

The favorite team comes from the selected league's Sports Ticker integration settings; it does not need to be configured again on the card. If you use spoiler protection, point Highlights cards at the corresponding delayed scoreboard sensor to avoid reading newly published events from the live feed.

```yaml
type: custom:sports-ticker-highlights-card
entity: sensor.espn_nfl_scoreboard_raw
favorite_only: true
prefer_favorite: true
show_recap: true
show_espn_link: true
```

### College Football Rankings
<img width="470" alt="image" src="https://github.com/user-attachments/assets/0fef86ea-9b9d-441c-84a4-160a3d343b56" />

The built-in College Football Rankings card uses `sensor.espn_college_football_rankings` automatically. In the visual editor, choose **CFB Rankings** and configure the poll, number of teams, Top 5 strip, team records, poll points, first-place votes, and ranking movement.

With **Auto** selected, the card follows Sports Ticker's `primary_poll` and falls back to the AP Top 25 when needed.

```yaml
type: custom:sports-ticker-card
preset: cfb_rankings
entity: sensor.espn_college_football_rankings
poll: ""
max_teams: 25
show_top_five: true
show_records: true
show_points: true
show_votes: true
show_movement: true
```

### Multi-Sport Ticker

<img width="470"  alt="image" src="https://github.com/user-attachments/assets/000b7836-bfc6-4437-a243-767e6bfefd59" />

The scrolling ticker can combine multiple supported leagues in one responsive scoreboard and includes per-card options for ticker speed, maximum games, logos, records, and pause-on-hover behavior.

```yaml
type: custom:sports-ticker-card
entity: sensor.espn_nfl_scoreboard_raw
preset: ticker
sports:
  - nfl
  - cfb
  - mlb
```

Built-in cards inherit Home Assistant theme variables instead of forcing their own dashboard color theme.

---

## Supported sports and leagues

| Category | Leagues |
| :--- | :--- |
| ⚾ Baseball | MLB |
| 🏈 Football | NFL, College Football |
| 🏀 Basketball | NBA, WNBA, NCAA Men's Basketball, NCAA Women's Basketball |
| 🏒 Hockey | NHL |
| ⚽ Soccer | MLS, Premier League, LaLiga, Bundesliga, Serie A, Ligue 1, UEFA Champions League |
| ⛳ Golf | PGA Tour |
| 🏁 Racing | NASCAR |

More sports are planned around their seasonal calendars so support can land before each season or major competition begins.

---

## Core entities

### League scoreboards

Each selected league gets a raw scoreboard sensor:

```text
sensor.espn_<league>_scoreboard_raw
```

Examples:

```text
sensor.espn_nfl_scoreboard_raw
sensor.espn_cfb_scoreboard_raw
sensor.espn_mlb_scoreboard_raw
sensor.espn_nba_scoreboard_raw
sensor.espn_nhl_scoreboard_raw
sensor.espn_epl_scoreboard_raw
```

Typical attributes include `events`, season/day metadata, favorite-team information, ticker settings, and data-freshness metadata.

### Optional delayed scoreboards (spoiler protection)

Under **Sports Ticker → Configure**, set **Scoreboard spoiler delay** to Off (default), 30, 60, 90, 120, or 180 seconds.

When enabled, a second sensor is created for every selected league, for example:

```text
sensor.espn_nfl_scoreboard_delayed
sensor.espn_cfb_scoreboard_delayed
sensor.espn_mlb_scoreboard_delayed
```

Delayed entities publish a copied scoreboard snapshot **only after its hold period has passed**, timed from when Sports Ticker fetched it. They expose the same `events` and league metadata attributes as the corresponding live scoreboards, plus `spoiler_delay_seconds`. The integration continues polling ESPN at its configured interval; this option does **not** reduce polling frequency.

For the built-in **Game** or **Multi-Sport Ticker** cards, enable **Use delayed scoreboard data** in the card editor; the cards will never silently fall back to live scores if a delayed sensor is missing or warming up. For other cards, use the delayed entity ID explicitly:

```yaml
type: custom:sports-ticker-card
preset: game
entity: sensor.espn_nfl_scoreboard_raw
use_delayed_scores: true
```

```yaml
type: custom:sports-ticker-card
preset: ticker
sports:
  - nfl
  - cfb
use_delayed_scores: true
```

**Important:** This is a minimum hold time *after retrieval*, not a guarantee of synchronizing with a particular TV provider. A new delayed sensor starts empty after a Home Assistant restart until its first hold period completes. The normal `*_scoreboard_raw` sensors, next-game sensors, standings, alerts, and third-party dashboards using live sources stay live; select delayed sources wherever you want spoiler protection. Disabling the setting removes the optional delayed entities (Home Assistant may retain their former entity registry entries).

### Favorite-team next game

When NFL or College Football is enabled:

```text
sensor.espn_nfl_next_game
sensor.espn_cfb_next_game
```

These sensors automatically follow the favorite team selected in Sports Ticker settings. Soccer leagues also expose their own next-game sensors when enabled (for example, the Premier League uses `sensor.espn_premier_league_next_game`, depending on the entity ID Home Assistant assigns).

**ESPN soccer team identifiers:** Sports Ticker now uses ESPN's `MAN` abbreviation / team ID `360` for Manchester United and `MNC` / `382` for Manchester City in the Premier League and Champions League. Older saved favorite codes (`MUN` and `MCI`) continue working without reconfiguration. Other mismatched soccer picker codes can be matched by an exact, unique full team name from ESPN's team catalog, and subsequent schedule lookups use the resolved numeric ID. Soccer recent-form and upcoming-game matching uses ESPN's resolved abbreviation so fixtures and results are not accidentally dropped.

### MLS favorites — complete ESPN roster

When choosing **MLS** in the Sports Ticker integration's Favorite Teams step, Home Assistant now loads the current MLS club list from ESPN's teams catalog (including **New England Revolution**). The prior built-in choices remain available if ESPN cannot be reached, so the picker still works offline.

Favorites are keyed by league, so selecting `NE` for **New England Revolution** does not change an NFL favorite of `NE` for **New England Patriots**. MLS's Revolution uses ESPN team ID `189` for schedule requests (`/sports/soccer/usa.1/teams/189/schedule`). For other MLS clubs, the integration resolves the selected abbreviation through ESPN's team catalog. After choosing a favorite, reload the integration and inspect the corresponding `*_next_game` entity.

### Multiple favorite teams per league

In **Sports Ticker → Configure → Favorite Teams**, select **multiple teams** for any
enabled team league. Sports Ticker fetches the current team options from ESPN when
available, retaining built-in choices if ESPN is temporarily offline. College
Football also provides a comma-separated field for custom abbreviations.

Favorites are stored as an ordered list per league, for example:

```yaml
favorite_teams:
  nhl:
    - BOS
    - DET
  mls:
    - NE
    - MIA
```

When configured this way, Sports Ticker creates separate sensors:

```text
sensor.espn_nhl_next_game           # unchanged: first favorite (BOS)
sensor.espn_nhl_next_game_bos       # Boston
sensor.espn_nhl_next_game_det       # Detroit
sensor.espn_mls_next_game_ne        # New England Revolution
sensor.espn_mls_next_game_mia       # Inter Miami CF
```

Each per-team sensor includes the same `next_five`, `last_five`,
`recent_form`, `current_streak`, opponent, and game metadata as the
original next-game sensor. **The existing unsuffixed entity always follows the
first selected favorite**, preserving older dashboards and automations.
Older settings with a single string (for example `nhl: BOS`) are
supported automatically.

Scoreboard raw and delayed entities expose a `favorite_teams` array as well
as the existing `favorite_team` scalar. Their copied ESPN `events` mark
favorite events, competitors, and teams with `favorite: true`. Standings
sensors also mark every selected favorite; previously cached standings
update their favorite flags after settings change.

In the **Multi-Sport Ticker** card editor, use **Pin favorite games first**
(on by default) to highlight and prioritize favorites, or enable
**Only show favorite games** to hide other matchups. The Highlights card's
favorite-only and prefer-favorite options also recognize all configured
favorites.

Selecting more teams means more ESPN schedule requests during startup
and refreshes. The shared scoreboard polling frequency is unchanged.

### Complete College Football favorites (2026 FBS and FCS)

The College Football favorite-team picker includes a **266-team built-in
fallback list**, contributed by [danieltaylor](https://github.com/danieltaylor/sports-ticker)
in [Issue #24](https://github.com/LiquidFXX/sports-ticker/issues/24).
This replaces the previous 17-team fallback list.

When opening the Favorite Teams step, Sports Ticker requests ESPN's current
team catalogs for both NCAA Division I subdivisions: **FBS** (group `80`)
and **FCS** (group `81`). ESPN results update the available choices; the
contributed list remains selectable if ESPN is temporarily unavailable.
The results are merged by ESPN team ID, with ambiguous abbreviations
excluded from the live catalog instead of guessing.

Next-game tracking searches both subdivisions for unmatched College Football
team codes, and can resolve a unique exact club name to ESPN's numeric ID.
This supports the independent per-team sensors from Issue #23 and preserves
existing CFB favorites, including legacy custom abbreviations.

**Note:** ESPN controls schedule availability. A team can appear in the
fallback picker even if ESPN's live catalog or upcoming schedule does not
currently provide its data.

### NFL standings and playoff picture

When NFL is enabled:

```text
sensor.espn_nfl_standings_raw
```

This sensor uses ESPN's standings hierarchy and exposes normalized conference/division standings, playoff seeds, wild-card helpers, cut-line data, favorite-team highlighting, and clinch information where ESPN provides it.

See **[NFL Standings & Playoff Picture example](examples/NFL.md#7-standings--playoff-picture)**.

### College Football rankings

```text
sensor.espn_college_football_rankings
```

Card-friendly ranking groups include AP Top 25, Coaches Poll, and CFP rankings when ESPN publishes them. The built-in **CFB Rankings** card uses this sensor directly.

### NFL fantasy

When NFL is enabled:

```text
sensor.espn_nfl_fantasy_raw
```

This sensor exposes ESPN fantasy data for the current NFL season, including:

- Current-week leaders for Overall, QB, RB, WR, TE, K, and D/ST.
- Season-to-date leaders for the same position groups.
- Weekly actual and projected fantasy points.
- Season actual and projected fantasy points.
- ESPN ownership/start percentages and roster movement.
- Weekly and season stat payloads.
- Fantasy-relevant injury records with player/team enrichment.

### MLB player leaders

```text
sensor.espn_mlb_player_leaders_raw
```

Includes normalized leader groups such as home runs, RBI, hits, stolen bases, wins, ERA, strikeouts, and saves when ESPN provides them.

---

## Installation

### HACS

Sports Ticker is installed as a **custom HACS integration**.

1. Open **HACS → Integrations**.
2. Open the three-dot menu and choose **Custom repositories**.
3. Add `https://github.com/LiquidFXX/sports-ticker`.
4. Select **Integration** as the category.
5. Install **Sports Ticker**.
6. Restart Home Assistant.
7. Go to **Settings → Devices & services → Add integration → Sports Ticker**.

Release builds include a `sports_ticker.zip` asset for HACS installation.

### Manual installation

Copy `custom_components/sports_ticker/` to `config/custom_components/sports_ticker/`, restart Home Assistant, then add **Sports Ticker** from **Settings → Devices & services**.

---

## Configuration

Open:

```text
Settings → Devices & services → Sports Ticker → Configure
```

Choose the leagues you want, then configure favorite teams, poll interval, spoiler delay (optional), ticker speed, and other available league settings.

---

## Lovelace examples

The `examples/` folder contains complete dashboard examples in addition to the built-in cards.

| Sport | Examples |
| :--- | :--- |
| 🏈 NFL | [Next game, scrolling ticker, highlights, leaders, standings, playoff picture, and more](examples/NFL.md) |
| 🏈 College Football | [Rankings and College Football cards](examples/CFB.md) |
| ⚾ MLB | [Ticker, schedule, standings-style layouts, stats, and game cards](examples/MLB.md) |
| 🏀 NBA | [Schedule, ticker, and dashboard cards](examples/NBA.md) |
| 🌐 Multi-sport | [`multi_league_ticker_card.yaml`](examples/multi_league_ticker_card.yaml) |

Community frontend cards remain optional and are only required by examples that reference them.

---

## Reliability and caching

ESPN endpoints occasionally timeout, return incomplete data, or temporarily fail. Sports Ticker preserves the last known good result whenever possible instead of blanking dashboards.

Fresh data reports `stale: false`; cached fallback data reports `stale: true` with source/error metadata so cards and automations can react appropriately.

---

## Release cadence — every two weeks

Hush Sports Ticker targets a **14-day release cycle**. The cadence begins
with the **January 2, 2027** `v0.21.0-beta.1` feature preview, with
the next planned release on **Saturday, January 16, 2027**.

| Target date | Planned focus | Release decision |
| :--- | :--- | :--- |
| January 16, 2027 | Validate Hush v0.21.0 beta, fix NFL leaders/NCAA basketball issues, prepare stable candidate | Stable only after real Home Assistant confirmation; otherwise another beta |
| January 30, 2027 | Feedback-driven dashboard refinements, compatibility fixes and top-priority issues | Patch or feature prerelease based on validation |
| February 13, 2027 | Next prioritized feature increment and usability improvements | Scope selected from open issues and beta feedback |
| February 27, 2027 | Continued improvements, documentation and maintenance | Quality-gated release |

**Standard two-week cycle:** Collect feedback and prioritize during week one;
finish implementation, regression tests, HACS/Hassfest validation,
release notes and packaging in week two. Schedule a release target every
other Saturday. Use GitHub Issues to track requirements and acceptance
criteria before code is promoted.

**Quality gates:** All Python and JavaScript tests, HACS, Hassfest, and the
release workflow must pass. Significant new integrations, sensors or
dashboard changes require real Home Assistant validation before being labeled
stable. If that evidence is missing, publish a clearly marked **prerelease**
or defer the release rather than shipping a known-broken stable version.

Critical bug or security fixes can ship **outside** the two-week cadence.
Version numbers reflect the changes and compatibility impact, not the date.
The repository name and `sports_ticker` integration domain remain unchanged
to preserve existing entities and automations.

## Current release

The current stable release is **v0.20.5**.

### What is new in v0.20.5

- **Built-in College Football Rankings card** — a native Sports Ticker card with visual-editor support for Auto/AP/Coaches/CFP polls, Top 5 strip, records, poll points, first-place votes, ranking movement, responsive two-column desktop layout, and denser tablet/mobile layouts.
- **NFL fantasy data** — new `sensor.espn_nfl_fantasy_raw` with current-week and season-to-date leaderboards, actual/projected fantasy scoring, ownership/start percentages, roster movement, player stats, and fantasy-relevant injuries.
- **Improved NFL fantasy injury handling** — filters out non-injury Active rows and enriches injury records with athlete/team information where ESPN data allows.
- **More reliable bundled frontend loading** — Sports Ticker explicitly registers its Lovelace module resources when Home Assistant resource storage is available, with a fallback for YAML/non-storage resource mode.
- **Frontend/editor refinements** — improved card picker/editor behavior, responsive sizing, cache-busting, and CFB rankings customization while preserving existing YAML configurations and entity IDs.

The v0.20.5 feature line was validated through the alpha builds before promotion to stable, including Home Assistant tests, Hassfest, and HACS validation.

### Planned soccer expansion

- 🇳🇱 **Dutch Eredivisie** (`NED.1`) — planned for an upcoming soccer-focused feature line, beginning with scoreboard/events, favorite-team support, and ticker/card compatibility.

Future feature lines are planned around seasonal timing, with additional soccer competitions, Tennis, Rugby, Formula 1, AFL, Cricket, MotoGP, IndyCar, college baseball/softball, and other sports under consideration.

---

## Troubleshooting

### A sensor is missing

Confirm that its league is enabled under **Sports Ticker → Configure**, then reload or restart Home Assistant after an integration update.

### Sensors stay restored or unavailable after a Home Assistant restart

In older versions, some optional ESPN coordinators were initialized from within the forwarded `sensor` platform. A transient startup failure could raise `ConfigEntryNotReady` there, leaving the parent entry displayed as **Loaded** while all `espn_*` sensors remained restored/unavailable until a manual integration reload. Starting with `v0.20.6-alpha.5`, optional sensor data is prepared in the parent integration before the sensor platform is forwarded. Initial optional ESPN failures no longer prevent sensor registration; the affected coordinator retries on its normal schedule. The primary scoreboard coordinator can still request a proper top-level setup retry if needed.

If this still occurs, please share the Home Assistant startup log lines around `sports_ticker`, your installed version, and which leagues are enabled. A restart-time reload automation is not intended to be necessary.


### A built-in card is missing

Confirm Sports Ticker is updated to `v0.20.5` or newer, restart Home Assistant, and reload the Home Assistant frontend after the integration update.

### A card is blank

Check that the selected entity exists and exposes the data expected by the selected card. Raw scoreboard cards require an entity with an `events` attribute.

### A Highlights card has no playable video

ESPN does not publish a playable highlight for every event. With **Favorite teams only** enabled, the card intentionally stays on the favorite team and displays an empty state instead of falling back to another game.

### The sensor says `Cached`

Sports Ticker could not retrieve a valid fresh response and is intentionally preserving the last good data instead of clearing the sensor.

---

## Project goals

- **Useful Home Assistant entities first** — not just raw API dumps.
- **Backward compatibility** — new sports, sensors, and cards should be additive whenever possible.
- **No fabricated sports data** — if ESPN does not provide something reliably, it should remain unavailable rather than be guessed.
- **Dashboard-friendly normalization** — expose predictable data that is practical to use in Lovelace.
- **Theme-friendly cards** — built-in cards should follow Home Assistant themes by default.
- **Graceful failures** — preserve last-good data whenever possible.

---

## Support

If Sports Ticker helps build your Home Assistant sports dashboard, starring the repository helps other users find it.

Issues, feature requests, card ideas, and tested ESPN data improvements are welcome through the repository issue tracker.

---

<div align="center">

**Built for Home Assistant dashboards that should feel like a real sports screen.**

</div>
