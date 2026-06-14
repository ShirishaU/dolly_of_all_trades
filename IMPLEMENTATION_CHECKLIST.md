# ACCURACY IMPROVEMENTS — IMPLEMENTATION CHECKLIST & TIMELINE

**Project**: Cricket Model Accuracy Fixes (3 fixes + backtesting)  
**Start Date**: 2026-06-14  
**Target Completion**: 2026-07-12 (4 weeks)  
**Owner**: [Your Name]  
**Last Updated**: 2026-06-14

---

## WEEK 1: BASELINE & SETUP (June 14-20, 2026)

### Task 1.1: Deploy Backtesting Recording
**Deadline**: June 16, 2026  
**Owner**: [Assign]  
**Definition of Done**: Backtesting framework records actual_runs vs predicted_mid for every completed match

- [ ] Integrate `BacktestingFramework()` into dashboard app.py
- [ ] Hook into match completion detection (after 20 overs or all-out)
- [ ] Test on 1 completed match to verify recording works
- [ ] Verify data written to `database/backtesting_results.jsonl`

**Sign-off**: [Name] on [Date]  
**Notes**: 
```
Backtesting entry format:
{
  "match_id": "12345",
  "predicted_mid": 165,
  "actual_runs": 158,
  "error": -7,
  "abs_error": 7,
  "confidence": 0.68,
  "league": "T20WC",
  "date": "2026-06-16"
}
```

---

### Task 1.2: Run Baseline Measurement (Current Model)
**Deadline**: Continuous until 15 matches collected (not fixed date)  
**Owner**: [Assign]  
**Definition of Done**: 15 completed women's T20 matches recorded, baseline metrics calculated

⚠️ **CRITICAL FIXTURE DEPENDENCY**: Don't set a fixed deadline before checking the women's T20 fixture calendar. At 6-7 matches/week, you need 2-3 weeks to collect 15 matches, not 6 days.

**Revised approach**:
- [ ] Check women's T20 fixture calendar for June-July 2026
- [ ] Estimate realistic completion date (likely June 20 → July 4)
- [ ] Run model on all women's T20 matches that complete (no cherry-picking)
- [ ] Enable backtesting recording for every match
- [ ] Calculate metrics once you reach 15 matches
- [ ] Document baseline values in "Baseline Results" section below

**Success Criteria**:
- ✓ 15+ matches recorded (continuous collection, not fixed date)
- ✓ RMSE calculated (expected ~25 runs)
- ✓ All metrics documented
- ✓ Sample size risk documented (if <15, note statistical caveat)

**Sample size note**: 
If you only get 8-10 matches by June 20, document it explicitly and proceed with caution — your gate decisions will have wider confidence intervals. Don't force a deadline and accept bad data.

**Sign-off**: [Name] on [Date]  
**Notes**: 
"We need to know what we're starting with before we change anything. Get real data, not rushed data."

---

### Task 1.3: Recent Form Data Source Decision
**Deadline**: June 18, 2026  
**Owner**: [Product/Tech Lead]  
**Definition of Done**: Documented decision with implementation approach

- [ ] **Review Option A vs Option B** in guide (section "Critical Decision")
- [ ] **Assess infrastructure**: Do we have a post-match job runner?
- [ ] **Make decision** and document below
- [ ] **If Option A**: Design API call wrapper (Cricbuzz fetch)
- [ ] **If Option B**: Design rolling log schema in player JSON

**Decision**: ☐ Option A (Live Fetch)  ☐ Option B (Rolling Log)  

**Rationale**: [Explain why this choice was made]

**Sign-off**: [Name] on [Date]

---

### Task 1.4: Decide Cold Start Mitigation Threshold
**Deadline**: June 18, 2026  
**Owner**: [Data/Model Lead]  
**Definition of Done**: Minimum encounters threshold documented and coded

- [ ] Review "Cold Start Mitigation" section in guide
- [ ] Set minimum encounters threshold: ___ (recommend 3)
- [ ] Set bowler-type fallback adjustments:
  - Pace bowlers: ___ runs (recommend -3)
  - Spin bowlers: ___ runs (recommend -2)
  - All-rounder: ___ runs (recommend -1)
- [ ] Document rationale

**Sign-off**: [Name] on [Date]

---

## BASELINE RESULTS (Fill in after Task 1.2)

```
BASELINE MEASUREMENT (Current Model, No Fixes)
Date: ________ to ________
Matches: ____
League: Women's T20

Results:
  RMSE: ________
  MAE: ________
  Within ±20 runs: ________%
  Within ±10 runs: ________%
  
Measurement details:
  - Total predictions: ____
  - Outliers (>50 run error): ____ matches
  - Average error magnitude: ____ runs

Recorded by: [Name]
Verified by: [Name] on [Date]
```

---

## WEEK 2: RECENT FORM INTEGRATION (June 21-27, 2026)

### Task 2.1: Build Recent Form Data Pipeline
**Deadline**: June 23, 2026  
**Owner**: [Data Engineer]  
**Definition of Done**: Recent form data available for projection engine

**If Option A (Live Fetch)**:
- [ ] Implement `extract_recent_form_live(player_name)` function
- [ ] Wrap Cricbuzz API calls with error handling & logging
- [ ] Test on 3 players, verify last 5 matches retrieved correctly
- [ ] Measure latency (should be <500ms per call)
- [ ] Cache results to avoid redundant API calls

**If Option B (Rolling Log)**:
- [ ] Design player JSON schema with `recent_matches` array
- [ ] Implement post-match update job: `update_player_recent_log(match_id)`
- [ ] Test on 1 completed match, verify players' logs updated
- [ ] Verify last 10 matches kept, older ones pruned
- [ ] Integrate job into match completion handler

**Sign-off**: [Name] on [Date]

---

### Task 2.2: Integrate Recent Form into Projection Engine
**Deadline**: June 25, 2026  
**Owner**: [Model Engineer]  
**Definition of Done**: Projection engine uses weighted SR/avg

- [ ] Locate projection engine's player stat loading code
- [ ] Add call to `RecentFormWeighting.calculate_weighted_sr()`
- [ ] Use **50/50 weighting** (not 60/40):
  ```python
  weighted_sr = RecentFormWeighting.calculate_weighted_sr(
      career_sr=player.t20_sr,
      recent_form_sr=recent_sr,
      recent_weight=0.50
  )
  ```
- [ ] Apply to all batting players in XI
- [ ] Test on dummy match: verify projections change slightly
- [ ] Enable logging to see weighting adjustments

**Sign-off**: [Name] on [Date]

---

### Task 2.3: Measure Recent Form Impact (A/B Test)
**Deadline**: Once Week 2 matches complete (dependent on fixture calendar)  
**Owner**: [Data/Model Lead]  
**Definition of Done**: 15 matches measured, improvement quantified

**⚠️ Sample variance caveat**: You're comparing 15 matches from Week 2 (with fix) against 15 matches from Week 1 (without). These are different match populations, not the same matches A/B tested. If you see a surprising result (fix made things worse), don't immediately revert — sanity check whether Week 2 happened to include harder venues, stronger opponents, or higher variance matches than Week 1.

- [ ] Run projection engine with recent form integrated on next 15 women's T20 matches
- [ ] Record all 15 predictions via backtesting framework
- [ ] Calculate metrics: RMSE, MAE, within-N
- [ ] Compare to baseline (Task 1.2)
- [ ] **Check match difficulty**: Visually inspect Week 2 matches vs Week 1 (different teams? venues? variance?)
- [ ] Document improvement in "Recent Form Results" section below

**Success Criteria**:
- ✓ RMSE improved by >0.5 runs → **ACCEPT, move to Task 2.4**
- ✓ RMSE worsened → **PAUSE, sanity check match populations before reverting**
- ✓ RMSE unchanged (<0.5) → **NEUTRAL, decide to keep/remove**

**Sign-off**: [Name] on [Date]

---

### Task 2.4: Decision Gate — Accept Recent Form?
**Deadline**: June 28, 2026  
**Owner**: [Product Lead]  
**Definition of Done**: Go/no-go decision documented

**Measurement comparison**:
```
Baseline RMSE:         ____
With Recent Form RMSE: ____
Improvement:           ____ runs
Acceptable?            ☐ YES (>0.5) ☐ NO (<0.5) ☐ NEUTRAL
```

**Decision**: Keep recent form integration?  
☐ **YES** - Proceed to Phase 3 (Bowling Matchups)  
☐ **NO** - Revert, analyze why it didn't help  
☐ **MODIFIED** - Keep but adjust weighting (document changes)

**Rationale**: [Explain decision]

**Sign-off**: [Name] on [Date]

---

## RECENT FORM RESULTS (Fill in after Task 2.3)

```
RECENT FORM MEASUREMENT (50/50 Weighting)
Date: ________ to ________
Matches: ____

Results:
  RMSE: ________  (Baseline: ____, Change: ____)
  MAE: ________  (Baseline: ____, Change: ____)
  Within ±20 runs: ________%  (Baseline: __%)
  Within ±10 runs: ________%  (Baseline: __%)

Improvement per fix formula:
  RMSE Change = (Baseline - Recent Form) = ________
  
Status: ☐ ACCEPTED (>0.5 improvement)
        ☐ REJECTED (<0.5 improvement)
        ☐ NEUTRAL (investigate)

Measured by: [Name]
Verified by: [Name] on [Date]
```

---

## WEEK 3: BOWLING MATCHUPS (June 28-July 4, 2026)

**⚠️ IMPORTANT: Parallelize build, not integration ⚠️**

**DO**: Start Tasks 3.1 & 3.2 (build/code) while Week 2 is measuring  
**DON'T**: Integrate into projection engine until Gate 2.4 passes (June 28)

This way if recent form is accepted, Week 3 is ready to measure immediately. If rejected, you've wasted code time but not calendar time.

**GATE 2.4 MUST PASS BEFORE INTEGRATING**: If recent form failed, do not activate bowling matchups in production.

Rationale: You can build code in parallel, but you can't activate fixes that haven't been validated.

### Task 3.1: Initialize Bowling Matchups Database
**Deadline**: June 30, 2026  
**Owner**: [Data Engineer]  
**Definition of Done**: `bowling_matchups.json` created with minimum threshold logic

- [ ] Create `database/bowling_matchups.json` (empty or seeded)
- [ ] Implement minimum encounters gate: `if encounters < 3: use bowler-type only`
- [ ] Define bowler-type adjustments:
  - Pace: ____ runs (recommend -3)
  - Spin: ____ runs (recommend -2)
  - All-rounder: ____ runs (recommend -1)
- [ ] Seed database with any known high-confidence matchups (if available)
- [ ] Test on dummy matchup: verify cold start fallback works

**Sign-off**: [Name] on [Date]

---

### Task 3.2: Integrate Bowling Matchups into Projection Engine
**Deadline**: July 2, 2026  
**Owner**: [Model Engineer]  
**Definition of Done**: Projection engine uses `BowlingMatchupAnalyzer`

- [ ] Locate projection engine's projection calculation code
- [ ] Add `BowlingMatchupAnalyzer()` initialization
- [ ] Call `get_bowling_adjustment()` for batting XI vs bowling XI
- [ ] Add adjustment to projected midpoint:
  ```python
  bowling_adj = analyzer.get_bowling_adjustment(batting_xi, bowling_xi)
  adjusted_mid = projected_mid + bowling_adj
  ```
- [ ] Add logging to show adjustments applied
- [ ] Test on dummy match: verify adjustments made

**Sign-off**: [Name] on [Date]

---

### Task 3.3: Setup Matchup Recording After Matches
**Deadline**: July 2, 2026  
**Owner**: [Data Engineer]  
**Definition of Done**: Actual bowler-batter performances recorded post-match

- [ ] Locate match completion handler in dashboard
- [ ] Add `BowlingMatchupAnalyzer.record_matchup()` calls
- [ ] For each bowler-batter pair in actual match:
  ```python
  analyzer.record_matchup(
      bowler=bowler_name,
      batter=batter_name,
      runs_scored=actual_runs_in_partnership,
      balls_faced=actual_balls
  )
  ```
- [ ] Call `analyzer.save()` to persist to database
- [ ] Test on 1 completed match: verify matchups recorded

**Sign-off**: [Name] on [Date]

---

### Task 3.4: Measure Bowling Matchups Impact (A/B Test)
**Deadline**: July 4, 2026  
**Owner**: [Data/Model Lead]  
**Definition of Done**: 15 matches measured, marginal improvement quantified

- [ ] Run projection engine with bowling matchups integrated on next 15 women's T20 matches
- [ ] Record all 15 predictions via backtesting framework
- [ ] Calculate metrics: RMSE, MAE, within-N
- [ ] Compare to recent form baseline (Task 2.3, not original baseline)
- [ ] Document improvement in "Bowling Matchups Results" section below

**Success Criteria**:
- ✓ RMSE improved by >0.5 runs → **ACCEPT, move to Phase 4**
- ✓ RMSE worsened → **REJECT, revert changes**
- ✓ RMSE unchanged (<0.5) → **NEUTRAL, decide to keep/remove**

**Sign-off**: [Name] on [Date]

---

### Task 3.5: Decision Gate — Accept Bowling Matchups?
**Deadline**: July 5, 2026  
**Owner**: [Product Lead]  
**Definition of Done**: Go/no-go decision documented

**Measurement comparison**:
```
Recent Form RMSE:        ____
With Bowling Matchups:   ____
Marginal Improvement:    ____ runs
Acceptable?              ☐ YES (>0.5) ☐ NO (<0.5) ☐ NEUTRAL
```

**Decision**: Keep bowling matchups integration?  
☐ **YES** - Proceed to Phase 4 (Tuning)  
☐ **NO** - Revert, continue with recent form only  
☐ **MODIFIED** - Keep but adjust threshold/adjustments

**Rationale**: [Explain decision]

**Sign-off**: [Name] on [Date]

---

## BOWLING MATCHUPS RESULTS (Fill in after Task 3.4)

```
BOWLING MATCHUPS MEASUREMENT (with cold start mitigation)
Date: ________ to ________
Matches: ____

Results:
  RMSE: ________  (Recent Form: ____, Change: ____)
  MAE: ________  (Recent Form: ____, Change: ____)
  Within ±20 runs: ________%  (Recent Form: __%)
  Within ±10 runs: ________%  (Recent Form: __%)

Cold start statistics:
  - Matchups used (>= 3 encounters): ____
  - Matchups fell back to bowler-type: ____
  - New matchups recorded this phase: ____

Status: ☐ ACCEPTED (>0.5 improvement)
        ☐ REJECTED (<0.5 improvement)
        ☐ NEUTRAL (investigate)

Measured by: [Name]
Verified by: [Name] on [Date]
```

---

## WEEK 4: TUNING & FINALIZATION (July 5-12, 2026)

### Task 4.1: Analyze Which Fixes Worked
**Deadline**: July 6, 2026  
**Owner**: [Data/Model Lead]  
**Definition of Done**: Contribution of each fix quantified

```
IMPROVEMENT ATTRIBUTION

Baseline RMSE:              ____ runs

After Recent Form:          ____ runs
  → Contribution:           ____ runs (____%)

After Bowling Matchups:     ____ runs
  → Marginal contribution:  ____ runs (____%)

Total improvement:          ____ runs (____%)
Target was:                 <18 runs
Achieved:                   ☐ YES ☐ NO (got to ____)
```

**Analysis**:
- Which fix contributed most? [Recent Form / Bowling / Both equal]
- Which had least impact? [Recent Form / Bowling / Neither]
- Any unexpected interactions? [Notes]

**Sign-off**: [Name] on [Date]

---

### Task 4.2: Tune Recent Form Weighting (If Accepted)
**Deadline**: July 8, 2026  
**Owner**: [Model Engineer]  
**Definition of Done**: Per-role weighting applied, RMSE re-measured

**Only if** recent form was accepted:

- [ ] Analyze performance by player role (if data available)
- [ ] Test adjusted weights per role:
  ```python
  ROLE_WEIGHTS = {
      "OPENER_AGGRESSIVE": 0.65,  # More recent form
      "FINISHER": 0.45,            # More career stability
      "MIDDLE_ORDER": 0.50,        # Balanced
  }
  ```
- [ ] Run 5 test matches, measure RMSE impact
- [ ] Keep if improves, revert to 50/50 if worse
- [ ] Document final weights used

**Sign-off**: [Name] on [Date]

---

### Task 4.3: Validate Cold Start Threshold (If Accepted)
**Deadline**: July 8, 2026  
**Owner**: [Data Engineer]  
**Definition of Done**: Minimum encounters threshold validated

**Only if** bowling matchups were accepted:

- [ ] Analyze which threshold (3, 4, 5?) gave best RMSE
- [ ] Check how many matchups fell back to bowler-type adjustment
- [ ] Assess data quality of matchups used
- [ ] Adjust threshold if needed and re-test
- [ ] Document final threshold

**Sign-off**: [Name] on [Date]

---

### Task 4.4: Create Accuracy Dashboard
**Deadline**: July 10, 2026  
**Owner**: [Frontend/Dashboard Engineer]  
**Definition of Done**: Rolling accuracy visible in dashboard

- [ ] Create view showing rolling RMSE over time
- [ ] Show breakdown by league (women's T20, etc)
- [ ] Show RMSE trend (improving/stable/declining)
- [ ] Display current metrics: RMSE, MAE, within-N percentages
- [ ] Add historical comparison: baseline vs current

**Sign-off**: [Name] on [Date]

---

### Task 4.5: Documentation & Sign-Off
**Deadline**: July 12, 2026  
**Owner**: [Technical Lead]  
**Definition of Done**: All results documented, final sign-off

- [ ] Fill in all "Results" sections in this document
- [ ] Document final weights/thresholds used
- [ ] Update ACCURACY_IMPROVEMENTS_GUIDE.md with measured values
- [ ] Create brief summary: what worked, what didn't
- [ ] Archive baseline/measurement data
- [ ] Present findings to stakeholders

**Final Metrics**:
```
FINAL ACCURACY METRICS
Date: July 12, 2026

Starting Point (Baseline):
  RMSE: ____

Current (After All Fixes):
  RMSE: ____
  
Improvement: ____ runs (___%  better)
Target Met: ☐ YES (< 18) ☐ NO (achieved ____)

Active Fixes:
  ☐ Universal Placeholder Stats (Fix #1)
  ☐ Recent Form Weighting (Fix #2, weight: ___)
  ☐ Bowling Matchups (Fix #3, threshold: __ encounters)

Next Steps:
  [List any remaining work, optimizations, etc]
```

**Sign-off**: [Name] on [Date]

---

## BLOCKERS & RISKS

### PRE-EXECUTION CHECKLIST (Check before Monday, June 14)

- [ ] **Verify fixture calendar**: How many women's T20 matches June 14 - July 12? Realistic date for 15 matches? (Task 1.2 deadline is flexible based on this)
- [ ] **Check player role data**: Does `data/players.py` have a `batting_role` field? If not, Task 4.2 is blocked.
- [ ] **Verify backtesting framework**: Test recording one completed match to ensure BacktestingFramework works
- [ ] **Confirm resource availability**: All owners assigned for Week 1-4 tasks?

### Known Risks

| Risk | Mitigation | Owner | Status |
|------|-----------|-------|--------|
| **Fixture shortage**: Task 1.2 deadline unrealistic if <15 women's T20 matches in window | Use continuous collection, don't rush. VERIFY CALENDAR FIRST. | [Name] | ⚠️ CHECK NOW |
| **Sample variance**: Week 2 matches may have different difficulty than Week 1 | Sanity check match populations before reverting on negative results | [Name] | ☐ Mitigated |
| **Role data missing**: Task 4.2 assumes `batting_role` field exists | **PRE-CHECK**: Grep players.py for batting_role. If missing, skip Task 4.2 or build role tagger. | [Name] | ⚠️ CHECK NOW |
| Recent form data unavailable (API down) | Implement fallback to career average | [Name] | ☐ Mitigated |
| Cold start: too few bowling matchups initially | Seed with known data, use type fallback | [Name] | ☐ Mitigated |
| Fixes don't improve accuracy | A/B testing catches early; use rollback procedure below | [Name] | ☐ Plan ready |

---

### ROLLBACK PROCEDURE (If a gate fails)

**If Gate 2.4 rejects recent form** (RMSE worsened or unchanged):
1. Revert recent form integration in projection engine (remove RecentFormWeighting calls) in <5 min
2. Keep backtesting data tagged with `note: "recent_form_rejected"` for post-mortem analysis
3. Continue with current model for live matches (no user impact)
4. Proceed to Week 3 build (parallel build of bowling matchups unaffected)
5. Document in "Recent Form Results" why it failed before proceeding

**If Gate 3.5 rejects bowling matchups** (RMSE worsened or unchanged):
1. Revert bowling matchup integration in projection engine in <5 min
2. Keep recorded matchup data (useful for future investigation)
3. Continue with recent-form-only model (or original if recent form also failed)
4. Document in "Bowling Matchups Results" why it failed

**If both gates fail**:
1. Revert both to original model immediately
2. Don't use any changed model in production until you understand root cause
3. Phase 4 becomes a deep investigation rather than tuning

**Model continuity (CRITICAL)**:
- Before integrating any fix, commit a backup branch: `git checkout -b backup/projection_engine_<date>`
- If gate fails, revert from backup in seconds: `git revert <commit-hash>`
- This ensures <5 minute rollback time, no model outage

### Decision Gates

All of these **must be passed** to proceed to next phase:

- **After Task 1.2**: Baseline recorded? ☐ YES → Proceed to Week 2
- **After Task 2.4**: Recent form accepted (RMSE >0.5 improvement)? ☐ YES → Proceed to Week 3
- **After Task 3.5**: Bowling matchups accepted (RMSE >0.5 improvement)? ☐ YES → Proceed to Week 4

If any gate blocked: **Use rollback procedure above**, document reason, investigate before trying another approach

---

## SUMMARY CHECKLIST

### Week 1 (Baseline)
- [ ] Task 1.1: Backtesting deployed
- [ ] Task 1.2: Baseline measured (______ RMSE)
- [ ] Task 1.3: Recent form data source chosen (A / B)
- [ ] Task 1.4: Cold start threshold defined (min: ____ encounters)

### Week 2 (Recent Form)
- [ ] Task 2.1: Data pipeline built
- [ ] Task 2.2: Integrated into projection engine
- [ ] Task 2.3: 15 matches measured
- [ ] Task 2.4: Decision gate passed ☐ YES ☐ NO

### Week 3 (Bowling Matchups)
- [ ] Task 3.1: Database initialized
- [ ] Task 3.2: Integrated into projection engine
- [ ] Task 3.3: Recording setup
- [ ] Task 3.4: 15 matches measured
- [ ] Task 3.5: Decision gate passed ☐ YES ☐ NO

### Week 4 (Tuning)
- [ ] Task 4.1: Attribution analysis complete
- [ ] Task 4.2: Weights tuned (if needed)
- [ ] Task 4.3: Threshold validated (if needed)
- [ ] Task 4.4: Dashboard created
- [ ] Task 4.5: Documentation & sign-off complete

---

## SIGN-OFF

**Project Manager**: ________________  Date: ________

**Technical Lead**: ________________  Date: ________

**Data/Model Lead**: ________________  Date: ________

**Stakeholder Approval**: ________________  Date: ________

---

**Notes**:
- Update dates as work progresses
- Document blockers/delays in Risks section
- Keep "Results" sections filled in with actual measurements
- This is your source of truth for tracking progress
