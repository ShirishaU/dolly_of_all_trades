"""
Multi-source odds aggregator with freshness-based quality scoring.

Addresses the Item 14 audit gap: "market odds source is a delayed free
Betfair feed + a hand-maintained manual fallback — thin, not the
continuous liquid market the spec assumes."

Architecture:
  Sources tried in priority order:
    1. lotus7book  — Indian exchange, near-real-time (primary)
    2. betfair_client — official Betfair API, ~60s delay on free key
    3. odds_api_client — pre-match only, 15min cache
    4. neutral defaults (2.0 / 1.95)

Quality levels (derived from data age):
  LIVE      (<30 s)   →  edge_threshold_mult = 1.0
  NEAR_LIVE (30-90 s) →  edge_threshold_mult = 1.0
  DELAYED   (90-180 s)→  edge_threshold_mult = 1.2
  STALE     (>180 s)  →  edge_threshold_mult = 1.5
  DEFAULT   (no data) →  edge_threshold_mult = 2.0

The multiplier is written to the returned dict as "edge_threshold_mult".
live_trader.py stores it in match.context so signal_generator can read it
and widen the edge threshold proportionally — preventing misfires when the
market implied probability is stale.
"""
import time
from typing import Optional

# ── Quality thresholds (seconds) ──────────────────────────────────────────────
_LIVE_SECS      =  30
_NEAR_LIVE_SECS =  90
_DELAYED_SECS   = 180   # beyond this → STALE

# Edge threshold multipliers per quality level
_QUALITY_MULT: dict[str, float] = {
    "LIVE":       1.0,
    "NEAR_LIVE":  1.0,
    "DELAYED":    1.2,
    "STALE":      1.5,
    "DEFAULT":    2.0,
}

# Betfair free Delayed App Key adds ~60s of market delay on top of any caching.
_BETFAIR_INHERENT_DELAY = 60   # seconds


def _quality_from_age(age_secs: float) -> str:
    if age_secs < _LIVE_SECS:
        return "LIVE"
    if age_secs < _NEAR_LIVE_SECS:
        return "NEAR_LIVE"
    if age_secs < _DELAYED_SECS:
        return "DELAYED"
    return "STALE"


def _lotus7book_age() -> float:
    """Age in seconds of the most recent successful lotus7book fetch."""
    try:
        from data.lotus7book_client import _cache
        entry = _cache.get("all_markets")
        if entry:
            return time.time() - entry[0]
    except Exception:
        pass
    return float("inf")


def _try_lotus7book(match_title: str, batting_team: str) -> Optional[dict]:
    """Attempt odds from lotus7book. Returns None if unavailable."""
    try:
        from data.lotus7book_client import odds_for_match, has_cookies
        if not has_cookies():
            return None
        result = odds_for_match(match_title, batting_team)
        if result.get("source") == "default":
            return None
        return result
    except Exception:
        return None


def _try_betfair(match_title: str, batting_team: str) -> Optional[dict]:
    """Attempt odds from Betfair Exchange API. Returns None if unconfigured."""
    try:
        from data.betfair_client import is_configured, get_match_odds, _normalize
        if not is_configured():
            return None
        mw = get_match_odds(match_title)
        if not mw:
            return None
        bat_norm = _normalize(batting_team)
        ta_norm  = _normalize(mw["team_a"]["name"])
        tb_norm  = _normalize(mw["team_b"]["name"])

        if bat_norm in ta_norm or any(w in ta_norm for w in bat_norm.split() if len(w) > 3):
            bat_back, bowl_back = mw["team_a"]["back"] or 2.0, mw["team_b"]["back"] or 2.0
        elif bat_norm in tb_norm or any(w in tb_norm for w in bat_norm.split() if len(w) > 3):
            bat_back, bowl_back = mw["team_b"]["back"] or 2.0, mw["team_a"]["back"] or 2.0
        else:
            return None

        return {
            "batting_team_odds": bat_back,
            "bowling_team_odds": bowl_back,
            "yes_price":   1.95,
            "no_price":    1.95,
            "source":      "betfair",
            "market_name": mw.get("market_name", ""),
        }
    except Exception:
        return None


def _try_odds_api(match_title: str, league: str = "") -> Optional[dict]:
    """Attempt odds from The Odds API (pre-match, 15min cache). Returns None if unconfigured."""
    try:
        from data.odds_api_client import is_configured, get_match_odds as oa_odds
        if not is_configured():
            return None
        oa = oa_odds(match_title, league=league, live=True)
        if not oa:
            return None
        return {
            "batting_team_odds": oa.get("home_odds", 2.0),
            "bowling_team_odds": oa.get("away_odds", 2.0),
            "yes_price":         1.95,
            "no_price":          1.95,
            "source":            "odds_api",
        }
    except Exception:
        return None


def aggregate_odds(
    match_title:  str,
    batting_team: str,
    league:       str = "",
) -> dict:
    """
    Return the best available odds for a match with quality metadata.

    Drop-in replacement for lotus7book_client.odds_for_match().
    The returned dict has all the same keys PLUS:
      odds_quality:         LIVE | NEAR_LIVE | DELAYED | STALE | DEFAULT
      odds_age_seconds:     float — age of underlying data in seconds
      edge_threshold_mult:  float — multiply EDGE_THRESHOLDS by this in signal_generator
    """
    defaults: dict = {
        "yes_price":            1.95,
        "no_price":             1.95,
        "batting_team_odds":    2.0,
        "bowling_team_odds":    2.0,
        "source":               "default",
        "odds_quality":         "DEFAULT",
        "odds_age_seconds":     float("inf"),
        "edge_threshold_mult":  _QUALITY_MULT["DEFAULT"],
    }

    # ── 1. lotus7book (fastest, Indian market) ───────────────────────────────
    result = _try_lotus7book(match_title, batting_team)
    if result:
        age     = _lotus7book_age()
        quality = _quality_from_age(age)
        result["odds_quality"]        = quality
        result["odds_age_seconds"]    = round(age, 1)
        result["edge_threshold_mult"] = _QUALITY_MULT[quality]
        defaults.update(result)
        return defaults

    # ── 2. Betfair Exchange (delayed key adds ~60s inherent delay) ───────────
    result = _try_betfair(match_title, batting_team)
    if result:
        # Betfair Delayed key is always at least 60s behind
        age     = _BETFAIR_INHERENT_DELAY
        quality = _quality_from_age(age)   # → NEAR_LIVE
        result["odds_quality"]        = quality
        result["odds_age_seconds"]    = float(age)
        result["edge_threshold_mult"] = _QUALITY_MULT[quality]
        defaults.update(result)
        return defaults

    # ── 3. The Odds API (pre-match, stale for live use) ──────────────────────
    result = _try_odds_api(match_title, league)
    if result:
        # Odds API live cache is 15 min — always STALE for in-play
        result["odds_quality"]        = "STALE"
        result["odds_age_seconds"]    = 900.0
        result["edge_threshold_mult"] = _QUALITY_MULT["STALE"]
        defaults.update(result)
        return defaults

    # ── 4. No data: neutral defaults ─────────────────────────────────────────
    return defaults
