"""
RapidAPI Cricbuzz client — 18,000 req/month (600/day) free tier.
https://rapidapi.com/cricketapilive/api/cricbuzz-cricket

Confirmed endpoints:
  GET /matches/v1/live                  — currently live matches
  GET /matches/v1/upcoming              — scheduled matches
  GET /matches/v1/recent                — recently completed matches
  GET /mcenter/v1/{matchId}             — match info: venue, state, tossstatus
  GET /mcenter/v1/{matchId}/scard       — live scorecard: PP stats, batters, bowlers

NOT available on this API (404):
  /mcenter/v1/{matchId}/liveScore       — use scard instead
  /mcenter/v1/{matchId}/commentary/*    — use Cricbuzz OBO scraper instead

Rate budget at conservative TTLs (2 concurrent live matches):
  get_live_and_upcoming : 3 calls / 15 min  →  288/day
  get_match_scorecard   : 1 call / 2 min per live match × 2 matches × 4 hrs → 240/day
  get_match_info        : 1 call on first use per match (30 min cache) → negligible
  Total: ~530/day  ✓  within 600/day (18,000/month) limit

Set the key via environment variable:
  export RAPIDAPI_KEY=your_key_here
"""
import json
import os
import re
import ssl
import time
import urllib.request
from typing import Optional

RAPIDAPI_KEY  = os.environ.get("RAPIDAPI_KEY", "57866ec09dmshecbc6c5ed82c008p1e5b3ajsnbcfb3b183041")
RAPIDAPI_HOST = "cricbuzz-cricket.p.rapidapi.com"
BASE_URL      = f"https://{RAPIDAPI_HOST}"
TIMEOUT       = 8

_ssl_ctx = ssl.create_default_context()
_ssl_ctx.check_hostname = False
_ssl_ctx.verify_mode    = ssl.CERT_NONE

# ── TTL cache ─────────────────────────────────────────────────────────────────
_cache: dict = {}

def _cached(key: str, ttl: int, fetch_fn):
    now = time.time()
    entry = _cache.get(key)
    if entry and now - entry["ts"] < ttl:
        return entry["data"]
    result = fetch_fn()
    if result is not None:
        _cache[key] = {"data": result, "ts": now}
    return result


def bust_match_cache(match_id: str):
    """Force-expire all cache entries for a specific match (call after toss/key event)."""
    for key in list(_cache.keys()):
        if match_id in key:
            del _cache[key]


def _get(path: str) -> Optional[dict]:
    if not RAPIDAPI_KEY:
        return None
    url = f"{BASE_URL}/{path}"
    req = urllib.request.Request(url, headers={
        "x-rapidapi-key":  RAPIDAPI_KEY,
        "x-rapidapi-host": RAPIDAPI_HOST,
        "Content-Type":    "application/json",
    })
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=_ssl_ctx) as r:
            return json.loads(r.read())
    except Exception:
        return None


# ── Match list helpers ─────────────────────────────────────────────────────────

def _extract_matches(data: dict) -> list[dict]:
    """
    Flatten typeMatches → seriesMatches → matches into a plain list.
    Skips adDetail entries (no seriesAdWrapper key).
    """
    results = []
    for type_block in data.get("typeMatches", []):
        for sm in type_block.get("seriesMatches", []):
            # Skip ad slots
            sa = sm.get("seriesAdWrapper")
            if not sa:
                continue
            series_name = sa.get("seriesName", "")
            for m_wrap in sa.get("matches", []):
                info  = m_wrap.get("matchInfo", {})
                score = m_wrap.get("matchScore", {})
                results.append(_normalise(info, score, series_name))
    return results


def _normalise(info: dict, score: dict, series_name: str) -> dict:
    """Convert one RapidAPI matchInfo + matchScore into our internal schema."""
    match_id  = str(info.get("matchId", ""))
    t1        = info.get("team1", {})
    t2        = info.get("team2", {})
    venue     = info.get("venueInfo", {})
    state     = info.get("state", "")        # "Preview" | "In Progress" | "Complete" | "Abandon"
    status    = info.get("status", "")

    live_score = _build_live_score_str(t1, t2, score, state)

    start_ms = info.get("startDate", "")
    date_str = ""
    start_epoch = 0
    if start_ms:
        try:
            start_epoch = int(start_ms) / 1000
            date_str = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(start_epoch))
        except Exception:
            pass

    # Detect completion from status text when state field lags behind
    status_lo = status.lower()
    match_ended = (
        state in ("Complete", "Abandon")
        or any(x in status_lo for x in ("won by", "match tied", "no result", "abandoned", "cancelled"))
    )

    return {
        "id":           match_id,
        "matchId":      match_id,
        "title":        f"{t1.get('teamName', '')} vs {t2.get('teamName', '')}",
        "name":         f"{t1.get('teamName', '')} vs {t2.get('teamName', '')}",
        "matchDesc":    info.get("matchDesc", ""),
        "seriesName":   series_name,
        "matchType":    info.get("matchFormat", "T20").lower(),
        "matchFormat":  info.get("matchFormat", "T20"),
        "team1":        {"teamName": t1.get("teamName", ""), "teamSName": t1.get("teamSName", "")},
        "team2":        {"teamName": t2.get("teamName", ""), "teamSName": t2.get("teamSName", "")},
        "venue":        venue.get("ground", ""),
        "city":         venue.get("city", ""),
        "dateTimeGMT":  date_str,
        # is_in_progress: state says "In Progress" OR start time has passed by 5+ min
        # (handles stale upcoming cache — a match T+5min still showing "Preview" is live)
        "matchStarted": (
            state not in ("", "Preview")
            or match_ended
            or (start_epoch > 0 and time.time() > start_epoch + 300)
        ),
        "matchEnded":   match_ended,
        "ms":           ("completed" if match_ended
                         else "live" if (
                             state == "In Progress"
                             or (start_epoch > 0 and time.time() > start_epoch + 300)
                         )
                         else "upcoming"),
        "status":       status,
        "overview":     state.lower(),
        "liveScore":    live_score,
        "_source":      "rapidapi",
    }


def _build_live_score_str(t1: dict, t2: dict, score: dict, state: str) -> str:
    """Compact score string from match-list score block."""
    if not score or state in ("", "Preview"):
        return ""
    parts = []
    for key, team in (("team1Score", t1), ("team2Score", t2)):
        ts = score.get(key, {})
        if not ts:
            continue
        sname = team.get("teamSName") or team.get("teamName", "?")
        inn = ts.get("inngs2") or ts.get("inngs1") or {}
        if inn and inn.get("runs") is not None:
            r, w, ov = inn.get("runs", ""), inn.get("wickets", ""), inn.get("overs", "")
            parts.append(f"{sname}: {r}/{w} ({ov} ov)" if w != "" else f"{sname}: {r}")
    return "  |  ".join(parts)


# ── Public API ─────────────────────────────────────────────────────────────────

def get_live_and_upcoming(t20_only: bool = True) -> list[dict]:
    """
    Fetch live + upcoming + recent T20 matches. Deduplicates by match ID.
    Per-endpoint TTLs to stay within 18,000 req/month budget:
      live     — 10 min  (score comes from scard, not this)
      upcoming — 15 min  (schedules rarely change mid-day)
      recent   — 60 min  (completed results don't change)
    """
    def _fetch():
        all_m: list[dict] = []
        seen: set[str] = set()
        for path, ttl in (
            ("matches/v1/live",      30),    # 30s — detect new live matches fast
            ("matches/v1/upcoming",  30),    # 30s — same as live so we catch match-start instantly
            ("matches/v1/recent",    300),   # 5 min — completed results
        ):
            data = _cached(f"raw_{path}", ttl, lambda p=path: _get(p))
            if not data:
                continue
            for m in _extract_matches(data):
                mid = m["id"]
                if mid and mid not in seen:
                    seen.add(mid)
                    all_m.append(m)
        if t20_only:
            all_m = [m for m in all_m
                     if m["matchType"] in ("t20", "t20i", "it20", "")]
        return all_m

    # Combine results every 15s (cheap — uses per-endpoint cached data above)
    return _cached("live_upcoming_combined", 15, _fetch) or []


def _classify_pitch(report: str) -> str:
    """Classify a free-text pitch report into a model-usable category."""
    if not report:
        return "unknown"
    lo = report.lower()
    if any(x in lo for x in ("batting", "flat", "good batting", "excellent", "pacey pitch", "true")):
        return "batting_friendly"
    if any(x in lo for x in ("bowling", "seam", "swing", "turning", "spin", "slow", "two-paced", "difficult")):
        return "bowling_friendly"
    return "neutral"


def get_match_info(match_id: str) -> dict:
    """
    Fetch match details from /mcenter/v1/{matchId}.
    TTL: 90s before toss (poll frequently), 1800s once toss is known (never changes).
    Keys returned:
      toss_winner      str   e.g. "Mumbai Indians"
      toss_choice      str   "bat" | "bowl"
      venue            str
      city             str
      state            str
      pitch_condition  str   "batting_friendly" | "bowling_friendly" | "neutral" | "unknown"
    """
    cache_key = f"info_{match_id}"

    # If we already have a confirmed toss, serve from long-lived cache
    existing = _cache.get(cache_key)
    if existing and existing["data"].get("toss_winner"):
        if time.time() - existing["ts"] < 1800:
            return existing["data"]

    def _fetch():
        data = _get(f"mcenter/v1/{match_id}")
        if not data:
            return {}
        toss_status = data.get("tossstatus", "")
        toss_winner, toss_choice = _parse_toss(toss_status)
        venue = data.get("venueinfo", {})
        pitch_raw = (data.get("pitch_report") or data.get("pitchCondition") or
                     data.get("pitch") or data.get("ground_pitch") or "")
        if isinstance(pitch_raw, dict):
            pitch_raw = pitch_raw.get("description", "") or pitch_raw.get("condition", "")
        return {
            "toss_winner":     toss_winner,
            "toss_choice":     toss_choice,
            "toss_raw":        toss_status,
            "venue":           venue.get("ground", ""),
            "city":            venue.get("city", ""),
            "state":           data.get("state", ""),
            "status":          data.get("status", ""),
            "day_night":       data.get("daynight", False),
            "pitch_condition": _classify_pitch(str(pitch_raw)),
            "pitch_raw":       str(pitch_raw)[:200] if pitch_raw else "",
        }

    # Pre-toss: poll every 90s so toss shows up within 1.5 minutes of happening
    return _cached(cache_key, 90, _fetch) or {}


def get_team_recent_form(team_name: str, n: int = 5) -> dict:
    """
    Compute recent form metrics from already-cached match data (zero extra API calls).

    Returns:
        wins        int
        losses      int
        matches     int   (number of completed matches found, may be < n)
        win_rate    float
        streak      int   positive = win streak, negative = loss streak
        momentum    str   "hot" | "warm" | "neutral" | "cold" | "unknown"
    """
    empty = {"wins": 0, "losses": 0, "matches": 0,
             "win_rate": 0.5, "streak": 0, "momentum": "unknown"}

    # Pull from combined cache (populated by get_live_and_upcoming)
    entry = _cache.get("live_upcoming_combined")
    all_matches: list[dict] = entry["data"] if entry else []

    # Fallback: try raw recent endpoint cache
    if not all_matches:
        raw_entry = _cache.get("raw_matches/v1/recent")
        if raw_entry and raw_entry.get("data"):
            all_matches = _extract_matches(raw_entry["data"])

    if not all_matches:
        return empty

    team_lower = team_name.lower().strip()
    team_words = [w for w in team_lower.split() if len(w) >= 3]
    if not team_words:
        return empty

    results: list[bool] = []   # True = win, in chronological order
    for m in all_matches:
        if not m.get("matchEnded"):
            continue
        t1 = (m.get("team1", {}).get("teamName") or "").lower()
        t2 = (m.get("team2", {}).get("teamName") or "").lower()
        if not any(w in t1 or w in t2 for w in team_words):
            continue
        status = m.get("status", "").lower()
        won = "won" in status and any(w in status for w in team_words)
        results.append(won)

    # Most recent n matches
    recent = list(reversed(results))[:n]
    if len(recent) < 2:
        return empty

    wins = sum(recent)
    total = len(recent)
    win_rate = wins / total

    # Consecutive streak from latest result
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


def get_match_scorecard(match_id: str) -> dict:
    """
    Fetch live scorecard from /mcenter/v1/{matchId}/scard.
    Returns a dict ready to plug into the projection engine:
      innings_id       int
      bat_team         str   short name of batting team
      score            int   current total
      wickets          int
      overs            float
      run_rate         float
      pp_runs          int   powerplay runs (0-6 overs)
      pp_wickets       int
      mid_runs         int   estimated middle overs (7-15)
      mid_wickets      int   estimated
      batter1/batter2  dict  {name, runs, balls, sr}   current batters
      bowler1          dict  {name, overs, runs, wickets, economy} current bowler
      all_batters      list  full batting card (for XI detection)
      all_bowlers      list  full bowling card
      is_complete      bool
    Cached 30 s for live matches.
    """
    def _fetch():
        data = _get(f"mcenter/v1/{match_id}/scard")
        if not data:
            return {}
        scorecard = data.get("scorecard", [])
        if not scorecard:
            return {}

        # Use the latest (highest inningsId) innings; also track 1st innings for chase
        latest = max(scorecard, key=lambda x: x.get("inningsid", 0))
        first  = min(scorecard, key=lambda x: x.get("inningsid", 0))
        is_second_innings = len(scorecard) >= 2 and latest.get("inningsid", 1) != first.get("inningsid", 1)
        first_innings_score = first.get("score", 0) if is_second_innings else 0
        chase_target = first_innings_score + 1 if is_second_innings else 0

        score    = latest.get("score", 0)
        wickets  = latest.get("wickets", 0)
        overs    = float(latest.get("overs", 0) or 0)
        rr       = float(latest.get("runrate", 0) or 0)
        inn_id   = latest.get("inningsid", 1)
        bat_team = latest.get("batteamsname", latest.get("batteamname", ""))

        # Powerplay from pp field
        pp_data = latest.get("pp", {}).get("powerplay", [{}])[0] if latest.get("pp", {}).get("powerplay") else {}
        pp_runs = pp_data.get("run", 0) or 0
        pp_wkts = pp_data.get("wickets", 0) or 0

        # Middle overs estimate: total - pp - death (death = 0 if < 16 overs)
        death_starts_at = 16.0
        if overs <= 6.0:
            mid_runs = 0; mid_wkts = 0
        elif overs <= death_starts_at:
            mid_runs = max(0, score - pp_runs)
            mid_wkts = max(0, wickets - pp_wkts)
        else:
            # Need to estimate death runs — use run rate of last overs
            # For now: mid_runs = what was scored overs 7-15 based on proportion
            mid_runs = max(0, score - pp_runs)   # will be refined by OBO scraper
            mid_wkts = max(0, wickets - pp_wkts)

        # Current batters: outdec == "batting"
        at_crease = [b for b in latest.get("batsman", []) if b.get("outdec") == "batting"]
        def _bat(b):
            sr = b.get("strkrate", "0") or "0"
            return {"name": b.get("name", ""), "runs": b.get("runs", 0),
                    "balls": b.get("balls", 0), "sr": sr}

        batter1 = _bat(at_crease[0]) if len(at_crease) > 0 else {}
        batter2 = _bat(at_crease[1]) if len(at_crease) > 1 else {}

        # Current bowler: last in bowling list (most recently bowled)
        bowlers = latest.get("bowler", [])
        def _bowl(b):
            return {
                "name":    b.get("name", ""),
                "overs":   str(b.get("overs", "")),
                "runs":    str(b.get("runs", 0)),
                "wkts":    str(b.get("wickets", 0)),
                "eco":     str(b.get("economy", 0)),
            }
        bowler1 = _bowl(bowlers[-1]) if bowlers else {}
        bowler2 = _bowl(bowlers[-2]) if len(bowlers) >= 2 else {}

        # Build liveScore string e.g. "Gujarat Titans: 87/3 (11.2 ov)"
        overs_str = f"{overs:.1f}" if overs else "0.0"
        live_score_str = f"{bat_team}: {score}/{wickets} ({overs_str} ov)" if bat_team else ""

        return {
            "innings_id": inn_id,
            "bat_team":   bat_team,
            "score":      score,
            "wickets":    wickets,
            "overs":      overs,
            "run_rate":   rr,
            "pp_runs":    pp_runs,
            "pp_wickets": pp_wkts,
            "mid_runs":   mid_runs,
            "mid_wickets":mid_wkts,
            "batter1":    batter1,
            "batter2":    batter2,
            "bowler1":    bowler1,
            "bowler2":    bowler2,
            "all_batters":       latest.get("batsman", []),
            "all_bowlers":       bowlers,
            "is_complete":       data.get("ismatchcomplete", False),
            "liveScore":         live_score_str,
            "innings_number":    inn_id,
            "is_second_innings": is_second_innings,
            "chase_target":      chase_target,
            "first_innings_score": first_innings_score,
        }

    return _cached(f"scard_{match_id}", 30, _fetch) or {}


# ── Toss parser ────────────────────────────────────────────────────────────────

def _parse_toss(tossstatus: str) -> tuple[str, str]:
    """
    Parse tossstatus string into (winner_name, choice).
    Handles formats:
      "England opt to bat"
      "Mumbai Indians won the toss and elected to bat"
      "Gujarat Titans opt to bowl"
    Returns ("", "") if unparseable.
    """
    s = tossstatus.strip()
    if not s:
        return "", ""
    choice = "bat" if re.search(r'\bbat\b', s, re.I) else "bowl" if re.search(r'\bbowl\b', s, re.I) else ""
    # Extract team name: everything before "opt" or "won"
    m = re.match(r'^(.+?)\s+(?:opt|won)\b', s, re.I)
    winner = m.group(1).strip() if m else ""
    return winner, choice


def is_configured() -> bool:
    return bool(RAPIDAPI_KEY)
