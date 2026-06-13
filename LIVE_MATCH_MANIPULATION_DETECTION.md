# Live Match Manipulation Detection & Hedging System
**Date:** June 14, 2026  
**Status:** 🚨 **CRITICAL GAPS IDENTIFIED** — System not yet implemented

---

## Executive Summary

Current system is **blind to in-match manipulation** because:

1. ❌ **99.8% of signals locked pre-match** (no during-match entry data)
2. ❌ **0.1% entry odds captured** (cannot track execution quality)
3. ❌ **0% live match progression tracked** (cannot detect suspicious patterns)
4. ❌ **No hedging logic implemented** (cannot reduce risk if manipulation suspected)
5. ❌ **No exit tracking** (cannot measure actual P&L)

---

## Critical Gaps Detailed

### Gap 1: Entry Point Not Tracked ❌

**Current:**
```json
{
  "locked_prob": 0.68,           // Model's conviction
  "locked_at_over": 0.4,         // When signal locked (mostly pre-match)
  "entry_back": null,            // WHERE DID WE ACTUALLY TRADE?
  "entry_odds": null,            // AT WHAT PRICE?
  "entry_stakes": null,          // HOW MUCH DID WE BET?
  "entry_timestamp": null        // WHAT TIME WAS BET PLACED?
}
```

**Problem:** Cannot answer:
- Did we get the odds we wanted? (execution slippage)
- Did we place the bet before or after toss? (timing matters)
- How much money was at risk? (stake management)
- What was our actual edge at entry? (vs model's theoretical edge)

**Impact:** Cannot assess:
- Trading quality (price improvement or slippage)
- Risk exposure progression
- Whether odds moved between signal and entry (manipulation signal?)

---

### Gap 2: Live Match Progression Not Captured ❌

**Missing Data During Match:**

```
NEEDED: Ball-by-ball tracking
├── Score by over: [0, 12, 28, 45, 62, 78, ...]
├── Wickets by over: [0, 0, 1, 1, 2, 3, ...]
├── Run rate progression: expected vs actual
├── Wicket timing: when did they fall?
├── Phase completion: when did PP end?
└── Phase performance: runs/wickets per phase

CURRENT: All NULL (0% captured)
```

**What We Cannot Detect Without This:**

| Manipulation Type | Detection Method | Current Status |
|-------------------|-----------------|--------|
| **Artificial collapse** | 3+ wickets in 10 balls vs expected | ❌ Cannot detect |
| **Match-fixing pause** | Sudden 0-run overs (bowling tie-up) | ❌ Cannot detect |
| **Batter underperformance** | SR 30% below career average | ❌ Cannot detect |
| **Keeper conspiracy** | Unusual bowling changes | ❌ Cannot detect |
| **Pace change** | Sudden acceleration/deceleration vs trend | ❌ Cannot detect |
| **Pitch anomaly** | Score jumps/collapses mid-match | ❌ Cannot detect |

---

### Gap 3: Hedging Logic Not Implemented ❌

**Scenario: Match in Progress**

```
Over 3: Model projected 180-195 range
Actual: 12 runs after 3 overs (pace: ~80 runs total)

Current System: ❌ Does nothing
Expected: 
1. Detect large variance (80 vs 180+ expected)
2. Check if suspicious (collapse vs normal variance)
3. Offer hedge: "Lay the match winner to reduce risk"
4. Execute hedge if approved
5. Track combined P&L

Currently: No hedge, full exposure, waiting to match end
```

**Hedging Scenarios We Should Handle:**

| Scenario | Signal | Action | Outcome |
|----------|--------|--------|---------|
| **Running high** | Actual 50 runs @ over 3 | Lay some bets to lock profit | Reduced exposure |
| **Suspicious collapse** | 3 wickets @ over 4 | Lay match winner for hedge | Protected against fix |
| **Unexpected player out** | Key batter dismissed early | Recalculate + hedge if needed | Risk mitigation |
| **Weather change** | Sudden rain | Exit position if odds good | Preserve capital |

---

### Gap 4: Exit & P&L Not Tracked ❌

**Current Outcome Schema:**
```json
{
  "locked_prob": 0.68,
  "winner": "Team A",
  "correct": true,
  "entry_back": null,        // Entry odds unknown
  "exit_odds": null,         // Exit odds not recorded
  "final_pnl": null,         // Never calculated
  "hedge_executed": false,   // Hedges not tracked
  "hedge_pnl": null          // Hedge P&L not calculated
}
```

**What We Cannot Answer:**
- What was our actual P&L on this trade? (profit/loss unknown)
- Did we exit at best prices? (exit quality unknown)
- Did hedging help or hurt? (hedge effectiveness unknown)
- What's our cumulative trading return? (cannot track)

---

## Proposed Live Manipulation Detection System

### Phase 1: Entry Point Tracking

```python
# New fields to add to outcomes.json

{
  # Pre-match signals
  "signal_locked_at_over": 0.4,           # When model locked
  "signal_locked_prob": 0.68,             # Model's conviction
  
  # Entry execution (NEW)
  "entry_timestamp": "2026-06-04T14:32:15Z",  # When bet placed
  "entry_odds_back": 1.52,                    # Back odds at entry
  "entry_odds_lay": 1.54,                     # Lay odds at entry
  "entry_stakes": 1000,                       # Amount staked (INR)
  "entry_market_prob": 0.658,                 # Market's prob at entry
  "entry_edge": 0.022,                        # Actual edge at execution
  "entry_slippage": 0.005,                    # (model 0.68 vs actual 0.658)
}
```

### Phase 2: Live Match Progression Tracking

```python
# Ball-by-ball data collection

{
  "live_progression": [
    # Over 1
    {"over": 1, "runs": 8, "wickets": 0, "run_rate": 8.0},
    # Over 2
    {"over": 2, "runs": 4, "wickets": 0, "run_rate": 6.0},
    # Over 3
    {"over": 3, "runs": 12, "wickets": 1, "run_rate": 8.0},
    # ...
    # Over 6 (PP ends)
    {"over": 6, "runs": 45, "wickets": 1, "run_rate": 7.5},
  ],
  
  # Phase summaries
  "powerplay_actual": {"runs": 45, "wickets": 1},
  "powerplay_expected": {"runs": 50, "wickets": 1.2},
  
  "middle_actual": {"runs": 65, "wickets": 2},
  "middle_expected": {"runs": 62, "wickets": 2.1},
  
  "death_actual": {"runs": 68, "wickets": 3},
  "death_expected": {"runs": 65, "wickets": 2.8},
}
```

### Phase 3: Live Manipulation Detection

```python
# Real-time anomaly detection (triggered every over)

def detect_suspicious_patterns(actual_progression, expected_progression):
    """Detect red flags during match"""
    
    anomalies = []
    
    # 1. WICKET CLUSTERING
    recent_wickets = actual_progression[-10:]  # Last 10 balls
    if count_wickets(recent_wickets) >= 3:
        anomalies.append({
            "type": "WICKET_CLUSTER",
            "severity": "HIGH",
            "message": "3+ wickets in 10 balls — possible fix"
        })
    
    # 2. PACE COLLAPSE
    current_pace = get_run_rate(actual_progression[-5:])
    expected_pace = get_run_rate(expected_progression[-5:])
    if abs(current_pace - expected_pace) > expected_pace * 0.4:
        anomalies.append({
            "type": "PACE_CHANGE",
            "severity": "MEDIUM",
            "message": f"Pace change: {current_pace:.1f} vs expected {expected_pace:.1f}"
        })
    
    # 3. BATTER UNDERPERFORMANCE
    if current_batter_sr < batter_career_avg * 0.6:
        anomalies.append({
            "type": "BATTER_UNDERPERFORM",
            "severity": "MEDIUM",
            "message": f"Batter SR {batter_sr:.0f} vs career {career_avg:.0f}"
        })
    
    # 4. PHASE VARIANCE
    actual_phase_runs = get_phase_total(actual_progression)
    expected_phase_runs = get_phase_total(expected_progression)
    variance = abs(actual_phase_runs - expected_phase_runs)
    if variance > expected_phase_runs * 0.25:
        anomalies.append({
            "type": "PHASE_VARIANCE",
            "severity": "MEDIUM" if variance < 0.35 else "HIGH",
            "message": f"Phase {variance:.0f} runs off target"
        })
    
    return anomalies
```

### Phase 4: Hedging Logic

```python
def generate_hedge_recommendation(match, entry_odds, current_odds, anomalies):
    """Decide if and how to hedge position"""
    
    hedge = {
        "recommended": False,
        "type": None,
        "trigger": None,
        "hedge_odds": None,
        "suggested_stakes": None,
        "expected_outcome": None
    }
    
    # Check for high-severity anomalies
    high_severity = [a for a in anomalies if a["severity"] == "HIGH"]
    
    if high_severity:
        hedge["recommended"] = True
        hedge["trigger"] = "SUSPICIOUS_PATTERN"
        hedge["type"] = "LAY_OPPOSITE"  # Lay the team we backed
        hedge["hedge_odds"] = current_odds
        hedge["suggested_stakes"] = entry_stakes * 0.5  # 50% of original
        hedge["expected_outcome"] = "Reduce loss if match is rigged"
        return hedge
    
    # Check for large divergence from projection
    current_projection = recalculate_projection(match, actual_runs, wickets)
    variance_pct = abs(current_projection - entry_odds) / entry_odds
    
    if variance_pct > 0.15:  # 15% divergence
        hedge["recommended"] = True
        hedge["trigger"] = "LARGE_DIVERGENCE"
        hedge["type"] = "LAY_TO_LOCK_PROFIT"
        hedge["hedge_odds"] = current_odds
        hedge["suggested_stakes"] = calculate_hedge_stakes(entry_odds, current_odds, entry_stakes)
        hedge["expected_outcome"] = "Lock in profit, reduce downside"
        return hedge
    
    return hedge


def execute_hedge(hedge_recommendation, betfair_client):
    """Actually place the hedge bet"""
    
    if not hedge_recommendation["recommended"]:
        return {"status": "NO_HEDGE_NEEDED"}
    
    # Place opposite bet
    result = betfair_client.place_lay_bet(
        match_id=match["match_id"],
        odds=hedge_recommendation["hedge_odds"],
        stakes=hedge_recommendation["suggested_stakes"],
        reason=hedge_recommendation["trigger"]
    )
    
    return {
        "status": "HEDGE_PLACED",
        "hedge_odds": result["odds"],
        "hedge_stakes": result["stakes"],
        "hedge_timestamp": result["timestamp"]
    }
```

### Phase 5: Exit & P&L Tracking

```python
# Updated outcome schema with execution data

{
  # Entry
  "entry_odds": 1.52,
  "entry_stakes": 1000,
  "entry_timestamp": "2026-06-04T14:32:15Z",
  
  # Live tracking
  "live_progression": [...],
  "suspicious_patterns": [
    {"over": 4, "type": "WICKET_CLUSTER", "severity": "HIGH"}
  ],
  
  # Hedging
  "hedge_placed": True,
  "hedge_odds": 1.54,
  "hedge_stakes": 500,
  "hedge_timestamp": "2026-06-04T15:02:30Z",
  "hedge_reason": "SUSPICIOUS_PATTERN",
  
  # Exit
  "exit_odds": 1.45,
  "exit_timestamp": "2026-06-04T16:15:00Z",
  "exit_reason": "MATCH_COMPLETED",
  
  # P&L Calculation
  "entry_liability": 520,           # (1000 / 1.52)
  "exit_pnl": -45,                  # Loss on main bet
  "hedge_pnl": 250,                 # Gain on hedge
  "net_pnl": 205,                   # Total result
  "roi_pct": 20.5                   # Return on entry stakes
}
```

---

## Implementation Roadmap

### Phase 1: Data Capture (Week 1)
```
✅ Add entry fields to outcomes schema
✅ Integrate Betfair order tracking (entry_odds, timestamp)
✅ Capture live match data from Cricbuzz API
✅ Implement ball-by-ball logging
```

### Phase 2: Pattern Detection (Week 2)
```
✅ Implement wicket clustering detection
✅ Implement pace change detection
✅ Implement batter underperformance detection
✅ Real-time alert system
```

### Phase 3: Hedging Logic (Week 3)
```
✅ Hedge recommendation algorithm
✅ Betfair hedge execution
✅ Dual-position P&L tracking
✅ Exit optimization
```

### Phase 4: Deployment & Testing (Week 4)
```
✅ Live testing on simulator
✅ Real-money testing with small stakes
✅ Monitoring for false positives
✅ Production deployment
```

---

## Expected Outcomes

### Before Implementation
- Cannot detect in-match manipulation
- Cannot hedge suspicious patterns
- No execution quality tracking
- Unknown P&L per trade

### After Implementation
- **Real-time detection** of suspicious patterns (within 1-2 overs)
- **Automatic hedging** to reduce risk if manipulation suspected
- **Entry/exit tracking** to measure execution quality
- **Trade-level P&L** with hedge impact quantified
- **Audit trail** for regulatory compliance

### Risk Reduction
```
Scenario: Match-fixing detected over 4-5
Current: Full exposure, wait for end → Large loss possible
After: Hedge at 1.54 odds → Loss capped, hedge profit offsets
```

---

## Critical Success Factors

1. **Live data ingestion** — Must get ball-by-ball data in real-time
2. **Pattern accuracy** — False positives hurt ROI (over-hedging)
3. **Hedge execution speed** — Must place within 30 seconds of anomaly detection
4. **P&L clarity** — Exact tracking of both main bet and hedge outcomes
5. **Trader feedback loop** — Learn from false alarms to refine detection

---

## Conclusion

**Current system cannot defend against in-match manipulation** because it lacks:
- Entry point tracking
- Live match progression data
- Anomaly detection
- Hedging capability
- Exit tracking

**Proposed system addresses all gaps** with a 4-phase approach that detects patterns in real-time and hedges automatically.

**Timeline:** 4 weeks to full implementation and production deployment.

---

## Appendix: Detection Formulas

### Wicket Clustering
```
IF (wickets_in_last_10_balls >= 3)
  AND (expected_wickets_in_10_balls <= 1)
THEN flag HIGH severity
```

### Pace Change
```
current_run_rate = recent_runs / recent_overs
expected_rate = projected_total / 20
variance = |current_rate - expected_rate| / expected_rate
IF variance > 40% THEN flag MEDIUM severity
```

### Phase Variance
```
actual_phase_runs = sum of runs in phase
expected_phase_runs = from model projection
variance = |actual - expected| / expected
IF variance > 25% THEN flag severity based on magnitude
```

### Hedging Threshold
```
IF (suspicious_pattern_severity = HIGH)
  OR (divergence_from_entry_odds > 15%)
THEN recommend hedge
```

---

**Status: Ready for Development**

This system is critical for protecting against match manipulation during live trading. Recommend prioritizing implementation before any real-money live trading resumes.
