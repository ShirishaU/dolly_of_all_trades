"""
Data Logging Monitor - Ensures comprehensive data capture with zero loss.

Tracks:
- All matches attempted vs successfully logged
- Logging failures and reasons
- Data completeness metrics
- Missing data patterns
"""

import json
from pathlib import Path
from datetime import datetime
from typing import Dict, List


class LoggingMonitor:
    """Monitor data logging completeness and detect gaps."""

    def __init__(self):
        self.monitor_dir = Path(__file__).parent.parent / "analysis" / "logs"
        self.monitor_dir.mkdir(exist_ok=True)
        self.log_file = self.monitor_dir / "logging_audit.json"
        self.failed_matches_file = self.monitor_dir / "failed_matches.json"

    def log_attempt(self, match_id: str, league: str, status: str, reason: str = ""):
        """
        Record a logging attempt (success or failure).

        Args:
            match_id: Match ID
            league: League name
            status: "success", "skipped", "failed"
            reason: Why (e.g., "no_winner", "not_t20", "unknown_league")
        """
        audit = self._load_audit()

        entry = {
            "match_id": str(match_id),
            "league": league,
            "status": status,
            "reason": reason,
            "timestamp": datetime.utcnow().isoformat(),
        }

        audit.append(entry)
        self._save_audit(audit)

        # Track failures separately
        if status == "failed":
            self._log_failed_match(match_id, league, reason)

    def log_missing_field(self, match_id: str, league: str, field: str):
        """Record when important data is missing from a match."""
        audit = self._load_audit()
        audit.append({
            "match_id": str(match_id),
            "league": league,
            "status": "incomplete",
            "missing_field": field,
            "timestamp": datetime.utcnow().isoformat(),
        })
        self._save_audit(audit)

    def _log_failed_match(self, match_id: str, league: str, reason: str):
        """Log failed matches for investigation."""
        failed = self._load_failed()
        failed.append({
            "match_id": str(match_id),
            "league": league,
            "reason": reason,
            "timestamp": datetime.utcnow().isoformat(),
        })
        self._save_failed(failed)

    def get_logging_summary(self) -> Dict:
        """Get overall logging audit summary."""
        audit = self._load_audit()

        summary = {
            "total_attempts": len(audit),
            "successful": len([a for a in audit if a["status"] == "success"]),
            "skipped": len([a for a in audit if a["status"] == "skipped"]),
            "failed": len([a for a in audit if a["status"] == "failed"]),
            "incomplete": len([a for a in audit if a["status"] == "incomplete"]),
        }

        # Count by reason
        skip_reasons = {}
        for a in audit:
            if a["status"] == "skipped":
                reason = a.get("reason", "unknown")
                skip_reasons[reason] = skip_reasons.get(reason, 0) + 1

        summary["skip_reasons"] = skip_reasons

        # List missing fields
        missing_fields = {}
        for a in audit:
            if a["status"] == "incomplete":
                field = a.get("missing_field", "unknown")
                missing_fields[field] = missing_fields.get(field, 0) + 1

        summary["missing_fields"] = missing_fields

        return summary

    def get_failed_matches(self) -> List[Dict]:
        """Get all failed logging attempts for investigation."""
        return self._load_failed()

    def get_critical_gaps(self) -> Dict:
        """Identify critical data gaps that need attention."""
        audit = self._load_audit()
        summary = self.get_logging_summary()

        gaps = {
            "no_winner_matches": len([a for a in audit if a.get("reason") == "no_winner"]),
            "unknown_league": len([a for a in audit if a.get("reason") == "unknown_league"]),
            "not_t20": len([a for a in audit if a.get("reason") == "not_t20"]),
            "incomplete_xi": len([a for a in audit if a.get("missing_field") == "playing_xi"]),
            "missing_scorecard": len([a for a in audit if a.get("missing_field") == "scorecard"]),
        }

        # Flag critical gaps (>5% of total)
        critical = {}
        for gap_type, count in gaps.items():
            pct = (count / summary["total_attempts"] * 100) if summary["total_attempts"] > 0 else 0
            if pct > 5:
                critical[gap_type] = {
                    "count": count,
                    "percentage": round(pct, 1)
                }

        return critical

    def _load_audit(self) -> List[Dict]:
        """Load audit log."""
        if not self.log_file.exists():
            return []
        try:
            with open(self.log_file) as f:
                return json.load(f)
        except Exception:
            return []

    def _save_audit(self, audit: List[Dict]):
        """Save audit log."""
        with open(self.log_file, "w") as f:
            json.dump(audit, f, indent=2)

    def _load_failed(self) -> List[Dict]:
        """Load failed matches log."""
        if not self.failed_matches_file.exists():
            return []
        try:
            with open(self.failed_matches_file) as f:
                return json.load(f)
        except Exception:
            return []

    def _save_failed(self, failed: List[Dict]):
        """Save failed matches log."""
        with open(self.failed_matches_file, "w") as f:
            json.dump(failed, f, indent=2)


# Enhanced outcome record schema
OUTCOME_RECORD_SCHEMA = {
    # Core match info
    "match_id": str,  # Required
    "title": str,  # Required
    "league": str,  # Required (detected)
    "logged_at": str,  # ISO timestamp
    "venue_name": str,  # Optional

    # Match result
    "winner": str,  # Required if completed
    "result": str,  # e.g., "won by 5 wickets"
    "match_status": str,  # "completed", "abandoned", "no_result"

    # Toss
    "tossWinner": str,
    "tossChoice": str,
    "toss_known": bool,

    # Prediction (if locked)
    "locked_team": str,
    "locked_prob": float,
    "calibrated_prob": float,
    "model_version": str,  # NEW: track which model made the prediction
    "locked_at_over": float,  # At which over was prediction locked?
    "prediction_confidence": str,  # "high", "medium", "low"

    # Outcome accuracy
    "correct": bool,
    "strength": str,  # "STRONG", "SLIGHT", etc.

    # Enhanced match data
    "playing_xi_a": [str],  # Team A XI (optional)
    "playing_xi_b": [str],  # Team B XI (optional)
    "absent_players": [str],  # Key players missing

    # Scorecard data
    "first_innings_team": str,
    "first_innings_score": int,
    "first_innings_wickets": int,
    "second_innings_team": str,
    "second_innings_score": int,
    "second_innings_wickets": int,
    "winning_margin": str,  # e.g., "5 wickets" or "12 runs"

    # Conditions
    "rain_affected": bool,
    "dew_factor": str,  # "HIGH", "MEDIUM", "LOW", "NONE"
    "weather_notes": str,

    # Team form (calculated at prediction time)
    "batting_team_last_5": [bool],  # Last 5 match results
    "bowling_team_last_5": [bool],
    "batting_team_streak": str,  # "W3" or "L2"
    "bowling_team_streak": str,

    # Toss analysis
    "toss_called_correctly": bool,  # Did team calling toss win?
    "team_calling": str,  # Which team called toss

    # Data quality flags
    "data_complete": bool,  # All fields present?
    "xi_verified": bool,  # XI manually verified?
    "notes": str,  # Any special notes
}
