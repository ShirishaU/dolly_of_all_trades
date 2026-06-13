# Technical Action Items — Cricket Model Recovery Plan

**Generated:** June 13, 2026  
**Priority:** CRITICAL (blocks trading)  
**Target completion:** June 25, 2026

---

## TIER 1: BLOCKING ISSUES (Do First)

### 1.1 Fix Data Labeling Bug — 815 Unlabeled Outcomes

**File:** `database/outcomes.json`  
**Issue:** 815 outcomes have `league: ""` (empty string)  
**Root cause:** Appears to be historical IPL matches logged without league field populated  
**Impact:** Cannot validate scenarios, cannot process market data, corrupts 49% of dataset  

**Action:**
```python
# 1. Inspect sample records
python3 -c "
import json
with open('database/outcomes.json') as f:
    outcomes = json.load(f)
empty = [o for o in outcomes if o.get('league', '') == '']
print(f'Found {len(empty)} with empty league')
for o in empty[:5]:
    print(f\"  - {o['title']}\")
"

# 2. Backfill league="IPL" for all empty-league records
# Create a script: scripts/backfill_league_labels.py
python3 << 'EOF'
import json
with open('database/outcomes.json') as f:
    outcomes = json.load(f)

updated = 0
for o in outcomes:
    if o.get('league', '') == '':
        o['league'] = 'IPL'  # All empty-league records appear to be IPL
        updated += 1

print(f"Updated {updated} records")
with open('database/outcomes.json', 'w') as f:
    json.dump(outcomes, f, indent=2)
EOF

# 3. Verify in git
git diff database/outcomes.json | head -50

# 4. Commit
git add database/outcomes.json
git commit -m "Backfill missing league labels: 815 unlabeled IPL outcomes"
```

**Success criteria:** No outcomes with `league: ""`  
**Deadline:** June 15  
**Owner:** Shirisha

---

### 1.2 Reconnect Market Data Pipeline

**Files involved:**
- `data/betfair_client.py` — Betfair API integration
- `dashboard/app.py` — _fetch_live_exchange_odds() function
- `.env` — Betfair credentials

**Issue:** `market_prob` is NULL on ALL 1,333 predictions  
**Evidence:**
```
trader.log shows 10+ days of "No live matches — waiting 30s..."
No trade entries recorded (entry_back, entry_lay all NULL)
```

**Action:**
```bash
# 1. Check Betfair credentials in .env
cat .env | grep -i betfair

# 2. Test Betfair API connectivity
python3 << 'EOF'
from data.betfair_client import is_configured, _login
print(f"Configured: {is_configured()}")
if is_configured():
    print(f"Login: {_login()}")
EOF

# 3. If login fails, check credentials in .env
# - BETFAIR_USERNAME
# - BETFAIR_PASSWORD
# - BETFAIR_API_KEY

# 4. Test odds fetching for a recent match
python3 << 'EOF'
from data.betfair_client import get_match_odds
# Use a recent IPL/T20 Blast match
result = get_match_odds("Gujarat Titans vs Mumbai Indians")
print(result)
EOF

# 5. If still failing, check Betfair API status
# https://api.betfair.com/exchange/betting/docs
```

**Success criteria:** `market_prob` populated on new outcomes  
**Deadline:** June 15  
**Owner:** Shirisha  
**Notes:** May require Betfair login refresh or API key renewal

---

### 1.3 Clean Database — Deduplication Check

**File:** `database/outcomes.json`  
**Issue:** Potential duplicate match_ids  
**Rule:** "Always use earliest logged_at per match_id"

**Action:**
```python
# Check for duplicates
python3 << 'EOF'
import json
from collections import Counter
with open('database/outcomes.json') as f:
    outcomes = json.load(f)

match_ids = [o['match_id'] for o in outcomes]
counts = Counter(match_ids)
dupes = {m: c for m, c in counts.items() if c > 1}

if dupes:
    print(f"Found {len(dupes)} duplicate match_ids:")
    for m, c in sorted(dupes.items())[:10]:
        print(f"  match_id {m}: {c} occurrences")
    
    # Group by match_id and keep earliest
    by_id = {}
    for o in outcomes:
        mid = o['match_id']
        if mid not in by_id:
            by_id[mid] = o
        else:
            # Keep earliest logged_at
            if o['logged_at'] < by_id[mid]['logged_at']:
                by_id[mid] = o
    
    # Write deduplicated version
    deduped = list(by_id.values())
    print(f"Deduplicating: {len(outcomes)} → {len(deduped)} records")
    
    with open('database/outcomes.json', 'w') as f:
        json.dump(deduped, f, indent=2)
else:
    print("No duplicates found ✓")
EOF
```

**Success criteria:** No duplicate match_ids in outcomes.json  
**Deadline:** June 15  
**Owner:** Shirisha

---

## TIER 2: FUNCTIONALITY GAPS (Week 2)

### 2.1 Complete T20 Mumbai Calibration

**Status:** "Deferred until after June 13 final" — deadline has passed  
**File:** `config.py`  
**Missing parameters:** 3

| Parameter | File | Current Status | What it does |
|-----------|------|--------|---|
| `TEAM_HOME_EDGE` | config.py | Missing | Home team bonus per venue (Mumbai) |
| `TEAM_BOWLING_STRENGTH` | config.py | Missing | Per-team bowling quality adjustment |
| `TEAM_CHASE_WIN_ADJ` | config.py | Missing | Chasing team win rate adjustment |

**Formula (from memory):**
```python
# TEAM_CHASE_WIN_ADJ
adj ≈ 40% of (actual_chs_w - 0.50), capped ±0.10
Source: TEAM_STATS[team]["chs_w"] once n_chs >= 8

# TEAM_HOME_EDGE
# Needs home vs away game split from fixture schedule

# TEAM_BOWLING_STRENGTH
# From player roles in T20_MUMBAI_2026_PLAYERS after season
```

**Action:**
```python
# 1. Check current T20 Mumbai match data
python3 << 'EOF'
import json
with open('database/player_match_log.json') as f:
    matches = json.load(f)

t20m = [m for m in matches if m.get('league') == 'T20_MUMBAI']
print(f"T20 Mumbai matches: {len(t20m)}")

# Group by team
from collections import defaultdict
by_team = defaultdict(list)
for m in t20m:
    for team in [m.get('batting_team'), m.get('bowling_team')]:
        if team:
            by_team[team].append(m)

for team in sorted(by_team.keys()):
    print(f"  {team}: {len(by_team[team])} matches")
EOF

# 2. Compute team-level chase stats
# TEAM_STATS[team]["chs_w"] = wins when chasing / games when chasing
# Only compute if n_chs >= 8

# 3. Add to config.py
# TEAM_HOME_EDGE = {
#     "Aakash Tigers MWS": 0.02,
#     ...
# }
# TEAM_CHASE_WIN_ADJ = {
#     "Aakash Tigers MWS": 0.05,
#     ...
# }

# 4. Test on outcomes
python3 << 'EOF'
from models.projection_engine import calculate_projection
# Test 1-2 T20 Mumbai matches to verify adjustments applied
EOF
```

**Success criteria:**
- `TEAM_HOME_EDGE` populated for all 8 MCA teams
- `TEAM_CHASE_WIN_ADJ` populated for all 8 MCA teams
- T20 Mumbai skip rate drops from 89% to <10%

**Deadline:** June 18  
**Owner:** Shirisha

---

### 2.2 Debug ILT20 Underperformance (58.8% accuracy)

**File:** `models/projection_engine.py` (or `data/venues.py`)  
**Issue:** Only 58.8% accuracy across 102 matches (below 60% trading viability)  
**Hypothesis:**
- Weather integration missing for Oman conditions (desert heat, humidity)
- Venue calibration incomplete (limited historical data for Oman/UAE)
- Player strength data may be incomplete

**Action:**
```bash
# 1. Extract ILT20 outcomes
python3 << 'EOF'
import json
from datetime import datetime

with open('database/outcomes.json') as f:
    outcomes = json.load(f)

ilt20 = [o for o in outcomes if o.get('league') == 'ILT20']
correct = sum(1 for o in ilt20 if o.get('correct'))
accuracy = correct / len(ilt20) * 100

print(f"ILT20 accuracy: {correct}/{len(ilt20)} = {accuracy:.1f}%")

# Breakdown by venue
by_venue = {}
for o in ilt20:
    venue = o.get('title', '').split(' vs ')[0].split('(')[-1].replace(')', '')  # rough extract
    if venue not in by_venue:
        by_venue[venue] = {'total': 0, 'correct': 0}
    by_venue[venue]['total'] += 1
    if o.get('correct'):
        by_venue[venue]['correct'] += 1

print("\nBreakdown by venue:")
for v in sorted(by_venue.keys()):
    stats = by_venue[v]
    acc = stats['correct'] / stats['total'] * 100
    print(f"  {v}: {acc:.1f}% ({stats['correct']}/{stats['total']})")
EOF

# 2. Compare vs IPL venues in Oman/UAE
# Sharjah, Abudhabi, Muscat likely used for ILT20
# Check if they're calibrated in data/venues.py

python3 -c "
from data.venues import get_venue
for v in ['sharjah', 'abudhabi', 'muscat']:
    venue = get_venue(v)
    print(f'{v}: {venue}')
"

# 3. Check weather integration
grep -n "ILT20" models/projection_engine.py data/weather_client.py

# 4. If weather is missing:
# Add ILT20 to WEATHER_SENSITIVE_LEAGUES in data/weather_client.py
# and implement get_weather_adjustment() for desert conditions
EOF
```

**Success criteria:** ILT20 accuracy improves to 62%+ or volume reduced  
**Deadline:** June 18  
**Owner:** Shirisha  
**Notes:** May need to add Oman/UAE weather API or calibrate different venue pars

---

### 2.3 Restart Live Data Collection

**Files:**
- `live_trader.py`
- `data/cricket_client.py` (Cricbuzz live data)

**Issue:** Data stale since June 4 (9 days old)  
**Evidence:** trader.log shows idle polling only

**Action:**
```bash
# 1. Verify Cricbuzz server is running (should be on port 8000)
curl -s http://localhost:8000/matches | jq .

# 2. If not running, start it:
cd ~/PyCharmMiscProject/cricbuzz-live-master
npm start &  # Run in background

# 3. Test live trader
python3 live_trader.py

# 4. Verify data is being collected
# Check logs:
tail -20 logs/trader.log

# 5. Run a backtest to verify recent data
python3 learning/backtester.py --recent
```

**Success criteria:** Live trader collects current match data daily  
**Deadline:** June 18  
**Owner:** Shirisha

---

## TIER 3: OPTIMIZATION (Week 3)

### 3.1 Activate Weekly Recalibrator

**File:** `learning/recalibrator.py`  
**Issue:** `calibrated_prob` is NULL on ALL outcomes  
**Root cause:** Recalibrator requires 5+ trades to activate

**Action:**
```bash
# 1. Once market integration complete, run trader to collect 5+ trade outcomes

# 2. Activate recalibrator
python3 << 'EOF'
from learning.recalibrator import recalibrate_weights
# This should now run and update calibrated_prob
recalibrate_weights()
EOF

# 3. Verify calibrated_prob is populated
python3 << 'EOF'
import json
with open('database/outcomes.json') as f:
    outcomes = json.load(f)
with_cal = sum(1 for o in outcomes if o.get('calibrated_prob') is not None)
print(f"Outcomes with calibrated_prob: {with_cal}/{len(outcomes)}")
EOF
```

**Success criteria:** calibrated_prob populated after each trade  
**Deadline:** June 25  
**Owner:** Shirisha

---

### 3.2 Add Weather Integration for ILT20 & CPL

**Files:** `data/weather_client.py`  
**Issue:** No weather adjustments for ILT20 (Oman) or CPL (Caribbean)  

**Action:**
```python
# In data/weather_client.py, add:

WEATHER_SENSITIVE_LEAGUES = {
    ...,
    "ILT20",      # Desert conditions matter in Oman
    "CPL",        # Humidity matters in Caribbean
}

def get_weather_adjustment(match: MatchData) -> tuple[int, str]:
    ...
    
    if match.league == "ILT20":
        # Oman desert heat, low humidity swing
        if temp > 40:  # extremely hot
            return -8, f"Extreme heat ({temp}°C): -8 runs"
        if temp > 35:
            return -4, f"Hot conditions ({temp}°C): -4 runs"
        return 0, "Normal Oman conditions"
    
    if match.league == "CPL":
        # Caribbean humidity aids swing
        if humidity > 80:
            return -12, f"High humidity ({humidity}%): -12 runs"
        if humidity > 70:
            return -6, f"Moderate humidity ({humidity}%): -6 runs"
        return 0, "Normal Caribbean conditions"
```

**Success criteria:** Weather adjustments applied to ILT20 & CPL predictions  
**Deadline:** June 25  
**Owner:** Shirisha

---

## Timeline Summary

| Date | Tier | Items | Owner |
|------|------|-------|-------|
| **Jun 15** | 1 | Backfill league labels, reconnect Betfair, dedup check | Shirisha |
| **Jun 18** | 2 | T20 Mumbai calibration, ILT20 debug, data restart | Shirisha |
| **Jun 25** | 3 | Activate recalibrator, weather integration, resume trading | Shirisha |

**Gate:** Do NOT resume live trading until June 15 blockers are fixed.

---

## Testing Checklist

After each tier:

```bash
# Tier 1 completion
python3 << 'EOF'
import json
with open('database/outcomes.json') as f:
    outcomes = json.load(f)
empty = sum(1 for o in outcomes if o.get('league', '') == '')
print(f"Empty league records: {empty}")
no_market = sum(1 for o in outcomes if o.get('market_prob') is None and o.get('league'))
print(f"Records missing market_prob: {no_market}")
print(f"✓ Pass if both = 0")
EOF

# Tier 2 completion
python3 << 'EOF'
from models.projection_engine import calculate_projection, MatchData
m = MatchData(league="T20_MUMBAI", venue_key="wankhede_t20m", ...)
proj = calculate_projection(m)
print(f"T20 Mumbai projection works: {proj}")
print(f"✓ Pass if no errors")
EOF

# Tier 3 completion
python3 << 'EOF'
import json
with open('database/outcomes.json') as f:
    outcomes = json.load(f)
with_cal = sum(1 for o in outcomes if o.get('calibrated_prob') is not None)
print(f"Calibrated outcomes: {with_cal}/{len(outcomes)}")
print(f"✓ Pass if > 50")
EOF
```

---

## Success Metrics

| Metric | Current | Target |
|--------|---------|--------|
| Dataset cleanliness | 49% corrupt | 100% clean |
| Market data coverage | 0% | 100% |
| T20 Mumbai skip rate | 89% | <10% |
| ILT20 accuracy | 58.8% | 62%+ |
| IPL/PSL accuracy | 62.3% | 65%+ |
| Data freshness | 9 days old | Daily |
| Live trading status | **STALLED** | **ACTIVE** |

---

## Sign-off

Once all three tiers complete by June 25, model is safe for deployment with real capital.

Until then: **TRADING SUSPENDED** ⛔
