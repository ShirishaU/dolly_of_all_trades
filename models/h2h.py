"""
Head-to-head win rate lookup built from historical_matches.json.
Loaded once at import time — zero extra API calls.
"""
import json
from collections import defaultdict
from pathlib import Path
from typing import Optional

_H2H: dict = {}   # (team_a, team_b, league) → {"team_a_wins_w": float, "total_w": float,
                  #                              "team_a_wins_raw": int, "n_games": int}


def normalize_league(league: str) -> str:
    """Normalise a league string to uppercase+underscores so "T20 Blast",
    "Vitality Blast", "T20_BLAST", "t20_blast" etc. all collapse to the same
    key "T20_BLAST". Without this, H2H lookups for county pairs silently
    return empty because the stored key never matches the queried key.
    Exported so callers outside this module (e.g. projection_engine.py,
    which builds the same lookup key independently) normalise identically
    instead of re-implementing this expression and risking drift.
    """
    return (league or "").upper().replace(" ", "_").replace("-", "_")


def _recency_weight(date_str: str, decay: float = 0.5) -> float:
    """Exponential decay so recent meetings dominate the H2H rate — mirrors
    confidence_calibrator.py's _recency_weight(). Without this, a 2023 result
    (different squads, different season) counted exactly as much as a match
    from last week. A year-old match now carries ~61% the weight of a current
    one; older results fade further without being discarded outright.
    """
    import math
    try:
        from datetime import datetime as dt
        match_date = dt.fromisoformat((date_str or "")[:10])
        days_ago   = (dt.now() - match_date).days
        years_ago  = max(0.0, days_ago / 365.25)
        return math.exp(-decay * years_ago)
    except Exception:
        return 0.5


# ── Roster-overlap weighting ────────────────────────────────────────────────
# Time alone is a weak proxy for relevance: a franchise league can turn over
# most of a squad in one off-season auction/draft, while a stable county side
# barely changes year to year. Two matches the same age can deserve very
# different trust depending on how much of the actual personnel carried over.
# We use database/player_match_log.json — real per-player, per-match records —
# to measure, for each historical H2H match, what fraction of the players who
# actually played are still part of each team's *current* roster (its most
# recent appearances in the same log). That overlap fraction multiplies
# directly into the time-decay weight above, so an old match with a since-
# replaced lineup gets discounted hard even if it happened fairly recently.
_ROSTER_CURRENT_WINDOW_DAYS = 365   # "current roster" = appearances within the last year
_roster_cache: dict | None = None    # {(date, frozenset(team_lo pair)): {team_lo: {players}}}
_current_roster_cache: dict | None = None  # team_lo -> {players}
_roster_cache_mtime: float = 0.0


def _build_roster_indexes():
    """Build (and cache) the per-match roster lookup and per-team current
    roster from player_match_log.json. Returns (roster_by_match, current_rosters).

    Cached by file mtime, not just "once per process": dashboard/app.py's
    daily backfill worker appends newly-completed matches into
    player_match_log.json while the dashboard keeps running (can stay up for
    days/weeks in production), so a cache that never invalidates would serve
    increasingly stale roster-overlap data — new transfers/lineup changes
    would silently never be picked up without a full restart.
    """
    global _roster_cache, _current_roster_cache, _roster_cache_mtime
    log_path = Path(__file__).parent.parent / "database" / "player_match_log.json"
    try:
        mtime = log_path.stat().st_mtime
    except Exception:
        mtime = 0.0
    if (_roster_cache is not None and _current_roster_cache is not None
            and mtime == _roster_cache_mtime):
        return _roster_cache, _current_roster_cache
    _roster_cache_mtime = mtime

    roster_by_match: dict = {}
    appearances: dict = defaultdict(list)  # team_lo -> [(date, {players})]

    try:
        log = json.loads(log_path.read_text())
        for entry in log.get("matches", {}).values():
            date  = entry.get("date", "")
            teams = entry.get("teams") or []
            if not date or len(teams) != 2:
                continue
            by_team: dict = defaultdict(set)
            for side in ("batting", "bowling"):
                for p in entry.get(side) or []:
                    t = (p.get("team") or "").lower().strip()
                    name = p.get("player") or ""
                    if t and name:
                        by_team[t].add(name)
            if not by_team:
                continue
            team_lo_pair = frozenset(t.lower().strip() for t in teams)
            _key = (date, team_lo_pair)
            if _key in roster_by_match:
                # Two matches between the same two teams on the same date
                # (doubleheader) collide on this key — the caller only has
                # (date, team_a, team_b, league) to look up with, so it can't
                # disambiguate which match it means either. Merge rather than
                # silently overwrite, so neither match's roster is lost —
                # confirmed real: IPL_152152 and IPL_152086 (Chennai Super
                # Kings vs Lucknow Super Giants, 2026-05-28) both land here.
                _existing = roster_by_match[_key]
                for t, players in by_team.items():
                    _existing[t] = set(_existing.get(t, set())) | players
            else:
                roster_by_match[_key] = dict(by_team)
            for t, players in by_team.items():
                appearances[t].append((date, players))
    except Exception:
        pass

    current_rosters: dict = {}
    try:
        from datetime import datetime as dt
        now = dt.now()
        for t, history in appearances.items():
            recent_players: set = set()
            for date, players in history:
                try:
                    days_ago = (now - dt.fromisoformat(date[:10])).days
                except Exception:
                    continue
                if days_ago <= _ROSTER_CURRENT_WINDOW_DAYS:
                    recent_players |= players
            if recent_players:
                current_rosters[t] = recent_players
    except Exception:
        pass

    _roster_cache, _current_roster_cache = roster_by_match, current_rosters
    return roster_by_match, current_rosters


def _roster_overlap_weight(date: str, team_a: str, team_b: str, league: str) -> float:
    """Fraction of this historical match's confirmed players who are still
    on each team's current roster, averaged across both sides. Returns 1.0
    (no discount) when we have no log data for this match — absence of
    player-level data shouldn't be treated as proof the roster changed.
    """
    roster_by_match, current_rosters = _build_roster_indexes()
    if not roster_by_match or not current_rosters:
        return 1.0

    key = (date, frozenset({team_a.lower().strip(), team_b.lower().strip()}))
    match_rosters = roster_by_match.get(key)
    if not match_rosters:
        return 1.0

    fractions = []
    for team in (team_a, team_b):
        t_lo = team.lower().strip()
        hist_players = match_rosters.get(t_lo)
        current = current_rosters.get(t_lo)
        if not hist_players or not current:
            continue
        overlap = len(hist_players & current) / len(hist_players)
        fractions.append(overlap)

    if not fractions:
        return 1.0
    return sum(fractions) / len(fractions)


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

    store = defaultdict(lambda: {"team_a_wins_w": 0.0, "total_w": 0.0,
                                  "team_a_wins_raw": 0, "n_games": 0})
    for m in matches:
        first  = m.get("first_innings") or 0
        second = m.get("second_innings") or 0
        # ≥50 both innings — rain-stub second innings must not count as a result
        if first < 50 or second < 50:
            continue
        bat  = m["batting_team"].lower()
        bowl = m["bowling_team"].lower()
        lg = normalize_league(m.get("league", ""))
        bat_won = second < first
        _date = m.get("date", "")
        w = _recency_weight(_date) * _roster_overlap_weight(_date, bat, bowl, lg)
        # Canonical order: alphabetically first team is team_a (lowercased for consistency)
        if bat <= bowl:
            key = (bat, bowl, lg)
            store[key]["team_a_wins_w"]   += w if bat_won else 0.0
            store[key]["team_a_wins_raw"] += 1 if bat_won else 0
        else:
            key = (bowl, bat, lg)
            store[key]["team_a_wins_w"]   += w if not bat_won else 0.0
            store[key]["team_a_wins_raw"] += 1 if not bat_won else 0
        store[key]["total_w"]  += w
        store[key]["n_games"]  += 1

    _H2H = dict(store)


_load()


def get_h2h_adj(batting_team: str, bowling_team: str, league: str,
                min_games: int = 3, weight: float = 0.20,
                max_adj: float = 0.08,
                batting_new_signings: int = 0,
                bowling_new_signings: int = 0) -> tuple[float, str]:
    """
    Return (prob_adjustment, note) for batting team win prob.
    Blends H2H win rate into the base model at `weight` (default 20%).
    Capped at ±max_adj so H2H never dominates.

    Dynamic scaling (May 2026): when the sample is large AND the signal is
    one-sided, raise both the weight and cap — 8/10 H2H shouldn't be diluted
    to the same +6% as a 5/8 H2H. Scaled tiers:
      - n ≥ 8 and |rate − 0.5| ≥ 0.25 (e.g. 7/10 or better): weight=0.30, cap=0.14
      - n ≥ 5 and |rate − 0.5| ≥ 0.20 (e.g. 7/10 or 4/5):    weight=0.25, cap=0.11
      - default:                                                 weight=0.20, cap=0.08

    League-specific base weight (May 2026):
      T20_BLAST / THE_HUNDRED: base weight 0.28, cap 0.12 — county squads are
        stable year-to-year (same core 15-20 players, same captain). H2H between
        counties is extremely predictive vs IPL where squads rotate every auction.
      IPL / PSL / CPL / franchise leagues: default 0.20, cap 0.08.
    Returns (0.0, "") if insufficient history.
    """
    # Normalise league string to match _load() storage format (UPPER_SNAKE_CASE)
    league = normalize_league(league)
    # League-specific base weight — county cricket squads stable yr-to-yr
    _county_leagues = {"T20_BLAST", "THE_HUNDRED"}
    if league in _county_leagues:
        weight  = 0.28
        max_adj = 0.12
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

    # Eligibility/sample-size checks below all use n_games (raw count) — a team
    # with 10 mostly-old meetings still has a real sample, just a discounted one.
    # Recency weighting only changes what RATE we compute from that sample, not
    # whether the sample is big enough to trust at all.
    rec = _H2H.get(key)
    if not rec or rec["n_games"] < min_games:
        # Try cross-league fallback (same teams, any league)
        for (a, b, _lg2), r in _H2H.items():
            if a == key[0] and b == key[1] and r["n_games"] >= min_games:
                rec = r
                break

    if not rec or rec["n_games"] < min_games:
        # Fuzzy name fallback — handles "Yorkshire Vikings" → stored as "yorkshire"
        bat_words  = {w for w in bat_lo.split()  if len(w) > 3}
        bowl_words = {w for w in bowl_lo.split() if len(w) > 3}
        for (a, b, _lg2), r in _H2H.items():
            if _lg2 != league or r["n_games"] < min_games:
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

    if not rec or rec["n_games"] < min_games:
        return 0.0, ""

    # Recency-weighted rate — a 2023 meeting no longer counts the same as one
    # from last week. Falls back to 0.5 only in the degenerate all-zero-weight case.
    team_a_rate = rec["team_a_wins_w"] / rec["total_w"] if rec["total_w"] > 0 else 0.5
    bat_win_rate = team_a_rate if bat_is_a else (1.0 - team_a_rate)

    # Dynamic weight / cap: scale up for large samples with clear dominance
    n     = rec["n_games"]
    signal = abs(bat_win_rate - 0.5)
    if n >= 8 and signal >= 0.25:       # e.g. 8/10 = 80% → signal 0.30
        weight  = 0.30
        max_adj = 0.14
    elif n >= 5 and signal >= 0.20:     # e.g. 7/10 = 70% → signal 0.20
        weight  = 0.25
        max_adj = 0.11

    adj = (bat_win_rate - 0.5) * weight
    adj = max(-max_adj, min(max_adj, adj))

    wins = rec["team_a_wins_raw"] if bat_is_a else (rec["n_games"] - rec["team_a_wins_raw"])

    # Squad freshness discount: if either team has ≥3 new overseas/star signings
    # vs the H2H period, the historical dominance signal is no longer reliable.
    # Halve the adjustment to avoid over-weighting stale squad matchup data.
    freshness_note = ""
    max_new = max(batting_new_signings, bowling_new_signings)
    if max_new >= 3:
        adj = round(adj * 0.5, 4)
        freshness_note = f" [squad freshness discount: {max_new} new signings → H2H halved]"

    note = (
        f"H2H ({rec['n_games']} games, recency-weighted): {batting_team.split()[-1]} wins "
        f"{wins}/{rec['n_games']} raw → {bat_win_rate:.0%} weighted rate → {adj:+.0%} adj{freshness_note}"
    )
    return round(adj, 4), note
