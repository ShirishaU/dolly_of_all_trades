"""
Entry Point Tracking and Outcome Updates

Captures actual entry execution data (timestamp, odds, stakes)
Updates outcomes.json with entry tracking fields
Integrates with hedging and live detection systems
"""

import json
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional, List


class EntryTracker:
    """Records entry execution and manages outcome updates"""

    def __init__(self, outcomes_path: str = "database/outcomes.json"):
        self.outcomes_path = Path(outcomes_path)

    def record_entry_execution(
        self,
        match_id: str,
        locked_prob: float,
        entry_odds_back: float,
        entry_odds_lay: float,
        entry_stakes: float,
        entry_market_prob: Optional[float] = None
    ) -> Dict:
        """
        Record when a bet is actually placed.

        Args:
            match_id: Unique match ID
            locked_prob: Model's locked probability (0.0-1.0)
            entry_odds_back: Back odds at execution (e.g., 1.52)
            entry_odds_lay: Lay odds at execution (e.g., 1.54)
            entry_stakes: Amount staked in currency units
            entry_market_prob: Market's implied probability (1/odds)

        Returns:
            Entry execution record
        """

        # Calculate market probability if not provided
        if entry_market_prob is None:
            entry_market_prob = 1.0 / entry_odds_back

        # Calculate edge (locked prob vs market prob)
        entry_edge = locked_prob - entry_market_prob

        # Calculate slippage (difference between locked model prob and market at entry)
        entry_slippage = entry_edge

        entry_record = {
            "entry_timestamp": datetime.utcnow().isoformat() + "Z",
            "entry_odds_back": round(entry_odds_back, 2),
            "entry_odds_lay": round(entry_odds_lay, 2),
            "entry_stakes": round(entry_stakes, 2),
            "entry_market_prob": round(entry_market_prob, 4),
            "entry_edge": round(entry_edge, 4),
            "entry_slippage": round(entry_slippage, 4),
        }

        return entry_record

    def update_outcome_with_entry(
        self,
        match_id: str,
        entry_data: Dict
    ) -> bool:
        """
        Update an outcome record with entry execution data.

        Args:
            match_id: Match ID to find in outcomes.json
            entry_data: Entry record from record_entry_execution()

        Returns:
            True if successful, False if match not found
        """

        try:
            outcomes = self._load_outcomes()

            # Find match
            match_idx = None
            for idx, outcome in enumerate(outcomes):
                if outcome.get("match_id") == match_id:
                    match_idx = idx
                    break

            if match_idx is None:
                return False

            # Add entry fields
            for key, value in entry_data.items():
                outcomes[match_idx][key] = value

            # Save
            self._save_outcomes(outcomes)
            return True

        except Exception as e:
            print(f"Error updating outcome: {e}")
            return False

    def add_live_progression(
        self,
        match_id: str,
        progression_data: List[Dict]
    ) -> bool:
        """
        Add ball-by-ball progression to outcome.

        Args:
            match_id: Match ID
            progression_data: [{"over": 1.0, "runs": 8, "wickets": 0}, ...]

        Returns:
            True if successful
        """

        try:
            outcomes = self._load_outcomes()

            for outcome in outcomes:
                if outcome.get("match_id") == match_id:
                    outcome["live_progression"] = progression_data
                    self._save_outcomes(outcomes)
                    return True

            return False

        except Exception as e:
            print(f"Error adding progression: {e}")
            return False

    def add_anomalies_detected(
        self,
        match_id: str,
        anomalies: List[Dict]
    ) -> bool:
        """
        Record detected anomalies for match.

        Args:
            match_id: Match ID
            anomalies: List of AnomalyDetected dicts

        Returns:
            True if successful
        """

        try:
            outcomes = self._load_outcomes()

            for outcome in outcomes:
                if outcome.get("match_id") == match_id:
                    outcome["anomalies_detected"] = anomalies
                    self._save_outcomes(outcomes)
                    return True

            return False

        except Exception as e:
            print(f"Error adding anomalies: {e}")
            return False

    def record_hedge_placement(
        self,
        match_id: str,
        hedge_odds: float,
        hedge_stakes: float,
        hedge_reason: str,
        hedge_type: str = "LAY_OPPOSITE"
    ) -> bool:
        """
        Record hedge bet execution.

        Args:
            match_id: Match ID
            hedge_odds: Lay odds for hedge
            hedge_stakes: Amount of hedge
            hedge_reason: Why hedge was placed (MANIPULATION_SUSPECTED, LARGE_DIVERGENCE, etc)
            hedge_type: LAY_OPPOSITE or LAY_PARTIAL

        Returns:
            True if successful
        """

        try:
            outcomes = self._load_outcomes()

            for outcome in outcomes:
                if outcome.get("match_id") == match_id:
                    outcome["hedge_placed"] = True
                    outcome["hedge_odds"] = round(hedge_odds, 2)
                    outcome["hedge_stakes"] = round(hedge_stakes, 2)
                    outcome["hedge_timestamp"] = datetime.utcnow().isoformat() + "Z"
                    outcome["hedge_reason"] = hedge_reason
                    outcome["hedge_type"] = hedge_type
                    self._save_outcomes(outcomes)
                    return True

            return False

        except Exception as e:
            print(f"Error recording hedge: {e}")
            return False

    def record_exit(
        self,
        match_id: str,
        exit_odds: float,
        winner: str
    ) -> bool:
        """
        Record match exit and calculate P&L.

        Args:
            match_id: Match ID
            exit_odds: Final odds when exiting
            winner: Actual match winner

        Returns:
            True if successful
        """

        try:
            outcomes = self._load_outcomes()

            for outcome in outcomes:
                if outcome.get("match_id") == match_id:
                    locked_team = outcome.get("locked_team")
                    entry_stakes = outcome.get("entry_stakes", 0)
                    entry_odds = outcome.get("entry_odds_back", 0)
                    hedge_stakes = outcome.get("hedge_stakes", 0)
                    hedge_odds = outcome.get("hedge_odds", 0)

                    # Record exit
                    outcome["exit_odds"] = round(exit_odds, 2)
                    outcome["exit_timestamp"] = datetime.utcnow().isoformat() + "Z"

                    # Calculate P&L
                    backed_won = (winner == locked_team)

                    # Main bet P&L
                    if backed_won:
                        entry_pnl = entry_stakes * (exit_odds - 1)
                    else:
                        entry_pnl = -entry_stakes

                    # Hedge P&L
                    if hedge_stakes > 0:
                        if backed_won:
                            # Lay lost
                            hedge_pnl = -(hedge_stakes * (hedge_odds - 1))
                        else:
                            # Lay won
                            hedge_pnl = hedge_stakes
                    else:
                        hedge_pnl = 0.0

                    # Combined
                    net_pnl = entry_pnl + hedge_pnl
                    total_stakes = entry_stakes + hedge_stakes
                    roi_pct = (net_pnl / total_stakes * 100) if total_stakes > 0 else 0.0

                    outcome["entry_pnl"] = round(entry_pnl, 2)
                    outcome["hedge_pnl"] = round(hedge_pnl, 2)
                    outcome["net_pnl"] = round(net_pnl, 2)
                    outcome["roi_pct"] = round(roi_pct, 2)

                    self._save_outcomes(outcomes)
                    return True

            return False

        except Exception as e:
            print(f"Error recording exit: {e}")
            return False

    def get_entry_for_match(self, match_id: str) -> Optional[Dict]:
        """Get entry execution data for a match."""
        try:
            outcomes = self._load_outcomes()
            for outcome in outcomes:
                if outcome.get("match_id") == match_id:
                    return {
                        "entry_timestamp": outcome.get("entry_timestamp"),
                        "entry_odds_back": outcome.get("entry_odds_back"),
                        "entry_stakes": outcome.get("entry_stakes"),
                        "entry_market_prob": outcome.get("entry_market_prob"),
                    }
            return None
        except Exception:
            return None

    def _load_outcomes(self) -> List[Dict]:
        """Load outcomes.json"""
        if not self.outcomes_path.exists():
            return []
        with open(self.outcomes_path, "r") as f:
            return json.load(f)

    def _save_outcomes(self, outcomes: List[Dict]):
        """Save outcomes.json"""
        with open(self.outcomes_path, "w") as f:
            json.dump(outcomes, f, indent=2, sort_keys=False)


class EntryValidator:
    """Validates entry execution against model expectations"""

    @staticmethod
    def validate_edge(model_prob: float, entry_odds: float, min_edge: float = 0.02) -> Dict:
        """
        Validate that entry provides sufficient edge over market.

        Args:
            model_prob: Model's probability (0.0-1.0)
            entry_odds: Actual entry odds
            min_edge: Minimum edge required (0.02 = 2%)

        Returns:
            Validation result with edge details
        """

        market_prob = 1.0 / entry_odds
        actual_edge = model_prob - market_prob

        return {
            "valid": actual_edge >= min_edge,
            "model_prob": round(model_prob, 4),
            "market_prob": round(market_prob, 4),
            "actual_edge": round(actual_edge, 4),
            "min_required": min_edge,
            "message": (
                f"✓ Good edge: {actual_edge:.1%}" if actual_edge >= min_edge
                else f"✗ Insufficient edge: {actual_edge:.1%} < {min_edge:.1%}"
            ),
        }

    @staticmethod
    def validate_execution_quality(
        entry_odds: float,
        signal_odds: float,
        max_slippage: float = 0.05
    ) -> Dict:
        """
        Validate execution quality (slippage from signal to entry).

        Args:
            entry_odds: Actual entry odds
            signal_odds: Odds when signal locked
            max_slippage: Maximum acceptable slippage (0.05 = 5%)

        Returns:
            Validation result with slippage details
        """

        slippage = abs(entry_odds - signal_odds) / signal_odds if signal_odds > 0 else 0

        return {
            "acceptable": slippage <= max_slippage,
            "signal_odds": signal_odds,
            "entry_odds": entry_odds,
            "slippage_pct": round(slippage * 100, 2),
            "max_allowed": round(max_slippage * 100, 2),
            "message": (
                f"✓ Good execution: {slippage:.1%} slippage" if slippage <= max_slippage
                else f"✗ Poor execution: {slippage:.1%} slippage > {max_slippage:.1%}"
            ),
        }
