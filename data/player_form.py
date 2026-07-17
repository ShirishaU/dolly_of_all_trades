"""
Player recent-form lookup from player_match_log.json.

Records per-match batting/bowling lines from cricsheet (historical) and
Cricbuzz scorecards (ongoing). Provides a form_adj signal used by the
projection engine to boost/penalise players on hot/cold streaks.

Usage:
    from data.player_form import get_batting_form, get_bowling_form, get_form_adj
"""

from __future__ import annotations

import json
import os
import re
from datetime import date
from pathlib import Path
from typing import Optional

_LOG_PATH = Path(__file__).parent.parent / "database" / "player_match_log.json"

# ── form constants ──────────────────────────────────────────────────────────
_N_DEFAULT        = 5      # matches used for form window
_MIN_BALLS_BAT    = 8      # ignore innings with fewer balls (run-out, edge case)
_MIN_BALLS_BOWL   = 12     # ignore bowling stints with fewer balls
_MIN_SPELLS       = 3      # minimum bowling spells to compute form (part-timers excluded)
_MIN_INNINGS      = 3      # minimum batting innings to compute form
_HOT_SR_DELTA     = 15     # SR points above season baseline → hot form
_COLD_SR_DELTA    = -18    # SR points below baseline → cold form
_HOT_ECON_DELTA   = -1.2   # economy below baseline → hot bowling form
_COLD_ECON_DELTA  = 1.5    # economy above baseline → cold bowling form
_MAX_FORM_ADJ     = 0.06   # cap per player (raised from 0.04 — form is now primary signal)

# season-aggregate baselines
# IPL 2026 — player_stats_2026.json (cricsheet + manual)
_SEASON_STATS_PATH = Path(__file__).parent.parent / "database" / "player_stats_2026.json"
_SEASON_STATS: dict = {}

# T20B — computed from player_match_log.json (all T20B innings we have on file)
_T20B_STATS_PATH = Path(__file__).parent.parent / "database" / "player_stats_t20b.json"
_T20B_STATS: dict = {}

# Per-league stats registry — add new leagues here as files are built
_LEAGUE_STATS: dict[str, dict] = {}   # populated at load time

# ── cache ───────────────────────────────────────────────────────────────────
_LOG: dict = {}
_LOG_LOADED = False

# Rolling 6-month T20 baseline cache: (player_surname_lower, cutoff_date) → {sr, economy, ...}
# cutoff_date = YYYY-MM-DD string — exact match prevents stale hits across backtest matches
_ROLLING_CACHE: dict[tuple, dict] = {}


def _load_log() -> None:
    global _LOG, _LOG_LOADED
    if _LOG_LOADED:
        return
    try:
        _LOG = json.loads(_LOG_PATH.read_text())
    except Exception:
        _LOG = {"version": 1, "matches": {}}
    _LOG_LOADED = True


def _load_season_stats() -> None:
    global _SEASON_STATS, _T20B_STATS, _LEAGUE_STATS
    if _SEASON_STATS:
        return

    # Rebuild all per-league stats files from match log before loading
    try:
        from data.build_player_stats import auto_build
        auto_build()
    except Exception:
        pass

    try:
        _SEASON_STATS = json.loads(_SEASON_STATS_PATH.read_text())
    except Exception:
        _SEASON_STATS = {}
    try:
        _T20B_STATS = json.loads(_T20B_STATS_PATH.read_text())
    except Exception:
        _T20B_STATS = {}

    # Load any other league stats files built by build_player_stats
    _db = Path(__file__).parent.parent / "database"
    _extra: dict[str, dict] = {}
    _file_map = {
        "T20_MUMBAI":  _db / "player_stats_t20mumbai.json",
        "MLC":         _db / "player_stats_mlc.json",
        "T20WC":       _db / "player_stats_t20wc_women.json",
        "WT20WC":      _db / "player_stats_wt20wc.json",
        "WTB":         _db / "player_stats_wblast.json",
        "PSL":         _db / "player_stats_psl.json",
        "SA20":        _db / "player_stats_sa20.json",
        "BBL":         _db / "player_stats_bbl.json",
        "CPL":         _db / "player_stats_cpl.json",
        "ILT20":       _db / "player_stats_ilt20.json",
        "KPL":         _db / "player_stats_kpl.json",
        "MPPL":        _db / "player_stats_mppl.json",
        "THE_HUNDRED": _db / "player_stats_thehundred.json",
        "TG20":        _db / "player_stats_tg20.json",
        "LPL":         _db / "player_stats_lpl.json",
    }
    for lg, path in _file_map.items():
        if path.exists():
            try:
                _extra[lg] = json.loads(path.read_text())
            except Exception:
                pass

    # Register per-league lookups
    _LEAGUE_STATS = {
        "IPL":        _SEASON_STATS,
        "T20_BLAST":  _T20B_STATS,
        **_extra,
    }


_load_log()
_load_season_stats()


# ── name matching ────────────────────────────────────────────────────────────
def _norm(name: str) -> str:
    """Lowercase, strip punctuation."""
    return re.sub(r"[^a-z ]", "", name.lower()).strip()


def _names_match(query: str, stored: str) -> bool:
    """Fuzzy player name match.

    Handles:
      • Exact match (case-insensitive)
      • Initials form: "RG Sharma" ↔ "Rohit Sharma"
      • Surname match when unique enough (len > 5)
      • cricsheet → cricbuzz name drift (e.g. "Shubman Gill" vs "Shubman Gill")
    """
    q = _norm(query)
    s = _norm(stored)
    if q == s:
        return True
    # substring containment
    if q in s or s in q:
        return True
    q_parts = q.split()
    s_parts = s.split()
    if not q_parts or not s_parts:
        return False
    # Surname + first initial
    if q_parts[-1] == s_parts[-1] and q_parts[0][0] == s_parts[0][0]:
        return True
    # Unique long surname
    if len(q_parts[-1]) >= 6 and q_parts[-1] == s_parts[-1]:
        return True
    return False


def _rolling_t20_baseline(
    player_name: str,
    before_date: Optional[str] = None,
    months: int = 6,
) -> dict:
    """
    Compute a player's personal baseline from their last `months` months of T20
    appearances across ALL leagues in the log.

    This fires when no league-specific static file has the player — e.g. a T20B
    player with no IPL record, or any player at the start of a new league season.

    Returns dict with keys 'sr' and/or 'economy' (same shape as _SEASON_STATS entries).
    Returns {} if fewer than _MIN_INNINGS appearances in the window.
    """
    import statistics as _stats_mod
    from datetime import date as _date_cls, timedelta as _td

    _load_log()
    _load_season_stats()

    # Determine the 6-month window: (window_start, window_end)
    if before_date:
        cutoff = before_date           # exclusive upper bound
        # 6 months back: subtract ~183 days
        try:
            y, m, d = int(cutoff[:4]), int(cutoff[5:7]), int(cutoff[8:10])
            end_dt    = _date_cls(y, m, d)
            start_dt  = end_dt - _td(days=months * 30)
            window_start = str(start_dt)
            window_end   = cutoff
        except Exception:
            window_start = ""
            window_end   = cutoff
    else:
        from datetime import date as _today
        end_dt   = _today.today()
        start_dt = end_dt - _td(days=months * 30)
        window_start = str(start_dt)
        window_end   = str(end_dt)
        cutoff = window_end

    # Cache key: player surname + full cutoff date (exact — safe across backtest matches)
    cache_key = (_norm(player_name).split()[-1], cutoff[:10])
    if cache_key in _ROLLING_CACHE:
        return _ROLLING_CACHE[cache_key]

    bat_srs:   list[float] = []
    bowl_econ: list[float] = []

    matches = _LOG.get("matches", {})
    for match in matches.values():
        mdate = match.get("date", "")
        if not mdate:
            continue
        if window_start and mdate < window_start:
            continue
        if mdate >= window_end:
            continue
        # Batting
        for b in match.get("batting", []):
            if _names_match(player_name, b["player"]):
                balls = b.get("balls", 0)
                runs  = b.get("runs", 0)
                if balls >= _MIN_BALLS_BAT:
                    bat_srs.append(runs / balls * 100)
                break
        # Bowling
        for b in match.get("bowling", []):
            if _names_match(player_name, b["player"]):
                balls = round(b.get("overs", 0) * 6)
                econ  = b.get("economy")
                if balls >= _MIN_BALLS_BOWL and econ is not None:
                    bowl_econ.append(econ)
                break

    result: dict = {}
    if len(bat_srs) >= _MIN_INNINGS:
        result["sr"]          = round(sum(bat_srs) / len(bat_srs), 1)
        result["bat_innings"] = len(bat_srs)
        result["_source"]     = "rolling_6m"
    if len(bowl_econ) >= _MIN_SPELLS:
        result["economy"]      = round(sum(bowl_econ) / len(bowl_econ), 2)
        result["bowl_spells"]  = len(bowl_econ)
        result["_source"]      = "rolling_6m"

    _ROLLING_CACHE[cache_key] = result
    return result


def _find_season_baseline(
    player_name: str,
    league: Optional[str] = None,
    before_date: Optional[str] = None,
) -> dict:
    """Return season stats dict for player.

    Priority:
      1. League-specific static file (T20B 2025, IPL 2026, etc.)
      2. IPL stats fallback (overseas players with IPL records)
      3. Rolling 6-month T20 baseline computed from the match log
         — fires for any player who has played T20 cricket recently
         — much better than the old "SR>150=warm" blunt rule
    """
    # 1. League-specific file
    if league and league in _LEAGUE_STATS:
        for key, val in _LEAGUE_STATS[league].items():
            if key.startswith("_"):
                continue
            if _names_match(player_name, key):
                return val
    # 2. IPL season stats (covers overseas players in non-IPL leagues)
    if league != "IPL":
        for key, val in _SEASON_STATS.items():
            if _names_match(player_name, key):
                return val
    # 3. Rolling 6-month cross-league baseline from match log
    rolling = _rolling_t20_baseline(player_name, before_date=before_date)
    if rolling:
        return rolling
    return {}


# ── core form computation ───────────────────────────────────────────────────
def get_batting_form(
    player_name: str,
    n: int = _N_DEFAULT,
    league: Optional[str] = None,
    after_date: Optional[str] = None,
    before_date: Optional[str] = None,   # exclude matches on/after this date (backtest cutoff)
) -> dict:
    """
    Return batting form for last *n* innings.

    Returns dict with keys:
      innings      – actual innings found
      runs         – list of run scores
      balls        – list of balls faced
      avg_runs     – mean runs per inning
      avg_sr       – mean strike rate
      baseline_sr  – season aggregate SR (from player_stats_2026.json)
      sr_delta     – avg_sr − baseline_sr
      form_label   – "hot" | "warm" | "neutral" | "cold" | "unknown"
      last_scores  – readable string e.g. "45(32) 12(8) 67(41)"
    """
    _load_log()
    matches = _LOG.get("matches", {})

    innings_data: list[dict] = []
    for _key, match in sorted(matches.items(), key=lambda x: x[1].get("date", ""), reverse=True):
        if league and match.get("league") != league:
            continue
        if after_date and match.get("date", "") < after_date:
            continue
        if before_date and match.get("date", "") >= before_date:
            continue
        for b in match.get("batting", []):
            if _names_match(player_name, b["player"]):
                if b.get("balls", 0) >= _MIN_BALLS_BAT:
                    innings_data.append(b)
                    break  # one batting line per match
        if len(innings_data) >= n:
            break

    if len(innings_data) < _MIN_INNINGS:
        return {"innings": len(innings_data), "form_label": "unknown"}

    runs_list  = [b["runs"] for b in innings_data]
    balls_list = [b["balls"] for b in innings_data]
    srs        = [r / bl * 100 for r, bl in zip(runs_list, balls_list) if bl > 0]

    avg_runs = round(sum(runs_list) / len(runs_list), 1)
    avg_sr   = round(sum(srs) / len(srs), 1) if srs else None

    # Consistency: 1 − coefficient_of_variation of SR across last N innings.
    # CV = std(SR) / mean(SR).  Low CV → reliable performer (score near 1).
    # High CV → boom-bust player (score near 0 means the form label is noisy).
    # Requires ≥ 3 innings and non-zero mean to be meaningful.
    consistency_score: Optional[float] = None
    if len(srs) >= 3 and avg_sr and avg_sr > 0:
        import statistics
        _std_sr = statistics.stdev(srs)
        _cv     = _std_sr / avg_sr
        # Normalise: CV=0 → score=1.0 (perfectly consistent); CV=1.0+ → score=0.0
        consistency_score = round(max(0.0, 1.0 - _cv), 3)

    baseline = _find_season_baseline(player_name, league=league, before_date=before_date)
    baseline_sr = baseline.get("sr")
    sr_delta = round(avg_sr - baseline_sr, 1) if (avg_sr and baseline_sr) else None

    if sr_delta is not None:
        form_label = (
            "hot"     if sr_delta >= _HOT_SR_DELTA else
            "cold"    if sr_delta <= _COLD_SR_DELTA else
            "warm"    if sr_delta >= 5 else
            "neutral"
        )
    elif avg_sr is not None:
        form_label = "warm" if avg_sr >= 150 else "neutral"
    else:
        form_label = "unknown"

    last_scores = "  ".join(
        f"{b['runs']}({b['balls']})" for b in innings_data
    )
    return {
        "innings":         len(innings_data),
        "runs":            runs_list,
        "balls":           balls_list,
        "avg_runs":        avg_runs,
        "avg_sr":          avg_sr,
        "baseline_sr":     baseline_sr,
        "sr_delta":        sr_delta,
        "form_label":      form_label,
        "consistency":     consistency_score,   # 1.0 = rock solid, 0.0 = all over the place
        "last_scores":     last_scores,
    }


def get_bowling_form(
    player_name: str,
    n: int = _N_DEFAULT,
    league: Optional[str] = None,
    after_date: Optional[str] = None,
    before_date: Optional[str] = None,   # exclude matches on/after this date (backtest cutoff)
) -> dict:
    """
    Return bowling form for last *n* spells.

    Returns dict with keys:
      spells       – actual spells found
      wickets      – list of wickets per spell
      economy      – list of economies
      avg_wickets  – mean wickets per spell
      avg_economy  – mean economy
      baseline_econ – season aggregate economy
      econ_delta   – avg_economy − baseline_econ
      form_label   – "hot" | "warm" | "neutral" | "cold" | "unknown"
      last_spells  – readable string e.g. "2/28 1/34 3/22"
    """
    _load_log()
    matches = _LOG.get("matches", {})

    spells_data: list[dict] = []
    for _key, match in sorted(matches.items(), key=lambda x: x[1].get("date", ""), reverse=True):
        if league and match.get("league") != league:
            continue
        if after_date and match.get("date", "") < after_date:
            continue
        if before_date and match.get("date", "") >= before_date:
            continue
        for bwl in match.get("bowling", []):
            if _names_match(player_name, bwl["player"]):
                balls = round(bwl.get("overs", 0) * 6)
                if balls >= _MIN_BALLS_BOWL:
                    spells_data.append(bwl)
                    break
        if len(spells_data) >= n:
            break

    if len(spells_data) < _MIN_SPELLS:
        return {"spells": len(spells_data), "form_label": "unknown"}

    wkt_list   = [b["wickets"] for b in spells_data]
    econ_list  = [b["economy"] for b in spells_data if b.get("economy") is not None]

    avg_wickets = round(sum(wkt_list) / len(wkt_list), 2)
    avg_economy = round(sum(econ_list) / len(econ_list), 2) if econ_list else None

    # Consistency: 1 − CV of economy across last N spells.
    # A bowler going 7.0 / 7.2 / 6.8 is very consistent (score ~0.97).
    # A bowler going 5.0 / 14.0 / 6.5 is boom-bust (score ~0.4) — form label
    # matters less because one bad over swings the whole spell.
    consistency_score: Optional[float] = None
    if len(econ_list) >= 3 and avg_economy and avg_economy > 0:
        import statistics
        _std_econ = statistics.stdev(econ_list)
        _cv       = _std_econ / avg_economy
        consistency_score = round(max(0.0, 1.0 - _cv), 3)

    baseline = _find_season_baseline(player_name, league=league, before_date=before_date)
    baseline_econ = baseline.get("economy")
    econ_delta = round(avg_economy - baseline_econ, 2) if (avg_economy and baseline_econ) else None

    if econ_delta is not None:
        form_label = (
            "hot"     if econ_delta <= _HOT_ECON_DELTA else
            "cold"    if econ_delta >= _COLD_ECON_DELTA else
            "warm"    if econ_delta <= -0.4 else
            "neutral"
        )
    elif avg_economy is not None:
        form_label = "hot" if avg_economy <= 7.5 else "neutral"
    else:
        form_label = "unknown"

    last_spells = "  ".join(
        f"{b['wickets']}/{b['runs_conceded']}({b['overs']}ov)" for b in spells_data
    )
    return {
        "spells":        len(spells_data),
        "wickets":       wkt_list,
        "economy":       econ_list,
        "avg_wickets":   avg_wickets,
        "avg_economy":   avg_economy,
        "baseline_econ": baseline_econ,
        "econ_delta":    econ_delta,
        "form_label":    form_label,
        "consistency":   consistency_score,   # 1.0 = metronomic, 0.0 = unpredictable
        "last_spells":   last_spells,
    }


def get_form_adj(
    player_name: str,
    role: str = "bat",
    league: Optional[str] = None,
    n: int = _N_DEFAULT,
    before_date: Optional[str] = None,
) -> tuple[float, str]:
    """
    Return (probability_adjustment, note) for a single player's recent form.
    Positive adj = player boosts batting team win prob; negative = weakens it.

    role:
      "bat"  → uses batting form (SR delta vs baseline)
      "bowl" → uses bowling form (economy delta vs baseline)
    before_date: only include match log entries before this date (backtest cutoff)
    """
    if role == "bat":
        form = get_batting_form(player_name, n=n, league=league, before_date=before_date)
        label = form.get("form_label", "unknown")
        sr_delta = form.get("sr_delta")
        innings = form.get("innings", 0)

        if label == "unknown" or innings < 2:
            return 0.0, ""

        # Scale: ±0.01 per 10 SR points
        if sr_delta is not None:
            raw_adj = sr_delta / 10 * 0.01
        elif label == "hot":
            raw_adj = 0.03
        elif label == "cold":
            raw_adj = -0.03
        else:
            raw_adj = 0.0

        # Consistency multiplier: reliable players (low variance) carry full weight.
        # Boom-bust players get scaled to 60–100% of their form adj.
        # Score 1.0 → ×1.0 (full), score 0.0 → ×0.60 (still matters, just less certain).
        consistency = form.get("consistency")
        if consistency is not None:
            _c_mult = 0.60 + 0.40 * consistency
            raw_adj *= _c_mult
            _c_tag = f"  consistency={consistency:.2f}"
        else:
            _c_tag = ""

        adj = max(-_MAX_FORM_ADJ, min(_MAX_FORM_ADJ, raw_adj))
        note = (
            f"{player_name.split()[-1]} bat-form: {label} "
            f"(SR {form.get('avg_sr',0):.0f} vs base {form.get('baseline_sr','?')}, "
            f"last {innings}{_c_tag}) → {adj:+.3f}"
        ) if adj != 0 else ""
        return round(adj, 4), note

    elif role == "bowl":
        form = get_bowling_form(player_name, n=n, league=league, before_date=before_date)
        label = form.get("form_label", "unknown")
        econ_delta = form.get("econ_delta")
        spells = form.get("spells", 0)

        if label == "unknown" or spells < 2:
            return 0.0, ""

        # All adjs are from BATTING TEAM perspective (positive = good for batting team).
        # Hot bowler (econ_delta NEGATIVE) → batting team finds it harder → negative adj.
        # Cold bowler (econ_delta POSITIVE) → easier to score → positive adj for batting team.
        if econ_delta is not None:
            raw_adj = econ_delta / 1.2 * 0.02   # delta=-1.2 → adj=-0.02 (hurts batting team)
        elif label == "hot":
            raw_adj = -0.02
        elif label == "cold":
            raw_adj = 0.02
        else:
            raw_adj = 0.0

        # Consistency multiplier: a metronome bowler (goes 7.0/7.1/6.9 every game)
        # in hot form is genuinely dangerous. A wild bowler who had 2 good spells
        # and 3 bad ones has an unreliable form signal — scale it back.
        consistency = form.get("consistency")
        if consistency is not None:
            _c_mult = 0.60 + 0.40 * consistency
            raw_adj *= _c_mult
            _c_tag = f"  consistency={consistency:.2f}"
        else:
            _c_tag = ""

        adj = max(-_MAX_FORM_ADJ, min(_MAX_FORM_ADJ, raw_adj))
        note = (
            f"{player_name.split()[-1]} bowl-form: {label} "
            f"(econ {form.get('avg_economy','?')} vs base {form.get('baseline_econ','?')}, "
            f"last {spells}{_c_tag}) → {adj:+.3f}"
        ) if adj != 0 else ""
        return round(adj, 4), note

    return 0.0, ""


def get_team_xi_form_adj(
    xi_players: list[str],
    batting_team: bool,
    league: Optional[str] = None,
    n: int = _N_DEFAULT,
    before_date: Optional[str] = None,
) -> tuple[float, list[str]]:
    """
    Aggregate form adjustment across all XI players.
    batting_team=True → sum batting form adjs
    batting_team=False → sum bowling form adjs (as defensive signal)

    Returns (total_adj, [notable_notes]) capped at ±0.12.
    """
    total = 0.0
    notes = []

    for player in xi_players:
        role = "bat" if batting_team else "bowl"
        adj, note = get_form_adj(player, role=role, league=league, n=n, before_date=before_date)
        if adj != 0:
            total += adj
            if abs(adj) >= 0.015 and note:
                notes.append(note)

    # Cap team-level aggregate: form is now the primary differentiator,
    # raised from ±0.08 to ±0.12 to give it room to speak.
    total = max(-0.12, min(0.12, total))
    return round(total, 4), notes


def invalidate_cache() -> None:
    """Force reload of log on next call (call after scorecard_logger writes)."""
    global _LOG_LOADED
    _LOG_LOADED = False


def get_log_summary() -> dict:
    """Return summary stats about the loaded log."""
    _load_log()
    matches = _LOG.get("matches", {})
    by_league: dict[str, int] = {}
    for v in matches.values():
        lg = v.get("league", "unknown")
        by_league[lg] = by_league.get(lg, 0) + 1
    batting_rows = sum(len(m.get("batting", [])) for m in matches.values())
    bowling_rows = sum(len(m.get("bowling", [])) for m in matches.values())
    return {
        "total_matches": len(matches),
        "by_league": by_league,
        "batting_records": batting_rows,
        "bowling_records": bowling_rows,
        "last_updated": _LOG.get("last_updated", "never"),
    }
