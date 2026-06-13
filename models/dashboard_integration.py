"""
Dashboard Integration for Live Detection

Provides data endpoints for frontend UI to display:
- Live match progression
- Detected anomalies
- Hedge recommendations
- Entry/exit tracking
"""

import json
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime

from models.live_match_controller import LiveMatchController
from models.entry_tracker import EntryTracker


class DashboardDataProvider:
    """Provides data for dashboard display"""

    def __init__(self):
        self.controller = LiveMatchController()
        self.entry_tracker = EntryTracker()

    def get_live_match_data(self, match_id: str) -> Optional[Dict]:
        """
        Get all live data for a match.

        Returns:
            {
              "match_id": "...",
              "status": "LIVE",
              "entry": {...},
              "progression": [...],
              "anomalies": [...],
              "hedge_recommendation": {...},
              "current_odds": 1.48,
              "risk_level": "HIGH",
              "actions": [...]
            }
        """

        # Get match state
        match = self.controller.get_match_status(match_id)
        if not match:
            return None

        # Get entry data
        entry_data = self.entry_tracker.get_entry_for_match(match_id)

        # Build response
        response = {
            "match_id": match_id,
            "status": match.get("status"),
            "match_title": match.get("match_title"),
            "entry": entry_data,
            "progression": match.get("progression", []),
            "anomalies": [
                {
                    "over": a.over,
                    "type": a.type,
                    "severity": a.severity,
                    "message": a.message,
                }
                for a in match.get("anomalies", [])
            ],
            "hedge_placed": match.get("hedge_placed", False),
            "risk_level": self._calculate_risk_level(match),
            "alerts": self._generate_alerts(match),
        }

        return response

    def get_anomalies_for_match(self, match_id: str) -> List[Dict]:
        """Get detailed anomalies for a match"""

        match = self.controller.get_match_status(match_id)
        if not match:
            return []

        return [
            {
                "over": a.over,
                "type": a.type,
                "severity": a.severity,
                "message": a.message,
                "action": a.recommended_action,
                "threshold": a.threshold_value,
                "actual": a.actual_value,
                "timestamp": datetime.utcnow().isoformat() + "Z",
            }
            for a in match.get("anomalies", [])
        ]

    def get_hedge_status(self, match_id: str) -> Optional[Dict]:
        """Get hedge recommendation and execution status"""

        match = self.controller.get_match_status(match_id)
        if not match:
            return None

        entry_data = self.entry_tracker.get_entry_for_match(match_id)
        if not entry_data:
            return None

        return {
            "match_id": match_id,
            "hedge_placed": match.get("hedge_placed", False),
            "entry_odds": entry_data.get("entry_odds_back"),
            "entry_stakes": entry_data.get("entry_stakes"),
            "current_odds": match.get("current_odds"),
            "recommendation": self._build_hedge_recommendation(match),
        }

    def get_progression_chart_data(self, match_id: str) -> Dict:
        """
        Get progression data formatted for charting.

        Returns runs/wickets by over for charting
        """

        match = self.controller.get_match_status(match_id)
        if not match:
            return {}

        progression = match.get("progression", [])

        return {
            "overs": [p.get("over", 0) for p in progression],
            "runs": [p.get("runs", 0) for p in progression],
            "wickets": [p.get("wickets", 0) for p in progression],
            "cumulative_runs": self._cumulative_sum([p.get("runs", 0) for p in progression]),
        }

    def _calculate_risk_level(self, match: Dict) -> str:
        """Calculate overall risk level for the match"""

        anomalies = match.get("anomalies", [])

        high_severity = sum(1 for a in anomalies if a.severity == "HIGH")
        medium_severity = sum(1 for a in anomalies if a.severity == "MEDIUM")

        if high_severity > 0:
            return "CRITICAL"
        elif high_severity > 0 or medium_severity > 1:
            return "HIGH"
        elif medium_severity > 0:
            return "MEDIUM"
        else:
            return "LOW"

    def _generate_alerts(self, match: Dict) -> List[Dict]:
        """Generate actionable alerts"""

        alerts = []
        anomalies = match.get("anomalies", [])

        # Alert for each anomaly
        for anomaly in anomalies:
            alert = {
                "id": f"anomaly_{anomaly.over}_{anomaly.type}",
                "type": anomaly.type,
                "severity": anomaly.severity,
                "title": f"{anomaly.type} detected",
                "message": anomaly.message,
                "action": anomaly.recommended_action,
                "over": anomaly.over,
            }

            if anomaly.severity == "HIGH":
                alert["cta"] = "PLACE HEDGE NOW"
            elif anomaly.severity == "MEDIUM":
                alert["cta"] = "MONITOR"

            alerts.append(alert)

        # Check for hedge opportunity
        if not match.get("hedge_placed") and high_severity := sum(
            1 for a in anomalies if a.severity == "HIGH"
        ):
            alerts.append({
                "id": "hedge_recommended",
                "type": "HEDGE_RECOMMENDATION",
                "severity": "HIGH",
                "title": "Hedge Recommended",
                "message": f"{high_severity} high-severity anomalies detected - hedge will reduce loss risk",
                "action": "PLACE_HEDGE",
                "cta": "APPROVE HEDGE",
            })

        return alerts

    def _build_hedge_recommendation(self, match: Dict) -> Optional[Dict]:
        """Build hedge recommendation from match state"""

        anomalies = match.get("anomalies", [])
        if not anomalies:
            return None

        high_severity = [a for a in anomalies if a.severity == "HIGH"]
        medium_severity = [a for a in anomalies if a.severity == "MEDIUM"]

        if high_severity:
            return {
                "recommended": True,
                "trigger": "HIGH_SEVERITY_ANOMALY",
                "reason": f"{len(high_severity)} high-severity anomalies detected",
                "hedge_type": "LAY_OPPOSITE",
                "confidence": 0.85,
            }
        elif len(medium_severity) >= 2:
            return {
                "recommended": True,
                "trigger": "MULTIPLE_MEDIUM_ANOMALIES",
                "reason": f"{len(medium_severity)} medium-severity anomalies detected",
                "hedge_type": "LAY_PARTIAL",
                "confidence": 0.60,
            }

        return {
            "recommended": False,
            "reason": "No suspicious patterns detected",
        }

    def _cumulative_sum(self, values: List[int]) -> List[int]:
        """Calculate cumulative sum"""

        result = []
        total = 0
        for val in values:
            total += val
            result.append(total)
        return result


class TossPollingManager:
    """
    Manages toss polling with retry logic.

    Polls every 5 minutes within 30 mins of match start
    until toss is detected.
    """

    def __init__(self):
        self.poll_intervals = {}  # match_id -> last_poll_time
        self.toss_detected = {}  # match_id -> bool
        self.poll_interval = 300  # 5 minutes

    def should_poll_toss(self, match_id: str, start_time_iso: str) -> bool:
        """
        Check if we should poll for toss.

        Returns True if:
        1. Within 30 mins of match start
        2. Toss not yet detected
        3. Last poll was >5 mins ago
        """

        # If toss already detected, don't poll again
        if self.toss_detected.get(match_id):
            return False

        # Check if within 30 min window
        try:
            from datetime import datetime as dt, timezone
            start = dt.fromisoformat(start_time_iso.replace("Z", "+00:00"))
            if start.tzinfo is None:
                start = start.replace(tzinfo=timezone.utc)
            now = dt.now(timezone.utc)
            secs_until_start = (start - now).total_seconds()

            # Within 30 mins of start
            in_window = -300 <= secs_until_start <= 1800

            if not in_window:
                return False

        except Exception:
            return False

        # Check polling interval
        last_poll = self.poll_intervals.get(match_id, 0)
        import time
        now = time.time()

        if (now - last_poll) < self.poll_interval:
            return False  # Too soon, already polled recently

        return True

    def record_poll(self, match_id: str):
        """Record that we polled for this match"""

        import time
        self.poll_intervals[match_id] = time.time()

    def record_toss_detected(self, match_id: str):
        """Record that toss was detected — stop polling"""

        self.toss_detected[match_id] = True


# Global instance
_dashboard_provider = None
_toss_manager = None


def get_dashboard_provider() -> DashboardDataProvider:
    """Get singleton dashboard provider"""

    global _dashboard_provider
    if _dashboard_provider is None:
        _dashboard_provider = DashboardDataProvider()
    return _dashboard_provider


def get_toss_manager() -> TossPollingManager:
    """Get singleton toss polling manager"""

    global _toss_manager
    if _toss_manager is None:
        _toss_manager = TossPollingManager()
    return _toss_manager
