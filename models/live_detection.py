"""
Live Match Manipulation Detection System

Detects suspicious patterns during live matches:
- Wicket clustering (3+ dismissals in 10 balls)
- Pace collapse/acceleration (>40% variance)
- Batter underperformance (SR <60% career average)
- Phase variance (>25% off projection)

Triggers hedging recommendations in real-time.
"""

from dataclasses import dataclass
from typing import List, Dict, Optional, Tuple
from datetime import datetime


@dataclass
class ProgressionData:
    """Ball-by-ball match progression"""
    over: float  # 0.1 = over 1 ball 1, 1.0 = end of over 1
    runs: int    # Runs in this over
    wickets: int # Wickets in this over
    run_rate: float # Current run rate


@dataclass
class AnomalyDetected:
    """Suspicious pattern found"""
    over: float
    type: str  # WICKET_CLUSTER, PACE_CHANGE, BATTER_UNDERPERF, PHASE_VARIANCE
    severity: str  # HIGH, MEDIUM, LOW
    message: str
    threshold_value: float
    actual_value: float
    recommended_action: str


class LiveMatchDetector:
    """Detects manipulation patterns during live matches"""

    def __init__(self):
        # Detection thresholds (tuned from back-tests)
        self.wicket_cluster_threshold = 3  # wickets in 10 balls
        self.wicket_cluster_window = 10  # balls

        self.pace_variance_threshold = 0.40  # 40% deviation

        self.batter_underperf_threshold = 0.60  # 60% of career SR

        self.phase_variance_threshold = 0.25  # 25% of expected

        self.false_positive_budget = 0.05  # Allow 5% false positives

    def detect_anomalies(
        self,
        live_progression: List[Dict],
        expected_progression: Dict,
        match_data: Dict
    ) -> List[AnomalyDetected]:
        """
        Run all detection algorithms on live match data.

        Args:
            live_progression: [{over: 1.0, runs: 8, wickets: 0}, ...]
            expected_progression: {"pp_runs": 50, "pp_wickets": 1.2, ...}
            match_data: Match info (batters, bowlers, career stats, etc)

        Returns:
            List of detected anomalies with severity
        """
        anomalies = []

        if not live_progression:
            return anomalies

        current_over = live_progression[-1]['over']

        # Check each detection algorithm
        wicket_anomaly = self._check_wicket_cluster(live_progression, current_over)
        if wicket_anomaly:
            anomalies.append(wicket_anomaly)

        pace_anomaly = self._check_pace_change(live_progression, expected_progression)
        if pace_anomaly:
            anomalies.append(pace_anomaly)

        if current_over <= 6:  # Only during PP
            pp_anomaly = self._check_phase_variance(
                live_progression,
                expected_progression,
                phase="powerplay"
            )
            if pp_anomaly:
                anomalies.append(pp_anomaly)

        elif current_over <= 15:  # Middle overs
            mid_anomaly = self._check_phase_variance(
                live_progression,
                expected_progression,
                phase="middle"
            )
            if mid_anomaly:
                anomalies.append(mid_anomaly)

        # Batter performance check (requires current batter data)
        if 'current_batter' in match_data:
            batter_anomaly = self._check_batter_underperformance(
                live_progression,
                match_data
            )
            if batter_anomaly:
                anomalies.append(batter_anomaly)

        return anomalies

    def _check_wicket_cluster(
        self,
        progression: List[Dict],
        current_over: float
    ) -> Optional[AnomalyDetected]:
        """
        Detect: 3+ wickets in 10 balls (suspicious collapse)

        Normal variance: ~0-1 wicket per 10 balls
        Suspicious: 3+ wickets indicates possible fix
        """
        if current_over < 1.0:
            return None  # Too early to judge

        # Get last 10 balls worth of data
        # Approximate: last 1 over worth (6 balls) + partial previous over
        recent_data = progression[-2:] if len(progression) >= 2 else progression

        wickets_in_window = sum(d.get('wickets', 0) for d in recent_data)

        if wickets_in_window >= self.wicket_cluster_threshold:
            return AnomalyDetected(
                over=current_over,
                type="WICKET_CLUSTER",
                severity="HIGH",
                message=f"Wicket cluster detected: {wickets_in_window} wickets in recent overs",
                threshold_value=self.wicket_cluster_threshold,
                actual_value=wickets_in_window,
                recommended_action="HEDGE_IMMEDIATELY"
            )

        return None

    def _check_pace_change(
        self,
        progression: List[Dict],
        expected: Dict
    ) -> Optional[AnomalyDetected]:
        """
        Detect: Run rate variance >40% from expected.

        Normal variance: ±15%
        Suspicious: >40% suggests artificial collapse or acceleration
        """
        if len(progression) < 2:
            return None  # Too early

        current_over = progression[-1]['over']

        # Calculate actual run rate
        total_runs = sum(d.get('runs', 0) for d in progression)
        actual_rate = total_runs / current_over if current_over > 0 else 0

        # Get expected rate for this phase
        if current_over <= 6:
            expected_rate = expected.get('pp_expected_rate', 8.5)
        elif current_over <= 15:
            expected_rate = expected.get('mid_expected_rate', 7.5)
        else:
            expected_rate = expected.get('death_expected_rate', 8.0)

        # Calculate variance
        variance = abs(actual_rate - expected_rate) / expected_rate if expected_rate > 0 else 0

        if variance > self.pace_variance_threshold:
            severity = "HIGH" if variance > 0.60 else "MEDIUM"
            return AnomalyDetected(
                over=current_over,
                type="PACE_CHANGE",
                severity=severity,
                message=f"Pace change: {actual_rate:.1f} RPO vs expected {expected_rate:.1f}",
                threshold_value=self.pace_variance_threshold,
                actual_value=variance,
                recommended_action="CHECK_MARKET" if severity == "MEDIUM" else "HEDGE"
            )

        return None

    def _check_batter_underperformance(
        self,
        progression: List[Dict],
        match_data: Dict
    ) -> Optional[AnomalyDetected]:
        """
        Detect: Current batter SR significantly below career average.

        Normal variance: ±20%
        Suspicious: SR <60% of career average indicates possible fix
        """
        current_batter = match_data.get('current_batter')
        if not current_batter:
            return None

        career_sr = current_batter.get('career_sr', 130)
        current_balls = current_batter.get('balls_faced', 0)
        current_runs = current_batter.get('runs', 0)

        if current_balls < 5:
            return None  # Too few balls to judge

        current_sr = (current_runs / current_balls * 100) if current_balls > 0 else 0

        sr_ratio = current_sr / career_sr if career_sr > 0 else 1.0

        if sr_ratio < self.batter_underperf_threshold:
            return AnomalyDetected(
                over=match_data.get('current_over', 0),
                type="BATTER_UNDERPERF",
                severity="MEDIUM",
                message=f"{current_batter.get('name', 'Batter')} SR {current_sr:.0f} vs career {career_sr:.0f}",
                threshold_value=self.batter_underperf_threshold,
                actual_value=sr_ratio,
                recommended_action="MONITOR"
            )

        return None

    def _check_phase_variance(
        self,
        progression: List[Dict],
        expected: Dict,
        phase: str
    ) -> Optional[AnomalyDetected]:
        """
        Detect: Phase runs variance >25% from expected.

        Phases: powerplay (1-6), middle (7-15), death (16-20)
        Normal variance: ±15%
        Suspicious: >25% suggests artificial manipulation
        """
        current_over = progression[-1]['over']

        # Calculate phase runs
        if phase == "powerplay":
            phase_data = [d for d in progression if d['over'] <= 6]
            expected_runs = expected.get('pp_runs', 50)
            phase_name = "Powerplay"
        elif phase == "middle":
            phase_data = [d for d in progression if 6 < d['over'] <= 15]
            expected_runs = expected.get('mid_runs', 62)
            phase_name = "Middle overs"
        else:  # death
            phase_data = [d for d in progression if d['over'] > 15]
            expected_runs = expected.get('death_runs', 65)
            phase_name = "Death overs"

        if not phase_data:
            return None

        actual_runs = sum(d.get('runs', 0) for d in phase_data)
        variance = abs(actual_runs - expected_runs) / expected_runs if expected_runs > 0 else 0

        if variance > self.phase_variance_threshold:
            severity = "HIGH" if variance > 0.40 else "MEDIUM"
            return AnomalyDetected(
                over=current_over,
                type="PHASE_VARIANCE",
                severity=severity,
                message=f"{phase_name}: {actual_runs} runs vs expected {expected_runs}",
                threshold_value=self.phase_variance_threshold,
                actual_value=variance,
                recommended_action="HEDGE" if severity == "HIGH" else "MONITOR"
            )

        return None

    def should_trigger_hedge(self, anomalies: List[AnomalyDetected]) -> Tuple[bool, str]:
        """
        Decide if any detected anomaly warrants immediate hedge.

        Returns:
            (should_hedge: bool, reason: str)
        """
        high_severity = [a for a in anomalies if a.severity == "HIGH"]

        if high_severity:
            reason = f"HIGH severity: {high_severity[0].type}"
            return True, reason

        # Multiple MEDIUM anomalies also trigger hedge
        medium_severity = [a for a in anomalies if a.severity == "MEDIUM"]
        if len(medium_severity) >= 2:
            return True, f"Multiple anomalies: {[a.type for a in medium_severity]}"

        return False, "No hedge needed"


class ProgressionSimulator:
    """Simulates live progression for back-testing"""

    @staticmethod
    def simulate_progression_from_historical(
        historical_match: Dict,
        stop_at_over: float
    ) -> List[Dict]:
        """
        Extract ball-by-ball progression up to a given over.

        Used for back-testing detection algorithms.
        """
        progression = []

        # Extract from historical match data
        ball_by_ball = historical_match.get('ball_by_ball', [])

        for ball_data in ball_by_ball:
            over = ball_data.get('over', 0)
            if over > stop_at_over:
                break

            progression.append({
                'over': over,
                'runs': ball_data.get('runs', 0),
                'wickets': 1 if ball_data.get('is_wicket', False) else 0,
                'run_rate': sum(b.get('runs', 0) for b in ball_by_ball[:ball_by_ball.index(ball_data) + 1]) / over if over > 0 else 0
            })

        return progression
