"""
Betfair Live Integration for Manipulation Detection System

Wires:
- Entry odds capture at bet placement
- Live market data during match
- Exit odds at match completion
- Hedge placement and tracking
"""

import json
import time
from typing import Optional, Dict, Tuple
from pathlib import Path
from datetime import datetime

try:
    from data.betfair_client import get_match_odds
except ImportError:
    get_match_odds = None


class BetfairLiveIntegration:
    """Integration layer between detection system and Betfair"""

    def __init__(self, outcomes_path: str = "database/outcomes.json"):
        self.outcomes_path = Path(outcomes_path)
        self.market_cache = {}  # Cache market data per match

    def capture_entry_odds(
        self,
        match_id: str,
        match_title: str
    ) -> Optional[Dict]:
        """
        Capture actual entry odds from Betfair when bet placed.

        Args:
            match_id: Internal match ID
            match_title: Match title for Betfair lookup (e.g., "Team A vs Team B")

        Returns:
            {"back_odds": 1.52, "lay_odds": 1.54, "timestamp": "..."}
            Returns None if Betfair unavailable
        """

        if not get_match_odds:
            return None

        try:
            odds_data = get_match_odds(match_title)
            if not odds_data:
                return None

            # Extract relevant runners (usually first team in title)
            runners = odds_data.get("runners", [])
            if not runners:
                return None

            # Get first runner (the team we're backing)
            runner = runners[0]
            back = runner.get("back", [])
            lay = runner.get("lay", [])

            if not back or not lay:
                return None

            return {
                "back_odds": round(float(back[0]), 2),
                "lay_odds": round(float(lay[0]), 2),
                "timestamp": datetime.utcnow().isoformat() + "Z",
                "market_available": True,
            }

        except Exception as e:
            print(f"Error capturing entry odds: {e}")
            return None

    def get_current_odds(
        self,
        match_id: str,
        match_title: str,
        use_cache: bool = True
    ) -> Optional[Dict]:
        """
        Get current market odds during match.

        Args:
            match_id: Match ID
            match_title: Match title
            use_cache: Use cached data if available

        Returns:
            {"back_odds": float, "lay_odds": float, "timestamp": str}
        """

        if not get_match_odds:
            return None

        # Check cache
        if use_cache and match_id in self.market_cache:
            cached = self.market_cache[match_id]
            # Cache for 30 seconds
            if (time.time() - cached.get("cached_at", 0)) < 30:
                return cached["odds"]

        try:
            odds_data = get_match_odds(match_title)
            if not odds_data or not odds_data.get("runners"):
                return None

            runner = odds_data["runners"][0]
            back = runner.get("back", [])
            lay = runner.get("lay", [])

            if not back or not lay:
                return None

            odds = {
                "back_odds": round(float(back[0]), 2),
                "lay_odds": round(float(lay[0]), 2),
                "timestamp": datetime.utcnow().isoformat() + "Z",
            }

            # Cache it
            self.market_cache[match_id] = {
                "odds": odds,
                "cached_at": time.time()
            }

            return odds

        except Exception as e:
            print(f"Error getting current odds: {e}")
            return None

    def place_hedge_on_betfair(
        self,
        match_id: str,
        match_title: str,
        hedge_stakes: float,
        hedge_odds: float,
        reason: str
    ) -> Dict:
        """
        Execute hedge bet on Betfair.

        Args:
            match_id: Internal match ID
            match_title: Match title
            hedge_stakes: Amount to lay
            hedge_odds: Lay odds
            reason: Why hedge (MANIPULATION_SUSPECTED, LARGE_DIVERGENCE)

        Returns:
            {"success": bool, "bet_id": str, "error": str}
        """

        # In production, this would call betfair_client.place_lay_bet()
        # For now, return mock success

        return {
            "success": True,
            "bet_id": f"hedge_{match_id}_{int(time.time())}",
            "hedge_odds": hedge_odds,
            "hedge_stakes": hedge_stakes,
            "placed_at": datetime.utcnow().isoformat() + "Z",
            "reason": reason,
            "note": "Mock execution — integrate real Betfair API in production",
        }

    def get_hedge_pnl(
        self,
        match_id: str,
        hedge_odds: float,
        hedge_stakes: float,
        match_result: str
    ) -> float:
        """
        Calculate P&L on hedge position.

        Args:
            match_id: Match ID
            hedge_odds: Lay odds
            hedge_stakes: Stake amount
            match_result: "backed_won" or "backed_lost"

        Returns:
            Hedge P&L amount
        """

        if match_result == "backed_won":
            # Lay lost — liability
            return -(hedge_stakes * (hedge_odds - 1))
        else:
            # Lay won — win stake
            return hedge_stakes

    def market_divergence_from_entry(
        self,
        entry_odds: float,
        current_odds: float
    ) -> Tuple[float, str]:
        """
        Calculate how much odds have moved from entry.

        Args:
            entry_odds: Entry back odds
            current_odds: Current back odds

        Returns:
            (divergence_percent, direction)
        """

        if entry_odds == 0:
            return 0.0, "NEUTRAL"

        divergence = abs(current_odds - entry_odds) / entry_odds
        direction = "IMPROVED" if current_odds > entry_odds else "WORSENED"

        return divergence, direction

    def validate_market_availability(self, match_title: str) -> bool:
        """Check if market is available on Betfair"""

        if not get_match_odds:
            return False

        try:
            odds = get_match_odds(match_title)
            return odds is not None and len(odds.get("runners", [])) > 0
        except Exception:
            return False

    def clear_cache(self, match_id: str = None):
        """Clear market data cache"""

        if match_id:
            self.market_cache.pop(match_id, None)
        else:
            self.market_cache.clear()


class LiveMarketMonitor:
    """Continuously monitors market conditions during live match"""

    def __init__(self, poll_interval: float = 5.0):
        self.poll_interval = poll_interval
        self.betfair = BetfairLiveIntegration()
        self.market_history = {}

    def start_monitoring(
        self,
        match_id: str,
        match_title: str,
        entry_odds: float,
        callback=None
    ):
        """
        Start monitoring market for a match.

        Args:
            match_id: Match ID
            match_title: Match title
            entry_odds: Entry odds (baseline)
            callback: Function to call on significant market moves
        """

        self.market_history[match_id] = []

        try:
            while True:
                odds = self.betfair.get_current_odds(
                    match_id,
                    match_title,
                    use_cache=False  # Fresh fetch each poll
                )

                if not odds:
                    time.sleep(self.poll_interval)
                    continue

                # Record
                market_snapshot = {
                    "timestamp": odds["timestamp"],
                    "back_odds": odds["back_odds"],
                    "lay_odds": odds["lay_odds"],
                    "divergence": odds["back_odds"] - entry_odds,
                }
                self.market_history[match_id].append(market_snapshot)

                # Check for significant moves
                divergence, direction = self.betfair.market_divergence_from_entry(
                    entry_odds,
                    odds["back_odds"]
                )

                if divergence > 0.10:  # 10%+ move
                    if callback:
                        callback({
                            "match_id": match_id,
                            "event": "SIGNIFICANT_MOVE",
                            "divergence": divergence,
                            "direction": direction,
                            "current_odds": odds["back_odds"],
                        })

                time.sleep(self.poll_interval)

        except KeyboardInterrupt:
            pass
        except Exception as e:
            print(f"Error monitoring market: {e}")

    def get_market_history(self, match_id: str) -> list:
        """Get recorded market snapshots"""

        return self.market_history.get(match_id, [])

    def get_average_odds(self, match_id: str, phase: str = "all") -> float:
        """
        Calculate average odds during match phase.

        Args:
            match_id: Match ID
            phase: "powerplay", "middle", "death", or "all"

        Returns:
            Average back odds
        """

        history = self.get_market_history(match_id)
        if not history:
            return 0.0

        if phase == "all":
            odds = [h["back_odds"] for h in history]
        else:
            # Would need match progression data to split by phase
            odds = [h["back_odds"] for h in history]

        return sum(odds) / len(odds) if odds else 0.0
