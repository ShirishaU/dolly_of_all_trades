"""
Projection Drift Tracker — Mechanism 3.
Compares projection vs actual score per venue.
Auto-corrects venue averages if consistently drifting > 8 runs.
Also auto-calibrates from historical_matches.json at startup —
no manual venue updates needed between seasons.
"""
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional

from config import DRIFT_CORRECTION_THRESHOLD, DRIFT_CORRECTION_FACTOR
from data.venues import VENUE_DATABASE, get_venue
from learning.trade_logger import _get_conn, init_db

_HIST_PATH = Path(__file__).parent.parent / "database" / "historical_matches.json"
_MIN_SAMPLES = 3   # minimum matches needed to auto-calibrate a venue


def calibrate_venues_from_history(min_samples: int = _MIN_SAMPLES) -> dict:
    """
    Read historical_matches.json and compute current-season average first
    innings score per venue. Updates venue.adjusted_avg in-memory so the
    projection engine always uses real season data without manual edits.
    Only processes current year (2026) matches.
    Returns a summary dict of what was updated.
    """
    from collections import defaultdict
    import time

    report = {}
    try:
        data    = json.loads(_HIST_PATH.read_text())
        matches = data.get("matches", []) if isinstance(data, dict) else data
    except Exception:
        return report

    current_year = str(datetime.utcnow().year)
    venue_scores: dict = defaultdict(list)

    for m in matches:
        date = str(m.get("date", ""))
        if current_year not in date:
            continue
        venue  = m.get("venue_key") or m.get("venue", "")
        league = m.get("league", "")
        first  = m.get("first_innings")
        # Group by (venue, league) — shared county grounds host both men's Blast
        # and WTB; a blended mean is meaningless for either league.
        if venue and first and int(first) > 50:
            venue_scores[(venue, league)].append(int(first))

    from config import ERA_ADJUSTMENT

    for (venue_key, _lg), scores in venue_scores.items():
        _rk = f"{venue_key}|{_lg}" if _lg else venue_key
        if len(scores) < min_samples:
            report[_rk] = {"status": "skip", "samples": len(scores)}
            continue

        season_avg = sum(scores) / len(scores)
        venue_obj  = get_venue(venue_key, _lg)
        if not venue_obj:
            report[_rk] = {"status": "unknown_venue", "samples": len(scores)}
            continue
        # Only calibrate the venue object actually registered for this league —
        # a league-mismatched fallback object would smear another league's data.
        if _lg and venue_obj.league and venue_obj.league != _lg:
            report[_rk] = {"status": "league_mismatch", "samples": len(scores),
                           "venue_league": venue_obj.league}
            continue

        # ERA DOUBLE-COUNT FIX (Jul 2026): the projection engine adds the league
        # era_adjustment on top of effective_avg() — era's job is bridging a
        # *historical* venue average to current-era scoring. A raw current-season
        # mean already contains the era shift, so storing it directly made
        # base = season_avg + era for every calibrated venue (all main IPL/Blast
        # grounds), inflating production projections by ~6-8 runs while backtests
        # (which never run this calibration) looked fine. Store era-free instead,
        # keeping "effective_avg() is era-free" invariant for both writers of
        # adjusted_avg (this function and track_drift's incremental correction).
        _era = ERA_ADJUSTMENT.get(venue_obj.league, 0)
        season_avg_era_free = season_avg - _era

        # Bayesian shrinkage toward the documented static average: a 3-5 match
        # season mean is high-variance and confounded by fixture mix (home team
        # batting quality), so it must not fully overwrite the long-run book.
        n = len(scores)
        w = n / (n + 5.0)
        blended = round(w * season_avg_era_free + (1 - w) * venue_obj.avg_first_innings)

        old_avg = venue_obj.effective_avg()
        venue_obj.adjusted_avg = int(blended)
        report[_rk] = {
            "samples":    n,
            "season_avg": round(season_avg),
            "era_free":   round(season_avg_era_free),
            "base_avg":   venue_obj.avg_first_innings,
            "old_eff":    old_avg,
            "new_eff":    venue_obj.adjusted_avg,
            "delta":      venue_obj.adjusted_avg - venue_obj.avg_first_innings,
            "status":     "updated",
        }

    return report


def track_drift(limit_per_venue: int = 20) -> Dict[str, dict]:
    """
    For each venue, compute mean(actual) - mean(projection_mid).
    If |drift| > DRIFT_CORRECTION_THRESHOLD, auto-correct venue avg.
    Returns a report dict.
    """
    init_db()
    conn = _get_conn()
    report = {}

    # Get all completed trades with projection and actual
    rows = conn.execute("""
        SELECT venue, league, projection_mid, actual_final_score
        FROM trades
        WHERE outcome IS NOT NULL
          AND actual_final_score IS NOT NULL
        ORDER BY timestamp DESC
    """).fetchall()

    # Group by (venue, league) — a shared physical ground (e.g. a county
    # ground that hosts both T20_BLAST and WTB) must not blend two leagues'
    # drift into one number; each league's projections come from its own
    # era_adjustment/phase averages and drift independently.
    venue_data: Dict[tuple, list] = {}
    for row in rows:
        key = (row[0], row[1])
        venue_data.setdefault(key, []).append({
            "projection": row[2],
            "actual": row[3],
        })

    for (venue_key, league), entries in venue_data.items():
        _rk = f"{venue_key}|{league}" if league else venue_key
        recent = entries[:limit_per_venue]
        if len(recent) < 5:
            report[_rk] = {"status": "insufficient_data", "samples": len(recent)}
            continue

        actuals = [e["actual"] for e in recent]
        projections = [e["projection"] for e in recent]
        mean_actual = sum(actuals) / len(actuals)
        mean_proj = sum(projections) / len(projections)
        drift = mean_actual - mean_proj
        avg_gap = sum(abs(e["actual"] - e["projection"]) for e in recent) / len(recent)

        correction_applied = False
        if abs(drift) > DRIFT_CORRECTION_THRESHOLD:
            correction = drift * DRIFT_CORRECTION_FACTOR
            venue = get_venue(venue_key, league)
            if venue:
                old_avg = venue.effective_avg()
                venue.adjusted_avg = int(old_avg + correction)
                # Persist to DB
                conn.execute("""
                    INSERT INTO venue_calibration
                        (venue_key, league, original_avg, adjusted_avg, last_calibrated, sample_size, avg_projection_gap)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(venue_key, league) DO UPDATE SET
                        adjusted_avg        = ?,
                        last_calibrated     = ?,
                        sample_size         = ?,
                        avg_projection_gap  = ?
                """, (
                    venue_key, league, venue.avg_first_innings, venue.adjusted_avg,
                    datetime.utcnow().isoformat(), len(recent), avg_gap,
                    venue.adjusted_avg, datetime.utcnow().isoformat(), len(recent), avg_gap,
                ))
                correction_applied = True

        report[_rk] = {
            "samples": len(recent),
            "mean_actual": round(mean_actual, 1),
            "mean_projection": round(mean_proj, 1),
            "drift": round(drift, 1),
            "avg_gap": round(avg_gap, 1),
            "corrected": correction_applied,
            "status": (
                f"DRIFT CORRECTED by {drift * DRIFT_CORRECTION_FACTOR:+.1f} runs ✅"
                if correction_applied
                else "Within tolerance ✅" if abs(drift) <= DRIFT_CORRECTION_THRESHOLD
                else f"Drift {drift:+.1f} but sample too small to correct"
            ),
        }

    conn.commit()
    conn.close()
    return report


def load_venue_calibrations():
    """Load any saved calibrations from DB into the in-memory venue database."""
    init_db()
    conn = _get_conn()
    rows = conn.execute("SELECT venue_key, league, adjusted_avg FROM venue_calibration").fetchall()
    for row in rows:
        venue = get_venue(row[0], row[1])
        if venue and row[2]:
            venue.adjusted_avg = row[2]
    conn.close()


def print_drift_report(report: dict):
    print("\n" + "=" * 60)
    print(f"PROJECTION DRIFT REPORT — {datetime.now().strftime('%Y-%m-%d')}")
    print("=" * 60)
    for venue, data in report.items():
        if data.get("status") == "insufficient_data":
            continue
        drift_str = f"{data['drift']:+.1f}" if data.get("drift") is not None else "N/A"
        print(
            f"  {venue:<30} | Samples: {data['samples']:>3} | "
            f"Drift: {drift_str:>6} runs | {data['status']}"
        )
    print("=" * 60)
