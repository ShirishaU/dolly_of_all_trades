"""
Back-testing Framework for Live Detection Algorithms

Tests detection algorithms on historical matches.
Measures:
- Pattern detection accuracy
- False positive rate
- Hedge effectiveness
- Threshold calibration
"""

import json
from pathlib import Path
from typing import List, Dict, Tuple
from datetime import datetime

from models.live_detection import LiveMatchDetector, AnomalyDetected
from models.hedging_engine import HedgeEngine, DualPositionPnL


class LiveDetectionBacktester:
    """Back-tests live detection on historical matches"""

    def __init__(self, outcomes_path: str = "database/outcomes.json"):
        self.outcomes_path = Path(outcomes_path)
        self.detector = LiveMatchDetector()
        self.hedge_engine = HedgeEngine()

    def load_outcomes(self) -> List[Dict]:
        """Load historical outcomes"""
        if not self.outcomes_path.exists():
            return []
        with open(self.outcomes_path, "r") as f:
            return json.load(f)

    def backtest_on_all_matches(self, max_matches: int = None) -> Dict:
        """
        Run detection algorithms on all historical matches.

        Args:
            max_matches: Limit testing to N matches (None = all)

        Returns:
            Summary statistics with accuracy, false positive rate, etc
        """

        outcomes = self.load_outcomes()
        if max_matches:
            outcomes = outcomes[:max_matches]

        test_results = []
        hedge_impact = []

        for outcome in outcomes:
            if not self._has_required_fields(outcome):
                continue

            result = self._test_single_match(outcome)
            if result:
                test_results.append(result)

                # If anomalies detected, simulate hedge
                if result["anomalies_detected"]:
                    hedge_result = self._simulate_hedge(outcome, result)
                    hedge_impact.append(hedge_result)

        # Summarize
        summary = self._summarize_results(test_results, hedge_impact)
        return summary

    def _test_single_match(self, outcome: Dict) -> Dict:
        """Test detection on a single historical match"""

        match_id = outcome.get("match_id")
        locked_team = outcome.get("locked_team")
        winner = outcome.get("winner")

        # Simulate live progression (if available)
        # For now, use scorecard data
        progression = self._extract_progression_from_scorecard(outcome)
        if not progression:
            return None

        # Create expected progression (from locked_prob and venue calibration)
        expected = self._estimate_expected_progression(outcome)

        # Run detection
        anomalies = self.detector.detect_anomalies(
            live_progression=progression,
            expected_progression=expected,
            match_data={}
        )

        # Check if any anomalies would have correctly predicted the outcome
        correct_prediction = False
        if anomalies:
            # If anomaly detected and backed team lost, detection was useful
            if winner != locked_team:
                correct_prediction = True
            # If anomaly detected but backed team won, false positive
            else:
                correct_prediction = False

        return {
            "match_id": match_id,
            "locked_team": locked_team,
            "winner": winner,
            "backed_won": (winner == locked_team),
            "anomalies_detected": anomalies,
            "num_anomalies": len(anomalies),
            "correct_prediction": correct_prediction,
            "high_severity_count": sum(1 for a in anomalies if a.severity == "HIGH"),
            "medium_severity_count": sum(1 for a in anomalies if a.severity == "MEDIUM"),
        }

    def _simulate_hedge(self, outcome: Dict, test_result: Dict) -> Dict:
        """Simulate what would happen if we hedged"""

        entry_odds = outcome.get("entry_odds_back", 1.5)
        exit_odds = outcome.get("exit_odds", entry_odds)
        entry_stakes = outcome.get("entry_stakes", 1000)
        locked_team = outcome.get("locked_team")
        winner = outcome.get("winner")
        backed_won = (winner == locked_team)

        anomalies = test_result["anomalies_detected"]

        # Decide if hedge would be placed
        should_hedge, _ = self.detector.should_trigger_hedge(anomalies)

        if not should_hedge:
            return {
                "match_id": outcome.get("match_id"),
                "hedge_placed": False,
                "impact_pnl": 0,
            }

        # Simulate hedge placement
        hedge_odds = outcome.get("exit_odds", entry_odds)  # Use current market
        pnl = self.hedge_engine.calculate_combined_pnl(
            entry_odds=entry_odds,
            entry_stakes=entry_stakes,
            exit_odds=exit_odds,
            winner_backed=backed_won,
            hedge_odds=hedge_odds,
            hedge_stakes=self.hedge_engine._calculate_hedge_stakes(entry_stakes, entry_odds),
            match_outcome="backed_won" if backed_won else "backed_lost"
        )

        return {
            "match_id": outcome.get("match_id"),
            "hedge_placed": True,
            "entry_pnl": pnl.entry_pnl,
            "hedge_pnl": pnl.hedge_pnl,
            "net_pnl": pnl.net_pnl,
            "hedge_helped": pnl.net_pnl > pnl.entry_pnl,
        }

    def _summarize_results(
        self,
        test_results: List[Dict],
        hedge_impact: List[Dict]
    ) -> Dict:
        """Summarize back-test results"""

        total_tested = len(test_results)

        # Anomaly detection stats
        matches_with_anomalies = sum(1 for r in test_results if r["num_anomalies"] > 0)
        high_severity_matches = sum(1 for r in test_results if r["high_severity_count"] > 0)
        medium_severity_matches = sum(1 for r in test_results if r["medium_severity_count"] > 0)

        # Accuracy stats
        correct_predictions = sum(1 for r in test_results if r["correct_prediction"])
        false_positives = sum(
            1 for r in test_results
            if r["num_anomalies"] > 0 and r["backed_won"]
        )

        # Hedge impact stats
        hedges_placed = len(hedge_impact)
        hedges_helped = sum(1 for h in hedge_impact if h.get("hedge_helped"))
        total_hedge_pnl = sum(h.get("hedge_pnl", 0) for h in hedge_impact)

        return {
            "summary": {
                "total_matches_tested": total_tested,
                "matches_with_anomalies": matches_with_anomalies,
                "anomaly_detection_rate": (
                    round(matches_with_anomalies / total_tested * 100, 1)
                    if total_tested > 0
                    else 0
                ),
                "false_positive_rate": (
                    round(false_positives / matches_with_anomalies * 100, 1)
                    if matches_with_anomalies > 0
                    else 0
                ),
            },
            "anomaly_detection": {
                "high_severity_matches": high_severity_matches,
                "medium_severity_matches": medium_severity_matches,
                "correct_predictions_with_anomaly": correct_predictions,
            },
            "hedge_impact": {
                "hedges_placed": hedges_placed,
                "hedges_helped": hedges_helped,
                "hedge_effectiveness": (
                    round(hedges_helped / hedges_placed * 100, 1)
                    if hedges_placed > 0
                    else 0
                ),
                "total_hedge_pnl": round(total_hedge_pnl, 2),
            },
            "threshold_recommendations": self._recommend_thresholds(test_results),
        }

    def _recommend_thresholds(self, results: List[Dict]) -> Dict:
        """Recommend threshold adjustments based on results"""

        # Check if false positive rate is too high
        false_positives = sum(
            1 for r in results
            if r["num_anomalies"] > 0 and r["backed_won"]
        )
        anomaly_matches = sum(1 for r in results if r["num_anomalies"] > 0)

        fp_rate = (false_positives / anomaly_matches * 100) if anomaly_matches > 0 else 0

        recommendations = []

        if fp_rate > 10:
            recommendations.append(
                "⚠️ False positive rate high (>10%) — increase thresholds to be more selective"
            )
        elif fp_rate < 2:
            recommendations.append(
                "✓ False positive rate low (<2%) — thresholds appropriate"
            )

        return {
            "current_false_positive_rate": round(fp_rate, 1),
            "target_false_positive_rate": 5.0,
            "recommendations": recommendations,
        }

    def _extract_progression_from_scorecard(self, outcome: Dict) -> List[Dict]:
        """
        Extract ball-by-ball progression from outcome scorecard.

        For now, return empty (would need full ball-by-ball data in outcomes).
        """
        # This would be populated if we had ball-by-ball data
        progression = outcome.get("live_progression")
        if not progression:
            return []
        return progression

    def _estimate_expected_progression(self, outcome: Dict) -> Dict:
        """
        Estimate expected progression based on match difficulty.

        Uses first innings score as baseline for estimating batting targets.
        """

        first_innings_score = outcome.get("first_innings_score", 150)
        first_innings_wickets = outcome.get("first_innings_wickets", 8)

        # Rough estimation based on typical phase breakdowns
        total_runs = first_innings_score + 5  # Assume small buffer

        return {
            "pp_runs": int(total_runs * 0.30),  # 30% in powerplay
            "pp_expected_rate": 8.5,
            "pp_wickets": 1.2,
            "mid_runs": int(total_runs * 0.40),  # 40% in middle
            "mid_expected_rate": 7.5,
            "mid_wickets": 2.1,
            "death_runs": int(total_runs * 0.30),  # 30% in death
            "death_expected_rate": 8.0,
            "death_wickets": 2.8,
        }

    def _has_required_fields(self, outcome: Dict) -> bool:
        """Check if outcome has required fields for testing"""
        required = ["match_id", "locked_team", "winner"]
        return all(outcome.get(field) for field in required)

    def generate_report(self) -> str:
        """Generate human-readable back-test report"""

        summary = self.backtest_on_all_matches(max_matches=500)

        report = f"""
================================================================================
LIVE DETECTION BACK-TEST REPORT
Date: {datetime.utcnow().isoformat()}
================================================================================

OVERALL RESULTS
───────────────
Total matches tested:        {summary['summary']['total_matches_tested']}
Matches with anomalies:      {summary['summary']['matches_with_anomalies']}
Detection rate:              {summary['summary']['anomaly_detection_rate']}%

ANOMALY DETECTION ACCURACY
──────────────────────────
False positive rate:         {summary['summary']['false_positive_rate']}%
   ✓ Target: <5%
   {'✓ PASS' if summary['summary']['false_positive_rate'] < 5 else '⚠️ FAIL'}

High severity matches:       {summary['anomaly_detection']['high_severity_matches']}
Medium severity matches:     {summary['anomaly_detection']['medium_severity_matches']}
Correct predictions:         {summary['anomaly_detection']['correct_predictions_with_anomaly']}

HEDGE EFFECTIVENESS
───────────────────
Hedges placed:               {summary['hedge_impact']['hedges_placed']}
Hedges helped:               {summary['hedge_impact']['hedges_helped']}
Effectiveness rate:          {summary['hedge_impact']['hedge_effectiveness']}%
Total hedge P&L:             {summary['hedge_impact']['total_hedge_pnl']:,.2f}

THRESHOLD RECOMMENDATIONS
─────────────────────────
{chr(10).join(summary['threshold_recommendations']['recommendations'])}

================================================================================
"""
        return report


# Example usage
if __name__ == "__main__":
    backtest = LiveDetectionBacktester()
    print(backtest.generate_report())
