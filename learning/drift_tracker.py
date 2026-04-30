"""
Projection Drift Tracker — Mechanism 3.
Compares projection vs actual score per venue.
Auto-corrects venue averages if consistently drifting > 8 runs.
"""
from datetime import datetime
from typing import Dict, Optional

from config import DRIFT_CORRECTION_THRESHOLD, DRIFT_CORRECTION_FACTOR
from data.venues import VENUE_DATABASE, get_venue
from learning.trade_logger import _get_conn, init_db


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
        SELECT venue, projection_mid, actual_final_score
        FROM trades
        WHERE outcome IS NOT NULL
          AND actual_final_score IS NOT NULL
        ORDER BY timestamp DESC
    """).fetchall()

    # Group by venue
    venue_data: Dict[str, list] = {}
    for row in rows:
        v = row[0]
        venue_data.setdefault(v, []).append({
            "projection": row[1],
            "actual": row[2],
        })

    for venue_key, entries in venue_data.items():
        recent = entries[:limit_per_venue]
        if len(recent) < 5:
            report[venue_key] = {"status": "insufficient_data", "samples": len(recent)}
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
            venue = get_venue(venue_key)
            if venue:
                old_avg = venue.effective_avg()
                venue.adjusted_avg = int(old_avg + correction)
                # Persist to DB
                conn.execute("""
                    INSERT INTO venue_calibration
                        (venue_key, original_avg, adjusted_avg, last_calibrated, sample_size, avg_projection_gap)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(venue_key) DO UPDATE SET
                        adjusted_avg        = ?,
                        last_calibrated     = ?,
                        sample_size         = ?,
                        avg_projection_gap  = ?
                """, (
                    venue_key, venue.avg_first_innings, venue.adjusted_avg,
                    datetime.utcnow().isoformat(), len(recent), avg_gap,
                    venue.adjusted_avg, datetime.utcnow().isoformat(), len(recent), avg_gap,
                ))
                correction_applied = True

        report[venue_key] = {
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
    rows = conn.execute("SELECT venue_key, adjusted_avg FROM venue_calibration").fetchall()
    for row in rows:
        venue = get_venue(row[0])
        if venue and row[1]:
            venue.adjusted_avg = row[1]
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
