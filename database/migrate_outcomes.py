"""
Migrate existing outcomes from SQLite database to league-specific JSON files.
Run once to populate all league folders with historical data.
"""

import sqlite3
import json
from pathlib import Path
from outcomes_manager import log_match_outcome


def migrate_outcomes_from_db():
    """Migrate all outcomes from cricket.db to league-specific files.
    Looks up league from historical_matches table."""
    db_path = Path(__file__).parent / "cricket.db"

    if not db_path.exists():
        print(f"[migrate] Database not found: {db_path}")
        return

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    try:
        # Get all outcome data and league info
        cursor.execute("""
            SELECT
                o.*,
                h.league
            FROM outcomes o
            LEFT JOIN historical_matches h ON o.match_id = h.match_id
            WHERE o.winner IS NOT NULL AND o.winner != ''
        """)
        rows = cursor.fetchall()

        migrated = 0
        skipped = 0

        for row in rows:
            match_id = row["match_id"]
            league = row["league"] if row["league"] else "UNKNOWN"

            if league == "UNKNOWN":
                skipped += 1
                continue

            # Convert row to full outcome record
            outcome_record = {
                "match_id": row["match_id"],
                "title": row["title"] or "",
                "locked_team": row["locked_team"] or "",
                "locked_prob": row["locked_prob"],
                "calibrated_prob": row["calibrated_prob"],
                "strength": "",  # Not in outcomes table
                "league": league,
                "scenario_ok": None,  # Not in outcomes table
                "skip_signal": False,  # Not in outcomes table
                "locked_at_over": 0.0,  # Not in outcomes table
                "toss_known": bool(row["tossWinner"]),
                "entry_back": row["entry_back"],
                "entry_lay": row["entry_lay"],
                "entry_implied_prob": row["entry_implied_prob"],
                "entry_edge": row["entry_edge"],
                "market_prob": row["market_prob"],
                "market_divergence": row["market_divergence"],
                "winner": row["winner"] or "",
                "correct": bool(row["correct"]),
                "rain_affected": bool(row["rain_affected"]),
                "result": row["result"] or "",
                "first_innings_score": None,  # Not in outcomes table
                "first_innings_wickets": None,  # Not in outcomes table
                "first_innings_team": None,  # Not in outcomes table
                "second_innings_score": None,  # Not in outcomes table
                "second_innings_wickets": None,  # Not in outcomes table
                "second_innings_team": None,  # Not in outcomes table
                "logged_at": row["logged_at"] or "",
                "tossWinner": row["tossWinner"] or "",
                "tossChoice": row["tossChoice"] or "",
            }

            # Migrate to league file
            log_match_outcome(
                match_id=match_id,
                league=league,
                outcome_record=outcome_record
            )
            migrated += 1
            print(f"  ✓ {match_id}: {league}")

        print(f"\n[migrate] Complete!")
        print(f"  Migrated: {migrated}")
        print(f"  Skipped (no league info): {skipped}")

    except Exception as e:
        print(f"[migrate] Error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        conn.close()


if __name__ == "__main__":
    print("[migrate] Starting outcomes migration...")
    migrate_outcomes_from_db()
