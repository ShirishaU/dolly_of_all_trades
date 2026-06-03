# Ballers Analytics — System Architecture & File Reference

> Last updated: 2026-06-03
> Version: 2.0 (Production — Live Trading)

---

## Table of Contents

1. [System Overview](#1-system-overview)
2. [Entry Points](#2-entry-points)
3. [Data Layer](#3-data-layer)
4. [Configuration Layer](#4-configuration-layer)
5. [Models Layer](#5-models-layer)
6. [Learning Layer](#6-learning-layer)
7. [Dashboard Layer](#7-dashboard-layer)
8. [Database Layer](#8-database-layer)
9. [Data Storage Reference](#9-data-storage-reference)
10. [End-to-End Algorithm Flow](#10-end-to-end-algorithm-flow)
11. [Projection Algorithm Step-by-Step](#11-projection-algorithm-step-by-step)
12. [Signal Trigger Rules](#12-signal-trigger-rules)
13. [Stake Sizing Algorithm](#13-stake-sizing-algorithm)
14. [Self-Learning Pipeline](#14-self-learning-pipeline)

---

## 1. System Overview

**Ballers Analytics** is a global T20 cricket prediction and trading system that:
- Ingests live match data from Cricbuzz via a local Node.js server
- Generates probabilistic projections of 1st-innings totals using a physics-based model
- Scans for trading signals (YES/NO on innings totals, match winner bets)
- Manages live hedging with sequential bet placement and P&L optimisation
- Self-learns and recalibrates from real trade outcomes via SQLite trade log
- Serves a real-time Flask dashboard at `localhost:5050`

**Leagues covered:** IPL, PSL, T20 Blast, The Hundred, SA20, BBL, ILT20, CPL, MLC, LPL, TNPL

---

## 2. Entry Points

### `main.py`
**Purpose:** System status runner and learning state display.

**What it does:**
1. Auto-calibrates venue averages from 2026 match data via `calibrate_venues_from_history()`
2. Applies manual trade-log corrections via `load_venue_calibrations()`
3. Displays database summary (venue count by league, player count by tier)
4. Displays learning system status (trade count, ML activation thresholds)
5. With `--live` flag: spawns `live_trader.run()` for the real-time polling loop

**Calls:** `learning/drift_tracker.py`, `live_trader.py`

---

### `application.py`
**Purpose:** AWS Elastic Beanstalk / App Runner entry point.

**What it does:**
- Imports and exposes `dashboard.app.application` for container orchestration
- Dashboard runs on port 5050

---

### `live_trader.py`
**Purpose:** Main polling loop — drives the entire live pipeline every 30 seconds.

**What it does (per poll cycle):**
1. Call `get_live_matches()` → list of live matches
2. For each match: `get_match_score(match_id)` → full `LiveMatchInfo`
3. Auto-fetch weather (T20_BLAST, THE_HUNDRED, SA20 leagues only)
4. `to_match_data(info)` → `MatchData` object
5. `calculate_projection(match)` → `ProjectionRange`
6. Fetch live odds (Betfair → Lotus7 fallback)
7. `scan_all_signals(match, odds)` → `[Signal]`
8. `calculate_stake(signal, bankroll)` → `StakeRecommendation`
9. `log_trade(...)` → writes to `trades.db`
10. `process_hedge_for_match(info, projection)` → hedge recommendation
11. `push_match()` / `push_signal()` → dashboard state update

**Every 10 polls (5 min):** syncs learning state to dashboard

**Key state:** `seen_match_ids` set prevents duplicate processing within a session

---

### `live_hedger.py`
**Purpose:** Runs the HedgingEngine for live innings-total hedging.

**Modes:**
- Standalone: own 30-second poll loop
- Integrated: called from `live_trader.py` via `process_hedge_for_match()`

**Trigger conditions:**
| Trigger | `force` flag |
|---------|-------------|
| Wicket fell | True — immediate reassess |
| New even over | False — defensive reset |
| Big swing ≥20 runs in an over | False |

**Odds source priority:** Betfair API → manual dashboard line (`/api/hedge/set-line/<id>`) → None (blocks hedging)

---

### `backtest_t20b.py`
**Purpose:** Blind backtester — runs projection engine on historical T20 Blast matches.

**Data sources:**
- `outcomes.json` — match_id → locked prediction + result
- `historical_matches.json` — bat_team, bowl_team, venue, date, score
- `player_match_log.json` — dates, XI, ball-by-ball stats

**Flow per match:**
1. Check if real prediction exists → use stored call
2. Else: build `MatchData` blind from historical files
3. Run projection engine
4. Score correctness via fuzzy team name matching
5. Aggregate: accuracy by confidence tier, live vs historical, error breakdown

---

## 3. Data Layer

### `data/cricket_client.py`
**Purpose:** Connects to local Cricbuzz Node.js server (port 8000).

**Key dataclass — `LiveMatchInfo`:**
```
match_id, title, league, venue_key, venue_name
batting_team, bowling_team
live_score, run_rate, update_text
current_over, current_score, current_wickets
innings_complete, is_night_game, is_playoff
batter1_name/runs/balls/sr, batter2_name/runs/balls/sr
bowler1_name/overs/runs/wickets/economy, bowler2_name/...
```

**Methods:**
- `get_live_matches()` → `list[LiveMatchInfo]` stubs
- `get_match_score(match_id)` → `LiveMatchInfo` (complete)
- `to_match_data(info)` → `MatchData` (projection engine input)
- `is_server_running()` → `bool`

**Server requirement:**
```bash
cd ~/PyCharmMiscProject/cricbuzz-live-master && npm start  # port 8000
```

---

### `data/venues.py`
**Purpose:** Physical ground database — every venue's base rates and conditions.

**`Venue` dataclass fields:**
```
venue_id, name, city, country, league
avg_first_innings     ← calibrated midpoint from historical data
avg_low / avg_high    ← band edges
pitch_type            ← Flat | Spin | Swing | Bounce | Variable
dew_factor            ← HIGH | MEDIUM | LOW | NONE
swing_risk            ← HIGH | MEDIUM | LOW | NONE
altitude_m            ← affects ball carry distance
ground_size           ← LARGE | STANDARD | SMALL
chase_win_pct         ← % of chasing teams winning (from cricsheet)
adjusted_avg          ← auto-updated by drift tracker at runtime
```

**`effective_avg()`** → returns `adjusted_avg` if set, else `avg_first_innings`

**Venue dictionaries:**

| Variable | Venues | Example entries |
|----------|--------|----------------|
| `IPL_VENUES` | 15 | Chinnaswamy avg=200/chase=62%, Wankhede 200/62%, Chepauk 178/40%, Narendra Modi 195/55%, Sawai Mansingh 220/60% |
| `PSL_VENUES` | 4 | Karachi 176/59%, Gaddafi 181/68%, Rawalpindi 212/22% |
| `BLAST_VENUES` | 18 | Edgbaston 170/41%, Kia Oval 178/60%, Lords 177/26%, Headingley 196/33%, Taunton 190/45% |
| `CPL_VENUES` | 8 | Brian Lara 145, Kensington 157, Providence 151 |
| `ILT20_VENUES` | 3 | Dubai 151/56%, Sharjah 151/60%, Zayed 160/55% |
| `SA20_VENUES` | 8 | Newlands 156/53%, Wanderers 153/49%, SuperSport 181/56% |
| `BBL_VENUES` | 10 | MCG 151/61%, SCG 160/49%, Gabba 166/51% |
| `MLC_VENUES` | 4 | Grand Prairie 171, Church Street 150/78%, Central Broward 158/35% |
| `LPL_VENUES` | 4 | Premadasa 147, Pallekele 170, Dambulla 153/63% |
| `STATE_VENUES` | 3 | TNPL, KSCA, MCA |

`VENUE_DATABASE` — merged master dict with all alias keys (e.g. `"arun_jaitley"` → feroz_shah_kotla, `"marvel_stadium"` → docklands)

`get_venue(key)` — case-insensitive lookup with partial-match fallback

---

### `data/players.py`
**Purpose:** Player registry with tier, skill adjustments, and absence impact.

**`Player` dataclass fields:**
```
name                  ← normalized lookup key
tier                  ← T1_EXPLOSIVE | T1_POWER | T2 | BOWLER | KEEPER | RESERVE
batting_adj           ← runs contribution vs average (e.g. Virat +20)
bowling_adj           ← runs suppression (e.g. Rashid −20, negative = elite)
absence_batting_adj   ← runs penalty if this batter is absent (e.g. −30)
absence_bowling_adj   ← penalty if this bowler is absent
absence_prob_adj      ← win-prob hit if absent
over_trigger          ← over at which this T1 batter typically arrives
flags                 ← [CONFIRM_BEFORE_MATCH, DEBUTANT, DOMESTIC_ONLY, ...]
teams                 ← list of team names this player appears in
```

**Tier scores (used for BSS calculation):**
```
T1_EXPLOSIVE → 5 pts   (top 2% globally — Virat, Bumrah, Rashid)
T1_POWER     → 4 pts   (top 5% — Siraj, Cummins)
T2           → 2 pts   (solid contributors)
KEEPER       → 2 pts
BOWLER       → 1 pt
RESERVE      → 0 pts

avg score ≥ 4.2 → ELITE
avg score ≥ 3.5 → STRONG
avg score ≥ 2.5 → AVERAGE
avg score ≥ 1.8 → WEAK
avg score < 1.8 → DEPLETED
```

`get_player(name)` — fuzzy name matcher (handles initials, surnames, team prefixes)

`PLAYER_DATABASE` — global dict, loaded once at import

---

### `data/team_stats.py`
**Purpose:** Team batting averages and win rates (current season + historical).

**`CURRENT_SEASON_STATS`** — 2026 season (auto-updated each round)
Fields per team: `avg`, `bat_w`, `chs_w`, `n_bat`, `n_chs`

Selected 2026 values:
| Team | avg | bat_w | chs_w |
|------|-----|-------|-------|
| RCB | 219 | 62.5% | 75.0% |
| Gujarat Titans | 205 | 71.4% | 50.0% |
| SRH | 211 | 60.0% | 60.0% |
| Punjab Kings | 210 | 20.0% | 75.0% |
| MI | 177 | 12.5% | 42.9% |
| Delhi Capitals | 168 | 20.0% | 66.7% |

**`TEAM_STATS`** — multi-year aggregate 2024–2026 (~60 teams), used as Bayesian prior and ML training

**`LEAGUE_BATTING_AVG`** — league baselines:
IPL 189.4, PSL 180.6, T20_BLAST 172.0, BBL 165.1, ILT20 160.9, The Hundred 144.1

**Blending logic:**
```
n_bat = 5  → 50% current-season weight
n_bat = 12 → 85% current-season weight
Extreme signal (|bat_w - 0.50| >= 0.30 AND n >= 4) → weight rises to 92%
```

**`_IPL_PROB_BIAS`** — IPL 2026 outcome calibration:
MI −0.05 (overrated), SRH −0.04, LSG +0.04 (underrated), KKR +0.04

**`_PITCH_BOWL_STRENGTH`** — bowling team advantage by pitch type:
KKR spin +0.04, MI pace +0.04, Lahore pace +0.03

**Key functions:**
- `get_team_score_adj(team, league)` → `(runs_adj, note)` — team avg vs league baseline × 0.45 blend
- `get_team_win_adj(bat_team, bowl_team, league, venue_chase_pct)` → `(prob_adj, note)`
- `get_ipl_team_bias(bat, bowl, league)` → `(prob_adj, note)` — 2026 calibration correction
- `get_pitch_type_adj(bat, bowl, pitch_type)` → `(prob_adj, note)`

---

### `data/match_context.py`
**Purpose:** Historical H2H signals from 1,219 Cricsheet IPL matches (2007–2026).

| Function | Returns | Cap |
|----------|---------|-----|
| `get_recent_form(team, n=5, before_date)` | `{wins, played, win_pct, streak, form_adj}` | form_adj ±0.06 |
| `get_head_to_head(team_a, team_b, venue, min=3)` | `{a_wins, b_wins, total, a_win_pct, h2h_adj}` | h2h_adj ±0.04 |
| `get_toss_correlation(venue, min=5)` | `{toss_win_pct, sample, toss_boost}` | toss_boost +0.00 to +0.04 |

---

### `data/player_form.py`
**Purpose:** Per-player recent batting/bowling form signals.

**`get_batting_form(player, n=5, league, before_date)`**
Returns: `{innings, runs, balls, avg_runs, avg_sr, baseline_sr, sr_delta, form_label, consistency, last_scores}`

Form labels:
```
"hot"     → SR +15 above baseline
"warm"    → SR +5 to +15 above baseline
"neutral" → within ±5
"cold"    → SR ≤ −18 below baseline
"unknown" → insufficient data
```

**`get_bowling_form(player, n=5, league)`**
```
"hot"  → economy ≤ baseline − 1.2
"warm" → economy ≤ baseline − 0.4
"cold" → economy ≥ baseline + 1.5
```

**`get_form_adj(player, role, league)`** → `(probability_adjustment, note)`
```
Max adjustment:       ±0.06
Consistency multiplier: 0.60 + 0.40 × consistency_score
  (score 1.0 = rock solid → full weight; 0.0 = boom-bust → 60% weight)
```

**Data sources (priority order):**
1. Static season files (`player_stats_2026.json`, `player_stats_t20b.json`)
2. Rolling 6-month T20 baseline from `player_match_log.json`
3. Live match log from scorecard logger

---

### `data/team_form.py`
**Purpose:** Recent team win-rate and momentum lookup.

`get_team_recent_form(team, n=5, league)` → `{wins, losses, matches, win_rate, streak, momentum}`

Momentum labels: `"hot"` ≥70% · `"warm"` ≥55% · `"cold"` ≤30% · `"neutral"`

Data source: `historical_matches.json` — prioritises 2026 matches, falls back to 2025 if n < 5

---

### `data/weather_client.py`
**Purpose:** Live weather via OpenWeatherMap API.

**`WeatherReading` fields:** `cloud_cover (0–1)`, `humidity_pct`, `wind_kmh`, `temp_c`, `description`

**`WEATHER_SENSITIVE_LEAGUES`:** `{T20_BLAST, THE_HUNDRED, SA20, BBL}`

**Adjustments applied:**
```
T20_BLAST / THE_HUNDRED (cloud cover swing):
  ≥ 90% cloud → −18 runs
  ≥ 70% cloud → −12 runs
  ≥ 40% cloud → −6 runs

SA20 / Newlands (Cape Doctor wind):
  wind ≥ 30 km/h → −8 runs

BBL (large ground):
  LARGE ground_size → −8 runs
```

Cache TTL: 10 minutes (weather doesn't change ball-by-ball)

---

### `data/betfair_client.py`
**Purpose:** Betfair Exchange API client.

Setup via env vars: `BETFAIR_APP_KEY`, `BETFAIR_USERNAME`, `BETFAIR_PASSWORD`

`get_innings_total_odds(match_title)` → `{line, yes_price, no_price}` or `None`

`is_configured()` → checks env vars live (no crash if missing)

---

### `data/lotus7book_client.py`
**Purpose:** Fallback odds source. Returns same dict shape as betfair_client:
```python
{
    "batting_team_odds": float,
    "bowling_team_odds": float,
    "yes_price": float,
    "no_price": float,
    "innings_line_from_market": float,
    "source": "betfair" | "manual" | "default"
}
```

---

### `data/odds_api_client.py`
**Purpose:** Secondary odds API fallback client. Used when Betfair and Lotus7 are both unavailable.

---

### `data/xi_scraper.py`
**Purpose:** Resolves confirmed playing XIs using a 5-source priority chain.

**Priority order:**
1. Manual override (dashboard `/api/set-xi` → `xi_store.py`) — always wins
2. In-memory cache (5 min pre-match, 1 min live)
3. Cricbuzz squad page (`/cricket-match-squads/{id}/{slug}`)
4. Cricbuzz live scorecard (`/live-cricket-scorecard/{id}/{slug}`)
5. Local squad database (`squad_loader.py` full squad list)

**Output:**
```python
{
    "batting_xi": [Player, ...],
    "bowling_xi": [Player, ...],
    "batting_bss": "ELITE" | "STRONG" | "AVERAGE" | "WEAK" | "DEPLETED",
    "raw_bat_names": [str, ...],
    "raw_bowl_names": [str, ...],
    "batting_impact_sub": str | "",   # IPL impact substitute
    "source": str                      # which source won
}
```

---

### `data/xi_store.py`
**Purpose:** Persists manual XI overrides to JSON file.

**Schema (`database/manual_xi.json`):**
```json
{
  "<match_id>": {
    "team_a_name": "Rajasthan Royals",
    "team_a_xi": ["Yashasvi Jaiswal", ...],
    "team_a_impact": "Shimron Hetmyer",
    "team_b_name": "Mumbai Indians",
    "team_b_xi": [...],
    "team_b_impact": null,
    "source": "manual",
    "ts": 1716000000.0
  }
}
```

`parse_xi_string(raw)` → `(xi_11, impact_sub)` handles 1–12 player lists, numbered format

---

### `data/squad_loader.py`
**Purpose:** Loads 2026 squad JSON files for fallback XI resolution.

**Sources:** `data/ipl_2026_squads.json`, `data/t20_blast_2026_squads.json`

**Methods:**
- `get_squad(team, league)` → `list[player_names]`
- `get_key_players(team)` → `list[{name, role, country}]`
- `squad_contains(team, player_name)` → `bool`

Handles abbreviations: HAM → Hampshire, Lightning → Lancashire

---

### `data/cricbuzz_scraper.py`
**Purpose:** Low-level Cricbuzz HTML scraper used by `xi_scraper.py` to fetch squad pages.

---

### `data/cricbuzz_scorecard.py`
**Purpose:** Parses live Cricbuzz scorecard pages for ball-by-ball XI confirmation.

---

### `data/scorecard_logger.py`
**Purpose:** Records live scorecard snapshots for player form computation.

Writes to: `database/player_match_log.json`

---

### `data/fix_patterns.py`
**Purpose:** Regex patterns for name normalisation and Cricsheet player name expansion (e.g. "KK Jennings" → "keaton jennings").

---

## 4. Configuration Layer

### `config.py`
**Purpose:** Single source of truth for every numeric constant, threshold, and lookup table.

**All variables:**

| Variable | Type | What it controls |
|----------|------|-----------------|
| `ERA_ADJUSTMENT` | `Dict[str, int]` | Per-league runs bias correction. IPL +7, T20_BLAST +6, CPL +13, SA20 +9 |
| `TEAM_CANONICAL_NAMES` | `Dict[str, List[str]]` | All team name aliases. Used by `team_matches()` everywhere |
| `get_canonical_team(name)` | function | Resolves any name variant → canonical key |
| `team_matches(kw, name)` | function | Reliable team identity check replacing all bare substring checks |
| `EDGE_THRESHOLDS` | `Dict[str, float]` | Min % edge to fire a signal. IPL 6%, T20_BLAST 15%, PSL 12%, MLC 20% |
| `MARKET_EFFICIENCY` | `Dict[str, str]` | HIGH / LOW / VERY_LOW / ZERO per league |
| `FORMAT_MULTIPLIER` | `Dict[str, float]` | THE_HUNDRED ×0.833 (100-ball → 120-ball scaling) |
| `DEW_CHASE_BOOST` | `Dict[str, float]` | Win-prob boost for chasing team. HIGH +0.03, MEDIUM +0.015 |
| `BSS_ADJUSTMENT` | `Dict[str, int]` | Runs adj per batting squad quality. ELITE +12, STRONG +6, AVERAGE 0, WEAK −6, DEPLETED −12 |
| `HOME_ADVANTAGE` | `Dict[str, float]` | League-level home win-prob boost. BBL +0.07, IPL +0.02 |
| `TEAM_VENUE_WIN_RATE` | nested dict | Team-specific win % at each venue (n≥6). e.g. GT bat 72% at Narendra Modi |
| `VENUE_HOME_TEAM` | `Dict[str, str]` | venue_key → canonical home team |
| `VENUE_CHASE_PROFILE` | `Dict[str, float]` | T20 Blast venue chase bias. Kia Oval +0.06, Lords −0.07, Headingley −0.06 |
| `VENUE_PAR_SCORE` | `Dict[str, int]` | Contextual par score per T20 Blast venue (display only) |
| `TEAM_HOME_EDGE` | `Dict[team→{bat,chase}]` | Per-team home bat/chase prob delta. MI bat +0.09, CSK chase +0.15, Delhi bat −0.10 |
| `TEAM_HOME_RECORD` | `Dict` | Raw home wins/games per team (UI display only) |
| `CURRENT_SEASON_PHASE_AVGS` | `Dict[str, {pp,mid,death}]` | 2026 phase run targets. IPL pp=55, mid=79, death=53 |
| `LEAGUE_PHASE_AVERAGES` | `Dict[str, {pp,mid,death}]` | Multi-year fallback phase avgs (1,296-match backtest) |
| `PROJ_HALF_WIDTH` | `Dict[str, int]` | Band half-width ±runs from midpoint. IPL ±35, T20_BLAST ±28 |
| `HIGH_VAR_TEAMS` | `Dict[str, int]` | Extra band width for explosive teams. Delhi +8, SRH/RCB +6 |
| `TEAM_BOWLING_STRENGTH` | `Dict[str, int]` | Squad bowling runs suppression pre-match. GT −12, Sussex −10, Yorkshire −9 |
| `TEAM_BOWLING_WIN_ADJ` | `Dict[str, float]` | Win-prob penalty vs batting team. GT −0.06, MI −0.06, Surrey −0.06 |
| `TEAM_CHASE_WIN_ADJ` | `Dict[str, float]` | T20 Blast chase quality vs 50% baseline. Somerset −0.10 (74% actual), Middlesex +0.10 (26% actual) |
| `MAX_STAKE_PCT_BANKROLL` | `float` | 5% hard cap per trade |
| `MIN_EDGE_FOR_BET` | `float` | 5% minimum edge threshold |
| `KELLY_FRACTION` | `float` | 0.25 (fractional Kelly — conservative) |
| `HIGH_CONFIDENCE_THRESHOLD` | `float` | 0.75 |
| `MED_CONFIDENCE_THRESHOLD` | `float` | 0.65 |
| `LOW_CONFIDENCE_THRESHOLD` | `float` | 0.55 |
| `MIN_TRADES_FOR_RECALIBRATION` | `int` | 5 — variable weights start adjusting |
| `WEIGHT_BOOST_HIGH` | `float` | 1.05 — accuracy >75% |
| `WEIGHT_CUT_HARD` | `float` | 0.85 — accuracy <55% |
| `DRIFT_CORRECTION_THRESHOLD` | `int` | 8 runs drift triggers auto-correction |
| `DRIFT_CORRECTION_FACTOR` | `float` | 0.5 — correct 50% of observed drift |
| `MIN_TRADES_FOR_ML` | `int` | 100 — ML starts training |
| `MIN_TRADES_FOR_PATTERNS` | `int` | 1000 — pattern discovery activates |

---

## 5. Models Layer

### `models/projection_engine.py`
**Purpose:** Core prediction algorithm. Transforms `MatchData` → `ProjectionRange`.

**`MatchData` — all inputs:**
```
league, venue_key, batting_team, bowling_team
batting_xi / bowling_xi      ← List[str] player names
absent_players               ← confirmed absences from either team
is_night_game, is_playoff
is_dead_rubber_batting/bowling
weather_cloud_cover (0–1), weather_wind_kmh
batting_team_bss             ← ELITE | STRONG | AVERAGE | WEAK | DEPLETED
current_score, current_wickets, current_over   ← live state (0 if pre-match)
powerplay_runs/wickets, middle_runs/wickets    ← phase breakdown
innings_complete             ← True when 1st innings done
batting_impact_sub           ← IPL impact substitute player name
toss_winner                  ← team that won toss (blank if unknown)
xi_absences_acknowledged     ← must be True when CONFIRM_BEFORE_MATCH player absent
```

**`ProjectionRange` — outputs:**
```
low, high, midpoint          ← projected runs band
confidence (0–1)             ← composite signal quality
batting_team_win_prob        ← P(batting team wins the match)
adjustments                  ← List[str] human-readable adjustment notes
context                      ← dict for dashboard display
```

**`LiveAdjustment`** — intermediate phase calculation object:
```
low_adj, high_adj, certainty, notes
```

---

### `models/signal_generator.py`
**Purpose:** All trade trigger rules — decides when to enter a trade and in which direction.

**`Signal` — output fields:**
```
signal_type    ← 20_OVER_YES | 20_OVER_NO | MATCH_WINNER_BACK | MATCH_WINNER_LAY
direction      ← YES / NO / BACK / LAY
market         ← 20_OVER_INNINGS_TOTAL | MATCH_WINNER
edge_pct       ← calculated edge %
confidence     ← from projection + variable weights
trigger_variables ← list of rule names that fired (logged to trades.db)
line           ← market line (runs total or decimal odds)
recommended_action
```

**Key functions:**
- `generate_20over_signal(match, market_line, yes_price, no_price, batters, bowlers)` → `Signal | None`
- `generate_match_winner_signal(match, back_odds, lay_odds)` → `Signal | None`
- `scan_all_signals(match, odds_dict)` → `List[Signal]`
- `_check_active_batter(batters, over)` → `(cut_no, notes)`
- `_check_active_bowler(bowlers)` → `(adj, notes)`

---

### `models/risk_engine.py`
**Purpose:** Kelly-criterion stake sizing with hard guardrails.

**League multipliers (thin markets get smaller stakes):**
```
IPL 1.0 · BBL 0.7 · T20_BLAST 0.7 · THE_HUNDRED 0.6
SA20 0.6 · PSL 0.7 · CPL 0.5 · ILT20 0.5
MLC 0.3 · TNPL 0.3 · STATE 0.2
```

**Key functions:**
- `calculate_stake(signal, bankroll, league)` → `StakeRecommendation`
- `calculate_hedge_stake(original_stake, original_odds, current_odds, target_profit)` → `float`

---

### `models/h2h.py`
**Purpose:** Head-to-head win rate lookup with venue-specific filtering and fuzzy team matching.

---

### `models/recent_form.py`
**Purpose:** Recent form signal wrapper (win streak, hot/cold momentum) — used by projection engine.

---

### `models/entry_alerter.py`
**Purpose:** Monitors when a signal crosses the entry threshold mid-match and fires an alert.

---

## 6. Learning Layer

### `learning/trade_logger.py`
**Purpose:** SQLite trade log — every signal, outcome, and context variable.

**`trades` table schema:**
```
id (auto PK), match_id, timestamp
league, venue, batting_team, bowling_team
signal_type, direction, market, line, odds, stake
edge_pct, confidence
trigger_variables (JSON list)
projection_low, projection_high, projection_mid
current_over, current_score, current_wickets
is_night_game, weather_cloud_cover, batting_team_bss
absent_players (JSON)
─── filled after match completes ───
actual_final_score
outcome          ← WIN | LOSS | VOID
actual_pnl
projection_gap   ← actual_score − projection_mid
```

**Key methods:**
- `log_trade(...)` → `trade_id`
- `update_outcome(trade_id, actual_score, outcome, pnl)`
- `get_total_trade_count()` → `int`

---

### `learning/drift_tracker.py`
**Purpose:** Auto-detects venue forecast bias and adjusts `adjusted_avg`.

**Algorithm:**
```
bias = actual_score − projection_mid   (positive = underestimate)
Accumulates over 20-match rolling window per venue
Correction when |cumulative_bias| > DRIFT_CORRECTION_THRESHOLD (8 runs)
new_adjusted_avg = old_avg + round(0.5 × accumulated_bias)
```

Writes to: `venue_calibration` table in `trades.db`

Applied at startup via `calibrate_venues_from_history()` and `load_venue_calibrations()`

---

### `learning/recalibrator.py`
**Purpose:** Reweights trigger variables based on historical accuracy.

**Trigger:** Every 10+ trades in rolling 30-day window

**Algorithm per trigger variable:**
```
accuracy > 75%  → weight ×1.05  (BOOST)
accuracy 65–75% → weight ×1.00  (HOLD)
accuracy 55–65% → weight ×0.95  (MILD CUT)
accuracy < 55%  → weight ×0.85  (HARD CUT)
```

Reads/writes: `variable_weights` table in `trades.db`

---

### `learning/confidence_calibrator.py`
**Purpose:** Platt-scaling / isotonic regression to calibrate raw confidence % against actual accuracy.

---

### `learning/ml_projection.py`
**Purpose:** XGBoost/linear model trained on trade logs. Activates at 500+ trades.

**Features:** venue_avg, chase_win_pct, team BSS, form adjustments, weather, dew, ground size, league, is_night_game, PP/middle actual vs expected

**Target:** actual 1st-innings score

**R² target:** ≥ 0.72 before ML predictions are used in live projections

**Key function:** `fit()` — retrains model; `predict(match)` → projected score

---

### `learning/ml_winner.py`
**Purpose:** ML model for match-winner prediction. Activates at 500+ trades.

---

### `learning/pattern_discovery.py`
**Purpose:** Finds high-win-rate trigger variable combinations. Activates at 1000+ trades.

**Algorithm:**
1. Load all trades from DB
2. For each combination of 2–4 trigger variables → count sample size + win rate
3. Filter: `sample_size >= 20`, `win_rate >= 0.80`
4. Store in `discovered_patterns` table
5. Auto-upweight signals matching discovered patterns

**Example patterns:**
- `["low_projection", "t20b_league", "night_game"]` → 84% win rate (n=38)
- `["elite_bowler_active", "rr_below_phase_avg", "middle_overs"]` → 76% (n=22)

---

### `learning/hedging_engine.py`
**Purpose:** Sequential hedge book with P&L profile optimisation.

**`HedgeBet` fields:** `over, line, direction, stake, decimal_odds, projection_mid, confidence`

**`HedgeBook` methods:**
- `pnl_at_score(score)` → `float`
- `pnl_profile(lo=80, hi=300)` → `Dict[int, float]`
- `worst_case()` → `(pnl, score)`
- `best_case()` → `(pnl, score)`
- `profit_range()` → `(lo_score, hi_score)`

**`HedgingEngine.recommend()` algorithm:**
```
1. P(score > line) from projection midpoint + band
2. EV(YES) = p × (odds_yes−1) − (1−p)
   EV(NO)  = (1−p) × (odds_no−1) − p
3. Pick direction with higher EV (or PASS if both below threshold)
4. Size stake to maximise worst-case P&L across lo=80 → hi=300
5. Enforce Kelly cap and total exposure limits
```

---

### `learning/backtester.py`
**Purpose:** Batch accuracy scoring on historical data.

---

### `learning/historical_loader.py`
**Purpose:** Loads `historical_matches.json` for backtesting and calibration.

---

### `learning/outcomes_bridge.py`
**Purpose:** Bridges live trade outcomes back into the learning loop — links `trades` table entries to actual match results.

---

### `learning/daily_report.py`
**Purpose:** Generates daily P&L and accuracy summary report.

---

## 7. Dashboard Layer

### `dashboard/app.py`
**Purpose:** Real-time Flask dashboard (port 5050).

**Key API endpoints:**

| Method | Endpoint | What it returns |
|--------|----------|----------------|
| GET | `/` | Dashboard HTML |
| GET | `/api/live` | All current live matches + state |
| GET | `/api/match/<match_id>` | Detailed match state |
| GET | `/api/signals/<match_id>` | Signals fired for this match |
| GET | `/api/trades/recent` | Recent trades + outcomes |
| POST | `/api/hedge/set-line/<match_id>` | Manually set innings total line |
| GET | `/api/hedge/book/<match_id>` | Current hedge book + P&L profile |
| GET | `/api/hedge/<match_id>/pnl-grid` | Step-function P&L chart data |
| POST | `/api/set-xi` | Manually set playing XI |
| GET | `/api/learning/status` | Trade count, ML R², active patterns |
| GET | `/api/learning/variable-weights` | Trigger variable accuracy stats |
| GET | `/api/learning/recalibration-report` | Latest reweight report |
| POST | `/api/outcome/feedback/<match_id>` | Post-match error review |

---

### `dashboard/state.py`
**Purpose:** In-memory state dict for real-time dashboard push (no persistence).

**State keys:**
```python
{
    "cricket_server": bool,          # is Cricbuzz Node server up?
    "live_trader": bool,             # is live_trader running?
    "poll_count": int,
    "live_matches": [match_dicts],
    "signals": {match_id: [signal_dicts]},
    "ml_model": {status, r2},
    "active_patterns": int,
    "hedge_books": {match_id: hedge_dict},
}
```

**Update methods:** `push_match()`, `push_signal()`, `push_hedge_book()`, `update()`

---

## 8. Database Layer

### `database/db.py`
**Purpose:** SQLite wrapper for historical match data and outcomes.

**Tables:**

**`historical_matches`:**
```
match_id (PK), date, league, venue_key, venue_name
batting_team, bowling_team
first_innings, second_innings, wickets
is_night_game, event_name
pp_runs, pp_wickets, middle_runs, middle_wickets, death_runs, death_wickets
Indexes: (league, date), (batting_team, bowling_team)
```

**`outcomes`:**
```
match_id (UNIQUE PK), title, locked_team, locked_prob
calibrated_prob, entry_back, entry_lay, entry_implied_prob, entry_edge
market_prob, market_divergence
winner, correct (0|1), rain_affected, result, logged_at
Index: (logged_at)
```

---

## 9. Data Storage Reference

### Persistent Files (survive restarts and deploys)

| Data | File | Format | Written by |
|------|------|--------|-----------|
| All completed match results | `database/historical_matches.json` | JSON array | `database/db.py` on match completion |
| All prediction outcomes | `database/outcomes.json` | JSON array | `learning/outcomes_bridge.py` post-match |
| Manual playing XI overrides | `database/manual_xi.json` | JSON dict keyed by match_id | `data/xi_store.py` via dashboard |
| Player form stats — IPL | `database/player_stats_2026.json` | JSON dict | Manually each season |
| Player form stats — T20 Blast | `database/player_stats_t20b.json` | JSON dict | Manually each season |
| Rolling player match log | `database/player_match_log.json` | JSON dict | `data/scorecard_logger.py` |
| Latest backtest results | `database/backtest.json` | JSON | `learning/backtester.py --save` |
| IPL 2026 squads | `data/ipl_2026_squads.json` | JSON | Manually at squad announcement |
| T20 Blast 2026 squads | `data/t20_blast_2026_squads.json` | JSON | Manually at squad announcement |
| Cricsheet ball-by-ball data | `data/cricsheet/ipl_json/` | JSON (one per match) | Manually from cricsheet.org |

---

### SQLite Tables — `database/cricket.db` (rebuilt from JSON on startup)

| Table | What's stored |
|-------|--------------|
| `historical_matches` | Venue, teams, date, 1st/2nd innings score, phase breakdown |
| `outcomes` | Locked prediction, calibrated prob, entry odds, market odds, winner, correct flag |

---

### SQLite Tables — `database/trades.db` (live trading + learning state)

| Table | What's stored | Updated by |
|-------|--------------|-----------|
| `trades` | Every signal: league, venue, teams, type, direction, line, odds, stake, edge, confidence, trigger vars (JSON), projection low/mid/high, live state, actual score, outcome, P&L, projection gap | `learning/trade_logger.py` |
| `variable_weights` | Trigger variable name → weight, accuracy %, trade count | `learning/recalibrator.py` |
| `venue_calibration` | venue_key, original_avg, adjusted_avg, last_calibrated, sample_size, avg_projection_gap | `learning/drift_tracker.py` |
| `discovered_patterns` | Variable combinations (JSON), win_rate, sample_size, active flag | `learning/pattern_discovery.py` |
| `hedge_bets` | Per-hedge: match_id, over, line, direction, stake, odds, projection_mid, settlement | `live_hedger.py` |

---

### In-Code Static Data (hardcoded — updated manually each season)

| Data | File | Variable |
|------|------|----------|
| ERA bias correction per league | `config.py` | `ERA_ADJUSTMENT` |
| All team name aliases | `config.py` | `TEAM_CANONICAL_NAMES` |
| Min edge % per league | `config.py` | `EDGE_THRESHOLDS` |
| Dew chase boost | `config.py` | `DEW_CHASE_BOOST` |
| BSS runs adjustment | `config.py` | `BSS_ADJUSTMENT` |
| Home advantage per league | `config.py` | `HOME_ADVANTAGE` |
| Team-specific home edge | `config.py` | `TEAM_HOME_EDGE` |
| Team-venue win rates | `config.py` | `TEAM_VENUE_WIN_RATE` |
| T20 Blast venue chase profiles | `config.py` | `VENUE_CHASE_PROFILE` |
| 2026 phase averages | `config.py` | `CURRENT_SEASON_PHASE_AVGS` |
| Multi-year phase averages | `config.py` | `LEAGUE_PHASE_AVERAGES` |
| Projection band half-widths | `config.py` | `PROJ_HALF_WIDTH` |
| High-variance team bonus | `config.py` | `HIGH_VAR_TEAMS` |
| Squad bowling strength | `config.py` | `TEAM_BOWLING_STRENGTH` |
| T20 Blast chase quality | `config.py` | `TEAM_CHASE_WIN_ADJ` |
| Kelly fraction & stake limits | `config.py` | `KELLY_FRACTION`, `MAX_STAKE_PCT_BANKROLL` |
| All venue physical properties | `data/venues.py` | `VENUE_DATABASE` |
| Current season batting avg + win rates | `data/team_stats.py` | `CURRENT_SEASON_STATS` |
| Historical batting avg + win rates | `data/team_stats.py` | `TEAM_STATS` |
| League batting baselines | `data/team_stats.py` | `LEAGUE_BATTING_AVG` |
| IPL 2026 outcome calibration bias | `data/team_stats.py` | `_IPL_PROB_BIAS` |
| All player tiers, adjustments, flags | `data/players.py` | `PLAYER_DATABASE` |

---

### In-Memory Only (lost on restart)

| Data | Location | TTL |
|------|----------|-----|
| Live match state | `dashboard/state.py` | Until next poll (30s) |
| Dashboard signals per match | `dashboard/state.py` | Session only |
| Active hedge books | `dashboard/state.py` | Session only |
| Weather readings | `data/weather_client.py` internal cache | 10 minutes |
| XI scraper results | `data/xi_scraper.py` internal cache | 5 min pre-match, 1 min live |
| Computed season stats from DB | `data/team_stats.py` `_season_cache` | 10 minutes |
| Trained ML model | `learning/ml_projection.py` | Session only (re-trains at startup if 500+ trades) |

---

## 10. End-to-End Algorithm Flow

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  POLL CYCLE  (every 30 seconds)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Cricbuzz Node.js server (port 8000)
      │
      ▼
cricket_client.get_live_matches()
      │ list[LiveMatchInfo stubs]
      ▼
FOR EACH MATCH:
  get_match_score(match_id) → LiveMatchInfo (complete)
      │
      ├─ weather_client.py  ──────── cloud_cover, wind_kmh (if BLAST/SA20/BBL)
      ├─ xi_scraper.py  ─────────── batting_xi, bowling_xi, bss, impact_sub
      │       ├── xi_store.py      (manual override wins)
      │       └── squad_loader.py  (full squad fallback)
      │
      ▼
  to_match_data(info) → MatchData
      │
      ▼
  projection_engine.calculate_projection(match) → ProjectionRange
      │     ├── config.py          ERA_ADJUSTMENT, BSS_ADJUSTMENT, PHASE_AVGS
      │     ├── venues.py          avg_first_innings, chase_win_pct, dew_factor
      │     ├── team_stats.py      current season avg + win rates (Bayesian blend)
      │     ├── players.py         batting_adj, bowling_adj, absence_adj per player
      │     ├── player_form.py     hot/cold form ±0.06 per player
      │     ├── team_form.py       recent win rate + momentum signal
      │     └── match_context.py   H2H ±0.04, toss correlation ±0.04
      │
      ▼
  betfair_client / lotus7book_client → {line, yes_price, no_price}
      │
      ▼
  signal_generator.scan_all_signals(match, odds) → [Signal]
      │     └── config.py          EDGE_THRESHOLDS, trigger rules
      │
      ▼
  risk_engine.calculate_stake(signal, bankroll) → StakeRecommendation
      │     └── config.py          KELLY_FRACTION, MAX_STAKE_PCT_BANKROLL
      │
      ▼
  trade_logger.log_trade(...) → trade_id  ───────→ trades.db
      │
      ▼
  live_hedger.process_hedge_for_match(info, projection)
      │     └── hedging_engine.recommend() → {direction, stake, ev}  ──→ trades.db
      │
      ▼
  dashboard/state.push_match() / push_signal()  ─────→ in-memory only

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  POST-MATCH  (when innings_complete = True)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  Fetch actual_final_score
      │
      ▼
  trade_logger.update_outcome(trade_id, score, outcome, pnl)  ──→ trades.db
  outcomes_bridge → write to outcomes.json + cricket.db

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  BACKGROUND LEARNING  (triggered by trade count)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  10+ trades   → recalibrator.py  ──────────── adjusts variable_weights
  Every match  → drift_tracker.py ──────────── adjusts venue adjusted_avg
  100+ trades  → ml_projection.py ──────────── trains XGBoost score model
  100+ trades  → ml_winner.py ──────────────── trains match-winner model
  1000+ trades → pattern_discovery.py ──────── finds high-win-rate combos
```

---

## 11. Projection Algorithm Step-by-Step

```
INPUT: MatchData (venue, teams, XI, live state, weather, flags)

Step 1   Venue base
         venue.effective_avg()
         = adjusted_avg (drift-corrected) OR avg_first_innings

Step 2   League era adjustment
         base += ERA_ADJUSTMENT[league]
         e.g. IPL +7, T20_BLAST +6, CPL +13

Step 3   Format scaling
         if league == THE_HUNDRED: base *= FORMAT_MULTIPLIER (0.833)

Step 4   Phase progression (live matches only)
         Split innings into PP (0–6), Middle (7–15), Death (16–20)
         For completed phases: use actual runs
         For current/future phases: use CURRENT_SEASON_PHASE_AVGS[league]
         Scale by remaining overs and adjustment factors

Step 5   Batting Strength Score
         midpoint += BSS_ADJUSTMENT[batting_team_bss]
         ELITE +12, STRONG +6, AVERAGE 0, WEAK −6, DEPLETED −12

Step 6   Team batting quality (vs league average)
         adj, note = get_team_score_adj(batting_team, league)
         blends current-season avg with historical prior × 0.45

Step 7   Player batting adjustments
         for player in batting_xi: midpoint += player.batting_adj
         (capped at ±20 total for team-level)

Step 8   Player absence penalties
         for player in absent_players: midpoint += player.absence_batting_adj
         (e.g. −30 if T1_EXPLOSIVE batter missing)

Step 9   Player form adjustments
         adj = get_form_adj(player, "bat", league)
         max per player ±0.06, team total capped ±0.12

Step 10  Impact substitute (IPL only)
         if batting_impact_sub: midpoint += impact_player.batting_adj

Step 11  Squad bowling strength (pre-match, 50% discount)
         midpoint += TEAM_BOWLING_STRENGTH[bowling_team] × 0.5

Step 12  Live bowling quality
         if live: compare actual bowler economy vs league baseline
         midpoint += (league_econ − actual_econ) × remaining_overs

Step 13  Weather adjustment
         adj, note = get_weather_adjustment(match)
         T20B ≥90% cloud: −18r, ≥70%: −12r, ≥40%: −6r
         SA20 Cape Doctor: −8r. BBL large ground: −8r

Step 14  Dead rubber penalty
         if is_dead_rubber_batting: midpoint -= 8
         if is_dead_rubber_bowling: midpoint += 6

Step 15  Projection band
         hw = PROJ_HALF_WIDTH[league]
         hw += HIGH_VAR_TEAMS.get(batting_team, 0)
         if innings_complete: hw = 0 (actual score known)
         low  = midpoint − hw
         high = midpoint + hw

Step 16  Win probability (sigmoid)
         win_prob = 1 / (1 + exp(−2.2 × (midpoint − threshold) / 30))
         threshold derived from venue.chase_win_pct

Step 17  Home advantage
         win_prob += HOME_ADVANTAGE[league]
         win_prob += TEAM_HOME_EDGE[batting_team]["bat"] (if batting first at home)
         win_prob += TEAM_HOME_EDGE[bowling_team]["chase"] (if bowling team is home team chasing)

Step 18  Dew factor (applied to win_prob, not runs)
         win_prob += DEW_CHASE_BOOST[venue.dew_factor]
         (only when bowling team is chasing, i.e. 2nd innings)

Step 19  Team-venue record tweak
         if venue_key in TEAM_VENUE_WIN_RATE:
             adj = TEAM_VENUE_WIN_RATE[venue][team]["bat"|"chs"]
             win_prob += (adj − baseline) × 0.4  (Bayesian damping)

Step 20  Team win rate adjustment
         adj, note = get_team_win_adj(batting_team, bowling_team, league, venue.chase_win_pct)
         win_prob += adj

Step 21  H2H and toss correlation
         win_prob += h2h_adj (±0.04 max)
         win_prob += toss_boost (+0 to +0.04, only if toss_winner known)

Step 22  IPL calibration bias
         win_prob += get_ipl_team_bias(batting_team, bowling_team, league)

Step 23  Confidence score
         composite of: venue sample size, weather certainty, XI availability,
                       current-season data quality, innings phase certainty

OUTPUT: ProjectionRange(low, high, midpoint, confidence, win_prob, adjustments)
```

---

## 12. Signal Trigger Rules

```
─────────────────────────────────────────
 GATE 1 — Absence hard gate
─────────────────────────────────────────
IF any absent player has CONFIRM_BEFORE_MATCH flag
AND xi_absences_acknowledged == False
→ BLOCK ALL signals for this match

─────────────────────────────────────────
 GATE 2 — Minimum edge
─────────────────────────────────────────
IF signal_edge < EDGE_THRESHOLDS[league]
→ DISCARD signal

─────────────────────────────────────────
 RULE A — YES signal
─────────────────────────────────────────
IF market_line < projection.low
→ Signal: 20_OVER_YES
   edge = (projection.low − market_line) / projection.low

─────────────────────────────────────────
 RULE B — NO signal
─────────────────────────────────────────
IF market_line > projection.high
→ Signal: 20_OVER_NO
   edge = (market_line − projection.high) / market_line

─────────────────────────────────────────
 RULE C — Active batter cut (live only)
─────────────────────────────────────────
IF T1_EXPLOSIVE or T1_POWER batter at crease
AND current_over >= player.over_trigger
→ CUT all NO signals immediately

─────────────────────────────────────────
 RULE D — Active bowler enhance (live only)
─────────────────────────────────────────
IF player.bowling_adj < −8 AND bowler currently bowling
→ BOOST NO signal confidence

─────────────────────────────────────────
 RULE E — Phase confidence scaling
─────────────────────────────────────────
Powerplay (0–6):  reduce confidence (high variance, few balls)
Middle (7–15):    normal confidence
Death (16–20):    if batting ahead of par → boost YES confidence

─────────────────────────────────────────
 RULE F — Collapse penalty
─────────────────────────────────────────
IF 3+ wickets in last 4 overs
→ reduce NO confidence (batting team struggling)
```

---

## 13. Stake Sizing Algorithm

```
INPUTS: signal.edge_pct, signal.confidence, decimal_odds, bankroll, league

b  = decimal_odds − 1
p  = min(0.90, 0.50 + edge_pct)       ← proxy for win probability
q  = 1 − p

full_kelly  = (b × p − q) / b         ← Kelly criterion
scaled      = full_kelly
            × KELLY_FRACTION (0.25)    ← fractional Kelly
            × confidence               ← scale by signal quality
            × LEAGUE_MULTIPLIER[league] ← thin markets get less

capped      = min(scaled, MAX_STAKE_PCT_BANKROLL)  ← 5% hard cap

stake = bankroll × capped

GUARDRAILS:
  - Never bet if edge < MIN_EDGE_FOR_BET (5%)
  - Never exceed 5% of bankroll per trade
  - League multipliers: IPL 1.0, T20_BLAST 0.7, MLC 0.3, STATE 0.2

HEDGE STAKE:
  Given: original_stake S1, original_odds O1, current_odds O2, target_profit T
  Solve: S2 such that both outcomes yield T or better
  S2 = (S1 × (O1−1) − T) / (O2−1)
```

---

## 14. Self-Learning Pipeline

```
TRADE COUNT   ACTIVATES                    FILE
──────────────────────────────────────────────────────────────────────
Any trade     Drift tracking               learning/drift_tracker.py
              ↳ accumulates bias per venue
              ↳ corrects adjusted_avg when |bias| > 8 runs

5+ trades     Variable weight recalibration  learning/recalibrator.py
              ↳ every 10+ trades in 30-day window
              ↳ accuracy > 75% → weight ×1.05 (BOOST)
              ↳ accuracy < 55% → weight ×0.85 (HARD CUT)

100+ trades   ML projection model training  learning/ml_projection.py
              ↳ XGBoost on trade log features
              ↳ if R² ≥ 0.72: feed as prior to projection engine

100+ trades   ML match-winner training      learning/ml_winner.py

1000+ trades  Pattern discovery             learning/pattern_discovery.py
              ↳ scan all 2-4 variable combinations
              ↳ flag patterns with win_rate ≥ 0.80 AND n ≥ 20
              ↳ auto-upweight matching signals

CONTINUOUS    Confidence calibration        learning/confidence_calibrator.py
              ↳ Platt-scaling / isotonic regression
              ↳ maps raw confidence → calibrated probability

DATA WRITTEN:
  venue_calibration table  ←  drift corrections
  variable_weights table   ←  recalibrator updates
  discovered_patterns table ← pattern discovery
  trades table             ←  every signal + outcome
  outcomes.json            ←  match results (durable)
  historical_matches.json  ←  match data (durable)
```

---

## Scripts

### `scripts/batting_adj_calibrator.py`
**Purpose:** Calibrates batting adjustment values per player from historical data.

### `scripts/generate_venue_team_rates.py`
**Purpose:** Computes team-venue win rates from cricsheet data and prints config-ready output.

### `test_weather.py`
**Purpose:** Quick smoke test for weather client API connectivity.

---

*Private — Ballers Analytics internal tooling.*
