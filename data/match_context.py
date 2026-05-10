"""
Match context signals derived from cricsheet ball-by-ball data.

Provides three signals for each match prediction:
  1. recent_form      – last-N win rate for each team (momentum)
  2. head_to_head     – H2H win rate between the two teams
  3. toss_correlation – probability toss winner wins at this venue

All computed from 1,219 IPL matches (2007–2026).
"""
import json
import time
from pathlib import Path
from typing import Optional

_CRICSHEET_DIR = Path(__file__).parent / "cricsheet" / "ipl_json"

# Cache: built once per process
_cache: dict = {}
_CACHE_TTL = 3600  # rebuild once per hour


# ── Name normalisation ────────────────────────────────────────────────────────

_ALIASES = {
    "royal challengers bengaluru": "royal challengers bengaluru",
    "royal challengers bangalore": "royal challengers bengaluru",
    "rcb": "royal challengers bengaluru",
    "delhi daredevils": "delhi capitals",
    "deccan chargers": "sunrisers hyderabad",
    "rising pune supergiant": "rising pune supergiants",
    "kings xi punjab": "punjab kings",
    "pune warriors india": "pune warriors",
}

def _norm(name: str) -> str:
    lo = name.strip().lower()
    return _ALIASES.get(lo, lo)


# ── Data loading ──────────────────────────────────────────────────────────────

def _load_matches() -> list[dict]:
    """Load all cricsheet IPL match records sorted by date."""
    if not _CRICSHEET_DIR.exists():
        return []
    records = []
    for f in _CRICSHEET_DIR.glob("*.json"):
        try:
            raw = json.loads(f.read_text())
        except Exception:
            continue
        info = raw.get("info", {})
        teams = info.get("teams", [])
        if len(teams) < 2:
            continue
        outcome = info.get("outcome", {})
        winner_raw = outcome.get("winner", "")
        toss = info.get("toss", {})
        records.append({
            "date":          info.get("dates", ["0000-01-01"])[0],
            "season":        str(info.get("season", "")),
            "team_a":        _norm(teams[0]),
            "team_b":        _norm(teams[1]),
            "winner":        _norm(winner_raw) if winner_raw else "",
            "no_result":     "no result" in outcome or bool(outcome.get("eliminator")),
            "toss_winner":   _norm(toss.get("winner", "")),
            "toss_decision": toss.get("decision", ""),
            "venue":         info.get("venue", ""),
        })
    records.sort(key=lambda x: x["date"])
    return records


def _get_data() -> list[dict]:
    now = time.time()
    if "records" not in _cache or now - _cache.get("ts", 0) > _CACHE_TTL:
        _cache["records"] = _load_matches()
        _cache["ts"] = now
    return _cache["records"]


# ── Venue normalisation (loose match) ────────────────────────────────────────

def _venue_match(rec_venue: str, query_venue: str) -> bool:
    """True if the record venue is the same ground as query_venue."""
    if not query_venue:
        return True
    rv = rec_venue.lower()
    qv = query_venue.lower()
    # Check significant words (>3 chars) of query appear in record
    words = [w for w in qv.split() if len(w) > 3]
    return any(w in rv for w in words) if words else False


# ── Public API ────────────────────────────────────────────────────────────────

def get_recent_form(team: str, n: int = 5,
                    before_date: Optional[str] = None) -> dict:
    """
    Last-N match win rate for *team* (excluding no-results).

    Returns:
        wins        – wins in last N
        played      – valid matches considered
        win_pct     – wins / played  (None if played == 0)
        streak      – current win streak (positive) or lose streak (negative)
        form_adj    – probability adjustment: -0.06 to +0.06
    """
    records = _get_data()
    team_n  = _norm(team)
    results = []   # True=win, False=loss (no-results excluded)
    for rec in records:
        if rec["no_result"]:
            continue
        if team_n not in (rec["team_a"], rec["team_b"]):
            continue
        if before_date and rec["date"] >= before_date:
            continue
        results.append(rec["winner"] == team_n)

    last_n = results[-n:] if len(results) >= n else results
    played = len(last_n)
    if played == 0:
        return {"wins": 0, "played": 0, "win_pct": None, "streak": 0, "form_adj": 0.0}

    wins = sum(last_n)
    win_pct = wins / played

    # Current streak
    streak = 0
    for r in reversed(results):
        if r == results[-1]:
            streak += (1 if r else -1)
        else:
            break

    # Adjustment: neutral at 50%, ±6% at 0%/100%
    baseline = 0.50
    form_adj = round((win_pct - baseline) * 0.12, 4)  # max ±0.06
    form_adj = max(-0.06, min(0.06, form_adj))

    return {
        "wins":     wins,
        "played":   played,
        "win_pct":  round(win_pct, 3),
        "streak":   streak,
        "form_adj": form_adj,
    }


def get_head_to_head(team_a: str, team_b: str,
                     venue: Optional[str] = None,
                     min_matches: int = 3) -> dict:
    """
    Historical H2H win rate of team_a vs team_b.
    If venue given, first tries venue-specific (≥min_matches); falls back to all venues.

    Returns:
        a_wins, b_wins, total, a_win_pct, h2h_adj (from team_a perspective)
    """
    records = _get_data()
    a_n = _norm(team_a)
    b_n = _norm(team_b)

    def _count(recs, use_venue):
        a_w = b_w = 0
        for rec in recs:
            if {rec["team_a"], rec["team_b"]} != {a_n, b_n}:
                continue
            if rec["no_result"]:
                continue
            if use_venue and not _venue_match(rec["venue"], venue):
                continue
            if rec["winner"] == a_n:
                a_w += 1
            elif rec["winner"] == b_n:
                b_w += 1
        return a_w, b_w

    a_wins, b_wins = _count(records, use_venue=bool(venue))
    total = a_wins + b_wins
    # Fall back to all venues if venue-specific sample too small
    if venue and total < min_matches:
        a_wins, b_wins = _count(records, use_venue=False)
        total = a_wins + b_wins

    if total == 0:
        return {"a_wins": 0, "b_wins": 0, "total": 0, "a_win_pct": None, "h2h_adj": 0.0}

    a_win_pct = a_wins / total
    # Adjustment: neutral at 50%, ±4% cap
    h2h_adj = round((a_win_pct - 0.50) * 0.08, 4)
    h2h_adj = max(-0.04, min(0.04, h2h_adj))

    return {
        "a_wins":    a_wins,
        "b_wins":    b_wins,
        "total":     total,
        "a_win_pct": round(a_win_pct, 3),
        "h2h_adj":   h2h_adj,
    }


def get_toss_correlation(venue: str, min_matches: int = 5) -> dict:
    """
    At this venue, does the toss winner tend to win the match?

    Returns:
        toss_win_pct  – fraction of matches toss winner won
        sample        – number of matches
        toss_boost    – +0 to +0.04 (added to toss winner's probability)
    """
    records = _get_data()
    toss_won = toss_total = 0
    for rec in records:
        if rec["no_result"] or not rec["toss_winner"] or not rec["winner"]:
            continue
        if not _venue_match(rec["venue"], venue):
            continue
        toss_total += 1
        if rec["toss_winner"] == rec["winner"]:
            toss_won += 1

    if toss_total < min_matches:
        return {"toss_win_pct": None, "sample": toss_total, "toss_boost": 0.0}

    pct = toss_won / toss_total
    # Only boost if clearly above 50%; cap at +0.04
    toss_boost = round(max(0.0, pct - 0.50) * 0.08, 4)
    toss_boost = min(0.04, toss_boost)

    return {
        "toss_win_pct": round(pct, 3),
        "sample":       toss_total,
        "toss_boost":   toss_boost,
    }
