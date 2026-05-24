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

## License

Private — Ballers Analytics internal tooling.
