"""
State→outcome lookup for live in-match projections.

Maps (league, over_completed, wickets, current_score) to the historical
distribution of final innings totals: mean, p25, p75, std, n.

Used by calculate_live_projection() to blend physics-based extrapolation
with empirically observed outcomes for similar match states.

Lookup cascade:
  1. Exact (league, over, wickets_band, rpo_band) — needs n ≥ MIN_N
  2. Adjacent wickets ±1 within same league
  3. Cross-league ALL pool — needs n ≥ MIN_N_ALL
"""
import json
import time
from pathlib import Path
from typing import Optional

_DB_PATH    = Path(__file__).parent.parent / "database" / "state_outcomes.json"
_MIN_N      = 10   # minimum samples for a league-specific cell
_MIN_N_ALL  = 15   # higher bar for cross-league fallback (wider spread)
_RELOAD_TTL = 3600 # reload at most once per hour

_data:      Optional[dict] = None
_loaded_at: float          = 0.0


def _load() -> dict:
    global _data, _loaded_at
    now = time.time()
    if _data is None or (now - _loaded_at) > _RELOAD_TTL:
        if _DB_PATH.exists():
            try:
                _data = json.loads(_DB_PATH.read_text())
            except Exception:
                _data = {"leagues": {}}
        else:
            _data = {"leagues": {}}
        _loaded_at = now
    return _data


def _cell_key(over: int, wickets: int, score: int) -> str:
    wkt_band = min(7, wickets)
    rpo      = score // over if over > 0 else 0
    rpo_band = max(4, min(15, rpo))
    return f"{over}_{wkt_band}_{rpo_band}"


def get_state_outcome(league: str, over: float, wickets: int,
                      current_score: int) -> Optional[dict]:
    """
    Returns {"mean", "p25", "p75", "std", "n"} or None.

    over    — current over as float (e.g. 10.0 = end of 10th over)
    wickets — wickets fallen so far
    current_score — runs scored so far
    """
    data   = _load()
    over_n = min(19, max(1, int(over)))  # completed overs, 1-19
    key    = _cell_key(over_n, wickets, current_score)

    # 1. Exact league match
    league_cells = data["leagues"].get(league, {})
    cell = league_cells.get(key)
    if cell and cell["n"] >= _MIN_N:
        return cell

    # 2. Adjacent wicket bands (±1) in same league — handles thin cells at
    #    unusual wicket counts (e.g. 3w after 4 overs is rare but exists)
    wkt_band = min(7, wickets)
    rpo_part = key.split("_")[2]  # extract rpo_band from key string
    for adj in (wkt_band - 1, wkt_band + 1):
        if 0 <= adj <= 7:
            adj_key = f"{over_n}_{adj}_{rpo_part}"
            cell = league_cells.get(adj_key)
            if cell and cell["n"] >= _MIN_N:
                return cell

    # 3. Cross-league ALL pool
    all_cells = data["leagues"].get("ALL", {})
    cell = all_cells.get(key)
    if cell and cell["n"] >= _MIN_N_ALL:
        return cell

    return None
