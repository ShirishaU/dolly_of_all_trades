"""
Odds snapshot logger — persists a timestamped market-odds + model-prediction
snapshot for every live match, going forward.

Nothing before this saved any of it: exchange_odds and model win_prob were
both recomputed fresh every poll and discarded the moment the next poll
overwrote them. outcomes.json only ever keeps the single locked_prob at
lock time (confirmed: only 2 of 2305 rows have ANY odds field populated at
all, and those are one-sided). That's blocked three separate things this
session — validating the flip-risk fix against real historical market
prices instead of model confidence, auditing past "both sides mispriced"
anomalies (e.g. an MLC match seen with both sides under 1.01), and
detecting genuine mid-match favourite swings. This logs every real
snapshot from here on so all three become answerable.

Usage: log_odds_snapshot(match) once per live match per poll — called from
dashboard/app.py's _generate_all_alerts(), which already iterates every
live match once per poll with per-match exception isolation. Call
prune_stale_snapshot_tracking(current_live_ids) alongside it (same pattern
as models/entry_alerter.py's prune_stale_momentum_tracking) to bound memory.
"""
import json
import time
from datetime import datetime
from pathlib import Path

_ROOT = Path(__file__).parent.parent
_LOG_PATH = _ROOT / "database" / "odds_snapshots.jsonl"

# Both /api/state and /stream call _generate_all_alerts() — /stream alone
# polls every 5s per connected browser tab, so logging unconditionally would
# fill this file with near-identical rows whenever odds haven't moved. Log
# immediately on any real odds change (that's the signal that matters), but
# throttle to a heartbeat when the market is quiet so quiet periods still
# get periodic coverage without spamming.
_MIN_LOG_INTERVAL_SECS = 60.0

_last_logged: dict[str, tuple] = {}   # match_id -> (last_write_epoch, odds_tuple)


def log_odds_snapshot(match: dict) -> None:
    """
    Append one row to database/odds_snapshots.jsonl for `match` if it
    carries a real market price on either side. No-ops silently when
    there's nothing real to log (no market yet, source == "default") or on
    any I/O error — this must never be able to break the alert-generation
    loop it's called from.
    """
    try:
        exo = match.get("exchange_odds") or {}
        if not exo or exo.get("source") == "default":
            return

        ta = exo.get("team_a") or {}
        tb = exo.get("team_b") or {}
        ta_back, ta_lay = ta.get("back", 0), ta.get("lay", 0)
        tb_back, tb_lay = tb.get("back", 0), tb.get("lay", 0)
        if not (ta_back > 1.0 or tb_back > 1.0):
            return  # no real price on either side yet

        match_id = str(match.get("id") or match.get("matchId") or match.get("match_id") or "")
        odds_tuple = (ta_back, ta_lay, tb_back, tb_lay)
        now = time.time()
        last = _last_logged.get(match_id)
        if last and odds_tuple == last[1] and (now - last[0]) < _MIN_LOG_INTERVAL_SECS:
            return  # odds unchanged and heartbeat interval not yet elapsed
        _last_logged[match_id] = (now, odds_tuple)

        proj = match.get("projection") or {}
        sc   = match.get("scorecard") or {}

        entry = {
            "timestamp":      datetime.utcnow().isoformat(),
            "match_id":       match_id,
            "title":          match.get("title", ""),
            "league":         match.get("league_detected", "UNKNOWN"),
            "batting_team":   match.get("batting_team", ""),
            "bowling_team":   match.get("bowling_team", ""),
            "team_a_name":    ta.get("name", ""),
            "team_a_back":    ta_back,
            "team_a_lay":     ta_lay,
            "team_b_name":    tb.get("name", ""),
            "team_b_back":    tb_back,
            "team_b_lay":     tb_lay,
            "odds_source":    exo.get("source", ""),
            "model_win_prob": proj.get("win_prob"),
            "over":           sc.get("over", 0.0),
            "score":          sc.get("score", 0),
            "wickets":        sc.get("wickets", 0),
            "match_ended":    bool(match.get("matchEnded")),
        }

        with open(_LOG_PATH, "a") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception:
        pass


def prune_stale_snapshot_tracking(current_live_ids: set[str]) -> None:
    """Call once per poll with every currently-live match_id. Releases
    _last_logged entries for matches no longer live — same leak class
    already fixed for _microstructure_tracker via
    prune_stale_momentum_tracking; this tracker needs its own cleanup since
    it's a separate module-level dict."""
    for done_id in (set(_last_logged.keys()) - current_live_ids):
        _last_logged.pop(done_id, None)
