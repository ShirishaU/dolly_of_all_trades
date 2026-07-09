"""
Build state→outcome lookup table from Cricsheet ball-by-ball data.

For every completed over in every innings, records:
  (league, over_completed, wickets_band, rpo_band) → final score distribution

Output: database/state_outcomes.json

Re-run whenever new Cricsheet ZIPs are added.
"""
import json
import zipfile
import datetime
import statistics
from collections import defaultdict
from pathlib import Path

CACHE_DIR = Path(__file__).parent.parent / "database" / "cricsheet_cache"
OUTPUT    = Path(__file__).parent.parent / "database" / "state_outcomes.json"

# Zip → league label (matches build_dynamic_ratings.py conventions)
ZIP_TO_LEAGUE = {
    "ipl_json.zip":      "IPL",
    "psl_json.zip":      "PSL",
    "bbl_json.zip":      "BBL",
    "hnd_male_json.zip": "THE_HUNDRED",
    "ilt_json.zip":      "ILT20",
    "mlc_json.zip":      "MLC",
    "ntb_male_json.zip": "T20_BLAST",
    "cpl_json.zip":      "CPL",
    "sat_male_json.zip": "SA20",
    "wtb_json.zip":      "WBLAST",
    # t20s_json: international T20s — added to ALL pool only (not a projection league)
    "t20s_json.zip":     None,
}

MIN_N = 5  # minimum samples to store a cell


def _rpo_band(score: int, over: int) -> int:
    """Integer RPO, clamped to [4, 15]."""
    rpo = score // over if over > 0 else 0
    return max(4, min(15, rpo))


def _cell_key(over: int, wickets: int, score: int) -> str:
    wkt_band = min(7, wickets)
    return f"{over}_{wkt_band}_{_rpo_band(score, over)}"


def _make_cell(finals: list) -> dict | None:
    if len(finals) < MIN_N:
        return None
    mean = round(statistics.mean(finals))
    std  = round(statistics.stdev(finals)) if len(finals) > 1 else 0
    s    = sorted(finals)
    p25  = s[len(s) // 4]
    p75  = s[(len(s) * 3) // 4]
    return {"mean": mean, "p25": p25, "p75": p75, "std": std, "n": len(finals)}


def _parse_innings(innings: dict) -> list | None:
    """
    Returns list of (over_completed, wickets, score) snapshots at each over
    boundary, plus the final score. Returns None for short/abandoned innings.
    """
    overs_data = innings.get("overs", [])
    if not overs_data:
        return None

    score    = 0
    wickets  = 0
    snapshots = []

    for over_data in overs_data:
        over_idx = over_data.get("over", 0)  # 0-indexed in Cricsheet
        for delivery in over_data.get("deliveries", []):
            score   += delivery.get("runs", {}).get("total", 0)
            wickets += len(delivery.get("wickets", []))
        over_n = over_idx + 1  # 1-indexed: over just completed
        if 1 <= over_n <= 19:
            snapshots.append((over_n, wickets, score))

    final_score = score
    # Skip D/L-shortened or abandoned innings (too short to be meaningful)
    if final_score < 40 or len(snapshots) < 6:
        return None

    return snapshots, final_score


def build():
    # league → cell_key → [final_scores]
    league_cells: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    all_cells:    dict[str, list]            = defaultdict(list)
    innings_count = 0
    match_count   = 0

    for zip_name, league in ZIP_TO_LEAGUE.items():
        zip_path = CACHE_DIR / zip_name
        if not zip_path.exists():
            print(f"  [skip] {zip_name} not found")
            continue

        with zipfile.ZipFile(zip_path) as zf:
            json_files = [n for n in zf.namelist() if n.endswith(".json")]
            print(f"  {zip_name} ({league or 'ALL-only'}): {len(json_files)} matches")

            for jf in json_files:
                try:
                    data = json.loads(zf.read(jf))
                except Exception:
                    continue

                # Only 20-over T20 matches (skip T10, ODIs, etc.)
                if data.get("info", {}).get("overs") != 20:
                    continue

                match_count += 1
                for innings in data.get("innings", []):
                    result = _parse_innings(innings)
                    if result is None:
                        continue
                    snapshots, final_score = result

                    for over_n, wkts, s in snapshots:
                        key = _cell_key(over_n, wkts, s)
                        if league:  # None = t20s (all-pool only)
                            league_cells[league][key].append(final_score)
                        all_cells[key].append(final_score)

                    innings_count += 1

    print(f"\n  Processed {match_count} matches, {innings_count} innings")

    out = {
        "generated":      datetime.date.today().isoformat(),
        "total_matches":  match_count,
        "total_innings":  innings_count,
        "leagues":        {},
    }

    total_cells = 0
    for league, cells in sorted(league_cells.items()):
        built = {k: c for k, finals in cells.items()
                 if (c := _make_cell(finals)) is not None}
        if built:
            out["leagues"][league] = built
            total_cells += len(built)
            print(f"  {league}: {len(cells)} raw cells → {len(built)} with n≥{MIN_N}")

    built_all = {k: c for k, finals in all_cells.items()
                 if (c := _make_cell(finals)) is not None}
    out["leagues"]["ALL"] = built_all
    total_cells += len(built_all)
    print(f"  ALL: {len(all_cells)} raw cells → {len(built_all)} with n≥{MIN_N}")
    print(f"\n  Total cells stored: {total_cells}")

    OUTPUT.write_text(json.dumps(out, separators=(",", ":")))
    size_kb = OUTPUT.stat().st_size // 1024
    print(f"  Wrote {OUTPUT} ({size_kb} KB)")


if __name__ == "__main__":
    build()
