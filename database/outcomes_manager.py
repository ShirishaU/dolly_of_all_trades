"""
League-specific outcomes storage and retrieval.
Each league has its own JSON file in database/outcomes/LEAGUE_NAME/outcomes.json
This enables fast lookups for predictions without querying the entire database.
"""

import json
import threading
from pathlib import Path
from typing import Optional, Dict, List

_OUTCOMES_DIR = Path(__file__).parent / "outcomes"
_OUTCOMES_DIR.mkdir(exist_ok=True)
_lock = threading.Lock()


def _get_league_file(league: str) -> Path:
    """Get the outcomes file path for a specific league."""
    league_normalized = league.upper().replace(" ", "_")
    league_dir = _OUTCOMES_DIR / league_normalized
    league_dir.mkdir(exist_ok=True)
    return league_dir / "outcomes.json"


def _load_league_outcomes(league: str) -> Dict:
    """Load all outcomes for a specific league from its file."""
    file_path = _get_league_file(league)
    if not file_path.exists():
        return {}
    try:
        with open(file_path, 'r') as f:
            return json.load(f)
    except Exception:
        return {}


def _save_league_outcomes(league: str, outcomes: Dict):
    """Save outcomes for a specific league to its file."""
    file_path = _get_league_file(league)
    with _lock:
        try:
            with open(file_path, 'w') as f:
                json.dump(outcomes, f, indent=2)
        except Exception as e:
            print(f"[outcomes_manager] Failed to save {league} outcomes: {e}")


def log_match_outcome(match_id: str, league: str, outcome_record: dict):
    """
    Log a complete match outcome record to the league-specific file.

    Args:
        match_id: Match ID (string)
        league: League name (e.g., "IPL", "T20_BLAST", "MPPL")
        outcome_record: Complete outcome dict with all fields:
            - match_id, title, locked_team, locked_prob, calibrated_prob
            - strength, scenario_ok, skip_signal, locked_at_over, toss_known
            - entry_back, entry_lay, entry_implied_prob, entry_edge
            - market_prob, market_divergence, winner, correct, rain_affected
            - result, first_innings_score, first_innings_wickets, first_innings_team
            - second_innings_score, second_innings_wickets, second_innings_team
            - logged_at, and any additional fields
    """
    if not league:
        return

    league_outcomes = _load_league_outcomes(league)
    match_id_str = str(match_id)

    # Merge with existing if it exists, otherwise create new
    if match_id_str in league_outcomes:
        league_outcomes[match_id_str].update(outcome_record)
    else:
        league_outcomes[match_id_str] = outcome_record

    _save_league_outcomes(league, league_outcomes)


def get_match_outcome(match_id: str, league: str) -> Optional[Dict]:
    """
    Get outcome for a specific match in a league.

    Args:
        match_id: Match ID to look up
        league: League name

    Returns:
        Match outcome dict or None if not found
    """
    if not league:
        return None

    league_outcomes = _load_league_outcomes(league)
    return league_outcomes.get(str(match_id))


def get_league_outcomes(league: str) -> Dict:
    """Get all outcomes for a specific league."""
    return _load_league_outcomes(league)


def get_toss_data(match_id: str, league: str) -> Dict:
    """
    Get toss data for a specific match (fast lookup).

    Returns:
        {"toss_winner": str, "toss_choice": str} or empty dict
    """
    outcome = get_match_outcome(match_id, league)
    if not outcome:
        return {}

    return {
        "toss_winner": outcome.get("toss_winner", ""),
        "toss_choice": outcome.get("toss_choice", "")
    }


def list_leagues() -> List[str]:
    """List all leagues with stored outcomes."""
    try:
        leagues = [d.name for d in _OUTCOMES_DIR.iterdir() if d.is_dir()]
        return sorted(leagues)
    except Exception:
        return []


def outcomes_exist_for_league(league: str) -> bool:
    """Check if a league has stored outcomes."""
    file_path = _get_league_file(league)
    return file_path.exists() and file_path.stat().st_size > 0


def enrich_outcome_with_prediction(match_id: str, league: str, prediction_data: dict):
    """
    Enrich an existing outcome record with prediction data.
    Used to add locked predictions to completed match outcomes.

    Args:
        match_id: Match ID
        league: League name
        prediction_data: Dict with keys like locked_team, locked_prob, etc.
    """
    if not league:
        return

    outcome = get_match_outcome(str(match_id), league)
    if not outcome:
        return

    # Merge prediction data into outcome
    outcome.update(prediction_data)

    # Calculate correctness if we have locked team and winner. Exact string
    # equality is never right here: locked_team may be a short code ("KRL",
    # "SOUW") while winner is the full name from result text ("Kandy
    # Royals"), so `==` scored every short-code win as a miss. Use the
    # alias-aware matcher, both directions.
    if outcome.get("locked_team") and outcome.get("winner"):
        locked = outcome.get("locked_team", "").strip()
        actual = outcome.get("winner", "").strip()
        if actual.lower() == "tie":
            outcome["correct"] = None
        else:
            try:
                from config import team_matches as _tm
                outcome["correct"] = bool(_tm(locked, actual) or _tm(actual, locked))
            except Exception:
                outcome["correct"] = locked.lower() == actual.lower()

    # Save back
    log_match_outcome(str(match_id), league, outcome)
