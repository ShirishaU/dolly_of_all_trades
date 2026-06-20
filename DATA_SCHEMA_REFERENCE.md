# Complete Data Schema Reference — All Logged Fields

**Purpose:** Document every field captured in outcomes.json so data persists even if code changes.

**Location:** `database/outcomes/{LEAGUE}/outcomes.json`  
**Format:** JSON (one file per league)  
**Updated:** Every match end via `_auto_log_t20_outcomes()`

---

## Complete Field List (50+ Fields)

### CORE MATCH IDENTIFICATION
```json
{
  "match_id": "1529283",              // Unique Cricbuzz match ID
  "title": "Punjab Kings vs Rajasthan Royals",  // Match title
  "league": "IPL",                    // Detected league (IPL, T20_BLAST, etc)
  "logged_at": "2026-06-20T14:32:15.123456"  // When we logged this
}
```

### VENUE & LOCATION
```json
{
  "venue_name": "Arun Jaitley Stadium",  // Stadium name
  "venue_city": "Delhi",                  // City (if available)
}
```

### MATCH RESULT
```json
{
  "winner": "Royal Challengers Bengaluru",  // Winning team
  "result": "Royal Challengers Bengaluru won by 5 wickets",  // Full result text
  "match_status": "completed",        // "completed", "abandoned", "no_result"
  "winning_margin": "5 wickets",      // How much margin
}
```

### TOSS DATA (CRITICAL FOR PREDICTIONS)
```json
{
  "tossWinner": "Rajasthan Royals",    // Team that won toss
  "tossChoice": "bat",                 // "bat" or "bowl"
  "toss_known": true,                  // Was toss data captured?
  "toss_verified": true,               // Verified from scorecard?
}
```

### SCORECARD DATA (BOTH INNINGS)
```json
{
  "first_innings_team": "Punjab Kings",      // Team that batted first
  "first_innings_score": 165,                // Runs scored
  "first_innings_wickets": 7,                // Wickets lost
  
  "second_innings_team": "Rajasthan Royals", // Team that chased
  "second_innings_score": 167,               // Runs scored
  "second_innings_wickets": 5,               // Wickets lost
}
```

### PLAYING XI (PERSISTED FOR REFERENCE)
```json
{
  "playing_xi_a": [                   // Team A XI (11 players)
    "Virat Kohli",
    "Faf du Plessis",
    "Rajat Patidar",
    ...
  ],
  "playing_xi_b": [                   // Team B XI (11 players)
    "Yashasvi Jaiswal",
    "Riyan Parag",
    ...
  ],
  "absent_players": [                 // Key players who didn't play
    "Player Name: reason"
  ],
  "xi_verified": true,                // Did we capture XI from scorecard?
}
```

### WEATHER & CONDITIONS
```json
{
  "rain_affected": false,             // Was rain mentioned?
  "dew_factor": "HIGH",               // "HIGH", "MEDIUM", "NONE"
  "weather_notes": "Clear sky, slight dew in evening",  // Any weather notes
}
```

### PREDICTION DATA (FROM LOCKED PREDICTION)
```json
{
  "locked_team": "Royal Challengers Bengaluru",  // Team we predicted
  "locked_prob": 0.599,               // Prediction confidence (0-1)
  "calibrated_prob": 0.58,            // Calibrated probability
  "prediction_confidence": "medium",  // "high", "medium", "low"
  
  "model_version": "v2.0_comprehensive_logging",  // Which model made this
  "locked_at_over": 2.5,              // At which over was it locked?
  
  "correct": true,                    // Did prediction match actual winner?
  "strength": "SLIGHT",               // "STRONG", "SLIGHT", or empty
}
```

### MARKET DATA (IF AVAILABLE)
```json
{
  "entry_back": 2.15,                 // Betfair back odds at entry
  "entry_lay": 2.20,                  // Betfair lay odds at entry
  "entry_implied_prob": 0.58,         // Implied probability from market
  "market_prob": 0.55,                // Latest market implied prob
  "market_divergence": 0.04,          // Difference between our pred and market
}
```

### DATA QUALITY FLAGS
```json
{
  "data_complete": true,              // All essential data captured?
  "xi_verified": true,                // XI from scorecard?
  "toss_verified": true,              // Toss from scorecard?
  "scorecard_verified": true,         // Innings scores captured?
  "notes": "Comprehensive logging enabled — all available data captured"
}
```

---

## Example Complete Record

```json
{
  "1529283": {
    "match_id": "1529283",
    "title": "Punjab Kings vs Rajasthan Royals",
    "league": "IPL",
    "logged_at": "2026-06-20T14:32:15.123456",
    "venue_name": "Arun Jaitley Stadium",
    "venue_city": "Delhi",
    
    "winner": "Royal Challengers Bengaluru",
    "result": "Royal Challengers Bengaluru won by 5 wickets",
    "match_status": "completed",
    "winning_margin": "5 wickets",
    
    "tossWinner": "Rajasthan Royals",
    "tossChoice": "bat",
    "toss_known": true,
    "toss_verified": true,
    
    "first_innings_team": "Punjab Kings",
    "first_innings_score": 165,
    "first_innings_wickets": 7,
    "second_innings_team": "Rajasthan Royals",
    "second_innings_score": 167,
    "second_innings_wickets": 5,
    
    "playing_xi_a": ["Virat Kohli", "Faf du Plessis", "Rajat Patidar"],
    "playing_xi_b": ["Yashasvi Jaiswal", "Riyan Parag", "Sanju Samson"],
    "absent_players": [],
    "xi_verified": true,
    
    "rain_affected": false,
    "dew_factor": "MEDIUM",
    "weather_notes": "Clear sky",
    
    "locked_team": "Royal Challengers Bengaluru",
    "locked_prob": 0.599,
    "calibrated_prob": 0.58,
    "prediction_confidence": "medium",
    "model_version": "v2.0_comprehensive_logging",
    "locked_at_over": 2.5,
    "correct": true,
    "strength": "SLIGHT",
    
    "entry_back": 2.15,
    "entry_lay": 2.20,
    "entry_implied_prob": 0.58,
    "market_prob": 0.55,
    "market_divergence": 0.04,
    
    "data_complete": true,
    "xi_verified": true,
    "toss_verified": true,
    "scorecard_verified": true,
    "notes": "Comprehensive logging enabled"
  }
}
```

---

## Data Accessibility

### 1. Via API (Dashboard)
```bash
GET /api/analytics/summary         # Overall accuracy
GET /api/analytics/league/{league} # League-specific metrics
GET /api/logging/audit             # Logging completeness
```

### 2. Direct File Access
```bash
# Load IPL outcomes
cat database/outcomes/IPL/outcomes.json | jq '.["1529283"]'

# Count matches
cat database/outcomes/IPL/outcomes.json | jq 'length'

# Find all failures
cat database/outcomes/IPL/outcomes.json | jq '.[] | select(.correct==false)'
```

### 3. Via Python
```python
from database.outcomes_manager import get_match_outcome

outcome = get_match_outcome("1529283", "IPL")
print(f"Predicted: {outcome['locked_team']}")
print(f"Actual: {outcome['winner']}")
print(f"Correct: {outcome['correct']}")
```

---

## Data Update Strategy

### Initial Log (Match Ends)
When match ends, `_auto_log_t20_outcomes()` creates outcome record with:
- ✅ match_id, title, league, venue, winner, result
- ✅ toss, scorecard (if available in Cricbuzz)
- ✅ weather, conditions
- ❌ locked_team, locked_prob (not yet, prediction made during match)

### Enrichment (After Match + Prediction Complete)
When we have locked prediction for a match, call:
```python
from database.outcomes_manager import enrich_outcome_with_prediction

enrich_outcome_with_prediction(
    match_id="1529283",
    league="IPL",
    prediction_data={
        "locked_team": "RCB",
        "locked_prob": 0.59,
        "locked_at_over": 2.5,
        ...
    }
)
```

This merges prediction into existing outcome and calculates correctness.

---

## Persistence Guarantee

### All Data Is Permanent
- Once logged to `database/outcomes/{LEAGUE}/outcomes.json`, data is permanent
- JSON format (human-readable, tools-friendly)
- Thread-safe writes via `_lock` in outcomes_manager.py
- Merging on updates (never overwrites)

### Recovery If Code Changes
If the prediction engine code changes:
1. Old outcomes remain in `database/outcomes/`
2. New code can read and analyze them
3. Can recalibrate models against this data
4. No loss of historical context

### Backup
```bash
# Backup all outcomes
tar czf outcomes_backup_$(date +%s).tar.gz database/outcomes/
```

---

## Field Definitions by Purpose

### Prediction Validation Fields
- `locked_team`: Team we predicted would win
- `locked_prob`: Our confidence (0-1)
- `calibrated_prob`: Calibrated confidence
- `correct`: true/false based on actual winner
- `strength`: Calibration strength category

### Toss Analysis Fields
- `tossWinner`: Who won toss? (determines advantage)
- `tossChoice`: bat or bowl? (reveals pitch info)
- `toss_known`: Was toss data available?

### Venue Analysis Fields
- `venue_name`: Which stadium?
- `venue_city`: Which city?
- `first_innings_score`: Average runs in that venue
- `rain_affected`: Weather impact?

### Form Analysis Fields
- `playing_xi_a`: Which exact players played?
- `playing_xi_b`: Opponent XI?
- `absent_players`: Missing key players?

### Market Comparison Fields
- `entry_implied_prob`: What did market think?
- `market_divergence`: How far off were we?
- `market_prob`: Latest market odds

---

## Missing Data Guidelines

When a field is missing:
- `null` = Not available from Cricbuzz
- `""` = Empty string (intentional, no data)
- `[]` = Empty array (XI not captured)

Example:
```json
{
  "playing_xi_a": [],           // XI not captured
  "tossWinner": "",             // Toss not in scorecard
  "venue_city": null,           // Not provided by Cricbuzz
}
```

**After our enhancements, most fields should be populated for completed matches.**

---

## Summary Table

| Category | Fields | Required? | Captured At |
|----------|--------|-----------|------------|
| Identification | match_id, title, league | YES | Match end |
| Venue | venue_name, venue_city | RECOMMENDED | Match end |
| Result | winner, result, match_status | YES | Match end |
| Toss | tossWinner, tossChoice, toss_known | **CRITICAL** | Match end (scorecard) |
| Scorecard | first_innings_*, second_innings_* | RECOMMENDED | Match end (scorecard) |
| XI | playing_xi_a, playing_xi_b | OPTIONAL | Match end (if available) |
| Prediction | locked_team, locked_prob, correct | OPTIONAL | Match end (enrichment) |
| Market | entry_back, market_prob, divergence | OPTIONAL | Live, then enrichment |
| Quality | data_complete, xi_verified | YES | Match end |

---

## Usage Examples

### Find matches with toss advantage
```python
import json

with open("database/outcomes/IPL/outcomes.json") as f:
    outcomes = json.load(f)

toss_wins = [
    o for o in outcomes.values()
    if o.get("tossWinner") and o.get("winner") and \
       o["tossWinner"] == o["winner"]
]
print(f"Toss winner won match: {len(toss_wins)} times")
```

### Analyze scorecard data
```python
scores = [
    {
        "venue": o.get("venue_name"),
        "team_1_score": o.get("first_innings_score"),
        "team_2_score": o.get("second_innings_score"),
    }
    for o in outcomes.values()
    if o.get("first_innings_score")
]
print(f"Average first-innings score: {sum(s['team_1_score'] for s in scores) / len(scores)}")
```

### Track prediction accuracy
```python
correct_preds = [o for o in outcomes.values() if o.get("correct") is True]
wrong_preds = [o for o in outcomes.values() if o.get("correct") is False]

accuracy = len(correct_preds) / (len(correct_preds) + len(wrong_preds))
print(f"Accuracy: {accuracy:.1%}")

# By probability bucket
high_conf = [o for o in wrong_preds if o.get("locked_prob", 0) >= 0.65]
print(f"High-confidence failures: {len(high_conf)}")
```

---

## Questions & Troubleshooting

**Q: Why is tossWinner empty?**
A: Cricbuzz scorecard might not include it, or match is abandoned (no scorecard). Mark as toss_known=false.

**Q: How do I add new fields?**
A: Just add them to the outcome_record dict in `_auto_log_t20_outcomes()`. Outcomes_manager will merge them.

**Q: Can I modify historical data?**
A: Yes, load the JSON, modify, and write back. Or call `enrich_outcome_with_prediction()`.

**Q: Where's the backup?**
A: No automatic backup yet. Recommend `tar czf database/outcomes_*.tar.gz database/outcomes/` periodically.

---

**Comprehensive logging ensures your data outlives your code changes. It's the source of truth.**
