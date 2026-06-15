"""
Build per-league player stats files from player_match_log.json.

Aggregates every batting and bowling entry across all logged matches,
grouped by league.  Writes one JSON file per league:

    database/player_stats_<league_lower>.json

Existing files (e.g. player_stats_2026.json for IPL, player_stats_t20b.json
for T20_BLAST) are MERGED — log-derived aggregates only fill gaps or update
totals for players already present.  If a player appears in both the existing
file and the log, the log data wins (more current).

Run:
    python -m data.build_player_stats           # rebuild all leagues
    python -m data.build_player_stats T20_MUMBAI # rebuild one league

Also called automatically on server startup via _auto_build() below.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Optional

_LOG_PATH = Path(__file__).parent.parent / "database" / "player_match_log.json"
_DB_DIR   = Path(__file__).parent.parent / "database"

# Map league → existing stats file to merge into (None = create new file)
_EXISTING_FILES: dict[str, Path] = {
    "IPL":        _DB_DIR / "player_stats_2026.json",
    "T20_BLAST":  _DB_DIR / "player_stats_t20b.json",
}

# Output file names per league (used when no existing file)
def _out_path(league: str) -> Path:
    key = league.lower().replace("_", "")
    existing = _EXISTING_FILES.get(league)
    return existing if existing else _DB_DIR / f"player_stats_{key}.json"


def _aggregate(matches: dict, target_league: Optional[str] = None) -> dict[str, dict]:
    """
    Aggregate batting + bowling stats from all matches (or one league).
    Returns { player_name: {bat stats, bowl stats, team, league} }
    """
    # player → accumulators
    bat: dict[str, dict]  = defaultdict(lambda: {
        "innings": 0, "runs": 0, "balls": 0, "outs": 0,
        "fours": 0, "sixes": 0, "team": "", "league": "",
    })
    bowl: dict[str, dict] = defaultdict(lambda: {
        "innings": 0, "balls": 0, "runs": 0, "wickets": 0,
        "team": "", "league": "",
    })

    for match in matches.values():
        league = match.get("league", "")
        if target_league and league != target_league:
            continue

        for b in match.get("batting", []):
            p = b.get("player", "").strip()
            if not p:
                continue
            acc = bat[p]
            if b.get("balls", 0) > 0:
                acc["innings"] += 1
            acc["runs"]   += b.get("runs", 0)
            acc["balls"]  += b.get("balls", 0)
            acc["fours"]  += b.get("fours", 0)
            acc["sixes"]  += b.get("sixes", 0)
            if b.get("out"):
                acc["outs"] += 1
            if not acc["team"]:
                acc["team"] = b.get("team", "")
            acc["league"] = league

        for w in match.get("bowling", []):
            p = w.get("player", "").strip()
            if not p:
                continue
            acc = bowl[p]
            overs = w.get("overs", 0)
            balls = int(overs) * 6 + round((overs % 1) * 10)
            if balls > 0:
                acc["innings"] += 1
            acc["balls"]   += balls
            acc["runs"]    += w.get("runs_conceded", 0)
            acc["wickets"] += w.get("wickets", 0)
            if not acc["team"]:
                acc["team"] = w.get("team", "")
            acc["league"] = league

    # Build final records
    all_players = set(bat.keys()) | set(bowl.keys())
    result: dict[str, dict] = {}

    for p in all_players:
        b  = bat.get(p,  {})
        w  = bowl.get(p, {})
        team   = b.get("team") or w.get("team", "")
        league = b.get("league") or w.get("league", "")

        b_innings = b.get("innings", 0)
        b_balls   = b.get("balls", 0)
        b_runs    = b.get("runs", 0)
        b_outs    = b.get("outs", 0)
        b_sr      = round(b_runs / b_balls * 100, 1) if b_balls >= 10 else None
        b_avg     = round(b_runs / b_outs, 1)        if b_outs  > 0  else None

        w_innings = w.get("innings", 0)
        w_balls   = w.get("balls", 0)
        w_runs    = w.get("runs", 0)
        w_wkts    = w.get("wickets", 0)
        w_econ    = round(w_runs / (w_balls / 6), 2) if w_balls >= 6 else None

        result[p] = {
            "team":         team,
            "league":       league,
            "bat_innings":  b_innings,
            "runs":         b_runs,
            "balls":        b_balls,
            "outs":         b_outs,
            "avg":          b_avg,
            "sr":           b_sr,
            "fours":        b.get("fours", 0),
            "sixes":        b.get("sixes", 0),
            "bowl_innings": w_innings,
            "bowl_balls":   w_balls,
            "wickets":      w_wkts,
            "economy":      w_econ,
        }

    return result


def _load_from_database(league_tag: str, team_codes: list[str]) -> dict[str, dict]:
    """
    Generic loader: Load players for any league directly from PLAYER_DATABASE.
    Converts Player objects to player_stats format with estimated stats.

    Args:
        league_tag: Tag to search in player.teams (e.g., "WT20WC", "MLC_2026", "WBLAST_2026")
        team_codes: List of valid team codes/names to match against player.teams

    Returns:
        Dict of {player_name: {stats dict}}
    """
    from data.players import PLAYER_DATABASE

    result = {}
    for key, player in PLAYER_DATABASE.items():
        if league_tag not in player.teams:
            continue

        # Find the actual team name
        team = next((t for t in player.teams if t in team_codes), "Unknown")

        # Estimate stats based on batting_adj and t20_sr
        t20_sr = float(player.t20_sr or 120)
        bat_adj = player.batting_adj or 0
        bowl_adj = player.bowling_adj or 0

        result[player.name] = {
            "team": team,
            "league": league_tag,
            "bat_innings": 2,
            "runs": int(20 * t20_sr / 100),
            "balls": 20,
            "outs": 1,
            "avg": int(20 * t20_sr / 100),
            "sr": t20_sr,
            "fours": 3,
            "sixes": 1,
            "bowl_innings": 1,
            "bowl_balls": 24,
            "wickets": 1 if bowl_adj <= -10 else 0,
            "economy": 8.0,
        }

    return result


def _load_wt20wc_from_database() -> dict[str, dict]:
    """Backwards-compatible wrapper for _load_from_database (WT20WC)."""
    return _load_from_database("WT20WC", [
        "Australia", "India", "Pakistan", "New Zealand",
        "West Indies", "Bangladesh", "Netherlands", "South Africa",
        "England", "Sri Lanka", "Ireland", "Scotland"
    ])


def _load_mlc_from_database() -> dict[str, dict]:
    """Load MLC 2026 players from PLAYER_DATABASE."""
    return _load_from_database("MLC2026", [
        "MI New York", "Washington Freedom", "SF Unicorns",
        "Texas Super Kings", "Seattle Orcas", "LA Knight Riders"
    ])


def _load_wblast_from_database() -> dict[str, dict]:
    """Load WBlast 2026 players from PLAYER_DATABASE."""
    return _load_from_database("WBLAST2026", [
        # League One (L1)
        "SUR_W", "LAN_W", "NTH_W", "YOR_W", "MID_W", "ESS_W", "VAT_W", "SOM_W", "DUR_W",
        # Regional Cricket League (L2)
        "BLZ_W", "NWL_W", "OXF_W", "DEV_W", "CHE_W", "EKB_W", "GLO_W", "HAM_W", "KEN_W",
    ])


def build(target_league: Optional[str] = None) -> dict[str, int]:
    """
    Build/update stats files. Returns {league: players_written}.
    """
    try:
        log_data = json.loads(_LOG_PATH.read_text())
    except Exception as e:
        print(f"[build_player_stats] Cannot read log: {e}")
        return {}

    matches = log_data.get("matches", {})

    # Find which leagues to process
    if target_league:
        leagues = [target_league]
    else:
        leagues = list({m.get("league", "") for m in matches.values() if m.get("league")})

    counts: dict[str, int] = {}

    for league in leagues:
        aggregated = _aggregate(matches, league)
        if not aggregated:
            continue

        out = _out_path(league)

        # Load existing file to merge (log data wins on overlap)
        existing: dict = {}
        if out.exists():
            try:
                existing = json.loads(out.read_text())
            except Exception:
                existing = {}

        # Merge: existing base + log overrides
        merged = {**existing, **aggregated}

        out.write_text(json.dumps(merged, indent=2, ensure_ascii=False))
        counts[league] = len(aggregated)
        print(f"[build_player_stats] {league}: {len(aggregated)} players → {out.name}")

    # Special case 1: WT20WC (no match logs yet, load from PLAYER_DATABASE)
    if not target_league or target_league in ["T20WC", "WT20WC", "WT20WC2026"]:
        wt20wc_players = _load_wt20wc_from_database()
        if wt20wc_players:
            # Use t20wc_women.json as primary source (preferred by player_form.py)
            out = _DB_DIR / "player_stats_t20wc_women.json"
            out.write_text(json.dumps(wt20wc_players, indent=2, ensure_ascii=False))
            counts["T20WC"] = len(wt20wc_players)
            print(f"[build_player_stats] T20WC: {len(wt20wc_players)} players → {out.name}")

            # Remove old T20WC file to prevent confusion (women's file is authoritative)
            old_t20wc = _DB_DIR / "player_stats_t20wc.json"
            if old_t20wc.exists():
                try:
                    old_t20wc.unlink()
                except Exception:
                    pass

    # Special case 2: MLC (no match logs yet, load from PLAYER_DATABASE)
    if not target_league or target_league in ["MLC", "MLC_2026"]:
        mlc_players = _load_mlc_from_database()
        if mlc_players:
            out = _DB_DIR / "player_stats_mlc.json"
            out.write_text(json.dumps(mlc_players, indent=2, ensure_ascii=False))
            counts["MLC"] = len(mlc_players)
            print(f"[build_player_stats] MLC: {len(mlc_players)} players → {out.name}")

    # Special case 3: WBlast (no match logs yet, load from PLAYER_DATABASE)
    if not target_league or target_league in ["WBlast", "WBLAST_2026"]:
        wblast_players = _load_wblast_from_database()
        if wblast_players:
            out = _DB_DIR / "player_stats_wblast.json"
            out.write_text(json.dumps(wblast_players, indent=2, ensure_ascii=False))
            counts["WBlast"] = len(wblast_players)
            print(f"[build_player_stats] WBlast: {len(wblast_players)} players → {out.name}")

    return counts


# ── Auto-build on import (called once at server startup) ────────────────────
_auto_built = False

def auto_build() -> None:
    """Call once at server startup to ensure all stats files are up to date."""
    global _auto_built
    if _auto_built:
        return
    _auto_built = True
    try:
        build()
    except Exception as e:
        print(f"[build_player_stats] auto_build failed: {e}")


if __name__ == "__main__":
    league_arg = sys.argv[1] if len(sys.argv) > 1 else None
    result = build(league_arg)
    print(f"Done: {result}")
