# Dolly of All Trades — Global Cricket Prediction Model

> Statistical T20 cricket prediction engine covering IPL, PSL, BBL, T20 Blast, The Hundred, SA20, ILT20, CPL, and MLC. Generates first-innings score projections and win probability signals for live and pre-match trading.

---

## What It Does

- **Score projection**: predicts first-innings total ±25 runs (51% in-range, MAE 25.7r across 1,284 matches)
- **Win probability**: 65.1% accuracy overall, 62.7% for IPL (vs 57.5% naive venue-only ceiling)
- **Live adjustment**: post-powerplay pace signal updates win probability after over 6
- **Auto XI ingestion**: scrapes playing XI from Cricbuzz and auto-computes batting strength score (BSS)
- **Self-learning**: venue drift tracker, trade logger, and weekly recalibrator
- **Dashboard**: real-time Flask SSE dashboard at `localhost:5050`

---

## Quick Start (local)

### Prerequisites
- Python 3.11+
- Node.js 18+ (for the Cricbuzz live data server)
- `cricbuzz-live-master` cloned one level above this repo

```bash
# 1. Clone this repo
git clone https://github.com/ShirishaU/dolly_of_all_trades.git
cd dolly_of_all_trades

# 2. Create virtualenv and install deps
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt

# 3. Copy env template and fill in your API keys
cp .env.example .env
# edit .env with your CricAPI key, Betfair credentials, etc.

# 4. Start everything (dashboard + trader + cricket data server)
chmod +x start.sh
./start.sh
```

Dashboard opens at **http://localhost:5050**

---

## Docker (no Node.js needed for dashboard-only mode)

```bash
cp .env.example .env   # fill in keys
docker-compose up -d dashboard
```

To also run the live trader:
```bash
docker-compose up -d
```

---

## Project Structure

```
dolly_of_all_trades/
├── config.py                  # ERA adjustments, BSS weights, league params
├── main.py                    # System status / self-learning overview
├── live_trader.py             # Live Betfair trading loop
├── start.sh                   # One-command local launcher
│
├── dashboard/
│   ├── app.py                 # Flask SSE dashboard (port 5050)
│   └── templates/
│       ├── index.html         # Match list
│       └── match.html         # Per-match projection + win prob panel
│
├── models/
│   ├── projection_engine.py   # Core engine: venue + BSS + PP pace → projection
│   ├── signal_generator.py    # Trading signal from model vs market price
│   └── risk_engine.py         # Kelly sizing + bankroll management
│
├── data/
│   ├── venues.py              # 60+ venues, calibrated from 1,284-match dataset
│   ├── players.py             # 78 players with tier/SR/absence adjustments
│   ├── team_stats.py          # Per-team batting avg + bat-first/chase win rates
│   ├── xi_scraper.py          # Auto-scrapes playing XI from Cricbuzz
│   ├── cricket_client.py      # Cricbuzz live data client (local Node server)
│   ├── cricapi_client.py      # CricAPI enrichment (toss, squad)
│   ├── weather_client.py      # Live weather for England/SA/BBL
│   └── betfair_client.py      # Betfair API wrapper
│
├── learning/
│   ├── backtester.py          # Offline backtest against cricsheet data
│   ├── historical_loader.py   # Loads 1,284-match cricsheet dataset
│   ├── drift_tracker.py       # Detects venue avg drift, auto-corrects
│   ├── recalibrator.py        # Weekly weight recalibration from trade outcomes
│   ├── trade_logger.py        # SQLite trade log
│   └── daily_report.py        # P&L and accuracy summary
│
└── database/
    ├── historical_matches.json   # SOURCE OF TRUTH — all completed matches (committed to git)
    ├── outcomes.json             # SOURCE OF TRUTH — all prediction outcomes (committed to git)
    ├── db.py                     # SQLite wrapper — init, migration, query helpers
    ├── cricket.db                # Read-cache (gitignored — rebuilt from JSON on every startup)
    ├── backtest.json             # Latest backtest run results
    └── cricsheet_cache/          # Raw cricsheet zip files (gitignored)
```

---

## Model Accuracy (1,284-match backtest — Apr 2026)

| Metric | Value |
|--------|-------|
| Score MAE | **25.7 runs** |
| Score in-range | **51.2%** |
| Win accuracy (overall) | **65.1%** |
| Win accuracy (IPL) | **62.7%** |
| Win accuracy (MLC) | **70.7%** |
| Win accuracy (The Hundred) | **67.7%** |

Win accuracy is a pre-match binary call (batting-first team wins or not) evaluated on completed matches. It beats the naive venue-only baseline of 57.5% for IPL.

---

## Key Signals Used

| Signal | Source | Impact |
|--------|--------|--------|
| Venue first-innings avg | Cricsheet 1,284 matches | Baseline ±20r |
| Venue chase win % | Cricsheet per-venue | ±8–14% win prob |
| Team bat-first / chase win rate | Cricsheet per-team | ±4–13% |
| Team-venue specific record | Cricsheet (team×venue) | ±3–7% |
| Batting Strength Score (BSS) | Auto XI + player tiers | ±12r |
| Home advantage | Cricsheet team-level | ±2–13% |
| Post-powerplay pace signal | Live score | ±15–25% (live) |
| Dew factor | Venue + time of day | ±4–8% |
| Weather (cloud/wind) | OpenWeatherMap | ±0–25r (Blast/BBL) |
| Absent player | Manual / XI scraper | ±5–20r |

---

## Environment Variables

See `.env.example` for all variables. Required for live trading:

| Variable | Required | Notes |
|----------|----------|-------|
| `CRICAPI_KEY` | For toss/squad data | Free tier sufficient |
| `BETFAIR_USERNAME/PASSWORD/APP_KEY` | For live trading | Betfair account |
| `OPENWEATHER_KEY` | Optional | Improves T20 Blast/BBL |
| `FLASK_SECRET_KEY` | Dashboard | Set to random string |

---

## Running the Backtest

```bash
# Quick test — 500 matches
python3 -m learning.backtester --max 500

# Full dataset
python3 -m learning.backtester

# Save results to database/backtest.json
python3 -m learning.backtester --save --max 500
```

---

## Database Architecture

The app uses a **dual-write, JSON-as-source-of-truth** pattern designed for AWS App Runner (stateless containers).

```
JSON files (git) ──► SQLite (runtime cache)
     ▲                      │
     │                      ▼
  every write          fast reads
  goes here          (H2H, form, calibration)
```

| File | Role | Committed? |
|------|------|-----------|
| `database/outcomes.json` | All prediction outcomes — durable store | Yes |
| `database/historical_matches.json` | All completed matches — durable store | Yes |
| `database/cricket.db` | SQLite read-cache — fast queries via index | No (gitignored) |

**How it works:**

1. **On startup** — `database/db.py` always syncs JSON → SQLite (`INSERT OR IGNORE` is idempotent, takes ~50ms for 2000 rows). No manual setup needed.
2. **On every write** — new outcomes and matches are written to **both** SQLite (so reads are fast this session) and the JSON file (so the next deploy sees them).
3. **On deploy** — App Runner starts a fresh container, JSON files are in the image (committed to git), SQLite is rebuilt automatically.

**Deploy routine** — nothing special, just `git push`:
```bash
git add database/outcomes.json database/historical_matches.json
git commit -m "sync outcomes"
git push
# App Runner picks up new JSON → rebuilds SQLite on startup ✓
```

**Why not PostgreSQL / RDS?** — At 2000–3000 rows the SQLite + JSON pattern has zero infra cost, zero connection overhead, and survives cold-start restarts cleanly. Revisit if row count exceeds ~50k or concurrent writes become a bottleneck.

---

## Data Storage Reference

Where every piece of data lives — file, format, and what updates it.

### Persistent Files (survive restarts & deploys)

| What | File | Format | Updated by |
|------|------|--------|-----------|
| All completed match results | `database/historical_matches.json` | JSON array | `database/db.py` on every match completion |
| All prediction outcomes | `database/outcomes.json` | JSON array | `learning/outcomes_bridge.py` post-match |
| Manual playing XI overrides | `database/manual_xi.json` | JSON dict keyed by match_id | Dashboard `/api/set-xi` → `data/xi_store.py` |
| Player form stats (IPL) | `database/player_stats_2026.json` | JSON dict | Manually updated each season |
| Player form stats (T20 Blast) | `database/player_stats_t20b.json` | JSON dict | Manually updated each season |
| Player match log (rolling form) | `database/player_match_log.json` | JSON dict | `data/scorecard_logger.py` after each match |
| Latest backtest run results | `database/backtest.json` | JSON | `learning/backtester.py --save` |
| 2026 IPL squad lists | `data/ipl_2026_squads.json` | JSON | Manually at squad announcement |
| 2026 T20 Blast squad lists | `data/t20_blast_2026_squads.json` | JSON | Manually at squad announcement |
| Cricsheet IPL ball-by-ball | `data/cricsheet/ipl_json/` | JSON (one per match) | Manually downloaded from cricsheet.org |

---

### SQLite Tables (runtime cache — rebuilt from JSON on startup)

**File: `database/cricket.db`** — historical data read-cache

| Table | What's stored | Primary key |
|-------|--------------|-------------|
| `historical_matches` | venue, teams, date, 1st/2nd innings score, phase breakdown (PP/mid/death runs+wickets) | `match_id` |
| `outcomes` | locked prediction, calibrated prob, entry odds, market odds, winner, correct (0/1), rain flag | `match_id` (UNIQUE) |

---

**File: `database/trades.db`** — live trading log & learning state

| Table | What's stored | Updated by |
|-------|--------------|-----------|
| `trades` | Every signal fired: league, venue, teams, signal type, direction, market line, odds, stake, edge%, confidence, trigger variables (JSON), projection low/mid/high, live state at signal time, actual final score, outcome (WIN/LOSS/VOID), P&L, projection gap | `learning/trade_logger.py` |
| `variable_weights` | Trigger variable name → weight (starts 1.0), accuracy %, trade count | `learning/recalibrator.py` every 10+ trades |
| `venue_calibration` | venue_key, original_avg, adjusted_avg, last_calibrated, sample_size, avg_projection_gap | `learning/drift_tracker.py` every completed match |
| `discovered_patterns` | Trigger variable combinations (JSON), win_rate, sample_size, active flag | `learning/pattern_discovery.py` at 1000+ trades |
| `hedge_bets` | Per-hedge: match_id, over, line, direction, stake, odds, projection_mid, confidence, settlement outcome | `live_hedger.py` |

---

### In-Code Static Data (hardcoded, updated manually each season)

| What | File | Variable name |
|------|------|---------------|
| ERA bias correction per league | `config.py` | `ERA_ADJUSTMENT` |
| Team name aliases (all variants) | `config.py` | `TEAM_CANONICAL_NAMES` |
| Min edge % to fire a signal | `config.py` | `EDGE_THRESHOLDS` |
| Dew chase boost per dew level | `config.py` | `DEW_CHASE_BOOST` |
| BSS runs adjustment | `config.py` | `BSS_ADJUSTMENT` |
| Home advantage per league | `config.py` | `HOME_ADVANTAGE` |
| Team-specific home edge | `config.py` | `TEAM_HOME_EDGE` |
| Team-venue win rates | `config.py` | `TEAM_VENUE_WIN_RATE` |
| T20 Blast venue chase profiles | `config.py` | `VENUE_CHASE_PROFILE` |
| 2026 current season phase avgs | `config.py` | `CURRENT_SEASON_PHASE_AVGS` |
| Multi-year phase avgs (fallback) | `config.py` | `LEAGUE_PHASE_AVERAGES` |
| Projection band half-widths | `config.py` | `PROJ_HALF_WIDTH` |
| High-variance team bonus | `config.py` | `HIGH_VAR_TEAMS` |
| Squad bowling strength | `config.py` | `TEAM_BOWLING_STRENGTH` |
| T20 Blast chase quality per team | `config.py` | `TEAM_CHASE_WIN_ADJ` |
| Kelly fraction & stake limits | `config.py` | `KELLY_FRACTION`, `MAX_STAKE_PCT_BANKROLL` |
| All venue physical properties | `data/venues.py` | `VENUE_DATABASE` |
| Venue avg, dew, chase%, pitch type | `data/venues.py` | Per-`Venue` dataclass |
| Current season batting avg + win rates | `data/team_stats.py` | `CURRENT_SEASON_STATS` |
| Historical batting avg + win rates | `data/team_stats.py` | `TEAM_STATS` |
| League batting baselines | `data/team_stats.py` | `LEAGUE_BATTING_AVG` |
| IPL 2026 outcome calibration bias | `data/team_stats.py` | `_IPL_PROB_BIAS` |
| All player tiers, adjustments, flags | `data/players.py` | `PLAYER_DATABASE` |

---

### In-Memory Only (lost on restart)

| What | Where | TTL |
|------|-------|-----|
| Live match state (scores, overs) | `dashboard/state.py` | Until next poll (30s) |
| Dashboard signals for each match | `dashboard/state.py` | Session only |
| Active hedge books | `dashboard/state.py` | Session only |
| Weather readings | `data/weather_client.py` internal cache | 10 minutes |
| XI scraper results | `data/xi_scraper.py` internal cache | 5 min (pre-match), 1 min (live) |
| Computed season stats from DB | `data/team_stats.py` `_season_cache` | 10 minutes |
| Trained ML model | `learning/ml_projection.py` | Session only (re-trains at startup if 500+ trades) |

---

### Data Flow Summary

```
Cricbuzz Node server (port 8000)
      │ live scores (in-memory)
      ▼
live_trader.py
      │
      ├─ weather_client.py ──────────────────── in-memory cache (10 min)
      ├─ xi_scraper.py ──────────────────────── manual_xi.json (persistent)
      │     └─ squad_loader.py ─────────────── ipl/t20b_2026_squads.json
      │
      ├─ projection_engine.py
      │     ├─ config.py ────────────────────── hardcoded constants
      │     ├─ venues.py ────────────────────── hardcoded + drift_tracker adjusts at runtime
      │     ├─ team_stats.py ─────────────────── CURRENT_SEASON_STATS (hardcoded) + cricket.db (dynamic)
      │     └─ players.py ────────────────────── hardcoded PLAYER_DATABASE
      │
      ├─ signal_generator.py ─────────────────── in-memory Signal objects
      ├─ risk_engine.py ──────────────────────── in-memory StakeRecommendation
      │
      ├─ trade_logger.py ─────────────────────── trades.db → trades table (persistent)
      ├─ live_hedger.py ──────────────────────── trades.db → hedge_bets table (persistent)
      │
      └─ dashboard/state.py ──────────────────── in-memory only

Post-match:
      outcomes_bridge.py ────────────────────── outcomes.json + cricket.db outcomes table
      drift_tracker.py ──────────────────────── trades.db venue_calibration table
      recalibrator.py ───────────────────────── trades.db variable_weights table
      scorecard_logger.py ───────────────────── player_match_log.json
```

---

## License

Private — Ballers Analytics internal tooling.
