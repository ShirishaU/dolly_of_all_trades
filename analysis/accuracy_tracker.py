"""
Accuracy Analytics Engine - Computes model performance from outcome logs.

Analyzes:
- Overall accuracy by league
- Accuracy by venue
- Accuracy by team
- Accuracy over time
- Calibration analysis (predicted prob vs actual)
- Confidence metrics
"""

from pathlib import Path
from typing import Dict, List, Tuple
from datetime import datetime, timedelta
from collections import defaultdict
import json


class AccuracyTracker:
    """Analyze prediction accuracy from logged outcomes."""

    def __init__(self):
        self.outcomes_dir = Path(__file__).parent.parent / "database" / "outcomes"

    def get_league_accuracy(self, league: str = None, days: int = None) -> Dict:
        """
        Get accuracy metrics for a league (or all leagues).

        Args:
            league: League name (e.g., "IPL"). If None, returns all leagues.
            days: Filter to last N days. If None, all time.

        Returns:
            {
                "league": "IPL",
                "total_matches": 42,
                "correct": 25,
                "accuracy": 0.595,
                "locked_predictions": 25,
                "matches": [
                    {"match_id": "123", "correct": true, "locked_prob": 0.62, ...}
                ]
            }
        """
        if league:
            return self._analyze_league(league, days)
        else:
            # Return all leagues
            result = {}
            for league_dir in sorted(self.outcomes_dir.iterdir()):
                if league_dir.is_dir():
                    league_name = league_dir.name
                    result[league_name] = self._analyze_league(league_name, days)
            return result

    def _analyze_league(self, league: str, days: int = None) -> Dict:
        """Analyze a single league's accuracy."""
        outcomes_file = self.outcomes_dir / league / "outcomes.json"

        if not outcomes_file.exists():
            return {"league": league, "total_matches": 0, "correct": 0, "accuracy": 0}

        with open(outcomes_file) as f:
            outcomes = json.load(f)

        # Filter by date if specified
        if days:
            cutoff = datetime.utcnow() - timedelta(days=days)
            outcomes = {
                k: v for k, v in outcomes.items()
                if v.get("logged_at") and
                datetime.fromisoformat(v["logged_at"].replace('Z', '+00:00')) >= cutoff
            }

        # Only count matches with locked predictions
        locked_matches = [m for m in outcomes.values() if m.get("locked_team")]

        total = len(locked_matches)
        correct = sum(1 for m in locked_matches if m.get("correct"))
        accuracy = correct / total if total > 0 else 0

        return {
            "league": league,
            "total_matches": len(outcomes),
            "locked_predictions": total,
            "correct": correct,
            "accuracy": round(accuracy, 3),
            "avg_confidence": round(
                sum(m.get("locked_prob", 0) for m in locked_matches) / total if total > 0 else 0,
                3
            ),
        }

    def get_venue_accuracy(self, league: str = None) -> Dict:
        """
        Get accuracy breakdown by venue.

        Returns:
            {
                "Chinnaswamy": {
                    "total": 12,
                    "correct": 9,
                    "accuracy": 0.75,
                    "matches": [...]
                }
            }
        """
        venues = defaultdict(lambda: {"total": 0, "correct": 0, "matches": []})

        # Iterate all leagues or just specified league
        leagues_to_check = [league] if league else [d.name for d in self.outcomes_dir.iterdir() if d.is_dir()]

        for lg in leagues_to_check:
            outcomes_file = self.outcomes_dir / lg / "outcomes.json"
            if not outcomes_file.exists():
                continue

            with open(outcomes_file) as f:
                outcomes = json.load(f)

            for match_id, m in outcomes.items():
                if not m.get("locked_team"):
                    continue

                # Try to extract venue from title or use "unknown"
                venue = self._extract_venue_from_match(m, lg)

                venues[venue]["total"] += 1
                if m.get("correct"):
                    venues[venue]["correct"] += 1

                venues[venue]["matches"].append({
                    "match_id": match_id,
                    "title": m.get("title", ""),
                    "correct": m.get("correct", False),
                    "locked_prob": m.get("locked_prob"),
                })

        # Calculate accuracy
        result = {}
        for venue, data in sorted(venues.items()):
            total = data["total"]
            correct = data["correct"]
            result[venue] = {
                "total": total,
                "correct": correct,
                "accuracy": round(correct / total, 3) if total > 0 else 0,
                "sample_size": total,
            }

        return result

    def _extract_venue_from_match(self, match: Dict, league: str) -> str:
        """Extract venue name from match data."""
        # Try common venue fields
        venue = (
            match.get("venue_name") or
            match.get("venue") or
            "Unknown"
        )
        return venue.split(",")[0] if venue else "Unknown"  # Remove city suffix

    def get_team_accuracy(self, league: str = None) -> Dict:
        """
        Get accuracy when predicting specific teams.

        Returns:
            {
                "RCB": {"total": 8, "correct": 5, "accuracy": 0.625},
                "CSK": {"total": 6, "correct": 4, "accuracy": 0.667}
            }
        """
        teams = defaultdict(lambda: {"total": 0, "correct": 0})

        leagues_to_check = [league] if league else [d.name for d in self.outcomes_dir.iterdir() if d.is_dir()]

        for lg in leagues_to_check:
            outcomes_file = self.outcomes_dir / lg / "outcomes.json"
            if not outcomes_file.exists():
                continue

            with open(outcomes_file) as f:
                outcomes = json.load(f)

            for m in outcomes.values():
                if not m.get("locked_team"):
                    continue

                team = m.get("locked_team", "Unknown")
                teams[team]["total"] += 1
                if m.get("correct"):
                    teams[team]["correct"] += 1

        # Calculate accuracy
        result = {}
        for team in sorted(teams.keys()):
            data = teams[team]
            total = data["total"]
            correct = data["correct"]
            result[team] = {
                "total": total,
                "correct": correct,
                "accuracy": round(correct / total, 3) if total > 0 else 0,
            }

        return result

    def get_calibration_analysis(self, league: str = None) -> Dict:
        """
        Analyze if predicted probabilities match actual outcomes.

        Returns probability buckets showing accuracy at different confidence levels.
        """
        buckets = defaultdict(lambda: {"total": 0, "correct": 0})

        leagues_to_check = [league] if league else [d.name for d in self.outcomes_dir.iterdir() if d.is_dir()]

        for lg in leagues_to_check:
            outcomes_file = self.outcomes_dir / lg / "outcomes.json"
            if not outcomes_file.exists():
                continue

            with open(outcomes_file) as f:
                outcomes = json.load(f)

            for m in outcomes.values():
                if not m.get("locked_team") or m.get("locked_prob") is None:
                    continue

                prob = m.get("locked_prob")
                # Bucket: 0.45-0.50, 0.50-0.55, ..., 0.95-1.00
                bucket_key = f"{int(prob * 20) * 5}%-{int(prob * 20 + 1) * 5}%"

                buckets[bucket_key]["total"] += 1
                if m.get("correct"):
                    buckets[bucket_key]["correct"] += 1

        # Calculate accuracy per bucket
        result = {}
        for bucket in sorted(buckets.keys()):
            data = buckets[bucket]
            total = data["total"]
            correct = data["correct"]
            result[bucket] = {
                "total": total,
                "correct": correct,
                "accuracy": round(correct / total, 3) if total > 0 else 0,
            }

        return result

    def get_recent_matches(self, league: str = None, limit: int = 20) -> List[Dict]:
        """Get most recent completed matches with predictions."""
        matches = []

        leagues_to_check = [league] if league else [d.name for d in self.outcomes_dir.iterdir() if d.is_dir()]

        for lg in leagues_to_check:
            outcomes_file = self.outcomes_dir / lg / "outcomes.json"
            if not outcomes_file.exists():
                continue

            with open(outcomes_file) as f:
                outcomes = json.load(f)

            for match_id, m in outcomes.items():
                if m.get("locked_team"):
                    matches.append({
                        "match_id": match_id,
                        "league": lg,
                        "title": m.get("title", ""),
                        "locked_team": m.get("locked_team"),
                        "locked_prob": m.get("locked_prob"),
                        "winner": m.get("winner", ""),
                        "correct": m.get("correct", False),
                        "logged_at": m.get("logged_at", ""),
                    })

        # Sort by date, most recent first
        matches.sort(key=lambda x: x.get("logged_at", ""), reverse=True)
        return matches[:limit]

    def get_summary_report(self, days: int = 30) -> Dict:
        """Get summary report for last N days."""
        league_stats = self.get_league_accuracy(days=days)

        total_matches = 0
        total_correct = 0

        for league_data in league_stats.values():
            if isinstance(league_data, dict) and "locked_predictions" in league_data:
                total_matches += league_data["locked_predictions"]
                total_correct += league_data["correct"]

        overall_accuracy = total_correct / total_matches if total_matches > 0 else 0

        return {
            "period_days": days,
            "overall_accuracy": round(overall_accuracy, 3),
            "total_locked_predictions": total_matches,
            "correct_predictions": total_correct,
            "by_league": league_stats,
            "top_venues": dict(sorted(
                self.get_venue_accuracy().items(),
                key=lambda x: x[1]["accuracy"],
                reverse=True
            )[:5]),
            "recent_matches": self.get_recent_matches(limit=10),
        }
