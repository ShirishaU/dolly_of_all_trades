"""
Season phase-average + era-adjustment builder.

Computes, from database/historical_matches.json:

  1. CURRENT_SEASON_PHASE_AVGS values — per-league mean powerplay (ov 1-6),
     middle (ov 7-15) and death (ov 16-20) run totals for the current season.
     These drive calculate_live_projection()'s remaining-overs estimates.

  2. era_adjustment values — per-league mean(first_innings − venue.effective_avg())
     over current-season matches. This measures exactly what LEAGUE_REGISTRY's
     era_adjustment corrects for: how far current-season scoring sits above or
     below what the venue historical averages predict. Positive = teams are
     outscoring the venue books; negative = scoring has dropped.

Both are printed as ready-to-paste config.py snippets rather than written
automatically — config.py is hand-maintained and the values deserve a human
eye before landing (a league mid-season looks different from one that just
finished playoffs).

Sample-size guards:
  phase averages: ≥ MIN_PHASE_MATCHES matches, else league omitted (falls back
                  to LEAGUE_PHASE_AVERAGES)
  era adjustment: ≥ MIN_ERA_MATCHES matches, else existing value kept

Usage:
    python3 -m data.build_phase_averages            # current year
    python3 -m data.build_phase_averages --year 2025
"""
import json
import sys
from datetime import datetime
from pathlib import Path

_ROOT = Path(__file__).parent.parent
_HIST_PATH = _ROOT / "database" / "historical_matches.json"

MIN_PHASE_MATCHES = 15
MIN_ERA_MATCHES = 20

# Same completed-match filter learning/ml_winner.py trains on: both innings
# reached 50+ runs, which excludes abandoned / heavily rain-shortened games.
_MIN_INNINGS = 50


def _load_season_matches(year: str) -> list[dict]:
    raw = json.loads(_HIST_PATH.read_text())
    matches = raw.get("matches", []) if isinstance(raw, dict) else raw
    return [
        m for m in matches
        if str(m.get("date", ""))[:4] == year
        and (m.get("first_innings") or 0) >= _MIN_INNINGS
        and (m.get("second_innings") or 0) >= _MIN_INNINGS
    ]


def compute_phase_averages(season_matches: list[dict]) -> dict:
    """Per-league mean pp/middle/death totals. Only matches with phase data."""
    by_league: dict[str, list[dict]] = {}
    for m in season_matches:
        if (m.get("pp_runs") or 0) > 0 and (m.get("middle_runs") or 0) > 0:
            by_league.setdefault(m.get("league", "UNKNOWN"), []).append(m)

    result = {}
    for league, ms in sorted(by_league.items()):
        if len(ms) < MIN_PHASE_MATCHES:
            continue
        n = len(ms)
        result[league] = {
            "pp":     round(sum(m["pp_runs"] for m in ms) / n),
            "middle": round(sum(m["middle_runs"] for m in ms) / n),
            "death":  round(sum(m.get("death_runs") or 0 for m in ms) / n),
            "n":      n,
        }
    return result


def compute_era_gaps(season_matches: list[dict]) -> dict:
    """Per-league mean(first_innings − venue effective average)."""
    from data.venues import get_venue

    by_league: dict[str, list[float]] = {}
    for m in season_matches:
        v = get_venue(m.get("venue_key", ""), m.get("league", ""))
        if not v:
            continue
        gap = m["first_innings"] - float(v.effective_avg())
        by_league.setdefault(m.get("league", "UNKNOWN"), []).append(gap)

    result = {}
    for league, gaps in sorted(by_league.items()):
        if len(gaps) < MIN_ERA_MATCHES:
            continue
        result[league] = {
            "gap": round(sum(gaps) / len(gaps)),
            "n":   len(gaps),
        }
    return result


def main():
    year = str(datetime.now().year)
    if "--year" in sys.argv:
        year = sys.argv[sys.argv.index("--year") + 1]

    season = _load_season_matches(year)
    print(f"\n{'=' * 70}")
    print(f"  SEASON BUILD — {year}: {len(season)} completed matches with both innings")
    print(f"{'=' * 70}")

    phases = compute_phase_averages(season)
    print(f"\n  PHASE AVERAGES (leagues with ≥{MIN_PHASE_MATCHES} matches)")
    print(f"  {'league':<14} {'n':>4}  {'pp':>4} {'middle':>7} {'death':>6}  {'sum':>5}")
    for lg, p in phases.items():
        print(f"  {lg:<14} {p['n']:>4}  {p['pp']:>4} {p['middle']:>7} {p['death']:>6}  {p['pp']+p['middle']+p['death']:>5}")

    print(f"\n  CURRENT_SEASON_PHASE_AVGS snippet:")
    print(f"  {{")
    for lg, p in phases.items():
        print(f'      "{lg}": {{"pp": {p["pp"]}, "middle": {p["middle"]}, "death": {p["death"]}}},  # n={p["n"]}, {year} season')
    print(f"  }}")

    gaps = compute_era_gaps(season)
    print(f"\n  ERA GAPS — mean(first_innings − venue effective_avg), ≥{MIN_ERA_MATCHES} matches")
    from config import ERA_ADJUSTMENT
    print(f"  {'league':<14} {'n':>4}  {'measured':>9}  {'current era_adj':>15}")
    for lg, g in gaps.items():
        cur = ERA_ADJUSTMENT.get(lg, 0)
        flag = "  ← differs" if abs(g["gap"] - cur) >= 3 else ""
        print(f"  {lg:<14} {g['n']:>4}  {g['gap']:>+9d}  {cur:>+15d}{flag}")

    print(f"\n{'=' * 70}\n")
    return {"phases": phases, "era_gaps": gaps}


if __name__ == "__main__":
    main()
