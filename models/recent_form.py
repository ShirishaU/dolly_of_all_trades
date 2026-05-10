"""
Recent form win-rate lookup built from historical_matches.json.
Uses last-N matches per team per league with exponential recency weighting.
Loaded once at import time — zero extra API calls.
"""
import json
from collections import defaultdict
from pathlib import Path
from typing import Optional

_FORM: dict = {}   # (team, league) → list of (date_str, won: bool) newest-first


def _load():
    global _FORM
    store = defaultdict(list)

    # Primary: historical_matches.json
    path = Path(__file__).parent.parent / "database" / "historical_matches.json"
    try:
        data = json.loads(path.read_text())
        for m in data.get("matches", []):
            first  = m.get("first_innings") or 0
            second = m.get("second_innings") or 0
            if not first or not second:
                continue
            date   = m.get("date", "")
            league = m["league"]
            bat    = m["batting_team"]
            bowl   = m["bowling_team"]
            bat_won = first > second
            store[(bat, league)].append((date, bat_won))
            store[(bowl, league)].append((date, not bat_won))
    except Exception:
        pass

    # Supplement: outcomes.json — captures most recent live results not yet in historical
    out_path = Path(__file__).parent.parent / "database" / "outcomes.json"
    try:
        outcomes = json.loads(out_path.read_text())
        for o in outcomes:
            logged = o.get("logged_at", "")[:10]  # YYYY-MM-DD
            winner = o.get("winner", "")
            title  = o.get("title", "")
            if not winner or not title or not logged:
                continue
            parts = title.split(" vs ")
            if len(parts) != 2:
                continue
            team_a = parts[0].strip()
            team_b = parts[1].strip()
            winner_lo = winner.lower()
            # Determine which team won using fuzzy word match
            team_a_won = any(w in winner_lo for w in team_a.lower().split() if len(w) > 3)
            league = "IPL"  # safe default — form weight is small so league mismatch is tolerable
            store[(team_a, league)].append((logged, team_a_won))
            store[(team_b, league)].append((logged, not team_a_won))
    except Exception:
        pass

    # Sort each team's history newest-first
    for key in store:
        store[key].sort(key=lambda x: x[0], reverse=True)

    _FORM = dict(store)


_load()


def get_form_adj(batting_team: str, bowling_team: str, league: str,
                 n: int = 7, weight: float = 0.25, max_adj: float = 0.12,
                 min_games: int = 3) -> tuple[float, str]:
    """
    Return (prob_adjustment, note) for batting team win prob based on recent form.
    Uses last `n` matches with linear recency weights (most recent = n, oldest = 1).
    Applies `weight` to each team's form deviation from 0.5, capped at ±max_adj.
    Returns (0.0, "") if either team has insufficient recent history.
    """
    if not _FORM:
        return 0.0, ""

    def _weighted_form(team: str) -> Optional[float]:
        records = _FORM.get((team, league), [])
        # Fuzzy name match fallback (handles rename e.g. RCB Bangalore → Bengaluru)
        if not records:
            tl = team.lower()
            for (t, lg), recs in _FORM.items():
                if lg == league and (tl in t.lower() or t.lower() in tl):
                    records = recs
                    break
        if len(records) < min_games:
            return None
        recent = records[:n]
        # Linear weights: most recent = n, second = n-1, ...
        total_weight = 0.0
        weighted_wins = 0.0
        for i, (_, won) in enumerate(recent):
            w = n - i   # n for most recent, 1 for oldest
            total_weight += w
            if won:
                weighted_wins += w
        return weighted_wins / total_weight if total_weight > 0 else None

    bat_form  = _weighted_form(batting_team)
    bowl_form = _weighted_form(bowling_team)

    if bat_form is None or bowl_form is None:
        return 0.0, ""

    # Net advantage: batting team above average minus bowling team above average
    bat_records  = (_FORM.get((batting_team, league)) or [])[:n]
    bowl_records = (_FORM.get((bowling_team, league)) or [])[:n]

    adj = (bat_form - 0.5) * weight - (bowl_form - 0.5) * weight
    adj = max(-max_adj, min(max_adj, adj))

    bat_wins  = sum(1 for _, w in bat_records  if w)
    bowl_wins = sum(1 for _, w in bowl_records if w)
    note = (
        f"Form (last {len(bat_records)}): {batting_team.split()[-1]} "
        f"{bat_wins}/{len(bat_records)} ({bat_form:.0%}) vs "
        f"{bowling_team.split()[-1]} {bowl_wins}/{len(bowl_records)} "
        f"({bowl_form:.0%}) → {adj:+.0%} adj"
    )
    return round(adj, 4), note
