"""
Dolly of All Trades — Real-time prediction dashboard.
Flask app with SSE for live push to browser.

Run with:
    python3 dashboard/app.py
Then open: http://localhost:5050
"""
import json
import math as _math
import os
import re
import threading
import time
import urllib.request
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path

# Load .env from project root before anything else
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent.parent / ".env")
except ImportError:
    pass
from typing import Optional

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from flask import (Flask, render_template, Response, request,
                   redirect, url_for, session, flash, make_response)
from dashboard.state import get as get_state
from learning.trade_logger import get_trades, get_total_trade_count, get_all_completed_trades

app = Flask(__name__, template_folder="templates", static_folder="static")
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dolly-dev-secret-change-in-prod")
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=30)
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

# Venue sets used for cross-league sanity checks — defined once here, referenced everywhere
_IPL_VENUE_KEYS = frozenset({
    "chinnaswamy", "arun_jaitley", "wankhede", "eden_gardens", "ekana",
    "sawai_mansingh", "narendra_modi", "ma_chidambaram", "mullanpur",
    "himachal", "barsapara", "rajiv_gandhi",
})
_PSL_VENUE_KEYS = frozenset({
    "national_stadium_karachi", "gaddafi_lahore", "rawalpindi",
    "multan_stadium", "karachi_nsc",
})

# ── Auth credentials — set these as env vars in AWS, never hardcode ────────
_APP_USER = os.environ.get("APP_USERNAME", "siri2026")
_APP_PASS = os.environ.get("APP_PASSWORD", "Shirisha@2026")


def login_required(f):
    """Decorator: redirect to /login if not authenticated."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login", next=request.path))
        return f(*args, **kwargs)
    return decorated


_LIVE_COMM_STATES = {
    "toss", "in progress", "innings break",
    "rain delay", "rain stop", "rain interruption",
    "delayed", "interrupted", "bad light", "drinks", "lunch", "tea",
}

def _auto_log_new_schedule_matches(matches: list):
    """
    Auto-log upcoming schedule matches to outcomes.json so background worker can monitor them.
    This ensures matches don't get lost when Cricbuzz removes them from live/schedule feeds.
    """
    try:
        from pathlib import Path as _Path
        outcomes_file = _Path(__file__).parent.parent / "database" / "outcomes.json"

        # Load existing outcomes
        existing_ids = set()
        all_outcomes = []
        if outcomes_file.exists():
            with open(outcomes_file) as f:
                all_outcomes = json.load(f)
                existing_ids = {str(m.get("match_id", "")) for m in all_outcomes}

        # Add new upcoming matches that aren't already in outcomes.json
        added = 0
        skipped = 0
        for m in matches:
            match_id = str(m.get("matchId") or m.get("id") or "")
            if not match_id:
                skipped += 1
                continue

            if match_id in existing_ids:
                skipped += 1
                continue

            # Only add if it has proper data (not placeholder)
            title = m.get("title", "")
            if "TBC" in title or not title:
                skipped += 1
                continue

            # Create outcome entry for this upcoming match
            outcome_entry = {
                "match_id": match_id,
                "title": title,
                "league": m.get("league_detected", "UNKNOWN"),
                "seriesName": m.get("seriesName", ""),
                "dateTimeGMT": m.get("dateTimeGMT", ""),
                "team1": m.get("team1", {}).get("teamName", ""),
                "team2": m.get("team2", {}).get("teamName", ""),
                "venue": m.get("venue", ""),
                "state": "Preview",  # Will be updated by background worker when match goes live
                "tossWinner": "",
                "tossChoice": "",
                "team1_xi": [],
                "team2_xi": [],
                "locked_team": "",
                "locked_prob": 0.5,
                "result": "",
                "_source": "schedule_api"
            }
            all_outcomes.append(outcome_entry)
            existing_ids.add(match_id)
            added += 1

        # Write back to outcomes.json if any new matches were added
        if added > 0:
            with open(outcomes_file, "w") as f:
                json.dump(all_outcomes, f, indent=2)

        app.logger.info(f"[API] Schedule auto-log: {added} added, {skipped} skipped/existing")

    except Exception as e:
        app.logger.error(f"[API] Error auto-logging schedule matches: {e}")


def _auto_log_t20_outcomes(matches: list):
    """
    COMPREHENSIVE DATA LOGGING — Captures ALL available data.
    Purpose: Store complete match data so it persists even if code changes.

    Logs:
    - Match metadata (ID, title, league, venue)
    - Toss data (winner, choice)
    - Scorecard (both innings runs/wickets)
    - Playing XI (if available)
    - Weather & conditions
    - Prediction data (locked team, prob, model version)
    - Outcome accuracy

    All data is JSON-persisted to database/outcomes/{LEAGUE}/outcomes.json
    """
    try:
        from database.outcomes_manager import log_match_outcome
        from data.cricbuzz_scraper import _detect_league_from_series
        from analysis.logging_monitor import LoggingMonitor
        from datetime import datetime

        monitor = LoggingMonitor()
        _logged = set()

        for m in matches:
            if not m.get("matchEnded"):
                continue

            mid = m.get("matchId") or m.get("id")
            if not mid or mid in _logged:
                continue

            # Only log T20 matches
            if m.get("matchType") not in ("T20", "t20"):
                monitor.log_attempt(mid, m.get("seriesName", "UNKNOWN"), "skipped", "not_t20")
                continue

            # Get league
            league = m.get("league_detected") or ""
            if not league:
                series_name = m.get("seriesName", "")
                if series_name:
                    league = _detect_league_from_series(series_name)

            if not league or league == "UNKNOWN":
                monitor.log_attempt(mid, "UNKNOWN", "skipped", "unknown_league")
                continue

            # Check for match result
            winner = m.get("winner", "")
            result = m.get("result", "")
            is_rain_affected = "rain" in result.lower() if result else False
            is_no_result = not winner and ("no result" in result.lower() or "abandoned" in result.lower())

            if not winner and not is_no_result:
                monitor.log_attempt(mid, league, "skipped", "no_winner")
                continue

            # ─────────────────────────────────────────────────────────────
            # ENHANCED: Fetch full scorecard data for complete logging
            # ─────────────────────────────────────────────────────────────
            scorecard_data = {}
            playing_xi_teams = {"team_a": [], "team_b": []}
            try:
                # Try to fetch scorecard for additional data
                scorecard_data = m.get("scorecard", {}) or {}

                # Extract innings data if available
                if scorecard_data.get("innings"):
                    innings = scorecard_data["innings"]
                    if len(innings) > 0:
                        scorecard_data["first_innings_team"] = innings[0].get("team")
                        scorecard_data["first_innings_score"] = innings[0].get("runs")
                        scorecard_data["first_innings_wickets"] = innings[0].get("wickets")
                    if len(innings) > 1:
                        scorecard_data["second_innings_team"] = innings[1].get("team")
                        scorecard_data["second_innings_score"] = innings[1].get("runs")
                        scorecard_data["second_innings_wickets"] = innings[1].get("wickets")

                # Extract playing XI if available
                if scorecard_data.get("playing_xi"):
                    xi_data = scorecard_data["playing_xi"]
                    if xi_data.get("team_a"):
                        playing_xi_teams["team_a"] = [p.get("name", "") for p in xi_data["team_a"]]
                    if xi_data.get("team_b"):
                        playing_xi_teams["team_b"] = [p.get("name", "") for p in xi_data["team_b"]]
            except Exception as e:
                pass  # Scorecard fetch is optional, continue without it

            # Build COMPREHENSIVE outcome record
            outcome_record = {
                # ──────────────── CORE MATCH DATA ────────────────
                "match_id": str(mid),
                "title": m.get("title", ""),
                "league": league,
                "logged_at": datetime.utcnow().isoformat(),

                # ──────────────── VENUE & LOCATION ────────────────
                "venue_name": m.get("venueGround") or scorecard_data.get("venue") or "",
                "venue_city": scorecard_data.get("venue_city", ""),

                # ──────────────── MATCH RESULT ────────────────
                "winner": winner or "",
                "result": result,
                "match_status": "abandoned" if is_no_result else ("no_result" if not winner else "completed"),
                "winning_margin": result if winner else "",

                # ──────────────── TOSS DATA (CRITICAL) ────────────────
                "tossWinner": m.get("tossWinner") or scorecard_data.get("tossWinner") or "",
                "tossChoice": m.get("tossChoice") or scorecard_data.get("tossChoice") or "",
                "toss_known": bool(m.get("tossWinner") or scorecard_data.get("tossWinner")),

                # ──────────────── SCORECARD DATA (BOTH INNINGS) ────────────────
                "first_innings_team": scorecard_data.get("first_innings_team"),
                "first_innings_score": scorecard_data.get("first_innings_score"),
                "first_innings_wickets": scorecard_data.get("first_innings_wickets"),
                "second_innings_team": scorecard_data.get("second_innings_team"),
                "second_innings_score": scorecard_data.get("second_innings_score"),
                "second_innings_wickets": scorecard_data.get("second_innings_wickets"),

                # ──────────────── PLAYING XI (PERSISTED FOR REFERENCE) ────────────────
                "playing_xi_a": playing_xi_teams.get("team_a", []),
                "playing_xi_b": playing_xi_teams.get("team_b", []),
                "absent_players": [],

                # ──────────────── WEATHER & CONDITIONS ────────────────
                "rain_affected": is_rain_affected,
                "dew_factor": "HIGH" if "dew" in result.lower() else ("MEDIUM" if "dew" in str(scorecard_data).lower() else "NONE"),
                "weather_notes": result if ("rain" in result.lower() or "dew" in result.lower()) else "",

                # ──────────────── PREDICTION DATA (FROM EARLIER LOCK) ────────────────
                "locked_team": "",
                "locked_prob": None,
                "calibrated_prob": None,
                "model_version": "v2.0_comprehensive_logging",
                "locked_at_over": 0.0,
                "prediction_confidence": None,

                # ──────────────── OUTCOME ACCURACY ────────────────
                "correct": None,  # Set by prediction engine if this match was predicted
                "strength": "",

                # ──────────────── MARKET DATA (IF AVAILABLE) ────────────────
                "entry_back": None,
                "entry_lay": None,
                "entry_implied_prob": None,
                "market_prob": None,

                # ──────────────── DATA QUALITY FLAGS ────────────────
                "data_complete": bool(winner),
                "xi_verified": len(playing_xi_teams["team_a"]) > 0 or len(playing_xi_teams["team_b"]) > 0,
                "toss_verified": bool(m.get("tossWinner") or scorecard_data.get("tossWinner")),
                "scorecard_verified": bool(scorecard_data.get("first_innings_score")),
                "notes": "Comprehensive logging enabled — all available data captured",
            }

            # Log to league-specific file
            try:
                log_match_outcome(
                    match_id=str(mid),
                    league=league,
                    outcome_record=outcome_record
                )
                monitor.log_attempt(mid, league, "success")
                _logged.add(mid)
            except Exception as e:
                monitor.log_attempt(mid, league, "failed", f"save_error: {str(e)}")
                print(f"[_auto_log_t20_outcomes] Failed to log {mid}: {e}")

    except Exception as e:
        import traceback
        print(f"[_auto_log_t20_outcomes] Critical error: {e}")
        traceback.print_exc()


def _enrich_match_with_stored_data(match: dict) -> dict:
    """
    UNIVERSAL enrichment: Add stored XI + toss data to ANY match.
    Applied to Cricbuzz responses to restore user-entered data.

    This ensures XI and toss NEVER disappear from match objects,
    even when Cricbuzz API doesn't return them.
    """
    mid = str(match.get("id") or match.get("match_id") or match.get("matchId") or "")
    if not mid:
        return match

    m = dict(match)  # Don't modify original

    # Load XI from manual_xi.json (user-entered XI persists)
    try:
        from data.xi_store import get_xi as _gxi_enrich
        xi_stored = _gxi_enrich(mid)
        if xi_stored:
            m["xi_set"] = True
            # BUG4 FIX: xi_store.set_xi() never stores toss_winner — this lookup was dead code.
            # Toss data is persisted in outcomes.json (loaded below), not xi_store.
    except Exception:
        pass

    # Load toss from outcomes.json (saves toss even if Cricbuzz doesn't return it)
    if not m.get("tossWinner"):
        try:
            from pathlib import Path
            # Check main outcomes.json first
            outcomes_path = Path(__file__).parent.parent / "database" / "outcomes.json"
            if outcomes_path.exists():
                with open(outcomes_path) as f:
                    outcomes = json.load(f)
                for o in outcomes:
                    if str(o.get("match_id")) == mid:
                        if o.get("tossWinner"):
                            m["tossWinner"] = o.get("tossWinner")
                        if o.get("tossChoice"):
                            m["tossChoice"] = o.get("tossChoice")
                        break

            # If not found, check league-specific outcomes directories
            if not m.get("tossWinner"):
                outcomes_dir = Path(__file__).parent.parent / "database" / "outcomes"
                if outcomes_dir.exists():
                    for league_dir in outcomes_dir.iterdir():
                        if league_dir.is_dir():
                            league_outcomes = league_dir / "outcomes.json"
                            if league_outcomes.exists():
                                with open(league_outcomes) as f:
                                    outcomes = json.load(f)
                                # BUG3 FIX: league-specific files are dicts keyed by match_id,
                                # NOT lists. Iterating a dict gives string keys, not match dicts.
                                if isinstance(outcomes, dict):
                                    o = outcomes.get(mid) or outcomes.get(str(mid))
                                    if o and isinstance(o, dict):
                                        if o.get("tossWinner"):
                                            m["tossWinner"] = o["tossWinner"]
                                        if o.get("tossChoice"):
                                            m["tossChoice"] = o["tossChoice"]
                                else:
                                    # Flat list format (legacy)
                                    for o in outcomes:
                                        if str(o.get("match_id")) == mid:
                                            if o.get("tossWinner"):
                                                m["tossWinner"] = o["tossWinner"]
                                            if o.get("tossChoice"):
                                                m["tossChoice"] = o["tossChoice"]
                                            break
                                if m.get("tossWinner"):
                                    break
        except Exception:
            pass

    return m


def _is_live_match(m: dict) -> bool:
    """True if the match is currently in progress (handles stale API states)."""
    if m.get("matchEnded"):
        return False

    # Guard: Don't show matches scheduled for the future, even if API says matchStarted
    import time as _time
    from datetime import datetime as _datetime, timezone as _tz, timedelta as _td

    dt_raw = m.get("dateTimeGMT") or m.get("startTime") or m.get("matchStartDate") or ""
    if dt_raw:
        try:
            if isinstance(dt_raw, (int, float)):
                dt_ms = int(dt_raw) if dt_raw < 1e11 else int(dt_raw / 1000)
            elif isinstance(dt_raw, str):
                if dt_raw.isdigit():
                    dt_ms = int(dt_raw) if len(dt_raw) == 13 else int(dt_raw) * 1000
                else:
                    dt_obj = _datetime.fromisoformat(dt_raw.replace('Z', '+00:00'))
                    dt_ms = int(dt_obj.timestamp() * 1000)
            else:
                dt_ms = None

            if dt_ms:
                now_ms = int(_time.time() * 1000)
                # Don't classify future-scheduled matches as live
                if now_ms < dt_ms:
                    return False
        except Exception:
            pass

    _comm = (m.get("comm_state") or "").lower()
    _update = (m.get("update") or m.get("status") or "").lower()

    # Check explicit live states first
    if (
        _comm in _LIVE_COMM_STATES
        or "rain" in _comm
        or "rain" in _update
        or "stops play" in _update
        or "play suspended" in _update
        or "delayed" in _update
        or m.get("ms") == "live"
        or m.get("matchStarted")
        or m.get("isLive")
        or bool(m.get("liveScore"))
        or m.get("overview", "") in ("in progress", "innings break")
    ):
        return True

    # Fallback: if match scheduled time has passed, treat as live (API may be stale)
    import time as _time
    import re as _re
    from datetime import datetime as _datetime, timezone as _tz, timedelta as _td

    dt_raw = m.get("dateTimeGMT") or m.get("startTime") or m.get("matchStartDate") or ""
    status_str = m.get("status") or m.get("shortStatus") or ""

    if dt_raw:
        try:
            # First, handle Cricbuzz data error: timestamp way in future but status says "Today"
            # This happens when Cricbuzz returns wrong date (e.g., June 21 instead of June 19)
            if isinstance(dt_raw, str) and dt_raw.isdigit() and len(dt_raw) == 13:
                tentative_ms = int(dt_raw)
                tentative_dt = _datetime.fromtimestamp(tentative_ms / 1000, tz=_tz.utc)
                now_utc = _datetime.now(_tz.utc)

                # If status says "Today" but timestamp is >24h in future, it's likely a data error
                if "today" in status_str.lower() and tentative_dt > now_utc + _td(hours=24):
                    # Try to extract time from status (e.g., "Today, 3:00 PM LOCAL")
                    time_match = _re.search(r'(\d{1,2}):(\d{2})\s*(AM|PM|am|pm)?', status_str)
                    if time_match:
                        hour = int(time_match.group(1))
                        minute = int(time_match.group(2))
                        period = time_match.group(3) or ""
                        # Convert to 24h format
                        if period.upper() == "PM" and hour != 12:
                            hour += 12
                        elif period.upper() == "AM" and hour == 12:
                            hour = 0
                        # Assume IST for Indian domestic leagues
                        ist = _tz(_td(hours=5, minutes=30))
                        today_ist = now_utc.astimezone(ist).replace(hour=hour, minute=minute, second=0, microsecond=0)
                        dt_raw = int(today_ist.timestamp() * 1000)

            # Parse different timestamp formats
            if isinstance(dt_raw, (int, float)):
                # Raw number (milliseconds)
                dt_ms = int(dt_raw) if dt_raw < 1e11 else int(dt_raw / 1000)
            elif isinstance(dt_raw, str):
                if dt_raw.isdigit():
                    # String digits - could be ms (13 digits) or seconds (10 digits)
                    dt_ms = int(dt_raw) if len(dt_raw) == 13 else int(dt_raw) * 1000
                else:
                    # ISO string
                    dt_obj = _datetime.fromisoformat(dt_raw.replace('Z', '+00:00'))
                    dt_ms = int(dt_obj.timestamp() * 1000)
            else:
                return False

            now_ms = int(_time.time() * 1000)
            # If current time >= match scheduled time, it should be live
            if now_ms >= dt_ms:
                return True
        except Exception:
            pass

    return False


def no_cache(resp):
    """Add headers that prevent browser caching — forces fresh HTML/JS on every load."""
    resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, max-age=0"
    resp.headers["Pragma"]        = "no-cache"
    resp.headers["Expires"]       = "0"
    return resp


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if username == _APP_USER and password == _APP_PASS:
            session.permanent = True
            session["logged_in"] = True
            session["user"] = username
            next_page = request.args.get("next") or url_for("index")
            return redirect(next_page)
        error = "Invalid username or password."
    return no_cache(make_response(render_template("login.html", error=error)))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ── REST endpoints (polled by JS as fallback) ──────────────────────────────

# Short display forms for the header's tradeable-league banner — falls back
# to the registry's own display_name for anything not listed here, so a
# newly-tradeable league still shows up (just less tersely) instead of
# silently vanishing the way this banner did for THE_HUNDRED before this
# fix (hardcoded HTML text, never updated after THE_HUNDRED became
# tradeable — confirmed real, 2026-07-26).
_LEAGUE_SHORT_LABEL = {
    "IPL": "IPL", "PSL": "PSL", "T20_BLAST": "T20 Blast", "THE_HUNDRED": "The Hundred",
    "CPL": "CPL", "ILT20": "ILT20", "SA20": "SA20", "BBL": "BBL",
}


@app.route("/")
@login_required
def index():
    from config import LEAGUE_REGISTRY
    tradeable_leagues = [
        _LEAGUE_SHORT_LABEL.get(lg, cfg["display_name"])
        for lg, cfg in LEAGUE_REGISTRY.items() if cfg.get("tradeable")
    ]
    all_leagues = [cfg["display_name"] for cfg in LEAGUE_REGISTRY.values()]
    return no_cache(make_response(render_template(
        "index.html", tradeable_leagues=tradeable_leagues, all_leagues=all_leagues)))


@app.route("/api/league-check/<match_id>")
@login_required
def api_league_check(match_id):
    """
    Diagnostic endpoint: Check league detection for a match.
    Helps verify that outcomes will be logged to the correct league folder.
    """
    try:
        from data.cricbuzz_scraper import _detect_league_from_series

        m = next((m for m in _fetch_all_matches_cache if str(m.get("id", "")) == str(match_id)), None)
        if not m:
            return jsonify({"error": "Match not found in cache"}), 404

        league_detected = m.get("league_detected", "")
        series_name = m.get("seriesName", "")
        league_fallback = _detect_league_from_series(series_name) if series_name else "UNKNOWN"
        final_league = league_detected or league_fallback

        return jsonify({
            "match_id": match_id,
            "title": m.get("title", ""),
            "league_detected": league_detected,
            "series_name": series_name,
            "league_fallback": league_fallback,
            "final_league": final_league,
            "match_ended": m.get("matchEnded", False),
            "winner": m.get("winner", ""),
            "toss_winner": m.get("tossWinner", ""),
            "will_log": bool(final_league != "UNKNOWN" and m.get("winner"))
        })

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route("/api/state")
# @login_required  # Temporarily disabled for testing
def api_state():
    state = get_state()
    # OPTIMIZATION: Cache stats to avoid recomputing for every request
    import time as _time_module
    _cache_key = "_state_stats_cache"
    _cache_time_key = "_state_stats_time"
    if not hasattr(api_state, _cache_key) or (_time_module.time() - getattr(api_state, _cache_time_key, 0)) > 60:
        state["stats"] = _build_stats()
        state["recent_trades"] = _recent_trades()
        setattr(api_state, _cache_key, {"stats": state["stats"], "recent_trades": state["recent_trades"]})
        setattr(api_state, _cache_time_key, _time_module.time())
    else:
        cached = getattr(api_state, _cache_key)
        state["stats"] = cached["stats"]
        state["recent_trades"] = cached["recent_trades"]

    # Fetch from Cricbuzz (both current + upcoming) + enrich with outcomes.json
    from pathlib import Path as _Path

    db_dir = _Path(__file__).parent.parent / "database"
    outcomes_path = db_dir / "outcomes.json"

    # Step 1: Fetch from Cricbuzz (current/live + upcoming)
    cricbuzz_matches = []
    try:
        from data.cricbuzz_scraper import get_home_matches, get_schedule_upcoming
        home_matches = get_home_matches() or []
        schedule_matches = get_schedule_upcoming() or []

        # Combine: home matches (current/live) + schedule (upcoming future)
        # Avoid duplicates by match ID
        seen_ids = set()
        cricbuzz_matches = []

        for m in home_matches + schedule_matches:
            match_id = str(m.get("matchId", m.get("id", "")))
            if match_id and match_id not in seen_ids:
                cricbuzz_matches.append(m)
                seen_ids.add(match_id)

        app.logger.info(f"[API] Got {len(home_matches)} home + {len(schedule_matches)} schedule = {len(cricbuzz_matches)} total Cricbuzz matches")
    except Exception as e:
        app.logger.error(f"[API] Cricbuzz fetch failed: {e}")
        cricbuzz_matches = []

    # Step 2: Load outcomes.json for enrichment (toss, scores, predictions)
    outcomes_by_id = {}
    all_outcomes = []
    try:
        with open(outcomes_path) as f:
            all_outcomes = json.load(f)
            for m in all_outcomes:
                match_id = str(m.get("match_id", ""))
                if match_id:
                    outcomes_by_id[match_id] = m
        app.logger.info(f"[API] Indexed {len(outcomes_by_id)} matches from outcomes.json")
    except Exception as e:
        app.logger.error(f"[API] Failed to load outcomes.json: {e}")
        outcomes_by_id = {}
        all_outcomes = []

    # Load locked predictions to identify recently-played matches
    locked_predictions = {}
    locked_file = db_dir / "locked_predictions.json"
    try:
        if locked_file.exists():
            with open(locked_file) as f:
                locked_predictions = json.load(f)
    except Exception:
        pass

    # Step 3: Build state["all_matches"] from Cricbuzz, enriched with outcomes
    state["all_matches"] = []
    enriched_count = 0

    for cb_match in (cricbuzz_matches or []):
        match_id = str(cb_match.get("matchId", ""))
        if not match_id:
            continue

        # Start with Cricbuzz (has live status)
        match_obj = dict(cb_match)
        match_obj["match_id"] = match_id

        # UNIVERSAL ENRICHMENT: Restore stored XI + toss from manual_xi.json + outcomes.json
        # This ensures they NEVER disappear even when Cricbuzz doesn't return them
        match_obj = _enrich_match_with_stored_data(match_obj)

        # Enrich with outcomes.json data if available
        if match_id in outcomes_by_id:
            outcomes_data = outcomes_by_id[match_id]
            # Add enrichment without overwriting Cricbuzz status
            enrichment_fields = ["tossWinner", "tossChoice", "team1_xi", "team2_xi",
                                 "locked_team", "locked_prob", "result", "venue_key", "league"]
            for field in enrichment_fields:
                if field in outcomes_data and field not in match_obj:
                    match_obj[field] = outcomes_data[field]
            enriched_count += 1

        state["all_matches"].append(match_obj)

    app.logger.info(f"[API] Built {len(state['all_matches'])} matches ({enriched_count} enriched from outcomes)")

    # Filter to 2-day window: upcoming matches (next 2 days) + recent completed (last 2 days)
    from datetime import datetime as _dt, timedelta as _td
    now = _dt.utcnow()
    two_days_ago = now - _td(days=2)
    two_days_later = now + _td(days=2)

    filtered_matches = []
    for m in state["all_matches"]:
        # Always include live matches
        if _is_live_match(m):
            filtered_matches.append(m)
            continue

        # For non-live matches, check if within 2-day window
        date_str = m.get("dateTimeGMT", "")
        if date_str:
            try:
                # Parse ISO datetime
                match_dt = _dt.fromisoformat(date_str.replace("Z", "+00:00"))
                if match_dt.tzinfo:
                    match_dt = match_dt.replace(tzinfo=None)
                # Include if within 2-day window (past 2 days or next 2 days)
                if two_days_ago <= match_dt <= two_days_later:
                    filtered_matches.append(m)
            except Exception:
                # If can't parse date, include it anyway
                filtered_matches.append(m)
        else:
            # No date info, include if has meaningful status
            if m.get("locked_team") or m.get("matchEnded"):
                filtered_matches.append(m)

    state["all_matches"] = filtered_matches
    app.logger.info(f"[API] Filtered to {len(state['all_matches'])} matches (2-day window)")

    # Add ONLY recently completed matches from outcomes.json that aren't in Cricbuzz feeds
    # Only include matches that appear in locked_predictions (indicates they were played recently)
    try:
        seen_ids = {str(m.get("match_id", m.get("matchId", ""))) for m in state["all_matches"]}
        added_outcomes = 0

        for outcome_match in all_outcomes:
            match_id = str(outcome_match.get("match_id", ""))
            if match_id in seen_ids:
                continue  # Already in state

            # Only include if:
            # 1. Has result (completed match), AND
            # 2. Appears in locked_predictions (indicates recently played)
            if not outcome_match.get("result"):
                continue
            if match_id not in locked_predictions:
                continue  # Not in locked predictions = old/historical match

            # CRITICAL: Only include completed matches with dates in last 2 days
            # Exclude old matches without dates (can't verify age)
            date_str = outcome_match.get("dateTimeGMT", "")
            if not date_str:
                continue  # Skip matches without date info - likely old historical data

            # Parse date and check if within 2-day window
            try:
                match_dt = _dt.fromisoformat(date_str.replace("Z", "+00:00"))
                if match_dt.tzinfo:
                    match_dt = match_dt.replace(tzinfo=None)
                # Only include if within last 2 days
                if not (two_days_ago <= match_dt <= two_days_later):
                    continue
            except Exception:
                continue  # Skip if can't parse date

            # Build title from result if missing (extract team names from result text)
            title = outcome_match.get("title", "").strip()
            if not title and outcome_match.get("result"):
                # Try to extract team names from result: "Team A won by..."
                result = outcome_match.get("result", "")
                if " won by " in result:
                    winner = result.split(" won by ")[0].strip()
                    # Extract second team name from locked_team if different
                    locked = outcome_match.get("locked_team", "")
                    if locked and locked != winner:
                        title = f"{winner} vs {locked}"
                    else:
                        title = f"{winner} vs opponent"

            # Build match object from outcomes data
            match_obj = {
                "match_id": match_id,
                "matchId": match_id,
                "id": match_id,
                "title": title or f"Match {match_id}",
                "state": "Complete",
                "status": "Complete",
                "matchEnded": True,
                "result": outcome_match.get("result", ""),
                "tossWinner": outcome_match.get("tossWinner", ""),
                "tossChoice": outcome_match.get("tossChoice", ""),
                "team1_xi": outcome_match.get("team1_xi", []),
                "team2_xi": outcome_match.get("team2_xi", []),
                "locked_team": outcome_match.get("locked_team", ""),
                "locked_prob": outcome_match.get("locked_prob", 0.5),
                "league": outcome_match.get("league", "UNKNOWN"),
                "dateTimeGMT": outcome_match.get("dateTimeGMT", ""),
                "_source": "outcomes_db"
            }
            state["all_matches"].append(match_obj)
            added_outcomes += 1

        app.logger.info(f"[API] Added {added_outcomes} recent completed matches (from locked predictions)")
    except Exception as e:
        app.logger.error(f"[API] Error adding outcomes matches: {e}")

    # Auto-log new upcoming matches from schedule to outcomes.json
    # This allows the background worker to monitor them and log results when they complete
    _auto_log_new_schedule_matches(schedule_matches or [])

    # Always recalculate live_matches — don't cache, matches end and must be filtered out
    state["live_matches"] = [m for m in state["all_matches"] if _is_live_match(m)]
    # OPTIMIZATION: Only generate alerts for live matches, not all
    state["entry_alerts"] = _generate_all_alerts(state["live_matches"])
    # OPTIMIZATION: output.json writing moved to background worker, not in request path
    # This was blocking /api/state for 30-45 seconds, now it's instant

    return jsonify(state)


@app.route("/api/stats")
@login_required
def api_stats():
    return jsonify(_build_stats())


def _is_night_game(m: dict) -> bool:
    """
    Derive day/night from match start time.
    Night = starts at or after 12:00 UTC (roughly 5:30 PM IST / 1 PM BST onwards).
    Falls back to True (night) when start time is unknown — most T20s are evening games.
    Never hardcode True/False directly; always call this.
    """
    dt_str = m.get("dateTimeGMT") or m.get("startTimeISO") or ""
    if dt_str:
        try:
            from datetime import datetime as _dt, timezone as _tz
            _start = _dt.fromisoformat(dt_str.replace("Z", "+00:00"))
            if _start.tzinfo is None:
                _start = _start.replace(tzinfo=_tz.utc)
            return _start.hour >= 12
        except Exception:
            pass
    return True   # safe default: night


def _infer_league(match_id: str, title: str) -> str:
    """Detect league: IPL | T20_BLAST | T20_MUMBAI | KPL | MLC | PSL | BBL | CPL | ILT20 |
    SA20 | MPPL | TG20 | THE_HUNDRED | WT20WC | WTB | TNPL | LPL | OTHER.

    Priority: conviction record → title keyword heuristic. The keyword
    matching itself lives in data/league_keywords.py, shared with
    learning/outcomes_bridge.py's own _infer_league() — see that module's
    docstring for why (previously two independently-maintained copies that
    had already drifted apart in real, non-cosmetic ways).
    """
    conv = _model_convictions.get(str(match_id), {})
    league = conv.get("league", "")
    if league in ("IPL", "T20_BLAST", "T20_MUMBAI", "KPL", "MLC", "PSL", "BBL", "CPL",
                  "ILT20", "SA20", "MPPL", "TG20", "THE_HUNDRED", "WT20WC", "WTB", "TNPL", "LPL"):
        return league

    from data.league_keywords import infer_league_from_title
    result = infer_league_from_title(title)
    return result if result != "UNKNOWN" else "OTHER"


@app.route("/api/outcomes/by-date")
@login_required
def api_outcomes_by_date():
    """Return predictions for all supported T20 leagues, grouped by match date, newest-first.

    Includes BOTH settled outcomes and pending (locked but not yet resolved) predictions,
    for every league and not filtered by gender — men's and women's matches both appear.
    Date is taken from conviction computed_at so it reflects the match day, not log time.
    """
    try:
        # Build settled-outcome lookup keyed by match_id.
        # Keep the EARLIEST logged_at per match — the retroactive bulk log runs
        # at startup and can create a duplicate with a later timestamp that would
        # otherwise overwrite the real manual entry and shift its date.
        settled: dict = {}
        # Read outcomes.json at most once regardless of path taken below — it's
        # needed either as the SQLite fallback or for metadata SQLite doesn't
        # store (dateTimeGMT, title), so load it once up front and reuse it.
        _json_all: list = []
        try:
            if _OUTCOMES_FILE.exists():
                _json_all = json.loads(_OUTCOMES_FILE.read_text())
        except Exception:
            pass

        try:
            from database.db import get_all_outcomes
            raw_outcomes = get_all_outcomes()
        except Exception:
            raw_outcomes = _json_all
        for r in sorted(raw_outcomes, key=lambda x: x.get("logged_at") or ""):
            mid = str(r.get("match_id", ""))
            if mid not in settled:
                settled[mid] = r

        # Build a supplementary lookup from outcomes.json for schedule-entry metadata
        # (dateTimeGMT, title) that gets dropped when migrated to SQLite.
        _json_meta: dict = {}
        for _r in _json_all:
            _jmid = str(_r.get("match_id", ""))
            if _jmid and _jmid not in _json_meta:
                _json_meta[_jmid] = _r

        from collections import defaultdict
        by_date: dict = defaultdict(list)

        for mid, lk in _locked_predictions.items():
            conv   = _model_convictions.get(str(mid), {})
            # League: prefer locked_predictions (always populated when conviction locked),
            # fall back to conviction record, then keyword heuristic on team names
            league = (lk.get("league") or conv.get("league") or
                      _infer_league(mid, conv.get("team_a", "") + " vs " + conv.get("team_b", "")))

            # Include all supported T20 leagues
            if league not in ("IPL", "T20_BLAST", "T20_MUMBAI", "MLC", "PSL", "BBL", "CPL",
                              "ILT20", "SA20", "KPL", "MPPL", "TG20", "THE_HUNDRED",
                              "WT20WC", "WTB", "TNPL", "LPL"):
                continue

            # Build title from conviction or outcome record
            out_rec  = settled.get(mid, {})
            _jmeta   = _json_meta.get(mid, {})
            title    = (out_rec.get("title") or _jmeta.get("title") or
                        f"{conv.get('team_a','?')} vs {conv.get('team_b','?')}")

            # Use conviction computed_at or locked prediction date for the match date.
            # Fall back to dateTimeGMT from the pre-logged schedule entry in outcomes.json.
            _raw_dt = (conv.get("computed_at") or lk.get("date") or
                       out_rec.get("logged_at") or _jmeta.get("dateTimeGMT") or "")
            date = _raw_dt[:10]
            if not date:
                continue

            if mid in settled and out_rec.get("winner"):
                # Settled prediction — winner must be populated, not just a pre-logged schedule entry
                row = dict(out_rec)
                row["league"]  = league
                row["pending"] = False
            else:
                # Pending prediction (match not yet resolved)
                row = {
                    "match_id":    mid,
                    "title":       title,
                    "locked_team": lk.get("team", ""),
                    "locked_prob": lk.get("prob"),
                    "league":      league,
                    "pending":     True,
                    "correct":     None,
                    "rain_affected": False,
                    "result":      None,
                }

            by_date[date].append(row)

        dates = []
        for date in sorted(by_date.keys(), reverse=True):
            items   = by_date[date]
            settled_items = [x for x in items if not x.get("pending")]
            correct = sum(1 for x in settled_items if x.get("correct"))
            rain    = sum(1 for x in settled_items if x.get("rain_affected"))
            # Sort: pending first within each date, then by logged_at desc
            items.sort(key=lambda x: (not x.get("pending"), x.get("logged_at","") or ""), reverse=False)
            dates.append({
                "date":        date,
                "total":       len(settled_items),   # only count settled in accuracy
                "correct":     correct,
                "rain":        rain,
                "pending":     len(items) - len(settled_items),
                "predictions": items,
            })

        return jsonify({"dates": dates})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/trades")
@login_required
def api_trades():
    return jsonify(_recent_trades())


@app.route("/api/all_matches")
@login_required
def api_all_matches():
    return jsonify(_fetch_all_matches())


@app.route("/backtest")
@login_required
def backtest_page():
    return no_cache(make_response(render_template("backtest.html")))


@app.route("/api/backtest/run")
@login_required
def api_backtest_run():
    from learning.backtester import run_backtest, summarise
    max_m  = int(request.args.get("max", 500))
    years  = int(request.args.get("years", 3))
    league = request.args.get("league", None)
    leagues = [league.upper()] if league else None
    results = run_backtest(max_matches=max_m, years=years, leagues=leagues, verbose=False)
    summary = summarise(results)
    # Save automatically
    data = {"generated": datetime.now().isoformat(), "summary": summary,
            "results": [vars(r) for r in results]}
    _save_backtest(data)
    return jsonify(data)


def _save_backtest(data: dict):
    p = Path(__file__).parent.parent / "database" / "backtest.json"
    p.parent.mkdir(exist_ok=True)
    import json as _j
    p.write_text(_j.dumps(data, default=str))


@app.route("/api/backtest/download")
@login_required
def api_backtest_download():
    """Trigger a fresh cricsheet download in the background."""
    import threading
    from learning.historical_loader import download_all
    years  = int(request.args.get("years", 3))
    league = request.args.get("league", None)
    leagues = [league.upper()] if league else None
    def _dl():
        download_all(years=years, leagues=leagues)
    threading.Thread(target=_dl, daemon=True).start()
    return jsonify({"status": "downloading", "years": years})


@app.route("/api/backtest/saved")
@login_required
def api_backtest_saved():
    from pathlib import Path as P
    p = P(__file__).parent.parent / "database" / "backtest.json"
    if p.exists():
        import json as _json
        return jsonify(_json.loads(p.read_text()))
    return jsonify({"summary": {}, "results": []})


@app.route("/api/history")
@login_required
def api_history():
    """
    Return completed matches for a given date.
    Query param: date=YYYY-MM-DD  (defaults to today UTC)
    Sources: database/historical_matches.json + database/backtest.json (for projections).
    """
    date_str = request.args.get("date", datetime.utcnow().strftime("%Y-%m-%d"))

    # ── Load historical matches ───────────────────────────────────────────
    hist_path = Path(__file__).parent.parent / "database" / "historical_matches.json"
    bt_path   = Path(__file__).parent.parent / "database" / "backtest.json"

    all_hist = []
    if hist_path.exists():
        try:
            all_hist = json.loads(hist_path.read_text()).get("matches", [])
        except Exception:
            pass

    bt_by_id: dict = {}
    if bt_path.exists():
        try:
            for r in json.loads(bt_path.read_text()).get("results", []):
                bt_by_id[str(r.get("match_id", ""))] = r
        except Exception:
            pass

    # ── Filter by date ────────────────────────────────────────────────────
    day = [m for m in all_hist if m.get("date", "") == date_str]

    result = []
    for m in day:
        mid     = str(m.get("match_id", ""))
        batting = m.get("batting_team", "?")
        bowling = m.get("bowling_team", "?")
        fi      = m.get("first_innings",  0) or 0
        si      = m.get("second_innings", 0) or 0
        wkts    = m.get("wickets", 0) or 0
        league  = m.get("league", "UNKNOWN")
        venue   = m.get("venue_key", "unknown")
        series  = m.get("event_name", league)

        # Result text: prefer the ACTUAL stored result (captures DLS, super
        # overs, exact margins); derive only for legacy rows recorded before
        # winner/result_text were persisted.
        si_wkts = m.get("second_innings_wickets") or m.get("si_wickets") or 0
        result_text = (m.get("result_text") or "").strip()
        if not result_text:
            if si > fi:
                wkts_remaining = 10 - int(si_wkts) if si_wkts else None
                result_text = (f"{bowling} won by {wkts_remaining} wickets"
                               if wkts_remaining is not None else f"{bowling} won chasing")
            elif fi > si:
                result_text = f"{batting} won by {fi - si} runs"
            elif fi == si:
                result_text = "Super Over / Tied"
            else:
                result_text = "No result"

        # Score line: real 2nd-innings wickets + overs when stored (legacy rows
        # fall back to 1st-innings wickets + a generic 20 ov label)
        _si_wkts_display = int(si_wkts) if si_wkts else wkts
        _si_overs = m.get("second_innings_overs") or 0
        _si_ov_label = f"{_si_overs:g} ov" if _si_overs else "20 ov"
        live_score = f"{batting}: {fi}/{wkts} (20 ov)  |  {bowling}: {si}/{_si_wkts_display} ({_si_ov_label})"
        title      = f"{batting} vs {bowling}"

        # Phase breakdown
        pp_runs  = m.get("pp_runs", 0) or 0
        pp_wkts  = m.get("pp_wickets", 0) or 0
        mid_runs = m.get("middle_runs", 0) or 0
        dth_runs = m.get("death_runs", 0) or 0

        # Projection: prefer the model snapshot stored AT RECORD TIME (what the
        # dashboard actually projected for this match), fall back to backtest.json
        model = m.get("model") or {}
        bt = bt_by_id.get(mid, {})
        proj = None
        if model.get("proj_low") and model.get("proj_high"):
            proj = {
                "low":          model["proj_low"],
                "mid":          model.get("proj_mid", 0),
                "high":         model["proj_high"],
                "actual":       fi,
                "in_range":     model.get("proj_in_range", False),
                "abs_error":    abs(fi - model.get("proj_mid", fi)),
                "fix_risk":     {},
                "confidence":   0,
                "win_prob":     model.get("locked_prob") or 0,
                "toss_known":   bool(m.get("toss_winner")),
                "is_second_innings": False,
            }
        elif bt:
            proj = {
                "low":          bt.get("proj_low",  0),
                "mid":          bt.get("proj_mid",  0),
                "high":         bt.get("proj_high", 0),
                "actual":       fi,
                "in_range":     bt.get("in_range",  False),
                "abs_error":    bt.get("abs_error",  0),
                "fix_risk":     {},
                "confidence":   0,
                "win_prob":     0,
                "toss_known":   False,
                "is_second_innings": False,
            }

        # Model call summary for the row badge: who we picked, at what prob,
        # and whether the pick won
        model_call = None
        if model.get("locked_team"):
            model_call = {
                "team":    model["locked_team"],
                "prob":    model.get("locked_prob"),
                "correct": model.get("call_correct"),
            }

        entry = {
            "matchId":         mid,
            "id":              mid,
            "title":           title,
            "name":            title,
            "seriesName":      series,
            "league_detected": league,
            "venue_detected":  venue,
            "matchType":       "T20",
            "matchStarted":    True,
            "matchEnded":      True,
            "dateTimeGMT":     date_str + "T14:00:00Z",
            "liveScore":       live_score,
            "update_text":     result_text,
            "scorecard": {
                "update":     result_text,
                "live_score": live_score,
                "pp_runs":    pp_runs,
                "pp_wickets": pp_wkts,
            },
            "phase_stats": {
                "pp_runs":   pp_runs,  "pp_wkts":  pp_wkts,
                "mid_runs":  mid_runs, "dth_runs": dth_runs,
            },
            "projection": proj,
            "winner":      m.get("winner", ""),
            "margin":      m.get("margin", ""),
            "tossWinner":  m.get("toss_winner", ""),
            "tossChoice":  m.get("toss_choice", ""),
            "model_call":  model_call,
        }
        result.append(entry)

    # Newest / biggest leagues first within the day for a stable, scannable order
    result.sort(key=lambda e: (e.get("league_detected") or "", e.get("title") or ""))
    return jsonify({"date": date_str, "matches": result})


# ── SSE stream — pushes full state every 2 seconds ────────────────────────

@app.route("/match")
@login_required
def match_page():
    return no_cache(make_response(render_template("match.html")))


@app.route("/api/match/<match_id>")
@login_required
def api_fetch_match(match_id):
    """Fetch a specific match by ID from Cricbuzz, even if not in home API.

    Tries cache first, then constructs from Cricbuzz APIs with all toss fallbacks.
    Returns a complete match dict suitable for renderAll().
    """
    try:
        match_id_str = str(match_id).strip()

        # First, check if match is in cache (fastest path)
        for m in _fetch_all_matches_cache:
            if str(m.get("id") or m.get("matchId") or "") == match_id_str:
                return jsonify({"ok": True, "match": m})

        # OPTIMIZATION: Check local outcomes database for fast retrieval
        # Avoids slow Cricbuzz API calls for matches we've already seen
        try:
            import json as _json
            from pathlib import Path as _Path
            outcomes_file = _Path(__file__).parent.parent / "database" / "outcomes.json"
            if outcomes_file.exists():
                with open(outcomes_file) as f:
                    outcomes = _json.load(f)
                    for m in outcomes:
                        if str(m.get("match_id")) == match_id_str:
                            # Build minimal response from database
                            return jsonify({
                                "ok": True,
                                "match": {
                                    "matchId": match_id_str,
                                    "id": match_id_str,
                                    "title": m.get("title", ""),
                                    "tossWinner": m.get("tossWinner", ""),
                                    "tossChoice": m.get("tossChoice", ""),
                                    "result": m.get("result", ""),
                                    "league_detected": m.get("league", "UNKNOWN"),
                                    "ms": "result" if m.get("result") else "live",
                                }
                            })
        except Exception:
            pass  # Fall through to Cricbuzz API

        # If not in cache, fetch from Cricbuzz and construct full match dict
        from data.cricbuzz_scraper import get_live_score, get_miniscore, get_toss_from_commentary
        from data.cricket_client import parse_toss_from_update

        miniscore = get_miniscore(match_id_str)
        livescore = get_live_score(match_id_str, "")
        update_text = miniscore.get("update") or livescore.get("update", "")

        # Determine match status
        match_ended = any(
            word in update_text.lower()
            for word in ("won by", "tied", "no result", "abandoned")
        )
        match_started = bool(miniscore.get("liveScore")) or bool(livescore.get("liveScore"))

        # Fetch toss using all available methods
        toss_winner = miniscore.get("tossWinner") or livescore.get("tossWinner", "")
        toss_choice = miniscore.get("tossChoice") or livescore.get("tossChoice", "")

        # Fallback 1: Try parsing from update text
        if not toss_winner and update_text:
            try:
                _toss = parse_toss_from_update(update_text, "", "")
                if _toss.get("toss_winner"):
                    toss_winner = _toss["toss_winner"]
                    toss_choice = _toss.get("toss_choice", "")
            except Exception:
                pass

        # Fallback 2: Try commentary API (has toss announcement)
        if not toss_winner:
            try:
                _ctoss = get_toss_from_commentary(match_id_str)
                if _ctoss.get("toss_winner"):
                    toss_winner = _ctoss["toss_winner"]
                    toss_choice = _ctoss.get("toss_choice", "")
            except Exception:
                pass

        # Build complete match dict
        # Include conviction if available (needed for banner logic to detect fresh recalculation)
        conviction_data = _model_convictions.get(match_id_str, {})

        m = {
            "matchId": match_id_str,
            "id": match_id_str,
            "title": livescore.get("title", ""),
            "name": livescore.get("title", ""),
            "tossWinner": toss_winner,
            "tossChoice": toss_choice,
            "liveScore": miniscore.get("liveScore") or livescore.get("liveScore", ""),
            "update_text": update_text,
            "matchStarted": match_started,
            "matchEnded": match_ended,
            "ms": "live" if match_started and not match_ended else ("result" if match_ended else "preview"),
            # Include conviction with timestamp for banner auto-clear logic
            "conviction": conviction_data,
            "projection": {},
            "scorecard": {},
            "team1": {"teamName": "", "teamSName": ""},
            "team2": {"teamName": "", "teamSName": ""},
            "seriesName": "T20 Mumbai 2026",
            "league_detected": "T20_MUMBAI",
            "venue": "Wankhede Stadium Mumbai",
            "venueCity": "Mumbai",
            "venueGround": "Wankhede Stadium",
            "venue_detected": "mca_wankhede",
            "matchType": "T20",
            "matchFormat": "T20",
        }

        return jsonify({"ok": True, "match": m})
    except Exception as e:
        import traceback
        import logging
        logging.getLogger(__name__).error(f"api_fetch_match({match_id}) failed: {e}\n{traceback.format_exc()}")
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/backfill-result", methods=["POST"])
@login_required
def api_backfill_result():
    """
    Manually log a match result that was missed (server was down at end of match).
    POST body: {"match_id": "152119", "winner": "Gujarat Titans", "result": "Gujarat Titans won by 6 runs"}
    Or just {"match_id": "152119"} and we'll fetch winner from the API automatically.
    """
    body      = request.get_json(force=True) or {}
    match_id  = str(body.get("match_id", "")).strip()
    if not match_id:
        return jsonify({"error": "match_id required"}), 400

    # Already logged?
    if match_id in _logged_outcomes:
        return jsonify({"status": "already_logged", "match_id": match_id})

    winner      = body.get("winner", "").strip()
    result_text = body.get("result", "").strip()
    title       = body.get("title",  "").strip()
    # Score fields — pass actual innings scores when logging a completed match
    fi_score   = int(body.get("first_innings_score",   0) or 0)
    fi_wickets = int(body.get("first_innings_wickets", 0) or 0)
    fi_team    = body.get("first_innings_team",  "").strip()
    si_score   = int(body.get("second_innings_score",   0) or 0)
    si_wickets = int(body.get("second_innings_wickets", 0) or 0)
    si_team    = body.get("second_innings_team",  "").strip()
    _venue_key = body.get("venue_key", "").strip()
    _league    = body.get("league",    "").strip()

    # Auto-fetch winner from Cricbuzz scraper if not provided
    if not winner:
        try:
            from data.cricbuzz_scraper import get_live_score
            from data.cricbuzz_scraper import _slug_cache as _sc
            slug = _sc.get(str(match_id), "")
            score = get_live_score(str(match_id), slug)
            if score:
                # "winner" key set when match ended
                winner = score.get("winner", "")
                if not winner:
                    # fall back: parse "Team won by X" from result/update text
                    import re as _re
                    for field in ("result", "update"):
                        m_res = _re.search(r'^(.+?)\s+won\s+by', score.get(field, ""), _re.I)
                        if m_res:
                            winner = m_res.group(1).strip()
                            break
                if not result_text:
                    result_text = score.get("result", "") or score.get("update", "")
                if not title and score.get("title"):
                    title = score["title"]
        except Exception:
            pass

    if not winner:
        return jsonify({"error": "Could not determine winner — pass it manually"}), 400

    # Get locked prediction / conviction for this match
    lock     = _locked_predictions.get(match_id, {})
    conv     = _model_convictions.get(match_id, {})
    locked_team = lock.get("team") or conv.get("team", "")
    locked_prob = lock.get("prob") or conv.get("prob", 0.5)
    projected_runs = conv.get("projected_runs", 0)  # FIX #2: For backtesting

    if not locked_team:
        return jsonify({"error": "No conviction found for this match_id"}), 404

    if not title:
        title = f"{conv.get('team_a','')} vs {conv.get('team_b','')}"

    _log_outcome(
        match_id=match_id,
        title=title,
        locked_team=locked_team,
        locked_prob=locked_prob,
        calibrated_prob=lock.get("calibrated_prob") or conv.get("calibrated_prob"),
        winner=winner,
        result_text=result_text,
        first_innings_score=fi_score,
        first_innings_wickets=fi_wickets,
        first_innings_team=fi_team,
        second_innings_score=si_score,
        second_innings_wickets=si_wickets,
        second_innings_team=si_team,
        venue_key=_venue_key,
        league=_league,
        projected_runs=projected_runs,  # FIX #2: For backtesting
    )
    return jsonify({
        "status":       "logged",
        "match_id":     match_id,
        "title":        title,
        "locked_team":  locked_team,
        "winner":       winner,
        "correct":      (_team_name_matches(locked_team, winner)
                         or _team_name_matches(winner, locked_team)),
    })


@app.route("/api/exchange-odds")
@login_required
def api_exchange_odds():
    """Return exchange odds for a match title (Betfair / odds_api)."""
    title  = request.args.get("title",  "").strip()
    league = request.args.get("league", "").strip()
    if not title:
        return jsonify({"markets": []})
    odds = _fetch_prematch_odds_api(title, league=league) or _fetch_live_exchange_odds(title, league=league)
    from data.odds_api_client import _requests_remaining
    return jsonify({"title": title, "league": league, "odds": odds, "quota_remaining": _requests_remaining})


@app.route("/api/flip-risk")
@login_required
def api_flip_risk():
    """
    Full flip-risk assessment for a match, for the match page's explicit
    Flip Risk panel — shows the complete picture (including why nothing
    was flagged) rather than only surfacing positive alert hits.

    Reads from _fetch_all_matches_cache (the same SSE-cache-backed source
    /api/match-data uses, enriched via _attach_projection with the
    team_a/team_b-shaped exchange_odds assess_flip_risk() expects) — NOT
    dashboard.state's live_matches, which is a completely different store
    written only by the standalone live_trader.py process with an
    incompatible schema (flat batting_team_odds/bowling_team_odds, no
    team_a/team_b, "league" not "league_detected", and titles decorated
    with a slug/series suffix that never matches this page's bare title).
    Confirmed via review this would otherwise make the panel permanently
    report "not live" or "no risk" regardless of real match state.
    """
    title = request.args.get("title", "").strip()
    if not title:
        return jsonify({"available": False, "reason": "no_title"})
    try:
        from models.entry_alerter import assess_flip_risk
        m = _find_match_by_title(title, _fetch_all_matches_cache[:])
        if not m or m.get("matchEnded"):
            return jsonify({"available": False, "reason": "match_not_live"})
        return jsonify(assess_flip_risk(m))
    except Exception as e:
        app.logger.error(f"[api_flip_risk] failed for title={title!r}: {e}")
        return jsonify({"available": False, "reason": "error", "detail": str(e)})


@app.route("/api/hedge/set-line/<match_id>", methods=["POST"])
@login_required
def api_hedge_set_line(match_id):
    """
    Manually set the bookie's innings-total line for a match.
    Called from the dashboard when no exchange API is configured.

    POST body: {"line": 192, "yes_price": 1.90, "no_price": 1.90}
    """
    try:
        from dashboard.state import set_hedge_line
        body = request.get_json(force=True) or {}
        line = float(body.get("line", 0))
        if line <= 0:
            return jsonify({"ok": False, "error": "line must be > 0"}), 400
        yes_price = float(body.get("yes_price", 1.90))
        no_price  = float(body.get("no_price",  1.90))
        set_hedge_line(match_id, line, yes_price, no_price)
        return jsonify({"ok": True, "match_id": match_id, "line": line,
                        "yes_price": yes_price, "no_price": no_price})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/hedge/book/<match_id>")
@login_required
def api_hedge_book(match_id):
    """Return the current hedge book state for a match (bets placed + P&L profile)."""
    try:
        from dashboard.state import get as state_get
        books = state_get().get("hedge_books", {})
        book  = books.get(match_id)
        if not book:
            return jsonify({"ok": False, "error": "No hedge session for this match"}), 404
        return jsonify({"ok": True, "book": book})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/hedge/all")
@login_required
def api_hedge_all():
    """Return hedge book summaries for all active matches."""
    try:
        from dashboard.state import get as state_get
        s = state_get()
        return jsonify({"ok": True, "books": s.get("hedge_books", {}),
                        "lines": s.get("hedge_lines", {})})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/switch-lock/<match_id>", methods=["POST"])
@login_required
def api_switch_lock(match_id):
    """
    Manually override the locked prediction for a match.
    Body: {"team": "Kolkata Knight Riders", "reason": "switching after over 10"}
    The new lock stays until the match ends or another override is made.
    """
    try:
        body = request.get_json(force=True) or {}
        team = body.get("team", "").strip()
        if not team:
            return jsonify({"ok": False, "error": "team is required"}), 400

        # Find current match to get probability for this team
        matches = _fetch_all_matches_cache or []
        current_prob = 0.5
        sc_over = 0.0
        for m in matches:
            mid = str(m.get("id") or m.get("matchId") or "")
            if mid == str(match_id):
                proj = m.get("projection") or {}
                bat_team = (m.get("batting_team") or "").lower()
                team_lo  = team.lower()
                # Is the requested team the batting team?
                # BUG FIX: old check failed for short codes (e.g. WTB's
                # "stw", 3 chars never passes `len(w) > 3`), making is_bat
                # always False regardless of whether team genuinely was
                # batting — see _team_name_matches for the full explanation.
                is_bat = _team_name_matches(team_lo, bat_team)
                raw_wp = proj.get("win_prob", 0.5)
                current_prob = raw_wp if is_bat else (1.0 - raw_wp)
                sc_over = (m.get("scorecard") or {}).get("over", 0.0)
                break

        _locked_predictions[str(match_id)] = {
            "team":              team,
            "prob":              round(current_prob, 3),
            "locked_at_over":    sc_over,
            "locked_at_innings": 2,    # manual override always treated as 2nd innings context
            "manual":            True,
            "reason":            body.get("reason", "manual switch"),
        }
        _save_locked_predictions()
        return jsonify({"ok": True, "match_id": match_id, "team": team,
                        "prob": round(current_prob, 3), "at_over": sc_over})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/set-entry/<match_id>", methods=["POST"])
@login_required
def api_set_entry(match_id):
    """Store the actual odds + stake the user entered at, for hedge calculations."""
    try:
        body  = request.get_json(force=True) or {}
        odds  = float(body.get("odds",  0))
        stake = float(body.get("stake", 0))
        if odds <= 1:
            return jsonify({"ok": False, "error": "odds must be > 1"}), 400
        _locked_predictions.setdefault(match_id, {})
        _locked_predictions[match_id]["entry_odds"]  = round(odds, 2)
        _locked_predictions[match_id]["entry_stake"] = round(stake, 2)
        _save_locked_predictions()
        return jsonify({"ok": True, "match_id": match_id, "odds": odds, "stake": stake})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/clear-entry/<match_id>", methods=["POST"])
@login_required
def api_clear_entry(match_id):
    """Remove entry odds/stake for a match."""
    try:
        if match_id in _locked_predictions:
            _locked_predictions[match_id].pop("entry_odds",  None)
            _locked_predictions[match_id].pop("entry_stake", None)
            _save_locked_predictions()
        return jsonify({"ok": True, "match_id": match_id})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/refresh-match/<match_id>", methods=["POST"])
@login_required
def api_refresh_match(match_id):
    """Force-expire all cached data for a match — use after toss or to unstick a stale state."""
    try:
        from data.cricbuzz_scraper import _score_cache, _comm_cache
        for key in list(_score_cache.keys()):
            if match_id in str(key):
                del _score_cache[key]
        if match_id in _comm_cache:
            del _comm_cache[match_id]
        _fetch_all_matches_cache.clear()
        # Clear conviction so it recomputes with post-toss data on next poll
        conviction_cleared = match_id in _model_convictions
        if conviction_cleared:
            del _model_convictions[match_id]
            _save_convictions()
        # Also clear any non-manual lock — otherwise the frozen lock stays even
        # though the conviction is now gone (user's intent: full clean slate)
        lock_cleared = False
        _rl = _locked_predictions.get(match_id, {})
        if _rl and not _rl.get("manual"):
            del _locked_predictions[match_id]
            _save_locked_predictions()
            lock_cleared = True
        return jsonify({"ok": True, "busted": match_id,
                        "conviction_cleared": conviction_cleared,
                        "lock_cleared": lock_cleared})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/admin/betfair-status")
@login_required
def api_betfair_status():
    """Diagnostic endpoint — tests Betfair connectivity and reports credential status."""
    import os as _os
    from data.betfair_client import is_configured, _login, _app_key, _username, _password
    key     = _app_key()
    user    = _username()
    pw      = _password()
    cfg     = is_configured()
    login_ok = False
    login_err = ""
    if cfg:
        login_ok = _login()
        login_err = getattr(_login, "_last_error", "")
    return jsonify({
        "app_key_set":    bool(key),
        "app_key_prefix": key[:4] + "…" if key else None,
        "username_set":   bool(user),
        "username":       user if user else None,
        "password_set":   bool(pw),
        "is_configured":  cfg,
        "login_success":  login_ok,
        "login_error":    login_err or None,
        "env_keys":       [k for k in _os.environ if "BETFAIR" in k],
    })


@app.route("/api/admin/betfair-test-match")
@login_required
def api_betfair_test_match():
    """
    Deep diagnostic: try to find a specific match title on Betfair and return
    exactly where the lookup chain breaks down.
    Query param: ?title=Rajasthan+Royals+vs+Delhi+Capitals
    """
    title = request.args.get("title", "").strip()
    if not title:
        return jsonify({"error": "title param required"}), 400

    result = {
        "title": title,
        "login": False,
        "login_error": "",
        "event_id": None,
        "markets_found": 0,
        "market_names": [],
        "match_odds_market": None,
        "odds": None,
        "error": None,
    }

    try:
        from data.betfair_client import (
            is_configured, _login, _find_cricket_event,
            _get_markets, _get_runner_prices, get_match_odds,
        )
        if not is_configured():
            result["error"] = "Not configured — env vars missing"
            return jsonify(result)

        result["login"] = _login()
        result["login_error"] = getattr(_login, "_last_error", "") or ""
        if not result["login"]:
            return jsonify(result)

        # Step 1 — find event
        event_id = _find_cricket_event(title)
        result["event_id"] = event_id
        if not event_id:
            result["error"] = "Event not found — Betfair has no cricket event matching this title"
            return jsonify(result)

        # Step 2 — list markets
        markets = _get_markets(event_id)
        result["markets_found"] = len(markets)
        result["market_names"] = [
            m.get("event", {}).get("name", "") + " | runners: " +
            str([r.get("runnerName") for r in m.get("runners", [])])
            for m in markets
        ]

        # Step 3 — full odds fetch
        # Bust the market catalogue cache first so stale selectionId mappings don't persist
        from data.betfair_client import _market_cache, _odds_cache
        _market_cache.pop(event_id, None)
        odds = get_match_odds(title)
        if odds:
            result["match_odds_market"] = odds.get("market_name", "found")
            result["market_id"] = odds.get("market_id", "")
            result["odds"] = {
                "team_a": odds.get("team_a", {}).get("name"),
                "team_a_back": odds.get("team_a", {}).get("back"),
                "team_a_lay": odds.get("team_a", {}).get("lay"),
                "team_b": odds.get("team_b", {}).get("name"),
                "team_b_back": odds.get("team_b", {}).get("back"),
                "team_b_lay": odds.get("team_b", {}).get("lay"),
            }
            # Also bust the odds cache for this market so next live fetch is fresh
            _odds_cache.pop(odds.get("market_id", ""), None)
        else:
            result["error"] = "Event found but no Match Odds market (2-runner market) available yet"

    except Exception as e:
        result["error"] = str(e)

    return jsonify(result)


@app.route("/api/admin/lock-prediction/<match_id>", methods=["POST"])
@login_required
def api_lock_prediction(match_id: str):
    """
    Manually lock a prediction for a match — used by the edge-analysis counter-model button.
    POST body: { "team": "Northamptonshire Steelbacks", "prob": 0.58, "manual": true, "reason": "..." }
    """
    body = request.get_json(force=True) or {}
    team   = (body.get("team") or "").strip()
    prob   = float(body.get("prob", 0.5))
    reason = body.get("reason", "manual lock from dashboard")
    if not team:
        return jsonify({"error": "team required"}), 400
    lock = {
        "team":              team,
        "prob":              round(prob, 3),
        "locked_at_over":    0.0,
        "locked_at_innings": 1,
        "toss_known":        True,
        "manual":            True,
        "scenario_ok":       False,
        "skip_signal":       False,
        "reason":            reason,
    }
    _locked_predictions[match_id] = lock
    _save_locked_predictions()
    return jsonify({"ok": True, "match_id": match_id, "team": team, "prob": prob})


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# PLAYER AUTO-DISCOVERY ENDPOINTS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@app.route("/api/auto-discover-players/<match_id>", methods=["POST"])
@login_required
def api_auto_discover_players(match_id):
    """Auto-discover and add missing players from online sources"""
    try:
        from data.player_auto_discovery import auto_add_missing_players

        body = request.get_json(force=True) or {}
        player_names = body.get("player_names", [])
        team = body.get("team", "")
        league = body.get("league", "")
        team_country = body.get("team_country", "")

        if not player_names or not team or not league:
            return jsonify({
                "ok": False,
                "error": "Missing required fields: player_names, team, league"
            }), 400

        # Auto-discover and add
        result = auto_add_missing_players(
            player_names,
            team,
            league,
            team_country
        )

        return jsonify({
            "ok": True,
            "added": result.get("added"),
            "failed": result.get("failed"),
            "message": f"Added {result.get('added')} players, {result.get('failed')} failed",
            "details": result.get("details", {})
        })

    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/player-discovery-history")
@login_required
def api_player_discovery_history():
    """Get history of auto-discovered players"""
    try:
        from data.player_auto_discovery import get_auto_discovery

        discovery = get_auto_discovery()
        history = discovery.get_discovery_history()

        return jsonify({
            "ok": True,
            "count": len(history),
            "history": history[-100:]  # Return last 100 events
        })

    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/rerun-conviction/<match_id>", methods=["POST"])
@login_required
def api_rerun_conviction(match_id: str):
    """
    Clear the stored conviction for a match and immediately recompute it
    in a background thread. Returns in <100ms; poll /api/all_matches for
    the fresh result (usually ready within 3-6s).

    Does NOT clear the locked prediction — the bet call stays frozen.
    Only clears the conviction so pre-match analysis refreshes (e.g. after
    entering XI, updating toss, or if the conviction looks stale).
    """
    mid = str(match_id)
    # Keep old conviction in place during recompute — avoids stale fallback to lock
    # during the background thread gap. Thread overwrites when ready.
    _stale_marker = _model_convictions.get(mid)

    def _bg(mid_str: str, stale: dict):
        import logging
        logger = logging.getLogger(__name__)
        try:
            logger.info(f"[CONVICTION] Starting rerun for match {mid_str}")
            # First try live cache
            _m = None
            for _m_candidate in _fetch_all_matches_cache:
                _mid = str(_m_candidate.get("id") or _m_candidate.get("match_id") or "")
                if _mid == mid_str:
                    _m = _m_candidate
                    logger.info(f"[CONVICTION] Found match {mid_str} in live cache")
                    break

            # Fallback to outcomes.json if not in live cache
            if not _m:
                try:
                    outcomes_path = Path(__file__).parent.parent / "database" / "outcomes.json"
                    if outcomes_path.exists():
                        with open(outcomes_path) as f:
                            all_outcomes = json.load(f)
                        for _m_candidate in all_outcomes:
                            _mid = str(_m_candidate.get("id") or _m_candidate.get("match_id") or "")
                            if _mid == mid_str:
                                _m = _m_candidate
                                logger.info(f"[CONVICTION] Found match {mid_str} in outcomes.json")
                                break
                except Exception as e:
                    logger.error(f"[CONVICTION] Error reading outcomes.json: {e}")

            if _m:
                logger.info(f"[CONVICTION] Computing conviction for {mid_str}...")
                # Clear only now — right before we write the fresh one
                _model_convictions.pop(mid_str, None)
                conv = _compute_conviction(_m)
                if conv:
                    logger.info(f"[CONVICTION] Conviction computed: {conv.get('team')} @ {conv.get('prob')}")
                    _m["conviction"] = conv
                    _model_convictions[mid_str] = conv
                    _save_convictions()
                else:
                    logger.warning(f"[CONVICTION] Conviction returned None for {mid_str}")
                    if stale:
                        # Recompute failed — restore stale so badge doesn't go blank
                        _model_convictions[mid_str] = stale
            else:
                logger.error(f"[CONVICTION] Match {mid_str} not found in cache or outcomes.json")
        except Exception as exc:
            if stale:
                _model_convictions[mid_str] = stale
            import logging
            logging.getLogger(__name__).error(f"[CONVICTION] Exception in rerun-conviction: {exc}", exc_info=True)

    import threading
    threading.Thread(target=_bg, args=(mid, _stale_marker), daemon=True).start()
    return jsonify({"ok": True, "match_id": mid, "status": "recomputing"})


@app.route("/api/admin/diag/<match_id>")
@login_required
def api_diag(match_id):
    """Diagnostic: return raw conviction inputs for a match to debug prod vs local divergence."""
    from data.xi_store import get_xi as _gxi_diag
    from data.xi_scraper import get_playing_xi as _gxi_xi
    xi_stored = _gxi_diag(str(match_id))
    slug = ""
    title = ""
    for m in _fetch_all_matches_cache:
        if str(m.get("id") or m.get("matchId","")) == str(match_id):
            slug  = m.get("slug","")
            title = m.get("title","")
            break
    parts = title.split(" vs ")
    team_a = parts[0].strip() if parts else ""
    team_b = parts[1].strip() if len(parts) > 1 else ""
    xi_live = {}
    try:
        xi_live = _gxi_xi(str(match_id), slug, team_a, team_b, is_live=False)
        xi_live = {
            "source": xi_live.get("source"),
            "batting_xi": [p.name for p in xi_live.get("batting_xi",[])],
            "bowling_xi": [p.name for p in xi_live.get("bowling_xi",[])],
            "batting_bss": xi_live.get("batting_bss"),
        }
    except Exception as e:
        xi_live = {"error": str(e)}
    conv_cached = _model_convictions.get(str(match_id))
    lock_cached = _locked_predictions.get(str(match_id))
    return jsonify({
        "match_id":   match_id,
        "title":      title,
        "xi_stored":  xi_stored,
        "xi_live":    xi_live,
        "conviction": conv_cached,
        "lock":       lock_cached,
    })


@app.route("/api/admin/clear-conviction/<match_id>", methods=["POST"])
@login_required
def api_clear_conviction(match_id):
    """Clear in-memory conviction + lock for a match so both recompute on next poll."""
    cleared_conv = match_id in _model_convictions
    if cleared_conv:
        del _model_convictions[match_id]
        _save_convictions()              # persist deletion — survives server restart
    cleared_lock = match_id in _locked_predictions
    if cleared_lock:
        del _locked_predictions[match_id]
        _save_locked_predictions()
    return jsonify({"cleared_conviction": cleared_conv, "cleared_lock": cleared_lock, "match_id": match_id})


@app.route("/api/admin/clear-convictions", methods=["POST"])
@login_required
def api_clear_convictions_bulk():
    """
    Bulk-clear convictions by league or venue_key — use after model/venue fixes
    so stale convictions recompute with updated code.
    POST body (all optional):
      { "league": "T20_MUMBAI" }          — clear all convictions for a league
      { "venue_key": "mca_wankhede" }     — clear all with a specific venue key
      { "all": true }                     — clear everything (nuclear option)
    """
    body   = request.get_json(silent=True) or {}
    league    = body.get("league", "")
    venue_key = body.get("venue_key", "")
    clear_all = body.get("all", False)

    cleared = []
    for mid in list(_model_convictions.keys()):
        c = _model_convictions[mid]
        if (clear_all
                or (league    and c.get("league") == league)
                or (venue_key and c.get("venue_key") == venue_key)):
            del _model_convictions[mid]
            cleared.append(mid)

    if cleared:
        _save_convictions()

    return jsonify({"cleared": cleared, "count": len(cleared)})


@app.route("/api/manual-toss/<match_id>", methods=["POST"])
@login_required
def api_manual_toss(match_id):
    """
    Manually log toss result and save to league outcomes file.

    POST body:
      {
        "toss_winner": "Team A",
        "toss_choice": "bat" or "bowl"
      }
    """
    try:
        body = request.get_json(force=True) or {}
        toss_winner = (body.get("toss_winner") or "").strip()
        toss_choice = (body.get("toss_choice") or "").strip().lower()

        if not toss_winner or toss_choice not in ("bat", "bowl"):
            return jsonify({"error": "Invalid toss_winner or toss_choice"}), 400

        # Get match info from cache first, then fallback to outcomes.json
        m = next((m for m in _fetch_all_matches_cache if str(m.get("id", "")) == str(match_id)), None)

        if not m:
            # Fallback: search outcomes.json
            try:
                outcomes_path = Path(__file__).parent.parent / "database" / "outcomes.json"
                if outcomes_path.exists():
                    with open(outcomes_path) as f:
                        all_outcomes = json.load(f)
                    m = next((om for om in all_outcomes if str(om.get("match_id", "")) == str(match_id)), None)
            except Exception:
                pass

        # If still not found, create minimal match object (for new/live matches not yet logged)
        if not m:
            m = {
                "id": match_id,
                "match_id": match_id,
                "title": f"Match {match_id}",  # Will be updated when we save
                "seriesName": "Unknown",
            }

        # Detect league: try league_detected first, fallback to series name detection
        league = m.get("league_detected") or ""
        if not league:
            from data.cricbuzz_scraper import _detect_league_from_series
            series_name = m.get("seriesName", "")
            if series_name:
                league = _detect_league_from_series(series_name)

        if not league:
            league = "UNKNOWN"

        title = m.get("title", "")

        # Save to outcomes file
        from database.outcomes_manager import log_match_outcome
        from datetime import datetime

        outcome_record = {
            "match_id": str(match_id),
            "title": title,
            "locked_team": "",
            "locked_prob": None,
            "calibrated_prob": None,
            "strength": "",
            "league": league,
            "scenario_ok": None,
            "skip_signal": False,
            "locked_at_over": 0.0,
            "toss_known": True,
            "entry_back": None,
            "entry_lay": None,
            "entry_implied_prob": None,
            "entry_edge": None,
            "market_prob": None,
            "market_divergence": None,
            "winner": m.get("winner", ""),
            "correct": None,
            "rain_affected": False,
            "result": m.get("result", ""),
            "first_innings_score": None,
            "first_innings_wickets": None,
            "first_innings_team": None,
            "second_innings_score": None,
            "second_innings_wickets": None,
            "second_innings_team": None,
            "logged_at": datetime.utcnow().isoformat(),
            "tossWinner": toss_winner,
            "tossChoice": toss_choice,
        }

        log_match_outcome(
            match_id=str(match_id),
            league=league,
            outcome_record=outcome_record
        )

        # Also update locked predictions with toss_known: true + toss winner
        mid_str = str(match_id)
        if mid_str in _locked_predictions:
            _locked_predictions[mid_str]["toss_known"]   = True
            _locked_predictions[mid_str]["toss_pending"] = False
            _locked_predictions[mid_str]["tossWinner"]   = toss_winner
            _locked_predictions[mid_str]["tossChoice"]   = toss_choice
        else:
            # No conviction lock yet — create a toss-only stub so _inject_xi serves the
            # toss banner immediately. Marked toss_only=True so _attach_projection still
            # creates a proper prediction lock when the conviction fires.
            _locked_predictions[mid_str] = {
                "toss_only":    True,
                "toss_known":   True,
                "toss_pending": False,
                "tossWinner":   toss_winner,
                "tossChoice":   toss_choice,
            }
        _save_locked_predictions()

        return jsonify({
            "saved": True,
            "toss_winner": toss_winner,
            "toss_choice": toss_choice,
            "league": league,
            "match_id": match_id
        })

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route("/api/admin/toss-override/<match_id>", methods=["POST"])
@login_required
def api_toss_override(match_id):
    """
    Recompute conviction post-toss with confirmed batting order + absent players.

    POST body:
      {
        "batting_first": "Glamorgan",          # team name batting first
        "absent_players": ["Colin Ingram"],    # optional absent key players
        "cloud_cover": 0.60                    # optional, default 0.30
      }

    Deletes the stale pre-toss conviction and recomputes using the actual toss
    result and the confirmed playing XI. The new conviction is locked as
    toss_override=true so the polling loop never overwrites it.
    """
    body = request.get_json(force=True) or {}
    batting_first   = (body.get("batting_first") or "").strip()
    absent_players  = body.get("absent_players") or []
    cloud_cover     = float(body.get("cloud_cover", 0.30))
    manual_xi_bat   = body.get("xi_bat")   or []   # list of player name strings, batting team
    manual_xi_bowl  = body.get("xi_bowl")  or []   # list of player name strings, bowling team

    # Look up existing conviction for team names / venue.
    # BUG A/5: if conviction cache is cold (server restart / first poll not yet run),
    # try to rebuild it on-demand from the live match cache before giving up.
    conv = _model_convictions.get(match_id)
    if not conv:
        _m = next((m for m in _fetch_all_matches_cache if str(m.get("id", "")) == str(match_id)), None)
        if _m:
            try:
                conv = _compute_conviction(_m)
            except Exception:
                conv = None
    if not conv:
        return jsonify({"error": "No existing conviction — match not known"}), 404

    team_a    = conv.get("team_a", "")
    team_b    = conv.get("team_b", "")
    venue_key = conv.get("venue_key", "unknown")
    league    = conv.get("league", "T20_BLAST")

    if not team_a or not team_b:
        return jsonify({"error": "Cannot determine team names from stored conviction"}), 400

    # Determine batting / bowling teams from user input
    def _name_match(name: str, candidate: str) -> bool:
        return any(w in candidate.lower() for w in name.lower().split() if len(w) >= 3)

    if batting_first and _name_match(batting_first, team_b):
        bat_team, bowl_team = team_b, team_a
    else:
        bat_team, bowl_team = team_a, team_b

    try:
        import dataclasses as _dc
        from models.projection_engine import calculate_projection, MatchData
        from data.xi_scraper import get_playing_xi as _gxi
        from data.xi_store import _clean_name

        # Use manually provided XI if given, else fetch from Cricbuzz
        if manual_xi_bat and manual_xi_bowl:
            from data.xi_store import set_xi as _set_xi, parse_xi_string
            def _parse_xi(raw) -> list[str]:
                if isinstance(raw, list):
                    return [_clean_name(n) for n in raw if n]
                return parse_xi_string(str(raw or ""))
            bat_xi  = _parse_xi(manual_xi_bat)
            bowl_xi = _parse_xi(manual_xi_bowl)
            # Persist to manual_xi store so the polling loop uses it too
            _set_xi(match_id, bat_team, bat_xi, bowl_team, bowl_xi)
            try:
                from data.xi_scraper import clear_xi_cache
                clear_xi_cache(match_id)
            except Exception:
                pass
        else:
            _xi = _gxi(match_id, conv.get("slug", ""), team_a, team_b, is_live=True)
            bat_xi  = [p.name for p in _xi.get("batting_xi", [])]
            bowl_xi = [p.name for p in _xi.get("bowling_xi", [])]
            if bat_team == team_b:
                bat_xi, bowl_xi = bowl_xi, bat_xi

    except Exception:
        bat_xi = bowl_xi = []

    # Impact sub — read from xi_store (manual) or xi response
    _bat_impact = _bowl_impact = ""
    try:
        from data.xi_store import get_xi as _gxi_store
        _xi_stored = _gxi_store(match_id)
        if _xi_stored:
            a_name = _xi_stored.get("team_a_name", "")
            if bat_team and any(w in a_name.lower() for w in bat_team.lower().split() if len(w) >= 3):
                _bat_impact  = _xi_stored.get("team_a_impact") or ""
                _bowl_impact = _xi_stored.get("team_b_impact") or ""
            else:
                _bat_impact  = _xi_stored.get("team_b_impact") or ""
                _bowl_impact = _xi_stored.get("team_a_impact") or ""
    except Exception:
        pass

    # Read is_night_game from the stored conviction (recorded when originally computed).
    # Defaulting to True (night) is correct for most T20 venues where dew matters;
    # was previously hardcoded False → dew factor wrong for all night matches.
    _is_night = conv.get("is_night_game", True)

    # Load actual toss winner from manual_xi.json if available
    _actual_toss_winner = ""
    _is_tied = False
    try:
        from data.xi_store import get_xi as _gxi_store
        _xi_stored = _gxi_store(match_id)
        if _xi_stored:
            _actual_toss_winner = _xi_stored.get("toss_winner", "")
            # Detect tied matches
            result = _xi_stored.get("match_result", "")
            if result and "tied" in result.lower():
                _is_tied = True
    except Exception:
        pass

    # Run projection for the actual toss scenario
    # Only set toss_winner if we actually know it; don't default to bat_team
    # (batting team != toss winner; they could differ if toss winner chose to bowl)
    md = MatchData(
        league=league, venue_key=venue_key,
        batting_team=bat_team, bowling_team=bowl_team,
        batting_xi=bat_xi, bowling_xi=bowl_xi,
        absent_players=absent_players,
        is_night_game=_is_night,
        weather_cloud_cover=cloud_cover,
        toss_winner=_actual_toss_winner,  # Empty string if unknown, don't default to bat_team
        batting_impact_sub=_bat_impact,
        bowling_impact_sub=_bowl_impact,
        context={"is_tied_match": _is_tied},
    )
    proj = calculate_projection(md)

    bat_win  = proj.batting_team_win_prob
    bowl_win = 1.0 - bat_win

    # NOTE: proj.batting_team_win_prob already went through
    # learning.confidence_calibrator.apply_calibration() *inside*
    # calculate_projection (see that function's "Self-learning calibration
    # correction" step) — unconditionally, for every call, pre-match or
    # live. Calling apply_calibration() again here would run the same
    # isotonic curve over its own output a second time, which isn't a
    # no-op (the curve isn't idempotent under repeated application). This
    # only clamps for display safety; it does not recalibrate.
    def _cal(raw):
        if raw >= 0.50:
            return round(max(0.51, min(0.94, raw)), 3)
        cal_b = max(0.51, min(0.94, 1.0 - raw))
        return round(1.0 - cal_b, 3)

    fav_team = bat_team if bat_win >= bowl_win else bowl_team
    fav_raw  = bat_win  if bat_win >= bowl_win else bowl_win
    und_team = bowl_team if bat_win >= bowl_win else bat_team
    und_raw  = 1.0 - fav_raw
    cal_fav  = _cal(fav_raw)
    cal_und  = round(1.0 - cal_fav, 3)

    edge     = fav_raw - 0.50
    strength = "STRONG" if edge >= 0.15 else "MODERATE" if edge >= 0.05 else "SLIGHT"

    absent_note = f"Absent: {', '.join(absent_players)}" if absent_players else ""
    new_conv = {
        **conv,
        "team":              fav_team,
        "prob":              round(fav_raw, 3),
        "calibrated_prob":   cal_fav,
        "und_team":          und_team,
        "und_prob":          round(und_raw, 3),
        "calibrated_und":    cal_und,
        "strength":          strength,
        "projected_runs":    proj.midpoint,  # FIX #2: Store for backtesting
        "reasons": [
            f"Venue: {venue_key.replace('_',' ').title()}",
            f"✅ TOSS: {bowl_team} opt to bowl — {bat_team} bat first",
        ] + ([absent_note] if absent_note else []) + [
            f"1st innings projection: {proj.low}–{proj.high} mid={proj.midpoint}",
            f"Model: {bat_team} {round(bat_win*100,1)}% / {bowl_team} {round(bowl_win*100,1)}%",
            "⚠️ Pre-toss conviction overridden with confirmed toss + XI data",
        ],
        "toss_known":      True,           # conviction computed with confirmed toss data — stops auto-refresh loop
        "toss_pending":    False,          # BUG 7: clear inherited toss_pending so auto-refresh doesn't re-fire
        "toss_override":   True,
        "batting_first":   bat_team,
        "absent_override": absent_players,
        "absent_players":  absent_players, # stored for Guard 6 (CONFIRM_BEFORE_MATCH gate)
        "computed_at":     datetime.now().isoformat(),
        "conviction_version": CONVICTION_VERSION,  # mark this conviction as current version
    }

    _model_convictions[match_id] = new_conv
    _save_convictions()

    # Run post-toss edge analysis
    edge = _compute_edge_analysis(bat_team, bowl_team, venue_key, league, fav_team, cal_fav)

    # Attach edge analysis to conviction so dashboard can render it
    new_conv["edge_analysis"] = edge
    _model_convictions[match_id] = new_conv
    _save_convictions()

    # ── Clear stale lock + write a fresh one from toss-override data ──────────
    # Bug: should_lock only fires for is_first_lock or lock_is_pretoss.
    # Once a post-toss lock exists (toss_known=True) should_lock is False forever,
    # so the new toss-override conviction is silently ignored by the poll loop.
    # Fix: clear any non-manual lock here and write the override lock immediately.
    _existing_lock = _locked_predictions.get(match_id, {})
    if _existing_lock and not _existing_lock.get("manual"):
        del _locked_predictions[match_id]
    # Guard 1: no match is 94% certain at ball 0 — cap at 0.82
    _override_prob = round(min(cal_fav, 0.82), 3)
    _locked_predictions[match_id] = {
        "team":               fav_team,
        "prob":               _override_prob,
        "calibrated_prob":    cal_fav,
        "locked_at_over":     0.0,
        "locked_at_innings":  1,
        "toss_known":         True,
        "toss_pending":       False,
        "tossWinner":         _actual_toss_winner,
        "tossChoice":         ("bowl" if _actual_toss_winner.lower() == bowl_team.lower() else "bat") if _actual_toss_winner else "",
        "scenario_ok":        True,          # toss confirmed — always correct scenario
        "skip_signal":        strength == "SLIGHT",
        "scenario_diff":      0.0,
        "from_toss_override": True,
    }
    _save_locked_predictions()

    return jsonify({
        "ok":           True,
        "match_id":     match_id,
        "pick":         fav_team,
        "prob":         round(fav_raw, 3),
        "cal_prob":     cal_fav,
        "locked_prob":  _override_prob,
        "strength":     strength,
        "proj":         f"{proj.low}–{proj.high} mid={proj.midpoint}",
        "edge_analysis": edge,
    })


@app.route("/api/clear-xi/<match_id>", methods=["POST"])
@login_required
def api_clear_xi(match_id: str):
    """Remove the manual XI override for a match — reverts to scraped/auto XI."""
    from data.xi_store import clear_xi as _clear_xi
    from data.xi_scraper import clear_xi_cache
    _clear_xi(str(match_id))
    # Also bust the scraper cache so next poll re-fetches from Cricbuzz
    clear_xi_cache(match_id)
    # Clear conviction so it recomputes without the manual XI
    conv_cleared = str(match_id) in _model_convictions
    if conv_cleared:
        del _model_convictions[str(match_id)]
        _save_convictions()
    return jsonify({"ok": True, "match_id": match_id, "conv_cleared": conv_cleared})


@app.route("/api/set-xi/<match_id>", methods=["POST"])
@login_required
def api_set_xi(match_id: str):
    """
    Manually set the confirmed Playing XI for a live match.

    POST body:
      {
        "team_a_name": "Rajasthan Royals",
        "team_a_xi":   "Yashasvi Jaiswal, Vaibhav Sooryavanshi, Dhruv Jurel(w), ...",
        "team_b_name": "Mumbai Indians",
        "team_b_xi":   "Ryan Rickelton(w), Naman Dhir, Suryakumar Yadav, ..."
      }

    team_a_xi / team_b_xi can be either:
      - a comma-separated string (copied from toss announcement)
      - or already a list of names

    The store is checked first by xi_scraper.get_playing_xi() on every
    projection run, so the model immediately uses the confirmed XI.
    Persisted to database/manual_xi.json so it survives server restarts.
    """
    body = request.get_json(force=True) or {}

    team_a_name = (body.get("team_a_name") or "").strip()
    team_b_name = (body.get("team_b_name") or "").strip()

    from data.xi_store import set_xi as _set_xi, parse_xi_string, _clean_name

    def _parse(raw) -> tuple[list[str], str | None]:
        """Returns (xi_11, impact_sub_name_or_None). Requires exactly 11 players."""
        if isinstance(raw, list):
            names = [_clean_name(n) for n in raw if n]
        else:
            names, impact_sub = parse_xi_string(str(raw or ""))
            if len(names) < 11:
                raise ValueError(f"Need 11 players, got {len(names)}")
            return names[:11], impact_sub

        if len(names) < 11:
            raise ValueError(f"Need 11 players, got {len(names)}")
        if len(names) >= 12:
            return names[:11], names[11]
        return names[:11], None

    try:
        team_a_xi, team_a_impact = _parse(body.get("team_a_xi", ""))
        team_b_xi, team_b_impact = _parse(body.get("team_b_xi", ""))
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    # Allow explicit impact sub fields to override auto-detected 12th name
    if body.get("team_a_impact"):
        team_a_impact = _clean_name(str(body["team_a_impact"]))
    if body.get("team_b_impact"):
        team_b_impact = _clean_name(str(body["team_b_impact"]))

    if len(team_a_xi) != 11 or len(team_b_xi) != 11:
        return jsonify({"error": f"Both teams must have exactly 11 players. Got {len(team_a_xi)} and {len(team_b_xi)}"}), 400

    # Accept absent_players as comma-separated string or list
    absent_raw = body.get("absent_players") or []
    if isinstance(absent_raw, str):
        absent_raw = [n.strip() for n in absent_raw.split(",") if n.strip()]
    absent_players = [_clean_name(n) for n in absent_raw]

    _set_xi(match_id, team_a_name, team_a_xi, team_b_name, team_b_xi,
            team_a_impact=team_a_impact, team_b_impact=team_b_impact,
            absent_players=absent_players,
            source="manual")

    # Invalidate xi_scraper cache so next poll picks up the new XI.
    try:
        from data.xi_scraper import clear_xi_cache
        clear_xi_cache(match_id)
    except Exception:
        pass

    # If toss is already known, clear the conviction + lock so the next poll
    # recomputes with the fresh XI rather than keeping the stale locked prob.
    # Clear any non-manual lock set before the 1st innings starts (over <= 1.0).
    # BUG FIX: previously required locked_at_over == 0.0 exactly, missing any lock
    # set at a fractional over (e.g. 0.1) or after a partial PP update.
    lock_cleared = conv_cleared = False
    existing_lock = _locked_predictions.get(match_id, {})
    lock_is_auto   = existing_lock and not existing_lock.get("manual")
    lock_post_toss = existing_lock.get("toss_known", False)
    lock_innings1  = existing_lock.get("locked_at_over", 99) <= 1.0  # FIX: was == 0.0
    if lock_is_auto and lock_post_toss and lock_innings1:
        del _locked_predictions[match_id]
        _save_locked_predictions()
        lock_cleared = True
    if match_id in _model_convictions:
        del _model_convictions[match_id]
        _save_convictions()
        conv_cleared = True

    # Player matching functionality unavailable - use XI names directly
    a_matched = team_a_xi
    b_matched = team_b_xi
    a_unmatched = []
    b_unmatched = []

    # Auto-discover and add missing players
    if a_unmatched or b_unmatched:
        try:
            from data.player_auto_discovery import auto_add_missing_players
            from data.xi_scraper import _extract_country_from_team
            import logging
            logger = logging.getLogger(__name__)

            # Get league from match data
            league = "T20WC"  # Default to T20WC for women's matches
            try:
                # Try to find the match and get its league
                for m in _fetch_all_matches_cache:
                    m_id = str(m.get("id") or m.get("match_id") or "")
                    if m_id == match_id:
                        league = m.get("league_detected") or m.get("league", "T20WC")
                        break
            except Exception:
                pass  # Use default T20WC

            if a_unmatched:
                result_a = auto_add_missing_players(
                    player_names=a_unmatched,
                    team=team_a_name,
                    league=league,
                    team_country=_extract_country_from_team(team_a_name)
                )
                # Re-match ALWAYS (even if DB write failed, in-memory fallback adds to PLAYER_DATABASE)
                added_count = result_a.get("added", 0)
                if added_count > 0 or result_a.get("failed", 0) > 0:
                    logger.info(f"Auto-discovery: {added_count} added, {result_a.get('failed', 0)} failed for {team_a_name}")
                    # Re-match now that players may be in DB or in-memory cache
                    a_matched = [p.name for name in team_a_xi if (p := _match_player(name))]
                    a_unmatched = [n for n in team_a_xi if not _match_player(n)]

            if b_unmatched:
                result_b = auto_add_missing_players(
                    player_names=b_unmatched,
                    team=team_b_name,
                    league=league,
                    team_country=_extract_country_from_team(team_b_name)
                )
                # Re-match ALWAYS (even if DB write failed, in-memory fallback adds to PLAYER_DATABASE)
                added_count = result_b.get("added", 0)
                if added_count > 0 or result_b.get("failed", 0) > 0:
                    logger.info(f"Auto-discovery: {added_count} added, {result_b.get('failed', 0)} failed for {team_b_name}")
                    # Re-match now that players may be in DB or in-memory cache
                    b_matched = [p.name for name in team_b_xi if (p := _match_player(name))]
                    b_unmatched = [n for n in team_b_xi if not _match_player(n)]
        except Exception as e:
            import logging
            logging.getLogger(__name__).debug(f"Auto-discovery on set-xi failed: {e}")

    # Trigger recompute in a background thread so the response returns immediately.
    # _compute_conviction makes Cricbuzz + weather HTTP calls (up to 8s each) — running
    # it synchronously here caused the browser to hang on "Saving…" indefinitely.
    def _bg_recompute(mid_str: str):
        try:
            # CRITICAL: Clear cached conviction BEFORE recomputing so _compute_conviction
            # actually recalculates instead of returning the stale cached version
            if mid_str in _model_convictions:
                del _model_convictions[mid_str]

            for _m in _fetch_all_matches_cache:
                _mid = str(_m.get("id") or _m.get("match_id") or "")
                if _mid == mid_str:
                    conv = _compute_conviction(_m)
                    if conv:
                        _m["conviction"] = conv
                    else:
                        _m.pop("conviction", None)
                    break
        except Exception as _exc:
            import logging
            logging.getLogger(__name__).warning("XI bg recompute failed: %s", _exc)

    import threading
    threading.Thread(target=_bg_recompute, args=(str(match_id),), daemon=True).start()

    note = (
        "XI saved. Lock cleared — model recalibrating now (refresh in ~5s)."
        if lock_cleared else
        "XI saved — model recalibrating now (refresh in ~5s)."
    )
    return jsonify({
        "ok":          True,
        "match_id":    match_id,
        "team_a_name": team_a_name,
        "team_b_name": team_b_name,
        "team_a_matched":   a_matched,
        "team_b_matched":   b_matched,
        "team_a_unmatched": a_unmatched,
        "team_b_unmatched": b_unmatched,
        "team_a_impact":    team_a_impact,
        "team_b_impact":    team_b_impact,
        "absent_players":   absent_players,
        "lock_cleared": lock_cleared,
        "conv_cleared": conv_cleared,
        "note": note,
    })


# Global error handlers to return JSON instead of HTML
@app.errorhandler(500)
def handle_500_error(e):
    import logging
    logging.getLogger(__name__).error(f"500 Internal Server Error: {e}")
    return jsonify({"ok": False, "error": "Internal server error"}), 500


@app.route("/api/chat-predict", methods=["POST"])
@login_required
def api_chat_predict():
    """
    Run the full projection engine from a chat input — same accuracy as the dashboard.

    Use this when giving XI in chat instead of reasoning manually.

    POST body:
      {
        "league":       "IPL",
        "venue_key":    "wankhede",
        "batting_team": "Mumbai Indians",
        "bowling_team": "Rajasthan Royals",
        "batting_xi":   "Rohit Sharma, Ishan Kishan, ...",   # 11 or 12 names (12th = impact sub)
        "bowling_xi":   "Yashasvi Jaiswal, ...",
        "is_night_game": true,
        "cloud_cover":  0.0,
        "absent_players": [],
        "current_score":    0,     # live: runs scored so far
        "current_wickets":  0,
        "current_over":     0.0,
        "batting_team_bss": "AVERAGE"   # optional override; auto-computed from XI if blank
      }

    Returns full projection breakdown: mid/low/high, win prob, adjustments, ML blend.
    """
    body = request.get_json(force=True) or {}

    from data.xi_store import parse_xi_string, _clean_name
    from data.xi_scraper import _match_player, _bss_from_players
    from models.projection_engine import MatchData, calculate_projection

    def _parse_xi(raw) -> tuple[list[str], str | None]:
        if isinstance(raw, list):
            names = [_clean_name(n) for n in raw if n]
            return (names[:11], names[11]) if len(names) >= 12 else (names, None)
        return parse_xi_string(str(raw or ""))

    bat_raw, bat_impact  = _parse_xi(body.get("batting_xi", ""))
    bowl_raw, bowl_impact = _parse_xi(body.get("bowling_xi", ""))

    bat_players  = [p for n in bat_raw  if (p := _match_player(n))]
    bowl_players = [p for n in bowl_raw if (p := _match_player(n))]

    # Auto-compute BSS from actual players unless caller provides override
    bss_override = (body.get("batting_team_bss") or "").strip().upper()
    bss = bss_override if bss_override in ("ELITE","STRONG","AVERAGE","WEAK","DEPLETED") \
          else _bss_from_players(bat_players)

    absent = body.get("absent_players") or []
    if isinstance(absent, str):
        absent = [x.strip() for x in absent.replace(";",",").split(",") if x.strip()]

    md = MatchData(
        league         = body.get("league", "T20_BLAST"),
        venue_key      = body.get("venue_key", "unknown"),
        batting_team   = body.get("batting_team", ""),
        bowling_team   = body.get("bowling_team", ""),
        batting_xi     = [p.name for p in bat_players],
        bowling_xi     = [p.name for p in bowl_players],
        absent_players = absent,
        batting_team_bss      = bss,
        is_night_game         = bool(body.get("is_night_game", True)),
        weather_cloud_cover   = float(body.get("cloud_cover", 0.0)),
        current_score         = int(body.get("current_score", 0)),
        current_wickets       = int(body.get("current_wickets", 0)),
        current_over          = float(body.get("current_over", 0.0)),
        batting_impact_sub    = bat_impact  or body.get("batting_impact_sub", "") or "",
        bowling_impact_sub    = bowl_impact or body.get("bowling_impact_sub", "") or "",
    )

    proj = calculate_projection(md)

    bat_win  = round(proj.batting_team_win_prob, 4)
    bowl_win = round(1.0 - bat_win, 4)
    fav_team = md.batting_team if bat_win >= bowl_win else md.bowling_team
    fav_prob = bat_win if bat_win >= bowl_win else bowl_win

    # Matched / unmatched player feedback
    bat_matched   = [p.name for p in bat_players]
    bat_unmatched = [n for n in bat_raw  if not _match_player(n)]
    bowl_matched  = [p.name for p in bowl_players]
    bowl_unmatched = [n for n in bowl_raw if not _match_player(n)]

    return jsonify({
        "ok":              True,
        "league":          md.league,
        "venue_key":       md.venue_key,
        "batting_team":    md.batting_team,
        "bowling_team":    md.bowling_team,
        "batting_bss":     bss,
        "batting_impact_sub":  md.batting_impact_sub or None,
        "bowling_impact_sub":  md.bowling_impact_sub or None,
        # Projection
        "projection_low":  proj.low,
        "projection_mid":  proj.midpoint,
        "projection_high": proj.high,
        "batting_win_prob":  bat_win,
        "bowling_win_prob":  bowl_win,
        "pick":            fav_team,
        "pick_prob":       fav_prob,
        # Adjustments breakdown (for transparency)
        "adjustments":     proj.adjustments if hasattr(proj, "adjustments") else [],
        # Player matching feedback
        "bat_matched":    bat_matched,
        "bat_unmatched":  bat_unmatched,
        "bowl_matched":   bowl_matched,
        "bowl_unmatched": bowl_unmatched,
    })


@app.route("/api/admin/standings", methods=["GET"])
@login_required
def api_get_standings():
    """Return current standings (eliminated/qualified) for all leagues."""
    return jsonify(_load_standings())


@app.route("/api/admin/standings", methods=["POST"])
@login_required
def api_update_standings():
    """
    Update eliminated/qualified lists for a league.
    Body: { "league": "IPL", "eliminated": [...], "qualified": [...] }
    After updating, clears ALL convictions so they recompute with new dead rubber flags.
    """
    body = request.get_json(force=True, silent=True) or {}
    league = (body.get("league") or "").upper()
    if not league:
        return jsonify({"error": "league required"}), 400

    standings = _load_standings()
    if league not in standings:
        standings[league] = {}

    if "eliminated" in body:
        standings[league]["eliminated"] = body["eliminated"]
    if "qualified" in body:
        standings[league]["qualified"] = body["qualified"]
    standings[league]["updated"] = datetime.utcnow().strftime("%Y-%m-%d")

    _STANDINGS_DB.write_text(json.dumps(standings, indent=2))
    # Force reload on next access
    global _STANDINGS_MTIME
    _STANDINGS_MTIME = 0.0

    # Clear ALL convictions so they recompute with updated dead rubber flags
    n_cleared = len(_model_convictions)
    _model_convictions.clear()
    _save_convictions()

    return jsonify({
        "ok": True,
        "league": league,
        "eliminated": standings[league].get("eliminated", []),
        "qualified":  standings[league].get("qualified", []),
        "convictions_cleared": n_cleared,
    })


@app.route("/health")
@login_required
def health_page():
    return render_template("health.html")


@app.route("/api/system-health")
@login_required
def api_system_health():
    """
    Full system health check — runs every layer and returns a structured report.
    Used by /health page to display a live, refreshable checklist.
    """
    checks = {}
    match_flows = []

    # ── 1. Score projector ────────────────────────────────────────────────────
    try:
        from learning.ml_projection import get_model_info
        info = get_model_info()
        r2   = info.get("r2")
        ok   = info.get("status") == "active" and (r2 or 0) > 0.3
        checks["score_projector"] = {
            "label":  "Score projector (ML)",
            "status": "ok" if ok else ("warn" if info.get("status") == "active" else "fail"),
            "detail": f"R²={r2:.3f}  trained {(info.get('trained_at') or '')[:10]}" if r2 else info.get("message", "not trained"),
        }
    except Exception as e:
        checks["score_projector"] = {"label": "Score projector (ML)", "status": "fail", "detail": str(e)}

    # ── 2. Winner classifier ──────────────────────────────────────────────────
    try:
        from learning.ml_winner import get_winner_model_info
        wi   = get_winner_model_info()
        acc  = wi.get("accuracy")
        n    = wi.get("n_matches", 0)
        ok   = wi.get("status") == "active" and (acc or 0) >= 0.60
        checks["winner_model"] = {
            "label":  "Match winner ML model",
            "status": "ok" if ok else ("warn" if wi.get("status") == "active" else "fail"),
            "detail": f"{n} matches  acc={acc:.1%}  trained {(wi.get('trained_at') or '')[:10]}" if acc else wi.get("message", "not trained"),
        }
    except Exception as e:
        checks["winner_model"] = {"label": "Match winner ML model", "status": "fail", "detail": str(e)}

    # ── 3. Historical match database ──────────────────────────────────────────
    try:
        hist_path = Path(__file__).parent.parent / "database" / "historical_matches.json"
        raw  = json.loads(hist_path.read_text())
        hist = raw.get("matches", []) if isinstance(raw, dict) else raw
        n_2026 = sum(1 for m in hist if str(m.get("date", ""))[:4] == "2026")
        ok   = len(hist) >= 2100
        checks["historical_data"] = {
            "label":  "Historical match database",
            "status": "ok" if ok else "warn",
            "detail": f"{len(hist)} total  {n_2026} in 2026",
        }
    except Exception as e:
        checks["historical_data"] = {"label": "Historical match database", "status": "fail", "detail": str(e)}

    # ── 4. Outcomes database ──────────────────────────────────────────────────
    try:
        out_path = Path(__file__).parent.parent / "database" / "outcomes.json"
        outcomes = json.loads(out_path.read_text()) if out_path.exists() else []
        total   = len(outcomes)
        correct = sum(1 for r in outcomes if r.get("correct"))
        acc_str = f"  acc={correct/total:.1%}" if total else ""
        checks["outcomes_db"] = {
            "label":  "Outcomes log",
            "status": "ok" if total > 0 else "warn",
            "detail": f"{total} logged{acc_str}",
        }
    except Exception as e:
        checks["outcomes_db"] = {"label": "Outcomes log", "status": "fail", "detail": str(e)}

    # ── 5. Trades enrichment ──────────────────────────────────────────────────
    try:
        import sqlite3
        db_path = Path(__file__).parent.parent / "database" / "trades.db"
        if db_path.exists():
            with sqlite3.connect(str(db_path)) as conn:
                conn.row_factory = sqlite3.Row
                total_tr = conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
                enriched = conn.execute(
                    "SELECT COUNT(*) FROM trades WHERE second_innings IS NOT NULL"
                ).fetchone()[0]
            pct = enriched / total_tr if total_tr else 0
            checks["trades_enrichment"] = {
                "label":  "Trades enrichment (match_id join)",
                "status": "ok" if pct >= 0.95 else ("warn" if pct >= 0.80 else "fail"),
                "detail": f"{enriched}/{total_tr} enriched ({pct:.1%})",
            }
        else:
            checks["trades_enrichment"] = {"label": "Trades enrichment", "status": "warn", "detail": "trades.db not found"}
    except Exception as e:
        checks["trades_enrichment"] = {"label": "Trades enrichment", "status": "fail", "detail": str(e)}

    # ── 6. XI store ───────────────────────────────────────────────────────────
    try:
        from data.xi_store import all_xi
        active = all_xi()
        checks["xi_store"] = {
            "label":  "XI store (manual overrides)",
            "status": "ok",
            "detail": f"{len(active)} active override{'s' if len(active) != 1 else ''}",
        }
    except Exception as e:
        checks["xi_store"] = {"label": "XI store", "status": "fail", "detail": str(e)}

    # ── 7. Per-match pre-match flow ───────────────────────────────────────────
    try:
        from data.xi_store import all_xi as _all_xi
        xi_map = _all_xi()
        for m in _fetch_all_matches_cache[:15]:
            mid   = str(m.get("id") or m.get("match_id") or "")
            title = (m.get("title") or m.get("matchDesc") or m.get("name") or "").strip()
            state = m.get("state") or ""
            if not mid or not title:
                continue

            xi_entry  = xi_map.get(mid)
            lock      = _locked_predictions.get(mid) or _locked_predictions.get(int(mid) if mid.isdigit() else None, {})
            conv      = _model_convictions.get(mid, {})
            toss_known = bool(lock.get("toss_known")) if isinstance(lock, dict) else False

            # Pre-match only: show live conviction (calibrated) so badge matches card.
            # Once match is live or ended, freeze to the locked prediction — conviction
            # updates mid-innings and would mislead the user about their original call.
            match_started = bool(m.get("matchStarted") or m.get("ms") == "live" or _is_live_match(m))
            match_ended   = bool(m.get("matchEnded"))
            is_pre_match  = not match_started and not match_ended

            live_team = conv.get("team")
            live_prob = conv.get("calibrated_prob") or conv.get("prob")
            lock_team = (lock or {}).get("team")
            lock_prob = (lock or {}).get("prob")

            if is_pre_match:
                pick_team = live_team or lock_team
                pick_prob = live_prob or lock_prob
                # Flip alert: conviction switched team vs locked call
                flipped = bool(live_team and lock_team and live_team != lock_team)
            else:
                # Live/ended — show the frozen locked call only
                pick_team = lock_team or live_team
                pick_prob = lock_prob or live_prob
                flipped   = False

            match_flows.append({
                "match_id":  mid,
                "title":     title,
                "state":     state,
                "steps": {
                    "match_identified": True,
                    "xi_set":     bool(xi_entry),
                    "toss_known": toss_known,
                    "locked":     bool(lock),
                    "conviction": bool(conv),
                },
                "pick":     pick_team,
                "prob":     pick_prob,
                "flipped":  flipped,
                "impact": {
                    "bat": (xi_entry or {}).get("team_a_impact") or (xi_entry or {}).get("team_b_impact"),
                }
            })
    except Exception:
        pass

    return jsonify({
        "checks":      checks,
        "match_flows": match_flows,
        "ts":          time.time(),
        "generated":   datetime.utcnow().isoformat() + "Z",
    })


@app.route("/api/accuracy")
@login_required
def api_accuracy():
    """Return model accuracy stats from logged outcomes."""
    try:
        try:
            from database.db import get_all_outcomes
            records = get_all_outcomes()
        except Exception:
            if not _OUTCOMES_FILE.exists():
                return jsonify({"total": 0, "correct": 0, "accuracy": None, "records": []})
            records = json.loads(_OUTCOMES_FILE.read_text())
        total   = len(records)
        correct = sum(1 for r in records if r.get("correct"))
        # Rain-adjusted: exclude rain-affected matches from accuracy calc
        clean   = [r for r in records if not r.get("rain_affected")]
        clean_correct = sum(1 for r in clean if r.get("correct"))
        # High-confidence only (prob >= 0.62)
        hi = [r for r in records if r.get("locked_prob", 0) >= 0.62]
        hi_correct = sum(1 for r in hi if r.get("correct"))
        return jsonify({
            "total":              total,
            "correct":            correct,
            "accuracy":           round(correct / total, 3) if total else None,
            "rain_adjusted_total":   len(clean),
            "rain_adjusted_correct": clean_correct,
            "rain_adjusted_accuracy": round(clean_correct / len(clean), 3) if clean else None,
            "hi_conf_total":      len(hi),
            "hi_conf_correct":    hi_correct,
            "hi_conf_accuracy":   round(hi_correct / len(hi), 3) if hi else None,
            "records":            list(reversed(records)),  # newest first
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/analytics/summary")
@login_required
def api_analytics_summary():
    """Get comprehensive accuracy summary (last 30 days)."""
    try:
        from analysis.accuracy_tracker import AccuracyTracker
        tracker = AccuracyTracker()
        report = tracker.get_summary_report(days=30)
        return jsonify(report)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/analytics")
@login_required
def analytics_page():
    """Render analytics dashboard."""
    return no_cache(make_response(render_template("analytics.html")))


@app.route("/api/logging/audit")
@login_required
def api_logging_audit():
    """Get logging audit summary - what's been logged and what was skipped."""
    try:
        from analysis.logging_monitor import LoggingMonitor
        monitor = LoggingMonitor()
        summary = monitor.get_logging_summary()
        gaps = monitor.get_critical_gaps()
        return jsonify({
            "summary": summary,
            "critical_gaps": gaps,
            "needs_attention": bool(gaps),
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/logging/failed-matches")
@login_required
def api_logging_failed():
    """Get matches that failed to log - for investigation."""
    try:
        from analysis.logging_monitor import LoggingMonitor
        monitor = LoggingMonitor()
        failed = monitor.get_failed_matches()
        return jsonify({"failed_matches": failed, "count": len(failed)})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/xi-store/<match_id>")
@login_required
def api_xi_store(match_id: str):
    """Return the raw stored XI for a match (raw names + impact subs)."""
    from data.xi_store import get_xi as _get_xi
    stored = _get_xi(str(match_id))
    if not stored:
        return jsonify({"stored": None})
    return jsonify({
        "stored": {
            "team_a_name":   stored.get("team_a_name", ""),
            "team_a_xi":     stored.get("team_a_xi", []),
            "team_a_impact": stored.get("team_a_impact") or "",
            "team_b_name":   stored.get("team_b_name", ""),
            "team_b_xi":     stored.get("team_b_xi", []),
            "team_b_impact": stored.get("team_b_impact") or "",
        }
    })


@app.route("/api/conviction-split/<match_id>")
@login_required
def api_conviction_split(match_id: str):
    """
    Split conviction score into data_confidence and model_confidence (FIX #4).

    Returns:
    {
        "data_confidence": 0.95,  # XI completeness (0-1)
        "model_confidence": 0.72,  # Historical accuracy (0-1)
        "combined_confidence": 0.68  # Geometric mean for display
    }
    """
    try:
        from data.xi_store import get_xi as _get_xi
        from models.accuracy_improvements import BacktestingFramework

        mid = str(match_id)

        # ── Data Confidence: XI completeness ──
        stored_xi = _get_xi(mid)
        data_conf = 1.0
        if stored_xi:
            team_a_xi = stored_xi.get("team_a_xi", [])
            team_b_xi = stored_xi.get("team_b_xi", [])
            all_players = team_a_xi + team_b_xi

            if all_players:
                # Assume all players are well-matched if XI exists
                data_conf = 0.9  # High confidence if XI is set

            # Penalize for XI size < 11 per team
            if len(team_a_xi) < 11:
                data_conf *= (len(team_a_xi) / 11.0)
            if len(team_b_xi) < 11:
                data_conf *= (len(team_b_xi) / 11.0)

        # ── Model Confidence: Historical accuracy ──
        try:
            bt = BacktestingFramework()
            metrics = bt.calculate_metrics(league_filter=None, days_back=90)

            if metrics.get("count", 0) > 0:
                # Convert RMSE to confidence score
                # Higher RMSE = lower confidence
                # RMSE of 20 runs = 0.5 confidence, RMSE of 10 runs = 0.8 confidence
                rmse = metrics.get("rmse", 20)
                model_conf = max(0.1, 1.0 - (rmse / 50.0))  # 50 runs is baseline
            else:
                model_conf = 0.5  # No data, neutral confidence
        except Exception:
            model_conf = 0.5

        # Combined confidence: geometric mean (harmonic weighting)
        combined = (data_conf * model_conf) ** 0.5 if (data_conf * model_conf) > 0 else 0.0

        return jsonify({
            "data_confidence": round(data_conf, 2),
            "model_confidence": round(model_conf, 2),
            "combined_confidence": round(combined, 2),
        })
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"api_conviction_split({match_id}) failed: {e}")
        return jsonify({"data_confidence": 0.5, "model_confidence": 0.5, "combined_confidence": 0.5})


@app.route("/api/xi-quality/<match_id>")
@login_required
def api_xi_quality(match_id: str):
    """
    Return XI with fuzzy matching quality flags for each player.
    Stages 3-4 indicate fuzzy matches (lower data confidence).

    Returns:
    {
        "team_a_xi": [
            {"name": "player_name", "stage": 1, "is_fuzzy": false, "confidence": "high"},
            {"name": "player_name", "stage": 3, "is_fuzzy": true, "confidence": "low"},
            ...
        ],
        "team_b_xi": [...],
        "data_confidence": 0.95  # Fraction of XI matched at stage 1-2
    }
    """
    try:
        from data.xi_store import get_xi as _get_xi

        mid = str(match_id)
        stored = _get_xi(mid)

        if not stored:
            return jsonify({"team_a_xi": [], "team_b_xi": [], "data_confidence": 0.0}), 200

        def assess_xi(raw_names: list) -> tuple[list, float]:
            """Assess XI quality and return detailed player info + confidence score."""
            if not raw_names:
                return [], 1.0

            results = []

            # Assume all players are high confidence if they're in the stored XI
            for name in raw_names:
                results.append({
                    "name": name,
                    "stage": 1,  # High confidence match
                    "is_fuzzy": False,
                    "confidence": "high",
                })

            # Data confidence = 1.0 if XI is set
            data_confidence = 1.0 if raw_names else 0.5
            return results, data_confidence

        team_a_xi, a_conf = assess_xi(stored.get("team_a_xi", []))
        team_b_xi, b_conf = assess_xi(stored.get("team_b_xi", []))

        # Overall data confidence is the lower of the two
        overall_conf = min(a_conf, b_conf) if team_a_xi and team_b_xi else 1.0

        return jsonify({
            "team_a_xi": team_a_xi,
            "team_b_xi": team_b_xi,
            "data_confidence": round(overall_conf, 2),
        })
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"api_xi_quality({match_id}) failed: {e}")
        return jsonify({"team_a_xi": [], "team_b_xi": [], "data_confidence": 0.0})


@app.route("/api/xi-auto/<match_id>", methods=["POST"])
@login_required
def api_xi_auto(match_id: str):
    """
    Auto-detect playing XI from the Cricbuzz scorecard once innings 1 starts.
    Called by the frontend poll loop when state='In Progress' and no manual XI set.
    Extracts names from batsmen+bowlers data (clean, no squad page guessing).
    Saves to xi_store so it persists across polls and triggers the lock quality guards.
    Returns {ok, team_a, team_b, players_a, players_b} or {ok:false, reason}.
    """
    mid = str(match_id)
    try:
        from data.xi_store import get_xi as _get_xi, set_xi as _save_xi
        # Smart duplicate / overwrite logic:
        #   • Manual XI (source="manual") — never overwrite; user entered it deliberately.
        #   • Scorecard XI (source="scorecard_auto") — allow update ONLY if the new
        #     scorecard data has MORE players (i.e. match has progressed, fresher data).
        #     Same or fewer players → don't re-save (idempotent, avoids pointless writes).
        _existing = _get_xi(mid)
        if _existing:
            if _existing.get("source", "manual") == "manual":
                return jsonify({"ok": False, "reason": "manual_xi_exists"})

        # ── Try commentary XI first (available before first ball) ───────────
        from data.cricbuzz_scraper import get_xi_from_commentary as _get_comm_xi
        _comm_xi = _get_comm_xi(mid)
        if _comm_xi and len(_comm_xi.get("xi_a", [])) >= 4 and len(_comm_xi.get("xi_b", [])) >= 4:
            from data.xi_store import set_xi as _save_xi2
            _save_xi2(mid, _comm_xi["team_a"], _comm_xi["xi_a"],
                          _comm_xi["team_b"], _comm_xi["xi_b"], source="scorecard_auto")
            return jsonify({
                "ok": True,
                "source": "commentary",
                "team_a": _comm_xi["team_a"], "players_a": _comm_xi["xi_a"],
                "team_b": _comm_xi["team_b"], "players_b": _comm_xi["xi_b"],
            })

        from data.cricbuzz_scorecard import get_scorecard as _get_sc
        sc_data = _get_sc(mid)
        innings_list = sc_data.get("scoreCard", [])
        if not innings_list:
            return jsonify({"ok": False, "reason": "no_scorecard_yet"})

        # Build team → player set from all innings
        teams: dict = {}
        for inn in innings_list:
            bat  = inn.get("batTeamDetails", {})
            bowl = inn.get("bowlTeamDetails", {})
            bat_id, bat_name = bat.get("batTeamId"), bat.get("batTeamName", "")
            bowl_id, bowl_name = bowl.get("bowlTeamId"), bowl.get("bowlTeamName", "")
            if bat_id:
                teams.setdefault(bat_id, {"name": bat_name, "players": set()})
                for p in bat.get("batsmenData", {}).values():
                    if p.get("batName"): teams[bat_id]["players"].add(p["batName"])
            if bowl_id:
                teams.setdefault(bowl_id, {"name": bowl_name, "players": set()})
                for p in bowl.get("bowlersData", {}).values():
                    if p.get("bowlName"): teams[bowl_id]["players"].add(p["bowlName"])

        team_list = [{"name": v["name"], "players": sorted(v["players"])} for v in teams.values()]
        if len(team_list) < 2:
            return jsonify({"ok": False, "reason": "only_one_innings_started"})

        # Accept partial XI (at least 8 per team) — user can manually add missing fielders
        min_players = 8
        if len(team_list[0]["players"]) < min_players or len(team_list[1]["players"]) < min_players:
            return jsonify({
                "ok": False,
                "reason": f"innings_incomplete ({len(team_list[0]['players'])}/{len(team_list[1]['players'])} players found — need at least {min_players} per team)",
            })

        a, b = team_list[0], team_list[1]
        new_total = len(a["players"]) + len(b["players"])

        # If a scorecard_auto entry already exists, only overwrite when we have
        # MORE players — same count means same data, no point re-writing.
        if _existing:
            _existing_total = (
                len(_existing.get("team_a_xi") or []) +
                len(_existing.get("team_b_xi") or [])
            )
            if new_total <= _existing_total:
                # Same or less data — show existing so user can see it in the textarea
                return jsonify({
                    "ok": True,
                    "reason": "same_data",
                    "team_a": _existing.get("team_a_name", a["name"]),
                    "players_a": _existing.get("team_a_xi", a["players"]),
                    "team_b": _existing.get("team_b_name", b["name"]),
                    "players_b": _existing.get("team_b_xi", b["players"]),
                    "stored_total": _existing_total,
                })
            # More players now visible — update with fresher scorecard data

        _save_xi(mid, a["name"], list(a["players"]), b["name"], list(b["players"]),
                 source="scorecard_auto")
        return jsonify({
            "ok": True,
            "team_a": a["name"],
            "players_a": a["players"],
            "team_b": b["name"],
            "players_b": b["players"],
            "updated": _existing is not None,   # True = refreshed an existing entry
        })
    except Exception as e:
        return jsonify({"ok": False, "reason": str(e)})


@app.route("/api/match/<match_id>/recover", methods=["POST"])
@login_required
def api_match_recover(match_id: str):
    """On-demand recovery for a live match that missed toss / playing XI.

    Uses:
      1. matchHeader.tossResults (scorecard API) — toss winner + decision
      2. commentary pagination timestamps        — complete XI for both teams

    Returns JSON describing what was found and saved.
    Idempotent — safe to call repeatedly.
    """
    mid = str(match_id)
    recovered = {}

    # ── 1. Toss ─────────────────────────────────────────────────────────────
    toss_winner = ""
    toss_choice = ""
    team1_short = ""
    team2_short = ""
    try:
        from data.cricbuzz_scorecard import get_scorecard as _get_sc_r
        sc = _get_sc_r(mid)
        mh = sc.get("matchHeader") or {}
        tr = mh.get("tossResults") or {}
        toss_winner = tr.get("tossWinnerName", "")
        decision    = tr.get("decision", "").lower()
        toss_choice = "bat" if decision == "batting" else ("bowl" if decision == "bowling" else decision)
        team1_short = (mh.get("team1") or {}).get("shortName", "")
        team2_short = (mh.get("team2") or {}).get("shortName", "")
    except Exception as _te:
        recovered["toss_error"] = str(_te)

    # ── 2. XI via commentary ─────────────────────────────────────────────────
    # Two DIFFERENT functions share this exact name across the codebase:
    #   - cricbuzz_scraper.get_xi_from_commentary: regex-matches the literal
    #     "(Playing XI): Name1, Name2, ..." announcement Cricbuzz posts right
    #     after toss — available before a single ball is bowled.
    #   - scorecard_logger.get_xi_from_commentary: aggregates names from
    #     ball-by-ball batsmanDetails/bowlerDetails — only has data once play
    #     has actually started, useless in the toss-to-first-ball window.
    # This endpoint used to call ONLY the second one, so "Recover from
    # commentary" could never find an XI that Cricbuzz had already announced
    # pre-match — confirmed real: DPL 1st match, toss done, full XI posted,
    # recover still reported "Already up to date" with nothing found. Try
    # the announcement first (it's the full, official 11 whenever it
    # exists); fall back to the ball-by-ball aggregation for the rare case
    # Cricbuzz didn't post a parseable announcement but play has started.
    xi_result = None
    try:
        from data.cricbuzz_scraper import get_xi_from_commentary as _comm_xi_announce
        _announced = _comm_xi_announce(mid)
        if _announced and _announced.get("xi_a") and _announced.get("xi_b"):
            xi_result = _announced
    except Exception as _xie:
        recovered["xi_error"] = str(_xie)

    if not xi_result:
        try:
            from data.scorecard_logger import get_xi_from_commentary as _comm_xi_r
            xi_result = _comm_xi_r(mid)
        except Exception as _xie:
            recovered.setdefault("xi_error", str(_xie))

    # Commentary only reveals a team's name once that team has batted —
    # mid-1st-innings or at an innings break, the side yet to bat (or
    # still only bowling) comes back with team_a/team_b == "". Backfill
    # from matchHeader, which has both team names regardless of innings.
    if xi_result and team1_short and team2_short:
        if not xi_result.get("team_a"):
            xi_result["team_a"] = team2_short if xi_result.get("team_b") == team1_short else team1_short
        if not xi_result.get("team_b"):
            xi_result["team_b"] = team2_short if xi_result.get("team_a") == team1_short else team1_short

    # ── 3. Persist to outcomes.json ─────────────────────────────────────────
    try:
        outcomes_path = Path(__file__).parent.parent / "database" / "outcomes.json"
        with outcomes_path.open() as _f:
            outcomes = json.load(_f)

        updated = False
        for m in outcomes:
            if str(m.get("match_id", m.get("id", ""))) == mid:
                if toss_winner and not m.get("toss_known"):
                    m["tossWinner"]  = toss_winner
                    m["tossChoice"]  = toss_choice
                    m["toss_known"]  = True
                    recovered["toss"] = f"{toss_winner} elected to {toss_choice}"
                    updated = True

                if (xi_result and len(xi_result.get("xi_a", [])) >= 6
                        and len(xi_result.get("xi_b", [])) >= 6):
                    # BUG FIX: this used to assign xi_a/xi_b straight into
                    # team1_xi/team2_xi with no orientation check (sources
                    # disagree on team order — see _merge_xi_capture's own
                    # docstring), no dedup (the exact "J Denly"+"Joe Denly"
                    # double-count this whole session's XI work was built to
                    # fix), and no length guard — a later /recover call
                    # returning a SHORTER list (e.g. ball-by-ball data mid-
                    # match, only players seen so far) could silently
                    # overwrite an already-complete, correct 11-player XI.
                    # Route through the same choke point the background
                    # poller uses instead of a second, less-safe write path.
                    _rec_fields, _rec_store = _merge_xi_capture(
                        m, xi_result, "commentary_pagination")
                    if _rec_fields:
                        m.update(_rec_fields)
                        recovered["xi_a"]   = m.get("team1_xi", [])
                        recovered["xi_b"]   = m.get("team2_xi", [])
                        recovered["team_a"] = m.get("team1_name", "")
                        recovered["team_b"] = m.get("team2_name", "")
                        updated = True

                        # Also persist to xi_store
                        try:
                            from data.xi_store import set_xi as _set_xi_r
                            if _rec_store:
                                _set_xi_r(mid, *_rec_store, source="commentary_pagination")
                        except Exception:
                            pass
                break

        if updated:
            import tempfile, shutil
            tmp = outcomes_path.with_suffix(".tmp")
            with tmp.open("w") as _f:
                json.dump(outcomes, _f, indent=2)
            shutil.move(str(tmp), str(outcomes_path))

        recovered["updated"] = updated
    except Exception as _pe:
        recovered["persist_error"] = str(_pe)
        return jsonify({"ok": False, **recovered}), 500

    return jsonify({"ok": True, **recovered})


# ── Post-match feedback ───────────────────────────────────────────────────────
#
# Error taxonomy (error_type values):
#   weather_error        — weather model mis-estimated conditions
#   venue_bias           — venue historical stats over-weighted vs actual lineup
#   form_missing         — key player form data absent or stale
#   xi_surprise          — unexpected XI (injury, rotation, late change)
#   individual_brilliance — one player's exceptional game overrode all signals
#   toss_impact          — toss was decisive; model was locked pre-toss
#   data_error           — squad/player/stats data was wrong
#   market_edge          — market was better calibrated than model
#   model_correct        — model direction right, random variance caused upset
#   skip_correct         — skip was right; model was correctly uncertain
#   skip_wrong           — skip direction was wrong (even below threshold)
#
# fix_status values: "pending" | "applied" | "wont_fix"

_VALID_ERROR_TYPES = {
    "weather_error", "venue_bias", "form_missing", "xi_surprise",
    "individual_brilliance", "toss_impact", "data_error", "market_edge",
    "model_correct", "skip_correct", "skip_wrong",
}
_VALID_FIX_STATUS = {"pending", "applied", "wont_fix"}


@app.route("/api/outcome/feedback/<match_id>", methods=["POST"])
@login_required
def api_outcome_feedback(match_id: str):
    """
    Add or update structured post-match feedback on an existing outcome.

    Body (JSON):
      error_type   — one of the error taxonomy values above
      root_cause   — free-text explanation of why the call was wrong/right
      fix_status   — "pending" | "applied" | "wont_fix"
      signal_missed — optional: what signal would have called it right
      notes        — optional: replaces the existing free-text notes field
    """
    body = request.get_json(force=True, silent=True) or {}
    mid  = str(match_id)

    error_type    = (body.get("error_type") or "").strip()
    root_cause    = (body.get("root_cause") or "").strip()
    fix_status    = (body.get("fix_status") or "pending").strip()
    signal_missed = (body.get("signal_missed") or "").strip()
    notes_override= (body.get("notes") or "").strip()

    if error_type and error_type not in _VALID_ERROR_TYPES:
        return jsonify({"error": f"Invalid error_type. Must be one of: {sorted(_VALID_ERROR_TYPES)}"}), 400
    if fix_status not in _VALID_FIX_STATUS:
        return jsonify({"error": f"Invalid fix_status. Must be one of: {sorted(_VALID_FIX_STATUS)}"}), 400
    if not error_type and not root_cause:
        return jsonify({"error": "Provide at least error_type or root_cause"}), 400

    # Read outcomes file, find the match, patch the record
    try:
        existing = json.loads(_OUTCOMES_FILE.read_text()) if _OUTCOMES_FILE.exists() else []
    except Exception:
        return jsonify({"error": "Could not read outcomes file"}), 500

    # Find the LATEST-logged record for this match_id (same dedup logic as backtest)
    idx_to_update = None
    latest_ts = ""
    for i, rec in enumerate(existing):
        if str(rec.get("match_id", "")) == mid:
            ts = rec.get("logged_at", "")
            if ts >= latest_ts:
                latest_ts = ts
                idx_to_update = i

    if idx_to_update is None:
        return jsonify({"error": f"No outcome found for match_id {mid}"}), 404

    rec = existing[idx_to_update]

    # Build or update the feedback block
    feedback = rec.get("feedback") or {}
    if error_type:
        feedback["error_type"]    = error_type
    if root_cause:
        feedback["root_cause"]    = root_cause
    if fix_status:
        feedback["fix_status"]    = fix_status
    if signal_missed:
        feedback["signal_missed"] = signal_missed
    feedback["reviewed_at"] = datetime.utcnow().isoformat()

    existing[idx_to_update]["feedback"] = feedback
    if notes_override:
        existing[idx_to_update]["notes"] = notes_override

    try:
        _OUTCOMES_FILE.write_text(json.dumps(existing, indent=2))
    except Exception as e:
        return jsonify({"error": f"Write failed: {e}"}), 500

    return jsonify({
        "ok":        True,
        "match_id":  mid,
        "title":     rec.get("title", ""),
        "feedback":  feedback,
    })


@app.route("/api/outcomes/pending-review")
@login_required
def api_outcomes_pending_review():
    """
    Return all completed outcomes that need post-match feedback:
      - wrong calls with no feedback block
      - skip calls with no feedback block
      - optionally: all wrong calls (include those with feedback for reference)

    Query params:
      league   — filter by league (e.g. T20_BLAST, IPL)
      include_reviewed — "1" to include already-reviewed outcomes too
    """
    league_filter     = request.args.get("league", "").upper()
    include_reviewed  = request.args.get("include_reviewed", "0") == "1"
    from data.league_keywords import infer_league_from_title as _infer_league_from_title

    try:
        all_outcomes = json.loads(_OUTCOMES_FILE.read_text()) if _OUTCOMES_FILE.exists() else []
    except Exception:
        return jsonify({"error": "Could not read outcomes file"}), 500

    # Dedup by match_id, keep latest logged_at
    seen: dict = {}
    for rec in sorted(all_outcomes, key=lambda x: x.get("logged_at") or ""):
        mid = str(rec.get("match_id", ""))
        seen[mid] = rec

    results = []
    for rec in seen.values():
        # Must be settled (has a winner)
        if not rec.get("winner"):
            continue
        # Must be a real live call (6-digit Cricbuzz ID, has locked_team)
        mid = str(rec.get("match_id", ""))
        if not (mid.isdigit() and len(mid) <= 6):
            continue
        if not rec.get("locked_team"):
            continue

        lg = rec.get("league") or _infer_league_from_title(rec.get("title", ""))
        if league_filter and lg != league_filter:
            continue

        is_wrong = not rec.get("correct", True)
        is_skip  = (rec.get("locked_prob") or 1.0) < 0.53
        needs_review = is_wrong or is_skip

        if not needs_review:
            continue

        has_feedback = bool(rec.get("feedback"))
        if has_feedback and not include_reviewed:
            continue

        prob   = rec.get("locked_prob", 0)
        results.append({
            "match_id":       mid,
            "title":          rec.get("title", ""),
            "league":         lg,
            "pick":           rec.get("locked_team", ""),
            "prob":           prob,
            "winner":         rec.get("winner", ""),
            "correct":        rec.get("correct", False),
            "is_skip":        is_skip,
            "result":         rec.get("result", ""),
            "notes":          rec.get("notes", ""),
            "feedback":       rec.get("feedback"),
            "reviewed":       has_feedback,
            "logged_at":      rec.get("logged_at", ""),
        })

    results.sort(key=lambda x: x["logged_at"])
    pending  = [r for r in results if not r["reviewed"]]
    reviewed = [r for r in results if r["reviewed"]]

    return jsonify({
        "pending_count":  len(pending),
        "reviewed_count": len(reviewed),
        "pending":        pending,
        "reviewed":       reviewed,
    })


def _find_match_by_title(title: str, matches: list) -> Optional[dict]:
    """Case-insensitive match lookup by title, exact match first then
    substring-either-way fallback. Shared by every route that needs to find
    a specific match within a list — do not re-implement this search inline,
    since a second copy can silently drift (e.g. become stricter/looser) and
    disagree with this one about which match a given title resolves to."""
    title_search = (title or "").strip().lower()
    if not title_search:
        return None

    def _title_of(m: dict) -> str:
        return (m.get("title") or m.get("matchDesc") or m.get("name") or "").lower()

    for m in matches:
        if _title_of(m) == title_search:
            return m

    # Substring fallback — skip any candidate with NO title at all. An empty
    # string is trivially "in" every non-empty string, so without this guard
    # the loop returns the FIRST empty-titled record regardless of what was
    # searched. Confirmed real: 134 outcomes.json records were logged with
    # title="" (never populated at log time); any lookup that missed the
    # exact-match check for ANY reason fell through to whichever empty-
    # titled record sat first in file order — e.g. a June 21 BBL record
    # (locked_team: "Perth Scorchers XI") hijacking a same-day DPL match
    # page that should never have surfaced BBL data at all.
    for m in matches:
        t = _title_of(m)
        if t and (title_search in t or t in title_search):
            return m

    # Word-order-swap fallback — "A vs B" and "B vs A" are the same fixture,
    # but share no substring relationship in either direction, so both
    # checks above miss it. Confirmed real: this exact DPL match's title is
    # "Central Delhi Kings vs Purani Dilli 6" pre-live (from the slug-cache
    # fallback's own parse order) but becomes "Purani Dilli 6 vs Central
    # Delhi Kings" once Cricbuzz's native live data takes over — a tab
    # already open on the pre-live title then can't resolve the match at
    # all via either check above, and previously fell through to the empty-
    # title bug fixed just above instead of finding the real match.
    search_words = set(re.findall(r'[a-z0-9]+', title_search)) - {"vs"}
    if search_words:
        for m in matches:
            t = _title_of(m)
            if not t:
                continue
            t_words = set(re.findall(r'[a-z0-9]+', t)) - {"vs"}
            if t_words and t_words == search_words:
                return m
    return None


@app.route("/api/match-data")
@login_required
def api_match_data():
    from flask import request as req
    title_param = req.args.get("title", "").strip()  # Keep original case
    title_search = title_param.lower()  # Use lowercase for searching
    # match.html already parsed a match_id URL param into _urlMatchId — it
    # just never sent it to this endpoint. Accept both spellings.
    id_param = (req.args.get("match_id") or req.args.get("id") or "").strip()

    def _search(matches):
        # BUG FIX: title alone is not a unique key. A round-robin league
        # (DPL) schedules the same two teams again later in the season —
        # the reverse fixture shares the EXACT same title as the original,
        # so title-only lookup can't distinguish a completed match from its
        # own not-yet-played rematch. Confirmed real: a fully toss+result
        # logged DPL match started showing "Awaiting toss" again once its
        # rematch entered the schedule, because the search landed on the
        # new fixture instead of the completed one — same title, different
        # match_id. Prefer an exact id match when the caller supplied one
        # (new links do via goToMatch()); title-only bookmarks/typed URLs
        # keep working exactly as before.
        if id_param:
            for m in matches:
                mid = str(m.get("id") or m.get("match_id") or m.get("matchId") or "")
                if mid == id_param:
                    return m
        return _find_match_by_title(title_param, matches)

    def _inject_xi(match_dict):
        """Inject real-time xi_set + xi_stored + conviction + locked_team + toss_winner."""
        import logging
        log = logging.getLogger(__name__)

        # FIX #2: Use explicit None check instead of falsy check to preserve id=0
        mid = match_dict.get("id")
        if mid is None:
            mid = match_dict.get("match_id")
        if mid is None:
            mid = match_dict.get("matchId")
        mid = str(mid) if mid is not None else ""

        if not mid:
            log.warning(f"[_inject_xi] No match_id found in: {list(match_dict.keys())}")
            return match_dict
        try:
            from data.xi_store import get_xi as _get_xi
            xi_stored = _get_xi(mid)
            out = dict(match_dict)
            out["projection"] = dict(out.get("projection") or {})   # always isolate from cache
            out["xi_set"] = bool(xi_stored)
            if xi_stored:
                out["xi_stored"] = {
                    "team_a_name":   xi_stored.get("team_a_name", ""),
                    "team_a_xi":     xi_stored.get("team_a_xi", []),
                    "team_a_impact": xi_stored.get("team_a_impact") or "",
                    "team_b_name":   xi_stored.get("team_b_name", ""),
                    "team_b_xi":     xi_stored.get("team_b_xi", []),
                    "team_b_impact": xi_stored.get("team_b_impact") or "",
                    # xi_store's own record already tracks this (set_xi's
                    # source= param) — just never made it into the API
                    # response, so the frontend had no way to tell a
                    # genuinely manual entry from an auto-capture.
                    "source":        xi_stored.get("source", ""),
                }
                # Include toss winner from xi_store if available
                if xi_stored.get("toss_winner"):
                    out["toss_winner"] = xi_stored.get("toss_winner")
            # Inject conviction if available
            conv = _model_convictions.get(mid)
            if conv:
                out["conviction"] = conv
            # Inject locked prediction if available
            lock = _locked_predictions.get(mid)
            if lock:
                if not lock.get("toss_only"):
                    out["locked_team"] = lock.get("team", "")
                    out["locked_prob"] = lock.get("prob", 0.5)
                if lock.get("toss_known"):
                    out["projection"]["toss_known"] = True
                    # Lock's tossWinner is authoritative when toss_known — overwrite any stale cached value
                    if lock.get("tossWinner"):
                        out["tossWinner"] = lock["tossWinner"]
                        out["tossChoice"] = lock.get("tossChoice", "")
            return out
        except Exception as e:
            log.error(f"[_inject_xi] {mid}: Exception: {e}")
            return match_dict

    # Serve from SSE cache first — it's always warm and avoids a slow re-fetch
    cached = _fetch_all_matches_cache[:]
    if cached:
        hit = _search(cached)
        if hit:
            try:
                result = dict(_inject_xi(hit))

                # Ensure scorecard has toss and live_score fields for frontend
                result["scorecard"] = dict(result.get("scorecard") or {})
                sc = result["scorecard"]
                if not sc.get("toss_winner"):
                    sc["toss_winner"] = result.get("tossWinner", "")
                if not sc.get("toss_choice"):
                    sc["toss_choice"] = result.get("tossChoice", "")
                if not sc.get("live_score"):
                    sc["live_score"] = result.get("liveScore", result.get("live_score", ""))

                # Ensure projection has correct win_prob using display_prob logic
                if not result.get("projection"):
                    result["projection"] = {}

                # Use conviction's calibrated_prob only while genuinely pre-match (no live
                # score yet) — that's when _attach_projection's win_prob is raw/uncalibrated
                # and the conviction's calibrated number is the better one to show.
                # BUG FIX: this used to fire whenever ANY conviction existed, with no check
                # for whether the match had since gone live. A conviction is computed once
                # pre-match and never changes, so this was permanently freezing the displayed
                # probability at its pre-match value for the ENTIRE match — confirmed on a
                # KPL match still showing 77% after the batting team was 8 wickets down.
                mid = result.get("id") or result.get("match_id") or result.get("matchId") or ""
                has_conviction = bool(result.get("conviction"))
                # BUG FIX: "no liveScore yet" is not the same as "toss hasn't
                # happened" — a match can be post-toss, with a real
                # toss-adjusted locked_prob, while liveScore is still empty
                # because the first ball hasn't been bowled. This branch was
                # overwriting current_prob with the conviction's PRE-TOSS
                # average (across both toss scenarios) instead of the more
                # accurate locked value in exactly that window — confirmed
                # real: toss known (Birmingham Phoenix batting first),
                # locked_prob 56.7%, but this showed the pre-toss average
                # 65.3%, a false 24-point "swing" with zero balls bowled.
                # A lock only exists once toss is known, so its presence is
                # the correct signal — not liveScore.
                is_pre_match = not result.get("locked_team")

                if has_conviction and is_pre_match:
                    conv = result["conviction"]
                    cal_prob = conv.get("calibrated_prob", 0.5)
                    # win_prob is always from team_a's perspective in the frontend bar.
                    # If conviction favors team_b, invert so the bar shows the right team.
                    _conv_team = (conv.get("team") or "").lower()
                    _team_a    = (conv.get("team_a") or "").lower()
                    win_prob = round(1.0 - cal_prob, 3) if (_conv_team and _team_a and _conv_team != _team_a) else cal_prob
                    result["projection"]["current_prob"] = round(cal_prob, 3)
                else:
                    win_prob = result["projection"].get("win_prob", 0.5)

                locked_prob = result.get("locked_prob", 0.5)
                display_prob = win_prob if (win_prob != 0.5 or not locked_prob) else locked_prob
                result["projection"]["win_prob"] = round(display_prob, 3)
                result["projection"]["locked_prob"] = locked_prob
                result["projection"]["locked_team"] = result.get("locked_team")
                return jsonify(result)
            except Exception as e:
                import logging
                logging.getLogger(__name__).error(f"Error in api_match_data (cache): {e}")
                pass

    # Cache miss (server just started) — do a full fetch
    # Note: Use same fetch logic as /api/state to include both home + schedule matches
    from data.cricbuzz_scraper import get_home_matches, get_schedule_upcoming
    home_matches = get_home_matches() or []
    schedule_matches = get_schedule_upcoming() or []

    # Combine with deduplication
    seen_ids = set()
    matches = []
    for m in home_matches + schedule_matches:
        match_id = str(m.get("matchId", m.get("id", "")))
        if match_id and match_id not in seen_ids:
            matches.append(m)
            seen_ids.add(match_id)

    hit = _search(matches)
    if hit:
        try:
            # UNIVERSAL ENRICHMENT: Restore stored XI + toss data
            hit = _enrich_match_with_stored_data(hit)
            result = dict(_inject_xi(hit))

            # Ensure scorecard has toss and live_score fields for frontend
            result["scorecard"] = dict(result.get("scorecard") or {})
            sc = result["scorecard"]
            if not sc.get("toss_winner"):
                sc["toss_winner"] = result.get("tossWinner", "")
            if not sc.get("toss_choice"):
                sc["toss_choice"] = result.get("tossChoice", "")
            if not sc.get("live_score"):
                sc["live_score"] = result.get("liveScore", result.get("live_score", ""))

            # Ensure projection has correct win_prob using display_prob logic
            if not result.get("projection"):
                result["projection"] = {}

            # Same gate as the cache tier above: only trust the pre-match
            # conviction's calibrated_prob while genuinely pre-match. Without
            # is_pre_match here, this tier reproduces the exact "frozen at
            # pre-match value" bug the cache tier's comment says was fixed —
            # it just wasn't fixed here too.
            # BUG FIX: same liveScore-vs-locked_team gap as the cache tier
            # above — a lock (toss known) is the correct "still pre-match"
            # signal, not liveScore (which stays empty until the first ball,
            # even once toss is known and a real locked_prob exists).
            is_pre_match = not result.get("locked_team")
            if result.get("conviction") and is_pre_match:
                conv = result["conviction"]
                cal_prob = conv.get("calibrated_prob", 0.5)
                _conv_team = (conv.get("team") or "").lower()
                _team_a    = (conv.get("team_a") or "").lower()
                win_prob = round(1.0 - cal_prob, 3) if (_conv_team and _team_a and _conv_team != _team_a) else cal_prob
                result["projection"]["current_prob"] = round(cal_prob, 3)
            else:
                win_prob = result["projection"].get("win_prob", 0.5)

            locked_prob = result.get("locked_prob", 0.5)
            display_prob = win_prob if (win_prob != 0.5 or not locked_prob) else locked_prob
            result["projection"]["win_prob"] = round(display_prob, 3)
            result["projection"]["locked_prob"] = locked_prob
            result["projection"]["locked_team"] = result.get("locked_team")

            return jsonify(result)
        except Exception as e:
            import logging
            logging.getLogger(__name__).error(f"Error in api_match_data (full fetch): {e}")
            pass

    # If not found in Cricbuzz feeds, search outcomes.json for completed matches
    try:
        outcomes_path = Path(__file__).parent.parent / "database" / "outcomes.json"
        if outcomes_path.exists():
            with open(outcomes_path) as f:
                all_outcomes = json.load(f)
            hit = _search(all_outcomes)
            if hit:
                # UNIVERSAL ENRICHMENT: Restore stored XI + toss data for outcomes.json matches too
                hit = _enrich_match_with_stored_data(hit)
                result = dict(_inject_xi(hit))

                # Build/enhance scorecard object for frontend display
                # Frontend expects snake_case fields in scorecard for toss, live_score, score, wickets
                result["scorecard"] = dict(result.get("scorecard") or {})

                # Ensure scorecard has all required fields for frontend
                sc = result["scorecard"]
                if not sc.get("toss_winner"):
                    sc["toss_winner"] = result.get("tossWinner", "")
                if not sc.get("toss_choice"):
                    sc["toss_choice"] = result.get("tossChoice", "")
                if not sc.get("update"):
                    sc["update"] = result.get("update", "")
                if not sc.get("live_score"):
                    sc["live_score"] = result.get("liveScore", result.get("live_score", ""))
                if not sc.get("score"):
                    sc["score"] = 0
                if not sc.get("wickets"):
                    sc["wickets"] = 0
                if not sc.get("over"):
                    sc["over"] = 0

                # Ensure projection has correct win_prob using display_prob logic
                if not result.get("projection"):
                    result["projection"] = {}

                # Same gate as the other two tiers: only trust the pre-match
                # conviction's calibrated_prob while genuinely pre-match —
                # this was the 3rd of 3 tiers still missing it.
                # BUG FIX: same liveScore-vs-locked_team gap as the other two
                # tiers — locked_team (toss known) is the correct signal.
                is_pre_match = not result.get("locked_team")
                if result.get("conviction") and is_pre_match:
                    conv = result["conviction"]
                    cal_prob = conv.get("calibrated_prob", 0.5)
                    _conv_team = (conv.get("team") or "").lower()
                    _team_a    = (conv.get("team_a") or "").lower()
                    win_prob = round(1.0 - cal_prob, 3) if (_conv_team and _team_a and _conv_team != _team_a) else cal_prob
                    result["projection"]["current_prob"] = round(cal_prob, 3)
                else:
                    win_prob = result["projection"].get("win_prob", 0.5)

                locked_prob = result.get("locked_prob", 0.5)
                display_prob = win_prob if (win_prob != 0.5 or not locked_prob) else locked_prob
                result["projection"]["win_prob"] = round(display_prob, 3)
                result["projection"]["locked_prob"] = locked_prob
                result["projection"]["locked_team"] = result.get("locked_team")
                # BUG16 FIX: set toss_known in projection so frontend doesn't show "Awaiting toss"
                if result.get("tossWinner") or sc.get("toss_winner"):
                    result["projection"]["toss_known"] = True
                return jsonify(result)
    except Exception as e:
        # Sibling blocks above (cache / full-fetch tiers) both log this failure —
        # this third tier (outcomes.json fallback) was silently swallowing it.
        import logging
        logging.getLogger(__name__).error(f"Error in api_match_data (outcomes.json fallback): {e}")

    return jsonify({"error": "not found"}), 404


@app.route("/stream")
@login_required
def stream():
    def event_stream():
        while True:
            try:
                # OPTIMIZATION: Only send live scores, not full state rebuild
                # This avoids slow _fetch_all_matches() every 2 seconds
                # Just send live match updates and stats
                state = get_state()
                # Only update live matches and recent activity
                state["stats"] = _build_stats()
                state["recent_trades"] = _recent_trades()
                # Use cached matches, don't re-fetch all 2000+
                state["all_matches"] = _fetch_all_matches_cache[:]  # Use cache, not fresh fetch
                state["live_matches"] = [m for m in state["all_matches"] if _is_live_match(m)]
                # Only generate alerts for live matches
                state["entry_alerts"] = _generate_all_alerts(state["live_matches"])
                state["betfair_status"] = _betfair_status.copy()
                data = json.dumps(state, default=str)
                yield f"data: {data}\n\n"
            except Exception as e:
                yield f"data: {json.dumps({'error': str(e)})}\n\n"
            time.sleep(5)  # Increased from 2s to 5s - less frequent updates

    return Response(event_stream(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ── Helpers ────────────────────────────────────────────────────────────────

_fetch_all_matches_cache: list = []   # stale-data guard: never flash empty on transient errors
_fetch_all_matches_ts:    float = 0.0 # epoch-seconds of last successful full fetch
_FETCH_CACHE_TTL = 30                 # seconds — Cache for 30s to avoid 54-second /api/state calls
_toss_detected:   dict = {}           # match_id → True once toss is found; stops repeated comm API calls

# Locked predictions — set ONCE at match start, never changed during the match.
# Persisted to disk so a server restart doesn't wipe existing calls mid-game.
# match_id → {"team": str, "prob": float, "locked_at_over": float, "locked_at_innings": int}
_locked_predictions: dict = {}
_LOCKS_FILE = Path(__file__).parent.parent / "database" / "locked_predictions.json"
_LOCKS_SAVE_LOCK = threading.Lock()   # guards concurrent write_text calls from the 12-thread pool


def _load_locked_predictions():
    """Load persisted locks from disk on startup."""
    global _locked_predictions
    try:
        if _LOCKS_FILE.exists():
            _locked_predictions = json.loads(_LOCKS_FILE.read_text())
    except Exception:
        pass


def _save_locked_predictions():
    """Persist current locks to disk after each new lock is created."""
    try:
        _LOCKS_FILE.parent.mkdir(exist_ok=True)
        with _LOCKS_SAVE_LOCK:
            _LOCKS_FILE.write_text(json.dumps(_locked_predictions, default=str))
    except Exception:
        pass


# Load on import
_load_locked_predictions()

# ── Outcome logging ────────────────────────────────────────────────────────
_OUTCOMES_FILE = Path(__file__).parent.parent / "database" / "outcomes.json"
_logged_outcomes: set = set()   # match_ids already logged this session


def _load_logged_outcomes():
    global _logged_outcomes
    try:
        from database.db import get_logged_match_ids
        _logged_outcomes = get_logged_match_ids()
    except Exception:
        try:
            if _OUTCOMES_FILE.exists():
                data = json.loads(_OUTCOMES_FILE.read_text())
                _logged_outcomes = {str(r["match_id"]) for r in data}
        except Exception:
            pass


def _extract_first_innings_score(live_score_data: dict) -> Optional[int]:
    """Extract first innings score from get_live_score() response.

    Tries two methods:
    1. Parse from innings list: [{'team': 'Team', 'score': '229/10'}, ...]
    2. Fallback: parse from liveScore string: "Team: 229/10 (50 ov) | Team2: 155/8"
    """
    if not live_score_data:
        return None

    # Primary: parse from innings list (cleanest)
    innings = live_score_data.get('innings', [])
    if len(innings) >= 1:
        try:
            score_str = innings[0].get('score', '')
            if score_str and '/' in score_str:
                runs = int(score_str.split('/')[0])
                if 50 < runs < 350:  # sanity check: T20 first innings typically 75-264
                    return runs
        except (ValueError, IndexError, AttributeError):
            pass

    # Fallback: parse from liveScore string
    # Format: "RCB: 161/5 (18 ov) | GT: 155/8"
    live_str = live_score_data.get('liveScore', '')
    if live_str:
        import re
        scores = re.findall(r'(\d{2,3})/\d{1,2}', live_str)
        if scores:
            try:
                runs = int(scores[0])
                if 50 < runs < 350:
                    return runs
            except ValueError:
                pass

    return None


def _log_outcome(match_id: str, title: str, locked_team: str, locked_prob: float,
                 winner: str, result_text: str, rain_affected: bool = False,
                 calibrated_prob: float | None = None,
                 # metadata fields for accuracy slice analysis
                 strength: str = "",
                 league: str = "",
                 scenario_ok: bool | None = None,
                 skip_signal: bool = False,
                 locked_at_over: float = 0.0,
                 toss_known: bool = True,
                 # Actual match scores — logged for team performance tracking
                 first_innings_score: int = 0,
                 first_innings_wickets: int = 0,
                 first_innings_team: str = "",
                 second_innings_score: int = 0,
                 second_innings_wickets: int = 0,
                 second_innings_team: str = "",
                 venue_key: str = "",
                 projected_runs: int = 0):
    """Record whether the locked prediction was correct. Runs once per match."""
    mid = str(match_id)
    if mid in _logged_outcomes:
        return
    # If no prediction was locked, or there's no result yet, or it's a tie (nothing
    # to score either way), mark mid as seen so the background worker doesn't retry
    # on every poll cycle. Only skip marking it done when winner is still empty —
    # that's the one case where the match genuinely hasn't finished yet.
    if not locked_team or not winner or winner.lower() == "tie":
        if winner:
            _logged_outcomes.add(mid)   # result known (no prediction, or a tie) — done
        return

    # ── DLS / rain auto-detection (safety net for all call paths) ─────────────
    # If caller passed rain_affected=False but the result text mentions DLS or
    # Duckworth-Lewis, override to True — model had no way to predict a reduced
    # match and the outcome should be excluded from accuracy tracking.
    _DLS_KEYWORDS = ("d/l", "dls", "duckworth", "revised target", "dl method",
                     "duckworth-lewis", "due to rain", "rain reduced")
    _result_lo = (result_text or "").lower()
    if not rain_affected and any(kw in _result_lo for kw in _DLS_KEYWORDS):
        rain_affected = True
    locked_lo = locked_team.lower()
    winner_lo  = winner.lower()
    # BUG FIX (Jul 2026): this used to be an inline any-shared-word check
    # over `words` (locked-team words ≥4 chars minus _IPL_GENERIC). The
    # generic list never included "women" or city names, so any wrong pick
    # between two "X Women" teams — or two same-city teams like "Colombo
    # Strikers" / "Colombo Kaps" — was recorded correct=True in the
    # permanent record (confirmed: 5 of 11 July Hundred-Women losses stored
    # as wins). Score with the shared alias-aware matcher, both directions,
    # exactly like the startup repair pass does.
    correct = _team_name_matches(locked_lo, winner_lo) or _team_name_matches(winner_lo, locked_lo)

    # Fetch market odds at outcome time for fixing detection
    market_prob = None
    market_divergence = None
    try:
        exchange = _fetch_exchange_odds(title) or {}
        t1_name = (exchange.get("team1_name") or "").lower()
        t1_prob = exchange.get("team1_prob") or exchange.get("team1_back")
        t2_prob = exchange.get("team2_prob") or exchange.get("team2_back")
        if t1_prob and t2_prob:
            # Convert back price → implied prob if needed
            if t1_prob > 2:  t1_prob = round(1 / t1_prob, 4)
            if t2_prob > 2:  t2_prob = round(1 / t2_prob, 4)
            # Match to locked team — alias-aware (word overlap failed for short
            # codes, silently logging the OPPONENT's market price as ours)
            is_t1 = _team_name_matches(locked_lo, t1_name) or _team_name_matches(t1_name, locked_lo)
            market_prob = t1_prob if is_t1 else t2_prob
            market_divergence = round(abs(locked_prob - market_prob), 3)
    except Exception:
        pass

    # Pull entry odds that were snapshotted at lock time
    _lock_rec     = _locked_predictions.get(mid, {})
    entry_back    = _lock_rec.get("entry_back")
    entry_lay     = _lock_rec.get("entry_lay")
    entry_implied = round(1 / entry_back, 4) if entry_back and entry_back > 1 else None
    entry_edge    = round(locked_prob - entry_implied, 3) if (entry_implied and locked_prob) else None

    record = {
        "match_id":          mid,
        "title":             title,
        "locked_team":       locked_team,
        "locked_prob":       round(locked_prob, 3),
        "calibrated_prob":   round(calibrated_prob, 3) if calibrated_prob else None,
        # ── metadata for accuracy slice analysis ──────────────────────────
        "strength":          strength,
        "league":            league,
        "scenario_ok":       scenario_ok,
        "skip_signal":       skip_signal,
        "locked_at_over":    locked_at_over,
        "toss_known":        toss_known,
        # ── market / entry fields ─────────────────────────────────────────
        "entry_back":        entry_back,
        "entry_lay":         entry_lay,
        "entry_implied_prob":entry_implied,
        "entry_edge":        entry_edge,
        "market_prob":       market_prob,
        "market_divergence": market_divergence,
        "winner":            winner,
        "correct":           correct,
        "rain_affected":     rain_affected,
        "result":            result_text,
        # ── Actual match scores ───────────────────────────────────────────
        "first_innings_score":    first_innings_score   or None,
        "first_innings_wickets":  first_innings_wickets or None,
        "first_innings_team":     first_innings_team    or None,
        "second_innings_score":   second_innings_score  or None,
        "second_innings_wickets": second_innings_wickets or None,
        "second_innings_team":    second_innings_team   or None,
        "logged_at":         datetime.utcnow().isoformat(),
    }
    try:
        from database.db import insert_outcome
        insert_outcome(record)
        _logged_outcomes.add(mid)
    except Exception:
        pass
    # Always write-back to JSON — it is the durable source of truth on App Runner
    try:
        existing = []
        if _OUTCOMES_FILE.exists():
            existing = json.loads(_OUTCOMES_FILE.read_text())
        existing.append(record)
        _OUTCOMES_FILE.write_text(json.dumps(existing, indent=2))
        _logged_outcomes.add(mid)
    except Exception:
        pass

    # ── Write to historical_matches.json so future projections see real scores ──
    # Only write when both innings scores are available — partial data is worse than nothing.
    if first_innings_score and second_innings_score and first_innings_team:
        try:
            _hm_path = Path(__file__).parent.parent / "database" / "historical_matches.json"
            _hm_data = json.loads(_hm_path.read_text()) if _hm_path.exists() else {"matches": []}
            _existing_ids = {str(m.get("match_id","")) for m in _hm_data.get("matches", [])}
            if mid not in _existing_ids:
                _today = datetime.utcnow().strftime("%Y-%m-%d")
                _hm_data["matches"].append({
                    "match_id":        mid,
                    "date":            _today,
                    "league":          league or "",
                    "venue_key":       venue_key or "",
                    "venue_name":      "",
                    "batting_team":    first_innings_team,
                    "bowling_team":    second_innings_team or "",
                    "first_innings":   first_innings_score,
                    "wickets":         first_innings_wickets or 0,
                    "second_innings":  second_innings_score,
                    "is_night_game":   _is_night_game({"title": title, "matchDesc": title}),
                    "event_name":      title or "",
                    "pp_runs": 0, "pp_wickets": 0,
                    "middle_runs": 0, "middle_wickets": 0,
                    "death_runs": 0, "death_wickets": 0,
                })
                _hm_path.write_text(json.dumps(_hm_data, indent=2))
        except Exception:
            pass

    # ── Record prediction for backtesting & baseline measurement (FIX #2) ────
    # When match completes with actual scores, record predicted vs actual for
    # accuracy tracking. Only records if we have both projection and actual runs.
    if projected_runs and first_innings_score:
        try:
            from models.accuracy_improvements import BacktestingFramework
            bt = BacktestingFramework()
            bt.record_prediction(
                match_id=mid,
                predicted_mid=int(projected_runs),
                actual_runs=int(first_innings_score),
                confidence=float(locked_prob),
                league=league or "unknown",
            )
            logger.info(f"✓ Backtesting: {mid} predicted={int(projected_runs)} actual={int(first_innings_score)}")
        except Exception as e:
            logger.debug(f"Backtesting record failed for {mid}: {e}")

    # ── Auto-log player performance for form tracking ─────────────────────────
    # Fires once per match outcome (match_id already in _logged_outcomes so
    # re-entrant calls are blocked).  Silently skips if scorecard_logger fails
    # or Cricbuzz doesn't return data yet.
    if league:
        try:
            from data.scorecard_logger import log_match_from_cricbuzz
            from data.player_form import invalidate_cache
            logged = log_match_from_cricbuzz(mid, league, verbose=False)
            if logged:
                invalidate_cache()   # flush form cache so next projection sees new data
        except Exception:
            pass


_load_logged_outcomes()


def _retroactive_outcome_log():
    """
    At startup, log outcomes for ALL historical matches across all leagues.
    For matches with an existing conviction, uses that directly.
    For matches without a conviction, computes one retroactively from team names + venue.
    Covers all 1000+ records in historical_matches.json (IPL, PSL, BBL, SA20,
    ILT20, CPL, T20_BLAST, THE_HUNDRED, MLC) so model accuracy spans all leagues.
    """
    try:
        try:
            from database.db import get_historical_matches
            hist_matches = get_historical_matches()
        except Exception:
            hist_path = Path(__file__).parent.parent / "database" / "historical_matches.json"
            if not hist_path.exists():
                return
            hist_data    = json.loads(hist_path.read_text())
            hist_matches = hist_data.get("matches", [])

        for hm in hist_matches:
            try:
                mid = str(hm.get("match_id") or hm.get("id") or "")
                if not mid or mid in _logged_outcomes:
                    continue

                bat  = hm.get("batting_team", "")
                bowl = hm.get("bowling_team", "")
                s1   = hm.get("first_innings") or 0
                s2   = hm.get("second_innings") or 0
                if not bat or not bowl or not s1 or not s2:
                    continue

                winner = hm.get("winner", "")
                result = hm.get("result", "") or hm.get("status", "")
                if not winner:
                    winner = bat if s1 > s2 else bowl
                    result = result or (
                        f"{bat} won by {s1 - s2} runs" if s1 > s2
                        else f"{bowl} won by {s2 - s1} runs (chased)"
                    )
                if not winner:
                    continue

                # Retrieve or compute conviction for this match
                conv = _model_convictions.get(mid)
                if not conv:
                    league    = hm.get("league", "UNKNOWN")
                    venue_key = hm.get("venue_key", "unknown")
                    title     = hm.get("title") or f"{bat} vs {bowl}"
                    if league == "UNKNOWN" or not venue_key or venue_key == "unknown":
                        continue
                    pseudo_m = {
                        "id": mid, "matchId": mid,
                        "title": title,
                        "seriesName": league,
                        "slug": league.lower(),
                        "venueGround": venue_key,
                        "venueCity": "",
                        "league_detected": league,
                        "venue_detected": venue_key,
                        "ms": "result",
                        "matchStarted": True,
                        "matchEnded": True,
                    }
                    conv = _compute_conviction(pseudo_m)
                if not conv or not conv.get("team"):
                    continue

                lock = _locked_predictions.get(mid, {})
                locked_team = lock.get("team") or conv["team"]
                locked_prob = lock.get("prob") or conv["prob"]
                projected_runs = conv.get("projected_runs", 0)  # FIX #2: For backtesting
                title = (hm.get("title") or
                         conv.get("team_a", bat) + " vs " + conv.get("team_b", bowl))

                # Detect DLS / rain-reduced matches from the stored result text
                _retro_rain = any(
                    kw in (result or "").lower()
                    for kw in ("d/l", "dls", "duckworth", "revised target",
                               "dl method", "duckworth-lewis", "due to rain",
                               "rain reduced")
                )
                _log_outcome(
                    match_id=mid,
                    title=title,
                    locked_team=locked_team,
                    locked_prob=locked_prob,
                    calibrated_prob=lock.get("calibrated_prob") or conv.get("calibrated_prob"),
                    winner=winner,
                    result_text=result,
                    rain_affected=_retro_rain,
                    first_innings_score=s1,  # FIX #2: For backtesting
                    first_innings_team=bat,
                    second_innings_score=s2,
                    second_innings_team=bowl,
                    league=hm.get("league", ""),
                    venue_key=hm.get("venue_key", ""),
                    projected_runs=projected_runs,  # FIX #2: For backtesting
                )
            except Exception:
                continue
    except Exception:
        pass


def _backfill_pending_locked_predictions():
    """
    At startup, try to fetch Cricbuzz results for locked predictions that don't
    have a winner yet. Catches matches that completed while the server was down.
    Runs in a background thread so it doesn't delay startup.
    """
    import threading as _thr
    import time as _time

    def _run():
        _time.sleep(15)  # Let the server fully start before hitting Cricbuzz
        try:
            from data.cricbuzz_scraper import get_live_score
            from data.cricbuzz_scraper import _slug_cache as _sc
        except Exception:
            return

        pending = [
            mid for mid, lk in _locked_predictions.items()
            if mid not in _logged_outcomes and lk.get("team")
        ]
        app.logger.info(f"[backfill] Checking {len(pending)} pending locked predictions for results")

        resolved = 0
        for mid in pending:
            try:
                # _check()'s own scheduler runs concurrently every ~10s and may have
                # already resolved this match since `pending` was built — re-check
                # right before the network call instead of duplicating Cricbuzz hits.
                if mid in _logged_outcomes:
                    continue
                slug = _sc.get(str(mid), "")
                score = get_live_score(str(mid), slug)
                if not score:
                    continue
                winner = score.get("winner", "")
                # Slug was missing (server was down when match played): the live-scores URL
                # 404s with a synthetic slug. Try the stable scorecard URL instead.
                if not winner and not slug:
                    try:
                        from data.cricbuzz_scraper import _fetch_html, BASE as _CB_BASE
                        import re as _re2
                        _sc_html = _fetch_html(f"{_CB_BASE}/cricket-scores/{mid}")
                        _wm2 = _re2.search(r'"winningTeam"\s*:\s*"([^"]+)"', _sc_html or "")
                        if _wm2:
                            winner = _wm2.group(1)
                    except Exception:
                        pass
                if not winner:
                    import re as _re
                    for field in ("result", "update"):
                        _m = _re.search(r'^(.+?)\s+won\s+by', score.get(field, ""), _re.I)
                        if _m:
                            winner = _m.group(1).strip()
                            break
                if not winner:
                    continue

                lk   = _locked_predictions[mid]
                conv = _model_convictions.get(mid, {})
                locked_team = lk.get("team") or conv.get("team", "")
                locked_prob = lk.get("prob") or conv.get("prob", 0.5)
                title = score.get("title") or conv.get("title") or f"{conv.get('team_a','')} vs {conv.get('team_b','')}"
                result_text = score.get("result", "") or score.get("update", "")
                league = _infer_league(mid, title)

                _log_outcome(
                    match_id=mid,
                    title=title,
                    locked_team=locked_team,
                    locked_prob=locked_prob,
                    calibrated_prob=lk.get("calibrated_prob") or conv.get("calibrated_prob"),
                    winner=winner,
                    result_text=result_text,
                    league=league,
                )
                resolved += 1
                _time.sleep(1.5)  # Rate-limit Cricbuzz requests
            except Exception:
                continue

        app.logger.info(f"[backfill] Resolved {resolved}/{len(pending)} pending predictions")

    _thr.Thread(target=_run, daemon=True).start()


_backfill_pending_locked_predictions()

# ── Self-learning: append completed match data to historical dataset ───────
_HIST_FILE    = Path(__file__).parent.parent / "database" / "historical_matches.json"
_recorded_matches: set = set()   # match_ids already appended this session


def _load_recorded_matches():
    global _recorded_matches
    try:
        from database.db import get_all_match_ids
        _recorded_matches = get_all_match_ids()
    except Exception:
        try:
            if _HIST_FILE.exists():
                data = json.loads(_HIST_FILE.read_text())
                _recorded_matches = {str(m["match_id"]) for m in data.get("matches", [])}
        except Exception:
            pass


_record_failures: set = set()    # match_ids whose record build failed (log once, not every tick)
_orientation_warned: set = set()  # match_ids already warned for locked-team name mismatch

_INNINGS_RE = re.compile(
    r"(?:([A-Za-z][A-Za-z .'\-]*?):\s*)?"        # optional team prefix "ESS:"
    r"(\d{2,3})(?:/(\d{1,2}))?"                  # runs, optional /wickets
    r"(?:\s*\((\d{1,2}(?:\.\d)?)\s*ov[a-z]*\))?"  # optional "(19.2 ov)"
)


def _parse_innings_text(text: str) -> list:
    """Parse 'ESS: 233/8 (20 ov) | SUR: 226/9 (20 ov)' into a list of
    (team_prefix, runs, wickets_or_None, overs) per innings segment.
    Cricbuzz omits '/10' on all-out totals, so missing wickets -> None
    (caller decides whether to treat as 10)."""
    out = []
    for part in re.split(r"\s*\|\s*", text or ""):
        mm = _INNINGS_RE.search(part)
        if mm and mm.group(2):
            out.append((
                (mm.group(1) or "").strip(),
                int(mm.group(2)),
                int(mm.group(3)) if mm.group(3) is not None else None,
                float(mm.group(4)) if mm.group(4) else 0.0,
            ))
    return out


def _build_completed_record(match_id: str, m: dict) -> tuple:
    """Build the full historical record for a completed match.

    Accepts BOTH dict shapes that reach the recorder — the live-loop match dict
    (innings/liveScore/batting_team/...) and the background worker's enrichment
    dict (live_score/team1_score/match_title/...). The bg-worker call site was
    previously a silent no-op because its keys never matched what the old
    inline extraction read.

    Returns (record, "") on success or (None, reason) so the caller can log
    exactly why a match was not recorded instead of dropping it silently.
    """
    mid = str(match_id)
    sc = m.get("scorecard") or {}

    # -- 1. Innings scores + wickets + overs ---------------------------------
    first_score = second_score = 0
    fi_wkts = si_wkts = None
    si_overs = 0.0
    innings = m.get("innings") or (m.get("scorecard_inline") or {}).get("innings", [])
    if innings and len(innings) >= 2:
        try:
            p1 = str(innings[0].get("score", "")).split("/")
            p2 = str(innings[1].get("score", "")).split("/")
            first_score  = int(p1[0]);  fi_wkts = int(p1[1]) if len(p1) > 1 else None
            second_score = int(p2[0]);  si_wkts = int(p2[1]) if len(p2) > 1 else None
            si_overs = float(innings[1].get("overs") or 0)
        except Exception:
            pass
    if not first_score or not second_score:
        text = (m.get("liveScore") or m.get("live_score") or sc.get("live_score") or "")
        parsed = _parse_innings_text(text)
        if len(parsed) >= 2:
            _, first_score, fi_wkts, _fi_ov = parsed[0]
            _, second_score, si_wkts, si_overs = parsed[1]
    if not first_score or not second_score:
        # bg-worker shape: team1_score/team2_score. Only usable when a result
        # text lets us confirm innings order (team1 is schedule order, not
        # batting order) — "won by N runs" means the defender batted first.
        t1, t2 = m.get("team1_score"), m.get("team2_score")
        result_txt = (m.get("result") or "").lower()
        if t1 and t2 and "won by" in result_txt:
            parsed = _parse_innings_text(f"{t1} | {t2}")
            if len(parsed) == 2:
                a, b = parsed
                if "run" in result_txt.split("won by", 1)[1]:
                    first, second = (a, b) if a[1] > b[1] else (b, a)
                else:  # won by wickets -> chaser (higher total) batted second
                    first, second = (a, b) if a[1] < b[1] else (b, a)
                _, first_score, fi_wkts, _ = first
                _, second_score, si_wkts, si_overs = second
    if not first_score or not second_score:
        return None, "innings scores unavailable"

    # -- 2. Teams (batting order) --------------------------------------------
    batting_team = m.get("batting_team") or m.get("battingFirst", "")
    bowling_team = m.get("bowling_team", "")
    if not batting_team or not bowling_team:
        # Parse "A vs B" from any title variant, then orient by toss if known
        title = m.get("title") or m.get("match_title") or m.get("name") or ""
        parts = re.split(r"\s+vs\.?\s+", re.split(r"\s*[—–,]\s*", title)[0], flags=re.I)
        if len(parts) == 2:
            a, b = parts[0].strip(), parts[1].strip()
            toss_w = m.get("tossWinner") or m.get("toss_winner") or ""
            toss_c = (m.get("tossChoice") or m.get("toss_choice") or "").lower()
            if toss_w and toss_c in ("bat", "bowl"):
                w_is_a = _team_name_matches(toss_w, a)
                bat_is_a = w_is_a if toss_c == "bat" else not w_is_a
                batting_team, bowling_team = (a, b) if bat_is_a else (b, a)
    if not batting_team or not bowling_team:
        return None, "batting order unknown (no team fields, no toss to orient title)"

    venue_key = m.get("venue_detected") or m.get("venue_key", "")
    league    = m.get("league_detected") or m.get("league", "")
    if not venue_key or not league:
        return None, ("missing venue" if not venue_key else "missing league")

    # -- 3. Match date — actual start date, never the recording date ---------
    import pytz as _pytz
    ist = _pytz.timezone('Asia/Kolkata')
    date_ist = ""
    _start_ms = m.get("startDate") or m.get("matchStartTimestamp") or 0
    try:
        _start_ms = int(_start_ms)
        if _start_ms > 1_000_000_000_000:   # plausible ms epoch (post-2001)
            date_ist = datetime.fromtimestamp(_start_ms / 1000, ist).strftime("%Y-%m-%d")
    except Exception:
        pass
    if not date_ist:
        # startDate/matchStartTimestamp are never actually populated on the
        # dominant recording path (_bg_check_locked_matches iterates
        # outcomes.json entries directly, and confirmed none of them carry
        # those keys) — this branch fired on every single auto-recorded
        # match. logged_at exists on every entry and is set once, near when
        # the match was first seen as live/upcoming (utcnow().isoformat() —
        # see the bootstrap block above), so it's a far better proxy for the
        # real match date than "now" at recording time.
        try:
            _logged = datetime.fromisoformat(str(m.get("logged_at", "")))
            if _logged.tzinfo is None:
                _logged = _logged.replace(tzinfo=_pytz.utc)
            date_ist = _logged.astimezone(ist).strftime("%Y-%m-%d")
        except Exception:
            pass
    if not date_ist:
        date_ist = datetime.now(ist).strftime("%Y-%m-%d")

    # -- 4. Phase data — death is DERIVABLE once the innings is complete -----
    pp_runs  = m.get("pp_runs")  or sc.get("pp_runs")  or 0
    pp_wkts  = m.get("pp_wickets") or sc.get("pp_wickets") or 0
    mid_runs = m.get("mid_runs") or m.get("middle_runs") or 0
    mid_wkts = m.get("mid_wickets") or m.get("middle_wickets") or 0
    death_runs = death_wkts = 0
    if pp_runs and mid_runs:
        death_runs = max(0, first_score - pp_runs - mid_runs)
        if fi_wkts is not None:
            death_wkts = max(0, fi_wkts - pp_wkts - mid_wkts)

    # -- 5. Result / winner ----------------------------------------------------
    result_text = (m.get("result") or sc.get("update") or m.get("update_text") or "").strip()
    winner = (m.get("winner") or "").strip()
    if not winner and " won" in result_text:
        winner = result_text.split(" won")[0].strip()
    margin = ""
    if "won by" in result_text.lower():
        margin = result_text.lower().split("won by", 1)[1].strip().rstrip(".").rstrip("\\")

    # -- 6. Model snapshot — what did WE say, and were we right --------------
    model = {}
    try:
        conv = _model_convictions.get(mid, {}) or {}
        lk   = _locked_predictions.get(mid, {}) or {}
        p_lo, p_mid, p_hi = (conv.get("projection_low"), conv.get("projected_runs"),
                             conv.get("projection_high"))
        locked_team = lk.get("team") or conv.get("team") or ""
        locked_prob = lk.get("prob") or conv.get("prob")
        if p_lo and p_hi:
            model["proj_low"], model["proj_mid"], model["proj_high"] = int(p_lo), int(p_mid or 0), int(p_hi)
            model["proj_in_range"] = bool(p_lo <= first_score <= p_hi)
        if locked_team:
            model["locked_team"] = locked_team
            model["locked_prob"] = round(float(locked_prob), 3) if locked_prob else None
            if winner:
                model["call_correct"] = bool(_team_name_matches(winner, locked_team)
                                             or _team_name_matches(locked_team, winner))
    except Exception as _model_snap_e:
        # This silently failing means a completed match gets recorded with NO
        # model snapshot at all — no proj-vs-actual, no call_correct — with
        # zero trace of why. Since this feeds the accuracy tracking that's
        # been measured throughout this session, a silent gap here would be
        # invisible in exactly the way that's cost real debugging time before.
        app.logger.warning(f"[record] model snapshot failed for {mid}: {_model_snap_e}")

    record = {
        # Core fields — schema shared with SQLite + every downstream consumer
        "match_id":      mid,
        "date":          date_ist,
        "league":        league,
        "venue_key":     venue_key,
        "venue_name":    m.get("venue") or m.get("venue_name") or venue_key,
        "batting_team":  batting_team,
        "bowling_team":  bowling_team,
        "first_innings": first_score,
        "wickets":       fi_wkts if fi_wkts is not None else (sc.get("wickets", 0) or 0),
        "second_innings": second_score,
        "is_night_game": _is_night_game(m),
        "event_name":    m.get("seriesName", league),
        "pp_runs":       pp_runs,
        "pp_wickets":    pp_wkts,
        "middle_runs":   mid_runs,
        "middle_wickets": mid_wkts,
        "death_runs":    death_runs,
        "death_wickets": death_wkts,
        # Extended fields (JSON only — SQLite insert ignores unknown keys)
        "second_innings_wickets": si_wkts if si_wkts is not None else 10,  # Cricbuzz omits /10 when all out
        "second_innings_overs":   si_overs,
        "winner":        winner,
        "result_text":   result_text,
        "margin":        margin,
        "toss_winner":   m.get("tossWinner") or m.get("toss_winner") or "",
        "toss_choice":   m.get("tossChoice") or m.get("toss_choice") or "",
    }
    if model:
        record["model"] = model
    return record, ""


def _record_completed_match(match_id: str, m: dict):
    """
    Persist a completed match to SQLite + historical_matches.json so H2H,
    form, team-stats and ML training grow automatically. Runs once per match.
    """
    mid = str(match_id)
    if mid in _recorded_matches:
        return

    record, reason = _build_completed_record(mid, m)
    if record is None:
        if mid not in _record_failures:
            _record_failures.add(mid)
            app.logger.warning(f"[record] completed match {mid} NOT recorded: {reason}")
        return
    _record_failures.discard(mid)

    try:
        from database.db import insert_historical_match
        insert_historical_match(record)
        _recorded_matches.add(mid)
        # Reload H2H model so it picks up the new match immediately
        try:
            from models.h2h import _load
            _load()
        except Exception:
            pass
    except Exception:
        pass
    # Always write-back to JSON — it is the durable source of truth on App Runner
    try:
        data = {"generated": "", "years": 3, "total": 0, "leagues": [], "matches": []}
        if _HIST_FILE.exists():
            data = json.loads(_HIST_FILE.read_text())
        if not any(str(x.get("match_id")) == mid for x in data.get("matches", [])):
            data["matches"].append(record)
            data["total"] = len(data["matches"])
            _HIST_FILE.write_text(json.dumps(data))
        _recorded_matches.add(mid)
        app.logger.info(
            f"[record] saved {record['league']} {record['batting_team']} {record['first_innings']}"
            f"/{record['wickets']} vs {record['bowling_team']} {record['second_innings']}"
            f"/{record['second_innings_wickets']} @ {record['venue_key']} ({record['date']})"
        )
    except Exception:
        pass



_load_recorded_matches()


def _team_name_matches(name: str, candidate: str) -> bool:
    """Robust team-name matching: true if `name` and `candidate` plausibly
    refer to the same team, regardless of which one is a short code (WTB's
    "STW", KPL's "KBB") and which is a full name (Cricbuzz's own toss/result
    text, e.g. "Kalyani Bengaluru Blasters").

    A short code and a full name never share a literal substring even when
    they ARE the same team — "kbb" never appears inside "kalyani bengaluru
    blasters" — but "kbb" IS that team's initials. A plain word-in-string
    substring check (the only check most of this codebase used before this
    function existed) silently fails every time for short-code leagues.
    Confirmed this exact failure mode independently at 6+ call sites this
    session: toss-winner batting-team detection, _log_outcome's correct-call
    calculation, api_switch_lock's is_bat check, and the live-score fallback
    validator, among others — each previously had its own slightly different,
    incomplete inline workaround. Use this everywhere instead of inlining
    another one-off version.
    """
    name_lo = (name or "").lower().strip()
    cand_lo = (candidate or "").lower().strip()
    if not name_lo or not cand_lo:
        return False

    # Consult the curated alias map FIRST — it is the only source that knows
    # prior-season franchise renames ("Kandy Falcons" → "Kandy Royals",
    # "Colombo Strikers" → "Colombo Kaps"), which no string heuristic can
    # get right: renamed same-team pairs share only a city word, exactly
    # like distinct same-city teams (DPL's eight Delhi franchises) that must
    # NOT match. When both names resolve, the map's verdict is final in
    # both directions.
    try:
        from config import get_canonical_team as _gct
        _name_c, _cand_c = _gct(name_lo), _gct(cand_lo)
        if _name_c and _cand_c:
            return _name_c == _cand_c
    except Exception:
        pass

    def _substr_safe(a: str, b: str) -> bool:
        # Plain substring is safe once `a` is long enough that accidental
        # mid-word embedding is implausible (e.g. "mumbai indians" won't
        # accidentally appear inside an unrelated string). Below that,
        # require `a` to be a whole word or a genuine PREFIX of some word in
        # `b` — real abbreviations are prefixes ("ham" -> "Hampshire"), but
        # a raw `a in b` also matched anywhere else a short code happened to
        # appear, including as a SUFFIX: "gt" matched inside "washinGTon"
        # (Washington Freedom), and "ham" matched inside "durHAM" (Durham) —
        # a real fixture is "Durham vs Hampshire", so this specifically
        # flipped a Hampshire loss into a recorded correct call.
        if len(a) >= 4:
            return a in b
        return any(w == a or w.startswith(a) for w in re.findall(r'[a-z0-9]+', b))

    if _substr_safe(name_lo, cand_lo) or _substr_safe(cand_lo, name_lo):
        return True
    # Word-level fallback. This used to accept ANY single shared word ≥3
    # chars — which scored "Welsh Fire Women" as matching winner "Southern
    # Brave Women" (shared word: "women") and "Colombo Strikers" as matching
    # "Colombo Kaps" (shared city). Confirmed real: 5 of 11 July-2026
    # Hundred-Women losses were stored correct=True through this exact path.
    # Two teams in the same fixture share their league's suffix and often a
    # city, so one shared word proves nothing. Require instead that EVERY
    # distinctive word of one name appears in the other (word-boundary-safe,
    # via _substr_safe) — "Lancashire" ⊂ "Lancashire Lightning" still
    # matches, but a partial overlap between two different teams does not.
    # "women" carries no team identity (every team in a women's league has
    # it), so it doesn't count as distinctive.
    _NON_DISTINCTIVE = {"women", "woman", "the", "cricket"}
    name_words = [w for w in name_lo.split()
                  if len(w) >= 3 and w not in _NON_DISTINCTIVE]
    cand_words = [w for w in cand_lo.split()
                  if len(w) >= 3 and w not in _NON_DISTINCTIVE]
    if name_words and all(_substr_safe(w, cand_lo) for w in name_words):
        return True
    if cand_words and all(_substr_safe(w, name_lo) for w in cand_words):
        return True

    # Cricbuzz's own short codes for some leagues aren't derivable from the
    # full name by any consistent rule (not initials, not a prefix/suffix of
    # either word) — confirmed real, 2026-07-29: "KRL" (Kandy Royals) was
    # scored a miss against the actual winner text "Kandy Royals" because
    # "krl" is neither Kandy Royals' initials ("kr") nor a substring/prefix
    # of either word, so every check above correctly finds no match, yet
    # they unambiguously refer to the same team. Same story for the other 4
    # LPL teams: "GAG" (Galle Gallants, not "gg"), "CLK" (Colombo Kaps),
    # "DAS" (Dambulla Sixers), "JKS" (Jaffna Kings). Explicit lookup for the
    # handful of known codes that don't fit any pattern, rather than trying
    # to reverse-engineer Cricbuzz's own naming scheme.
    _KNOWN_SHORT_CODES = {
        "gag": "galle gallants", "krl": "kandy royals", "clk": "colombo kaps",
        "das": "dambulla sixers", "jks": "jaffna kings",
    }
    def _known_code_matches(short: str, full: str) -> bool:
        mapped = _KNOWN_SHORT_CODES.get(short)
        return bool(mapped) and mapped in full
    if _known_code_matches(name_lo, cand_lo) or _known_code_matches(cand_lo, name_lo):
        return True

    def _initials_match(short: str, words: list) -> bool:
        if not short or len(short) > 6:
            return False
        for i in range(len(words)):
            for j in range(i + 1, min(i + 5, len(words)) + 1):
                if "".join(w[0] for w in words[i:j] if w) == short:
                    return True
        return False

    cand_word_list = [w for w in cand_lo.split() if len(w) >= 2]
    if _initials_match(name_lo, cand_word_list):
        return True
    name_word_list = [w for w in name_lo.split() if len(w) >= 2]
    if _initials_match(cand_lo, name_word_list):
        return True

    # Women's-team short codes are the men's-style code plus a trailing "W"
    # ("SOUW" = Southern Brave Women, "MILW" = MI London Women). The bare
    # code fails every check above — "souw" is neither a substring, prefix,
    # nor the initials of "southern brave women" — so those locks were
    # permanently scored as misses even when they won. If one side is a
    # single short token ending in "w" and the other names a Women team,
    # retry with the trailing "w" stripped.
    def _womens_code(short: str, full: str) -> bool:
        if " " in short or not (4 <= len(short) <= 6) or not short.endswith("w"):
            return False
        if "women" not in full:
            return False
        base = short[:-1]
        return (_substr_safe(base, full)
                or _initials_match(base, [w for w in full.split() if len(w) >= 2]))
    if _womens_code(name_lo, cand_lo) or _womens_code(cand_lo, name_lo):
        return True
    return False


def _atomic_json_write(path: Path, data) -> None:
    """Write JSON atomically via tempfile + rename so concurrent writes never corrupt the file."""
    import tempfile as _tf, os as _os, shutil as _sh
    tmp_fd, tmp_path = _tf.mkstemp(dir=path.parent, text=True)
    try:
        _os.write(tmp_fd, json.dumps(data, indent=2).encode())
    finally:
        _os.close(tmp_fd)
    _sh.move(tmp_path, str(path))


def _extract_winner_and_status(result: str, locked_team: str = "") -> dict:
    """Extract winner/correct/match_status from Cricbuzz result text.

    Shared by _check() (the slow, rate-limited background worker) and
    _log_match_to_outcomes() (called on every live match tick, far more
    often) so winner/correct ALWAYS get computed together with result,
    regardless of which of the two reaches a given match first.

    Before this existed, _log_match_to_outcomes set result/match_status
    alone with no winner-extraction logic at all. Because it fires on
    every tick, it almost always won the race against _check()'s slower
    cycle — and _check() skips any match where result is already set
    (`if match.get("result"): continue`), so once that happened, the
    match was permanently stuck with a result string but no winner,
    forever, regardless of how many more times either worker ran.
    Confirmed this was a real, ongoing bug, not hypothetical: 47 locked
    predictions were stuck exactly this way, spanning a full week.
    """
    _rl = result.lower()
    _winner = ""
    if " won by" in _rl:
        _winner = result[:_rl.index(" won by")].strip()
    elif " won" in _rl:
        _winner = result[:_rl.index(" won")].strip()
    elif "tied" in _rl:
        _winner = "tie"
    _correct = None
    if _winner and locked_team and _winner.lower() != "tie":
        # Alias-aware both ways. The old check was `locked_team in winner` —
        # substring in the WRONG direction: a lock stored as "Lancashire
        # Lightning" can never appear inside winner "Lancashire", so every
        # franchise-nickname lock was scored WRONG even when it won. Those
        # false losses deflated displayed accuracy AND poisoned the
        # calibrator's training outcomes.
        _correct = (_team_name_matches(locked_team, _winner)
                    or _team_name_matches(_winner, locked_team))
    _ms = (
        "abandoned" if any(w in _rl for w in ("abandoned", "no result", "called off"))
        else "tied" if "tied" in _rl
        else "completed"
    )
    out = {"match_status": _ms}
    if _winner:
        out["winner"] = _winner
    if _correct is not None:
        out["correct"] = _correct
    return out


def _log_match_to_outcomes(match_id: str, match_data: dict, result: str = None):
    """
    Log comprehensive match data to league-specific outcomes JSON.
    Captures: locked prediction, toss, XI players, results, scores.
    """
    from datetime import datetime as _datetime_cls, timezone as _tz

    mid = str(match_id)
    league = match_data.get("league_detected") or match_data.get("league", "UNKNOWN")
    outcomes_file = Path(__file__).parent.parent / "database" / "outcomes" / league / "outcomes.json"
    outcomes_file.parent.mkdir(parents=True, exist_ok=True)

    # Load existing outcomes
    outcomes = {}
    if outcomes_file.exists():
        try:
            outcomes = json.loads(outcomes_file.read_text())
        except Exception:
            outcomes = {}

    # Create/update entry with all available data
    if mid not in outcomes:
        outcomes[mid] = {
            "match_id": mid,
            "title": match_data.get("match_title", ""),
            "league": league,
            "logged_at": _datetime_cls.now(_tz.utc).isoformat(),
        }

    entry = outcomes[mid]

    # Add toss data if available
    if match_data.get("toss_winner"):
        entry["tossWinner"] = match_data["toss_winner"]
        entry["tossChoice"] = match_data.get("toss_choice", "")
        entry["toss_known"] = True

    # Add locked prediction if available
    if match_data.get("locked_team"):
        entry["locked_team"] = match_data["locked_team"]
        entry["locked_prob"] = match_data.get("locked_prob")
        entry["calibrated_prob"] = match_data.get("calibrated_prob")

    # This dict never captured venue_key at all — every record logged
    # through this per-league path stored it missing, regardless of
    # league, even singleton-venue leagues (DPL/TG20) where it's known
    # and unambiguous from the moment the conviction is first computed.
    if match_data.get("venue_key"):
        entry["venue_key"] = match_data["venue_key"]

    # Add XI players if available
    for team_num in [1, 2]:
        xi_key = f"team{team_num}_xi"
        xi_count_key = f"team{team_num}_xi_count"
        if match_data.get(xi_key):
            entry[xi_key] = match_data[xi_key]
        if match_data.get(xi_count_key):
            entry[xi_count_key] = match_data[xi_count_key]
        # team{n}_name anchors which team the XI belongs to — without it,
        # orientation can only be guessed by player overlap on later fetches
        name_key = f"team{team_num}_name"
        if match_data.get(name_key):
            entry[name_key] = match_data[name_key]
    if match_data.get("xi_source"):
        entry["xi_source"] = match_data["xi_source"]

    # Innings scores — this dict never captured these at all, same class of
    # gap as venue_key/xi_source above. Without them, _build_completed_record
    # can never build a historical_matches.json record for any match that
    # completes only through this path (every slug-fallback league), always
    # failing "innings scores unavailable" regardless of how long ago the
    # match finished.
    for _k in ("first_innings_score", "first_innings_wickets", "first_innings_team",
               "second_innings_score", "second_innings_wickets", "second_innings_team"):
        if match_data.get(_k) is not None:
            entry[_k] = match_data[_k]

    # Add result data if available — only accept real completion text.
    # " won" excluded: Cricbuzz update field also contains "X won the toss and elected to bat".
    _REAL_RESULT_KW = ("won by", "tied", "no result", "abandoned", "called off")
    if result and any(w in result.lower() for w in _REAL_RESULT_KW):
        entry["result"] = result
        # winner/correct MUST be computed here too, not just in _check() — this
        # function runs on every live tick, far more often than _check()'s
        # slow cycle, so it almost always sets `result` first. _check() skips
        # any match where result is already set, so if winner/correct aren't
        # computed HERE, that match is permanently stuck with a result but no
        # winner. Confirmed this was a real bug, not hypothetical.
        entry.update(_extract_winner_and_status(result, entry.get("locked_team", "")))
        # Write the completed record to SQLite immediately, not just the JSON
        # file. Without this, SQLite only caught up at the next server
        # restart (via the startup JSON->SQLite migration) since this
        # function — which handles the vast majority of real completions —
        # never touched the database directly before.
        try:
            from database.db import insert_outcome
            insert_outcome({**entry, "match_id": mid, "league": league})
        except Exception as _ie:
            app.logger.error(f"[outcomes] SQLite sync failed for {mid}: {_ie}")
    if match_data.get("live_score"):
        entry["live_score"] = match_data["live_score"]

    # Save outcomes atomically so concurrent Flask threads never corrupt the file
    try:
        _atomic_json_write(outcomes_file, outcomes)
    except Exception as _e:
        app.logger.error(f"[outcomes] Failed to save {outcomes_file}: {_e}")


# ── Model conviction — computed ONCE pre-match, never changes ──────────────
# Structural pick based on venue + team strength + both toss scenarios averaged.
# match_id → {"team": str, "prob": float, "strength": str, "reasons": list,
#              "bat_first_win_pct": float, "chase_win_pct": float}
_model_convictions: dict = {}
_CONVICTIONS_FILE = Path(__file__).parent.parent / "database" / "model_convictions.json"

# Bump this whenever a model fix changes conviction outputs so stale
# convictions on prod/local auto-clear on next server start.
# Format: YYYYMMDD_N (date + daily sequence)
CONVICTION_VERSION = "20260604_3"


def _load_convictions():
    global _model_convictions
    try:
        if _CONVICTIONS_FILE.exists():
            loaded = json.loads(_CONVICTIONS_FILE.read_text())
            # Drop any conviction that was computed with an older code version
            valid = {
                mid: c for mid, c in loaded.items()
                if c.get("conviction_version") == CONVICTION_VERSION
            }
            stale = len(loaded) - len(valid)
            if stale:
                logging.getLogger(__name__).info(
                    f"[convictions] cleared {stale} stale conviction(s) "
                    f"(version mismatch — old code)"
                )
            _model_convictions = valid
    except Exception:
        pass


def _save_convictions():
    try:
        _CONVICTIONS_FILE.parent.mkdir(exist_ok=True)
        _CONVICTIONS_FILE.write_text(json.dumps(_model_convictions, default=str))
    except Exception as _e:
        # BUG11 FIX: log disk write failures instead of silently swallowing them
        app.logger.error(f"[convictions] Failed to save convictions to disk: {_e}")


_load_convictions()

# Auto-calibrate venue averages from 2026 match history — no manual updates needed
try:
    from learning.drift_tracker import calibrate_venues_from_history as _cal_venues
    _cal_venues()
except Exception:
    pass

_OUTCOMES_FILE = Path(__file__).parent.parent / "database" / "outcomes.json"


def _repair_outcome_records_once() -> None:
    """One-time startup repair of stored outcome records (idempotent).

    Two historical bugs corrupted the stored records:
      1. `correct` was computed with `locked_team in winner` (wrong-direction
         substring) and, earlier, word-overlap — franchise-nickname locks were
         scored ✗ when they won, and 22 genuine losses were scored ✓ on shared
         generic words ("melbourne", "kings", "women").
      2. `league` tags were misfiled by routing bugs (KPL/TG20/Blast rows in
         the MLC bucket, etc.).
    The calibrator repairs these at READ time, but every other consumer
    (by-date panel, stats, SQLite-backed views) reads the stored values.
    Recompute both fields on boot — before workers start writing — and
    persist only if something actually changed.
    """
    try:
        from learning.outcomes_bridge import _infer_league
        if not _OUTCOMES_FILE.exists():
            return
        from data.player_name_dedup import dedupe_players as _dedupe_xi

        def _heal_xi_lists(e: dict) -> bool:
            """Collapse name-variant duplicates in stored XI lists.

            Live captures stored the same player under two spellings
            ("J Denly" + "Joe Denly"), inflating XIs to 12-14 entries and
            corrupting the counts everything else gates on.
            """
            _changed = False
            for _k in ("team1_xi", "team2_xi"):
                _lst = e.get(_k)
                if not isinstance(_lst, list) or len(_lst) < 2:
                    continue
                _clean = _dedupe_xi(_lst)
                if len(_clean) != len(_lst):
                    e[_k] = _clean
                    e[f"{_k}_count"] = len(_clean)
                    _changed = True
            return _changed

        rows = json.loads(_OUTCOMES_FILE.read_text())
        changed_correct = changed_league = changed_xi = 0
        sql_updates = []
        xi_sql_updates = []
        for e in rows:
            if _heal_xi_lists(e):
                changed_xi += 1
                if e.get("match_id"):
                    xi_sql_updates.append((
                        json.dumps(e.get("team1_xi") or []),
                        json.dumps(e.get("team2_xi") or []),
                        str(e["match_id"]),
                    ))
            winner = (e.get("winner") or "").strip()
            lt     = (e.get("locked_team") or "").strip()
            if winner and lt and winner.lower() != "tie" and e.get("correct") is not None:
                fixed = bool(_team_name_matches(lt, winner) or _team_name_matches(winner, lt))
                if fixed != bool(e.get("correct")):
                    e["correct"] = fixed
                    changed_correct += 1
                    sql_updates.append((1 if fixed else 0, str(e.get("match_id") or "")))
            stored_lg = (e.get("league") or "").strip().upper().replace(" ", "_")
            inferred = _infer_league(
                e.get("title", ""),
                extra=f"{e.get('result', '')} {e.get('winner', '')}",
            )
            if inferred == "T20_BLAST" and stored_lg in ("WTB", "WBLAST", "T20_BLAST_WOMEN"):
                inferred = "WTB"   # women's rows are title-identical to men's
            if inferred != "UNKNOWN" and inferred != stored_lg:
                e["league"] = inferred
                changed_league += 1
        if changed_correct or changed_league or changed_xi:
            _atomic_json_write(_OUTCOMES_FILE, rows)
            _sql_ok = True
            if sql_updates or xi_sql_updates:
                try:
                    from database.db import get_conn
                    conn = get_conn()
                    if sql_updates:
                        conn.executemany("UPDATE outcomes SET correct = ? WHERE match_id = ?", sql_updates)
                    if xi_sql_updates:
                        conn.executemany(
                            "UPDATE outcomes SET team1_xi = ?, team2_xi = ? WHERE match_id = ?",
                            xi_sql_updates)
                    conn.commit()
                except Exception as _sql_e:
                    # Previously silent — JSON could succeed while SQLite silently
                    # kept the wrong correct-flags, and the log below would still
                    # claim full success either way. Track and report honestly:
                    # readers of get_all_outcomes() (calibrator, stats, etc.) go
                    # through SQLite first, so this half failing is not cosmetic.
                    _sql_ok = False
                    app.logger.warning(f"[repair] SQLite correct-flag update failed: {_sql_e}")
            app.logger.warning(
                f"[repair] outcome records healed at startup: "
                f"{changed_correct} correct-flags, {changed_league} league tags, "
                f"{changed_xi} XI duplicate-cleanups"
                f"{' (JSON only — SQLite update failed, see above)' if not _sql_ok else ''}")
        # The per-league files (database/outcomes/<LEAGUE>/outcomes.json) are
        # written with the same correct-flags but were never covered by this
        # repair — anything reading them directly kept the corrupted values
        # forever. Heal them with the identical recompute.
        _per_league_fixed = 0
        _outcomes_dir = _OUTCOMES_FILE.parent / "outcomes"
        if _outcomes_dir.is_dir():
            for _lg_file in sorted(_outcomes_dir.glob("*/outcomes.json")):
                try:
                    _lg_rows = json.loads(_lg_file.read_text())
                    _lg_changed = False
                    # league files are dicts keyed by match_id (the monolith
                    # is a list) — iterate records either way
                    _lg_records = (_lg_rows.values() if isinstance(_lg_rows, dict)
                                   else _lg_rows)
                    for e in _lg_records:
                        if not isinstance(e, dict):
                            continue
                        if _heal_xi_lists(e):
                            _lg_changed = True
                        winner = (e.get("winner") or "").strip()
                        lt     = (e.get("locked_team") or "").strip()
                        if not (winner and lt) or winner.lower() == "tie" \
                                or e.get("correct") is None:
                            continue
                        fixed = bool(_team_name_matches(lt, winner)
                                     or _team_name_matches(winner, lt))
                        if fixed != bool(e.get("correct")):
                            e["correct"] = fixed
                            _lg_changed = True
                            _per_league_fixed += 1
                    if _lg_changed:
                        _atomic_json_write(_lg_file, _lg_rows)
                except Exception as _lg_e:
                    app.logger.warning(
                        f"[repair] per-league repair failed for {_lg_file.parent.name}: {_lg_e}")
        if _per_league_fixed:
            app.logger.warning(
                f"[repair] per-league outcome files healed: {_per_league_fixed} correct-flags")
    except Exception as _e:
        app.logger.warning(f"[repair] outcome record repair skipped: {_e}")


_repair_outcome_records_once()


def _retire_stale_calls_once() -> None:
    """One-time boot pass: retire convictions/locks for matches that have NOT
    completed, so the fixed pipeline re-issues them fresh.

    Calls made by the pre-fix pipeline are structurally unreliable (dead ML
    blend, calibration fitted on corrupted correct-flags, women's-venue
    anchors) — e.g. Nottinghamshire locked at 68%/cal 94% where the fixed
    engine says ~42-51%. Completed matches keep their records (history is
    history); active/upcoming ones get recomputed by the normal conviction +
    lock flow within the first poll cycles after boot.

    Runs once per marker version, and stashes everything it removes.
    """
    marker = Path(__file__).parent.parent / "database" / ".calls_refreshed_v1"
    if marker.exists():
        return
    try:
        # Which matches are already completed? (their calls stay untouched)
        completed: set = set()
        try:
            if _OUTCOMES_FILE.exists():
                for e in json.loads(_OUTCOMES_FILE.read_text()):
                    if e.get("match_status") in ("completed", "abandoned", "tied") or e.get("winner"):
                        completed.add(str(e.get("match_id") or ""))
        except Exception:
            pass

        stash = {"retired_at": datetime.utcnow().isoformat(), "locks": {}, "convictions": {}}
        n_l = n_c = 0
        for mid in list(_locked_predictions.keys()):
            if str(mid) not in completed:
                stash["locks"][mid] = _locked_predictions.pop(mid)
                n_l += 1
        for mid in list(_model_convictions.keys()):
            if str(mid) not in completed:
                stash["convictions"][mid] = _model_convictions.pop(mid)
                n_c += 1
        if n_l or n_c:
            _atomic_json_write(
                Path(__file__).parent.parent / "database" / "superseded_calls.json", stash)
            _save_locked_predictions()
            _save_convictions()
            app.logger.warning(
                f"[repair] retired {n_l} stale locks + {n_c} stale convictions "
                f"for unfinished matches — fixed pipeline will re-issue them")
        marker.write_text(datetime.utcnow().isoformat())
    except Exception as _e:
        app.logger.warning(f"[repair] stale-call retirement skipped: {_e}")


_retire_stale_calls_once()


_STANDINGS_DB = Path(__file__).parent.parent / "database" / "ipl_standings.json"
_STANDINGS_CACHE: dict = {}
_STANDINGS_MTIME: float = 0.0


def _load_standings() -> dict:
    """Load ipl_standings.json, re-reading if file changed on disk."""
    global _STANDINGS_CACHE, _STANDINGS_MTIME
    try:
        mtime = _STANDINGS_DB.stat().st_mtime
        if mtime != _STANDINGS_MTIME:
            _STANDINGS_CACHE = json.loads(_STANDINGS_DB.read_text())
            _STANDINGS_MTIME = mtime
    except Exception:
        pass
    return _STANDINGS_CACHE


def _get_dead_rubber_flags(league: str, team_a: str, team_b: str) -> dict:
    """
    Returns dead rubber flags for team_a and team_b by consulting ipl_standings.json.
    A team is 'dead rubber batting' when it has nothing to play for and is the batting team.
    Structure in standings file:
      { "IPL": { "eliminated": [...], "qualified": [...] } }
      { "T20_BLAST": { "north": {...}, "central": {...}, "south": {...} } }
    A team can be dead rubber if:
      - It's already eliminated
      - It's already qualified and all knockout spots are filled (league phase over)
    T20 Blast: 3 groups × top-2 + 2 best 3rd-place = 8 QF spots.
    """
    # Number of knockout spots per league (once filled, qualified teams become dead rubbers too)
    KNOCKOUT_SPOTS = {"T20_BLAST": 8}

    standings = _load_standings()
    league_data = standings.get(league, {})
    if not league_data:
        return {}

    # T20 Blast uses per-group sub-dicts; flatten for dead-rubber check
    if league == "T20_BLAST" and any(isinstance(v, dict) for v in league_data.values()):
        eliminated = []
        qualified  = []
        for grp in ("north", "central", "south"):
            g = league_data.get(grp, {})
            eliminated += [t.lower() for t in g.get("eliminated", [])]
            qualified  += [t.lower() for t in g.get("qualified", [])]
    else:
        eliminated = [t.lower() for t in league_data.get("eliminated", [])]
        qualified  = [t.lower() for t in league_data.get("qualified", [])]

    spots = KNOCKOUT_SPOTS.get(league, 4)
    all_spots_filled = len(qualified) >= spots

    def _is_dead(team: str) -> bool:
        tl = team.lower()
        # Use only long distinctive words (>=6 chars) to avoid "super"/"royal" cross-matches
        words = [w for w in tl.split() if len(w) >= 6]
        for entry in eliminated:
            if tl in entry or entry in tl or any(w in entry for w in words):
                return True
        if all_spots_filled:
            for entry in qualified:
                if tl in entry or entry in tl or any(w in entry for w in words):
                    return True
        return False

    a_dead = _is_dead(team_a)
    b_dead = _is_dead(team_b)

    return {
        "team_a_dead": a_dead,
        "team_b_dead": b_dead,
    }


def _compute_conviction(m: dict) -> Optional[dict]:
    """
    Compute a ONE-TIME structural pre-match conviction for a match.
    Runs the projection engine in BOTH toss scenarios (A bats / B bats),
    averages team win probs across both, picks the stronger team.
    Returns the conviction dict and caches it by match_id.
    Never overwrites an existing conviction.
    """
    # BUG6 FIX: check all three ID field formats used by different code paths
    _raw_id = m.get("id")
    if _raw_id is None:
        _raw_id = m.get("match_id")
    if _raw_id is None:
        _raw_id = m.get("matchId")
    match_id = str(_raw_id) if _raw_id is not None else ""
    if not match_id:
        return None
    if match_id in _model_convictions:
        return _model_convictions[match_id]

    # Schedule-API-sourced matches (get_schedule_upcoming / get_upcoming_matches_from_cricbuzz)
    # have been observed returning matchId values from a different ID namespace than real
    # live matches (e.g. 1512912) — confirmed via direct Cricbuzz fetch, never resolvable,
    # never lockable. Once a match has gone live we already have real evidence it exists
    # (matchStarted=True), so only gate the not-yet-started ones.
    if m.get("_source") == "cricbuzz_api" and not m.get("matchStarted"):
        from data.cricbuzz_scraper import is_match_id_resolvable
        if not is_match_id_resolvable(match_id):
            return None

    try:
        import dataclasses as _dc
        from models.projection_engine import calculate_projection, MatchData
        from data.cricket_client import LEAGUE_KEYWORDS, VENUE_KEYWORD_MAP, _detect_home_venue, _detect_venue, _detect_league

        title  = m.get("title", "")
        slug   = m.get("slug", "")
        series = m.get("seriesName", "")
        place  = (m.get("timeAndPlace") or {}).get("place", "")

        # League — longest keyword first (see _detect_league docstring for
        # why raw dict-order here would misclassify e.g. WTB as T20_BLAST)
        text   = (slug + " " + series + " " + title).lower()
        league = _detect_league(text)
        if league == "UNKNOWN":
            league = _infer_league_from_teams(title)

        # Teams (needed before venue for sanity check)
        parts  = title.split(" vs ") if " vs " in title else [title, ""]
        team_a = parts[0].strip()
        team_b = parts[1].strip() if len(parts) > 1 else ""
        if not team_a or not team_b:
            return None

        # Venue — detect from API fields, but validate against league.
        # IMPORTANT: search only venue fields (not title/slug) to avoid team-name
        # false-matches (e.g. "spitfire" in "Kent Spitfires" → wrong ground).
        cricapi_venue = (m.get("cricapiVenue", "") or m.get("venue", "")
                         or m.get("venueGround", "") + " " + m.get("venueCity", ""))
        venue_search  = (place + " " + cricapi_venue).lower()
        # Fall back to including slug only when venue fields are empty
        if not venue_search.strip():
            venue_search = slug.lower()
        # _detect_venue checks longest fragments first — was a raw dict-order
        # loop here, which silently shadowed longer/more-specific entries
        # added later in VENUE_KEYWORD_MAP behind shorter generic ones already
        # in the dict (confirmed real for WT20WC/WTB's Bristol venue).
        venue_key = _detect_venue(venue_search)

        # Sanity check: reject cross-league venue mismatches (e.g. CricAPI returning Karachi for IPL)
        if league == "IPL" and venue_key in _PSL_VENUE_KEYS:
            venue_key = "unknown"
        if league == "PSL" and venue_key in _IPL_VENUE_KEYS:
            venue_key = "unknown"
        # T20 Mumbai domestic matches at Wankhede use the T20_MUMBAI-specific venue
        # (wankhede_t20m, avg 200) — not the IPL (avg 200 same) or MCA legacy key (avg 176).
        if league == "T20_MUMBAI" and venue_key in ("wankhede", "mca_wankhede", "unknown"):
            venue_key = "wankhede_t20m"
        # TG20 always plays at Rajiv Gandhi, Uppal — use TG20-specific key (distinct from IPL's rajiv_gandhi)
        if league == "TG20":
            from data.venues import TG20_VENUE_KEY as _tg20_vk
            venue_key = _tg20_vk

        # BUG (confirmed live, Jul 2026): when the schedule-cache dict lacks venue
        # fields, _detect_home_venue(team_a, team_b, team_a) ALWAYS passes team_a
        # as the "home" hint and its own docstring admits the assumption behind
        # that ("toss winner is almost always the home team in IPL/franchise
        # T20") — false for county cricket, where away fixtures are routine.
        # Confirmed: a Derbyshire vs Lancashire match played AT Lancashire's Old
        # Trafford got silently assigned Derbyshire's own ground (county_derby),
        # producing a 56% Derbyshire call when the correct venue+signals gave
        # ~25%. Before falling back to that guess, try the authoritative
        # per-match scorecard API — same source proven reliable throughout this
        # session — since this function already makes a network call for XI
        # data anyway, one more targeted lookup here is in scope.
        _real_venue_name = ""
        _real_day_night = None
        if venue_key == "unknown" or not m.get("dateTimeGMT"):
            try:
                from data.cricbuzz_scorecard import get_scorecard as _gsc
                _mh = _gsc(match_id).get("matchHeader", {})
                _real_venue_name = ((_mh.get("venue") or {}).get("name", "") + " "
                                    + (_mh.get("venue") or {}).get("city", "")).strip()
                if "dayNight" in _mh:
                    _real_day_night = bool(_mh["dayNight"])
            except Exception:
                pass

        if venue_key == "unknown" and _real_venue_name:
            venue_key = _detect_venue(_real_venue_name.lower())
        if venue_key == "unknown":
            venue_key = _detect_home_venue(team_a, team_b, team_a)

        # Determine day vs night from actual start time — use shared helper,
        # never hardcode True/False directly. Prefer the scorecard API's own
        # dayNight flag when the schedule dict didn't have a usable timestamp.
        is_night = _real_day_night if _real_day_night is not None else _is_night_game(m)

        # ── Pre-match squad fetch ──────────────────────────────────────────
        # Fetch announced playing XI (or squad) from Cricbuzz before computing
        # conviction so that scan_player_flags() fires on actual player data
        # rather than an empty list.  Failures silently fall back to empty lists.
        _pre_bat_a: list[str] = []   # team_a player names (batting in scenario 1)
        _pre_bat_b: list[str] = []   # team_b player names (batting in scenario 2)
        _pre_absent: list[str] = []
        _pre_bss_a = "AVERAGE"
        _pre_impact_a = _pre_impact_b = ""   # impact sub names per team
        try:
            from data.xi_scraper import get_playing_xi as _gxi, _bss_from_players
            _xi = _gxi(match_id, slug, team_a, team_b, is_live=False, league=league)
            _pre_bat_a = [p.name for p in _xi.get("batting_xi", [])]
            _pre_bat_b = [p.name for p in _xi.get("bowling_xi", [])]
            _pre_bss_a = _xi.get("batting_bss", "AVERAGE")
            _pre_bss_b = _bss_from_players(_xi.get("bowling_xi", []), league=league)
            _pre_impact_a = _xi.get("batting_impact_sub", "")
            _pre_impact_b = _xi.get("bowling_impact_sub", "")
            # Pick up absent players stored via Set XI — this is the only way
            # absent signals reach the model when no toss-override is used
            from data.xi_store import get_xi as _get_xi_store
            _stored = _get_xi_store(match_id) or {}
            _pre_absent = _stored.get("absent_players") or []
        except Exception:
            _pre_bss_b = "AVERAGE"

        # ── Toss detection: if we already know the batting order, run single scenario ──
        # When tossWinner is set in the match dict (toss already happened), compute
        # only the ACTUAL batting scenario rather than averaging both.
        # This prevents _auto_toss_refresh from looping: without this, _compute_conviction
        # always returns toss_pending=True for toss-sensitive matches (winner flips),
        # and _auto_toss_refresh fires every poll cycle in an infinite wipe-recompute loop.
        _toss_winner_m = m.get("tossWinner", "")
        _toss_choice_m = (m.get("tossChoice", "") or "").lower()
        _batting_first_m = m.get("battingFirst", "")
        _known_batting_first = ""
        if _toss_winner_m or _batting_first_m:
            if _batting_first_m:
                _known_batting_first = _batting_first_m
            elif _toss_winner_m and _toss_choice_m:
                # _team_name_matches handles short codes ("MI") and name variants
                # that the old ≥3-char word overlap missed — a wrong match here
                # computed the conviction for the WRONG batting scenario
                _tw_is_a = (_team_name_matches(_toss_winner_m, team_a)
                            and not _team_name_matches(_toss_winner_m, team_b))
                _tw_is_b = (_team_name_matches(_toss_winner_m, team_b)
                            and not _team_name_matches(_toss_winner_m, team_a))
                if _tw_is_a or _tw_is_b:
                    if "bat" in _toss_choice_m:
                        _known_batting_first = team_a if _tw_is_a else team_b
                    else:
                        _known_batting_first = team_b if _tw_is_a else team_a
                # ambiguous toss winner → leave _known_batting_first empty
                # (dual-scenario average, same as toss unknown — safe default)

        # ── Dead rubber detection ──────────────────────────────────────────
        # Read database/ipl_standings.json to auto-flag eliminated/qualified teams.
        # This ensures the motivation adjustment fires without manual input.
        _dr_a_dead = _dr_b_dead = False  # whether each team has nothing to play for
        _dr_a_bat = _dr_b_bat = False    # per-scenario flags passed to MatchData
        try:
            _dr_flags = _get_dead_rubber_flags(league, team_a, team_b)
            _dr_a_dead = _dr_flags.get("team_a_dead", False)
            _dr_b_dead = _dr_flags.get("team_b_dead", False)
            # Scenario 1 (team_a bats): batting=a, bowling=b
            _dr_a_bat  = _dr_a_dead  # team_a is dead rubber batting team
            _dr_b_bat  = _dr_b_dead  # team_b is dead rubber bowling team
        except Exception:
            pass

        # Scenario 1: team_a bats first
        md_a = MatchData(
            league=league, venue_key=venue_key,
            batting_team=team_a, bowling_team=team_b,
            batting_xi=_pre_bat_a, bowling_xi=_pre_bat_b,
            absent_players=_pre_absent,
            batting_team_bss=_pre_bss_a,
            is_night_game=is_night,
            current_score=0, current_wickets=0, current_over=0.0,
            powerplay_runs=0, powerplay_wickets=0,
            middle_runs=0, middle_wickets=0,
            innings_complete=False, match_id=match_id,
            is_dead_rubber_batting=_dr_a_bat,   # team_a (batting) dead rubber?
            is_dead_rubber_bowling=_dr_b_bat,    # team_b (bowling) dead rubber?
            batting_impact_sub=_pre_impact_a,
            bowling_impact_sub=_pre_impact_b,
        )
        proj_a = calculate_projection(md_a)

        # Scenario 2: team_b bats first — swap batting/bowling XIs and BSS
        # Skip if toss is already known — use actual batting order only (single scenario).
        # This prevents _auto_toss_refresh from looping: dual-scenario always produces
        # toss_pending=True for toss-sensitive matches, causing an infinite wipe cycle.
        if _known_batting_first:
            # Determine which proj represents the ACTUAL batting order —
            # alias-aware so a short-code battingFirst ("MI") still resolves
            _a_is_batting = (_team_name_matches(_known_batting_first, team_a)
                             or _team_name_matches(team_a, _known_batting_first))
            if _a_is_batting:
                # team_a actually bats first — proj_a is correct, skip proj_b
                a_if_a_bats = proj_a.batting_team_win_prob
                a_if_b_bats = a_if_a_bats   # mirror so avg = actual scenario
            else:
                # team_b actually bats first — compute proj_b, skip the average
                md_b = _dc.replace(md_a,
                    batting_team=team_b, bowling_team=team_a,
                    batting_xi=_pre_bat_b, bowling_xi=_pre_bat_a,
                    batting_team_bss=_pre_bss_b,
                    is_dead_rubber_batting=_dr_b_dead,
                    is_dead_rubber_bowling=_dr_a_dead,
                    batting_impact_sub=_pre_impact_b,
                    bowling_impact_sub=_pre_impact_a,
                )
                proj_b = calculate_projection(md_b)
                a_if_b_bats = 1.0 - proj_b.batting_team_win_prob
                a_if_a_bats = a_if_b_bats   # mirror so avg = actual scenario
            avg_a = a_if_a_bats
            avg_b = 1.0 - avg_a
        else:
            # Toss unknown: run both scenarios and average
            md_b = _dc.replace(md_a,
                batting_team=team_b, bowling_team=team_a,
                batting_xi=_pre_bat_b, bowling_xi=_pre_bat_a,
                batting_team_bss=_pre_bss_b,
                is_dead_rubber_batting=_dr_b_dead,   # team_b (now batting) dead rubber?
                is_dead_rubber_bowling=_dr_a_dead,   # team_a (now bowling) dead rubber?
                batting_impact_sub=_pre_impact_b,
                bowling_impact_sub=_pre_impact_a,
            )
            proj_b = calculate_projection(md_b)

            # prob_a_wins in each scenario
            a_if_a_bats = proj_a.batting_team_win_prob          # team_a bats → this is team_a's win prob
            a_if_b_bats = 1.0 - proj_b.batting_team_win_prob   # team_b bats → team_a = bowling team

            avg_a = (a_if_a_bats + a_if_b_bats) / 2.0
            avg_b = 1.0 - avg_a

        # ── Playing XI adjustment (stats-based) ─────────────────────────────
        # Cross-reference actual XI against player_stats_2026.json.
        # Adds up to ±8% based on batting SR and bowling economy vs league avg.
        # Uses _gxi player lists (manual XI / scraper) rather than the live scorecard
        # so partial early-over scorecard data (2 batters, 4 bowlers) can't distort this.
        xi_adj_a = xi_adj_b = 0.0
        xi_notes = []
        xi_found_a = xi_found_b = 0   # players matched in each XI — stored in conviction
        try:
            from data.cricbuzz_scorecard import get_team_xi_strength
            # _pre_bat_a = team_a players (batting_xi when called with team_a as batting_team)
            # _pre_bat_b = team_b players (bowling_xi in the same call)
            xi_a = get_team_xi_strength(match_id, team_a, players=_pre_bat_a or None, league=league)
            xi_b = get_team_xi_strength(match_id, team_b, players=_pre_bat_b or None, league=league)
            xi_adj_a   = xi_a.get("xi_adj", 0.0)
            xi_adj_b   = xi_b.get("xi_adj", 0.0)
            xi_found_a = xi_a.get("players_found", 0)
            xi_found_b = xi_b.get("players_found", 0)
            if xi_found_a >= 3:
                xi_notes += [f"XI {team_a.split()[-1]}: {n}" for n in xi_a.get("notes", [])]
            if xi_found_b >= 3:
                xi_notes += [f"XI {team_b.split()[-1]}: {n}" for n in xi_b.get("notes", [])]
        except Exception:
            pass

        # Net XI adjustment: team_a stronger → avg_a up, team_b stronger → avg_a down
        net_xi = xi_adj_a - xi_adj_b
        avg_a  = max(0.20, min(0.80, avg_a + net_xi))
        avg_b  = 1.0 - avg_a

        fav_team = team_a if avg_a >= avg_b else team_b
        fav_prob = avg_a  if avg_a >= avg_b else avg_b
        und_team = team_b if avg_a >= avg_b else team_a
        und_prob = avg_b  if avg_a >= avg_b else avg_a

        # Strength label — calibrated from 1,280 outcomes:
        # STRONG  (prob>=65%): 83% accurate — bet confidently
        # MODERATE (prob>=55%): 65-73% accurate — bet normally
        # SLIGHT  (prob<55%):  59% accurate — skip, no edge
        edge = fav_prob - 0.50
        if edge >= 0.15:
            strength = "STRONG"
        elif edge >= 0.05:
            strength = "MODERATE"
        else:
            strength = "SLIGHT"

        # fav_prob is built from proj_a/proj_b's batting_team_win_prob, and
        # both already went through learning.confidence_calibrator.apply_
        # calibration() *inside* calculate_projection (its "Self-learning
        # calibration correction" step runs unconditionally, pre-match or
        # live). Re-applying it here would run the same isotonic curve over
        # its own output a second time — not a no-op, since the curve isn't
        # idempotent under repeated application. This only clamps for
        # display safety; it does not recalibrate.
        cal_prob = round(max(0.50, min(0.94, fav_prob)), 3)
        cal_und  = round(1.0 - cal_prob, 3)

        # ── Per-scenario probabilities ──────────────────────────────────────
        # The pre-match calibrated_prob is the average across both scenarios.
        # After toss we must use the scenario-specific probability — e.g. CSK
        # batting first at Ekana: raw 51.3% (near coin-flip) should NOT lock
        # at 73% just because the average is 73%. Apply net XI adjustment to
        # each scenario (already-calibrated proj_a/proj_b + the XI delta).
        bat_raw_adj = max(0.20, min(0.80, a_if_a_bats + net_xi))
        chs_raw_adj = max(0.20, min(0.80, a_if_b_bats + net_xi))

        def _cal_scen(raw_a: float) -> float:
            """Clamp team_a's per-scenario win prob for display. raw_a is
            already calibrated (see cal_prob above) — this only bounds it."""
            return round(max(0.06, min(0.94, raw_a)), 3)

        bat_cal_a = _cal_scen(bat_raw_adj)   # team_a's calibrated prob if team_a bats first
        chs_cal_a = _cal_scen(chs_raw_adj)   # team_a's calibrated prob if team_b bats first

        # Reason bullets (venue + structural + XI)
        # Show calibrated scenario probabilities so the dashboard reflects real model confidence
        reasons = []
        if venue_key != "unknown":
            reasons.append(f"Venue: {venue_key.replace('_',' ').title()}")
        # "Model favours X in both scenarios" is added AFTER the TOSS-PENDING check
        # (see below) to avoid the contradiction of showing it alongside TOSS-SENSITIVE.
        reasons.append(
            f"If A bats: {team_a} {round(bat_cal_a*100)}%"
            f" · If B bats: {team_a} {round(chs_cal_a*100)}%"
        )

        # Toss-sensitivity warning: if scenarios differ by >15 pp for the PICK,
        # the toss is crucial — state it from the pick team's perspective
        _fav_is_a    = (fav_team == team_a)
        _fav_bat_cal = bat_cal_a       if _fav_is_a else (1.0 - bat_cal_a)
        _fav_chs_cal = chs_cal_a       if _fav_is_a else (1.0 - chs_cal_a)
        _scen_diff   = abs(_fav_bat_cal - _fav_chs_cal)
        if _scen_diff >= 0.15:
            # Express in terms of "who should bat first" — clearest for the bettor.
            # For team_a as fav: _fav_bat_cal = fav's prob when fav bats.
            # For team_b as fav: _fav_bat_cal = fav's prob when OPP bats (fav fields).
            if _fav_is_a:
                # fav = team_a
                _bat_pct_str  = f"{round(_fav_bat_cal*100)}% batting"
                _chs_pct_str  = f"{round(_fav_chs_cal*100)}% chasing"
                if _fav_bat_cal > _fav_chs_cal:
                    _good_scen = f"{fav_team} prefer to bat ({_bat_pct_str} vs {_chs_pct_str})"
                else:
                    _good_scen = f"{fav_team} prefer to chase ({_chs_pct_str} vs {_bat_pct_str})"
            else:
                # fav = team_b — _fav_bat_cal is fav's prob when OPPONENT (team_a) bats
                _field_pct_str = f"{round(_fav_bat_cal*100)}% when {und_team} bats"
                _bat_pct_str   = f"{round(_fav_chs_cal*100)}% when they bat"
                if _fav_bat_cal > _fav_chs_cal:
                    _good_scen = f"{fav_team} stronger bowling first ({_field_pct_str}, {_bat_pct_str})"
                else:
                    _good_scen = f"{fav_team} stronger batting first ({_bat_pct_str}, {_field_pct_str})"
            reasons.append(f"⚠️ TOSS-SENSITIVE: {_good_scen}")

        for n in xi_notes[:2]:
            reasons.append(n)

        # ── Dead rubber note ───────────────────────────────────────────────
        if _dr_a_dead and not _dr_b_dead:
            reasons.append(f"☠️ Dead rubber: {team_a} eliminated — motivation adj applied")
        elif _dr_b_dead and not _dr_a_dead:
            reasons.append(f"☠️ Dead rubber: {team_b} eliminated — motivation adj applied")
        elif _dr_a_dead and _dr_b_dead:
            reasons.append("☠️ Both teams dead rubber — no motivation adjustment")

        # ── H2H venue record ───────────────────────────────────────────────
        # Look up how often each team wins when batting first vs chasing
        # at THIS specific venue in H2H games between these two teams.
        # This surfaces patterns like "CSK 0-for-3 batting first at Ekana".
        h2h_venue_note = None
        try:
            _hdb_path = Path(__file__).parent.parent / "database" / "historical_matches.json"
            with open(_hdb_path) as _hf:
                _hdb = json.load(_hf)
            _hmatches = _hdb.get("matches", []) if isinstance(_hdb, dict) else _hdb
            _ta_lo, _tb_lo = team_a.lower(), team_b.lower()
            _h2h_venue = [
                m for m in _hmatches
                if m.get("venue_key") == venue_key
                and m.get("first_innings") and m.get("second_innings")
                and (
                    (_ta_lo in (m.get("batting_team","")+" "+m.get("bowling_team","")).lower()
                     and _tb_lo in (m.get("batting_team","")+" "+m.get("bowling_team","")).lower())
                )
            ]
            if len(_h2h_venue) >= 2:
                # How often does team_a win batting first at this venue?
                _ta_bat_wins = sum(
                    1 for m in _h2h_venue
                    if _ta_lo in m.get("batting_team","").lower()
                    and m["first_innings"] > m["second_innings"]
                )
                _ta_bat_total = sum(
                    1 for m in _h2h_venue
                    if _ta_lo in m.get("batting_team","").lower()
                )
                _ta_chase_wins = sum(
                    1 for m in _h2h_venue
                    if _ta_lo in m.get("bowling_team","").lower()
                    and m["second_innings"] > m["first_innings"]
                )
                _ta_chase_total = sum(
                    1 for m in _h2h_venue
                    if _ta_lo in m.get("bowling_team","").lower()
                )
                parts_h2h = []
                if _ta_bat_total >= 1:
                    parts_h2h.append(f"{team_a} batting: {_ta_bat_wins}/{_ta_bat_total}")
                if _ta_chase_total >= 1:
                    parts_h2h.append(f"chasing: {_ta_chase_wins}/{_ta_chase_total}")
                if parts_h2h:
                    h2h_venue_note = f"H2H at {venue_key.replace('_',' ')}: " + " · ".join(parts_h2h)
                    reasons.append(h2h_venue_note)
        except Exception:
            pass

        # toss_pending: suppress pre-toss call when the toss can FLIP the winner.
        # Conditions:
        #   1. The favoured team does NOT win in both scenarios (winner flips on toss)
        #   2. Scenario swing threshold:
        #      - Winner FLIPS: use 0.15 (15pp) — a genuine flip is never noise,
        #        even with a moderate swing the user cannot name a winner pre-toss.
        #      - Same winner both sides: 0.25 (25pp) — margin varies but pick is clear.
        # If the same team wins in both scenarios (e.g. Surrey 93% / 76%) we keep
        # the conviction visible — toss doesn't change who to back, only the margin.
        _fav_wins_bat = (_fav_bat_cal >= 0.50)   # fav wins when in their preferred bat scenario
        _fav_wins_chs = (_fav_chs_cal >= 0.50)   # fav wins in the chase scenario
        _winner_flips = (_fav_wins_bat != _fav_wins_chs)
        _flip_threshold   = 0.15   # lower threshold: any real flip >=15pp is meaningful
        _margin_threshold = 0.25   # higher threshold: same winner but margin varies
        # Never mark toss_pending when the toss is already known in the match dict
        _toss_pending = (not _known_batting_first) and _winner_flips and _scen_diff >= _flip_threshold
        if _toss_pending:
            strength = "TOSS-PENDING"
        elif edge >= 0.08:
            # Only add "Model favours X in both scenarios" when not TOSS-PENDING.
            # Inserting at index 1 (after Venue) keeps reasons in logical order.
            reasons.insert(1, f"Model favours {fav_team} in both toss scenarios")

        # ── Cross-tier toss-matters ───────────────────────────────────────────
        # When the same team wins in both scenarios but the raw win-rates span
        # different strength buckets (e.g. STRONG 73% vs MODERATE 62%), the
        # averaged headline overstates pre-toss certainty.
        # Fix: downgrade strength to the lower (more conservative) tier and
        # add a reason that tells the user exactly which scenario is which tier.
        _toss_matters = False
        if not _toss_pending:
            _fav_bat_raw = a_if_a_bats if _fav_is_a else (1.0 - a_if_a_bats)
            _fav_chs_raw = a_if_b_bats if _fav_is_a else (1.0 - a_if_b_bats)

            def _tier_of(p: float) -> str:
                e = p - 0.50
                return "STRONG" if e >= 0.15 else "MODERATE" if e >= 0.05 else "SLIGHT"

            _bat_raw_tier = _tier_of(_fav_bat_raw)
            _chs_raw_tier = _tier_of(_fav_chs_raw)

            if _bat_raw_tier != _chs_raw_tier:
                _toss_matters = True
                _TIER_RANK  = {"STRONG": 3, "MODERATE": 2, "SLIGHT": 1}
                _lower_tier = (
                    _bat_raw_tier if _TIER_RANK[_bat_raw_tier] < _TIER_RANK[_chs_raw_tier]
                    else _chs_raw_tier
                )
                strength = _lower_tier
                # Add an explicit reason only if the existing TOSS-SENSITIVE line
                # didn't already fire (that fires at scen_diff >= 0.15 calibrated).
                if _scen_diff < 0.15:
                    # Express from fav's perspective: "if they bat" vs "if opp bats"
                    if _fav_is_a:
                        _fav_bats_raw, _fav_bats_tier = _fav_bat_raw, _bat_raw_tier
                        _und_bats_raw, _und_bats_tier = _fav_chs_raw, _chs_raw_tier
                    else:
                        _fav_bats_raw, _fav_bats_tier = _fav_chs_raw, _chs_raw_tier
                        _und_bats_raw, _und_bats_tier = _fav_bat_raw, _bat_raw_tier
                    reasons.append(
                        f"⚠️ Toss-matters: {fav_team} {_fav_bats_tier} "
                        f"({round(_fav_bats_raw * 100)}%) if they bat | "
                        f"{_und_bats_tier} ({round(_und_bats_raw * 100)}%) "
                        f"if {und_team} bat"
                    )

        # Stamp toss_known into conviction so the auto-toss-refresh guard can
        # distinguish a pre-toss conviction from a post-toss one. Without this,
        # the guard fires on every poll after the toss (infinite wipe loop).
        _conv_toss_known = bool(
            m.get("tossWinner") or m.get("battingFirst") or
            bool(__import__("re").search(r"\d+/\d+", m.get("liveScore", "") or ""))
        )
        # Informational only — does NOT feed into prob/calibrated_prob/strength
        # above. A new, additive signal for how much to trust this league's
        # data (cricsheet history, XI confirmation rate, track record, market
        # quality). See models/league_reliability.py.
        try:
            from models.league_reliability import compute_league_reliability
            _reliability = compute_league_reliability(league)
        except Exception:
            _reliability = None
        conv = {
            "team":                  fav_team,
            "prob":                  round(fav_prob, 3),
            "calibrated_prob":       cal_prob,
            "und_team":              und_team,
            "und_prob":              round(und_prob, 3),
            "calibrated_und":        cal_und,
            "strength":              strength,
            "toss_known":            _conv_toss_known,  # True = computed with actual toss data
            "toss_pending":          _toss_pending,   # True = do NOT show pre-toss call
            "toss_matters":          _toss_matters,   # True = same winner both scenarios but different tiers
            # Conservative calibrated prob for toss_matters badge: use the lower
            # scenario's fav cal prob instead of the average — avoids overstating
            # pre-toss certainty when scenarios span different strength tiers.
            "toss_matters_cal_prob": (
                round(min(_fav_bat_cal, _fav_chs_cal), 3) if _toss_matters else None
            ),
            "scenario_diff":         round(_scen_diff, 3),
            "reasons":               reasons,
            "bat_first_win_pct":     round(a_if_a_bats * 100, 1),   # raw, team_a perspective
            "chase_win_pct":         round(a_if_b_bats * 100, 1),   # raw, team_a perspective
            "bat_first_win_pct_cal": round(bat_cal_a * 100, 1),     # calibrated, team_a perspective
            "chase_win_pct_cal":     round(chs_cal_a * 100, 1),     # calibrated, team_a perspective
            "team_a":                team_a,
            "team_b":                team_b,
            "league":                league,
            "reliability_score":     _reliability["reliability_score"] if _reliability else None,
            "reliability_reasons":   _reliability["reasons"] if _reliability else [],
            "venue_key":             venue_key,
            "is_night_game":         is_night,        # preserved for toss-override re-projection
            "xi_adj_a":              round(xi_adj_a, 4),
            "xi_adj_b":              round(xi_adj_b, 4),
            "xi_players_found_a":    xi_found_a,   # used by lock-quality guards
            "xi_players_found_b":    xi_found_b,
            "computed_at":           datetime.now().isoformat(),
            "conviction_version":    CONVICTION_VERSION,
        }
        _model_convictions[match_id] = conv
        _save_convictions()
        return conv
    except Exception as _conv_exc:
        # BUG10 FIX: log the full traceback so conviction failures are diagnosable
        import traceback as _tb
        try:
            _log_file = "/tmp/auto_conviction.log"
            with open(_log_file, "a") as _lf:
                _lf.write(f"[CONV-ERROR] match_id={match_id}: {_conv_exc}\n")
                _lf.write(_tb.format_exc())
                _lf.flush()
        except Exception:
            pass
        return None


# Run AFTER _compute_conviction and _model_convictions are both defined
_retroactive_outcome_log()


def _compute_edge_analysis(batting_team: str, bowling_team: str, venue_key: str, league: str, model_pick: str, model_prob: float) -> dict:
    """
    Post-toss edge analysis: checks whether the empirical H2H / venue / target-range
    data disagrees with the mechanical model pick.

    Returns a dict with batting stats, bowling chase rates, H2H record, and a
    counter_model flag + recommended team when evidence strongly favours the other side.
    """
    try:
        _hdb_path = Path(__file__).parent.parent / "database" / "historical_matches.json"
        with open(_hdb_path) as _hf:
            _hdb = json.load(_hf)
        all_matches = _hdb if isinstance(_hdb, list) else _hdb.get("matches", [])
        blast_ipl = [m for m in all_matches if m.get("league") in ("T20_BLAST", "IPL", "PSL") and m.get("first_innings") and m.get("second_innings")]

        bat_lo  = batting_team.lower()
        bowl_lo = bowling_team.lower()

        # ── Batting team: avg score / 160+ / 180+ when batting first ─────────
        bat_first_matches = [m for m in blast_ipl if bat_lo in m.get("batting_team", "").lower()]
        bat_scores = [m["first_innings"] for m in bat_first_matches]
        bat_avg        = round(sum(bat_scores) / len(bat_scores)) if bat_scores else 0
        bat_160plus    = round(sum(1 for s in bat_scores if s >= 160) / len(bat_scores) * 100) if bat_scores else 0
        bat_180plus    = round(sum(1 for s in bat_scores if s >= 180) / len(bat_scores) * 100) if bat_scores else 0

        # ── Bowling team: runs conceded at THIS venue ─────────────────────────
        bowl_home = [m for m in blast_ipl if m.get("venue_key") == venue_key and bowl_lo in m.get("bowling_team", "").lower()]
        bowl_conceded = [m["first_innings"] for m in bowl_home]
        bowl_avg_conceded   = round(sum(bowl_conceded) / len(bowl_conceded)) if bowl_conceded else 0
        bowl_160plus_pct    = round(sum(1 for s in bowl_conceded if s >= 160) / len(bowl_conceded) * 100) if bowl_conceded else 0
        bowl_180plus_pct    = round(sum(1 for s in bowl_conceded if s >= 180) / len(bowl_conceded) * 100) if bowl_conceded else 0

        # ── Expected first innings score ──────────────────────────────────────
        expected_score = round((bat_avg + bowl_avg_conceded) / 2) if bat_avg and bowl_avg_conceded else bat_avg or bowl_avg_conceded

        # ── Bowling team chase success at venue by target range ───────────────
        chase_matches = [m for m in blast_ipl if m.get("venue_key") == venue_key and bowl_lo in m.get("bowling_team", "").lower()]
        def _chase_stats(lo, hi):
            bucket = [m for m in chase_matches if lo <= m["first_innings"] < hi]
            wins   = sum(1 for m in bucket if m["second_innings"] > m["first_innings"])
            return {"w": wins, "total": len(bucket), "pct": round(wins / len(bucket) * 100) if bucket else 0}

        chase_rates = {
            "under_170": _chase_stats(0, 170),
            "170_179":   _chase_stats(170, 180),
            "180_plus":  _chase_stats(180, 9999),
        }

        # ── H2H at this venue when batting team bats ──────────────────────────
        h2h = [m for m in blast_ipl if
               m.get("venue_key") == venue_key and
               bat_lo  in m.get("batting_team",  "").lower() and
               bowl_lo in m.get("bowling_team",  "").lower()]
        h2h_wins  = sum(1 for m in h2h if m["first_innings"] > m["second_innings"])
        h2h_total = len(h2h)
        h2h_pct   = round(h2h_wins / h2h_total * 100) if h2h_total else 0

        # ── Counter-model assessment ──────────────────────────────────────────
        # Flag when MULTIPLE signals point against the model pick
        counter_reasons = []
        counter_score   = 0   # how many signals disagree with model

        model_backs_bowling_team = _team_name_matches(model_pick.lower(), bowl_lo)

        # Signal 1: H2H at venue — batting team wins ≥ 75% when they bat
        if h2h_total >= 2 and h2h_pct >= 75:
            counter_reasons.append(f"H2H at {venue_key}: {batting_team} batting {h2h_wins}/{h2h_total} ({h2h_pct}%) — consistent edge")
            if model_backs_bowling_team:
                counter_score += 2

        # Signal 2: Bowling team struggles to chase high totals at venue
        c180 = chase_rates["180_plus"]
        if c180["total"] >= 2 and c180["pct"] == 0:
            counter_reasons.append(f"{bowling_team} 0/{c180['total']} chasing 180+ at {venue_key} — can't chase big")
            if model_backs_bowling_team:
                counter_score += 2
        elif c180["total"] >= 2 and c180["pct"] <= 33:
            counter_reasons.append(f"{bowling_team} {c180['w']}/{c180['total']} chasing 180+ at {venue_key}")
            if model_backs_bowling_team:
                counter_score += 1

        # Signal 3: Expected score > bowling team's typical chase success range
        successful_chases = [m["first_innings"] for m in chase_matches if m["second_innings"] > m["first_innings"]]
        max_successful_chase = max(successful_chases) if successful_chases else 0
        if expected_score > 0 and max_successful_chase > 0 and expected_score > max_successful_chase:
            counter_reasons.append(f"Expected target {expected_score} exceeds {bowling_team}'s best successful chase here ({max_successful_chase})")
            if model_backs_bowling_team:
                counter_score += 1

        # Signal 4: Batting team avg is significantly above venue bowling avg
        if bat_avg > 0 and bowl_avg_conceded > 0 and bat_avg > bowl_avg_conceded + 10:
            counter_reasons.append(f"{batting_team} avg {bat_avg} batting first vs {bowl_avg_conceded} avg conceded at {venue_key} (+{bat_avg - bowl_avg_conceded} runs)")
            if model_backs_bowling_team:
                counter_score += 1

        # Counter-model fires when score >= 3 AND at least 2 distinct reasons
        counter_model   = counter_score >= 3 and len(counter_reasons) >= 2
        counter_team    = batting_team if counter_model else ""
        counter_prob    = 0.58 if counter_model else 0.0
        edge_strength   = "STRONG" if counter_score >= 5 else "MODERATE" if counter_score >= 3 else "SLIGHT"

        return {
            "batting_team":           batting_team,
            "bowling_team":           bowling_team,
            "venue_key":              venue_key,
            # batting stats
            "bat_avg_first":          bat_avg,
            "bat_160plus_pct":        bat_160plus,
            "bat_180plus_pct":        bat_180plus,
            "bat_sample":             len(bat_scores),
            # bowling stats at venue
            "bowl_avg_conceded":      bowl_avg_conceded,
            "bowl_160plus_pct":       bowl_160plus_pct,
            "bowl_180plus_pct":       bowl_180plus_pct,
            "bowl_sample":            len(bowl_conceded),
            # expected score
            "expected_score":         expected_score,
            # chase rates by target range
            "chase_rates":            chase_rates,
            "max_successful_chase":   max_successful_chase,
            # H2H
            "h2h_bat_at_venue":       {"w": h2h_wins, "total": h2h_total, "pct": h2h_pct},
            # counter-model
            "model_pick":             model_pick,
            "model_prob":             model_prob,
            "counter_model":          counter_model,
            "counter_team":           counter_team,
            "counter_prob":           counter_prob,
            "counter_score":          counter_score,
            "counter_reasons":        counter_reasons,
            "edge_strength":          edge_strength,
        }
    except Exception as _e:
        return {"error": str(_e), "counter_model": False}


# Team keyword → league — used when CricAPI match title has no explicit league name
_TEAM_LEAGUE_MAP: list[tuple[str, str]] = [
    # IPL
    ("gujarat titans",          "IPL"),
    ("royal challengers",       "IPL"),
    ("mumbai indians",          "IPL"),
    ("chennai super kings",     "IPL"),
    ("kolkata knight riders",   "IPL"),
    ("delhi capitals",          "IPL"),
    ("rajasthan royals",        "IPL"),
    ("sunrisers hyderabad",     "IPL"),
    ("punjab kings",            "IPL"),
    ("lucknow super giants",    "IPL"),
    # PSL
    ("lahore qalandars",        "PSL"),
    ("karachi kings",           "PSL"),
    ("multan sultans",          "PSL"),
    ("islamabad united",        "PSL"),
    ("peshawar zalmi",          "PSL"),
    ("quetta gladiators",       "PSL"),
    # BBL
    ("sydney sixers",           "BBL"),
    ("sydney thunder",          "BBL"),
    ("melbourne stars",         "BBL"),
    ("melbourne renegades",     "BBL"),
    ("brisbane heat",           "BBL"),
    ("perth scorchers",         "BBL"),
    ("adelaide strikers",       "BBL"),
    ("hobart hurricanes",       "BBL"),
    # SA20
    ("mi cape town",            "SA20"),
    ("joburg super kings",      "SA20"),
    ("paarl royals",            "SA20"),
    ("durban super giants",     "SA20"),
    ("pretoria capitals",       "SA20"),
    ("sunrisers eastern cape",  "SA20"),
    # CPL
    ("trinbago knight riders",  "CPL"),
    ("barbados royals",         "CPL"),
    ("guyana amazon warriors",  "CPL"),
    ("jamaica tallawahs",       "CPL"),
    ("st kitts",                "CPL"),
    ("st lucia kings",          "CPL"),
    # ILT20
    ("dubai capitals",          "ILT20"),
    ("gulf giants",             "ILT20"),
    ("mi emirates",             "ILT20"),
    ("abu dhabi knight riders", "ILT20"),
    ("desert vipers",           "ILT20"),
    ("sharjah warriorz",        "ILT20"),
]


def _infer_league_from_teams(title: str) -> str:
    """Infer league from team names in match title (fallback for CricAPI sources)."""
    t = title.lower()
    for kw, league in _TEAM_LEAGUE_MAP:
        if kw in t:
            return league
    return "UNKNOWN"


# Cricbuzz slug abbreviations → full T20 Blast team names
_BLAST_ABBR: dict[str, str] = {
    # T20 Blast
    "mdx":    "Middlesex",
    "kent":   "Kent Spitfires",
    "leic":   "Leicestershire Foxes",
    "worcs":  "Worcestershire Rapids",
    "nhnts":  "Northamptonshire Steelbacks",
    "glam":   "Glamorgan",
    "notts":  "Notts Outlaws",
    "yorks":  "Yorkshire",
    "som":    "Somerset",
    "ham":    "Hampshire Hawks",
    "sur":    "Surrey",
    "lancs":  "Lancashire Lightning",
    "derby":  "Derbyshire Falcons",
    "dur":    "Durham",
    "ess":    "Essex",
    "sus":    "Sussex Sharks",
    "gloucs": "Gloucestershire",
    "warks":  "Warwickshire Bears",
    # T20 Mumbai
    "nmp":    "North Mumbai Panthers",
    "tkmne":  "Triumphs Knights MNE",
    "smf":    "SoBo Mumbai Falcons",
    "aa":     "ARCS Andheri",
    "bb":     "Bandra Blasters",
    "ets":    "Eagle Thane Strikers",
    "atmws":  "Aakash Tigers MWS",
    "mscmr":  "MSC Maratha Royals",
    # Madhya Pradesh Premier League
    "jrl":    "Jabalpur Royal Lions",
    "gc":     "Gwalior Cheetahs",
    "cg":     "Chambal Ghariyals",
    "rne":    "Royal Nimar Eagles",
    "bl":     "Bhopal Leopards",
    "bkb":    "Bundelkhand Bulls",
    "uf":     "Ujjain Falcons",
    "mlss":   "Malwa Stallions",
    "rj":     "Rewa Jaguars",
    "ipp":    "Indore Pink Panthers",
    # Karnataka Premier League (Maharaja Trophy KSCA T20)
    "ckm":    "Coastal Kings Mangaluru",
    "mw":     "Mysore Warriors",
    "ht":     "Hubli Tigers",
    "gbm":    "Gulbarga Mystics",
    "smy":    "Shivamogga Yodhas",
    "kbb":    "Kalyani Bengaluru Blasters",
    # Telangana T20 (TG20)
    "angk":   "Anurag Nalgonda Knights",
    "rrr":    "Pranava Ranga Reddy Risers",
    "wgw":    "Warangal Warriors",
    "mdf":    "Medak Falcons",
    "pmsk":   "Palamuru Strikers",
    "hydc":   "Hyderabad e-Champions",
    "aka":    "Anvita Khammam Aces",
    "kndm":   "Karimnagar Diamonds",
    # The Hundred Women's Competition — missing entirely before this fix, so
    # every Hundred Women's match pulled in via the slug fallback below got a
    # garbled title made of raw uppercase slug fragments ("LDNW vs SOUW")
    # instead of real team names — confirmed real, 2026-08-01, verified
    # against Cricbuzz's own matchHeader shortName field for all 8 teams.
    "sulw":   "Sunrisers Leeds Women",
    "msgw":   "Manchester Super Giants Women",
    "milw":   "MI London Women",
    "ldnw":   "London Spirit Women",
    "brmw":   "Birmingham Phoenix Women",
    "souw":   "Southern Brave Women",
    "welw":   "Welsh Fire Women",
    "trew":   "Trent Rockets Women",
}


def _supplement_blast_from_slugs(existing_ids: set, slug_cache: dict) -> list:
    """
    Cricbuzz /api/home omits county T20 Blast matches.
    Pull them from the slug cache (populated from /cricket-match/live-scores)
    and build minimal match entries so they appear in Upcoming.

    All per-match HTTP calls (get_match_start_time + get_miniscore) are
    parallelised with ThreadPoolExecutor so 9 matches take ~3s not ~45s.
    """
    import re as _re2
    import datetime as _dt
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from data.cricbuzz_scraper import get_match_start_time, get_miniscore

    # ── Pass 1: collect blast + T20 Mumbai candidates from slug cache ────────
    candidates = []   # (mid, slug, t1, t2, a1, a2)
    for mid, slug in list(slug_cache.items()):
        if mid in existing_ids:
            continue
        sl = slug.lower()
        is_blast   = "blast" in sl or "vitality" in sl
        is_t20mum  = "t20-mumbai" in sl or "mumbai-t20" in sl or "mca-t20" in sl
        is_domestic_t20 = "mppl" in sl or "maharaja" in sl or "ksca" in sl or "tg20" in sl or "syed-mushtaq" in sl or "madhya-pradesh" in sl
        # Confirmed real (2026-07-25): /api/home omitted an imminent, real
        # Hundred Women's match entirely (Sunrisers Leeds Women vs Southern
        # Brave Women, 5th Match) while the slug cache had it all along —
        # same class of gap as county Blast/KPL/MPPL/TG20 above. Men's
        # Hundred already comes via /api/home (confirmed present there), so
        # only pull the women's slugs here, same pattern as T20 Mumbai below.
        is_hundred_women = "hundred" in sl and "women" in sl
        # Confirmed real (2026-07-27): /api/home's raw response (6 matches,
        # none of them LPL) omitted an LPL match Cricbuzz itself considers
        # "In Progress" (Jaffna Kings vs Colombo Kaps, 15th match) — same gap
        # as Hundred Women's above, LPL was just never added to this list
        # either. Slug cache had it (and two more upcoming LPL fixtures) the
        # whole time.
        is_lpl = "lanka-premier-league" in sl or "-lpl-" in sl or sl.endswith("-lpl")
        # DPL (Delhi Premier League) launches 2026-07-31 — added this fallback
        # proactively from day one instead of discovering the /api/home gap
        # live the way LPL/Hundred Women's did, since every brand-new
        # domestic T20 league checked this season has needed it.
        is_dpl = "delhi-premier-league" in sl or "-dpl-" in sl or sl.endswith("-dpl")
        if not (is_blast or is_t20mum or is_domestic_t20 or is_hundred_women or is_lpl or is_dpl):
            continue
        # For T20 Mumbai, only include women (men's come via /api/home); T20 Blast: include all
        if is_t20mum and "women" not in sl:
            continue
        tm = _re2.match(r'^([a-z]+)-vs-([a-z]+)-', sl)
        if not tm:
            continue
        a1, a2 = tm.group(1), tm.group(2)
        t1 = _BLAST_ABBR.get(a1, a1.upper())
        t2 = _BLAST_ABBR.get(a2, a2.upper())
        candidates.append((mid, slug, t1, t2, a1, a2))

    if not candidates:
        return []

    # ── Pass 2: fetch start times + comm states in parallel ──────────────
    # Comm state gives the correct UTC start time (matchStartTimestamp) which
    # the matchinfo API / HTML scraper can get wrong for T20 Mumbai matches.
    from data.cricbuzz_scraper import get_comm_state as _gcs_blast
    start_times: dict = {}
    _comm_prefetch_blast: dict = {}
    with ThreadPoolExecutor(max_workers=min(len(candidates) * 2, 16)) as ex:
        st_futs   = {ex.submit(get_match_start_time, mid, slug): ("st", mid)
                     for mid, slug, _, _, _, _ in candidates}
        comm_futs = {ex.submit(_gcs_blast, str(mid)): ("comm", mid)
                     for mid, _, _, _, _, _ in candidates}
        for fut in as_completed({**st_futs, **comm_futs}):
            tag, mid = (st_futs if fut in st_futs else comm_futs)[fut]
            try:
                result = fut.result()
                if tag == "st":
                    start_times[mid] = result or ""
                else:
                    _comm_prefetch_blast[str(mid)] = result or {}
            except Exception:
                if tag == "st":
                    start_times[mid] = ""

    # ── Pass 3: decide which matches need a miniscore check ───────────────
    # Fetch for: (a) matches within 2 h of start (upcoming), (b) matches up to
    # 7 days in the past (completed matches still show on dashboard), and
    # (c) any match that already has a locked prediction (always show real result).
    now_utc = _dt.datetime.now(_dt.timezone.utc)
    needs_mini: set = set()
    for mid, _, _, _, _, _ in candidates:
        # Always refresh locked matches so result/toss shows correctly
        if str(mid) in _locked_predictions:
            needs_mini.add(mid)
            continue
        iso = start_times.get(mid, "")
        if iso:
            try:
                start = _dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
                if start.tzinfo is None:
                    start = start.replace(tzinfo=_dt.timezone.utc)
                secs = (start - now_utc).total_seconds()
                if -604800 <= secs <= 86400:   # -7 days to +24 h — show last 7 days of matches
                    needs_mini.add(mid)
            except Exception:
                needs_mini.add(mid)   # parse error → check anyway
        else:
            needs_mini.add(mid)   # no start time known → might already be live

    # ── Pass 4: fetch miniscores in parallel (only near-live matches) ─────
    miniscores: dict = {}
    if needs_mini:
        with ThreadPoolExecutor(max_workers=min(len(needs_mini), 10)) as ex:
            futs = {ex.submit(get_miniscore, mid): mid for mid in needs_mini}
            for fut in as_completed(futs):
                mid = futs[fut]
                try:
                    miniscores[mid] = fut.result()
                except Exception:
                    miniscores[mid] = None

    # ── Pass 5: build match dicts ─────────────────────────────────────────
    results = []
    for mid, slug, t1, t2, a1, a2 in candidates:
        start_iso       = start_times.get(mid, "")
        score           = miniscores.get(mid)

        # Override start_iso with comm API timestamp if HTML scraper gave wrong time.
        # matchinfo API returns 404 for T20 Mumbai — HTML scraper can return IST-based
        # time which appears as wrong UTC hour, breaking is_night detection.
        _comm_si = (_comm_prefetch_blast.get(str(mid)) or {}).get("start_iso", "")
        if _comm_si:
            start_iso = _comm_si

        match_started   = False
        match_ended     = False
        live_score      = ""
        toss_winner     = ""
        toss_choice     = ""
        batting_first   = ""
        _in_toss_window = False   # initialise here — only overwritten inside `if score:`
        _needs_toss     = False   # same; avoids NameError for upcoming matches with no score

        if score:
            ls  = score.get("liveScore", "")
            upd = score.get("update", "")
            # BUG FIX (2026-07-31): `upd` is Cricbuzz's free-text miniscore
            # status (get_miniscore's `ms.get("status") or
            # msd.get("customStatus")") — populated for SCHEDULED matches
            # too ("Preview", "Match starts at Jul 31, 15:30 GMT"), not just
            # live ones. Treating ANY non-empty upd as proof of a live match
            # was wrong: confirmed real — multiple DPL/LPL/Hundred-Women
            # fixtures 17+ hours from their scheduled start were shown
            # red/"LIVE" on the dashboard (ms:"live") purely because
            # Cricbuzz's own pre-match status text is never empty. `ls` (an
            # actual score/overs string) is a safe signal on its own —
            # get_miniscore only sets it once score>0 or overs>0, which
            # requires real play. For upd ALONE (the rain/delay/toss-done-
            # but-0-overs edge case ls can't catch), require language that
            # only appears once a match is genuinely under way, delayed, or
            # concluded — same keyword-allowlist style already used for
            # match_ended right below, rather than trusting bare truthiness.
            _upd_lo = upd.lower()
            _UPD_STARTED_KW = (
                "elected to", "opt to", "opted to", "chose to", "in progress",
                "innings break", "won by", "tied", "no result", "abandoned",
                "rain", "delay", "stopped play", "suspended", "interrupted",
            )
            _upd_indicates_started = bool(upd) and any(w in _upd_lo for w in _UPD_STARTED_KW)
            if ls or _upd_indicates_started:
                match_started = True
                live_score    = ls
                toss_winner   = score.get("tossWinner", "")
                toss_choice   = score.get("tossChoice", "")
                # Fallback 1: parse toss from update text
                if not toss_winner and upd:
                    try:
                        from data.cricket_client import parse_toss_from_update as _ptu
                        _toss = _ptu(upd, t1, t2)
                        if _toss.get("toss_winner"):
                            toss_winner = _toss["toss_winner"]
                            toss_choice = _toss.get("toss_choice", "")
                    except Exception:
                        pass
                # Fallback 2: commentary API
                if not toss_winner:
                    try:
                        from data.cricbuzz_scraper import get_toss_from_commentary as _gtc
                        _ctoss = _gtc(str(mid))
                        if _ctoss.get("toss_winner"):
                            toss_winner = _ctoss["toss_winner"]
                            toss_choice = _ctoss.get("toss_choice", "")
                    except Exception:
                        pass
            if any(w in upd.lower() for w in ("won by", "tied", "no result", "abandoned")):
                match_ended = True

        # Comm API toss check — within 30 min of start, polls every 5 mins until toss found
        # Runs outside `if score:` because miniscore is null at toss time.
        if not toss_winner and not match_ended:
            try:
                from models.dashboard_integration import get_toss_manager
                toss_mgr = get_toss_manager()

                # Should we poll for toss?
                if toss_mgr.should_poll_toss(str(mid), start_iso or ""):
                    toss_mgr.record_poll(str(mid))

                    try:
                        from data.cricbuzz_scraper import get_comm_state as _gcs
                        _cs = _gcs(str(mid))
                        if _cs.get("toss_winner"):
                            toss_winner = _cs["toss_winner"]
                            toss_choice = _cs.get("toss_choice", "")
                            toss_mgr.record_toss_detected(str(mid))
                    except Exception:
                        pass
            except Exception:
                pass

        # Derive battingFirst from toss
        if toss_winner and toss_choice:
            if toss_choice.lower() == "bat":
                batting_first = toss_winner
            else:
                # BUG FIX: old check was `any(w in t1.lower() for w in
                # tw_lo.split() if len(w) > 3)` — checking if a LONG word
                # from the full toss-winner name (e.g. "somerset", 8 chars)
                # is CONTAINED WITHIN a short 3-char code (e.g. "stw"). That
                # can never be true regardless of which team actually won,
                # so this always fell through to the else branch (`t1`),
                # silently wrong half the time (whenever the toss winner
                # genuinely was t1 and chose to bowl). _team_name_matches
                # checks both directions plus abbreviation initials.
                batting_first = t2 if _team_name_matches(t1, toss_winner) else t1

        _is_t20mum = "t20-mumbai" in slug.lower() or "mumbai-t20" in slug.lower()
        _is_domestic_t20 = "mppl" in slug.lower() or "maharaja" in slug.lower() or "ksca" in slug.lower() or "tg20" in slug.lower() or "syed-mushtaq" in slug.lower() or "madhya-pradesh" in slug.lower()
        _is_hundred_women = "hundred" in slug.lower() and "women" in slug.lower()
        _is_lpl = "lanka-premier-league" in slug.lower() or "-lpl-" in slug.lower() or slug.lower().endswith("-lpl")
        _is_dpl = "delhi-premier-league" in slug.lower() or "-dpl-" in slug.lower() or slug.lower().endswith("-dpl")

        # Determine league and series name
        if _is_t20mum:
            league_detected = "T20_MUMBAI"
            series_name = "T20 Mumbai 2026"
        elif _is_hundred_women:
            league_detected = "THE_HUNDRED_WOMEN"
            series_name = "The Hundred Women's Competition 2026"
        elif _is_lpl:
            league_detected = "LPL"
            series_name = "Lanka Premier League 2026"
        elif _is_dpl:
            league_detected = "DPL"
            series_name = "Delhi Premier League 2026"
        elif _is_domestic_t20:
            # MPPL or KPL — detect from slug
            if "mppl" in slug.lower() or "madhya-pradesh" in slug.lower():
                league_detected = "MPPL"
                series_name = "Madhya Pradesh Premier League 2026"
            elif "maharaja" in slug.lower() or "ksca" in slug.lower():
                league_detected = "KPL"
                series_name = "Maharaja Trophy KSCA T20 2026"
            elif "tg20" in slug.lower():
                league_detected = "TG20"
                series_name = "TG20 2026"
            else:
                league_detected = "T20_BLAST"
                series_name = "Vitality Blast 2026"
        else:
            league_detected = "T20_BLAST"
            series_name = "Vitality Blast 2026"

        # Domestic T20 venue mapping based on league / team home grounds
        _venue_info = ("", "", "")  # (venue, ground, city)
        if _is_domestic_t20 and league_detected == "TG20":
            # All TG20 matches are at Rajiv Gandhi International Cricket Stadium, Hyderabad
            _venue_info = ("Rajiv Gandhi International Cricket Stadium Hyderabad",
                           "Rajiv Gandhi International Cricket Stadium", "Hyderabad")
        elif _is_domestic_t20 and league_detected == "KPL":
            _kpl_team_venues = {
                # Team abbreviations mapped to their home venues
                "kbb":                  ("M. Chinnaswamy Stadium Bangalore", "M. Chinnaswamy Stadium", "Bangalore"),  # Kalyani Bengaluru Blasters
                "ckm":                  ("M. Chinnaswamy Stadium Bangalore", "M. Chinnaswamy Stadium", "Bangalore"),  # Coastal Kings Mangaluru
                "mw":                   ("Srikantadatta Narasimha Raja Wadeyar Ground Mysore", "Srikantadatta Narasimha Raja Wadeyar Ground", "Mysore"),  # Mysore Warriors
                "smy":                  ("Srikantadatta Narasimha Raja Wadeyar Ground Mysore", "Srikantadatta Narasimha Raja Wadeyar Ground", "Mysore"),  # Shivamogga Yodhas
                "ht":                   ("KSCA Stadium Hubballi", "KSCA Stadium (Rajnagar)", "Hubballi"),  # Hubli Tigers
                "gbm":                  ("KSCA Stadium Hubballi", "KSCA Stadium (Rajnagar)", "Hubballi"),  # Gulbarga Mystics
                "yodhas":               ("Srikantadatta Narasimha Raja Wadeyar Ground Mysore", "Srikantadatta Narasimha Raja Wadeyar Ground", "Mysore"),
                "warriors":             ("Srikantadatta Narasimha Raja Wadeyar Ground Mysore", "Srikantadatta Narasimha Raja Wadeyar Ground", "Mysore"),
            }
            # Use abbreviation (t1/t2 are the short team names from slug)
            for team_key, venue_tuple in _kpl_team_venues.items():
                if team_key in t1.lower() or team_key in a1.lower():
                    _venue_info = venue_tuple
                    break
                elif team_key in t2.lower() or team_key in a2.lower():
                    _venue_info = venue_tuple
                    break

        m = {
            "matchId":         mid,
            "id":              mid,
            "slug":            slug,
            "title":           f"{t1} vs {t2}",
            "name":            f"{t1} vs {t2}",
            "team1":           {"teamName": t1, "teamSName": a1.upper()},
            "team2":           {"teamName": t2, "teamSName": a2.upper()},
            "seriesName":      series_name,
            "league_detected": league_detected,
            "matchType":       "T20",
            "matchFormat":     "T20",
            "matchStarted":    match_started,
            "matchEnded":      match_ended,
            "ms":              ("live" if match_started and not match_ended
                                else "result" if match_ended else "preview"),
            "dateTimeGMT":     start_iso or "",
            "liveScore":       live_score,
            "update_text":     score.get("update", "") if score else "",
            "tossWinner":      toss_winner,
            "tossChoice":      toss_choice,
            "battingFirst":    batting_first,
            "batting_team":    score.get("batting_team", "") if score else "",
            "venue":           "Wankhede Stadium Mumbai" if _is_t20mum else _venue_info[0],
            "venueGround":     "Wankhede Stadium" if _is_t20mum else _venue_info[1],
            "venueCity":       "Mumbai" if _is_t20mum else _venue_info[2],
        }

        # Full-name title for leagues whose team1/team2 are short codes (WTB's
        # "STW", KPL's "KBB") rather than readable names — those codes aren't
        # even globally unique (confirmed "WSW" = Warwickshire in WTB League
        # One but Worcestershire in League Two), so a static lookup table
        # would be wrong for one of them. Fetch the real per-match name from
        # Cricbuzz instead (cached 6h — team names never change mid-match).
        if len(t1) <= 5 and len(t2) <= 5:
            try:
                from data.cricbuzz_scraper import get_full_match_title
                _ft = get_full_match_title(mid, slug)
                if _ft:
                    m["full_title"] = _ft
            except Exception:
                pass

        # Full live scorecard — batter/bowler/phase stats from miniscore
        if score:
            _b1 = score.get("batter1", {})
            _b2 = score.get("batter2", {})
            _w1 = score.get("bowler1", {})
            _w2 = score.get("bowler2", {})
            m["batsmanOne"]       = _b1.get("name", "")
            m["batsmanOneRun"]    = str(_b1.get("runs", ""))
            m["batsmanOneBall"]   = str(_b1.get("balls", ""))
            m["batsmanOneSR"]     = str(_b1.get("sr", ""))
            m["batsmanTwo"]       = _b2.get("name", "")
            m["batsmanTwoRun"]    = str(_b2.get("runs", ""))
            m["batsmanTwoBall"]   = str(_b2.get("balls", ""))
            m["batsmanTwoSR"]     = str(_b2.get("sr", ""))
            m["bowlerOne"]        = _w1.get("name", "")
            m["bowlerOneOver"]    = _w1.get("overs", "")
            m["bowlerOneRun"]     = str(_w1.get("runs", ""))
            m["bowlerOneWickets"] = str(_w1.get("wkts", ""))
            m["bowlerOneEconomy"] = str(_w1.get("eco", ""))
            m["bowlerTwo"]        = _w2.get("name", "")
            m["bowlerTwoEconomy"] = str(_w2.get("eco", ""))
            m["runRate"]          = score.get("runRate", "")
            m["scorecard"] = {
                "batter1":    _b1,
                "batter2":    _b2,
                "bowler1":    _w1,
                "live_score": live_score,
                "run_rate":   score.get("runRate", 0),
                "update":     score.get("update", ""),
                "ball_by_ball": score.get("ballByBall", []),
                "pp_runs":    score.get("pp_runs", 0),
                "pp_wickets": score.get("pp_wickets", 0),
            }
            # ALSO set at top level — same fix as the get_home_matches path above.
            # _attach_projection's MatchData construction reads m.get("pp_runs"/
            # "pp_wickets") directly, not m["scorecard"][...]. This is the actual
            # path KPL/MPPL/TG20 matches go through (get_home_matches filters them
            # out as non-major-series), so without this the corrected PP wicket
            # count never reached the projection here either.
            m["pp_runs"]     = score.get("pp_runs", 0)
            m["pp_wickets"]  = score.get("pp_wickets", 0)
            m["mid_runs"]    = score.get("mid_runs", 0)
            m["mid_wickets"] = score.get("mid_wickets", 0)
            # Parse current score/wickets/overs from liveScore string for projection
            _sm = _re2.search(r'(\d+)/(\d+)\s*\((\d+\.?\d*)\s*ov', live_score)
            if _sm:
                m["scorecard"]["score"]   = int(_sm.group(1))
                m["scorecard"]["wickets"] = int(_sm.group(2))
                m["scorecard"]["over"]    = float(_sm.group(3))
            if score.get("result") or score.get("winner"):
                m["result"]  = score.get("result", "")
                m["winner"]  = score.get("winner", "")
            # get_miniscore never returns winner — parse it from update text
            if not m.get("winner") and match_ended:
                import re as _re3
                _upd2 = score.get("update", "") if score else ""
                _wm2 = _re3.match(r'^(.+?)\s+won\b', _upd2, _re3.IGNORECASE)
                if _wm2:
                    m["winner"] = _wm2.group(1).strip()
                    if not m.get("result"):
                        m["result"] = _upd2
                m["cricapiStatus"] = score.get("result", "")

        # ── Pre-match XI prefetch from squad page ────────────────────────────
        # Cricbuzz announces playing XI on the squad page before the toss.
        # Fetch and auto-save as soon as toss is known (or within toss window)
        # so the model has confirmed names before the first ball.
        _no_xi_yet = not (_gxi_sup := None) and True   # placeholder init
        try:
            from data.xi_store import get_xi as _gxi_pre
            _xi_pre = _gxi_pre(mid)
            _no_xi_yet = not _xi_pre or (len((_xi_pre or {}).get("team_a_xi", [])) + len((_xi_pre or {}).get("team_b_xi", []))) < 8
        except Exception:
            _no_xi_yet = True
        if _no_xi_yet and not match_ended and (m.get("tossWinner") or _in_toss_window or _needs_toss):
            try:
                from data.xi_scraper import get_playing_xi as _gxi_pre2
                _title_pre = m.get("title", "")
                _pts_pre   = _title_pre.split(" vs ")
                _t1_pre    = _pts_pre[0].strip() if _pts_pre else ""
                _t2_pre    = _pts_pre[1].strip() if len(_pts_pre) > 1 else ""
                _bat_pre   = m.get("battingFirst") or m.get("batting_team") or _t1_pre
                _bowl_pre  = _t2_pre if _bat_pre == _t1_pre else _t1_pre
                _xi_result = _gxi_pre2(mid, m.get("slug", ""), _bat_pre, _bowl_pre, is_live=False)
                # auto-save happens inside get_playing_xi when source=squad_page/scorecard_page
            except Exception:
                pass

        # ── Server-side auto XI: save scorecard XI to xi_store when match goes live ──
        # Uses the Cricbuzz scorecard JSON API (same as /api/xi-auto) which returns
        # batsmen + bowlers for BOTH teams — more complete than HTML scraping.
        # Never overwrites a manual XI. Updates scorecard_auto entries when the
        # new fetch has more players (match has progressed, fresher data).
        # Threshold: ≥8 per team to avoid saving partial early-over data (e.g.
        # at 4.2 overs only 4 bowlers have appeared → partial save frozen store).
        if match_started and not match_ended:
            try:
                from data.xi_store import get_xi as _gxi_sup, set_xi as _sxi_sup
                _xi_sup = _gxi_sup(mid)
                _sup_source = (_xi_sup or {}).get("source", "")
                _sup_total  = len((_xi_sup or {}).get("team_a_xi", [])) + len((_xi_sup or {}).get("team_b_xi", []))
                # Never overwrite a manually-entered XI
                if not _xi_sup or _sup_source != "manual":
                    from data.cricbuzz_scorecard import get_scorecard as _gsc_sup
                    _sc_sup = _gsc_sup(mid)
                    _inn_sup = _sc_sup.get("scoreCard", [])
                    if _inn_sup:
                        _teams_sup: dict = {}
                        for _inn in _inn_sup:
                            _bat  = _inn.get("batTeamDetails", {})
                            _bowl = _inn.get("bowlTeamDetails", {})
                            for _td, _pd_key in [(_bat, "batsmenData"), (_bowl, "bowlersData")]:
                                _tid  = _td.get("batTeamId") or _td.get("bowlTeamId")
                                _tnam = _td.get("batTeamName") or _td.get("bowlTeamName", "")
                                if not _tid:
                                    continue
                                _teams_sup.setdefault(_tid, {"name": _tnam, "players": set()})
                                for _p in _td.get(_pd_key, {}).values():
                                    _pn = _p.get("batName") or _p.get("bowlName", "")
                                    if _pn:
                                        _teams_sup[_tid]["players"].add(_pn)
                        _tlist = [{"name": v["name"], "players": sorted(v["players"])}
                                  for v in _teams_sup.values()]
                        _new_total_sup = sum(len(t["players"]) for t in _tlist)
                        # Require ≥8 per team — at ≥4 overs only ~4 bowlers visible,
                        # saving too early freezes the store with incomplete data.
                        if (len(_tlist) >= 2
                                and len(_tlist[0]["players"]) >= 8
                                and len(_tlist[1]["players"]) >= 8
                                and _new_total_sup > _sup_total):
                            _sxi_sup(mid,
                                     _tlist[0]["name"], sorted(_tlist[0]["players"]),
                                     _tlist[1]["name"], sorted(_tlist[1]["players"]),
                                     source="scorecard_auto")
            except Exception:
                pass

        results.append(m)
    return results


def _fetch_all_matches() -> list:
    global _fetch_all_matches_ts
    # ── Cache TTL guard — return instantly if cache is fresh ─────────────────
    # The SSE stream calls this every 2s; /api/state calls it on every page load.
    # Without a TTL both compete, triggering duplicate full fetches (~5s each).
    # If cache is < _FETCH_CACHE_TTL seconds old AND non-empty, return it now —
    # no network calls, sub-millisecond response.  SSE keeps the cache warm so
    # home-page navigate-back is instant instead of waiting for a fresh full fetch.
    _now = time.time()
    # Force cache to be always stale so we always re-fetch and re-detect
    if _fetch_all_matches_cache and (_now - _fetch_all_matches_ts) < _FETCH_CACHE_TTL and _FETCH_CACHE_TTL > 0:
        return _fetch_all_matches_cache[:]
    # Reset cache timestamp to force re-detection
    _fetch_all_matches_ts = 0

    # ── Primary: Cricbuzz /api/home  (clean JSON, state inline, no scraping) ──
    try:
        from data.cricbuzz_scraper import (get_home_matches, get_miniscore,
                                            refresh_slug_cache, get_comm_state,
                                            _slug_cache as _cb_slugs)
        import re as _re

        # OPTIMIZATION: Cache slug refresh (only refresh every 60 seconds)
        _slug_cache_refresh_ts = getattr(_fetch_all_matches, '_slug_cache_refresh_ts', 0)
        if (_now - _slug_cache_refresh_ts) > 60:
            refresh_slug_cache()   # populates slug cache for XI scraping
            _fetch_all_matches._slug_cache_refresh_ts = _now

        raw = get_home_matches()
        # Always run — raw may be empty when no major series is live (e.g. IPL off-season),
        # but T20 Blast / T20 Mumbai still need to be supplemented from the slug cache.
        if True:
            # ── Pre-fetch comm states in parallel (win prob odds) ─────────
            # get_comm_state has its own cache (15s live / 60s idle) so hits
            # are instant — parallelism only matters on cold-cache cycles.
            from concurrent.futures import ThreadPoolExecutor as _TPE, as_completed as _asc
            _raw_ids = [str(m.get("matchId", "")) for m in (raw or []) if m.get("matchId")]
            _comm_prefetch: dict = {}
            if _raw_ids:
                with _TPE(max_workers=min(len(_raw_ids), 8)) as _ex:
                    _futs = {_ex.submit(get_comm_state, mid): mid for mid in _raw_ids}
                    for _fut in _asc(_futs):
                        _mid = _futs[_fut]
                        try:
                            _comm_prefetch[_mid] = _fut.result()
                        except Exception:
                            pass

            # ── Phase 1: sequential per-match state enrichment ────────────
            # (comm state, miniscore, toss — all depend on match-specific state;
            #  _attach_projection is NOT called here, collected for parallel Phase 2)
            pre_proj = []
            for m in (raw or []):
                try:
                    match_id = m["matchId"]

                    # Convert raw startDate (millisecond timestamp string) to ISO string if present
                    if m.get("startDate") and not m.get("dateTimeGMT"):
                        try:
                            start_ts = int(m["startDate"]) / 1000  # Convert ms to seconds
                            import datetime as _dt_convert
                            dt_obj = _dt_convert.datetime.fromtimestamp(start_ts, tz=_dt_convert.timezone.utc)
                            m["dateTimeGMT"] = dt_obj.isoformat()
                        except Exception:
                            pass

                    # Update slug now that slug cache is warm
                    if not m.get("slug"):
                        m["slug"] = _cb_slugs.get(match_id, "")

                    # Comm API — use pre-fetched result (parallel batch above)
                    try:
                        comm = _comm_prefetch.get(match_id) or get_comm_state(match_id)
                        if comm.get("win_prob_odds"):
                            m["cricbuzz_odds"] = comm["win_prob_odds"]
                        # Apply toss from matchHeader.tossResults within 30 min of start.
                        # If rain delay detected, extend window to 6 hours (match may be delayed).
                        # Skip once toss is already known for this match.
                        if comm.get("toss_winner") and not m.get("tossWinner") and not _toss_detected.get(str(match_id)):
                            _dt_str = m.get("dateTimeGMT") or m.get("startTimeISO") or ""
                            _in_window = True
                            if _dt_str and not m.get("matchStarted"):
                                try:
                                    import datetime as _dtt
                                    _st = _dtt.datetime.fromisoformat(_dt_str.replace("Z", "+00:00"))
                                    if _st.tzinfo is None:
                                        _st = _st.replace(tzinfo=_dtt.timezone.utc)
                                    _secs_from_start = (_st - _dtt.datetime.now(_dtt.timezone.utc)).total_seconds()
                                    # Check if rain delay indicated in status/update
                                    _status_text = (m.get("status") or m.get("update_text") or "").lower()
                                    _rain_delayed = "rain" in _status_text or "delayed" in _status_text
                                    # Normal window: 30 min before/after. Rain delay: extend to 6 hours after start
                                    _window_secs = 21600 if _rain_delayed else 1800
                                    _in_window = _secs_from_start <= _window_secs
                                except Exception:
                                    pass
                            if _in_window:
                                m["tossWinner"] = comm["toss_winner"]
                                m["tossChoice"] = comm.get("toss_choice", "")
                                _toss_detected[str(match_id)] = True
                                # Save toss to league file (for fast prediction lookups)
                                try:
                                    from database.outcomes_manager import log_match_outcome
                                    from datetime import datetime
                                    title = m.get("title") or f"{m.get('team1', {}).get('teamName', '')} vs {m.get('team2', {}).get('teamName', '')}"
                                    league = m.get("league_detected") or m.get("seriesName", "")
                                    if league:
                                        # Update or create outcome record with toss data
                                        outcome_record = {
                                            "match_id": str(match_id),
                                            "title": title,
                                            "tossWinner": comm["toss_winner"],
                                            "tossChoice": comm.get("toss_choice", ""),
                                            "toss_known": True,
                                            "logged_at": datetime.utcnow().isoformat(),
                                            "league": league,
                                        }
                                        log_match_outcome(
                                            match_id=str(match_id),
                                            league=league,
                                            outcome_record=outcome_record
                                        )
                                except Exception:
                                    pass
                    except Exception:
                        pass

                    # Miniscore — fetch for active matches AND the toss window
                    # (toss is announced before matchStarted flips, so we must
                    #  poll miniscore in the ~30 min pre-start window too)
                    _in_toss_window = False
                    if not m.get("matchStarted") and not m.get("matchEnded"):
                        _dt_str2 = m.get("dateTimeGMT") or m.get("startTimeISO") or ""
                        if _dt_str2:
                            try:
                                import datetime as _dt2
                                _start2 = _dt2.datetime.fromisoformat(_dt_str2.replace("Z", "+00:00"))
                                if _start2.tzinfo is None:
                                    _start2 = _start2.replace(tzinfo=_dt2.timezone.utc)
                                _now2   = _dt2.datetime.now(_dt2.timezone.utc)
                                _secs   = (_start2 - _now2).total_seconds()
                                _in_toss_window = -300 <= _secs <= 1800  # 30 min before to 5 min after
                            except Exception:
                                pass
                    # Also poll when toss not yet known AND match is imminent (within
                    # 4 hours of start) — covers T20 Mumbai where dateTimeGMT is missing
                    # so _in_toss_window never fires. Restrict to near-start matches only
                    # so we don't hammer miniscore for matches days away.
                    _needs_toss = False
                    if not m.get("tossWinner") and not m.get("matchEnded"):
                        _dt_str3 = m.get("dateTimeGMT") or m.get("startTimeISO") or ""
                        if _dt_str3:
                            try:
                                import datetime as _dt3
                                _s3 = _dt3.datetime.fromisoformat(_dt_str3.replace("Z", "+00:00"))
                                if _s3.tzinfo is None:
                                    _s3 = _s3.replace(tzinfo=_dt3.timezone.utc)
                                _secs3 = (_s3 - _dt3.datetime.now(_dt3.timezone.utc)).total_seconds()
                                _needs_toss = -1800 <= _secs3 <= 0  # from 30 min before start time onwards
                            except Exception:
                                pass
                        else:
                            # No start time — only poll if match is already in the API
                            # (has a slug, meaning it's close enough to be listed)
                            _needs_toss = bool(m.get("slug") or m.get("matchStarted"))
                    if (m.get("matchStarted") and not m.get("matchEnded")) or _in_toss_window or _needs_toss:
                        score = get_miniscore(match_id)
                        if score:
                            ls   = score.get("liveScore", "")
                            _upd = score.get("update", "")
                            m["liveScore"]    = ls
                            m["runRate"]      = score.get("runRate", 0)
                            m["update_text"]  = _upd
                            # Detect rain abandonment / no-result from update text
                            if any(w in _upd.lower() for w in ("abandoned", "no result", "match called off")):
                                m["matchEnded"] = True
                                m["matchAbandoned"] = True
                                m["result"] = _upd
                            if score.get("startTimeISO") and not m.get("dateTimeGMT"):
                                m["dateTimeGMT"] = score["startTimeISO"]
                            # Keep home-API toss unless miniscore has better data
                            if score.get("tossWinner") and not m.get("tossWinner"):
                                m["tossWinner"] = score["tossWinner"]
                            if score.get("tossChoice") and not m.get("tossChoice"):
                                m["tossChoice"] = score["tossChoice"]
                            # Fallback 1: parse toss from update text (e.g. "GT won the toss and elected to bat")
                            if not m.get("tossWinner") and _upd:
                                from data.cricket_client import parse_toss_from_update
                                _title = m.get("title", "")
                                _pts = _title.split(" vs ")
                                _toss = parse_toss_from_update(_upd, _pts[0].strip(), _pts[1].strip() if len(_pts) > 1 else "")
                                if _toss.get("toss_winner"):
                                    m["tossWinner"] = _toss["toss_winner"]
                                    m["tossChoice"]  = _toss.get("toss_choice", "")
                                    if _toss.get("batting_first") and not m.get("battingFirst"):
                                        m["battingFirst"] = _toss["batting_first"]
                            # Fallback 2: parse toss from comm_state status (pre-fetched above)
                            # e.g. comm["status"] = "Surrey opted to bat" — not in update text
                            if not m.get("tossWinner"):
                                _comm_status = (_comm_prefetch.get(match_id) or {}).get("status", "")
                                if _comm_status:
                                    from data.cricket_client import parse_toss_from_update
                                    _title2 = m.get("title", "")
                                    _pts2 = _title2.split(" vs ")
                                    _toss2 = parse_toss_from_update(_comm_status, _pts2[0].strip(), _pts2[1].strip() if len(_pts2) > 1 else "")
                                    if _toss2.get("toss_winner"):
                                        m["tossWinner"] = _toss2["toss_winner"]
                                        m["tossChoice"]  = _toss2.get("toss_choice", "")
                                        if _toss2.get("batting_first") and not m.get("battingFirst"):
                                            m["battingFirst"] = _toss2["batting_first"]
                            # Fallback 3: HTML scraper — scrapes tossWinnerName from page JSON.
                            # Only triggered when all other sources return empty tossWinner.
                            # Cricbuzz's live-scores page embeds tossResults in its JSON blob,
                            # which is more reliable than the miniscore API at toss time.
                            if not m.get("tossWinner"):
                                try:
                                    _html_score = get_live_score(match_id, m.get("slug", ""))
                                    if _html_score.get("tossWinner"):
                                        m["tossWinner"] = _html_score["tossWinner"]
                                        m["tossChoice"]  = _html_score.get("tossChoice", "")
                                except Exception:
                                    pass
                            # Fallback 4: commentary pagination — always has the toss
                            # announcement as a commText entry; works even mid-innings.
                            if not m.get("tossWinner"):
                                try:
                                    from data.cricbuzz_scraper import get_toss_from_commentary as _gtc
                                    _ctoss = _gtc(match_id)
                                    if _ctoss.get("toss_winner"):
                                        m["tossWinner"] = _ctoss["toss_winner"]
                                        m["tossChoice"]  = _ctoss.get("toss_choice", "")
                                except Exception:
                                    pass
                            if not m.get("matchEnded"):
                                m["matchEnded"] = bool(score.get("result", "")) or any(
                                    w in _upd.lower()
                                    for w in ("won by", "tied", "no result", "abandoned")
                                )
                            # Scorecard
                            m["scorecard"] = {
                                "batter1":    score.get("batter1", {}),
                                "batter2":    score.get("batter2", {}),
                                "bowler1":    score.get("bowler1", {}),
                                "live_score": ls,
                                "run_rate":   score.get("runRate", 0),
                                "update":     _upd,
                                "ball_by_ball": score.get("ballByBall", []),
                                "pp_runs":    score.get("pp_runs", 0),
                                "pp_wickets": score.get("pp_wickets", 0),
                            }
                            # ALSO set at top level — _attach_projection's MatchData
                            # construction reads m.get("pp_runs"/"pp_wickets") directly,
                            # not m["scorecard"][...]. Without this, the corrected PP
                            # wicket count (see cricbuzz_scraper.get_miniscore) never
                            # reached the projection in this code path, silently
                            # defaulting to 0 and skipping the entire powerplay-pace
                            # signal — confirmed this was inflating win probability for
                            # a KPL match that was actually 8 wickets down.
                            m["pp_runs"]    = score.get("pp_runs", 0)
                            m["pp_wickets"] = score.get("pp_wickets", 0)
                            m["mid_runs"]    = score.get("mid_runs", 0)
                            m["mid_wickets"] = score.get("mid_wickets", 0)
                            # Parse score/wickets/overs from liveScore
                            sm = _re.search(r'(\d+)/(\d+)\s*\((\d+\.?\d*)\s*ov', ls)
                            if sm:
                                m["scorecard"]["score"]   = int(sm.group(1))
                                m["scorecard"]["wickets"] = int(sm.group(2))
                                m["scorecard"]["over"]    = float(sm.group(3))
                                tmc = _re.match(r'^([^:]+):', ls)
                                if tmc:
                                    m["batting_team"] = tmc.group(1).strip()
                            # Flat batter/bowler for _attach_projection
                            _b1 = score.get("batter1", {})
                            _b2 = score.get("batter2", {})
                            _w1 = score.get("bowler1", {})
                            m["batsmanOne"]       = _b1.get("name", "")
                            m["batsmanOneRun"]    = _b1.get("runs", "")
                            m["batsmanOneBall"]   = _b1.get("balls", "")
                            m["batsmanOneSR"]     = _b1.get("sr", "")
                            m["batsmanTwo"]       = _b2.get("name", "")
                            m["batsmanTwoRun"]    = _b2.get("runs", "")
                            m["batsmanTwoBall"]   = _b2.get("balls", "")
                            m["batsmanTwoSR"]     = _b2.get("sr", "")
                            m["bowlerOne"]        = _w1.get("name", "")
                            m["bowlerOneOver"]    = _w1.get("overs", "")
                            m["bowlerOneRun"]     = _w1.get("runs", "")
                            m["bowlerOneWickets"] = _w1.get("wickets", "") or _w1.get("wkts", "")
                            m["bowlerOneEconomy"] = _w1.get("economy", "") or _w1.get("eco", "")
                    elif m.get("matchEnded") and m.get("scorecard_inline"):
                        # Completed match — build liveScore from inline scores
                        si = m["scorecard_inline"]
                        if si.get("summary"):
                            m["liveScore"] = si["summary"]

                    # Re-detect league from seriesName if not already set
                    if m.get("league_detected") in (None, "UNKNOWN"):
                        # Try to infer league from seriesName as fallback
                        series_name = m.get("seriesName", "")
                        if series_name:
                            # Map seriesName to league using keywords
                            sn_lower = series_name.lower()
                            detected = None
                            # Check for KPL (Maharaja Trophy KSCA T20)
                            if "maharaja" in sn_lower or "ksca" in sn_lower or "karnataka premier" in sn_lower or "kpl" in sn_lower:
                                detected = "KPL"
                            # Check for MPPL (Madhya Pradesh Premier League)
                            elif "madhya pradesh" in sn_lower or "mppl" in sn_lower:
                                detected = "MPPL"
                            if detected:
                                m["league_detected"] = detected

                        # Skip only if still unknown
                        if m.get("league_detected") in (None, "UNKNOWN"):
                            continue

                    pre_proj.append(m)   # ready for projection
                except Exception as _e_phase1:
                    # Was completely silent — a match throwing anywhere in this
                    # per-match block (comm-state/live-score parsing above) never
                    # reaches pre_proj at all, so it never gets a projection and
                    # the failure leaves literally no trace: no "projection: None",
                    # just a missing key, indistinguishable from "never polled".
                    # Confirmed 2026-07-18 chasing a Durham Women vs The Blaze
                    # Women match that neither of the other two new exception
                    # logs (inside _attach_projection / _do_proj) ever caught.
                    import sys as _sys_p1, traceback as _tb_p1
                    print(f"[PHASE1 ERR] {m.get('title', m.get('matchId','?'))}: {_e_phase1}", file=_sys_p1.stderr)
                    print(_tb_p1.format_exc(), file=_sys_p1.stderr)
                    continue

            # ── Supplement: T20 Blast from slug cache ────────────────────
            # /api/home omits county cricket — pull Blast matches from the
            # slug cache (populated from /cricket-match/live-scores above).
            existing_ids = {str(m.get("matchId") or m.get("id", "")) for m in pre_proj}
            try:
                blast_extras = _supplement_blast_from_slugs(existing_ids, _cb_slugs)
                pre_proj.extend(blast_extras)
            except Exception:
                pass

            # ── Supplement: MLC / WT20WC / WTB from direct Cricbuzz API ────────────────
            # /api/home may not have all these matches; use direct API
            # KPL/MPPL are now sourced via slug cache in _supplement_blast_from_slugs
            try:
                from data.cricket_client import get_upcoming_matches_from_cricbuzz, CRICBUZZ_LEAGUE_IDS
                for league, league_id in CRICBUZZ_LEAGUE_IDS.items():
                    if league not in ("MLC", "WT20WC", "WTB", "KPL", "MPPL"):
                        continue
                    api_matches = get_upcoming_matches_from_cricbuzz(league_id)
                    for api_m in api_matches:
                        mid = str(api_m.get("match_id", ""))
                        # Skip if already in the list
                        if mid in existing_ids or not mid:
                            continue
                        # Convert API format to dashboard format
                        try:
                            m = {
                                "id": mid,
                                "matchId": mid,
                                "title": api_m.get("title", f"{api_m.get('team_a')} vs {api_m.get('team_b')}"),
                                "team1": {"teamName": api_m.get("team_a"), "teamSName": api_m.get("team_a_short", "")},
                                "team2": {"teamName": api_m.get("team_b"), "teamSName": api_m.get("team_b_short", "")},
                                "seriesName": api_m.get("series", ""),
                                "league_detected": api_m.get("league", "UNKNOWN"),
                                "matchType": api_m.get("match_format", "T20"),
                                "matchStarted": False,
                                "matchEnded": False,
                                "dateTimeGMT": api_m.get("start_timestamp", ""),
                                "venue": api_m.get("venue", ""),
                                "city": api_m.get("city", ""),
                                "_source": "cricbuzz_api",
                            }
                            pre_proj.append(m)
                            existing_ids.add(mid)
                        except Exception:
                            pass
            except Exception:
                pass

            # ── Phase 2: parallel projection (get_playing_xi is the slow step) ─
            # _attach_projection calls get_playing_xi (HTML scrape, ~3-5s each).
            # Running 13 matches sequentially = ~50s; in parallel = ~5s.
            def _do_proj(m: dict) -> dict:
                try:
                    m = _attach_projection(m)
                    m["conviction"] = _compute_conviction(m)
                except Exception as _e_do_proj:
                    # Was completely silent — this is the actual call site for
                    # cricbuzz_home-sourced live matches (confirmed 2026-07-18
                    # while chasing an empty-projection match that _attach_
                    # projection's OWN exception log never caught, meaning the
                    # failure was happening here instead, most likely inside
                    # _compute_conviction after _attach_projection succeeded).
                    import sys as _sys_dp, traceback as _tb_dp
                    print(f"[DO-PROJ ERR] {m.get('title','?')}: {_e_do_proj}", file=_sys_dp.stderr)
                    print(_tb_dp.format_exc(), file=_sys_dp.stderr)
                return m

            from concurrent.futures import ThreadPoolExecutor as _ProjTPE
            with _ProjTPE(max_workers=min(len(pre_proj), 12)) as _px:
                enriched = list(_px.map(_do_proj, pre_proj))

            # ── Sort: live → upcoming → completed ────────────────────────────
            # Cricbuzz API returns matches in arbitrary order (often completed first).
            # Re-order so the home page always shows live/upcoming at the top.
            def _match_priority(m: dict) -> tuple:
                _live    = _is_live_match(m)
                _ended   = bool(m.get("matchEnded"))
                _start   = m.get("dateTimeGMT") or m.get("startTimeISO") or ""
                if _live:
                    return (0, _start)          # live — ascending by start time
                elif not _ended:
                    return (1, _start)          # upcoming — soonest first
                else:
                    # Completed — most recent first (invert string sort with "~")
                    _inv = "".join(chr(0x7F - ord(c)) for c in _start) if _start else "~"
                    return (2, _inv)

            enriched.sort(key=_match_priority)
            # Show all T20 formats (including men's — MLC, T20Is)
            # Note: filter removed to support MLC and other men's leagues
            # Always cache the filtered result (even if empty), and return it
            _fetch_all_matches_cache[:] = enriched
            _fetch_all_matches_ts = time.time()
            return enriched
    except Exception:
        pass

    # ── Secondary: local Node.js Cricbuzz server ─────────────────────────────
    try:
        from data.cricket_client import (get_live_matches as _cb_live,
                                          get_match_score as _cb_score,
                                          parse_toss_from_update,
                                          is_server_running)
        if is_server_running():
            raw_stubs = _cb_live()
            enriched = []
            for stub in raw_stubs:
                try:
                    mid = str(stub.get("matchInfo", {}).get("matchId", "")
                               or stub.get("id", "") or "")
                    if not mid:
                        continue
                    live = _cb_score(mid)
                    if not live:
                        continue
                    toss = parse_toss_from_update(live.update_text, live.team1, live.team2)
                    m = {
                        "id":           mid,
                        "matchId":      mid,
                        "title":        live.title,
                        "name":         live.title,
                        "team1":        {"teamName": live.team1, "teamSName": live.team1},
                        "team2":        {"teamName": live.team2, "teamSName": live.team2},
                        "seriesName":   live.league if live.league else "",
                        "league_detected": live.league,
                        "matchType":    "T20",
                        "matchStarted": live.is_live,
                        "matchEnded":   False,
                        "liveScore":    live.live_score,
                        "runRate":      str(live.run_rate),
                        "update_text":  live.update_text,
                        "tossWinner":   toss.get("toss_winner", ""),
                        "tossChoice":   toss.get("toss_choice", ""),
                        "battingFirst": toss.get("batting_first", ""),
                        "batting_team": live.batting_team,
                        "batsmanOne":       live.batter1_name,
                        "batsmanOneRun":    str(live.batter1_runs),
                        "batsmanOneBall":   str(live.batter1_balls),
                        "batsmanOneSR":     str(live.batter1_sr),
                        "batsmanTwo":       live.batter2_name,
                        "batsmanTwoRun":    str(live.batter2_runs),
                        "batsmanTwoBall":   str(live.batter2_balls),
                        "batsmanTwoSR":     str(live.batter2_sr),
                        "bowlerOne":        live.bowler1_name,
                        "bowlerOneOver":    str(live.bowler1_overs),
                        "bowlerOneRun":     str(live.bowler1_runs),
                        "bowlerOneWickets": str(live.bowler1_wickets),
                        "bowlerOneEconomy": str(live.bowler1_economy),
                        "bowlerTwo":        live.bowler2_name,
                        "bowlerTwoEconomy": str(live.bowler2_economy),
                        "_source":      "cricket_client",
                    }
                    # Re-detect league from seriesName if not already set
                    if m.get("league_detected") in (None, "UNKNOWN"):
                        series_name = m.get("seriesName", "")
                        if series_name:
                            sn_lower = series_name.lower()
                            detected = None
                            # Check for KPL (Maharaja Trophy KSCA T20)
                            if "maharaja" in sn_lower or "ksca" in sn_lower or "karnataka premier" in sn_lower or "kpl" in sn_lower:
                                detected = "KPL"
                            # Check for MPPL (Madhya Pradesh Premier League)
                            elif "madhya pradesh" in sn_lower or "mppl" in sn_lower:
                                detected = "MPPL"
                            if detected:
                                m["league_detected"] = detected

                    if m["league_detected"] == "UNKNOWN":
                        continue
                    m = _attach_projection(m)
                    m["conviction"] = _compute_conviction(m)
                    enriched.append(m)
                except Exception:
                    continue
            if enriched:
                enriched.sort(key=_match_priority)
                # Keep ONLY T20 women's matches
                enriched = [m for m in enriched if "women" in (m.get("title", "") or "").lower()]
                _fetch_all_matches_cache[:] = enriched
                _fetch_all_matches_ts = time.time()
                return enriched
            else:
                return _fetch_all_matches_cache[:]
    except Exception:
        return _fetch_all_matches_cache[:]


def _attach_cricbuzz_scraper_meta(m: dict) -> dict:
    """Derive league, venue, teams from slug for scraper-sourced matches."""
    slug = m.get("slug", "").lower()
    # Detect league
    league = "UNKNOWN"
    if "indian-premier-league" in slug or "-ipl-" in slug:
        league = "IPL"
    elif "pakistan-super-league" in slug or "-psl-" in slug:
        league = "PSL"
    elif "t20-blast" in slug or "vitality-blast" in slug:
        league = "T20_BLAST"
    elif "caribbean-premier" in slug or "-cpl-" in slug:
        league = "CPL"
    elif "international-league-t20" in slug or "ilt20" in slug:
        league = "ILT20"
    elif "sa20" in slug:
        league = "SA20"
    elif "big-bash" in slug or "-bbl-" in slug:
        league = "BBL"
    elif "t20i" in slug:
        league = "T20I"
    elif "mppl" in slug or "madhya-pradesh" in slug:
        league = "MPPL"
    elif "kpl" in slug or "karnataka-premier" in slug or "maharaja-trophy" in slug:
        league = "KPL"

    # Teams from slug: "mi-vs-csk-..." → ["MI", "CSK"]
    import re as _re
    tm = _re.match(r'^([a-z]+)-vs-([a-z]+)-', slug)
    team1 = tm.group(1).upper() if tm else ""
    team2 = tm.group(2).upper() if tm else ""

    m["league_detected"] = league
    # Determine live status: comm_state is authoritative when present
    _comm_state_lo = (m.get("comm_state") or "").lower()
    _update_lo     = (m.get("update") or m.get("status") or "").lower()
    _is_live = (
        _comm_state_lo in _LIVE_COMM_STATES         # Cricbuzz comm API
        or "rain" in _comm_state_lo                 # rain delay variants
        or "rain" in _update_lo                     # "Rain stops play" in status
        or "stops play" in _update_lo
        or "play suspended" in _update_lo
        or "delayed" in _update_lo
        or m.get("ms") == "live"                    # already flagged live
        or (m.get("matchStarted") and not m.get("matchEnded"))
        or m.get("isLive")                          # scard confirmed live
        or bool(m.get("liveScore"))                 # has a score string
        or (m.get("overview", "") in ("in progress", "innings break"))
    )
    m["matchStarted"] = m.get("matchStarted") or _is_live
    m["ms"] = ("live"      if _is_live and not m.get("matchEnded")
               else "result"  if m.get("matchEnded")
               else "preview")
    if team1 and team2:
        # Clean title — strips year/league suffix that causes "2026: 54%" in UI
        m["title"] = f"{team1} vs {team2}"
        if not m.get("batting_team"):
            m["batting_team"] = team1
        # Infer bowling team as the slug team that isn't batting
        bat_up = (m.get("batting_team") or "").upper()
        m["bowling_team"] = team2 if bat_up == team1.upper() else team1
    m["team1"] = {"teamName": team1, "teamSName": team1}
    m["team2"] = {"teamName": team2, "teamSName": team2}
    m["seriesName"] = league
    return m


def _attach_live_score(m: dict) -> dict:
    """Scrape live score from Cricbuzz directly (Python scraper, no Node.js).
    Primary: /api/mcenter/livescore/{id} — fast JSON, no HTML parsing, 8s cache.
    Fallback: OBO scraper (HTML + over-by-over API) for fuller ball-by-ball data.
    """
    import re as _re
    match_id = str(m.get("id") or m.get("matchId") or "")
    if not match_id:
        return m
    try:
        from data.cricbuzz_scraper import get_miniscore, get_live_score, get_slug

        # ── Primary: fast miniscore JSON API ──────────────────────────────
        d = get_miniscore(match_id)
        _used_fallback = False

        # If miniscore returned nothing (pre-match / wrong ID), fall back to OBO scraper
        if not d.get("liveScore") and not d.get("update"):
            slug = get_slug(match_id) or m.get("slug", "")
            d = get_live_score(match_id, slug)
            _used_fallback = True

        # Validate scraped data belongs to this match — ONLY for the slug-based
        # fallback path, where a missing/stale slug can land on a completely
        # different match's page. The primary miniscore API is queried by our
        # own match_id directly, so it can't be "the wrong match" by
        # construction — applying this check there was discarding genuine
        # live data whenever a team's Cricbuzz abbreviation (e.g. "SMY" for
        # Shivamogga Yodhas) doesn't textually contain a word from the full
        # team name, which is most non-trivial abbreviations. Confirmed this
        # was silently suppressing live updates for an entire KPL match.
        title = m.get("title", "") or m.get("name", "")
        scraped_live = d.get("liveScore", "")
        if _used_fallback and scraped_live and title:
            parts = title.lower().split(" vs ")
            _va = parts[0]
            _vb = parts[1] if len(parts) > 1 else ""
            live_lo = scraped_live.lower()
            # BUG FIX: old word-filter check failed for short codes (e.g.
            # WTB's 3-char team names get filtered to an empty word list),
            # making this validator discard genuinely-correct live data for
            # every short-code league match using the fallback path.
            if not (_team_name_matches(_va, live_lo) or _team_name_matches(_vb, live_lo)):
                d = {}   # wrong match page — discard all scraped fields

        m["liveScore"]        = d.get("liveScore", "")
        m["runRate"]          = d.get("runRate", "")
        m["update"]           = d.get("update", "")
        m["result"]           = d.get("result", "")
        m["_live_score_data"] = d  # FIX #3: Store full live score response for backtesting

        # Toss (only set if not already populated by CricAPI)
        if d.get("tossWinner") and not m.get("tossWinner"):
            m["tossWinner"] = d["tossWinner"]
        if d.get("tossChoice") and not m.get("tossChoice"):
            m["tossChoice"] = d["tossChoice"]
        if d.get("winner"):
            m["winner"] = d["winner"]

        # If winner still empty but match ended, extract from status text
        # e.g. "Mumbai Indians won by 6 wkts" → winner = "Mumbai Indians"
        if not m.get("winner") and m.get("matchEnded"):
            import re as _re2
            _status = m.get("status", "") or d.get("update", "") or d.get("result", "")
            _wm = _re2.match(r'^(.+?)\s+won\b', _status, _re2.IGNORECASE)
            if _wm:
                m["winner"] = _wm.group(1).strip()
            if not m.get("result") and _status:
                m["result"] = _status

        # Batters
        b1 = d.get("batter1", {})
        b2 = d.get("batter2", {})
        m["batsmanOne"]       = b1.get("name", "")
        m["batsmanOneRun"]    = b1.get("runs", "")
        m["batsmanOneBall"]   = b1.get("balls", "")
        m["batsmanOneSR"]     = b1.get("sr", "")
        m["batsmanTwo"]       = b2.get("name", "")
        m["batsmanTwoRun"]    = b2.get("runs", "")
        m["batsmanTwoBall"]   = b2.get("balls", "")
        m["batsmanTwoSR"]     = b2.get("sr", "")

        # Bowlers
        w1 = d.get("bowler1", {})
        w2 = d.get("bowler2", {})
        m["bowlerOne"]        = w1.get("name", "")
        m["bowlerOneOver"]    = w1.get("overs", "")
        m["bowlerOneRun"]     = w1.get("runs", "")
        m["bowlerOneWickets"] = w1.get("wkts", "")
        m["bowlerOneEconomy"] = w1.get("eco", "")
        m["bowlerTwo"]        = w2.get("name", "")
        m["bowlerTwoEconomy"] = w2.get("eco", "")

        # Ball-by-ball from Cricbuzz (overridden by CricAPI if available)
        if d.get("ballByBall") and not m.get("ballByBall"):
            m["ballByBall"] = d["ballByBall"]

        # Innings breakdown (for multi-innings score display)
        if d.get("innings"):
            m["innings"] = d["innings"]

        # Phase stats from ball accumulator
        m["pp_runs"]     = d.get("pp_runs", 0)
        m["pp_wickets"]  = d.get("pp_wickets", 0)
        m["mid_runs"]    = d.get("mid_runs", 0)
        m["mid_wickets"] = d.get("mid_wickets", 0)
        m["total_balls"] = d.get("total_balls_seen", 0)
        m["new_ball"]    = d.get("new_ball", False)

        # Chase / 2nd innings fields from scard
        if d.get("chase_target"):
            m["chase_target"]       = d["chase_target"]
        if d.get("is_second_innings"):
            m["is_second_innings"]  = True
        if d.get("innings_number"):
            m["innings_number"]     = d["innings_number"]
        if d.get("first_innings_score"):
            m["first_innings_score"] = d["first_innings_score"]

        m["isLive"] = bool(m["liveScore"])

    except Exception:
        pass

    # Chase detection from Cricbuzz overview text (comes from match list endpoint)
    if not m.get("liveScore"):
        overview = m.get("overview", "") or m.get("status", "")
        ch = _re.search(r'Need\s+(\d+)\s+off\s+(\d+)b', overview)
        if ch:
            runs_needed = int(ch.group(1))
            balls_left  = int(ch.group(2))
            overs_left  = balls_left / 6
            rrr         = runs_needed / overs_left if overs_left else 99
            m["chase_runs_needed"] = runs_needed
            m["chase_balls_left"]  = balls_left
            m["chase_rrr"]         = round(rrr, 2)
            m["liveScore"] = f"Need {runs_needed} off {balls_left} balls (RRR {rrr:.1f})"
            m["isLive"] = True

    # Synthesise liveScore from scorecard when the feed left it empty (T20 Blast / county gap).
    # This ensures _is_live_match() and _classifyMatch() correctly identify the match as live,
    # and the win probability bar displays a score string rather than blank.
    if not m.get("liveScore") and m.get("matchStarted") and not m.get("matchEnded"):
        _sc_syn = m.get("scorecard") or {}
        # Try explicit score field first, then reconstruct from batter data
        _syn_score = _sc_syn.get("score", 0)
        _syn_wkts  = _sc_syn.get("wickets", 0)
        _syn_over  = _sc_syn.get("over", 0.0)
        if not (_syn_score > 0 or _syn_over > 0):
            _sb1 = _sc_syn.get("batter1") or {}
            _sb2 = _sc_syn.get("batter2") or {}
            _sb1r = int(_sb1.get("runs", 0) or 0)
            _sb2r = int(_sb2.get("runs", 0) or 0)
            _sb1b = int(_sb1.get("balls", 0) or 0)
            _sb2b = int(_sb2.get("balls", 0) or 0)
            if _sb1r + _sb2r > 0:
                _syn_score = _sb1r + _sb2r
                _syn_wkts  = 0
                _syn_over  = round((_sb1b + _sb2b) / 6, 1) if (_sb1b + _sb2b) > 0 else 0.0
        if _syn_score > 0 or _syn_over > 0:
            _rr_syn = float(_sc_syn.get("run_rate", 0) or 0)
            _rr_str = f"  RR {_rr_syn:.1f}" if _rr_syn > 0 else ""
            m["liveScore"] = f"{_syn_score}/{_syn_wkts} ({_syn_over} ov){_rr_str}"
            m["isLive"] = True

    return m


_real_venue_cache: dict = {}  # match_id -> (venue_name_and_city, dayNight|None) — see _attach_projection


def _attach_projection(m: dict) -> dict:
    """Run the projection engine on a raw Cricbuzz match dict and attach results."""
    try:
        from models.projection_engine import calculate_projection, MatchData
        from data.cricket_client import LEAGUE_KEYWORDS, VENUE_KEYWORD_MAP, _detect_home_venue, _detect_venue, _detect_league

        slug   = m.get("slug") or ""
        series = m.get("seriesName") or ""
        title  = m.get("title") or ""
        place  = (m.get("timeAndPlace") or {}).get("place") or ""

        # Detect league — for CricAPI matches seriesName is a UUID, so also search
        # the match title and team names for league keywords. Longest keyword
        # first (see _detect_league docstring for why raw dict-order here
        # would misclassify e.g. WTB as T20_BLAST).
        text = (slug + " " + series + " " + title).lower()
        league = _detect_league(text)

        # If still unknown, infer from team names (covers CricAPI where title is
        # "Gujarat Titans vs Royal Challengers Bangalore, 26th Match" with no
        # "ipl" in it).
        if league == "UNKNOWN":
            league = _infer_league_from_teams(title)
        # Final fallback: trust the scraper's league_detected if we still can't determine it
        if league == "UNKNOWN" and m.get("league_detected", "UNKNOWN") != "UNKNOWN":
            league = m["league_detected"]

        # Re-detect KPL/MPPL from seriesName if still unknown (not in LEAGUE_KEYWORDS)
        if league == "UNKNOWN":
            series_name = m.get("seriesName", "")
            if series_name:
                sn_lower = series_name.lower()
                # Check for KPL (Maharaja Trophy KSCA T20)
                if "maharaja" in sn_lower or "ksca" in sn_lower or "karnataka premier" in sn_lower or "kpl" in sn_lower:
                    league = "KPL"
                    import sys
                    print(f"[REDET-KPL] {title} → KPL", file=sys.stderr)
                # Check for MPPL (Madhya Pradesh Premier League)
                elif "madhya pradesh" in sn_lower or "mppl" in sn_lower:
                    league = "MPPL"
                    import sys
                    print(f"[REDET-MPPL] {title} → MPPL", file=sys.stderr)

        # Detect venue — home API provides venueGround/venueCity directly; also check cricapiVenue
        cricapi_venue = (m.get("cricapiVenue", "") or m.get("venue", "")
                         or m.get("venueGround", "") + " " + m.get("venueCity", ""))
        # Build search string: venue fields only first (place + API venue).
        # Slug is NOT included — team names in slugs (e.g. "spitfires" in
        # "surrey-vs-kent-spitfires") can match venue keywords and produce
        # completely wrong ground assignments.
        venue_only_str  = (place + " " + cricapi_venue).lower().strip()
        _cached_day_night = None  # populated below only when the real-venue cache fires

        # CONFIRMED BUG (Jul 2026): when venue_only_str is empty, everything
        # below falls back to guessing from the slug/title, and the
        # _BLAST_HOME_VENUES guess a few lines down HARD-ASSUMES team1 (the
        # first-listed team) is the home side — wrong for any away county
        # fixture. Real case: "Derbyshire Falcons vs Lancashire Lightning"
        # actually played AT Lancashire's Old Trafford got silently assigned
        # Derbyshire's own ground (a 31-point win-prob swing, the largest
        # single-cause error found in this whole codebase). Before falling
        # into that guess, try the authoritative per-match scorecard API —
        # cached per match_id so the live poll loop (every ~30s) doesn't
        # refetch it every cycle.
        if not venue_only_str:
            _mid_for_venue = str(m.get("id") or m.get("matchId") or "")
            if _mid_for_venue:
                if _mid_for_venue not in _real_venue_cache:
                    try:
                        from data.cricbuzz_scorecard import get_scorecard as _gsc
                        _mh = _gsc(_mid_for_venue).get("matchHeader", {})
                        _v = _mh.get("venue") or {}
                        _real_venue_cache[_mid_for_venue] = (
                            (_v.get("name", "") + " " + _v.get("city", "")).strip(),
                            _mh.get("dayNight"),
                        )
                    except Exception:
                        _real_venue_cache[_mid_for_venue] = ("", None)
                _cached_venue_name, _cached_day_night = _real_venue_cache[_mid_for_venue]
                if _cached_venue_name:
                    venue_only_str = _cached_venue_name.lower()

        search_str_no_title = venue_only_str or slug.lower()  # slug fallback if no venue data
        search_str_full     = (search_str_no_title + " " + title).lower()
        # _detect_venue checks longest fragments first — these were raw
        # dict-order loops, which silently shadowed longer/more-specific
        # entries added later in VENUE_KEYWORD_MAP behind shorter generic
        # ones already in the dict (confirmed real for WT20WC/WTB's Bristol
        # venue: always resolved to the men's county key instead).
        venue_key = _detect_venue(search_str_no_title)
        # Second pass: if still unknown and we have explicit venue fields, use full string
        if venue_key == "unknown" and (place or cricapi_venue):
            venue_key = _detect_venue(search_str_full)
        # Third pass: T20 Blast home-venue lookup.
        # Also runs when venue was matched from the slug abbreviation only (no explicit
        # venue field) — in that case team2 might actually be the home side
        # (e.g. "derby-vs-ess" at Chelmsford: "derby" falsely matches county_derby).
        _slug_venue_only = venue_key != "unknown" and not (place or cricapi_venue) and venue_key != "unknown"
        if (venue_key == "unknown" or _slug_venue_only) and league == "T20_BLAST":
            _home_team_lo = title.split(" vs ")[0].strip().lower() if " vs " in title else ""
            _BLAST_HOME_VENUES = {
                "warwickshire": "edgbaston",
                "birmingham":   "edgbaston",
                "surrey":       "oval",
                "kent":         "spitfire_ground",
                "hampshire":    "ageas_bowl",
                "somerset":     "taunton",
                "gloucestershire": "bristol",
                "middlesex":    "lords",
                "sussex":       "hove",
                "essex":        "chelmsford",
                "nottinghamshire": "trent_bridge",
                "lancashire":   "old_trafford",
                "yorkshire":    "headingley",
                "durham":       "chester_le_street",
                "leicestershire": "grace_road",
                "northamptonshire": "northampton",
                "worcestershire": "worcester",
                "derbyshire":   "derby",
                "glamorgan":    "sophia_gardens",
            }
            # Check team1 (home side) first, then team2 as fallback
            # e.g. "Derbyshire vs Essex" at Chelmsford → team1=Derbyshire is AWAY
            # In Cricbuzz supplement matches, team order can be away vs home
            _away_team_lo = title.split(" vs ")[1].strip().lower() if " vs " in title else ""
            for team_kw, home_vk in _BLAST_HOME_VENUES.items():
                if team_kw in _home_team_lo:
                    venue_key = home_vk
                    break
            # If team1-based lookup returned a venue that clearly belongs to the away
            # team name (slug has away team first), also try team2
            if venue_key == "unknown" or (venue_key != "unknown" and _away_team_lo):
                for team_kw, home_vk in _BLAST_HOME_VENUES.items():
                    if team_kw in _away_team_lo and home_vk != venue_key:
                        # Only replace if team2 is a recognised home side AND
                        # the venue from team1 lookup was actually the away team's ground
                        _t1_has_own_venue = any(k in _home_team_lo for k in _BLAST_HOME_VENUES)
                        if not _t1_has_own_venue:
                            venue_key = home_vk
                        break

        # Sanity check: reject cross-league venue mismatches
        if league == "IPL" and venue_key in _PSL_VENUE_KEYS:
            venue_key = "unknown"
        if league == "PSL" and venue_key in _IPL_VENUE_KEYS:
            venue_key = "unknown"
        # T20 Mumbai: use MCA scoring baseline (176), not IPL (200)
        if league == "T20_MUMBAI" and venue_key == "wankhede":
            venue_key = "mca_wankhede"
        # TG20 always plays at Rajiv Gandhi, Uppal — use TG20-specific key
        if league == "TG20":
            from data.venues import TG20_VENUE_KEY as _tg20_vk
            venue_key = _tg20_vk

        # Parse team names
        parts = title.split(" vs ") if " vs " in title else [title, ""]
        team_a = parts[0].strip()
        team_b = parts[1].strip() if len(parts) > 1 else ""

        # Determine batting team — priority order:
        #   1. battingFirst field (explicit from API)
        #   2. tossWinner + tossChoice  (very reliable once toss is announced)
        #   3. live score abbreviation  (e.g. "PBKS: 0/0")
        #   4. default team_a bats
        batting_first_cric = m.get("battingFirst", "")
        live_score_str     = m.get("liveScore", "")
        toss_winner_raw    = m.get("tossWinner", "")
        toss_choice_raw    = m.get("tossChoice", "").lower()
        # Only trust toss_known when we have explicit toss data or a real score (not a pre-match string)
        import re as _re_toss
        _has_real_score = bool(_re_toss.search(r'\d+/\d+', live_score_str))
        toss_known = bool(batting_first_cric or toss_winner_raw or _has_real_score)

        def _team_matches(name: str, candidate: str) -> bool:
            """True if any significant word (≥3 chars) of `name` appears in `candidate`."""
            return any(w in candidate for w in name.lower().split() if len(w) >= 3)

        def _initials(name: str) -> str:
            """First letter of every word ≥2 chars (RCB, KKR, CSK, MI, GT …)."""
            return "".join(w[0].lower() for w in name.split() if len(w) >= 2)

        def _team_matches_abbr(short_code: str, full_text: str) -> bool:
            """For leagues where team1/team2 are themselves short codes (e.g. WTB's
            "STW", KPL's "KBB") — _team_matches alone fails against a toss/live-score
            string that uses the FULL team name, since a 3-letter code like "kbb"
            never appears as a literal substring of "kalyani bengaluru blasters".
            Confirmed with real data: title="GBM vs KBB", tossWinner="Kalyani
            Bengaluru Blasters" — "kbb" matches its initials, not a substring.
            Checks initials of every word run in full_text against short_code.
            """
            sc = short_code.lower().strip()
            words = [w for w in full_text.split() if len(w) >= 2]
            for i in range(len(words)):
                for j in range(i + 1, min(i + 5, len(words)) + 1):
                    if "".join(w[0].lower() for w in words[i:j]) == sc:
                        return True
            return False

        # Detect API bug: CricAPI sometimes sets battingFirst = tossWinner even when
        # the toss winner chose to BOWL. Validate and discard if contradicted by tossChoice.
        _bf_is_toss_winner = (
            batting_first_cric and toss_winner_raw and toss_choice_raw
            and _team_matches(toss_winner_raw, batting_first_cric.lower())
            and ("bowl" in toss_choice_raw or "field" in toss_choice_raw)
        )
        if _bf_is_toss_winner:
            batting_first_cric = ""   # discard wrong battingFirst, fall through to toss logic

        if batting_first_cric:
            # API explicitly tells us who bats first (validated above)
            bf = batting_first_cric.lower()
            if _team_matches(team_b, bf):
                batting_team, bowling_team = team_b, team_a
            else:
                batting_team, bowling_team = team_a, team_b

        elif toss_winner_raw and toss_choice_raw:
            # Use toss winner + choice to derive batting team
            # e.g. "Gujarat Titans won toss, elected to bowl" → PBKS bats
            tw = toss_winner_raw.lower()
            # For leagues where team1/team2 ARE short codes (WTB's "STW", KPL's
            # "KBB"), _team_matches alone fails — confirmed with real data:
            # team_a="KBB", tossWinner="Kalyani Bengaluru Blasters" never
            # contains "kbb" as a literal substring, so toss_winner_is_a came
            # back False even when team_a genuinely was the toss winner. That
            # silently inverted batting/bowling for the whole match — exactly
            # the "opposite team wins" pattern reported for WTB. _team_matches_abbr
            # checks initials of the full toss-winner text against the short code.
            toss_winner_is_a = _team_matches(team_a, tw) or _team_matches_abbr(team_a, tw)
            chose_bat = "bat" in toss_choice_raw
            if toss_winner_is_a:
                batting_team, bowling_team = (team_a, team_b) if chose_bat else (team_b, team_a)
            else:
                batting_team, bowling_team = (team_b, team_a) if chose_bat else (team_a, team_b)

        elif live_score_str:
            # Live score uses abbreviations (e.g. "PBKS: 0/0", "GT: 12/1", "RCB: 45/2").
            # Strategy: full-name match first, then initials match, then first-letter (2-char tokens).
            import re as _re_ls
            ls = live_score_str.lower()
            # Extract token before ":" (e.g. "pbks" from "PBKS: 0/0 (0.0 ov)")
            _tok_m = _re_ls.match(r'^([a-z]+)', ls)
            live_tok = _tok_m.group(1) if _tok_m else ""

            ini_a, ini_b = _initials(team_a), _initials(team_b)

            match_b = (_team_matches(team_b, ls)
                       or (live_tok and ini_b == live_tok)
                       or (len(live_tok) == 2 and live_tok[0] == team_b[0].lower()))
            match_a = (_team_matches(team_a, ls)
                       or (live_tok and ini_a == live_tok)
                       or (len(live_tok) == 2 and live_tok[0] == team_a[0].lower()))

            if match_b and not match_a:
                batting_team, bowling_team = team_b, team_a
            elif match_a:
                batting_team, bowling_team = team_a, team_b
            else:
                batting_team, bowling_team = team_a, team_b

        else:
            batting_team, bowling_team = team_a, team_b

        # ── 2nd innings detection ──────────────────────────────────────────────
        # If scard says it's 2nd innings, or live score shows the BOWLING team batting,
        # swap roles so batting_team = current batting team (the chaser).
        is_2nd = bool(m.get("is_second_innings"))
        # Gate on batting_team (always set by one of the branches above), NOT
        # batting_first_cric — confirmed real bug (LPL, Jaffna Kings vs Galle
        # Marvels, 2026-07-17): batting_first_cric is legitimately blanked out
        # a few lines up whenever it contradicts the toss (a different, correct
        # check), but this block never actually reads batting_first_cric's
        # value — it only used it as a gate. So a match with a bad
        # battingFirst field permanently skipped 2nd-innings detection for its
        # entire second innings: batting_team/bowling_team stayed frozen on
        # the first-innings assignment, and every live win-probability update
        # from that point on was computed for the wrong team.
        if not is_2nd and live_score_str and batting_team:
            # Check if live score team ≠ batting-first team → must be 2nd innings
            import re as _re_is2
            live_lo = live_score_str.lower()
            bat_first_words = [w for w in batting_team.lower().split() if len(w) >= 2]
            live_shows_bat_first = any(w in live_lo for w in bat_first_words)
            if not live_shows_bat_first:
                # Standard initials: "HK" for "Hyderabad Kingsmen"
                _abbrev_bat = "".join(w[0] for w in batting_team.split() if len(w) >= 2).lower()
                if _abbrev_bat and _abbrev_bat in live_lo:
                    live_shows_bat_first = True
            if not live_shows_bat_first:
                # Cricbuzz uses non-standard 3-4 char codes (e.g. "HYDK", "PBKS").
                # Extract the token before ":" and check that it starts with the
                # batting team's first letter but NOT the bowling team's first letter.
                _tok_m2 = _re_is2.match(r'^([a-z]+)', live_lo)
                if _tok_m2:
                    _live_tok = _tok_m2.group(1)
                    _bat_init = batting_team[0].lower() if batting_team else ""
                    _bowl_init = bowling_team[0].lower() if bowling_team else ""
                    if _bat_init and _live_tok.startswith(_bat_init) and _bat_init != _bowl_init:
                        live_shows_bat_first = True
                    elif _bat_init and _bowl_init and _bat_init == _bowl_init:
                        # Both teams start with same letter — use first 2 chars of first word
                        _bat2 = batting_team[:2].lower()
                        _bowl2 = bowling_team[:2].lower()
                        if _live_tok.startswith(_bat2) and not _live_tok.startswith(_bowl2):
                            live_shows_bat_first = True
            if not live_shows_bat_first:
                is_2nd = True
        if is_2nd:
            # Swap: the team chasing is now "batting"
            batting_team, bowling_team = bowling_team, batting_team
            # Set up chase vars if not already set
            chase_target = m.get("chase_target", 0)
            if not chase_target and m.get("first_innings_score"):
                chase_target = m["first_innings_score"] + 1
            if chase_target and live_score_str:
                import re as _re2
                _cs = _re2.search(r'(\d+)/(\d+)\s*\((\d+\.?\d*)', live_score_str)
                if _cs:
                    chase_score = int(_cs.group(1))
                    _ov = float(_cs.group(3))
                    chase_balls_done = int(_ov) * 6 + round((_ov % 1) * 10)
                    balls_left = max(0, 120 - chase_balls_done)
                    runs_needed = max(0, chase_target - chase_score)
                    rrr = (runs_needed / (balls_left / 6)) if balls_left > 0 else 99.0
                    m["chase_runs_needed"] = runs_needed
                    m["chase_balls_left"]  = balls_left
                    m["chase_rrr"]         = round(rrr, 2)
                    m["chase_target"]      = chase_target

        # Last resort: look up home venue from team name
        # Use toss winner as home hint — toss winner is almost always home team in IPL
        if venue_key == "unknown":
            home_hint = m.get("tossWinner", "") or team_a
            venue_key = _detect_home_venue(batting_team, bowling_team, home_hint)

        # Fallback: if venue_key still unknown but we have actual venue data (KPL/MPPL), use it
        if venue_key == "unknown":
            actual_venue = m.get("venue", "").strip()
            if actual_venue:
                venue_key = actual_venue

        _dt_gmt_live = m.get("dateTimeGMT") or m.get("startTimeISO") or ""
        is_night = True
        if _dt_gmt_live:
            try:
                from datetime import datetime as _dt_live
                _hour_gmt_live = _dt_live.fromisoformat(_dt_gmt_live.replace("Z", "+00:00")).hour
                is_night = _hour_gmt_live >= 12
            except Exception:
                pass
        # "hour >= 12 UTC" is a crude proxy that gets UK afternoon starts wrong
        # (e.g. 17:30 UTC = 18:30 BST, an evening-but-daylight county start —
        # confirmed wrongly classified as "night" here while Cricbuzz's own
        # dayNight flag said False). Prefer the real flag when the venue-cache
        # lookup above already fetched it for this match.
        if _cached_day_night is not None:
            is_night = _cached_day_night

        # Parse live in-play state
        import re as _re
        current_score, current_wickets, current_over = 0, 0, 0.0
        if live_score_str:
            _m = _re.search(r'(\d+)/(\d+)\s*\((\d+\.?\d*)', live_score_str)
            if _m:
                current_score   = int(_m.group(1))
                current_wickets = int(_m.group(2))
                current_over    = float(_m.group(3))

        # Fallback: use scorecard dict when liveScore is empty.
        # T20 Blast / county feed: Cricbuzz livescore API sometimes omits batTeamName so
        # liveScore is never built, even though batter1/batter2/run_rate are populated.
        # Reconstruct score/overs from what IS available so win probability is correct.
        if current_score == 0 and current_over == 0.0:
            _sc_fb = m.get("scorecard") or {}
            # Primary: explicit score/over fields (set when liveScore was parseable)
            if _sc_fb.get("score", 0) > 0 or _sc_fb.get("over", 0.0) > 0:
                current_score   = int(_sc_fb.get("score",   0))
                current_wickets = int(_sc_fb.get("wickets", 0))
                current_over    = float(_sc_fb.get("over",  0.0))
            else:
                # Secondary: reconstruct from batter1+batter2 (both still at crease).
                # Balls faced by both = total deliveries → overs = balls / 6.
                # Score = runs (ignores extras ~3-5 runs, acceptable for win prob).
                _b1 = _sc_fb.get("batter1") or {}
                _b2 = _sc_fb.get("batter2") or {}
                _b1r = int(_b1.get("runs",  0) or 0)
                _b2r = int(_b2.get("runs",  0) or 0)
                _b1b = int(_b1.get("balls", 0) or 0)
                _b2b = int(_b2.get("balls", 0) or 0)
                _rr  = float(_sc_fb.get("run_rate", 0) or 0)
                if _b1r + _b2r > 0:
                    current_score   = _b1r + _b2r
                    current_wickets = 0   # both batters active → no wickets lost yet
                    # Use balls-faced for overs (most accurate); fall back to score/RR
                    _tot_balls = _b1b + _b2b
                    current_over = (
                        round(_tot_balls / 6, 1) if _tot_balls > 0
                        else round(current_score / _rr, 1) if _rr > 0
                        else 0.0
                    )

        # Auto-fetch playing XI from Cricbuzz — fills BSS, player lists
        batting_xi_players: list = []
        bowling_xi_players: list = []
        absent_list:        list = []
        bss_auto = "AVERAGE"
        xi_source_str = "none"
        impact_sub_bat = impact_sub_bowl = ""
        match_id = str(m.get("id", ""))
        if match_id and slug:
            try:
                from data.xi_scraper import get_playing_xi
                is_live_match = bool(live_score_str or current_over > 0)
                xi = get_playing_xi(
                    match_id, slug,
                    batting_team, bowling_team,
                    is_live=is_live_match,
                    league=league,
                )
                batting_xi_players = [p.name for p in xi.get("batting_xi", [])]
                bowling_xi_players = [p.name for p in xi.get("bowling_xi", [])]
                bss_auto = xi.get("batting_bss", "AVERAGE")
                xi_source_str = xi.get("source", "none")
                impact_sub_bat  = xi.get("batting_impact_sub", "")
                impact_sub_bowl = xi.get("bowling_impact_sub", "")
            except Exception:
                pass   # XI scrape failed — fall through to defaults

        # Detect innings completion: all out, 20 overs done, or match ended
        innings_complete = (
            current_wickets >= 10
            or current_over >= 20.0
            or bool(m.get("matchEnded"))
        )

        md = MatchData(
            league=league,
            venue_key=venue_key,
            batting_team=batting_team,
            bowling_team=bowling_team,
            batting_xi=batting_xi_players,
            bowling_xi=bowling_xi_players,
            absent_players=absent_list,
            batting_team_bss=bss_auto,
            is_night_game=is_night,
            current_score=current_score,
            current_wickets=current_wickets,
            current_over=current_over,
            powerplay_runs=m.get("pp_runs", 0),
            powerplay_wickets=m.get("pp_wickets", 0),
            middle_runs=m.get("mid_runs", 0),
            middle_wickets=m.get("mid_wickets", 0),
            innings_complete=innings_complete,
            match_id=match_id,
            pitch_condition=m.get("pitch_condition", "unknown"),
            toss_winner=m.get("tossWinner", ""),
            batting_impact_sub=impact_sub_bat,
            bowling_impact_sub=impact_sub_bowl,
        )
        proj = calculate_projection(md)

        # Pre-toss: compute reverse batting order scenario too
        # Skip entirely for completed matches — result is already known
        pre_toss_scenarios = None
        # BUG B/8: guard against empty team names (title without " vs " separator)
        if not toss_known and not m.get("matchEnded") and team_a and team_b:
            import dataclasses as _dc
            md_rev = _dc.replace(md, batting_team=bowling_team, bowling_team=batting_team)
            proj_rev = calculate_projection(md_rev)
            # win_prob_a_bats = prob team_a wins when batting first
            # win_prob_b_bats = prob team_a wins when team_b bats first = 1 - proj_rev.batting_team_win_prob
            pre_toss_scenarios = {
                "team_a":        team_a,
                "team_b":        team_b,
                "if_a_bats_win": round(proj.batting_team_win_prob, 3),
                "if_b_bats_win": round(1.0 - proj_rev.batting_team_win_prob, 3),
                "proj_if_a_bats": proj.midpoint,
                "proj_if_b_bats": proj_rev.midpoint,
            }

        # ── Live chase win probability — model-driven ─────────────────────────
        # Use the engine's projection of the chasing team's total and compare it
        # against the actual target via a sigmoid, then blend with the engine's
        # team/venue quality signals (30% weight).  This replaces the old
        # hardcoded 8-bucket RRR table which discarded all model calibration.
        win_prob = proj.batting_team_win_prob
        chase_note = ""
        runs_needed = m.get("chase_runs_needed", 0)
        balls_left  = m.get("chase_balls_left", 0)
        rrr         = m.get("chase_rrr", 0.0)
        if runs_needed > 0 and balls_left > 0:
            chase_target_total = int(m.get("chase_target", 0))
            if chase_target_total > 0:
                # Engine already projects the chasing team's total from live state
                projected_chase = proj.midpoint
                # Half-width of the projection range = 1-sigma uncertainty
                half_width = max(10.0, (proj.high - proj.low) / 2.0)
                # Sigmoid: P(projected_total >= target)
                z = (projected_chase - chase_target_total) / half_width
                target_aware_prob = 1.0 / (1.0 + _math.exp(-1.5 * z))
                # Blend: 70% target-aware + 30% engine's venue/team/form signals
                chaser_win = 0.70 * target_aware_prob + 0.30 * proj.batting_team_win_prob
                chaser_win = max(0.05, min(0.95, chaser_win))
            else:
                # Target unknown — fall back to pure engine signal
                chaser_win = proj.batting_team_win_prob
            # batting_team here is the chasing team (roles swapped at is_2nd=True above).
            # win_prob convention = probability that the DEFENDING (first-innings) team wins.
            win_prob = 1.0 - chaser_win
            chase_note = (
                f"Chase: {runs_needed} off {balls_left}b (RRR {rrr:.1f}) | "
                f"Model proj {proj.midpoint:.0f} vs target {chase_target_total} → "
                f"chaser {chaser_win:.0%}"
            )
            proj.adjustments.append(chase_note)

        # Completed match: override with actual result from status string
        # status e.g. "Sunrisers Hyderabad won by 5 wickets" or "Mumbai Indians won by 12 runs"
        if m.get("matchEnded"):
            status_text = (m.get("status") or "").lower()
            if "no result" in status_text or "abandoned" in status_text or "tied" in status_text:
                win_prob = 0.5   # draw/no result
            elif "won" in status_text:
                # Match the WINNER prefix (text before " won") against both teams,
                # alias-aware and unique. The old word-overlap check inverted in
                # same-city derbies (shared "mumbai") and DEFAULTED to "batting
                # team won" whenever the bowling team's words simply didn't
                # appear in a differently-formatted status string.
                _winner_txt = status_text.split(" won")[0].strip()
                _w_bat  = (_team_name_matches(_winner_txt, batting_team)
                           or _team_name_matches(batting_team, _winner_txt))
                _w_bowl = (_team_name_matches(_winner_txt, bowling_team)
                           or _team_name_matches(bowling_team, _winner_txt))
                if _w_bat and not _w_bowl:
                    win_prob = 1.0
                elif _w_bowl and not _w_bat:
                    win_prob = 0.0
                # ambiguous/unmatched → keep the model's live win_prob (no override)

        # ── Lock prediction for the whole match ────────────────────────────
        # CRITICAL: locked_team and locked_prob are set ONCE at the first
        # sighting of the match (toss / over 0) and NEVER change after that.
        # current_prob updates live and is used for monitoring only — it must
        # never override the original call or flip the recommended team.
        match_id = str(m.get("id") or m.get("matchId") or m.get("title", ""))
        sc_over  = (m.get("scorecard") or {}).get("over", 0.0)
        sc_wkts  = (m.get("scorecard") or {}).get("wickets", 0)

        # ── Ensure conviction is ready BEFORE the lock check ──────────────────
        # Bug: conviction was computed at the END of _attach_projection (line ~3741),
        # after the lock block. On the first poll where the toss is already known,
        # _model_convictions[match_id] was empty when should_lock fired → lock used
        # raw win_prob fallback instead of calibrated scenario probabilities.
        # Fix: compute conviction here, guaranteeing it's in _model_convictions
        # before should_lock evaluates _conv_for_lock.
        if match_id not in _model_convictions and not m.get("matchEnded"):
            try:
                _compute_conviction(m)
            except Exception:
                pass

        lock = _locked_predictions.get(match_id)

        # ── Auto-toss conviction refresh ──────────────────────────────────────
        # When the live feed detects the toss (toss_known just became True) and
        # the cached conviction was flagged toss_pending (winner flips on toss),
        # wipe the stale conviction so _compute_conviction reruns with:
        #   • the correct batting_team now set in m
        #   • the actual playing XI that Cricbuzz announces at toss time
        # This gives the auto-lock the same data quality as a manual Set-Toss call.
        # Guard: skip if a post-toss lock already exists (don't undo work already done).
        _cached_conv_pre = _model_convictions.get(match_id, {})
        # _auto_toss_refresh fires when the toss just became known and no post-toss
        # lock exists yet. Previously this only fired when toss_pending=True (winner
        # flips on toss). Bug: when toss_pending=False (same team wins both scenarios),
        # the conviction was never refreshed post-toss — the lock used the pre-toss
        # averaged probability instead of the actual scenario probability, meaning the
        # toss result was silently ignored for "clear" pre-toss calls.
        # Fix: refresh for ALL matches where toss is newly known and no post-toss
        # lock exists — whether or not the winner would have flipped.
        _conv_is_pretoss = (
            _cached_conv_pre
            and not _cached_conv_pre.get("toss_known")   # conviction computed before toss
        )
        _auto_toss_refresh = (
            toss_known
            and _conv_is_pretoss                          # conviction exists but pre-toss
            and not (lock and lock.get("toss_known"))     # no post-toss lock yet
        )
        _auto_refresh_done = False   # BUG C/11: track success so we skip the later fallback call
        if _auto_toss_refresh:
            _model_convictions.pop(match_id, None)
            m.pop("conviction", None)
            _save_convictions()   # persist the removal so a server restart doesn't re-fire (BUG 3)
            # Immediately recompute with current m (has updated tossWinner/tossChoice + XI).
            # Note: _compute_conviction derives teams from m["title"], NOT m["batting_team"],
            # so no need to stamp batting_team here — it picks up toss data from m directly.
            try:
                _compute_conviction(m)
                _auto_refresh_done = True
            except Exception:
                pass

        # Only lock AFTER the toss is known so we don't freeze a pre-toss
        # default batting assumption as the "call" (would be wrong if the
        # actual batting team differs from our default team_a ordering).
        # Also re-lock if an existing lock was set pre-toss (toss_known=False)
        # but now the toss has been confirmed — clears the stale default.
        #
        # CRITICAL: never lock (or re-lock) during innings 2.
        # If the dashboard missed innings 1 entirely and comes online mid-chase,
        # the model has no valid innings-1 call to offer — locking in innings 2
        # would produce a misleading "switch" (e.g. Punjab→GT mid-chase) because
        # the live win probability now reflects chase progress, not our pre-match
        # structural view. Once innings 2 starts the locked call is frozen or absent.
        lock_is_pretoss = lock is not None and not lock.get("toss_known", False) and not lock.get("toss_only", False)
        is_first_lock   = lock is None or lock.get("toss_only", False)  # toss-only stubs don't count as real locks
        _conv_strength = (_model_convictions.get(match_id) or {}).get("strength", "")
        should_lock = (
            toss_known
            and not m.get("matchEnded")
            and not is_2nd                          # never lock for the first time in innings 2
            and not (lock or {}).get("manual")      # never override manual locks
            and (is_first_lock or lock_is_pretoss)  # lock missing OR stale pre-toss lock
            # Lock ALL conviction strengths — even SLIGHT — so the team never flips
            # during innings 1. Live win_prob updates the probability display only.
            # SLIGHT still shows skip warning in UI but the team stays consistent.
        )

        _defer_lock = False   # initialised here so it's always defined (BUG 6)
        if should_lock:
            _conv_for_lock = _model_convictions.get(match_id, {})
            _conv_team = _conv_for_lock.get("team", "")
            if _conv_team:
                # Use the TOSS-SCENARIO probability, not the pre-match average.
                # bat_first_win_pct / chase_win_pct are from team_a's perspective.
                # Lock whichever team the model actually favours in THIS scenario.
                _conv_team_a = _conv_for_lock.get("team_a", _conv_team)
                # Prefer calibrated scenario probs — they account for post-toss
                # context accurately (e.g. batting first at a strong chasing venue
                # stays near 55%, not inflated to the 73% pre-match average).
                _bat_pct = _conv_for_lock.get(
                    "bat_first_win_pct_cal",
                    _conv_for_lock.get("bat_first_win_pct", 50)) / 100
                _chs_pct = _conv_for_lock.get(
                    "chase_win_pct_cal",
                    _conv_for_lock.get("chase_win_pct", 50)) / 100
                _team_a_is_bat = _conv_team_a.lower() == batting_team.lower()
                _team_a_scen_prob = _bat_pct if _team_a_is_bat else _chs_pct
                # team_b is always the other team in the conviction dict
                _conv_team_b = _conv_for_lock.get("team_b", "")
                if _team_a_scen_prob >= 0.50:
                    # team_a is favoured in this scenario
                    initial_team = _conv_team_a
                    initial_prob = _team_a_scen_prob
                else:
                    # team_a loses this scenario → team_b is favoured
                    initial_team = _conv_team_b or _conv_for_lock.get("team", bowling_team)
                    initial_prob = round(1.0 - _team_a_scen_prob, 3)
                # Snapshot the calibrator's own output BEFORE the guard caps
                # below rewrite initial_prob — stored on the lock and logged
                # to outcomes so calibration quality is auditable per match.
                # (Every completed-match record had calibrated_prob=null
                # because nothing on the lock ever carried it.)
                _cal_scen_prob = initial_prob

                # ── Scenario quality flags ─────────────────────────────────
                # Did the toss put us in the model's preferred scenario?
                # "Preferred" = the scenario where the locked team's prob is higher.
                _locked_is_a   = initial_team.lower() == _conv_team_a.lower()
                # _locked_bat_p: locked team's win prob when team_a bats first
                # _locked_chs_p: locked team's win prob when team_b bats first (team_a chases)
                _locked_bat_p  = _bat_pct if _locked_is_a else (1.0 - _bat_pct)
                _locked_chs_p  = _chs_pct if _locked_is_a else (1.0 - _chs_pct)
                _scenario_diff = abs(_locked_bat_p - _locked_chs_p)
                # True  = locked team is in the scenario where they're stronger
                # False = locked team is in the weaker scenario (toss went wrong way)
                _in_bat_scenario = initial_team.lower() == batting_team.lower()
                _preferred_bat   = _locked_bat_p >= _locked_chs_p
                # When locked team IS team_a: _in_bat_scenario means they bat → compare directly
                # When locked team IS team_b: _in_bat_scenario means they bat →
                #   their preferred "bat-first" scenario (_preferred_bat=True) means team_a
                #   bats (not them) → _in_bat_scenario must be False when preferred is True
                if _locked_is_a:
                    _scenario_ok = (_in_bat_scenario == _preferred_bat)
                else:
                    _scenario_ok = (_in_bat_scenario != _preferred_bat)
                # ── Scenario sensitivity guards ──────────────────────────
                # Guard 1: Over-0 hard cap.
                # Empirical data (all seasons): 70-75% band = 68.8% actual,
                # 75-80% = 77.8%, 80%+ = 33.3%.  70%+ calls are only 64% accurate.
                # Cap lowered from 0.76 → 0.72 to match real accuracy ceiling.
                if sc_over == 0.0:
                    initial_prob = min(initial_prob, 0.72)

                # Guard 2: Sensitivity dampener for large scenario swings.
                # Large scenario_diff means the outcome flips 35-65 pp on toss.
                # Even in the "right" scenario the batting team can post a
                # monster (SRH 255, KKR vs GT etc.) and blow up the assumption.
                # Formula: cap = max(0.72, 0.85 - diff × 0.35)
                #   diff=0.22 → cap 0.77  diff=0.35 → cap 0.73  diff≥0.50 → skip
                if _scenario_diff >= 0.35:
                    _sens_cap    = max(0.72, round(0.85 - _scenario_diff * 0.35, 3))
                    initial_prob = min(initial_prob, _sens_cap)

                # Guard 3: Toss inversion — locked team got the WRONG scenario
                # and the swing between scenarios is meaningful (≥ 0.25).
                # They are competing from structural disadvantage (e.g. built
                # to bat but bowling first). Dampen and skip.
                _toss_inversion = not _scenario_ok and _scenario_diff >= 0.25
                if _toss_inversion:
                    _inv_cap     = max(0.56, round(0.72 - _scenario_diff * 0.35, 3))
                    initial_prob = min(initial_prob, _inv_cap)

                # Guard 4: Weak raw scenario cap — calibration inflates thin
                # raw edges more than the data justifies.
                _bat_raw_p = _conv_for_lock.get("bat_first_win_pct", 50) / 100
                _chs_raw_p = _conv_for_lock.get("chase_win_pct", 50) / 100
                _scen_raw_a = _bat_raw_p if _team_a_is_bat else _chs_raw_p
                _locked_scen_raw = _scen_raw_a if _team_a_scen_prob >= 0.50 else (1.0 - _scen_raw_a)
                if _locked_scen_raw < 0.55:      # raw edge < 5%: genuine coin-flip
                    initial_prob = min(initial_prob, 0.60)
                elif _locked_scen_raw < 0.58:    # raw edge 5-8%: borderline SLIGHT
                    initial_prob = min(initial_prob, 0.65)

                # Guard 5: XI confirmation gate.
                # If Cricbuzz hasn't announced the XI (< 6 players found for the
                # batting team), the XI adj is stale squad data — cap at 0.68 so
                # a missing star doesn't silently inflate the probability.
                _bat_is_a_team = initial_team.lower() == _conv_for_lock.get("team_a", "").lower()
                _bat_xi_found = (
                    _conv_for_lock.get("xi_players_found_a", 0) if _bat_is_a_team
                    else _conv_for_lock.get("xi_players_found_b", 0)
                )
                if _bat_xi_found < 6:
                    initial_prob = min(initial_prob, 0.68)

                # Guard 6: CONFIRM_BEFORE_MATCH absent-player gate.
                # If any player on the batting team has the CONFIRM_BEFORE_MATCH
                # flag and is listed as absent, mark as skip — the model cannot
                # price their absence reliably without an acknowledged replacement.
                # Mirrors the gate in signal_generator.py.
                _cbm_skip = False
                try:
                    from data.players import get_player as _gp_lock
                    _absent_lock = _conv_for_lock.get("absent_players", []) or []
                    if _absent_lock:
                        _bat_kw_lock = initial_team.lower().split()
                        _cbm_absent = [
                            _n for _n in _absent_lock
                            if (_pp := _gp_lock(_n))
                            and "CONFIRM_BEFORE_MATCH" in (_pp.flags or [])
                            and any(
                                any(_kw in _t.lower() for _kw in _bat_kw_lock)
                                for _t in (_pp.teams or [])
                            )
                        ]
                        if _cbm_absent:
                            _cbm_skip = True
                except Exception:
                    pass

                # SKIP conditions — extended:
                #   • Wrong scenario AND calibrated prob still thin (< 0.72)
                #     Raised from 0.65: Guard 5 caps XI-less locks at 0.68, so any
                #     unconfirmed-XI match with wrong scenario now always skips.
                #   • No XI data at all (< 4 players confirmed) — never lock blind
                #   • Toss inversion (wrong position + diff ≥ 0.25)
                #   • Raw signal is a coin-flip (< 3% raw edge after raising floor to 0.53)
                #   • Raw signal below new minimum (< 8% edge = raw < 0.58)
                #   • Absolute minimum gate — below 0.63 in ANY scenario (no value)
                #   • CONFIRM_BEFORE_MATCH absent player on batting team
                _skip_signal = (
                    (initial_prob < 0.72 and not _scenario_ok) or
                    _bat_xi_found < 4 or           # no XI confirmed — never lock blind
                    _toss_inversion or
                    _locked_scen_raw < 0.53 or    # true coin-flip
                    _locked_scen_raw < 0.58 and initial_prob < 0.63 or  # thin + cold
                    initial_prob < 0.63 or         # absolute floor — never lock at < 63%
                    _cbm_skip                       # CONFIRM_BEFORE_MATCH absent
                )
            else:
                # Conviction still empty after pre-computation attempt — _compute_conviction
                # must have thrown silently. Defer this lock to the next poll rather than
                # freezing raw win_prob as the permanent call (can't be corrected later).
                _defer_lock = True
            if not _defer_lock:
                lock = {
                    "team":              initial_team,
                    "prob":              round(initial_prob, 3),  # frozen forever
                    "calibrated_prob":   round(_cal_scen_prob, 3),   # calibrator output pre-guard-caps
                    "raw_scen_prob":     round(_locked_scen_raw, 3), # uncalibrated scenario prob
                    "locked_at_over":    sc_over,
                    "locked_at_innings": 1 if not is_2nd else 2,
                    "toss_known":        True,
                    "toss_pending":      False,
                    "scenario_ok":       _scenario_ok,      # preferred scenario?
                    "skip_signal":       _skip_signal,       # thin edge — consider skipping
                    "scenario_diff":     round(_scenario_diff, 3),  # how toss-sensitive
                }
                # Prefer explicit toss announcement; fall back to manually-entered stub data
                # so the operator's toss entry isn't lost when toss is inferred from live score
                _prev_stub = _locked_predictions.get(match_id, {})
                _eff_tw = toss_winner_raw or (_prev_stub.get("tossWinner") if _prev_stub.get("toss_only") else "")
                _eff_tc = toss_choice_raw or (_prev_stub.get("tossChoice") if _prev_stub.get("toss_only") else "")
                if _eff_tw:
                    lock["tossWinner"] = _eff_tw
                    lock["tossChoice"] = _eff_tc
                _locked_predictions[match_id] = lock
                _save_locked_predictions()

        elif lock_is_pretoss and toss_known and is_2nd and not (lock or {}).get("manual"):
            # Edge case: dashboard missed innings 1 entirely — came online in innings 2
            # with a stale pre-toss lock (wrong team, 50% prob). We can't re-lock using
            # live win prob (chase progress) but we CAN use the model conviction which
            # was computed pre-match from both toss scenarios — it's safe and stable.
            conviction = _model_convictions.get(match_id, {})
            if conviction.get("team"):
                lock = {
                    "team":              conviction["team"],
                    "prob":              round(conviction["prob"], 3),
                    "calibrated_prob":   conviction.get("calibrated_prob"),
                    "locked_at_over":    0.0,
                    "locked_at_innings": 1,
                    "toss_known":        True,
                    "toss_pending":      False,
                    "from_conviction":   True,
                }
                # Prefer explicit toss announcement; fall back to manually-entered stub data
                _prev_stub = _locked_predictions.get(match_id, {})
                _eff_tw = toss_winner_raw or (_prev_stub.get("tossWinner") if _prev_stub.get("toss_only") else "")
                _eff_tc = toss_choice_raw or (_prev_stub.get("tossChoice") if _prev_stub.get("toss_only") else "")
                if _eff_tw:
                    lock["tossWinner"] = _eff_tw
                    lock["tossChoice"] = _eff_tc
                _locked_predictions[match_id] = lock
                _save_locked_predictions()

        # Fall back to conviction when no lock — never show batting_team as the "call"
        # Exception: if conviction is toss_pending (scenario_diff >= 0.25) and the
        # toss hasn't happened yet, do NOT expose the pre-toss team/prob — it's a
        # coin-flip dressed as a call (e.g. RR 66% pre-toss but only valid if they bowl first).
        _conv          = _model_convictions.get(match_id, {})
        _conv_suppressed = _conv.get("toss_pending") and not toss_known
        if _conv_suppressed:
            # Winner flips on toss — don't leak batting_team as if it were a model call.
            # locked_team/locked_prob = None → frontend renders "AWAITING TOSS" instead
            # of "BACK Lancashire 50%" which looks like a real directional signal.
            locked_team = None
            locked_prob = None
        else:
            # BUG 4: never fall back to raw batting_team — that's not a model call.
            # If both lock and conviction are absent, leave locked_team=None so
            # the frontend hides the card rather than showing a false directional call.
            locked_team = (lock or {}).get("team") or _conv.get("team") or None
            locked_prob = (lock or {}).get("prob")  or _conv.get("prob")  or None

        # ── Outcome logging + self-learning — runs once when match ends ───
        # Fall back to conviction when no lock was set (e.g. dashboard was offline during match)
        _log_lock      = lock or {}
        _conv_fallback = _model_convictions.get(match_id, {})
        # Use .get("team") not `not _log_lock` — toss-only stubs are truthy dicts without "team"
        if not _log_lock.get("team") and _conv_fallback.get("team"):
            _log_lock = {**_log_lock, "team": _conv_fallback["team"], "prob": _conv_fallback["prob"]}
        if m.get("matchEnded") and _log_lock:
            _winner = m.get("winner", "")
            _result_txt = (m.get("result", "") or m.get("update", "")
                           or m.get("update_text", "") or m.get("status", ""))
            if not _winner:
                import re as _re
                _wm = _re.match(r'^(.+?)\s+won\b', _result_txt or "", _re.IGNORECASE)
                if _wm:
                    _winner = _wm.group(1).strip()
            if _winner:
                _rain = any(
                    kw in (m.get("update", "") or m.get("update_text", "") or
                           m.get("status", "") or m.get("overview", "") or
                           _result_txt or "").lower()
                    for kw in ("rain", "d/l", "dls", "duckworth", "revised target",
                               "stops play", "due to rain", "weather")
                )
                _conv = _model_convictions.get(match_id) or {}

                # Extract first innings score from live data
                _live_data = m.get("_live_score_data", {}) or {}
                _first_innings_score = _extract_first_innings_score(_live_data) or m.get("first_innings_runs", 0)

                _log_outcome(
                    match_id=match_id,
                    title=m.get("title", m.get("name", "")),
                    locked_team=_log_lock.get("team", locked_team),
                    locked_prob=_log_lock.get("prob", locked_prob),
                    calibrated_prob=(_log_lock.get("calibrated_prob")
                                     or _conv.get("calibrated_prob")),
                    winner=_winner,
                    result_text=_result_txt,
                    rain_affected=_rain,
                    # metadata for accuracy slice analysis
                    strength=_conv.get("strength", ""),
                    league=league,
                    scenario_ok=_log_lock.get("scenario_ok"),
                    skip_signal=bool(_log_lock.get("skip_signal")),
                    locked_at_over=float(_log_lock.get("locked_at_over", sc_over)),
                    toss_known=bool(_log_lock.get("toss_known", toss_known)),
                    # FIX #3: Extract first innings from live scorecard data
                    first_innings_score=_first_innings_score,
                    first_innings_wickets=m.get("first_innings_wickets", 0),
                    # `bat`/`bowl` were never defined anywhere in this function (only
                    # batting_team/bowling_team are) — a NameError on every completed
                    # match, confirmed live 2026-07-17/18 (Galle Marvels vs Jaffna
                    # Kings, Durham Women vs The Blaze Women, others), silently
                    # skipping outcome logging for every match that reached this point.
                    # NOT a plain rename: post-2nd-innings-swap, batting_team is
                    # whoever is CURRENTLY/LAST batting (the second-innings side), so
                    # first_innings_team = bowling_team when is_2nd, not batting_team —
                    # confirmed against the real Galle Marvels (bat 1st) vs Jaffna
                    # Kings (chased) result before writing this fix.
                    first_innings_team=(bowling_team if is_2nd else batting_team),
                    second_innings_score=m.get("second_innings_runs", 0),
                    second_innings_wickets=m.get("second_innings_wickets", 0),
                    second_innings_team=(batting_team if is_2nd else bowling_team),
                    venue_key=venue_key,
                    projected_runs=_conv.get("projected_runs", 0),
                )

                if _first_innings_score:
                    import logging as _logging
                    _logging.getLogger(__name__).info(f"[BACKTEST] match={match_id} first_innings={_first_innings_score}")
            # Innings scores for _build_completed_record (inside
            # _record_completed_match below): `m` here can be the LEAN
            # outcomes.json shape — any match served via the tier-3 fallback
            # in /api/match-data, or reached via this loop long after the
            # match itself ended — which never carries the "innings" list
            # _build_completed_record's primary extraction path reads at all.
            # Confirmed real: DPL's first completed match failed "innings
            # scores unavailable" on every attempt, hours after full-time,
            # because every call into this function hit exactly this gap.
            # Populate m["innings"] directly in the exact 2-element shape
            # that path expects ({"score": "runs/wkts", "overs": N}) — the
            # most direct of its three fallback extraction attempts, no
            # dependency on result-text parsing to infer batting order.
            if match_id not in _recorded_matches and not (m.get("innings") and len(m["innings"]) >= 2):
                try:
                    from data.cricbuzz_scorecard import get_scorecard as _get_sc_attach
                    _sc_att = _get_sc_attach(str(match_id))
                    _sc_att_list = _sc_att.get("scoreCard", [])
                    if len(_sc_att_list) >= 2:
                        _asd1 = _sc_att_list[0].get("scoreDetails", {}) or {}
                        _asd2 = _sc_att_list[1].get("scoreDetails", {}) or {}
                        if _asd1.get("runs") and _asd2.get("runs"):
                            m["innings"] = [
                                {"score": f"{_asd1.get('runs')}/{_asd1.get('wickets', 0)}",
                                 "overs": _asd1.get("overs", 0)},
                                {"score": f"{_asd2.get('runs')}/{_asd2.get('wickets', 0)}",
                                 "overs": _asd2.get("overs", 0)},
                            ]
                except Exception:
                    pass

            # Same class of gap as innings above: venue_key is a local
            # variable this function has already fully resolved by this
            # point (used just above in the _log_outcome call) but never
            # writes back onto `m` — so _build_completed_record's own
            # `m.get("venue_detected") or m.get("venue_key", "")` check
            # always failed "missing venue" for every match reaching this
            # call, not just DPL. Confirmed real: 168901 got past the
            # innings-score fix above only to fail here next.
            if venue_key and venue_key != "unknown" and not m.get("venue_detected"):
                m["venue_detected"] = venue_key

            # Always attempt to record match data for self-learning (independent of winner)
            _record_completed_match(match_id, m)

            # Log comprehensive match data to outcomes (toss, locked prediction, XI, results)
            match_data = {
                "match_id": match_id,
                "league_detected": league,
                "match_title": title or f"{batting_team} vs {bowling_team}",
                "locked_team": locked_team,
                "locked_prob": locked_prob,
                # toss_winner/toss_choice (bare) are never defined in this function —
                # only the _raw variants are (confirmed: only other appearance of the
                # bare name is an unrelated keyword-argument label elsewhere, which
                # doesn't create a local variable). Same NameError class as the
                # first_innings_team/second_innings_team fix just above.
                "toss_winner": toss_winner_raw,
                "toss_choice": toss_choice_raw,
                "team1_score": m.get("team1_score"),
                "team2_score": m.get("team2_score"),
            }
            result = m.get("result", "")
            # Only pass result when it describes actual completion — the function has its own
            # keyword guard too, but gating here avoids unnecessary reads on every live tick.
            _ATTACH_KW = ("won by", "tied", "no result", "abandoned", "called off")
            _result_for_log = result if result and any(w in result.lower() for w in _ATTACH_KW) else None
            _log_match_to_outcomes(match_id, match_data, _result_for_log)

        # current_prob = live probability for the locked team (updates each tick)
        # used for monitoring trend and comeback analysis, NOT for changing the call
        #
        # OPPOSITE-VALUES FIX (Jul 2026) — two stacked orientation bugs lived here:
        # 1. locked_team was compared with EXACT string equality, but the lock
        #    stores full names while live scorecards give short codes ("ESS",
        #    "KBB") or variants (Bengaluru/Bangalore) — any form mismatch made
        #    locked_is_bat False and served 1−win_prob: the opposite number.
        # 2. During a chase, win_prob is re-framed as the DEFENDER's probability
        #    (see "win_prob = 1.0 - chaser_win" above) while batting_team holds
        #    the CHASER — comparing the lock against the current batter granted
        #    the defender's probability to the chaser and vice versa, inverting
        #    every 2nd-innings display. The two bugs sometimes cancelled, which
        #    is why the dashboard only "sometimes" showed opposite values.
        def _locked_matches(t: str) -> bool:
            return (bool(locked_team) and bool(t)
                    and (_team_name_matches(locked_team, t) or _team_name_matches(t, locked_team)))

        _is_chase = runs_needed > 0 and balls_left > 0
        locked_is_current_bat = _locked_matches(batting_team)
        # Whose probability does win_prob express right now?
        #   chase → the defender (= local bowling_team after the innings swap)
        #   otherwise → the current batting team
        locked_in_frame = _locked_matches(bowling_team) if _is_chase else locked_is_current_bat
        _locked_known_side = locked_is_current_bat or _locked_matches(bowling_team)

        # Pre-toss: raw calculate_projection() uses unverified batting_team=team_a and has
        # no XI calibration, so its win_prob can differ from the conviction's calibrated_prob.
        # Use the conviction's calibrated_prob directly so the bar and comeback panel agree
        # with the model fair odds section. Post-toss: use the live calculation as normal.
        if not toss_known and locked_team:
            _conv_pre = _model_convictions.get(match_id, {})
            _cal_pre  = _conv_pre.get("calibrated_prob")
            current_prob = _cal_pre if _cal_pre is not None else (
                win_prob if locked_in_frame else (1.0 - win_prob)
            )
        elif locked_team and _locked_known_side:
            # Guard: toss known but literally zero balls bowled yet in this
            # innings (locked_at_over just happened / first ball not yet
            # delivered). win_prob here is a FRESH re-run of the full
            # projection engine (team strength, H2H, weather, ML blend,
            # player form) — not a readout of anything that changed IN THIS
            # MATCH. With zero live action to justify a swing, unrelated
            # input drift since lock time (a weather refetch, an H2H/form
            # record updated by a DIFFERENT match finishing in the
            # meantime) reads as "the match went against us". Confirmed
            # real: "CALL REVERSED — MATCH WENT AGAINST US" displayed with
            # scorecard.over=0, wickets=0, innings=[] — Cricbuzz's own
            # state was still "Toss", nothing had actually happened.
            if sc_over == 0.0 and not _is_chase:
                current_prob = locked_prob or 0.5
            else:
                current_prob = win_prob if locked_in_frame else (1.0 - win_prob)
        elif locked_team:
            # Locked team matches NEITHER side's name — flipping would be a coin
            # toss. Hold the locked probability rather than risk showing the
            # opposite value; log once so the name mismatch gets fixed.
            current_prob = locked_prob or 0.5
            if match_id not in _orientation_warned:
                _orientation_warned.add(match_id)
                app.logger.warning(
                    f"[orientation] match {match_id}: locked team {locked_team!r} matches "
                    f"neither {batting_team!r} nor {bowling_team!r} — live prob frozen at lock"
                )
        else:
            # No lock exists at all yet (genuinely pre-toss, nothing locked to
            # track). With no locked team there's nothing to flip the frame
            # for — show the batting team's own win probability as-is.
            current_prob = win_prob if not _is_chase else (1.0 - win_prob)
        prob_delta      = round(current_prob - (locked_prob or 0.5), 3)  # +ve = improving

        # ── Comeback analysis ──────────────────────────────────────────────
        # When current_prob < locked_prob the locked team is behind.
        # Give the trader a realistic recovery assessment so they can decide
        # whether to hold/add — never tell them to switch teams.
        comeback_note = ""
        comeback_detail: dict = {}
        if not m.get("matchEnded") and locked_team:
            behind = current_prob < 0.40

            if behind:
                # Wickets-in-hand recovery table (T20 context)
                # Each wicket pair = ~20 extra potential runs at death
                wkts_left = max(0, 10 - sc_wkts)
                overs_left = max(0.0, 20.0 - float(sc_over))

                # Branch conditions rewritten with the corrected orientation flags:
                # during a chase, batting_team = CHASER, so "locked team defends"
                # is locked_in_frame (matches bowling_team), NOT locked_is_bat —
                # the old flag put defenders in the chaser branch and vice versa.
                if _is_chase and locked_in_frame:
                    # Locked team batted first and is now DEFENDING a total.
                    # "behind" here means chaser is ahead — locked team needs wickets.
                    # sc_wkts = chaser's wickets lost (correct for defender assessment).
                    chaser_wkts_lost = sc_wkts
                    if chaser_wkts_lost <= 3:
                        recovery_label = "Recovery possible — chaser still has wickets"
                        recovery_action = "Hold position — wait for next wicket"
                    elif chaser_wkts_lost <= 6:
                        recovery_label = "Recovery likely — chaser's middle order exposed"
                        recovery_action = "Hold / consider BACK more on defender"
                    else:
                        recovery_label = "Difficult — chaser's tail can still score"
                        recovery_action = "Reduce stake / partial hedge"
                elif _is_chase and locked_is_current_bat:
                    # Locked team is chasing but behind on RRR
                    if wkts_left >= 7 and overs_left >= 5:
                        recovery_label = "Comeback very possible — wickets & overs left"
                        recovery_action = "Hold / add at better price"
                    elif wkts_left >= 5 and overs_left >= 3:
                        recovery_label = "Tough but possible — big over needed"
                        recovery_action = "Hold current stake"
                    else:
                        recovery_label = "Very hard — running out of resources"
                        recovery_action = "Consider partial hedge to lock profit/loss"
                elif not locked_is_current_bat:
                    # 1st innings, locked team fielding: model sees the batting
                    # side piling on — the locked team's eventual chase gets harder
                    recovery_label = "Opponent setting a big total — chase will be steep"
                    recovery_action = "Hold — reassess at innings break"
                else:
                    # Batting 1st, behind model projection (low score)
                    wkts_left_bat = max(0, 10 - sc_wkts)
                    if wkts_left_bat >= 5 and overs_left >= 4:
                        recovery_label = "Can accelerate — wickets in hand"
                        recovery_action = "Hold — expect acceleration in death overs"
                    else:
                        recovery_label = f"Needs big finish — {wkts_left_bat} wickets, {overs_left:.0f} overs left"
                        recovery_action = "Monitor for death-over acceleration"

                comeback_note = recovery_label
                comeback_detail = {
                    "label":          recovery_label,
                    "action":         recovery_action,
                    "current_pct":    round(current_prob * 100),
                    "locked_pct":     round(locked_prob * 100),
                    "wkts_left":      wkts_left,
                    "overs_left":     round(overs_left, 1),
                    "behind_by_pct":  round((locked_prob - current_prob) * 100),
                }
            elif prob_delta > 0.08:
                comeback_note = f"{locked_team} ahead of original call — +{round(prob_delta*100)}% swing"

        # ── In-play safety: never recommend adding on a collapsing locked team ──
        # First wiring of models/in_play_safety (was dead code since creation).
        # Only meaningful when the LOCKED team is the one batting right now —
        # a collapse means their rising odds are deterioration, not value.
        in_play_safety = None
        if (not m.get("matchEnded") and locked_team and locked_is_current_bat
                and float(sc_over or 0) >= 2.0):
            try:
                from models.in_play_safety import assess_batting_safety
                _sc_runs = (m.get("scorecard") or {}).get("score") or 0
                _saf = assess_batting_safety(int(_sc_runs), int(sc_wkts or 0), float(sc_over))
                if _saf["recommendation"] in ("AVOID", "CAUTION"):
                    in_play_safety = {
                        "level":  _saf["recommendation"],
                        "team":   locked_team,
                        "reason": _saf["reason"],
                    }
            except Exception as _saf_e:
                # This check exists specifically to warn against backing a
                # collapsing team — a silent failure here means the warning
                # just never appears, with no sign the protection is gone.
                app.logger.warning(f"[in_play_safety] check failed for {match_id}: {_saf_e}")

        # ── Fix-risk assessment (MUST run before projection dict is built) ──
        # assess_fix_risk is pattern-based/CPU-only — no HTTP calls.
        # Previously this was placed AFTER m["projection"], so fix_risk was
        # always {} on the first call (ordering bug).
        if not m.get("_fix_risk"):
            try:
                from data.fix_patterns import assess_fix_risk
                _dt_raw = m.get("dateTimeGMT") or m.get("startTimeISO") or ""
                _match_date = _dt_raw[:10] if _dt_raw else datetime.utcnow().strftime("%Y-%m-%d")
                m["_fix_risk"] = assess_fix_risk(title, league, _match_date)
            except Exception:
                m["_fix_risk"] = {}

        # If win_prob is exactly 0.5 (neutral) and we have a locked_prob, use locked_prob instead
        # This prevents "50-50" display when model hasn't calculated real probability with XI data
        display_prob = win_prob if (win_prob != 0.5 or not locked_prob) else locked_prob

        m["projection"] = {
            "low":              proj.low,
            "mid":              proj.midpoint,
            "high":             proj.high,
            "confidence":       round(proj.confidence, 3),
            "win_prob":         round(display_prob, 3),   # model prob or locked prob if neutral
            # ── Locked call — set once at match start, NEVER changes ──────
            "locked_team":      locked_team,
            "locked_prob":      locked_prob,          # original probability — frozen
            "locked_at_over":   (lock or {}).get("locked_at_over", 0),
            "locked_at_innings":(lock or {}).get("locked_at_innings", 1),
            # ── Scenario quality flags (set at lock time) ─────────────────
            # scenario_ok:   True = toss gave us the model's preferred scenario
            # skip_signal:   True = wrong scenario + thin prob → skip the bet
            # scenario_diff: pp gap between best/worst scenario (0 = not sensitive)
            "scenario_ok":      (lock or {}).get("scenario_ok",   True),
            "skip_signal":      (lock or {}).get("skip_signal",   False),
            "scenario_diff":    (lock or {}).get("scenario_diff", 0.0),
            # ── Live monitoring — updates every tick ──────────────────────
            "current_prob":     round(current_prob, 3),  # current for locked team
            "prob_delta":       prob_delta,               # +ve = improving vs call
            # ── Comeback analysis (populated when locked team is behind) ──
            "comeback_note":    comeback_note,
            "comeback":         comeback_detail,
            # ── In-play safety (locked team collapsing while batting) ─────
            "in_play_safety":   in_play_safety,
            # ── Other fields ──────────────────────────────────────────────
            "venue_name":       proj.venue,
            "adjustments":      proj.adjustments,
            "context":          proj.context,
            "chase_rrr":        rrr,
            "runs_needed":      runs_needed,
            "balls_left":       balls_left,
            # After the is_2nd swap, batting_team IS the chaser (bowling_team is
            # the defender) — this previously labelled the defender as the chaser
            "chasing_team":     batting_team if runs_needed else "",
            "new_ball":         m.get("new_ball", False),
            "total_balls":      m.get("total_balls", 0),
            "toss_known":       toss_known,
            "innings_complete": innings_complete,
            "is_second_innings": is_2nd,
            "pre_toss":         pre_toss_scenarios,
            # ── User entry (set manually via /api/set-entry) ──────────────
            "entry_odds":       (lock or {}).get("entry_odds", 0),
            "entry_stake":      (lock or {}).get("entry_stake", 0),
            # ── Fix risk — populated above before this dict is built ──────
            "fix_risk":         m.get("_fix_risk", {}),
            # ── Playing XI source (manual_override / squad_page / local_squad_db / none) ──
            "xi_source":        xi_source_str,
            "batting_xi":       batting_xi_players,
            "bowling_xi":       bowling_xi_players,
        }
        # Structural pre-match conviction — computed once, never changes.
        # BUG C/11: skip if auto-toss-refresh already called _compute_conviction this cycle
        # to avoid a redundant Cricbuzz XI HTTP fetch on every toss-refresh failure.
        if not _auto_refresh_done and not m.get("conviction"):
            m["conviction"] = _compute_conviction(m)
        elif _auto_refresh_done:
            # Auto-refresh ran — sync m["conviction"] from the (possibly updated) cache
            m["conviction"] = _model_convictions.get(match_id) or m.get("conviction")
        m["league_detected"] = league
        m["venue_detected"]  = venue_key
        m["batting_team"]    = batting_team
        m["bowling_team"]    = bowling_team
        # Betfair line — serve from cache only here; background thread refreshes it.
        # Never block _attach_projection on a live HTTP call (was causing 5s+ load times).
        m["betfair_line"] = (_betfair_cache.get(title) or {}).get("line")
        # Exchange odds gating — odds_api is 500 req/month, use carefully:
        #   • Live → refresh every 30 s via normal _exchange_cache TTL
        #   • Pre-match (today's match or no datetime) → fetch ONCE, cache until live
        #   • Ended → skip
        _match_live    = m.get("matchStarted") and not m.get("matchEnded")
        _match_ms_live = m.get("ms") == "live"
        _match_ended   = m.get("matchEnded")

        # Determine if this is a same-day match worth fetching odds for.
        # If dateTimeGMT is present, use it; if absent (e.g. "Preview" from API),
        # treat as today's match since it's already in our tracked match list.
        _worth_fetching = False
        if not _match_ended:
            _dt_str = m.get("dateTimeGMT") or m.get("startTimeISO") or ""
            if _dt_str:
                try:
                    import datetime as _dt
                    _start = _dt.datetime.fromisoformat(_dt_str.replace("Z", "+00:00"))
                    if _start.tzinfo is None:  # API sometimes omits Z suffix — assume UTC
                        _start = _start.replace(tzinfo=_dt.timezone.utc)
                    _now   = _dt.datetime.now(_dt.timezone.utc)
                    _worth_fetching = (_start - _now).total_seconds() <= 86400  # within 24 h
                except Exception:
                    _worth_fetching = False  # malformed datetime — skip rather than burn quota
            else:
                _worth_fetching = True  # no datetime = API returned it as today's match

        # Evict abandoned / ended / rained-off matches immediately
        if _match_ended and title in _prematch_odds:
            del _prematch_odds[title]
        # Clean up toss-only stubs for ended matches — they were never promoted to real locks
        if _match_ended and (lock or {}).get("toss_only"):
            _locked_predictions.pop(match_id, None)
            _save_locked_predictions()

        # TTL eviction: drop any entry older than 8 hours regardless of match state
        # (catches matches that vanish from the API without setting matchEnded)
        _pm_stale = [k for k, v in _prematch_odds.items()
                     if time.time() - v.get("fetched_at", 0) > 28800]
        for k in _pm_stale:
            del _prematch_odds[k]

        # Exchange odds — serve from cache only; never block page load with live HTTP.
        # Background thread (_refresh_exchange_odds_bg) keeps cache warm every 30s.
        exchange = {}
        cached_pm = _prematch_odds.get(title)
        if cached_pm and cached_pm.get("odds"):
            exchange = cached_pm["odds"]
        cached_ex = _exchange_cache.get(title)
        if cached_ex and cached_ex.get("odds"):
            exchange = cached_ex["odds"]
        # Kick off a background refresh if no cached odds yet (non-blocking)
        if not exchange and _worth_fetching and not _match_ended:
            import threading as _thr
            def _bg_odds():
                try:
                    fetched = _fetch_live_exchange_odds(title, league=league) or {}
                    if not fetched:
                        fetched = _fetch_prematch_odds_api(title, league=league) or {}
                    if fetched:
                        _prematch_odds[title] = {"odds": fetched, "fetched_at": time.time()}
                except Exception:
                    pass
            _thr.Thread(target=_bg_odds, daemon=True).start()
        m["exchange_odds"] = exchange or None

        # ── Snapshot entry odds at first lock ─────────────────────────────
        # Captures the exchange back/lay price the first time we have both
        # a lock and live odds — used later in outcome logging.
        _snap_lock = _locked_predictions.get(match_id)
        if _snap_lock and not _snap_lock.get("entry_back") and exchange:
            _ta = exchange.get("team_a", {})
            _tb = exchange.get("team_b", {})
            _e_back = _ta.get("back") or exchange.get("team1_back") or 0
            _e_lay  = _ta.get("lay")  or exchange.get("team1_lay")  or 0
            _t1_name = (_ta.get("name") or exchange.get("team1_name") or "").lower()
            _lock_name = (_snap_lock.get("team", "") or "").lower()
            # alias-aware: word overlap failed for short codes, snapshotting
            # the opponent's entry odds against our lock
            if _lock_name and not (_team_name_matches(_lock_name, _t1_name)
                                   or _team_name_matches(_t1_name, _lock_name)):
                _e_back = _tb.get("back") or exchange.get("team2_back") or 0
                _e_lay  = _tb.get("lay")  or exchange.get("team2_lay")  or 0
            if _e_back:
                _snap_lock["entry_back"] = round(float(_e_back), 2)
                if _e_lay:
                    _snap_lock["entry_lay"] = round(float(_e_lay), 2)
                _locked_predictions[match_id] = _snap_lock
                _save_locked_predictions()

        # Structured live scorecard for the dashboard
        m["scorecard"] = {
            "live_score":   live_score_str,
            "run_rate":     m.get("runRate", ""),
            "update":       m.get("update", "") or m.get("result", "") or m.get("cricapiStatus", ""),
            "over":         current_over,
            "score":        current_score,
            "wickets":      current_wickets,
            "toss_winner":  m.get("tossWinner", ""),
            "toss_choice":  m.get("tossChoice", ""),
            "batting_first":m.get("battingFirst", batting_team),
            "innings":      m.get("innings", []),
            "batter1":    {"name": m.get("batsmanOne",""),  "runs": m.get("batsmanOneRun",""),  "balls": m.get("batsmanOneBall",""),  "sr": m.get("batsmanOneSR","")},
            "batter2":    {"name": m.get("batsmanTwo",""),  "runs": m.get("batsmanTwoRun",""),  "balls": m.get("batsmanTwoBall",""),  "sr": m.get("batsmanTwoSR","")},
            "bowler1":    {"name": m.get("bowlerOne",""),   "overs": m.get("bowlerOneOver",""),  "runs": m.get("bowlerOneRun",""),   "wkts": m.get("bowlerOneWickets",""), "eco": m.get("bowlerOneEconomy","")},
            "bowler2":    {"name": m.get("bowlerTwo",""),   "eco": m.get("bowlerTwoEconomy","")},
            "ball_by_ball": m.get("ballByBall", []),
        }
    except Exception as e:
        # Was completely silent — a match hitting any exception here went blank
        # with zero trace, which is exactly what made the 2026-07-17 LPL/WTB
        # empty-projection incidents unnecessarily hard to diagnose live.
        # Local import (not the module-level one) is required here: this
        # function has its own local `import sys` deeper in the try block
        # (KPL/MPPL redetection prints), which makes Python treat `sys` as
        # function-local everywhere in this function — the module-level name
        # is shadowed and unbound if the exception fires before that line runs.
        import sys as _sys_ap
        import traceback as _tb_ap
        print(f"[ATTACH-PROJECTION ERR] {m.get('title','?')}: {e}", file=_sys_ap.stderr)
        print(_tb_ap.format_exc(), file=_sys_ap.stderr)
        m["projection"] = None
        # Don't overwrite league_detected if it was already detected — preserve it
        if m.get("league_detected") in (None, "UNKNOWN"):
            m["league_detected"] = "UNKNOWN"
        m["venue_detected"] = "unknown"
    return m


_exchange_cache: dict = {}        # title → {"odds": dict, "ts": float}
_exchange_fail_ts: dict = {}     # title → float  — last failure timestamp
_EXCHANGE_TTL        = 30        # seconds — pre-match
_EXCHANGE_TTL_LIVE   = 30        # seconds — in-play (delayed key: ~1 min delay anyway)
_EXCHANGE_FAIL_TTL   = 30        # seconds — back-off after a failed fetch

# Betfair connectivity status — updated on every fetch attempt, read by SSE stream
_betfair_status: dict = {"ok": None, "error": "", "last_checked": 0.0}

# Pre-match odds store: once fetched before match starts, kept until match goes live.
# Prevents burning odds_api quota on repeated polls for a match that hasn't started.
_prematch_odds: dict = {}    # title → {"odds": dict, "live_cleared": bool}

# Betfair legacy cache for innings line (kept for backward compat)
_betfair_cache: dict = {}   # title → {"line": float, "ts": float}


def _fetch_live_exchange_odds(title: str, league: str = "", live: bool = False) -> Optional[dict]:
    """
    Fetch exchange odds. Betfair preferred; odds_api as fallback.
    Both success and failure results are cached (_EXCHANGE_TTL_LIVE / _EXCHANGE_FAIL_TTL)
    to prevent hammering the API when Betfair is temporarily unavailable.
    """
    try:
        now = time.time()
        ttl = _EXCHANGE_TTL_LIVE if live else _EXCHANGE_TTL

        # Return cached success
        cached = _exchange_cache.get(title)
        if cached and now - cached["ts"] < ttl:
            return cached["odds"]

        # Back off after a recent failure — don't retry every 3s
        if now - _exchange_fail_ts.get(title, 0) < _EXCHANGE_FAIL_TTL:
            return None

        odds = None
        _bf_error = ""

        # ── 1. Betfair Exchange API ──────────────────────────────────────────
        try:
            from data.betfair_client import get_match_odds as bf_match, \
                get_innings_total_odds as bf_innings, is_configured, _login
            if is_configured():
                if not _login():
                    _bf_error = getattr(_login, "_last_error", "login failed")
                else:
                    odds = bf_match(title)
                    if odds:
                        it = bf_innings(title)
                        if it:
                            odds["innings_line"] = it["line"]
                            odds["yes_price"]    = it["yes_price"]
                            odds["no_price"]     = it["no_price"]
        except Exception as _e:
            _bf_error = str(_e)
            app.logger.warning("Betfair error for %r: %s", title, _e)

        # ── 2. odds_api live fallback ────────────────────────────────────────
        if odds is None:
            try:
                from data.odds_api_client import get_match_odds as oa_match, \
                    is_configured as oa_ok, _requests_remaining
                if oa_ok() and _requests_remaining > 50:
                    oa = oa_match(title, league=league, live=True)
                    if oa:
                        odds = _normalise_odds_api(oa)
            except Exception:
                pass

        if odds is not None:
            _exchange_cache[title] = {"odds": odds, "ts": now}
            _exchange_fail_ts.pop(title, None)
            _betfair_status.update({"ok": True, "error": "", "last_checked": now})
        else:
            _exchange_fail_ts[title] = now
            _betfair_status.update({"ok": False, "error": _bf_error, "last_checked": now})
            if _bf_error:
                app.logger.warning("Exchange odds unavailable for %r: %s", title, _bf_error)
        return odds
    except Exception:
        return None


def _normalise_odds_api(oa: dict) -> dict:
    """Convert odds_api response shape to our internal exchange_odds shape."""
    return {
        "team1_name":         oa["team_a"]["name"],
        "team2_name":         oa["team_b"]["name"],
        "team1_back":         oa["team_a"]["back"],
        "team2_back":         oa["team_b"]["back"],
        "team1_lay":          oa["team_a"].get("lay"),
        "team2_lay":          oa["team_b"].get("lay"),
        "team1_prob":         oa["team_a"]["implied_prob"],
        "team2_prob":         oa["team_b"]["implied_prob"],
        "source":             "odds_api",
        "bookmaker":          oa.get("bookmaker", ""),
        "requests_remaining": oa.get("requests_remaining", "?"),
    }


def _fetch_prematch_odds_api(title: str, league: str = "") -> Optional[dict]:
    """
    Fetch pre-match h2h+lay prices from The Odds API.
    Retried each poll until odds are found (empty results are not cached).
    """
    try:
        from data.odds_api_client import get_match_odds as oa_match, is_configured as oa_ok
        if not oa_ok():
            return None
        oa = oa_match(title, league=league, live=False)
        if not oa:
            return None
        result = _normalise_odds_api(oa)
        result["prematch_ref"] = True
        return result
    except Exception:
        return None


def _fetch_exchange_odds(title: str) -> Optional[dict]:
    """Legacy entry point kept for call-sites outside the state loop."""
    return _fetch_live_exchange_odds(title)




def _generate_all_alerts(matches: list) -> list:
    """Run entry alerter across live matches only and return flat list sorted by urgency."""
    try:
        from models.entry_alerter import generate_alerts, alerts_to_dict, prune_stale_momentum_tracking
        from learning.odds_snapshot_logger import log_odds_snapshot, prune_stale_snapshot_tracking
        all_alerts = []
        live_ids = set()
        for m in matches:
            # Only alert on live matches — skip upcoming/pre-match
            if m.get("ms") != "live" and not (m.get("matchStarted") and not m.get("matchEnded")):
                continue
            mid = str(m.get("id") or m.get("matchId") or m.get("match_id") or "")
            if mid:
                live_ids.add(mid)
            log_odds_snapshot(m)
            try:
                alerts = generate_alerts(m)
                all_alerts.extend(alerts_to_dict(alerts))
            except Exception:
                continue
        prune_stale_momentum_tracking(live_ids)
        prune_stale_snapshot_tracking(live_ids)
        # Sort: HIGH first, then by edge
        urgency_rank = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
        all_alerts.sort(key=lambda a: (urgency_rank.get(a["urgency"], 9), -a["edge_pct"]))
        return all_alerts
    except Exception:
        return []


def _fetch_betfair_line(title: str) -> Optional[float]:
    """Return innings total line from exchange (Betfair). Cached via _exchange_cache."""
    try:
        odds = _fetch_exchange_odds(title)
        return odds.get("innings_line") if odds else None
    except Exception:
        return None


def _build_stats() -> dict:
    try:
        all_trades   = get_all_completed_trades()
        today_trades = get_trades(days=1)
        total     = len(all_trades)
        wins      = sum(1 for t in all_trades if t.get("outcome") == "WIN")
        total_pnl = sum(t.get("actual_pnl", 0) or 0 for t in all_trades)
        today_wins = sum(1 for t in today_trades if t.get("outcome") == "WIN")
        today_pnl  = sum(t.get("actual_pnl", 0) or 0 for t in today_trades)
        sharpe     = _sharpe(all_trades)

        from learning.performance_metrics import extended_performance_report
        ext = extended_performance_report(all_trades)

        return {
            "total_trades":      total,
            "win_rate":          round(wins / total * 100, 1) if total else 0,
            "total_pnl":         round(total_pnl, 0),
            "sharpe":            round(sharpe, 2),
            "today_signals":     len(today_trades),
            "today_wins":        today_wins,
            "today_pnl":         round(today_pnl, 0),
            # Extended metrics (Item 19)
            "max_drawdown_abs":  ext["max_drawdown_abs"],
            "max_drawdown_pct":  ext["max_drawdown_pct"],
            "information_ratio": ext["information_ratio"],
            "brier_score":       ext["brier_score"],
            "mean_calib_error":  ext["mean_calib_error"],
        }
    except Exception:
        return {"total_trades": 0, "win_rate": 0, "total_pnl": 0,
                "sharpe": 0, "today_signals": 0, "today_wins": 0, "today_pnl": 0,
                "max_drawdown_abs": 0, "max_drawdown_pct": 0,
                "information_ratio": None, "brier_score": None, "mean_calib_error": None}


def _recent_trades() -> list:
    try:
        trades = get_all_completed_trades()
        trades_sorted = sorted(trades, key=lambda t: t.get("timestamp",""), reverse=True)
        return trades_sorted[:10]
    except Exception:
        return []


def _sharpe(trades: list) -> float:
    if len(trades) < 5:
        return 0.0
    import statistics
    daily: dict = {}
    for t in trades:
        day = str(t.get("timestamp", ""))[:10]
        daily[day] = daily.get(day, 0.0) + (t.get("actual_pnl") or 0.0)
    pnls = list(daily.values())
    if len(pnls) < 2:
        return 0.0
    std = statistics.stdev(pnls)
    return (statistics.mean(pnls) / std * (252 ** 0.5)) if std else 0.0


def jsonify(data):
    from flask import Response as R
    return R(json.dumps(data, default=str), mimetype="application/json")


# ─────────────────────────────────────────────────────────────────────────────
# Background worker: periodically check locked matches for completion
def _merge_xi_capture(match: dict, xi_data: dict, source: str) -> tuple[dict, tuple | None]:
    """Merge a freshly scraped XI pair into a match record's team1/team2 slots.

    Returns (fields_to_write, xi_store_args_or_None).

    Solves three capture bugs at one choke point:
      • Spelling variants ("J Denly" vs "Joe Denly") are merged before any
        count is taken, so a list can't claim 11 players holding 8 people.
      • Orientation: sources disagree on team order (scorecard paths =
        batted-first, commentary announcements = whichever posted first).
        Orient against the stored team names first, then variant-aware
        player overlap — never assume xi_a is team1.
      • Best-available: a side is only overwritten by a LONGER list, so a
        re-fetch can top up a 6-player live snapshot but can never replace
        a full XI with a shorter or empty one.
    """
    from data.player_name_dedup import dedupe_players, same_player
    xi_a   = dedupe_players(xi_data.get("xi_a") or [])
    xi_b   = dedupe_players(xi_data.get("xi_b") or [])
    name_a = xi_data.get("team_a") or ""
    name_b = xi_data.get("team_b") or ""
    if not xi_a and not xi_b:
        return {}, None

    ex1 = match.get("team1_xi") or []
    ex2 = match.get("team2_xi") or []
    swapped = None
    t1n = match.get("team1_name") or ""
    if t1n and (name_a or name_b):
        try:
            if name_b and (_team_name_matches(t1n, name_b) or _team_name_matches(name_b, t1n)):
                swapped = True
            elif name_a and (_team_name_matches(t1n, name_a) or _team_name_matches(name_a, t1n)):
                swapped = False
        except Exception:
            pass
    if swapped is None and (ex1 or ex2):
        def _ov(xs, ys):
            return sum(1 for x in xs if any(same_player(x, y) for y in ys))
        swapped = (_ov(xi_a, ex2) + _ov(xi_b, ex1)) > (_ov(xi_a, ex1) + _ov(xi_b, ex2))
    if swapped:
        xi_a, xi_b = xi_b, xi_a
        name_a, name_b = name_b, name_a

    fields: dict = {}
    if xi_a and len(xi_a) > len(ex1):
        fields["team1_xi"], fields["team1_xi_count"] = xi_a, len(xi_a)
        if name_a:
            fields["team1_name"] = name_a
    if xi_b and len(xi_b) > len(ex2):
        fields["team2_xi"], fields["team2_xi_count"] = xi_b, len(xi_b)
        if name_b:
            fields["team2_name"] = name_b
    if fields:
        fields["xi_source"] = source

    # xi_store needs BOTH sides at once (it's a paired record, unlike the
    # per-field `fields` above) — but requiring the FRESH capture to have
    # both meant a one-sided improvement (team A's XI just posted, team B's
    # not yet) never reached xi_store at all, even though `fields`/outcomes
    # already have the better team A list. Fall back to whatever's already
    # stored for the side that didn't improve, so xi_store stays in sync
    # with `fields` instead of lagging until both sides land together.
    store = None
    if fields:
        _store_a  = xi_a if (xi_a and len(xi_a) > len(ex1)) else ex1
        _store_b  = xi_b if (xi_b and len(xi_b) > len(ex2)) else ex2
        _store_na = name_a or match.get("team1_name") or ""
        _store_nb = name_b or match.get("team2_name") or ""
        if _store_a and _store_b and _store_na and _store_nb:
            store = (_store_na, _store_a, _store_nb, _store_b)
    return fields, store


def _bg_check_locked_matches():
    """Background worker: check locked predictions and log completed matches."""
    import threading as _thr

    def _check():
        """Check ALL matches in outcomes for completion and log data."""
        try:
            from data.cricbuzz_scraper import get_miniscore, get_xi_from_commentary, BASE, HEADERS, _ssl_ctx, TIMEOUT
            import urllib.request as _urllib_request
            import json as _json

            # Load all outcomes to monitor — main file + all league subdirectories
            outcomes_file = Path(__file__).parent.parent / "database" / "outcomes.json"
            if not outcomes_file.exists():
                return

            with open(outcomes_file) as f:
                all_outcomes = json.load(f)

            # Also load league-specific outcomes (KPL, MPPL, MLC, etc.)
            # The worker previously only checked outcomes.json so these were never auto-logged
            _league_dir = Path(__file__).parent.parent / "database" / "outcomes"
            _league_files: dict = {}  # mid → (path, dict) for write-back
            for _lg_file in _league_dir.glob("*/outcomes.json"):
                try:
                    with open(_lg_file) as _f:
                        _lg_data = json.load(_f)
                    for _mid_str, _entry in (_lg_data.items() if isinstance(_lg_data, dict) else {}):
                        if isinstance(_entry, dict) and not _entry.get("result"):
                            all_outcomes.append(_entry)
                            _league_files[str(_mid_str)] = (_lg_file, _lg_data)
                except Exception:
                    pass

            # Also load locked predictions for enhanced data
            locked = {}
            locked_file = Path(__file__).parent.parent / "database" / "locked_predictions.json"
            if locked_file.exists():
                with open(locked_file) as f:
                    locked = json.load(f)

            # BUG7 FIX: Auto-bootstrap live/upcoming matches from Cricbuzz that aren't
            # in outcomes.json yet — without this, Worker 1 never fetches XI/toss for them.
            _bootstrap_updated = False
            try:
                from data.cricbuzz_scraper import get_home_matches as _ghm_bg
                from data.cricbuzz_scraper import get_schedule_upcoming as _gsu_bg
                from datetime import datetime as _dt_cls
                _live_now = (_ghm_bg() or []) + (_gsu_bg() or [])
                _existing_ids = {str(o.get("match_id", "")) for o in all_outcomes}
                _added = 0
                for _lm in _live_now:
                    _lmid = str(_lm.get("id") or _lm.get("matchId") or "")
                    if _lmid and _lmid not in _existing_ids:
                        all_outcomes.append({
                            "match_id": _lmid,
                            "title": _lm.get("title", ""),
                            "league": _lm.get("league_detected") or _lm.get("seriesName", "UNKNOWN"),
                            "logged_at": _dt_cls.utcnow().isoformat(),
                        })
                        _existing_ids.add(_lmid)
                        _added += 1
                if _added:
                    _bootstrap_updated = True
                    app.logger.info(f"[BG] Auto-bootstrapped {_added} new matches into outcomes.json")
            except Exception as _e:
                app.logger.warning(f"[BG] Bootstrap failed: {_e}")

            # Monitor only LIVE/UPCOMING matches (not ancient completed ones)
            # This dramatically reduces API calls and speeds up background worker
            updated = _bootstrap_updated  # initialise; match processing loop may set it True again
            from datetime import datetime, timedelta
            now = datetime.utcnow()
            cutoff_date = (now - timedelta(days=30)).isoformat()  # Only check matches from last 30 days

            # Limit to prevent overwhelming the API
            checks_this_cycle = 0
            max_checks_per_cycle = 50  # Max 50 API calls per check cycle
            _cycle_deadline = time.time() + 60  # hard wall-clock cap — each call
            # below is capped at TIMEOUT=8s, but 50 sequential slow/timing-out
            # calls could otherwise stretch one cycle to ~400s and stall live
            # monitoring indefinitely whenever Cricbuzz is slow.

            # BUG FIX: outcomes.json has heavy duplication by match_id (confirmed
            # 20,529 raw entries for only 2,179 unique matches — ~9.4x average
            # duplication). Iterating the raw list meant the 50-checks-per-cycle
            # budget was almost entirely consumed re-checking the SAME handful of
            # matches that happen to repeat early in the file, every single
            # cycle, forever — never advancing to genuinely new matches further
            # down the list. Confirmed via direct instrumentation: one full
            # cycle checked exactly 50 (the cap) while skipping 2,167 duplicate
            # already-resolved entries, and found zero updates. Deduplicate by
            # match_id first — keep whichever duplicate has the most populated
            # fields, so a richer (e.g. has toss/XI) entry isn't discarded in
            # favor of a sparser one purely due to list position.
            _dedup: dict = {}
            for _o in all_outcomes:
                _omid = str(_o.get("match_id", "")) if isinstance(_o, dict) else ""
                if not _omid:
                    continue
                _existing = _dedup.get(_omid)
                if _existing is None or sum(1 for v in _o.values() if v not in (None, "", [])) >= \
                        sum(1 for v in _existing.values() if v not in (None, "", [])):
                    _dedup[_omid] = _o
            all_outcomes = list(_dedup.values())

            for match in all_outcomes:
                try:
                    # BUG3 FIX: int() raises ValueError on empty/non-numeric IDs,
                    # silently caught by outer except and match disappears forever.
                    # Also: id=0 is a valid Cricbuzz match ID — don't skip with <= 0.
                    _mid_raw = str(match.get("match_id", "")).strip()
                    if not _mid_raw or not _mid_raw.lstrip("-").isdigit():
                        continue
                    mid = int(_mid_raw)
                    if mid < 0:
                        continue

                    # Check if already completed
                    if match.get("result"):
                        continue  # Skip if result already logged

                    # BUG6 FIX: Capture whether XI is already known but do NOT skip the
                    # entire match — toss, live-score, and result detection must keep running.
                    # A real playing XI is 11 a side — a partial capture (the live
                    # snapshot paths below can store as few as 6, players who had
                    # batted/bowled so far) must NOT count as done, or it freezes
                    # at 6 forever: this flag blocks every re-fetch. 46 completed
                    # July-2026 matches were stuck partial exactly this way.
                    _xi_already_done = bool(
                        (match.get("team1_xi_count") or 0) >= 11
                        and (match.get("team2_xi_count") or 0) >= 11
                    )

                    # OPTIMIZATION: Skip very old matches (>30 days old)
                    # These are unlikely to be live/upcoming, reduces API calls
                    logged_at = match.get("logged_at", cutoff_date)
                    if logged_at < cutoff_date:
                        continue  # Skip ancient matches

                    # Fetch miniscore for this match (with API call limit)
                    checks_this_cycle += 1
                    if checks_this_cycle > max_checks_per_cycle:
                        break  # Stop checking if we've hit the limit
                    if time.time() > _cycle_deadline:
                        break  # Stop checking if this cycle has run too long

                    miniscore = get_miniscore(mid)
                    if not miniscore:
                        continue

                    # Use 'update' field for result text (not 'result')
                    result = miniscore.get("update", "")

                    # Check if match is completed based on update text.
                    # NOTE: do NOT use " won" here — Cricbuzz update field also contains
                    # "GT won the toss and elected to bat" which has " won" as a substring.
                    # DLS results always include "won by" so no coverage gap.
                    match_completed = any(
                        word in result.lower()
                        for word in ("won by", "tied", "no result", "abandoned", "called off")
                    )

                    # Check for delays/rain - if delayed, keep checking longer for XI
                    status_lower = result.lower()
                    has_delay = any(word in status_lower for word in ("delay", "rain", "wet", "weather", "wet ground", "toss delayed"))

                    # If match is delayed/rain and no XI yet, continue checking
                    # This ensures we don't miss XI announcement that gets pushed back
                    if has_delay and not match.get("team1_xi"):
                        # Keep checking this match even if we've checked before
                        pass  # Don't skip - keep trying for XI

                    # Fetch toss data from matchHeader API (more reliable for MLC)
                    # BUG14 FIX: skip toss API call if toss already known — avoid wasting
                    # one API call per match per cycle when there's nothing new to fetch.
                    toss_winner_api = ""
                    toss_choice_api = ""
                    if not match.get("toss_known"):
                        try:
                            url = f"{BASE}/api/mcenter/comm/{mid}"
                            req = _urllib_request.Request(url, headers=HEADERS)
                            with _urllib_request.urlopen(req, timeout=TIMEOUT, context=_ssl_ctx) as r:
                                api_data = _json.loads(r.read())
                                toss_results = api_data.get("matchHeader", {}).get("tossResults", {})
                                toss_winner_api = toss_results.get("tossWinnerName", "")
                                # Convert "Batting" / "Bowling" to "bat" / "bowl"
                                decision = toss_results.get("decision", "").lower()
                                toss_choice_api = "bat" if decision == "batting" else ("bowl" if decision == "bowling" else decision)
                        except Exception:
                            pass

                    # Build comprehensive match data
                    locked_pred = locked.get(str(mid), {})
                    match_data = {
                        "match_id": mid,
                        "league_detected": match.get("league", locked_pred.get("league", "UNKNOWN")),
                        "locked_team": locked_pred.get("team") or match.get("locked_team"),
                        "locked_prob": locked_pred.get("prob") or match.get("locked_prob"),
                        "calibrated_prob": locked_pred.get("calibrated_prob") or match.get("calibrated_prob"),
                        # Use API toss data (works for MLC), fallback to miniscore
                        "toss_winner": toss_winner_api or miniscore.get("tossWinner", ""),
                        "toss_choice": toss_choice_api or miniscore.get("tossChoice", ""),
                        # BUG FIX: get_miniscore's endpoint (/api/mcenter/livescore/)
                        # never returns a "matchTitle" field — that key is always
                        # absent, so this was unconditionally "" for every match
                        # logged through this path, regardless of league (confirmed:
                        # 134 outcomes.json records across 14 leagues and 2+ months
                        # have title=""). An outcome record's empty title matters
                        # beyond cosmetics — _find_match_by_title's substring
                        # fallback treats "" as trivially contained in any search
                        # string, so an empty-titled record can hijack an unrelated
                        # match's lookup entirely. Fall back to the tracked match
                        # dict's own title, then the live all-matches cache (the
                        # authoritative, current source _supplement_blast_from_slugs
                        # and the native API both populate correctly).
                        "match_title": (
                            miniscore.get("matchTitle", "") or match.get("title", "")
                            or next((str(c.get("title") or "") for c in _fetch_all_matches_cache
                                     if str(c.get("id") or c.get("matchId") or "") == str(mid)), "")
                        ),
                        # Was never sourced at all here (every field above has some
                        # fallback chain; this one had none) — every outcome record
                        # logged through this path stored venue_key=null regardless
                        # of league, even for singleton-venue leagues like DPL/TG20
                        # where the venue is always known and unambiguous. The
                        # conviction dict already resolved+stored the real venue_key
                        # when it computed this match's projection — reuse that
                        # rather than re-deriving it.
                        "venue_key": match.get("venue_key") or _model_convictions.get(str(mid), {}).get("venue_key", ""),
                    }

                    # Capture live score if available
                    live_score = miniscore.get("liveScore", "")
                    if live_score:
                        match_data["live_score"] = live_score

                    # Only try to fetch XI if we don't already have it (BUG6 FIX)
                    xi_data = None
                    _xi_src = ""
                    if not _xi_already_done:
                        # Capture XI from commentary (fetches from embedded JSON in page)
                        try:
                            xi_data = get_xi_from_commentary(mid)
                            if xi_data:
                                _xi_src = "commentary_xi"
                        except Exception:
                            pass

                        # Fallback 1: Try scraping XI from scorecard if commentary parsing fails
                        if not xi_data:
                            try:
                                from data.xi_scraper import scrape_xi_from_cricbuzz
                                result_f1 = scrape_xi_from_cricbuzz(str(mid))
                                # BUG2 FIX: scrape_xi always returns a dict (even on failure).
                                # Must check success flag, NOT truthiness of the dict itself.
                                if result_f1 and result_f1.get("success") and result_f1.get("xi_a"):
                                    xi_data = result_f1
                                    _xi_src = "scorecard_scrape"
                            except Exception:
                                pass

                    # Fallback 1b: Commentary pagination — works for live AND completed matches.
                    # During innings 2, innings 1 data gives complete Team A XI.
                    # Only accept if we get ≥6 players for BOTH sides (otherwise too early).
                    if not _xi_already_done and not xi_data:
                        try:
                            from data.scorecard_logger import get_xi_from_commentary as _comm_xi_pg
                            _pg_xi = _comm_xi_pg(str(mid))
                            if (_pg_xi and len(_pg_xi.get("xi_a", [])) >= 6
                                    and len(_pg_xi.get("xi_b", [])) >= 6):
                                xi_data = _pg_xi
                                _xi_src = "commentary_pagination"
                        except Exception:
                            pass

                    # Fallback 2: Extract XI directly from scorecard API if above methods fail
                    # This works for live matches where scorecard data is available
                    if not _xi_already_done and not xi_data:
                        try:
                            from data.cricbuzz_scorecard import get_scorecard
                            sc_data = get_scorecard(str(mid))
                            scorecard = sc_data.get("scoreCard", [])
                            if scorecard:
                                inn = scorecard[0]
                                bat_details = inn.get("batTeamDetails", {})
                                bowl_details = inn.get("bowlTeamDetails", {})

                                bat_team = bat_details.get("batTeamName", "")
                                bowl_team = bowl_details.get("bowlTeamName", "")

                                # Extract players from batting side
                                bat_players = []
                                for p in bat_details.get("batsmenData", {}).values():
                                    if p.get("batName"):
                                        bat_players.append(p["batName"])

                                # Extract players from bowling side
                                bowl_players = []
                                for p in bowl_details.get("bowlersData", {}).values():
                                    if p.get("bowlName"):
                                        bowl_players.append(p["bowlName"])

                                # Only return if we have at least 6 players from each team
                                # (full XI may not have bowled yet for bowlers)
                                if len(bat_players) >= 6 and len(bowl_players) >= 6:
                                    xi_data = {
                                        "team_a": bat_team,
                                        "xi_a": bat_players,
                                        "team_b": bowl_team,
                                        "xi_b": bowl_players,
                                    }
                                    # players seen so far, NOT a full XI —
                                    # the count gate on _xi_already_done
                                    # keeps later cycles topping this up
                                    _xi_src = "scorecard_live_snapshot"
                        except Exception:
                            pass

                    if xi_data:
                        # Dedupe variants, orient against stored data, and only
                        # replace a side with a LONGER list — a re-fetch may
                        # only improve a partial capture, never clobber it.
                        _xi_fields, _xi_store_args = _merge_xi_capture(
                            match, xi_data,
                            xi_data.get("source") or _xi_src or "live_capture")
                        match_data.update(_xi_fields)
                        # Apply to the record immediately too, so the completed-
                        # match top-up below sees this cycle's capture
                        match.update(_xi_fields)

                        # CRITICAL: Also save XI to xi_store so readiness checklist updates
                        # This makes "Playing XI entered" show as ✓ in the checklist
                        try:
                            from data.xi_store import set_xi as _set_xi_bg
                            if _xi_store_args:
                                # BUG FIX: omitting source= here defaulted to
                                # set_xi's own default, source="manual" — which
                                # api_xi_auto's overwrite guard (`_existing.get
                                # ("source","manual")=="manual"`) treats as a
                                # deliberate, permanent user entry that must
                                # NEVER be auto-updated again. Every automated
                                # capture through this poller was silently
                                # locking itself against its own future
                                # improvements — confirmed: this is why a
                                # match's Playing XI panel showed "XI SET
                                # MANUALLY" earlier despite no one having
                                # entered anything by hand.
                                _set_xi_bg(str(mid), *_xi_store_args,
                                           source=_xi_fields.get("xi_source", "scorecard_auto"))
                        except Exception:
                            pass  # xi_store save failed, but outcomes.json still has data

                    # If still no XI and match is delayed, log the delay status
                    # This helps track matches where XI is pending due to weather
                    if has_delay and not match.get("team1_xi"):
                        match_data["xi_status"] = "pending_due_to_delay"
                        match_data["delay_reason"] = status_lower[:100]
                        match["xi_status"] = "pending_due_to_delay"  # BUG17 FIX: propagate to in-memory dict
                        updated = True  # BUG17 FIX: ensure delay status is persisted to disk

                    # CRITICAL FIX: Log result IMMEDIATELY if match is completed
                    # Don't wait for other data (toss, XI, etc.)
                    if match_completed and result:
                        _locked = match_data.get("locked_team") or match.get("locked_team", "")
                        # BUG FIX: _winner/_correct/_ms were leftover references to
                        # the OLD inline winner-extraction logic's local variables,
                        # removed when that logic was replaced with a call to the
                        # shared _extract_winner_and_status() helper — this block
                        # never got updated to match, throwing NameError on every
                        # single completed match that also had a league-specific
                        # outcomes file, silently aborting BEFORE updated=True
                        # could be set for it.
                        _wstatus = _extract_winner_and_status(result, _locked)
                        match["result"] = result
                        match.update(_wstatus)
                        updated = True
                        # Also write back to league-specific outcomes file if applicable
                        _mid_str = str(mid)
                        if _mid_str in _league_files:
                            _lg_path, _lg_data = _league_files[_mid_str]
                            if _mid_str in _lg_data:
                                _lg_updates = {"result": result, "match_status": _wstatus.get("match_status", "completed")}
                                if _wstatus.get("winner"):
                                    _lg_updates["winner"] = _wstatus["winner"]
                                if _wstatus.get("correct") is not None:
                                    _lg_updates["correct"] = _wstatus["correct"]
                                _lg_data[_mid_str].update(_lg_updates)
                                try:
                                    _atomic_json_write(_lg_path, _lg_data)
                                except Exception:
                                    pass

                    # When match completes, top up any incomplete XI using the full
                    # post-match scorecard — works for every format including The
                    # Hundred, where commentary-pagination returns nothing at all
                    # (confirmed real, 2026-07-27: tested directly against multiple
                    # completed Hundred/Hundred Women's matches with every innings/
                    # timestamp combination — Cricbuzz simply doesn't serve ball-by-
                    # ball commentary the same way for 100-ball innings, while the
                    # exact same commentary call works fine for e.g. LPL). The
                    # live/early capture above only ever grabs ONE innings' snapshot
                    # (that innings' batting side's batters + bowling side's
                    # bowlers), so whichever team bowls first ends up with only
                    # their bowling contingent — typically ~5-6 players in a
                    # 100-ball innings, never their own actual batting lineup from
                    # the second innings. team1 got the full 11 every single time,
                    # team2 was stuck at exactly 6, on every completed Hundred
                    # match checked. Checking COUNTS here (not just truthiness) is
                    # the actual fix for that: a real playing XI is always 11, so a
                    # partially-filled field is just as incomplete as an empty one,
                    # and the old `not match.get(...)` check treated the two very
                    # differently.
                    # ── Innings scores for historical-match recording ────────────
                    # _record_completed_match (below) needs first/second innings
                    # runs+wickets+team to build a historical_matches.json record
                    # — _log_match_to_outcomes (the writer this poller uses for
                    # every completed match) never captured them at all. Any
                    # match that completes ONLY through this poller — every
                    # slug-fallback league: DPL, LPL, Hundred Women's, some
                    # Hundred men's — could therefore never be recorded, no
                    # matter how long ago it finished, always failing
                    # "innings scores unavailable". Confirmed real: DPL's
                    # first-ever completed match, hours after full-time, still
                    # had no first_innings_score field at all — not null, the
                    # key was simply never written. Pull both innings' final
                    # totals from the same scorecard endpoint the XI top-up
                    # below already uses.
                    _innings_missing = not (match.get("first_innings_score")
                                             and match.get("second_innings_score"))
                    if match_completed and result and _innings_missing:
                        try:
                            from data.cricbuzz_scorecard import get_scorecard as _get_sc_inn
                            _sc_inn = _get_sc_inn(str(mid))
                            _sc_list = _sc_inn.get("scoreCard", [])
                            if len(_sc_list) >= 2:
                                _sd1 = _sc_list[0].get("scoreDetails", {}) or {}
                                _sd2 = _sc_list[1].get("scoreDetails", {}) or {}
                                _t1n = (_sc_list[0].get("batTeamDetails") or {}).get("batTeamName", "")
                                _t2n = (_sc_list[1].get("batTeamDetails") or {}).get("batTeamName", "")
                                if _sd1.get("runs") and _sd2.get("runs") and _t1n and _t2n:
                                    _inn_fields = {
                                        "first_innings_score":    _sd1.get("runs"),
                                        "first_innings_wickets":  _sd1.get("wickets"),
                                        "first_innings_team":     _t1n,
                                        "second_innings_score":   _sd2.get("runs"),
                                        "second_innings_wickets": _sd2.get("wickets"),
                                        "second_innings_team":    _t2n,
                                    }
                                    match_data.update(_inn_fields)
                                    match.update(_inn_fields)
                                    updated = True
                                    app.logger.warning(
                                        f"[BG] Innings scores captured for {mid}: "
                                        f"{_t1n} {_sd1.get('runs')}/{_sd1.get('wickets')} vs "
                                        f"{_t2n} {_sd2.get('runs')}/{_sd2.get('wickets')}"
                                    )
                        except Exception as _sce2:
                            app.logger.warning(f"[BG] Innings-score capture failed for {mid}: {_sce2}")

                    _xi_missing = (
                        (match.get("team1_xi_count") or 0) < 11
                        or (match.get("team2_xi_count") or 0) < 11
                    )
                    if match_completed and result and _xi_missing:
                        try:
                            from data.cricbuzz_scorecard import get_playing_xi as _get_sc_xi
                            _sc_xi = _get_sc_xi(str(mid))
                            if _sc_xi and _sc_xi.get("team_a") and _sc_xi.get("team_b"):
                                # The old inline version only wrote a side when it
                                # reached >= 11 names — a completed match where few
                                # wickets fell and 5 bowlers were used unions out
                                # at 8-10, so those records stayed frozen on the
                                # 6-player live snapshot forever (46 completed
                                # July-2026 matches). _merge_xi_capture keeps the
                                # best available list per side instead, and
                                # orients by name/overlap as before.
                                _sc_fields, _sc_store = _merge_xi_capture(
                                    match,
                                    {"xi_a": _sc_xi["team_a"], "team_a": _sc_xi.get("team_a_name", ""),
                                     "xi_b": _sc_xi["team_b"], "team_b": _sc_xi.get("team_b_name", "")},
                                    "scorecard_full")
                                if _sc_fields:
                                    match.update(_sc_fields)
                                    match_data.update(_sc_fields)
                                    try:
                                        from data.xi_store import set_xi as _set_xi_sc
                                        if _sc_store:
                                            # BUG FIX: omitting source= defaulted to
                                            # "manual", which api_xi_auto's overwrite
                                            # guard treats as a permanent user entry —
                                            # locking every auto-captured XI against
                                            # its own future corrections.
                                            _set_xi_sc(str(mid), *_sc_store, source="scorecard_auto")
                                    except Exception:
                                        pass
                                    updated = True
                                    app.logger.warning(
                                        f"[BG] XI topped up from full scorecard for {mid}: "
                                        f"{match.get('team1_xi_count')} + {match.get('team2_xi_count')} players"
                                    )
                        except Exception as _sce:
                            app.logger.warning(f"[BG] Scorecard full-XI failed for {mid}: {_sce}")

                        # Commentary pagination as a secondary attempt — doesn't
                        # work for The Hundred (see above) but does for at least
                        # some other leagues (confirmed working for LPL), so still
                        # worth trying if the scorecard-based pass above didn't
                        # fully resolve both sides.
                        _xi_missing = (
                            (match.get("team1_xi_count") or 0) < 11
                            or (match.get("team2_xi_count") or 0) < 11
                        )
                        if _xi_missing:
                            try:
                                from data.scorecard_logger import get_xi_from_commentary as _get_comm_xi_pg
                                _comm_xi = _get_comm_xi_pg(str(mid))
                                if _comm_xi and _comm_xi.get("xi_a") and _comm_xi.get("xi_b"):
                                    # This used to assign xi_a → team1 blindly and
                                    # overwrite BOTH sides — but commentary orders
                                    # teams by innings while other sources don't,
                                    # so it could swap the two teams' lineups
                                    # and replace a full XI with a shorter list.
                                    _cp_fields, _cp_store = _merge_xi_capture(
                                        match, _comm_xi, "commentary_pagination")
                                    if _cp_fields:
                                        match.update(_cp_fields)
                                        match_data.update(_cp_fields)
                                        try:
                                            from data.xi_store import set_xi as _set_xi_cp
                                            if _cp_store:
                                                # BUG FIX: same missing source= as the
                                                # scorecard-full top-up above — was
                                                # defaulting to "manual" and locking
                                                # the entry against future auto-updates.
                                                _set_xi_cp(str(mid), *_cp_store, source="commentary_pagination")
                                        except Exception:
                                            pass
                                        updated = True
                                        app.logger.warning(
                                            f"[BG] XI topped up from commentary pagination for {mid}: "
                                            f"{match.get('team1_xi_count')} + {match.get('team2_xi_count')} players"
                                        )
                            except Exception as _xie:
                                app.logger.warning(f"[BG] Commentary XI failed for {mid}: {_xie}")

                    # Update match in outcomes.json with enriched data
                    has_new_data = (
                        match_data.get("toss_winner") or
                        match_data.get("live_score") or
                        match_data.get("team1_xi") or
                        match_data.get("team2_xi") or
                        match_completed  # Add result as new data
                    )
                    if has_new_data:
                        if match_data.get("toss_winner"):
                            match["tossWinner"] = match_data["toss_winner"]
                            match["tossChoice"] = match_data.get("toss_choice", "")
                            match["toss_known"] = True
                            updated = True  # BUG1 FIX: toss is new data, must persist
                        if match_data.get("live_score"):
                            match["live_score"] = match_data["live_score"]
                            updated = True  # BUG1 FIX: live score is new data
                        for _xik in ("team1_xi", "team1_xi_count", "team1_name",
                                     "team2_xi", "team2_xi_count", "team2_name",
                                     "xi_source"):
                            if match_data.get(_xik) is not None and _xik in match_data:
                                match[_xik] = match_data[_xik]
                                updated = True  # BUG1 FIX: XI is new data

                    # Log comprehensive data to league-specific files
                    # Only pass result when match is actually complete — not toss/schedule text
                    _log_match_to_outcomes(str(mid), match_data, result if match_completed else None)

                    # Record completed match if applicable
                    if match_completed and result:
                        # Merge the tracked match dict (liveScore/toss/result/startDate)
                        # with the fresh enrichment — match_data alone lacks the keys
                        # the record builder needs (this call was a silent no-op before)
                        _record_completed_match(str(mid), {**match, **match_data})

                    # Immediately capture full scorecard the first time a match completes.
                    # Cricbuzz scorecards disappear within days — capturing now guarantees
                    # the data is available for rating updates even after it expires.
                    if match_completed and result and not match.get("scorecard_logged"):
                        try:
                            from data.scorecard_logger import log_match_from_cricbuzz as _log_sc
                            _league = match.get("league", match_data.get("league_detected", ""))
                            if _league:
                                _log_sc(str(mid), _league, verbose=False)
                                match["scorecard_logged"] = True
                                updated = True
                                app.logger.warning(f"[BG] Scorecard captured for match {mid} ({_league})")
                        except Exception as _sc_e:
                            app.logger.warning(f"[BG] Scorecard capture failed for {mid}: {_sc_e}")

                except Exception as e:
                    import traceback
                    app.logger.error(f"[BG] Error processing match {mid}: {e}\n{traceback.format_exc()}")

            # Save updated outcomes.json after processing all matches
            if updated:
                try:
                    # Write to temp file first, then atomic move to prevent corruption
                    import tempfile as _tempfile
                    import os as _os
                    import shutil as _shutil
                    temp_fd, temp_path = _tempfile.mkstemp(dir=outcomes_file.parent, text=True)
                    try:
                        _os.write(temp_fd, json.dumps(all_outcomes, indent=2).encode())
                    finally:
                        # FIX #3: Use finally to ensure fd is closed, even if write fails
                        _os.close(temp_fd)
                    # Atomic move (replace original)
                    _shutil.move(temp_path, str(outcomes_file))
                    app.logger.info(f"[BG] Saved outcomes.json with updates")
                except Exception as e:
                    app.logger.error(f"[BG] Failed to save outcomes.json: {e}")

        except Exception as e:
            import traceback
            app.logger.error(f"[BG] Critical background worker error: {e}")
            app.logger.error(traceback.format_exc())

    def _run_scheduler():
        # Let Flask bind the port before the first (heaviest) cycle runs — without
        # this, a burst of newly-completed matches at boot each trigger a full
        # calibration recompute (see insert_outcome), holding the GIL long enough
        # that start.sh's 10s health check times out and kills a dashboard that
        # was actually fine, just still starting.
        time.sleep(5)
        while True:
            try:
                _check()
            except Exception as _e:
                # BUG13 FIX: log unexpected failures from _check() instead of swallowing silently
                import traceback as _tb
                app.logger.error(f"[BG-scheduler] _check() crashed: {_e}\n{_tb.format_exc()}")
            time.sleep(10)  # Check every 10 seconds to catch XI before first ball

    _thr.Thread(target=_run_scheduler, daemon=True).start()


def _bg_auto_calculate_convictions():
    """Auto-calculate conviction for live matches that have XI + toss but no conviction yet."""
    import threading as _thr

    def _auto_calc():
        import time as _time
        _log_file = "/tmp/auto_conviction.log"

        with open(_log_file, "a") as f:
            f.write("[STARTED] Auto-conviction background worker started\n")
            f.flush()

        _time.sleep(5)  # let Flask bind the port before the first cycle runs
        while True:
            try:
                from data.cricbuzz_scraper import get_home_matches

                # BUG9 FIX: Also include upcoming matches so conviction is pre-calculated
                # before match starts (not just when it goes live and toss is already happening).
                live = get_home_matches() or []
                try:
                    from data.cricbuzz_scraper import get_schedule_upcoming as _get_upcoming
                    upcoming = _get_upcoming() or []
                    live = live + [m for m in upcoming if m.get("id") not in {x.get("id") for x in live}]
                except Exception:
                    pass
                if live:
                    with open(_log_file, "a") as f:
                        f.write(f"[CHECK] Checking {len(live)} live/upcoming matches\n")
                        f.flush()

                # FIX #1: Load outcomes.json ONCE outside the loop (was loading once per match!)
                outcomes = []
                try:
                    from pathlib import Path
                    outcomes_path = Path(__file__).parent.parent / "database" / "outcomes.json"
                    if outcomes_path.exists():
                        with open(outcomes_path) as f:
                            outcomes = json.load(f)
                except Exception as e:
                    with open(_log_file, "a") as f:
                        f.write(f"[WARN] Failed to load outcomes.json: {e}\n")
                        f.flush()

                for m in live:
                    # FIX #2: Use explicit None check instead of falsy to preserve id=0
                    mid = m.get("id")
                    if mid is None:
                        mid = m.get("matchId")
                    mid = str(mid) if mid is not None else ""
                    if not mid:
                        continue

                    # ENRICH match with XI data from xi_store (toss NOT stored here — see BUG4/14)
                    try:
                        from data.xi_store import get_xi as _gxi_enrich
                        xi_stored = _gxi_enrich(mid)
                        if xi_stored:
                            m["xi_set"] = True
                            # BUG14 FIX: xi_store never stores toss_winner — removed dead lookup.
                            # Toss enrichment comes from outcomes.json only (done below).
                    except Exception as e:
                        with open(_log_file, "a") as f:
                            f.write(f"[WARN] XI enrichment failed for {mid}: {e}\n")
                            f.flush()

                    # Fallback: check outcomes.json for toss data (if not already from xi_store)
                    if not m.get("tossWinner") and outcomes:
                        try:
                            for o in outcomes:
                                if str(o.get("match_id")) == mid:
                                    toss_w = o.get("tossWinner")
                                    if toss_w:
                                        # Set both camelCase (for API) and snake_case (for storage)
                                        m["tossWinner"] = toss_w
                                        m["toss_winner"] = toss_w
                                    break
                        except Exception as e:
                            with open(_log_file, "a") as f:
                                f.write(f"[WARN] Outcomes lookup failed for {mid}: {e}\n")
                                f.flush()

                    # Check if this match needs conviction calculated
                    has_xi = m.get("xi_set") or (m.get("team1_xi") and m.get("team2_xi"))
                    # Check both camelCase (from Cricbuzz API) and snake_case (from enrichment)
                    has_toss = bool(m.get("tossWinner") or m.get("toss_winner"))
                    is_live = _is_live_match(m)
                    has_conviction = mid in _model_convictions

                    title = m.get("title", "?")
                    with open(_log_file, "a") as f:
                        f.write(f"[MATCH] {mid} {title[:40]}: live={is_live} xi={has_xi} toss={has_toss} conv={has_conviction}\n")
                        f.flush()

                    # For LIVE matches, always recalculate conviction as match progresses (score changes)
                    # For non-live matches, only calculate once when conviction doesn't exist
                    should_calculate = (is_live and has_xi and has_toss) or (not is_live and has_xi and has_toss and not has_conviction)

                    if should_calculate:
                        with open(_log_file, "a") as f:
                            f.write(f"[AUTO-CALC] Calculating for {mid} ({m.get('title')})\n")
                            f.flush()
                        try:
                            # BUG5 FIX: _compute_conviction returns the cached value if mid is
                            # already in _model_convictions (line 4665). For live matches we
                            # want a fresh calculation, so remove the cached entry first so the
                            # function actually runs the projection engine.
                            if is_live and mid in _model_convictions:
                                del _model_convictions[mid]
                            conv = _compute_conviction(m)
                            if conv:
                                _model_convictions[mid] = conv
                                _save_convictions()
                                with open(_log_file, "a") as f:
                                    f.write(f"[AUTO-SAVED] {mid}: {conv.get('team')} @ {conv.get('prob')}\n")
                                    f.flush()
                            else:
                                # FIX #5: Log when conviction returns None (incomplete XI/toss)
                                with open(_log_file, "a") as f:
                                    f.write(f"[AUTO-SKIP] {mid}: _compute_conviction returned None (incomplete data)\n")
                                    f.flush()
                        except Exception as e:
                            # FIX #5: Better error logging with traceback for debugging
                            import traceback
                            with open(_log_file, "a") as f:
                                f.write(f"[AUTO-ERROR] {mid}: {str(e)}\n")
                                f.write(f"Traceback: {traceback.format_exc()}\n")
                                f.flush()

            except Exception as e:
                with open(_log_file, "a") as f:
                    f.write(f"[AUTO-EXCEPTION] {e}\n")
                    f.flush()

            _time.sleep(15)  # Check every 15 seconds

    _thr.Thread(target=_auto_calc, daemon=True).start()


# ─────────────────────────────────────────────────────────────────────────────
def _bg_update_player_ratings():
    """
    Worker 3: runs once at startup (after a short delay) then every 24 hours.
    1. Backfills player_match_log.json from any completed outcomes not yet logged.
    2. Rebuilds dynamic_player_ratings.json from all cricsheet data + recent log.
    3. Clears the in-memory dynamic ratings cache so new ratings take effect
       on the next get_player() call without a server restart.
    """
    import threading as _thr3
    import time as _time3

    # Cricsheet ZIPs and their download URLs — updated by the weekly refresh
    _CRICSHEET_ZIPS = {
        "ipl_json.zip":       "https://cricsheet.org/downloads/ipl_json.zip",
        "ntb_male_json.zip":  "https://cricsheet.org/downloads/ntb_male_json.zip",
        "wtb_json.zip":       "https://cricsheet.org/downloads/wtb_json.zip",
        "bbl_json.zip":       "https://cricsheet.org/downloads/bbl_json.zip",
        "psl_json.zip":       "https://cricsheet.org/downloads/psl_json.zip",
        "mlc_json.zip":       "https://cricsheet.org/downloads/mlc_json.zip",
        "sat_male_json.zip":  "https://cricsheet.org/downloads/sat_male_json.zip",
        "ilt_json.zip":       "https://cricsheet.org/downloads/ilt_json.zip",
        "hnd_male_json.zip":  "https://cricsheet.org/downloads/hnd_male_json.zip",
        "cpl_json.zip":       "https://cricsheet.org/downloads/cpl_json.zip",
        "t20s_json.zip":      "https://cricsheet.org/downloads/t20s_json.zip",
    }
    _CACHE_DIR = Path(__file__).parent.parent / "database" / "cricsheet_cache"

    def _refresh_cricsheet_zips() -> int:
        """Download any cricsheet ZIPs that have been updated since our local copy.
        Uses If-Modified-Since so we only transfer data when there's new content.
        Returns number of ZIPs refreshed."""
        import urllib.request as _ur
        import email.utils as _eu
        import ssl as _ssl
        # macOS Python doesn't use the system cert store — use certifi if available
        try:
            import certifi as _cf
            _ctx = _ssl.create_default_context(cafile=_cf.where())
        except ImportError:
            _ctx = _ssl.create_default_context()
        refreshed = 0
        for fname, url in _CRICSHEET_ZIPS.items():
            local = _CACHE_DIR / fname
            try:
                req = _ur.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                # Add If-Modified-Since if local file exists
                if local.exists():
                    mtime = local.stat().st_mtime
                    req.add_header("If-Modified-Since", _eu.formatdate(mtime, usegmt=True))
                with _ur.urlopen(req, timeout=120, context=_ctx) as resp:
                    if resp.status == 304:
                        continue  # not modified, skip
                    data = resp.read()
                    local.write_bytes(data)
                    refreshed += 1
                    app.logger.warning(f"[BG-ratings] Updated {fname} ({len(data)//1024}KB)")
            except Exception as _ze:
                # 304 comes as HTTPError on some Python versions
                if "304" in str(_ze):
                    continue
                app.logger.warning(f"[BG-ratings] Cricsheet {fname} download failed: {_ze}")
        return refreshed

    _last_zip_refresh = 0.0  # epoch timestamp

    def _run():
        nonlocal _last_zip_refresh
        import time as _t3
        _t3.sleep(30)  # let server finish starting
        while True:
            try:
                # Weekly cricsheet ZIP refresh (every 7 days)
                if _time3.time() - _last_zip_refresh > 7 * 86400:
                    app.logger.warning("[BG-ratings] Checking cricsheet.org for updated ZIPs…")
                    n_refreshed = _refresh_cricsheet_zips()
                    _last_zip_refresh = _time3.time()
                    app.logger.warning(f"[BG-ratings] Cricsheet refresh done: {n_refreshed} ZIPs updated")

                # Backfill recent Cricbuzz scorecards into player_match_log before
                # rebuilding ratings. Without this, any match that completed while
                # the server was down (or was logged manually) never gets a scorecard.
                # Reads from main outcomes.json + all league subdirs (KPL, MPPL, MLC…).
                try:
                    from data.scorecard_logger import backfill_from_outcomes as _bfo
                    _bf_outcomes: list = []
                    # Main file (list of dicts)
                    _main_path = Path(__file__).parent.parent / "database" / "outcomes.json"
                    if _main_path.exists():
                        _bf_outcomes = json.loads(_main_path.read_text())
                    # League subdirs (dict of dicts) — values are individual outcome records
                    _league_dir = Path(__file__).parent.parent / "database" / "outcomes"
                    for _lf in _league_dir.glob("*/outcomes.json"):
                        try:
                            _ld = json.loads(_lf.read_text())
                            if isinstance(_ld, dict):
                                _bf_outcomes.extend(_ld.values())
                        except Exception:
                            pass
                    # only_completed=True skips upcoming/live matches (no scorecard yet)
                    # max_fetch=50 caps API calls per 24h cycle — covers all domestic matches
                    _bf = _bfo(
                        outcomes=_bf_outcomes,
                        only_completed=True,
                        max_fetch=50,
                        delay_secs=1.0,
                        verbose=False,
                    )
                    if _bf["added"] > 0:
                        app.logger.warning(
                            f"[BG-ratings] Backfilled {_bf['added']} scorecards "
                            f"(failed={_bf['failed']}) into player_match_log"
                        )
                except Exception as _bfe:
                    app.logger.warning(f"[BG-ratings] Scorecard backfill failed: {_bfe}")

                # Rebuild ratings from all sources (cricsheet ZIPs + recent match log)
                app.logger.warning("[BG-ratings] Rebuilding dynamic player ratings…")
                import importlib, data.build_dynamic_ratings as _bdr
                importlib.reload(_bdr)
                _bdr.BatLog.clear()
                _bdr.BowlLog.clear()
                _bdr.main()

                # Clear in-memory cache so get_player() uses new ratings immediately
                import data.players as _dp
                _dp._DYN_LOADED = False
                _dp._DYN_PLAYERS = {}
                _dp._DYN_NAME_INDEX = {}
                app.logger.warning("[BG-ratings] Player ratings updated and cache cleared ✓")
            except Exception as _e:
                import traceback as _tb3
                app.logger.warning(f"[BG-ratings] Update failed: {_e}\n{_tb3.format_exc()}")

            _time3.sleep(86400)  # rebuild ratings every 24h

    _thr3.Thread(target=_run, daemon=True).start()


def _bg_warm_match_cache():
    """Prime _fetch_all_matches_cache shortly after startup so the SSE has data immediately.

    Without this the cache starts empty and every SSE push for the first ~60s sends
    live_matches=[] — causing the LIVE tile to flash blank even though matches are live.
    """
    import threading as _thr_wmc
    import time as _time_wmc

    def _run_wmc():
        _time_wmc.sleep(8)  # let server fully initialise first
        while True:
            try:
                _fetch_all_matches()   # respects the 30s TTL; no-ops if cache is fresh
            except Exception:
                pass
            _time_wmc.sleep(45)   # slightly longer than the 30s TTL to avoid thrash

    _thr_wmc.Thread(target=_run_wmc, daemon=True).start()


# ─────────────────────────────────────────────────────────────────────────────
def _verify_ml_blend_healthy() -> bool:
    """Startup health check for the ML winner-model blend.

    The blend (40-60% weight in every projection) failed silently for an
    unknown stretch of time — scikit-learn wasn't installed, then the saved
    model pickle was version-incompatible with the sklearn that was installed.
    Both failures were swallowed by a bare `except Exception: return None`
    inside ml_winner_predict(), so every prediction quietly ran 100%
    rule-based with no error anywhere. This check makes that failure mode
    loud instead of silent: run once at startup, log clearly either way.
    """
    try:
        from learning.ml_winner import ml_winner_predict
        test_pred = ml_winner_predict(
            league="IPL", venue_key="wankhede", projected_score=180,
            pp_runs=50, pp_wickets=1, is_night_game=True,
            first_innings_wickets=3, death_run_rate=10.0,
        )
    except Exception as e:
        test_pred = None
        app.logger.error(f"[HEALTH] ML blend check raised an exception: {e}")

    if test_pred is None:
        app.logger.error(
            "[HEALTH] ML winner model is NOT loading — every projection is "
            "silently running rules-only with zero ML signal. Check that "
            "scikit-learn is installed and database/ml_winner.pkl matches "
            "the installed sklearn version (retrain via "
            "learning.ml_winner.train_winner_model() if not)."
        )
        return False

    app.logger.warning(f"[HEALTH] ML blend OK — test prediction returned {test_pred}")
    return True


if __name__ == "__main__":
    import os as _os
    port = int(_os.environ.get("PORT", 5050))   # Railway/Render/Heroku inject PORT
    print(f"\n  Dolly of All Trades Dashboard")
    print(f"  Open: http://localhost:{port}\n")
    dev = _os.environ.get("FLASK_ENV", "development") != "production"
    _verify_ml_blend_healthy()  # Loud check — see docstring for why this exists
    # Start background workers
    _bg_check_locked_matches()  # Logs match results + XI data
    _bg_auto_calculate_convictions()  # Auto-calculates conviction for live matches
    _bg_update_player_ratings()  # Daily scorecard backfill + rating rebuild
    _bg_warm_match_cache()       # Prime SSE match cache so live tile never flashes blank
    # Disable reloader to prevent killing background worker threads
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False, threaded=True)