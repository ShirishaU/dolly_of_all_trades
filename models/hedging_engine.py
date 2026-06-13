"""
Hedging Engine for Live Match Risk Management

Decides when to place hedge bets (lay opposite side) to:
1. Reduce risk if match-fixing suspected
2. Lock in profit if divergence from projection large
3. Manage dual-position P&L (main bet + hedge)
"""

from dataclasses import dataclass
from typing import Optional, Tuple, Dict
from datetime import datetime


@dataclass
class HedgeRecommendation:
    """Recommendation to place a hedge bet"""
    should_hedge: bool
    trigger: str  # MANIPULATION_SUSPECTED, LARGE_DIVERGENCE, PROFIT_LOCK
    hedge_type: str  # LAY_OPPOSITE, LAY_PARTIAL
    hedge_odds: float
    hedge_stakes: float
    confidence: float  # 0.0-1.0
    rationale: str
    expected_outcome: str


@dataclass
class HedgeExecution:
    """Record of executed hedge bet"""
    hedge_timestamp: str
    hedge_odds: float
    hedge_stakes: float
    hedge_type: str
    reason: str
    status: str  # PLACED, PENDING, FAILED


@dataclass
class DualPositionPnL:
    """P&L from main bet + hedge combined"""
    entry_pnl: float  # Profit/loss on main bet
    hedge_pnl: float  # Profit/loss on hedge
    net_pnl: float  # Total
    roi_pct: float  # Return on initial stakes
    hedge_effectiveness: float  # Did hedge help? (0.0-1.0)


class HedgeEngine:
    """Manages hedging decisions and execution"""

    def __init__(self):
        # Hedging thresholds
        self.large_divergence_threshold = 0.15  # 15% from entry odds
        self.manipulation_severity_level = "HIGH"

        # Stake management
        self.hedge_stake_fraction = 0.5  # Hedge 50% of original stakes
        self.max_hedge_loss_pct = 0.10  # Risk max 10% on hedge

    def evaluate_hedge_need(
        self,
        entry_odds: float,
        current_odds: float,
        anomalies: list,
        match_phase: str
    ) -> HedgeRecommendation:
        """
        Evaluate if hedge is recommended given current match state.

        Args:
            entry_odds: Odds when main bet was placed (e.g., 1.52)
            current_odds: Current market odds (e.g., 1.45)
            anomalies: List of AnomalyDetected objects from live_detection
            match_phase: "powerplay", "middle", "death"

        Returns:
            HedgeRecommendation with decision and reasoning
        """

        # Check 1: High-severity anomalies
        high_severity = [a for a in anomalies if a.severity == "HIGH"]
        if high_severity:
            return HedgeRecommendation(
                should_hedge=True,
                trigger="MANIPULATION_SUSPECTED",
                hedge_type="LAY_OPPOSITE",
                hedge_odds=current_odds,
                hedge_stakes=self._calculate_hedge_stakes(1000, entry_odds),  # Assume 1000 base
                confidence=0.85,
                rationale=f"HIGH severity anomalies detected: {[a.type for a in high_severity]}",
                expected_outcome="Hedge offsets loss if match is rigged; keeps profit if legitimate"
            )

        # Check 2: Large divergence from entry odds
        odds_divergence = abs(current_odds - entry_odds) / entry_odds
        if odds_divergence > self.large_divergence_threshold:
            direction = "improved" if current_odds > entry_odds else "worsened"
            return HedgeRecommendation(
                should_hedge=True,
                trigger="LARGE_DIVERGENCE",
                hedge_type="LAY_PARTIAL",
                hedge_odds=current_odds,
                hedge_stakes=self._calculate_hedge_stakes(1000, entry_odds) * 0.7,
                confidence=0.70,
                rationale=f"Odds {direction} {odds_divergence:.0%} from entry ({entry_odds:.2f} → {current_odds:.2f})",
                expected_outcome="Lock in profit/minimize loss at favorable odds"
            )

        # Check 3: Multiple medium-severity anomalies
        medium_severity = [a for a in anomalies if a.severity == "MEDIUM"]
        if len(medium_severity) >= 2:
            return HedgeRecommendation(
                should_hedge=True,
                trigger="MULTIPLE_WARNINGS",
                hedge_type="LAY_PARTIAL",
                hedge_odds=current_odds,
                hedge_stakes=self._calculate_hedge_stakes(1000, entry_odds) * 0.5,
                confidence=0.60,
                rationale=f"Multiple medium anomalies: {[a.type for a in medium_severity]}",
                expected_outcome="Reduce risk while keeping profit potential"
            )

        # No hedge needed
        return HedgeRecommendation(
            should_hedge=False,
            trigger="NONE",
            hedge_type="NONE",
            hedge_odds=0.0,
            hedge_stakes=0.0,
            confidence=0.0,
            rationale="No suspicious patterns or significant divergence detected",
            expected_outcome="Continue with original bet"
        )

    def _calculate_hedge_stakes(self, base_stakes: float, entry_odds: float) -> float:
        """
        Calculate hedge stakes to lock profit or minimize loss.

        Formula: hedge_stakes = (base_stakes / entry_odds) * hedge_fraction
        """
        return (base_stakes / entry_odds) * self.hedge_stake_fraction

    def place_hedge(
        self,
        recommendation: HedgeRecommendation,
        match_id: str,
        betfair_client
    ) -> HedgeExecution:
        """
        Execute hedge bet on Betfair.

        Args:
            recommendation: HedgeRecommendation from evaluate_hedge_need()
            match_id: Betfair match ID
            betfair_client: Betfair API client

        Returns:
            HedgeExecution record
        """
        if not recommendation.should_hedge:
            return HedgeExecution(
                hedge_timestamp="",
                hedge_odds=0.0,
                hedge_stakes=0.0,
                hedge_type="NONE",
                reason="No hedge needed",
                status="SKIPPED"
            )

        try:
            # Place lay bet on Betfair
            result = betfair_client.place_lay_bet(
                match_id=match_id,
                odds=recommendation.hedge_odds,
                stakes=recommendation.hedge_stakes,
                reason=recommendation.trigger
            )

            return HedgeExecution(
                hedge_timestamp=datetime.utcnow().isoformat(),
                hedge_odds=recommendation.hedge_odds,
                hedge_stakes=recommendation.hedge_stakes,
                hedge_type=recommendation.hedge_type,
                reason=recommendation.trigger,
                status="PLACED"
            )

        except Exception as e:
            return HedgeExecution(
                hedge_timestamp=datetime.utcnow().isoformat(),
                hedge_odds=recommendation.hedge_odds,
                hedge_stakes=recommendation.hedge_stakes,
                hedge_type=recommendation.hedge_type,
                reason=recommendation.trigger,
                status=f"FAILED: {str(e)}"
            )

    def calculate_combined_pnl(
        self,
        entry_odds: float,
        entry_stakes: float,
        exit_odds: float,
        winner_backed: bool,
        hedge_odds: float = 0.0,
        hedge_stakes: float = 0.0,
        match_outcome: str = "backed_won"
    ) -> DualPositionPnL:
        """
        Calculate P&L from main bet + hedge combined.

        Args:
            entry_odds: Entry odds (e.g., 1.52)
            entry_stakes: Amount staked (e.g., 1000)
            exit_odds: Exit odds (e.g., 1.45)
            winner_backed: Was the backed team the actual winner?
            hedge_odds: Hedge lay odds (e.g., 1.54)
            hedge_stakes: Hedge stakes (e.g., 500)
            match_outcome: "backed_won", "backed_lost"

        Returns:
            DualPositionPnL with all P&L calculations
        """

        # Main bet P&L
        if match_outcome == "backed_won":
            entry_pnl = entry_stakes * (exit_odds - 1)
        else:
            entry_pnl = -entry_stakes

        # Hedge P&L (lay bet)
        if hedge_stakes > 0:
            if match_outcome == "backed_won":
                # Lay lost — we lose the liability
                hedge_pnl = -(hedge_stakes * (hedge_odds - 1))
            else:
                # Lay won — we win the stake
                hedge_pnl = hedge_stakes
        else:
            hedge_pnl = 0.0

        # Combined
        net_pnl = entry_pnl + hedge_pnl
        total_stakes = entry_stakes + hedge_stakes
        roi_pct = (net_pnl / total_stakes * 100) if total_stakes > 0 else 0.0

        # Hedge effectiveness (did it help?)
        hedge_effectiveness = 0.0
        if hedge_stakes > 0:
            # Effectiveness = how much hedge reduced loss
            unhedged_loss = -entry_stakes if match_outcome == "backed_lost" else 0
            if unhedged_loss < 0:
                hedge_effectiveness = min(1.0, abs(hedge_pnl / unhedged_loss))

        return DualPositionPnL(
            entry_pnl=entry_pnl,
            hedge_pnl=hedge_pnl,
            net_pnl=net_pnl,
            roi_pct=roi_pct,
            hedge_effectiveness=hedge_effectiveness
        )


class HedgeSimulator:
    """Back-test hedging effectiveness on historical data"""

    @staticmethod
    def simulate_hedge_on_match(
        match: Dict,
        entry_odds: float,
        entry_stakes: float,
        anomaly_over: float,
        hedge_odds_at_anomaly: float
    ) -> DualPositionPnL:
        """
        Simulate: What if we hedged at the anomaly over?

        Returns impact on P&L.
        """
        engine = HedgeEngine()

        # Assume hedge placed at anomaly, exit at final odds
        exit_odds = match.get('exit_odds', hedge_odds_at_anomaly)
        winner = match.get('winner')
        backed_team = match.get('locked_team')
        match_outcome = "backed_won" if winner == backed_team else "backed_lost"

        # Calculate with hedge
        hedge_stakes = engine._calculate_hedge_stakes(entry_stakes, entry_odds)

        pnl = engine.calculate_combined_pnl(
            entry_odds=entry_odds,
            entry_stakes=entry_stakes,
            exit_odds=exit_odds,
            winner_backed=(winner == backed_team),
            hedge_odds=hedge_odds_at_anomaly,
            hedge_stakes=hedge_stakes,
            match_outcome=match_outcome
        )

        return pnl
