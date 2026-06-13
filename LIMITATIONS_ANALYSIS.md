# Cricket Prediction Model — Limitations & Issues Report
**Generated:** June 13, 2026  
**Data Period Analyzed:** May 28 - June 4, 2026 (last week available)  
**Total outcomes analyzed:** 2,160 predictions

---

## Executive Summary

The model achieves **66.4% accuracy** on clean data across major leagues (IPL, T20 Blast, CPL, etc.), but suffers from critical data quality issues, missing market integration, and league-specific underperformance. Key limitations prevent deployment readiness.

---

## 1. CRITICAL DATA QUALITY BUG 🔴

### Issue: 815 Outcomes with Missing League Labels
- **Impact:** Corrupts ~49% of historical dataset
- **Records affected:** 815 outcomes (mostly IPL matches from earlier in season)
- **Consequence:** 
  - No market data ingested for these records
  - Scenario validation blocked
  - Accuracy statistics polluted
  - Cannot attribute results to correct league

### Root Cause
These appear to be historical IPL matches logged without populating the `league` field. The JSON has:
```json
{
  "match_id": "xyz",
  "title": "Gujarat Titans vs Chennai Super Kings",
  "league": "",  // ← MISSING
  "locked_team": "Gujarat Titans",
  "locked_prob": 0.73,
  "winner": "Gujarat Titans",
  "correct": true,
  "scenario_ok": null,
  "market_prob": null
}
```

### Fix Required
**Before any further analysis:**
1. Identify which league each empty-league outcome belongs to (all appear to be IPL)
2. Backfill `league: "IPL"` for all 815 records
3. Re-run scenario validation to populate `scenario_ok` and `market_prob` fields
4. Update outcomes.json and commit

---

## 2. MODEL ACCURACY BY LEAGUE (Clean Data Only)

After filtering corrupted records, performance breakdown:

| League | N | Overall Accuracy | Entered Signals | Accuracy (entered) | Skip Rate |
|--------|---|---|---|---|---|
| **CPL** | 96 | **75.0%** ✓ | 96 | 75.0% | 0% |
| **THE_HUNDRED** | 96 | **72.9%** ✓ | 96 | 72.9% | 0% |
| **SA20** | 91 | **70.3%** ✓ | 91 | 70.3% | 0% |
| **BBL** | 115 | **69.6%** ✓ | 115 | 69.6% | 0% |
| **MLC** | 75 | **65.3%** ✓ | 75 | 65.3% | 0% |
| **IPL** | 240 | **62.5%** ⚠️ | 240 | 62.5% | 0% |
| **PSL** | 106 | **62.3%** ⚠️ | 106 | 62.3% | 0% |
| **T20_BLAST** | 415 | **67.2%** ⚠️ | 411 | 66.9% | 0.9% |
| **ILT20** | 102 | **58.8%** ❌ | 102 | 58.8% | 0% |
| **T20_MUMBAI** | 9 | **33.3%** ❌ | 1 | 100%* | 88.9% |

**Overall:** 893/1,345 correct (66.4% accuracy)

*T20_MUMBAI: Only 1 signal entered — statistically invalid sample

---

## 3. LEAGUE-SPECIFIC UNDERPERFORMANCE

### A. T20 MUMBAI — Severe Over-Filtering (88.9% skip rate)
**Problem:** 8 of 9 matches skipped from trading signals
- Only 1 prediction entered (and it was correct, but n=1 is meaningless)
- Remaining 8 filtered due to `scenario_ok=False` or missing players

**Root causes (from memory):**
- Only 10/13 T20 Mumbai parameters configured
- Missing: `TEAM_HOME_EDGE`, `TEAM_BOWLING_STRENGTH`, `TEAM_CHASE_WIN_ADJ`
- Sample size too small to compute team-level adjustments
- Data shows "deferred until after 2026 final (June 13)" — that threshold has now passed

**Impact:** Model refuses to trade T20 Mumbai despite acceptable prediction accuracy

**Action needed:** Complete T20 Mumbai calibration (home edge, bowling strength, chase adjustments)

### B. ILT20 — Lowest Overall Accuracy (58.8%)
- Only 58.8% accuracy across 102 matches
- Below the 60% minimum trading viability threshold
- No skip filtering applied (all 102 entered)

**Likely causes:**
- Unknown league dynamics not captured in model
- Player role/strength data possibly incomplete
- No dedicated venue calibration

**Action needed:** Deep dive into ILT20 underperformance — compare vs historical IPL venues

### C. IPL & PSL — Moderate Underperformance (62-63%)
- Both leagues at 62% accuracy
- Notably lower than established leagues (CPL 75%, SA20 70%)
- IPL is highest-volume league (240 matches) so regression is significant

**Possible causes:**
- Impact substitute rule (IPL) not properly weighted
- PSL mid-season player rotations not captured
- Weather integration missing for Karachi conditions

---

## 4. MISSING MARKET DATA & TRADING SIGNALS 🔴

### Critical Issue: Zero Market Integration
**All 1,333 entered predictions have:**
- `market_prob: null`
- `entry_back: null`
- `entry_lay: null`
- `entry_edge: null`

**Consequence:** 
- Cannot calculate trading edge (prediction vs market)
- Cannot determine if signal is profitable
- All trading signals are theoretical, not actionable
- Live trader unable to execute (no edge to trade on)

**Root cause:** Betfair/market data feed disconnected or never populated

**Evidence from logs:**
- `trader.log` shows 10+ days of "No live matches — waiting 30s..."
- No actual trade entries recorded
- Dashboard shows predictions but not market-derived edges

**Action required:**
1. Verify Betfair API connection status
2. Check why `market_prob` is never being set in `signal_generator.py`
3. Implement market data backfill (if API available)
4. Without this, model is predictive only, not a trading system

---

## 5. WEAK PREDICTION CONFIDENCE

### Many Predictions Cluster Near 50% (Even Odds)
- **T20 Blast:** 28.7% of predictions fall within [0.45, 0.55]
- **IPL:** 24.6% of predictions fall within [0.45, 0.55]

**What this means:**
- Model sees these matches as coin flips
- No strong conviction
- Edge is minimal even if direction is correct

**Example:**
- Prediction: Team A 51% win probability
- Actual: Team A wins
- Account shows "correct" ✓ but minimal profit (0.51 – 0.50 = 1% edge)

**Implication:** Even at 66% accuracy, profit per trade may be minimal on low-confidence matches

---

## 6. DATA STALENESS & COLLECTION GAPS

| Metric | Status |
|--------|--------|
| Latest data point | 2026-06-04 (8 days old) |
| Current date | 2026-06-13 |
| Last trader activity | Last night (polls only, no trades) |
| Data collection status | **STALLED** |

**Missing recent events:**
- T20 Blast late June matches
- Any T20 Mumbai matches after June 4
- Recent IPL/domestic formats

**Action:** Restart live data pipeline to collect current match data

---

## 7. SCENARIO VALIDATION & XI PROCESSING

### xi_absences_acknowledged Gate
From memory: "Never call a team pre-toss when scenario_diff > 0.25; wait for toss result"

**Status of XI processing:**
- Absent player detection implemented (feedback confirmed in memory)
- T20 Mumbai absent players recently added to flow
- But: outcomes show many predictions locked pre-toss (locked_at_over 0.1–0.6)

**Risk:** If toss-sensitive scenarios are predicted pre-toss with scenario_diff > 0.25, signals will be incorrect

---

## 8. CONFIDENCE CALIBRATION GAPS

### No Calibrated Probabilities on Record
- `calibrated_prob` field is `null` for ALL outcomes
- Indicates calibration recalibrator has never run or updated
- No adjustment for overconfidence/underconfidence

**Expected:** Weekly recalibrator should update `calibrated_prob` based on trade outcomes

**Status:** Not functioning (requires 5+ trades to activate per config)

---

## 9. DUPLICATE OUTCOMES RISK

### Known issue from system rules:
"Duplicate outcomes: always use earliest `logged_at` per match_id"

**Current database check needed:** Do we have duplicate match_ids?

```python
# Verify no duplicates
from collections import Counter
match_ids = [o['match_id'] for o in outcomes]
dupes = [m for m, c in Counter(match_ids).items() if c > 1]
# Found duplicates? → need deduplication logic
```

---

## 10. LEAGUE-SPECIFIC ALGORITHM GAPS

### Weather Integration Incomplete
- Implemented for: T20 Blast, The Hundred, SA20, BBL
- **Missing for:** ILT20 (plays in Oman — arid conditions), CPL (Caribbean humidity)
- **Status:** ILT20 has no cloud cover tracking

### Home Advantage Not Computed
- `TEAM_HOME_EDGE` is missing for T20 Mumbai (see section 3A)
- May be missing or placeholder for ILT20, CPL

### Venue Par Scores
- May not be calibrated for all 60+ venues
- Particularly weak for smaller domestic venues (MCA ground, regional T20s)

---

## Summary of Action Items

### Blocking Issues (Fix Before Trading)
1. **Backfill league labels** — 815 outcomes need league correction
2. **Restore market data pipeline** — Betfair integration not working
3. **Complete T20 Mumbai calibration** — 3 missing parameters
4. **Verify duplicate handling** — Check for duplicate match_ids in outcomes.json

### High Priority (Accuracy)
5. **Debug ILT20 underperformance** — 58.8% accuracy is below viability
6. **Improve IPL/PSL models** — Regression from expected 65-70%
7. **Add weather to ILT20/CPL** — Missing environmental factors
8. **Reduce weak-confidence predictions** — Too many ~50% signals

### Medium Priority (Operational)
9. **Restart live data collection** — 8 days stale
10. **Implement calibration loop** — Recalibrator not active
11. **Toss sensitivity audit** — Verify pre-toss scenario handling
12. **Duplicate deduplication** — Automated check needed

### Low Priority (Polish)
13. Document ILT20 vs CPL venue differences
14. Add player form tracking across leagues
15. Implement multi-league confidence adjustment

---

## Recommended Next Steps

1. **This week (by June 15):**
   - Fix data labeling bug (backfill 815 league labels)
   - Investigate market data pipeline failure
   - Run duplicate check and cleanup

2. **By June 18:**
   - Complete T20 Mumbai calibration
   - Debug ILT20 underperformance
   - Restart live data collection

3. **By June 25:**
   - Resume live trading with market integration
   - Activate weekly recalibrator (once 5+ trades collected)
   - Monitor accuracy per league in real-time dashboard

Without resolving these issues, deployment with real capital is not recommended.
