"""
League Reliability Engine.

Computes how much the rest of the system should trust a league's signals,
combining four factors into a single 0.0-1.0 score:

  1. has_cricsheet_history  — does this codebase have real ball-by-ball
                               history for this league at all? (30% weight)
  2. xi_stability           — how often is the actual playing XI confirmed
                               before lock time, across recent matches in
                               this league? (20% weight)
  3. predictiveness         — of this league's settled locked predictions,
                               what fraction were actually correct? Sample-
                               size smoothed so a 2/2 league doesn't read
                               as perfectly reliable. (35% weight)
  4. market_efficiency      — registry's hand-set label for how price-
                               efficient the market is for this league.
                               (15% weight)

This score is informational, not a gate: it doesn't change what gets
locked or what win probability is shown. It's a new, additive signal —
see models/risk_engine.py (stake sizing) and dashboard/app.py (conviction
display) for where it gets consumed.
"""
import json
import time
from pathlib import Path
from typing import Optional

from config import LEAGUE_REGISTRY

_DB_DIR = Path(__file__).parent.parent / "database"
_CONVICTIONS_FILE = _DB_DIR / "model_convictions.json"
_OUTCOMES_FILE = _DB_DIR / "outcomes.json"

_MARKET_EFFICIENCY_SCORE = {
    "HIGH": 1.0, "MEDIUM": 0.7, "LOW_MEDIUM": 0.55, "LOW": 0.4,
    "VERY_LOW": 0.2, "ZERO": 0.0, "UNKNOWN": 0.0,
}

_WEIGHTS = {
    "has_cricsheet_history": 0.30,
    "xi_stability":          0.20,
    "predictiveness":        0.35,
    "market_efficiency":     0.15,
}


def _xi_stability_score(league: str) -> tuple[float, str]:
    """Average confirmed-XI player count (out of 11 per side) across this
    league's convictions, normalised to 0-1. No convictions yet → neutral 0.5."""
    if not _CONVICTIONS_FILE.exists():
        return 0.5, "no conviction data yet — neutral default"
    try:
        convs = json.loads(_CONVICTIONS_FILE.read_text())
    except Exception:
        return 0.5, "conviction data unreadable — neutral default"

    found_counts = []
    for c in convs.values():
        if c.get("league") != league:
            continue
        a = c.get("xi_players_found_a")
        b = c.get("xi_players_found_b")
        if a is not None:
            found_counts.append(a)
        if b is not None:
            found_counts.append(b)

    if not found_counts:
        return 0.5, "no XI data for this league yet — neutral default"

    avg_found = sum(found_counts) / len(found_counts)
    score = min(1.0, avg_found / 11.0)
    return score, f"avg {avg_found:.1f}/11 XI players confirmed across {len(found_counts)} team-records"


_outcomes_raw_cache: dict = {"mtime": None, "data": None}


def _load_outcomes_cached() -> list:
    """Parsed outcomes.json, re-read only when the file's mtime changes.

    compute_league_reliability() caches its result per-league, but on a cold
    cache with N leagues live simultaneously (e.g. right after a restart),
    each league independently called this and re-read+re-parsed the same
    multi-MB file — up to N redundant full-file parses in the same ~15s poll
    tick. One shared, mtime-invalidated cache means N leagues share one read.
    """
    try:
        mtime = _OUTCOMES_FILE.stat().st_mtime
    except Exception:
        return []
    if _outcomes_raw_cache["mtime"] != mtime:
        try:
            _outcomes_raw_cache["data"] = json.loads(_OUTCOMES_FILE.read_text())
            _outcomes_raw_cache["mtime"] = mtime
        except Exception:
            return _outcomes_raw_cache["data"] or []
    return _outcomes_raw_cache["data"] or []


def _predictiveness_score(league: str) -> tuple[float, str]:
    """Correct/total ratio for this league's settled locked predictions, read
    from outcomes.json. Laplace-smoothed (+5 correct, +10 total) so a small
    sample doesn't read as fully reliable just because it happened to be
    right — e.g. 2/2 correct smooths to 7/12 = 0.58, not 1.0.

    Reuses outcomes.json's own stored `correct` field as ground truth — this
    inherits any known scoring-accuracy gaps in that field (e.g. short-code
    vs full-name mismatches found in this codebase's history) rather than
    recomputing correctness here. That's a separate, explicitly out-of-scope
    fix from this engine.
    """
    if not _OUTCOMES_FILE.exists():
        return 0.5, "no outcomes data yet — neutral default"
    outcomes = _load_outcomes_cached()
    if not outcomes:
        return 0.5, "outcomes data unreadable — neutral default"

    correct = 0
    total = 0
    for o in outcomes:
        if o.get("league") != league:
            continue
        if "correct" not in o or o.get("correct") is None:
            continue  # pending, tied, or unresolvable — not a settled call
        total += 1
        if o.get("correct"):
            correct += 1

    if total == 0:
        return 0.5, "no settled predictions for this league yet — neutral default"

    smoothed = (correct + 5) / (total + 10)
    return smoothed, f"{correct}/{total} settled predictions correct (smoothed {smoothed:.0%})"


_RELIABILITY_TTL = 600  # 10 min — outcomes.json/model_convictions.json read fresh on miss
_reliability_cache: dict = {}


def compute_league_reliability(league: str) -> dict:
    """Returns:
        {
            "league": str,
            "reliability_score": float,   # 0.0-1.0
            "components": {...},          # each sub-score 0.0-1.0
            "reasons": [str, ...],        # human-readable breakdown
        }
    Unknown league → registry defaults apply (has_cricsheet_history=False,
    market_efficiency="UNKNOWN" etc.), producing a low-but-not-zero score
    rather than crashing.

    Cached per league for _RELIABILITY_TTL seconds — this reads and parses
    all of outcomes.json (thousands of records, growing daily) plus
    model_convictions.json on every call. _compute_conviction() in
    dashboard/app.py recomputes for every live match on every ~15s poll
    cycle, so calling this uncached would mean reloading both files from
    disk that often, for every live match, redundantly. 10 minutes of
    staleness on a league-level reliability signal is an easy trade.
    """
    now = time.time()
    cached = _reliability_cache.get(league)
    if cached and (now - cached["ts"]) < _RELIABILITY_TTL:
        return cached["result"]

    cfg = LEAGUE_REGISTRY.get(league, {})
    reasons = []

    history_score = 1.0 if cfg.get("has_cricsheet_history") else 0.3
    reasons.append(
        f"cricsheet history: {'available' if cfg.get('has_cricsheet_history') else 'none in this codebase'}"
    )

    xi_score, xi_reason = _xi_stability_score(league)
    reasons.append(f"XI stability: {xi_reason}")

    pred_score, pred_reason = _predictiveness_score(league)
    reasons.append(f"predictiveness: {pred_reason}")

    mkt_label = cfg.get("market_efficiency", "UNKNOWN")
    mkt_score = _MARKET_EFFICIENCY_SCORE.get(mkt_label, 0.0)
    reasons.append(f"market efficiency: {mkt_label}")

    components = {
        "has_cricsheet_history": round(history_score, 3),
        "xi_stability":          round(xi_score, 3),
        "predictiveness":        round(pred_score, 3),
        "market_efficiency":     round(mkt_score, 3),
    }
    reliability_score = sum(components[k] * w for k, w in _WEIGHTS.items())

    result = {
        "league": league,
        "reliability_score": round(reliability_score, 3),
        "components": components,
        "reasons": reasons,
    }
    _reliability_cache[league] = {"result": result, "ts": now}
    return result


def get_league_reliability(league: str) -> float:
    """Convenience wrapper returning just the score. Shares
    compute_league_reliability()'s own TTL cache — no separate caching
    here, so this can never go stale independently of the full breakdown."""
    return compute_league_reliability(league)["reliability_score"]
