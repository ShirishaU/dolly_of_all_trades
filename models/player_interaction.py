"""
Player Interaction Engine v1 — batter vs bowling-type matchup analysis.

Data sources:
  - Cricsheet ball-by-ball (IPL/PSL/T20_BLAST/WTB): batter, bowler, delivery outcome
  - Cricbuzz profile pages (via cricbuzz_player_search.py): batting/bowling style

Two data files:
  database/player_styles.json  — canonical-name → bat_style / bowl_style
  database/player_matchups.json — canonical-name → vs_pace / vs_spin / overall stats

Offline build: python -m models.player_interaction build
Live query:   get_matchup_adjustment(batting_xi, bowling_xi) → (adj_runs, notes)

The canonical player key bridges Cricsheet ("DA Warner") and live ("David Warner")
formats by normalising to lastname_firstinitial ("warner_d") — see _canonical_player_name().
"""

import json
import os
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

_DB_DIR = Path(__file__).parent.parent / "database"
_CRICSHEET_DIR = Path(__file__).parent.parent / "data" / "cricsheet"
_STYLES_FILE = _DB_DIR / "player_styles.json"
_MATCHUPS_FILE = _DB_DIR / "player_matchups.json"

_CRICSHEET_LEAGUES = {
    "IPL":       "ipl_json",
    "PSL":       "psl_json",
    "T20_BLAST": "ntb_json",
    "WTB":       "wtb_json",
}

# In-process caches — separate TTL timestamps so one stale file doesn't
# invalidate the other.
_styles_cache: Optional[Dict] = None
_styles_loaded_at: float = 0.0
_matchups_cache: Optional[Dict] = None
_matchups_loaded_at: float = 0.0
_CACHE_TTL = 3600  # 1 hour — these files only change when build_matchup_stats() reruns


# ─────────────────────────────────────────────────────────────────────────────
# Canonical name key
# ─────────────────────────────────────────────────────────────────────────────

def _canonical_player_name(name: str) -> str:
    """Map any name format to a stable lookup key.

    Cricsheet uses initials-surname ("DA Warner"); live systems use full
    names ("David Warner"). Both map to "warner_d".  Compound surnames
    ("AB de Villiers") work correctly because parts[-1] is always the
    surname component and parts[0][0] is always the first initial.
    """
    parts = name.strip().split()
    if not parts:
        return name.lower().replace(" ", "_")
    last = parts[-1].lower()
    first_initial = parts[0][0].lower() if parts[0] else ""
    return f"{last}_{first_initial}"


# ─────────────────────────────────────────────────────────────────────────────
# Player styles  (bat_style / bowl_style)
# ─────────────────────────────────────────────────────────────────────────────

def load_styles() -> Dict:
    """Load player_styles.json with in-process caching."""
    global _styles_cache, _styles_loaded_at
    now = time.time()
    if _styles_cache is not None and (now - _styles_loaded_at) < _CACHE_TTL:
        return _styles_cache
    if _STYLES_FILE.exists():
        try:
            _styles_cache = json.loads(_STYLES_FILE.read_text())
        except Exception:
            _styles_cache = {}
    else:
        _styles_cache = {}
    _styles_loaded_at = now
    return _styles_cache


def save_style(
    canonical_key: str,
    display_name: str,
    bat_style: Optional[str],
    bowl_style: Optional[str],
) -> None:
    """Persist one player's style to player_styles.json (atomic write)."""
    styles: Dict = {}
    if _STYLES_FILE.exists():
        try:
            styles = json.loads(_STYLES_FILE.read_text())
        except Exception:
            pass
    styles[canonical_key] = {
        "name": display_name,
        "bat_style": bat_style,
        "bowl_style": bowl_style,
    }
    tmp = _STYLES_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(styles, indent=2))
    tmp.replace(_STYLES_FILE)
    global _styles_cache
    _styles_cache = None  # invalidate so next load reads fresh


# ─────────────────────────────────────────────────────────────────────────────
# Player matchups  (built offline from Cricsheet)
# ─────────────────────────────────────────────────────────────────────────────

def _load_matchups() -> Dict:
    """Load player_matchups.json with in-process caching."""
    global _matchups_cache, _matchups_loaded_at
    now = time.time()
    if _matchups_cache is not None and (now - _matchups_loaded_at) < _CACHE_TTL:
        return _matchups_cache
    if _MATCHUPS_FILE.exists():
        try:
            _matchups_cache = json.loads(_MATCHUPS_FILE.read_text())
        except Exception:
            _matchups_cache = {}
    else:
        _matchups_cache = {}
    _matchups_loaded_at = now
    return _matchups_cache


def build_matchup_stats() -> Dict:
    """Mine all Cricsheet ball-by-ball files into player_matchups.json.

    Reads:  data/cricsheet/{ipl,psl,ntb,wtb}_json/*.json
    Writes: database/player_matchups.json

    Each delivery contributes to batter's "overall" aggregate; if the
    bowler's style is already in player_styles.json it also goes into
    "vs_pace" or "vs_spin".  Run this offline after seeding player styles
    via auto-discovery (or just re-run it — results refine over time).

    Invoke: python -m models.player_interaction build
    """
    from datetime import datetime, timezone

    styles = load_styles()

    # {canonical_batter: {"vs_pace": {balls,runs,outs}, "vs_spin": {}, "overall": {}}}
    by_type: Dict[str, Dict] = {}

    def _add(bucket: Dict, runs: int, is_out: int) -> None:
        bucket["balls"] = bucket.get("balls", 0) + 1
        bucket["runs"]  = bucket.get("runs", 0) + runs
        bucket["outs"]  = bucket.get("outs", 0) + is_out

    def _ensure(key: str) -> None:
        if key not in by_type:
            by_type[key] = {
                "vs_pace": {"balls": 0, "runs": 0, "outs": 0},
                "vs_spin": {"balls": 0, "runs": 0, "outs": 0},
                "overall": {"balls": 0, "runs": 0, "outs": 0},
            }

    total_files = 0
    total_deliveries = 0
    typed_deliveries = 0

    for league, subdir in _CRICSHEET_LEAGUES.items():
        league_dir = _CRICSHEET_DIR / subdir
        if not league_dir.exists():
            print(f"  [skip] {league}: {league_dir} not found")
            continue

        files = sorted(f for f in os.listdir(league_dir) if f.endswith(".json"))
        total_files += len(files)
        league_deliveries = 0

        for fname in files:
            try:
                data = json.loads((league_dir / fname).read_text())
            except Exception:
                continue

            for innings in data.get("innings", []):
                for over in innings.get("overs", []):
                    for delivery in over.get("deliveries", []):
                        batter = delivery.get("batter", "")
                        bowler = delivery.get("bowler", "")
                        if not batter or not bowler:
                            continue

                        runs   = delivery.get("runs", {}).get("batter", 0)
                        is_out = 1 if delivery.get("wickets") else 0

                        bk = _canonical_player_name(batter)
                        bok = _canonical_player_name(bowler)
                        _ensure(bk)
                        _add(by_type[bk]["overall"], runs, is_out)
                        total_deliveries += 1
                        league_deliveries += 1

                        bowl_style = styles.get(bok, {}).get("bowl_style")
                        if bowl_style:
                            typed_deliveries += 1
                            if "pace" in bowl_style:
                                _add(by_type[bk]["vs_pace"], runs, is_out)
                            elif "spin" in bowl_style:
                                _add(by_type[bk]["vs_spin"], runs, is_out)

        print(f"  {league}: {len(files):,} files, {league_deliveries:,} deliveries")

    result = {
        "by_type": by_type,
        "meta": {
            "built_at": datetime.now(timezone.utc).isoformat(),
            "leagues": list(_CRICSHEET_LEAGUES.keys()),
            "total_files": total_files,
            "total_deliveries": total_deliveries,
            "total_players": len(by_type),
            "typed_deliveries": typed_deliveries,
            "type_coverage_pct": round(
                typed_deliveries / max(1, total_deliveries) * 100, 1
            ),
        },
    }

    tmp = _MATCHUPS_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(result, indent=2))
    tmp.replace(_MATCHUPS_FILE)

    global _matchups_cache
    _matchups_cache = None

    print(
        f"\nBuilt player_matchups.json: {len(by_type):,} players, "
        f"{total_deliveries:,} deliveries across {total_files:,} files. "
        f"Type-bucketed: {typed_deliveries:,} ({result['meta']['type_coverage_pct']}%)"
    )
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Live hot-path query
# ─────────────────────────────────────────────────────────────────────────────

def _smoothed_sr(balls: int, runs: int, overall_sr: float, conf_balls: int = 200) -> float:
    """Smooth a type-specific SR toward overall_sr proportional to sample size.

    At 0 balls: returns overall_sr (pure prior).
    At conf_balls balls: returns raw SR (full weight to observed data).
    Between: linear blend — prevents a batter who faced 3 spinners from
    reading as a confirmed spin-weakness.
    """
    if balls < 5:
        return overall_sr
    raw = runs / balls * 100
    conf = min(1.0, balls / conf_balls)
    return conf * raw + (1 - conf) * overall_sr


def get_matchup_adjustment(
    batting_xi: List[str],
    bowling_xi: List[str],
) -> Tuple[int, List[str]]:
    """Return (runs_adjustment, notes_list) based on batter vs bowling-type history.

    Adjustment is capped at ±10 runs. Returns (0, []) whenever data is
    insufficient — which is the default on first run (empty matchups file)
    or for leagues without Cricsheet history. Never raises.

    No-op conditions:
      - player_matchups.json absent or empty
      - fewer than 2 bowlers in bowling_xi have a known bowl_style
      - no batting-XI player has typed matchup data with ≥30 balls vs either type
    """
    try:
        matchups = _load_matchups()
        if not matchups:
            return 0, []

        by_type = matchups.get("by_type", {})
        if not by_type:
            return 0, []

        styles = load_styles()

        # --- Bowling attack type profile ---
        pace_count = 0
        spin_count = 0
        for bowler in bowling_xi:
            bstyle = styles.get(_canonical_player_name(bowler), {}).get("bowl_style", "")
            if bstyle and "pace" in bstyle:
                pace_count += 1
            elif bstyle and "spin" in bstyle:
                spin_count += 1

        known = pace_count + spin_count
        if known < 2:
            return 0, []

        pace_frac = pace_count / known
        spin_frac = spin_count / known

        # --- Batter matchup delta ---
        _MIN_TYPED_BALLS = 30
        _CONF_BALLS = 200    # 200 balls ≈ max sample confidence
        _BALLS_PER_BATTER = 18  # expected balls faced per top-6 batter in T20

        total_adj = 0.0
        n_contributing = 0

        for batter in batting_xi[:6]:
            bk = _canonical_player_name(batter)
            bdata = by_type.get(bk)
            if not bdata:
                continue

            overall = bdata.get("overall", {})
            if overall.get("balls", 0) < 20:
                continue

            overall_sr = overall["runs"] / overall["balls"] * 100

            vp = bdata.get("vs_pace", {})
            vs = bdata.get("vs_spin", {})

            pace_balls = vp.get("balls", 0)
            spin_balls = vs.get("balls", 0)
            if pace_balls < _MIN_TYPED_BALLS and spin_balls < _MIN_TYPED_BALLS:
                continue

            sr_vp = (
                _smoothed_sr(pace_balls, vp.get("runs", 0), overall_sr, _CONF_BALLS)
                if pace_balls >= _MIN_TYPED_BALLS else overall_sr
            )
            sr_vs = (
                _smoothed_sr(spin_balls, vs.get("runs", 0), overall_sr, _CONF_BALLS)
                if spin_balls >= _MIN_TYPED_BALLS else overall_sr
            )

            sr_vs_attack = pace_frac * sr_vp + spin_frac * sr_vs
            sr_delta = sr_vs_attack - overall_sr

            if abs(sr_delta) < 1.0:
                continue

            total_adj += sr_delta / 100 * _BALLS_PER_BATTER
            n_contributing += 1

        if n_contributing == 0 or abs(total_adj) < 0.5:
            return 0, []

        capped = max(-10.0, min(10.0, total_adj))
        final_adj = round(capped)
        if final_adj == 0:
            return 0, []

        notes = [
            f"Matchup ({int(pace_frac*100)}% pace / {int(spin_frac*100)}% spin attack): "
            f"{final_adj:+d} runs ({n_contributing} batters with history)"
        ]
        return final_adj, notes

    except Exception:
        return 0, []


# ─────────────────────────────────────────────────────────────────────────────
# CLI entry point
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "build":
        print("Building player matchup stats from Cricsheet data...")
        result = build_matchup_stats()
        meta = result.get("meta", {})
        print(f"\nSummary:")
        print(f"  Players indexed: {meta.get('total_players', 0):,}")
        print(f"  Deliveries:      {meta.get('total_deliveries', 0):,}")
        print(f"  Type coverage:   {meta.get('type_coverage_pct', 0)}%")
        print(f"  Built at:        {meta.get('built_at', 'unknown')}")
    else:
        print("Usage: python -m models.player_interaction build")
