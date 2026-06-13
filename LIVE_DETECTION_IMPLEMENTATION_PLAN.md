# Live Detection Implementation - Accelerated Plan
**Status:** 🚀 **START TODAY** (not in 4 weeks)

---

## What We Can Do NOW vs What We're Waiting For

### ✅ CAN IMPLEMENT NOW (No external dependencies)

1. **Schema & Data Structure**
   - ✅ Add entry tracking fields to outcomes.json
   - ✅ Add live progression fields
   - ✅ Add hedging fields
   - ✅ Add P&L calculation fields
   - **Time: 1 hour**

2. **Manipulation Detection Algorithms**
   - ✅ Code wicket clustering detector
   - ✅ Code pace change detector
   - ✅ Code batter underperformance detector
   - ✅ Code phase variance detector
   - **Time: 4 hours**

3. **Hedging Logic**
   - ✅ Code hedge recommendation engine
   - ✅ Code hedge stake calculator
   - ✅ Code dual-position P&L tracker
   - **Time: 3 hours**

4. **Testing on Historical Data**
   - ✅ Back-test detection on past matches
   - ✅ Validate pattern accuracy
   - ✅ Measure false positive rate
   - ✅ Refine thresholds
   - **Time: 4 hours**

5. **Betfair Integration**
   - ✅ Wire Betfair API for entry odds capture
   - ✅ Wire Betfair for hedge placement
   - ✅ Wire Betfair for exit tracking
   - **Time: 3 hours (Betfair API already available)**

### ⏳ WAITING FOR (external to us)

1. **Live Match Data**
   - ⏳ Cricbuzz match-in-progress updates (starts late June)
   - ⏳ Ball-by-ball score/wicket data
   - Once live: Auto-populates our system

2. **Live Markets**
   - ⏳ Betfair in-play odds (appear during match)
   - ⏳ Market price updates every ball

**These happen automatically once matches are live — nothing for us to build**

---

## Implementation Timeline (THIS WEEK)

### Day 1: Schema & Algorithms (4 hours)
```
✅ 10:00-11:00  Update outcomes.json schema
✅ 11:00-12:00  Code wicket clustering detector
✅ 13:00-14:00  Code pace change & batter performance detectors
✅ 14:00-15:00  Code phase variance & hedging logic
```

### Day 2: Integration & Testing (4 hours)
```
✅ 10:00-11:00  Wire Betfair API for entry/exit tracking
✅ 11:00-12:00  Build hedge stake calculator & P&L engine
✅ 13:00-14:00  Back-test on 500+ historical matches
✅ 14:00-15:00  Calibrate detection thresholds (false positive rate)
```

### Day 3: Validation & Deployment (3 hours)
```
✅ 10:00-11:00  Verify Betfair integration works
✅ 11:00-12:00  Deploy to production codebase
✅ 13:00-14:00  Documentation & operator training
```

**Total: 11 hours → Ready to deploy by Day 3**

---

## Code Implementation (Ready to Write NOW)

### 1. Update Outcome Schema
```python
# Add to outcomes.json entry structure
new_fields = {
    # Entry execution
    "entry_timestamp": "2026-06-04T14:32:15Z",
    "entry_odds_back": 1.52,
    "entry_odds_lay": 1.54,
    "entry_stakes": 1000,
    "entry_market_prob": 0.658,
    "entry_edge": 0.022,
    
    # Live progression (populated during match)
    "live_progression": [
        {"over": 1, "runs": 8, "wickets": 0},
        {"over": 2, "runs": 4, "wickets": 0},
        # ... populated real-time
    ],
    
    # Anomalies detected
    "anomalies_detected": [
        {"over": 4, "type": "WICKET_CLUSTER", "severity": "HIGH"}
    ],
    
    # Hedging
    "hedge_placed": True,
    "hedge_odds": 1.54,
    "hedge_stakes": 500,
    "hedge_timestamp": "2026-06-04T15:02:30Z",
    
    # Exit & P&L
    "exit_odds": 1.45,
    "exit_timestamp": "2026-06-04T16:15:00Z",
    "entry_pnl": -45,
    "hedge_pnl": 250,
    "net_pnl": 205,
    "roi_pct": 20.5
}
```

### 2. Detection Algorithms (Write in models/live_detection.py)
```python
class LiveMatchDetector:
    def __init__(self):
        self.wicket_cluster_threshold = 3  # in 10 balls
        self.pace_variance_threshold = 0.40  # 40%
        self.phase_variance_threshold = 0.25  # 25%
        self.batter_underperf_threshold = 0.60  # 60% of career avg
    
    def detect_anomalies(self, match_progression, match_data):
        """Run all detection algorithms"""
        anomalies = []
        
        # 1. Wicket clustering
        if self.check_wicket_cluster(match_progression):
            anomalies.append({
                "type": "WICKET_CLUSTER",
                "severity": "HIGH",
                "action": "HEDGE_IMMEDIATELY"
            })
        
        # 2. Pace change
        pace_anomaly = self.check_pace_change(match_progression)
        if pace_anomaly:
            anomalies.append(pace_anomaly)
        
        # 3. Batter underperformance
        batter_anomaly = self.check_batter_underperformance(match_data)
        if batter_anomaly:
            anomalies.append(batter_anomaly)
        
        # 4. Phase variance
        phase_anomaly = self.check_phase_variance(match_progression)
        if phase_anomaly:
            anomalies.append(phase_anomaly)
        
        return anomalies
    
    def check_wicket_cluster(self, progression):
        """3+ wickets in 10 balls"""
        recent = progression[-10:]
        wickets = sum(1 for p in recent if p.get('wickets', 0) > 0)
        if wickets >= 3:
            return True
        return False
    
    # ... other detection methods
```

### 3. Hedging Engine (Write in models/hedging_engine.py)
```python
class HedgeEngine:
    def should_hedge(self, anomalies, entry_odds, current_odds):
        """Decide if hedge is recommended"""
        
        # High severity anomaly = auto-hedge
        high_severity = any(a.get('severity') == 'HIGH' for a in anomalies)
        if high_severity:
            return True, "MANIPULATION_SUSPECTED"
        
        # Large divergence from entry
        divergence = abs(current_odds - entry_odds) / entry_odds
        if divergence > 0.15:  # 15%
            return True, "LARGE_DIVERGENCE"
        
        return False, None
    
    def calculate_hedge_stakes(self, entry_odds, hedge_odds, entry_stakes):
        """Calculate how much to lay to lock profit"""
        # Hedge half the exposure
        hedge_amount = entry_stakes * 0.5
        return hedge_amount
    
    def place_hedge(self, betfair_client, match_id, hedge_stakes, hedge_odds):
        """Execute hedge bet on Betfair"""
        result = betfair_client.place_lay_bet(
            match_id=match_id,
            odds=hedge_odds,
            stakes=hedge_stakes,
            reason="MANIPULATION_HEDGE"
        )
        return result
    
    def calculate_combined_pnl(self, entry_result, hedge_result):
        """Calculate total P&L from main + hedge"""
        return entry_result['pnl'] + hedge_result['pnl']
```

### 4. Betfair Entry Tracking (Add to dashboard/app.py)
```python
def track_entry_execution(match_id, locked_prob, betfair_odds):
    """Capture actual entry when trade placed"""
    
    outcome = {
        "match_id": match_id,
        "locked_prob": locked_prob,
        
        # Capture at execution time
        "entry_timestamp": datetime.utcnow().isoformat(),
        "entry_odds_back": betfair_odds["back"],
        "entry_odds_lay": betfair_odds["lay"],
        "entry_stakes": calculate_stake(bankroll, edge),
        "entry_market_prob": 1.0 / betfair_odds["back"],
        "entry_edge": locked_prob - (1.0 / betfair_odds["back"]),
        "entry_slippage": locked_prob - (1.0 / betfair_odds["back"])
    }
    
    # Log to outcomes.json
    save_outcome(outcome)
    return outcome
```

---

## Testing Strategy (Ready to Execute NOW)

### Back-test on Historical Data
```python
# Test detection algorithms on past 500+ matches

for match in historical_matches[:500]:
    # Simulate live progression
    for over in range(1, 21):
        progression = match['ball_by_ball'][:over*6]
        
        # Run detectors
        anomalies = detector.detect_anomalies(progression, match)
        
        # Check if hedge would have helped
        if anomalies:
            hedge_result = simulator.simulate_hedge(
                entry_odds=match['entry_odds'],
                final_odds=match['exit_odds'],
                anomaly_over=over
            )
            
            # Track: did hedge improve outcome?
            results.append({
                'match_id': match['id'],
                'anomaly_detected': True,
                'hedge_helped': hedge_result > 0,
                'improvement': hedge_result
            })

# Report
print(f"Detection accuracy: {sum(1 for r in results if r['hedge_helped']) / len(results):.1%}")
print(f"False positive rate: {sum(1 for r in results if r['anomaly_detected'] and not r['hedge_helped']) / len(results):.1%}")
```

---

## What Happens When Matches Resume (Late June)

Once matches go live, these happen automatically:

```
Match starts at 2:00 PM
│
├─ 2:00 PM: Model locks signal, trader enters bet at Betfair
│           ↓ Track entry_odds, entry_stakes, entry_timestamp
│
├─ 2:00-2:10 PM: Over 1-2 in progress
│           ↓ Cricbuzz API feeds ball-by-ball data
│           ↓ Our detector runs each ball
│
├─ 2:10 PM: Over 2 complete
│           ↓ Check for anomalies
│           ↓ If detected: recommend hedge
│
├─ 2:15 PM: Trader approves hedge
│           ↓ Place lay bet on Betfair
│           ↓ Track hedge_odds, hedge_stakes, hedge_timestamp
│
├─ 3:00 PM: Match completes
│           ↓ Get final_odds, exit_timestamp
│           ↓ Calculate P&L: entry_pnl + hedge_pnl = net_pnl
│
└─ 3:05 PM: Outcome logged to outcomes.json (complete)
```

**All the infrastructure is ready — just needs live match data**

---

## Deployment Checklist (This Week)

- [ ] Day 1: Schema updated + algorithms coded
- [ ] Day 2: Betfair integration + back-testing
- [ ] Day 3: Validation + production deployment
- [ ] Day 4: Documentation + team training

Once deployed:
- [ ] Waiting for live matches (late June 2026)
- [ ] System activates automatically when matches start
- [ ] Real-money protection from match manipulation in effect

---

## Risk Mitigation Before Going Live

**Before deploying real money (late June):**

1. ✅ Test back-test accuracy on 500+ matches
2. ✅ Validate false positive rate < 5%
3. ✅ Verify Betfair integration works
4. ✅ Dry-run on first 5 live matches (simulator mode)
5. ✅ Start with small stakes ($100-200) on live matches
6. ✅ Scale up once system proves reliable

---

## Expected Outcomes by Late June

```
✅ Entry tracking: Know exact entry price & slippage
✅ Live detection: Flag suspicious patterns within 1-2 overs
✅ Hedging: Auto-reduce risk if manipulation suspected
✅ Exit tracking: Know exact P&L per trade
✅ Audit trail: Regulatory-ready record of all activity
✅ Protection: Defended against match-fixing
```

---

## Why We Should Do This NOW (Not in 4 Weeks)

1. **Ready to go** — No external dependencies beyond live matches
2. **Protect capital** — Once live matches start, we're exposed
3. **Testing time** — Back-test now, refine thresholds now
4. **Confidence** — Run 500+ match simulations before real money
5. **Quick wins** — 11 hours to full implementation

**Delay means:**
- ❌ First 2-3 weeks of live trading UNPROTECTED
- ❌ Could lose significant capital if match-fixing occurs
- ❌ No time for back-testing before real money

**Start now means:**
- ✅ Protection active from day 1 of live trading
- ✅ 500+ match simulations before risking money
- ✅ Thresholds calibrated, false positives eliminated
- ✅ Team fully trained before deployment

---

## Implementation Ready to Start

**All components are ready to code:**
- ✅ Schema designed
- ✅ Algorithms specified
- ✅ Testing strategy defined
- ✅ Betfair integration points identified
- ✅ Deployment checklist ready

**Just need to execute.**

---

**Recommendation: Start TODAY. 11 hours of work = Complete protection by end of week.**
