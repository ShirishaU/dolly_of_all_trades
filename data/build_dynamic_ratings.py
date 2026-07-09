"""
Build dynamic player ratings from all cricsheet ZIP files.

Reads every match JSON across 11 league ZIPs, accumulates per-player
batting and bowling stats, computes league baselines, then derives
tier + adjustment values.  Output: database/dynamic_player_ratings.json

Run:  python3 data/build_dynamic_ratings.py
Re-run whenever new cricsheet ZIPs are added to database/cricsheet_cache/.
"""

from __future__ import annotations

import json
import zipfile
from collections import defaultdict
from datetime import date
from pathlib import Path

# ── paths ──────────────────────────────────────────────────────────────────
CACHE_DIR   = Path(__file__).parent.parent / "database" / "cricsheet_cache"
OUTPUT_PATH = Path(__file__).parent.parent / "database" / "dynamic_player_ratings.json"

# ── zip → league label ──────────────────────────────────────────────────────
# Each zip maps to one or more league labels.  t20s_json is split by gender.
ZIP_LEAGUE = {
    "ipl_json.zip":       "IPL",
    "ntb_male_json.zip":  "T20_BLAST",
    "wtb_json.zip":       "WBLAST",
    "bbl_json.zip":       "BBL",
    "psl_json.zip":       "PSL",
    "mlc_json.zip":       "MLC",
    "sat_male_json.zip":  "SA20",
    "ilt_json.zip":       "ILT20",
    "hnd_male_json.zip":  "THE_HUNDRED",
    "cpl_json.zip":       "CPL",
    # t20s_json handled separately (gender split)
}

# Leagues where we want recent-years bias (gives 2x weight to 2024+)
RECENT_WEIGHT_YEAR = 2024

# Minimum innings before a stat is trusted
MIN_BAT_INNINGS_MEN   = 10
MIN_BAT_INNINGS_WOMEN = 6
MIN_BOWL_INNINGS_MEN  = 8
MIN_BOWL_INNINGS_WOMEN = 5

# Per-league average SR / economy baselines (fallback if we can't compute)
# These are overridden by computed baselines when enough data exists.
_FALLBACK_BASELINES = {
    "IPL":         {"sr": 148, "eco": 9.0},
    "T20_BLAST":   {"sr": 138, "eco": 8.2},
    "WBLAST":      {"sr": 120, "eco": 7.5},
    "BBL":         {"sr": 142, "eco": 8.5},
    "PSL":         {"sr": 144, "eco": 8.8},
    "MLC":         {"sr": 150, "eco": 9.2},
    "SA20":        {"sr": 152, "eco": 9.0},
    "ILT20":       {"sr": 147, "eco": 9.0},
    "THE_HUNDRED": {"sr": 140, "eco": 8.5},
    "CPL":         {"sr": 142, "eco": 8.6},
    "WT20WC":      {"sr": 118, "eco": 7.2},
    "T20I_W":      {"sr": 115, "eco": 7.4},
    "T20I_M":      {"sr": 140, "eco": 8.6},
}

# ── data structures ─────────────────────────────────────────────────────────
# player_name (raw cricsheet) → league → list of (runs, balls, is_out, weight)
BatLog  = defaultdict(lambda: defaultdict(list))
# player_name → league → list of (overs, runs_conceded, wickets, weight)
BowlLog = defaultdict(lambda: defaultdict(list))


def _weight(year_str: str) -> float:
    try:
        yr = int(str(year_str)[:4])
        return 2.0 if yr >= RECENT_WEIGHT_YEAR else 1.0
    except Exception:
        return 1.0


def _parse_match(data: dict, league: str, w: float) -> None:
    """Extract batting + bowling lines from one cricsheet match dict."""
    innings_list = data.get("innings", [])
    for innings in innings_list:
        team = innings.get("team", "")
        batters: dict[str, dict] = defaultdict(lambda: {"runs": 0, "balls": 0, "out": False})
        bowlers: dict[str, dict] = defaultdict(lambda: {"legal_balls": 0, "runs": 0, "wkts": 0})

        for over_data in innings.get("overs", []):
            for ball in over_data.get("deliveries", []):
                batter  = ball.get("batter", "")
                bowler  = ball.get("bowler", "")
                runs_b  = ball.get("runs", {}).get("batter", 0)
                runs_ex = ball.get("runs", {}).get("extras", 0)
                wides   = ball.get("extras", {}).get("wides", 0)
                noballs = ball.get("extras", {}).get("noballs", 0)
                is_legal = (wides == 0 and noballs == 0)

                if batter:
                    batters[batter]["runs"]  += runs_b
                    if is_legal:
                        batters[batter]["balls"] += 1

                if bowler:
                    bowlers[bowler]["runs"] += runs_b + runs_ex
                    if is_legal:
                        bowlers[bowler]["legal_balls"] += 1

                for wicket in ball.get("wickets", []):
                    out_batter = wicket.get("player_out", "")
                    kind = wicket.get("kind", "")
                    if out_batter and kind not in ("run out", "retired hurt", "retired out", "obstructing the field"):
                        batters[out_batter]["out"] = True
                    if bowler and kind not in ("run out", "retired hurt", "retired out", "obstructing the field"):
                        bowlers[bowler]["wkts"] += 1

        for name, stat in batters.items():
            if stat["balls"] >= 4:  # ignore single-ball cameos
                BatLog[name][league].append((stat["runs"], stat["balls"], stat["out"], w))

        for name, stat in bowlers.items():
            overs = stat["legal_balls"] / 6.0
            if overs >= 1.0:
                BowlLog[name][league].append((overs, stat["runs"], stat["wkts"], w))


def _load_zip(zip_path: Path, league: str, gender_filter: str | None = None) -> int:
    count = 0
    with zipfile.ZipFile(zip_path) as z:
        files = [f for f in z.namelist() if f.endswith(".json")]
        for fname in files:
            try:
                data   = json.loads(z.read(fname))
                info   = data.get("info", {})
                gender = info.get("gender", "male")
                dates  = info.get("dates", [])
                yr     = str(dates[0])[:4] if dates else "2020"
                w      = _weight(yr)

                if gender_filter and gender != gender_filter:
                    continue

                # For t20s_json: split WC events vs bilateral
                if gender_filter == "female":
                    event_name = str(info.get("event", {}) or "").lower()
                    if "world cup" in event_name or "wt20" in event_name:
                        effective_league = "WT20WC"
                    else:
                        effective_league = "T20I_W"
                elif gender_filter == "male":
                    effective_league = "T20I_M"
                else:
                    effective_league = league

                _parse_match(data, effective_league, w)
                count += 1
            except Exception:
                pass
    return count


def _load_match_log() -> int:
    """
    Ingest player_match_log.json into BatLog/BowlLog.
    This file is updated by scorecard_logger.py after each match and contains
    more recent data than the cricsheet ZIPs.  Weight: 4x (very recent).
    """
    log_path = Path(__file__).parent.parent / "database" / "player_match_log.json"
    if not log_path.exists():
        return 0

    # League normalisation: match_log uses different labels than our ZIP mapping
    _LEAGUE_MAP = {
        "IPL":        "IPL",
        "T20WC":      "T20I_M",   # men's T20WC internationals
        "T20_BLAST":  "T20_BLAST",
        "MLC":        "MLC",
        "PSL":        "PSL",
        "BBL":        "BBL",
        "SA20":       "SA20",
        "ILT20":      "ILT20",
        "THE_HUNDRED": "THE_HUNDRED",
        "CPL":        "CPL",
        "T20_MUMBAI": "IPL",      # close enough baseline
        "KPL":        "IPL",      # Karnataka Premier League — domestic Indian T20
        "MPPL":       "IPL",      # MP Premier League — domestic Indian T20
        "WT20WC":     "WT20WC",
        "WBLAST":     "WBLAST",
        "WBlast":     "WBLAST",
    }

    try:
        data    = json.loads(log_path.read_text())
        matches = data.get("matches", {})
    except Exception:
        return 0

    count = 0
    for mid, m in matches.items():
        league_raw = m.get("league", "")
        league     = _LEAGUE_MAP.get(league_raw, league_raw)
        date_str   = m.get("date", "2020-01-01")
        yr         = int(str(date_str)[:4]) if date_str else 2020
        # 4x for 2026, 3x for 2025, 2x for 2024, 1x older
        if yr >= 2026:   w = 4.0
        elif yr >= 2025: w = 3.0
        elif yr >= 2024: w = 2.0
        else:            w = 1.0

        for bat in m.get("batting", []):
            name  = bat.get("player", "")
            runs  = bat.get("runs", 0)
            balls = bat.get("balls", 0)
            out   = bat.get("out", False)
            if name and balls >= 4:
                BatLog[name][league].append((runs, balls, out, w))

        for bowl in m.get("bowling", []):
            name  = bowl.get("player", "")
            overs = bowl.get("overs", 0.0)
            runs  = bowl.get("runs_conceded", 0)
            wkts  = bowl.get("wickets", 0)
            if name and overs >= 1.0:
                BowlLog[name][league].append((overs, runs, wkts, w))

        count += 1

    return count


def _compute_baselines(league: str) -> dict:
    """Compute weighted SR and economy baselines from accumulated logs."""
    total_runs = total_balls = 0.0
    for innings_list in BatLog.values():
        for runs, balls, _, w in innings_list.get(league, []):
            total_runs  += runs * w
            total_balls += balls * w
    sr_baseline = (total_runs / total_balls * 100) if total_balls > 0 else _FALLBACK_BASELINES.get(league, {}).get("sr", 140)

    total_eco_runs = total_eco_balls = 0.0
    for innings_list in BowlLog.values():
        for overs, runs, _, w in innings_list.get(league, []):
            total_eco_runs  += runs * w
            total_eco_balls += overs * w
    eco_baseline = (total_eco_runs / total_eco_balls) if total_eco_balls > 0 else _FALLBACK_BASELINES.get(league, {}).get("eco", 8.5)

    return {"sr": sr_baseline, "eco": eco_baseline}


def _derive_rating(name: str, is_women: bool) -> dict | None:
    """Return a rating dict for one player or None if insufficient data."""
    min_bat  = MIN_BAT_INNINGS_WOMEN  if is_women else MIN_BAT_INNINGS_MEN
    min_bowl = MIN_BOWL_INNINGS_WOMEN if is_women else MIN_BOWL_INNINGS_MEN

    # Aggregate stats per league (weighted)
    all_bat:  dict[str, dict] = {}
    all_bowl: dict[str, dict] = {}

    for league, entries in BatLog[name].items():
        w_runs = w_balls = w_outs = w_inn = 0.0
        for runs, balls, out, w in entries:
            w_runs  += runs  * w
            w_balls += balls * w
            w_outs  += (1 if out else 0) * w
            w_inn   += w
        if w_balls > 0:
            all_bat[league] = {
                "sr":      w_runs / w_balls * 100,
                "avg":     w_runs / w_outs if w_outs > 0 else w_runs,
                "innings": len(entries),
                "w_inn":   w_inn,
            }

    for league, entries in BowlLog[name].items():
        w_runs = w_overs = w_wkts = 0.0
        for overs, runs, wkts, w in entries:
            w_runs  += runs  * w
            w_overs += overs * w
            w_wkts  += wkts * w
        if w_overs > 0:
            all_bowl[league] = {
                "eco":    w_runs / w_overs,
                "wpo":    w_wkts / w_overs,
                "innings": len(entries),
            }

    if not all_bat and not all_bowl:
        return None

    # Minimum total innings check
    total_bat_inn = sum(v["innings"] for v in all_bat.values())
    total_bowl_inn = sum(v["innings"] for v in all_bowl.values())
    bat_ok  = total_bat_inn  >= min_bat
    bowl_ok = total_bowl_inn >= min_bowl

    if not bat_ok and not bowl_ok:
        return None

    # Pick primary batting league (most weighted innings) for representative SR/avg
    bat_leagues = sorted(all_bat.items(), key=lambda x: -x[1]["w_inn"])
    primary_bat = bat_leagues[0] if bat_leagues else None

    bowl_leagues = sorted(all_bowl.items(), key=lambda x: -x[1]["innings"])
    primary_bowl = bowl_leagues[0] if bowl_leagues else None

    # ── Batting: weighted cross-league normalised delta ─────────────────────
    # Compare SR vs league-specific baseline in each league, weight by innings.
    # This prevents single-league outliers (e.g. bad T20I season) dragging down
    # an otherwise elite franchise batter.
    bat_adj  = 0
    bat_prob = 0.0
    tier     = "T2"
    absence_bat_adj  = 0
    absence_prob_adj = 0.0
    bat_sr   = None
    bat_avg  = None
    bat_inn  = 0

    if bat_ok:
        # Weighted normalised delta across all leagues with ≥4 innings
        total_w = 0.0
        weighted_delta = 0.0
        total_w_runs = total_w_balls = total_w_outs = 0.0
        for lg, bs in all_bat.items():
            if bs["innings"] < 4:
                continue
            # Use franchise reference baseline for T20I leagues so international
            # players are judged against franchise standards, not the lower T20I
            # average (~103 men, ~88 women) which inflates their tier.
            if lg == "T20I_M":
                baseline_sr = _FRANCHISE_BASELINE_M
            elif lg in ("T20I_W", "WT20WC"):
                baseline_sr = _FRANCHISE_BASELINE_W
            else:
                baseline_sr = _BASELINES.get(lg, {}).get("sr", 138)
            delta_lg = bs["sr"] - baseline_sr
            w = bs["w_inn"]
            weighted_delta  += delta_lg * w
            total_w         += w
            total_w_runs    += bs["sr"] / 100 * w   # proxy — not exact but ok for avg
            total_w_outs    += (bs["avg"] or 1) and w / max(bs["avg"], 1)

        delta   = weighted_delta / total_w if total_w > 0 else 0.0
        bat_sr  = primary_bat[1]["sr"]  if primary_bat else None
        bat_avg = primary_bat[1]["avg"] if primary_bat else None
        bat_inn = total_bat_inn

        # Thresholds calibrated to franchise cricket (IPL/T20B baseline ~138)
        if delta >= 18 and (bat_avg or 0) >= 16:
            tier     = "T1_EXPLOSIVE"
            bat_adj  = min(int(delta * 0.40), 22)
            bat_prob = 0.12
        elif delta >= 8 and (bat_avg or 0) >= 12:
            tier     = "T1_POWER"
            bat_adj  = min(int(delta * 0.32), 16)
            bat_prob = 0.08
        elif delta >= -3 and (bat_avg or 0) >= 8:
            tier     = "T2"
            bat_adj  = max(0, min(int(delta * 0.22), 8))
            bat_prob = 0.03
        elif delta >= -15 and (bat_avg or 0) >= 5:
            tier     = "T3"
            bat_adj  = max(-10, int(delta * 0.22))  # negative: below-average batter
            bat_prob = 0.0
        else:
            tier     = "BOWLER"
            bat_adj  = 0
            bat_prob = 0.0

        # T3 absence is neutral — losing a below-average batter doesn't hurt the team
        if tier == "T3":
            absence_bat_adj  = 0
            absence_prob_adj = 0.0
        else:
            absence_bat_adj  = -max(abs(bat_adj) + 3, 5)
            absence_prob_adj = -(bat_prob + 0.02) if bat_prob > 0 else -0.04

    # ── Bowling adj ─────────────────────────────────────────────────────────
    bowl_adj       = 0
    absence_bowl_adj = 0
    bowl_eco       = None
    bowl_inn       = 0

    if bowl_ok:
        bl, bs = primary_bowl
        baseline_eco = _BASELINES.get(bl, {}).get("eco", 8.5)
        bowl_eco = bs["eco"]
        bowl_inn = bs["innings"]
        eco_delta = baseline_eco - bowl_eco   # positive = better bowler

        if eco_delta >= 1.5:
            bowl_adj = -min(int(eco_delta * 4.0), 14)   # good bowler: reduces batting score
        elif eco_delta >= 0.6:
            bowl_adj = -min(int(eco_delta * 3.0), 8)
        elif eco_delta < -1.5:
            bowl_adj = max(int(abs(eco_delta) * 2.0), 4)  # bad bowler: inflates batting score
        # absence = opponent loses this bowling quality
        absence_bowl_adj = -bowl_adj  # if they're absent batting team gains

    leagues_list = sorted(set(list(all_bat.keys()) + list(all_bowl.keys())))

    return {
        "tier":               tier,
        "batting_adj":        bat_adj,
        "bowling_adj":        bowl_adj,
        "absence_batting_adj":  absence_bat_adj,
        "absence_bowling_adj":  absence_bowl_adj,
        "absence_prob_adj":     round(absence_prob_adj, 3),
        "bat_innings":        bat_inn,
        "bat_sr":             round(bat_sr, 1) if bat_sr else None,
        "bat_avg":            round(bat_avg, 1) if bat_avg else None,
        "bowl_innings":       bowl_inn,
        "bowl_eco":           round(bowl_eco, 2) if bowl_eco else None,
        "is_women":           is_women,
        "leagues":            leagues_list,
        "last_updated":       str(date.today()),
    }


def main():
    print("Loading cricsheet ZIPs…")
    total_matches = 0

    # Recent scorecards (player_match_log.json) — loaded first so ZIPs can't
    # override the high-weight recent entries when baselines are computed later.
    n = _load_match_log()
    total_matches += n
    print(f"  player_match_log.json           → recent    {n:5d} matches (4x weight for 2026)")

    # Standard zip → single league
    for zip_name, league in ZIP_LEAGUE.items():
        path = CACHE_DIR / zip_name
        if not path.exists():
            print(f"  SKIP {zip_name} (not found)")
            continue
        n = _load_zip(path, league)
        total_matches += n
        print(f"  {zip_name:28s} → {league:12s}  {n:5d} matches")

    # t20s_json: split by gender
    t20s_path = CACHE_DIR / "t20s_json.zip"
    if t20s_path.exists():
        n = _load_zip(t20s_path, "T20I_W", gender_filter="female")
        total_matches += n
        print(f"  t20s_json.zip (women)        → T20I_W/WT20WC  {n:5d} matches")
        n = _load_zip(t20s_path, "T20I_M", gender_filter="male")
        total_matches += n
        print(f"  t20s_json.zip (men)          → T20I_M         {n:5d} matches")

    print(f"\nTotal matches parsed: {total_matches:,}")
    print(f"Unique batters:       {len(BatLog):,}")
    print(f"Unique bowlers:       {len(BowlLog):,}")

    # ── Compute baselines ──────────────────────────────────────────────────
    global _BASELINES, _FRANCHISE_BASELINE_M, _FRANCHISE_BASELINE_W
    all_leagues = set(ZIP_LEAGUE.values()) | {"WT20WC", "T20I_W", "T20I_M"}
    _BASELINES = {}
    print("\nLeague baselines (SR / economy):")
    for lg in sorted(all_leagues):
        bl = _compute_baselines(lg)
        _BASELINES[lg] = bl
        print(f"  {lg:15s}  SR {bl['sr']:.1f}  eco {bl['eco']:.2f}")

    # Franchise reference baselines — average across men's/women's franchise leagues
    # Used to normalise T20I deltas so international players aren't over-promoted.
    _FRANCHISE_REF_M = {"IPL", "T20_BLAST", "BBL", "PSL", "MLC", "SA20", "ILT20", "THE_HUNDRED", "CPL"}
    _FRANCHISE_REF_W = {"WBLAST", "WT20WC"}
    m_srs = [_BASELINES[lg]["sr"] for lg in _FRANCHISE_REF_M if lg in _BASELINES]
    w_srs = [_BASELINES[lg]["sr"] for lg in _FRANCHISE_REF_W if lg in _BASELINES]
    _FRANCHISE_BASELINE_M = sum(m_srs) / len(m_srs) if m_srs else 142.0
    _FRANCHISE_BASELINE_W = sum(w_srs) / len(w_srs) if w_srs else 110.0
    print(f"\n  Franchise ref baseline (men):   SR {_FRANCHISE_BASELINE_M:.1f}")
    print(f"  Franchise ref baseline (women): SR {_FRANCHISE_BASELINE_W:.1f}")

    # ── Derive ratings ─────────────────────────────────────────────────────
    print("\nDeriving player ratings…")
    ratings: dict[str, dict] = {}
    all_names = set(BatLog.keys()) | set(BowlLog.keys())

    # Determine gender: if all leagues are women's leagues → is_women
    women_leagues = {"WBLAST", "WT20WC", "T20I_W"}
    for name in all_names:
        leagues_seen = set(BatLog[name].keys()) | set(BowlLog[name].keys())
        is_women = bool(leagues_seen and leagues_seen.issubset(women_leagues))
        rating = _derive_rating(name, is_women)
        if rating:
            ratings[name] = rating

    print(f"Rated players: {len(ratings):,}")

    # Tier breakdown
    tier_counts: dict[str, int] = defaultdict(int)
    for r in ratings.values():
        tier_counts[r["tier"]] += 1
    for t in ["T1_EXPLOSIVE", "T1_POWER", "T2", "T3", "BOWLER"]:
        print(f"  {t:15s}: {tier_counts[t]}")

    # Save
    out = {
        "generated":  str(date.today()),
        "matches":    total_matches,
        "baselines":  _BASELINES,
        "players":    ratings,
    }
    OUTPUT_PATH.write_text(json.dumps(out, indent=2))
    print(f"\nSaved → {OUTPUT_PATH}")


# Module-level placeholder so _derive_rating can reference it before main() sets it
_BASELINES: dict[str, dict] = _FALLBACK_BASELINES.copy()

# Franchise reference baselines — used to normalise T20I_M/T20I_W deltas so that
# international players are measured against franchise standards, not the much lower
# T20I baselines (T20I_M ~103 SR vs franchise ~140+).  Set in main() from computed
# baselines; fallback values used when building offline without cricsheet ZIPs.
_FRANCHISE_BASELINE_M: float = 142.0
_FRANCHISE_BASELINE_W: float = 110.0

if __name__ == "__main__":
    main()
