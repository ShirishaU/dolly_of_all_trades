"""
CricAPI.com client — free tier, 100 hits/day.
Ball-by-ball commentary, live scores, toss info, match info.

Get a free API key at: https://www.cricapi.com/
Set it in your environment:  export CRICAPI_KEY=your_key_here
"""
import json
import os
import ssl
import urllib.request
from typing import Optional

CRICAPI_KEY = os.environ.get("CRICAPI_KEY", "96e25ced-86ef-4cf8-8371-00d9aecd10b6")
BASE_URL    = "https://api.cricapi.com/v1"
TIMEOUT     = 6

# SSL context — Mac often has stale certs, bypass verification for external APIs
_ssl_ctx = ssl.create_default_context()
_ssl_ctx.check_hostname = False
_ssl_ctx.verify_mode = ssl.CERT_NONE

# ── Global rate-limiting cache ──────────────────────────────────────────────
# CricAPI free tier = 100 hits/day (~4/hour). We cache aggressively.
import time as _time

_cache: dict = {}   # key → {"data": ..., "ts": float}

def _cached(cache_key: str, ttl: int, fetch_fn):
    """Return cached value if fresh, else call fetch_fn and cache."""
    now = _time.time()
    entry = _cache.get(cache_key)
    if entry and now - entry["ts"] < ttl:
        return entry["data"]
    result = fetch_fn()
    _cache[cache_key] = {"data": result, "ts": now}
    return result


def _get(endpoint: str, params: dict = None) -> Optional[dict]:
    if not CRICAPI_KEY:
        return None
    qs = "&".join(f"{k}={v}" for k, v in (params or {}).items())
    url = (
        f"{BASE_URL}/{endpoint}?apikey={CRICAPI_KEY}&{qs}"
        if qs else
        f"{BASE_URL}/{endpoint}?apikey={CRICAPI_KEY}"
    )
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT, context=_ssl_ctx) as r:
            return json.loads(r.read())
    except Exception:
        return None


# ── Match discovery ────────────────────────────────────────────────────────

def get_live_matches() -> list:
    """Return current + upcoming matches. Cached 20 min to protect daily quota."""
    def _fetch():
        results = []
        # Current/live matches
        resp = _get("currentMatches", {"offset": "0"})
        if resp and resp.get("status") == "success":
            results.extend(resp.get("data", []))
        # Upcoming matches (scheduled, not started yet)
        resp2 = _get("matches", {"offset": "0"})
        if resp2 and resp2.get("status") == "success":
            upcoming = resp2.get("data", [])
            # Deduplicate by match id
            existing_ids = {m.get("id") for m in results}
            for m in upcoming:
                if m.get("id") not in existing_ids:
                    results.append(m)
                    existing_ids.add(m.get("id"))
        return results
    return _cached("live_matches", 120, _fetch) or []


def find_match_id(title: str) -> Optional[str]:
    """
    Find the CricAPI match ID for a match title.
    Tries fuzzy team-name matching against currentMatches.
    title format: "Team A vs Team B"
    """
    matches = get_live_matches()
    if not matches:
        return None
    title_lower = title.lower()
    parts = title_lower.split(" vs ")
    team_a = parts[0].strip() if parts else ""
    team_b = parts[1].strip() if len(parts) > 1 else ""

    best_id = None
    best_score = 0
    for m in matches:
        name = m.get("name", "").lower()
        score = 0
        if team_a and _fuzzy_in(team_a, name):
            score += 2
        if team_b and _fuzzy_in(team_b, name):
            score += 2
        # Prefer T20 / not ended
        if m.get("matchType") == "t20":
            score += 1
        if not m.get("matchEnded"):
            score += 1
        if score > best_score:
            best_score = score
            best_id = m.get("id")
    return best_id if best_score >= 2 else None


def _fuzzy_in(team: str, text: str) -> bool:
    """Check if significant words from team name appear in text."""
    # Skip common short words
    stop = {"the", "vs", "fc", "cc", "xi", "a", "an", "of"}
    words = [w for w in team.split() if len(w) > 2 and w not in stop]
    if not words:
        return False
    return any(w in text for w in words)


# ── Match detail ───────────────────────────────────────────────────────────

def get_match_info(match_id: str) -> Optional[dict]:
    """Full match info including toss, venue, score. Cached 10 min."""
    def _fetch():
        resp = _get("match_info", {"id": match_id})
        if not resp or resp.get("status") != "success":
            return None
        return resp.get("data")
    return _cached(f"info_{match_id}", 120, _fetch)


def get_toss_info(match_id: str) -> dict:
    """
    Returns toss details for a match.
    {
        "toss_winner": "Mumbai Indians",
        "toss_choice": "bat",   # "bat" or "bowl"
        "batting_first": "Mumbai Indians",
        "bowling_first": "Sunrisers Hyderabad",
        "venue": "Wankhede Stadium, Mumbai",
    }
    """
    info = get_match_info(match_id)
    if not info:
        return {}
    toss_winner = info.get("tossWinner", "")
    toss_choice = info.get("tossChoice", "")
    teams = info.get("teams", [])
    batting_first = ""
    bowling_first = ""
    if toss_winner and toss_choice:
        if toss_choice.lower() == "bat":
            batting_first = toss_winner
            bowling_first = next((t for t in teams if t.lower() != toss_winner.lower()), "")
        else:
            bowling_first = toss_winner
            batting_first = next((t for t in teams if t.lower() != toss_winner.lower()), "")
    return {
        "toss_winner": toss_winner,
        "toss_choice": toss_choice,
        "batting_first": batting_first,
        "bowling_first": bowling_first,
        "venue": info.get("venue", ""),
        "status": info.get("status", ""),
        "score": info.get("score", []),
        "match_started": info.get("matchStarted", False),
        "match_ended": info.get("matchEnded", False),
        "bbb_enabled": info.get("bbbEnabled", False),
    }


# ── Live scorecard ─────────────────────────────────────────────────────────

def get_scorecard(match_id: str) -> Optional[dict]:
    """Full scorecard with innings breakdown."""
    resp = _get("match_scorecard", {"id": match_id})
    if not resp or resp.get("status") != "success":
        return None
    return resp.get("data")


# ── Ball by ball ───────────────────────────────────────────────────────────

def get_ball_by_ball(match_id: str, offset: int = 0) -> list:
    """
    Ball-by-ball commentary. Cached 2 min (fresh enough for live play).
    Only call when bbbEnabled=True to avoid wasting hits.
    """
    def _fetch():
        resp = _get("match_bbb", {"id": match_id, "offset": str(offset)})
        if not resp or resp.get("status") != "success":
            return []
        return resp.get("data", {}).get("bbb", [])
    return _cached(f"bbb_{match_id}", 30, _fetch) or []


def get_team_recent_form(team_name: str, n: int = 5) -> dict:
    """
    Compute recent form from cached match list (zero extra API calls).
    Returns: wins, losses, matches, win_rate, streak, momentum
    """
    empty = {"wins": 0, "losses": 0, "matches": 0,
             "win_rate": 0.5, "streak": 0, "momentum": "unknown"}

    entry = _cache.get("live_matches")
    all_matches: list = entry["data"] if entry else []
    if not all_matches:
        all_matches = get_live_matches()

    team_lower = team_name.lower().strip()
    team_words = [w for w in team_lower.split() if len(w) >= 3]
    if not team_words:
        return empty

    results: list[bool] = []
    for m in all_matches:
        if not m.get("matchEnded"):
            continue
        name = m.get("name", "").lower()
        if not any(w in name for w in team_words):
            continue
        status = m.get("status", "").lower()
        won = "won" in status and any(w in status for w in team_words)
        results.append(won)

    recent = list(reversed(results))[:n]
    if len(recent) < 2:
        return empty

    wins = sum(recent)
    total = len(recent)
    win_rate = wins / total

    streak = 0
    for res in recent:
        if res and streak >= 0:
            streak += 1
        elif not res and streak <= 0:
            streak -= 1
        else:
            break

    momentum = ("hot"     if win_rate >= 0.70 else
                "warm"    if win_rate >= 0.55 else
                "cold"    if win_rate <= 0.30 else
                "neutral")

    return {"wins": wins, "losses": total - wins, "matches": total,
            "win_rate": round(win_rate, 3), "streak": streak, "momentum": momentum}


def bust_match_cache(match_id: str):
    """Force-expire all cache entries for a specific match."""
    for key in list(_cache.keys()):
        if match_id in key:
            del _cache[key]


def is_configured() -> bool:
    return bool(CRICAPI_KEY)
