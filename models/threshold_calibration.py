"""
Detection Threshold Calibration

Analyzes historical matches to calibrate detection thresholds.
Targets: False positive rate <5%, Detection accuracy >60%
"""

import json
from pathlib import Path
from typing import List, Dict, Tuple
from datetime import datetime

from models.live_detection import LiveMatchDetector, AnomalyDetected


class ThresholdCalibrator:
    """Calibrates detection thresholds on historical data"""

    def __init__(self, outcomes_path: str = "database/outcomes.json"):
        self.outcomes_path = Path(outcomes_path)
        self.detector = LiveMatchDetector()

    def load_outcomes(self) -> List[Dict]:
        """Load all outcomes"""
        if not self.outcomes_path.exists():
            return []
        with open(self.outcomes_path, "r") as f:
            return json.load(f)

    def analyze_threshold_sensitivity(
        self,
        parameter: str,
        test_values: List[float],
        max_matches: int = 500
    ) -> Dict:
        """
        Test different threshold values to find optimal setting.

        Args:
            parameter: "wicket_cluster", "pace_variance", "phase_variance"
            test_values: Values to test (e.g., [2, 3, 4, 5])
            max_matches: Limit to N matches

        Returns:
            Analysis showing false positive rate at each threshold
        """

        outcomes = self.load_outcomes()[:max_matches]

        results = {}

        for test_value in test_values:
            # Set threshold
            if parameter == "wicket_cluster":
                self.detector.wicket_cluster_threshold = test_value
            elif parameter == "pace_variance":
                self.detector.pace_variance_threshold = test_value
            elif parameter == "phase_variance":
                self.detector.phase_variance_threshold = test_value

            # Test on all matches
            false_positives = 0
            total_tested = 0

            for outcome in outcomes:
                if not self._has_required_fields(outcome):
                    continue

                total_tested += 1

                # Get match result
                locked_team = outcome.get("locked_team")
                winner = outcome.get("winner")
                backed_won = (winner == locked_team)

                # Simulate progression (placeholder)
                progression = self._extract_progression(outcome)
                if not progression:
                    continue

                # Run detection
                anomalies = self.detector.detect_anomalies(
                    live_progression=progression,
                    expected_progression={},
                    match_data={}
                )

                # Check for false positive
                # False positive: anomaly detected but backed team won
                if anomalies and backed_won:
                    false_positives += 1

            # Calculate rate
            fp_rate = (false_positives / total_tested * 100) if total_tested > 0 else 0

            results[test_value] = {
                "false_positives": false_positives,
                "total_tested": total_tested,
                "false_positive_rate": round(fp_rate, 2),
                "acceptable": fp_rate < 5.0,
            }

        return results

    def calibrate_all_thresholds(
        self,
        max_matches: int = 500
    ) -> Dict:
        """
        Find optimal threshold settings for all detection algorithms.

        Returns:
            Recommended thresholds with rationale
        """

        print("Calibrating detection thresholds on {} matches...".format(
            min(max_matches, len(self.load_outcomes()))
        ))

        # Test ranges
        wicket_analysis = self.analyze_threshold_sensitivity(
            "wicket_cluster",
            test_values=[2, 3, 4, 5],
            max_matches=max_matches
        )

        pace_analysis = self.analyze_threshold_sensitivity(
            "pace_variance",
            test_values=[0.30, 0.35, 0.40, 0.50, 0.60],
            max_matches=max_matches
        )

        phase_analysis = self.analyze_threshold_sensitivity(
            "phase_variance",
            test_values=[0.20, 0.25, 0.30, 0.40],
            max_matches=max_matches
        )

        # Find optimal values (highest threshold that keeps FP <5%)
        wicket_optimal = self._find_optimal_threshold(wicket_analysis)
        pace_optimal = self._find_optimal_threshold(pace_analysis)
        phase_optimal = self._find_optimal_threshold(phase_analysis)

        return {
            "calibration_date": datetime.utcnow().isoformat(),
            "total_matches_tested": max_matches,
            "wicket_cluster": {
                "analysis": wicket_analysis,
                "recommended": wicket_optimal["value"],
                "false_positive_rate": wicket_optimal["fp_rate"],
                "rationale": wicket_optimal["rationale"],
            },
            "pace_variance": {
                "analysis": pace_analysis,
                "recommended": pace_optimal["value"],
                "false_positive_rate": pace_optimal["fp_rate"],
                "rationale": pace_optimal["rationale"],
            },
            "phase_variance": {
                "analysis": phase_analysis,
                "recommended": phase_optimal["value"],
                "false_positive_rate": phase_optimal["fp_rate"],
                "rationale": phase_optimal["rationale"],
            },
        }

    def _find_optimal_threshold(self, analysis: Dict) -> Dict:
        """Find threshold with acceptable FP rate"""

        # Find highest threshold with FP rate <5%
        acceptable = {
            k: v for k, v in analysis.items()
            if v.get("false_positive_rate", 100) < 5.0
        }

        if not acceptable:
            # If none acceptable, find lowest FP rate
            best_value = min(
                analysis.keys(),
                key=lambda k: analysis[k].get("false_positive_rate", 100)
            )
            return {
                "value": best_value,
                "fp_rate": analysis[best_value]["false_positive_rate"],
                "rationale": f"No threshold has <5% FP rate; selected {best_value} with lowest FP rate",
            }

        # Among acceptable, pick highest (most selective)
        best_value = max(
            acceptable.keys(),
            key=lambda k: float(k) if isinstance(k, (int, float)) else 0
        )

        return {
            "value": best_value,
            "fp_rate": analysis[best_value]["false_positive_rate"],
            "rationale": f"Threshold {best_value} gives {analysis[best_value]['false_positive_rate']:.1f}% FP rate",
        }

    def generate_calibration_report(self, max_matches: int = 500) -> str:
        """Generate human-readable calibration report"""

        calibration = self.calibrate_all_thresholds(max_matches)

        report = f"""
================================================================================
DETECTION THRESHOLD CALIBRATION REPORT
Date: {calibration['calibration_date']}
Matches Tested: {calibration['total_matches_tested']}
================================================================================

WICKET CLUSTER THRESHOLD
────────────────────────
Recommended: {calibration['wicket_cluster']['recommended']} (wickets in 10 balls)
False Positive Rate: {calibration['wicket_cluster']['false_positive_rate']:.1f}%
Rationale: {calibration['wicket_cluster']['rationale']}

Analysis across test values:
"""

        for value, stats in calibration['wicket_cluster']['analysis'].items():
            report += f"  {value}: {stats['false_positive_rate']:.1f}% FP ({stats['false_positives']}/{stats['total_tested']} matches)\n"

        report += f"""
PACE VARIANCE THRESHOLD
──────────────────────
Recommended: {calibration['pace_variance']['recommended']:.2f} ({calibration['pace_variance']['recommended']*100:.0f}% variance)
False Positive Rate: {calibration['pace_variance']['false_positive_rate']:.1f}%
Rationale: {calibration['pace_variance']['rationale']}

Analysis across test values:
"""

        for value, stats in calibration['pace_variance']['analysis'].items():
            report += f"  {value:.2f}: {stats['false_positive_rate']:.1f}% FP ({stats['false_positives']}/{stats['total_tested']} matches)\n"

        report += f"""
PHASE VARIANCE THRESHOLD
───────────────────────
Recommended: {calibration['phase_variance']['recommended']:.2f} ({calibration['phase_variance']['recommended']*100:.0f}% variance)
False Positive Rate: {calibration['phase_variance']['false_positive_rate']:.1f}%
Rationale: {calibration['phase_variance']['rationale']}

Analysis across test values:
"""

        for value, stats in calibration['phase_variance']['analysis'].items():
            report += f"  {value:.2f}: {stats['false_positive_rate']:.1f}% FP ({stats['false_positives']}/{stats['total_tested']} matches)\n"

        report += f"""
================================================================================
RECOMMENDATION
──────────────
Update LiveMatchDetector with recommended thresholds:

    detector.wicket_cluster_threshold = {calibration['wicket_cluster']['recommended']}
    detector.pace_variance_threshold = {calibration['pace_variance']['recommended']:.2f}
    detector.phase_variance_threshold = {calibration['phase_variance']['recommended']:.2f}

This configuration targets <5% false positive rate while maintaining
detection sensitivity for suspicious match patterns.

================================================================================
"""

        return report

    def _extract_progression(self, outcome: Dict) -> List[Dict]:
        """Extract progression from outcome (placeholder)"""
        # Would use live_progression if available
        return outcome.get("live_progression", [])

    def _has_required_fields(self, outcome: Dict) -> bool:
        """Check if outcome has required fields"""
        required = ["match_id", "locked_team", "winner"]
        return all(outcome.get(field) for field in required)

    def apply_recommended_thresholds(self):
        """Update detector with recommended thresholds"""

        calibration = self.calibrate_all_thresholds()

        self.detector.wicket_cluster_threshold = calibration['wicket_cluster']['recommended']
        self.detector.pace_variance_threshold = calibration['pace_variance']['recommended']
        self.detector.phase_variance_threshold = calibration['phase_variance']['recommended']

        return calibration


# Example usage
if __name__ == "__main__":
    calibrator = ThresholdCalibrator()
    print(calibrator.generate_calibration_report(max_matches=500))
