"""
Fast toss data lookup for predictions.
Queries league-specific outcomes files instead of the main database.
"""

from typing import Optional, Tuple
from database.outcomes_manager import get_toss_data


def get_toss_for_match(match_id: str, league: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Fast toss lookup for a specific match.

    Args:
        match_id: Match ID
        league: League name (e.g., "IPL", "T20_BLAST")

    Returns:
        Tuple of (toss_winner, toss_choice) or (None, None) if not found
    """
    if not league or not match_id:
        return None, None

    toss = get_toss_data(str(match_id), league)
    return toss.get("toss_winner"), toss.get("toss_choice")


def toss_known(match_id: str, league: str) -> bool:
    """Check if toss is known for a match (fast check)."""
    toss_winner, _ = get_toss_for_match(match_id, league)
    return bool(toss_winner)


def get_batting_first_team(match_id: str, league: str) -> Optional[str]:
    """
    Get the team batting first if toss data is available.

    Args:
        match_id: Match ID
        league: League name

    Returns:
        Team name batting first or None
    """
    toss_winner, toss_choice = get_toss_for_match(match_id, league)
    if not toss_winner or not toss_choice:
        return None

    # toss_choice is "bat" or "bowl"
    # If winner chose to bat, they bat first
    # If winner chose to bowl, opponent bats first
    if toss_choice.lower() == "bat":
        return toss_winner
    else:
        # Return None - we'd need both team names to determine opponent
        # This is handled at the prediction engine level
        return None
