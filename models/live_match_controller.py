"""
Live Match Controller - Master Orchestration

Coordinates all live match systems:
- Entry tracking
- Live detection
- Hedging
- Exit management
"""

import json
from pathlib import Path
from typing import Dict, Optional, Tuple
from datetime import datetime

from models.live_detection import LiveMatchDetector
from models.hedging_engine import HedgeEngine
from models.entry_tracker import EntryTracker
from models.betfair_live_integration import BetfairLiveIntegration


class LiveMatchController:
    """Master controller for live match operations"""

    def __init__(self):
        self.detector = LiveMatchDetector()
        self.hedge_engine = HedgeEngine()
        self.entry_tracker = EntryTracker()
        self.betfair = BetfairLiveIntegration()

        # Active match tracking
        self.active_matches = {}

    def start_live_match(
        self,
        match_id: str,
        match_title: str,
        locked_prob: float,
        entry_stakes: float
    ) -> Dict:
        """
        Initialize live tracking for a match.

        Called when bet is placed at market.

        Args:
            match_id: Internal match ID
            match_title: Match title (for Betfair lookup)
            locked_prob: Model's locked probability
            entry_stakes: Stake amount

        Returns:
            Match tracking record
        """

        # Capture entry from Betfair
        entry_odds = self.betfair.capture_entry_odds(match_id, match_title)

        if not entry_odds:
            return {
                "success": False,
                "error": "Could not capture entry odds from Betfair",
            }

        # Record entry execution
        entry_data = self.entry_tracker.record_entry_execution(
            match_id=match_id,
            locked_prob=locked_prob,
            entry_odds_back=entry_odds["back_odds"],
            entry_odds_lay=entry_odds["lay_odds"],
            entry_stakes=entry_stakes,
        )

        # Update outcome
        self.entry_tracker.update_outcome_with_entry(match_id, entry_data)

        # Track match
        self.active_matches[match_id] = {
            "match_title": match_title,
            "locked_prob": locked_prob,
            "entry_odds": entry_odds["back_odds"],
            "entry_stakes": entry_stakes,
            "entry_timestamp": entry_odds["timestamp"],
            "progression": [],
            "anomalies": [],
            "hedge_placed": False,
            "status": "LIVE",
        }

        return {
            "success": True,
            "match_id": match_id,
            "entry_odds": entry_odds["back_odds"],
            "entry_stakes": entry_stakes,
            "entry_edge": entry_data["entry_edge"],
            "message": "Match tracking started",
        }

    def process_live_update(
        self,
        match_id: str,
        progression_data: Dict
    ) -> Dict:
        """
        Process ball-by-ball update during match.

        Called after each ball/over.

        Args:
            match_id: Match ID
            progression_data: {"over": 2.5, "runs": 4, "wickets": 0}

        Returns:
            Analysis and recommendations
        """

        if match_id not in self.active_matches:
            return {"error": "Match not tracked"}

        match = self.active_matches[match_id]

        # Record progression
        match["progression"].append(progression_data)
        self.entry_tracker.add_live_progression(match_id, match["progression"])

        # Run detection
        anomalies = self.detector.detect_anomalies(
            live_progression=match["progression"],
            expected_progression={},  # Would populate from model projection
            match_data={}
        )

        match["anomalies"] = anomalies

        # Get current odds
        current_odds = self.betfair.get_current_odds(
            match_id,
            match["match_title"]
        )

        result = {
            "match_id": match_id,
            "over": progression_data.get("over"),
            "anomalies_detected": len(anomalies),
            "current_odds": current_odds["back_odds"] if current_odds else None,
            "hedge_recommendation": None,
            "action_taken": None,
        }

        # Check if anomalies warrant hedge
        should_hedge, reason = self.detector.should_trigger_hedge(anomalies)

        if should_hedge and not match["hedge_placed"]:
            # Recommend hedge
            recommendation = self.hedge_engine.evaluate_hedge_need(
                entry_odds=match["entry_odds"],
                current_odds=current_odds["back_odds"] if current_odds else match["entry_odds"],
                anomalies=anomalies,
                match_phase=self._get_match_phase(progression_data.get("over", 0))
            )

            result["hedge_recommendation"] = {
                "recommended": recommendation.should_hedge,
                "trigger": recommendation.trigger,
                "hedge_type": recommendation.hedge_type,
                "suggested_stakes": recommendation.hedge_stakes,
                "confidence": recommendation.confidence,
                "rationale": recommendation.rationale,
            }

        # Record anomalies
        self.entry_tracker.add_anomalies_detected(
            match_id,
            [
                {
                    "over": a.over,
                    "type": a.type,
                    "severity": a.severity,
                    "message": a.message,
                }
                for a in anomalies
            ]
        )

        return result

    def place_hedge(
        self,
        match_id: str,
        approve: bool = True
    ) -> Dict:
        """
        Execute hedge based on recommendation.

        Args:
            match_id: Match ID
            approve: User approval to place hedge

        Returns:
            Hedge execution result
        """

        if match_id not in self.active_matches:
            return {"error": "Match not tracked"}

        if not approve:
            return {"status": "SKIPPED", "reason": "Not approved by user"}

        match = self.active_matches[match_id]

        if match["hedge_placed"]:
            return {"status": "ALREADY_PLACED"}

        # Get current odds
        current_odds = self.betfair.get_current_odds(
            match_id,
            match["match_title"]
        )

        if not current_odds:
            return {"error": "Could not fetch current odds"}

        # Calculate hedge
        recommendation = self.hedge_engine.evaluate_hedge_need(
            entry_odds=match["entry_odds"],
            current_odds=current_odds["back_odds"],
            anomalies=match["anomalies"],
            match_phase=self._get_match_phase(0)
        )

        # Execute on Betfair
        hedge_result = self.betfair.place_hedge_on_betfair(
            match_id=match_id,
            match_title=match["match_title"],
            hedge_stakes=recommendation.hedge_stakes,
            hedge_odds=recommendation.hedge_odds,
            reason=recommendation.trigger
        )

        if hedge_result["success"]:
            # Record in outcome
            self.entry_tracker.record_hedge_placement(
                match_id=match_id,
                hedge_odds=recommendation.hedge_odds,
                hedge_stakes=recommendation.hedge_stakes,
                hedge_reason=recommendation.trigger,
                hedge_type=recommendation.hedge_type
            )

            match["hedge_placed"] = True

            return {
                "success": True,
                "hedge_odds": recommendation.hedge_odds,
                "hedge_stakes": recommendation.hedge_stakes,
                "expected_pnl_if_loss": recommendation.hedge_stakes,
            }
        else:
            return {
                "success": False,
                "error": hedge_result.get("error", "Betfair placement failed"),
            }

    def end_match(
        self,
        match_id: str,
        winner: str
    ) -> Dict:
        """
        Finalize match and calculate P&L.

        Called when match ends.

        Args:
            match_id: Match ID
            winner: Actual match winner

        Returns:
            Final P&L summary
        """

        if match_id not in self.active_matches:
            return {"error": "Match not tracked"}

        match = self.active_matches[match_id]

        # Get final odds (market at match end)
        current_odds = self.betfair.get_current_odds(
            match_id,
            match["match_title"]
        )

        exit_odds = current_odds["back_odds"] if current_odds else match["entry_odds"]

        # Record exit
        self.entry_tracker.record_exit(
            match_id=match_id,
            exit_odds=exit_odds,
            winner=winner
        )

        # Mark as done
        match["status"] = "COMPLETED"

        # Get final P&L from outcome
        outcomes = self.entry_tracker._load_outcomes()
        pnl_data = {}
        for outcome in outcomes:
            if outcome.get("match_id") == match_id:
                pnl_data = {
                    "entry_pnl": outcome.get("entry_pnl"),
                    "hedge_pnl": outcome.get("hedge_pnl"),
                    "net_pnl": outcome.get("net_pnl"),
                    "roi_pct": outcome.get("roi_pct"),
                }
                break

        return {
            "success": True,
            "match_id": match_id,
            "winner": winner,
            "final_odds": exit_odds,
            "pnl": pnl_data,
            "match_status": "COMPLETED",
        }

    def get_match_status(self, match_id: str) -> Optional[Dict]:
        """Get current status of a match"""

        if match_id not in self.active_matches:
            return None

        return self.active_matches[match_id]

    def get_all_active_matches(self) -> Dict:
        """Get all currently tracked matches"""

        return self.active_matches

    def _get_match_phase(self, over: float) -> str:
        """Determine match phase from over number"""

        if over <= 6:
            return "powerplay"
        elif over <= 15:
            return "middle"
        else:
            return "death"


class MatchOperationLog:
    """Audit trail for all match operations"""

    def __init__(self, log_file: str = "database/match_operations.jsonl"):
        self.log_file = Path(log_file)

    def log_operation(
        self,
        operation_type: str,
        match_id: str,
        details: Dict
    ):
        """Log an operation for audit trail"""

        record = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "operation": operation_type,
            "match_id": match_id,
            "details": details,
        }

        # Append to log
        with open(self.log_file, "a") as f:
            f.write(json.dumps(record) + "\n")

    def get_match_operations(self, match_id: str) -> list:
        """Get all operations for a match"""

        if not self.log_file.exists():
            return []

        operations = []
        with open(self.log_file, "r") as f:
            for line in f:
                record = json.loads(line)
                if record.get("match_id") == match_id:
                    operations.append(record)

        return operations


# Example usage
if __name__ == "__main__":
    # Initialize controller
    controller = LiveMatchController()

    # Start match
    result = controller.start_live_match(
        match_id="test_match_001",
        match_title="Team A vs Team B",
        locked_prob=0.68,
        entry_stakes=1000
    )
    print(f"Match started: {result}")

    # Simulate live update
    update = controller.process_live_update(
        match_id="test_match_001",
        progression_data={"over": 1.0, "runs": 8, "wickets": 0}
    )
    print(f"Update processed: {update}")

    # End match
    end_result = controller.end_match(
        match_id="test_match_001",
        winner="Team A"
    )
    print(f"Match ended: {end_result}")
