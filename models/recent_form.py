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

    # Primary: historical_matches table (SQLite)
    try:
        from database.db import get_historical_matches
        hist_matches = get_historical_matches()
    except Exception:
        # Fallback: read JSON directly if DB unavailable
        path = Path(__file__).parent.parent / "database" / "historical_matches.json"
        try:
            data = json.loads(path.read_text())
            hist_matches = data.get("matches", [])
        except Exception:
            hist_matches = []

    seen_match_ids: set = set()
    for m in hist_matches:
        first  = m.get("first_innings") or 0
        second = m.get("second_innings") or 0
        # ≥50 both innings — rain-stub second innings must not count as a result
        if first < 50 or second < 50:
            continue
        date   = m.get("date", "")
        league = m["league"]
        bat    = m["batting_team"]
        bowl   = m["bowling_team"]
        bat_won = first > second
        if m.get("match_id"):
            seen_match_ids.add(str(m["match_id"]))
        store[(bat, league)].append((date, bat_won))
        store[(bowl, league)].append((date, not bat_won))

    # Supplement: outcomes table — captures most recent live results not yet in historical
    try:
        from database.db import get_all_outcomes
        outcomes = get_all_outcomes()
    except Exception:
        out_path = Path(__file__).parent.parent / "database" / "outcomes.json"
        try:
            outcomes = json.loads(out_path.read_text())
        except Exception:
            outcomes = []
    for o in outcomes:
        logged = o.get("logged_at", "")[:10]  # YYYY-MM-DD
        winner = o.get("winner", "")
        title  = o.get("title", "")
        if not winner or not title or not logged:
            continue
        # DEDUP FIX (Jul 2026): the same match is often present in BOTH
        # historical_matches and outcomes (dashboard writes both on completion).
        # Counting it twice double-weighted the most recent games in the
        # exponential form window. Skip outcomes already covered above.
        if str(o.get("match_id") or "") in seen_match_ids:
            continue
        parts = title.split(" vs ")
        if len(parts) != 2:
            continue
        team_a = parts[0].strip()
        team_b = parts[1].strip()
        winner_lo = winner.lower()
        # Determine which team won using fuzzy word match
        team_a_won = any(w in winner_lo for w in team_a.lower().split() if len(w) > 3)
        # BUG-FIX (Jun 2026): infer league from the outcome record rather than
        # hardcoding "IPL". T20 Blast (and other leagues) log outcomes via the
        # same outcomes table and were previously invisible to their own form signal.
        # Fall back to "IPL" only when the record carries no league field at all.
        _raw_lg = (o.get("league") or o.get("competition") or "").strip()
        if _raw_lg:
            league = _raw_lg.upper().replace(" ", "_").replace("-", "_")
            # Normalise common T20 Blast variant names
            if "BLAST" in league or "VITALITY" in league:
                league = "T20_BLAST"
            elif "HUNDRED" in league:
                league = "THE_HUNDRED"
        else:
            league = "IPL"  # fallback for legacy records with no league field
        store[(team_a, league)].append((logged, team_a_won))
        store[(team_b, league)].append((logged, not team_a_won))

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
    Uses last `n` matches with exponential recency weights (most recent = 2^(n-1), oldest = 1).
    Exponential decay gives the most recent game ~4× the weight of a game from 3 rounds ago.
    Applies `weight` to each team's form deviation from 0.5, capped at ±max_adj.
    Returns (0.0, "") if either team has insufficient recent history.
    """
    if not _FORM:
        return 0.0, ""

    # Recency guards (Jul 2026): "last 7 games" must actually be recent.
    # Without these, a team idle since last season contributed 12-month-old
    # form at full weight, and the exponential positional weighting made a
    # 2024 match look like "the most recent game".
    from datetime import datetime as _dt, timedelta as _td
    _today = _dt.now()
    _max_age_cut   = (_today - _td(days=400)).strftime("%Y-%m-%d")  # drop older than ~13 months
    _stale_team_cut = (_today - _td(days=180)).strftime("%Y-%m-%d")  # newest game must be within 6 months

    def _weighted_form(team: str) -> tuple[Optional[float], list]:
        """Returns (weighted_win_rate, records_used) — same records used for both."""
        records = _FORM.get((team, league), [])
        # Fuzzy name match fallback (handles rename e.g. RCB Bangalore → Bengaluru)
        if not records:
            tl = team.lower()
            for (t, lg), recs in _FORM.items():
                if lg == league and (tl in t.lower() or t.lower() in tl):
                    records = recs
                    break
        # Age filter: drop matches older than the cutoff entirely
        records = [(d, w) for d, w in records if d >= _max_age_cut]
        if len(records) < min_games:
            return None, []
        # Stale-team guard: if this team hasn't played in 6+ months, its "form"
        # is unknown, not whatever last season ended on — return no signal.
        if records[0][0] < _stale_team_cut:
            return None, []
        recent = records[:n]
        # Exponential weights: most recent = 2^(n-1), second = 2^(n-2), ..., oldest = 1
        # This gives ~4× more weight to last game vs 3 games ago — recency matters in T20
        total_weight = 0.0
        weighted_wins = 0.0
        for i, (_, won) in enumerate(recent):
            w = 2 ** (len(recent) - 1 - i)
            total_weight += w
            if won:
                weighted_wins += w
        rate = weighted_wins / total_weight if total_weight > 0 else None
        return rate, recent

    bat_form,  bat_records  = _weighted_form(batting_team)
    bowl_form, bowl_records = _weighted_form(bowling_team)

    if bat_form is None or bowl_form is None:
        return 0.0, ""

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
