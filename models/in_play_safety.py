"""
In-Play Safety Checks — Prevent backing collapsing teams

Rule: Never recommend backing a team that is:
1. Currently batting and in a losing position (wickets lost > runs scored ratio)
2. Chase situation and falling behind required rate significantly
3. Has inflated odds due to collapsing performance

Purpose: Higher odds ≠ value if team is actually losing
"""

def assess_batting_safety(runs: int, wickets: int, overs: float) -> dict:
    """Structured entry point (Jul 2026 — first actual wiring of this module).

    Same rules as is_team_collapsing() but takes explicit numbers instead of
    parsing the legacy 'banw' score string. Returns
    {recommendation: OK|CAUTION|AVOID, reason, run_rate}.
    """
    try:
        overs = float(overs or 0)
        if overs <= 0.5 or runs is None:
            return {"recommendation": "OK", "reason": "", "run_rate": 0.0}
        run_rate = runs / overs
        recommendation, reason = "OK", ""
        if overs >= 6 and run_rate < 4.0:
            recommendation = "CAUTION"
            reason = f"Slow scoring: {run_rate:.1f} RPO after {overs:.1f} overs"
        if overs <= 10 and wickets >= 3:
            recommendation = "AVOID"
            reason = f"Early collapse: {wickets} down inside {overs:.1f} overs"
        if wickets >= 3 and run_rate < 5.0:
            recommendation = "AVOID"
            reason = f"Collapsing: {runs}/{wickets} at {run_rate:.1f} RPO"
        return {"recommendation": recommendation, "reason": reason,
                "run_rate": round(run_rate, 2)}
    except Exception:
        return {"recommendation": "OK", "reason": "", "run_rate": 0.0}


def is_team_collapsing(match_data: dict) -> dict:
    """
    Analyze if batting team is collapsing.

    Returns:
        {
            'is_collapsing': bool,
            'reason': str,
            'run_rate': float,
            'wickets_lost': int,
            'runs': int,
            'overs': float,
            'recommendation': str  # "AVOID" | "CAUTION" | "OK"
        }
    """

    # Get current match state
    try:
        banw = match_data.get('banw', '')
        score_parts = banw.split('(')

        if len(score_parts) < 2:
            return {'recommendation': 'SKIP', 'reason': 'No score data'}

        # Parse score: "25/3 (6.2 overs)"
        runs_wickets = score_parts[0].strip().split('/')
        overs_str = score_parts[1].replace('overs)', '').strip()

        runs = int(runs_wickets[0])
        wickets = int(runs_wickets[1])
        overs = float(overs_str)

        # Calculate quality
        run_rate = runs / overs if overs > 0 else 0
        wickets_per_over = wickets / overs if overs > 0 else 0

        # COLLAPSE INDICATORS
        is_collapsing = False
        reason = ""
        recommendation = "OK"

        # Rule 1: Too many wickets early
        if overs <= 10 and wickets >= 3:
            is_collapsing = True
            reason = f"Early collapse: {wickets} wickets in {overs} overs"
            recommendation = "AVOID"

        # Rule 2: Very low run rate
        if run_rate < 4.0 and overs >= 6:
            is_collapsing = True
            reason = f"Slow run rate: {run_rate:.2f} per over"
            recommendation = "CAUTION"

        # Rule 3: Both conditions
        if wickets >= 3 and run_rate < 5.0:
            is_collapsing = True
            reason = f"Collapsing: {runs} runs, {wickets} wickets, RR {run_rate:.2f}"
            recommendation = "AVOID"

        return {
            'is_collapsing': is_collapsing,
            'reason': reason,
            'run_rate': round(run_rate, 2),
            'wickets_lost': wickets,
            'runs': runs,
            'overs': overs,
            'recommendation': recommendation
        }

    except Exception as e:
        return {'recommendation': 'SKIP', 'reason': f'Parse error: {e}'}


def validate_prediction(match_state: dict, prediction_team: str, locked_odds: float) -> dict:
    """
    Validate if a prediction is safe to recommend in current match state.

    Returns:
        {
            'is_safe': bool,
            'warning': str,
            'action': str  # "LOCK_PREDICTION" | "REVIEW" | "AVOID"
        }
    """

    if not match_state or 'is_in_play' not in match_state:
        return {'is_safe': True, 'action': 'LOCK_PREDICTION', 'warning': None}

    if not match_state.get('is_in_play'):
        # Pre-match prediction is locked
        return {'is_safe': True, 'action': 'LOCK_PREDICTION', 'warning': None}

    # IN-PLAY: Check if we're backing a collapsing team
    batting_team = match_state.get('batting_team', '')

    if batting_team.lower() == prediction_team.lower():
        # We predicted the team currently batting
        collapse_check = is_team_collapsing(match_state)

        if collapse_check.get('recommendation') == 'AVOID':
            return {
                'is_safe': False,
                'action': 'AVOID',
                'warning': f"Team {prediction_team} is {collapse_check.get('reason')}. DO NOT back at {locked_odds} odds."
            }
        elif collapse_check.get('recommendation') == 'CAUTION':
            return {
                'is_safe': False,
                'action': 'REVIEW',
                'warning': f"Team {prediction_team} showing weakness: {collapse_check.get('reason')}. Higher odds reflect real deterioration."
            }

    # Team is not currently batting - safer position
    return {'is_safe': True, 'action': 'LOCK_PREDICTION', 'warning': None}


# SAFEGUARD RULES
SAFEGUARD_RULES = {
    'early_collapse': {
        'condition': 'overs <= 10 AND wickets >= 3',
        'action': 'AVOID',
        'reason': 'Early wicket loss is critical'
    },
    'low_run_rate': {
        'condition': 'run_rate < 4.0 AND overs >= 6',
        'action': 'CAUTION',
        'reason': 'Below T20 par rate (6+)'
    },
    'dont_chase_odds': {
        'condition': 'is_backing_collapsing_team',
        'action': 'AVOID',
        'reason': 'Higher odds = team actually losing, not value'
    }
}
