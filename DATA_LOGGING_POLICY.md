# Data Logging Policy — Zero Data Loss Guarantee

**Last Updated:** 2026-06-20  
**Status:** ENFORCED ✅

---

## Mission

**All match data is logged automatically with zero loss.** We log every completed T20 match, including rain-affected, abandoned, and no-result matches. This data feeds prediction accuracy tracking and model calibration.

---

## What Gets Logged

### ✅ ALWAYS LOGGED

- **Completed T20 matches** (matchEnded=true)
- **No-result / Abandoned matches** (rain, weather, other reasons)
- **Match metadata**: ID, title, league, venue, timestamp
- **Toss data**: tossWinner, tossChoice (when available)
- **Final score & result** (if completed)
- **Weather conditions**: rain_affected, dew_factor

### ❌ NEVER LOGGED (by design)

- **ODI/Test/Other formats** (T20-only focus)
- **Scheduled/upcoming matches** (only completed)
- **Matches without league detection** (logged to UNKNOWN, then skipped)

### 📊 CONDITIONALLY LOGGED (when available)

- **Predictions** (if locked before match completion)
- **Playing XI** (if captured manually or from scorecard)
- **Player stats** (when Cricbuzz provides)
- **Venue conditions** (temperature, humidity, if available)

---

## Logging Architecture

```
┌─────────────────────────┐
│   Cricbuzz API Call     │
│  (every 2-15 seconds)   │
└────────────┬────────────┘
             │
             ↓
┌─────────────────────────┐
│ _auto_log_t20_outcomes()│  ← COMPREHENSIVE LOGGING
│                         │
│ 1. Check if ended       │
│ 2. Detect league        │
│ 3. Handle edge cases    │
│ 4. Build outcome record │
│ 5. Save to league file  │
└────────────┬────────────┘
             │
             ↓
┌─────────────────────────────────────────┐
│  database/outcomes/{LEAGUE}/outcomes.json│
│                                         │
│  {match_id} → {complete_outcome_record}│
└─────────────────────────────────────────┘
             │
             ↓
┌─────────────────────────────────────────┐
│  analysis/logs/logging_audit.json       │  ← AUDIT TRAIL
│  analysis/logs/failed_matches.json      │  ← FAILURE TRACKING
└─────────────────────────────────────────┘
```

---

## Logging Monitor (NEW)

Automatic tracking of what's logged and what's skipped:

**File:** `analysis/logging_monitor.py`

**Tracks:**
- Total logging attempts
- Successful logs
- Skipped matches (with reasons)
- Failed logs (with error details)
- Data completeness metrics
- Missing fields

**Access via API:**
- `/api/logging/audit` — Summary of logging activity
- `/api/logging/failed-matches` — Investigation list

---

## Outcome Record Schema

Every logged match includes:

```json
{
  "match_id": "160700",
  "title": "Jabalpur Royal Lions vs Chambal Ghariyals",
  "league": "MPPL",
  "logged_at": "2026-06-20T14:32:15.123456",
  "venue_name": "Indore",

  "winner": "Chambal Ghariyals",
  "result": "Chambal Ghariyals won by 5 wickets",
  "match_status": "completed",

  "tossWinner": "Chambal Ghariyals",
  "tossChoice": "bowl",
  "toss_known": true,

  "locked_team": "Chambal Ghariyals",
  "locked_prob": 0.58,
  "calibrated_prob": 0.55,
  "correct": true,

  "first_innings_score": 165,
  "first_innings_wickets": 7,
  "second_innings_score": 167,
  "second_innings_wickets": 5,

  "rain_affected": false,
  "dew_factor": "NONE",

  "data_complete": true,
  "xi_verified": false,
  "notes": ""
}
```

---

## Zero-Loss Guarantees

### 1. **No Data Is Skipped Silently**
   - Every skip is logged with a reason
   - Audit trail shows what was skipped and why
   - Failed logs are tracked separately for investigation

### 2. **Edge Cases Are Handled**
   - ✅ Rain-affected matches logged
   - ✅ No-result matches logged
   - ✅ Abandoned matches logged
   - ✅ Missing toss data handled (logged as `toss_known: false`)
   - ✅ Unknown leagues logged to separate file

### 3. **Deduplication Is Automatic**
   - `_logged` set prevents duplicate entries per fetch cycle
   - Upsert logic in `log_match_outcome()` merges updates

### 4. **Failures Are Visible**
   - `/api/logging/failed-matches` shows what couldn't be saved
   - Error details included for root-cause analysis

---

## Data Preservation

### By League
```
database/outcomes/
├── IPL/outcomes.json (382 matches)
├── T20_BLAST/outcomes.json (652 matches)
├── BBL/outcomes.json (239 matches)
├── MPPL/outcomes.json (1+ growing)
├── KPL/outcomes.json (0+ growing)
└── [12 other leagues]
```

### Audit Trail
```
analysis/logs/
├── logging_audit.json (all attempts)
└── failed_matches.json (failures only)
```

---

## Monitoring & Alerts

**Check logging health:**
```bash
curl http://localhost:5050/api/logging/audit
```

**Response shows:**
- Total attempts
- Success rate
- Skip reasons breakdown
- Missing field patterns
- Critical gaps (>5% of attempts)

**Example alert:**
```json
{
  "critical_gaps": {
    "no_winner_matches": {
      "count": 8,
      "percentage": 12.5
    }
  },
  "needs_attention": true
}
```

---

## Future Enhancements (Roadmap)

- [ ] Automatic scorecard parsing (runs, wickets, partnerships)
- [ ] Team form tracking (last 5 match results)
- [ ] Venue weather conditions (temperature, humidity, wind)
- [ ] Player injury tracking (auto-detect key absences)
- [ ] Model version tagging (which model made each prediction)
- [ ] Live match snapshots (at key overs: 6, 10, 15, 19)
- [ ] Automatic re-calibration triggers (when accuracy drops >5%)

---

## Quick Reference

| Concern | Solution |
|---------|----------|
| **"Did we log match X?"** | Check `/api/logging/audit` for "success" entries |
| **"Why wasn't match Y logged?"** | Check skip_reasons in `/api/logging/audit` |
| **"What data is missing?"** | Check missing_fields in `/api/logging/audit` |
| **"Did a log fail?"** | Check `/api/logging/failed-matches` |
| **"How complete is our data?"** | Check data_complete field in outcomes.json |

---

## Policy Enforcement

✅ **Automatic** — No manual intervention needed  
✅ **Comprehensive** — Captures all T20 matches  
✅ **Traceable** — Audit logs every attempt  
✅ **Safe** — Never overwrites without logging  
✅ **Observable** — APIs expose logging health  

**No data is lost. Period.**
