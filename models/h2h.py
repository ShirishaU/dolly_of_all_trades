"""
Head-to-head win rate lookup built from historical_matches.json.
Loaded once at import time — zero extra API calls.
"""
import json
from collections import defaultdict
from pathlib import Path
from typing import Optional

_H2H: dict = {}   # (team_a, team_b, league) → {"team_a_wins": int, "total": int}


def _load():
    global _H2H
    try:
        from database.db import get_historical_matches
        matches = get_historical_matches()
    except Exception:
        # Fallback: read JSON directly if DB unavailable
        path = Path(__file__).parent.parent / "database" / "historical_matches.json"
        try:
            data = json.loads(path.read_text())
            matches = data.get("matches", [])
        except Exception:
            return

    store = defaultdict(lambda: {"team_a_wins": 0, "total": 0})
    for m in matches:
        first  = m.get("first_innings") or 0
        second = m.get("second_innings") or 0
        if not first or not second:
            continue
        bat  = m["batting_team"].lower()
        bowl = m["bowling_team"].lower()
        lg   = m["league"]
        bat_won = second < first
        # Canonical order: alphabetically first team is team_a (lowercased for consistency)
        if bat <= bowl:
            key = (bat, bowl, lg)
            store[key]["team_a_wins"] += bat_won
        else:
            key = (bowl, bat, lg)
            store[key]["team_a_wins"] += not bat_won
        store[key]["total"] += 1

    _H2H = dict(store)


_load()


def get_h2h_adj(batting_team: str, bowling_team: str, league: str,
                min_games: int = 3, weight: float = 0.20,
                max_adj: float = 0.08) -> tuple[float, str]:
    """
    Return (prob_adjustment, note) for batting team win prob.
    Blends H2H win rate into the base model at `weight` (default 20%).
    Capped at ±max_adj so H2H never dominates.
    Returns (0.0, "") if insufficient history.
    """
    if not _H2H:
        return 0.0, ""

    bat_lo  = batting_team.lower()
    bowl_lo = bowling_team.lower()

    if bat_lo <= bowl_lo:
        key = (bat_lo, bowl_lo, league)
        bat_is_a = True
    else:
        key = (bowl_lo, bat_lo, league)
        bat_is_a = False

    rec = _H2H.get(key)
    if not rec or rec["total"] < min_games:
        # Try cross-league fallback (same teams, any league)
        for (a, b, _lg2), r in _H2H.items():
            if a == key[0] and b == key[1] and r["total"] >= min_games:
                rec = r
                break

    if not rec or rec["total"] < min_games:
        # Fuzzy name fallback — handles "Yorkshire Vikings" → stored as "yorkshire"
        bat_words  = {w for w in bat_lo.split()  if len(w) > 3}
        bowl_words = {w for w in bowl_lo.split() if len(w) > 3}
        for (a, b, _lg2), r in _H2H.items():
            if _lg2 != league or r["total"] < min_games:
                continue
            a_words = set(a.split())
            b_words = set(b.split())
            if bat_words & a_words and bowl_words & b_words:
                bat_is_a = True
                rec = r
                break
            if bat_words & b_words and bowl_words & a_words:
                bat_is_a = False
                rec = r
                break

    if not rec or rec["total"] < min_games:
        return 0.0, ""

    team_a_rate = rec["team_a_wins"] / rec["total"]
    bat_win_rate = team_a_rate if bat_is_a else (1.0 - team_a_rate)

    adj = (bat_win_rate - 0.5) * weight
    adj = max(-max_adj, min(max_adj, adj))

    wins = rec["team_a_wins"] if bat_is_a else (rec["total"] - rec["team_a_wins"])
    note = (
        f"H2H ({rec['total']} games): {batting_team.split()[-1]} wins "
        f"{wins}/{rec['total']} = {bat_win_rate:.0%} → {adj:+.0%} adj"
    )
    return round(adj, 4), note
