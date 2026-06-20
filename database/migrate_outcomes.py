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
        # Get outcomes and join with historical_matches for league info
        cursor.execute("""
            SELECT
                o.match_id, o.title, o.winner, o.result,
                o.tossWinner, o.tossChoice,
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
            title = row["title"] if row["title"] else ""
            league = row["league"] if row["league"] else "UNKNOWN"
            toss_winner = row["tossWinner"] if row["tossWinner"] else ""
            toss_choice = row["tossChoice"] if row["tossChoice"] else ""
            winner = row["winner"] if row["winner"] else ""
            result = row["result"] if row["result"] else ""

            if league == "UNKNOWN":
                skipped += 1
                continue

            # Migrate to league file
            log_match_outcome(
                match_id=match_id,
                league=league,
                title=title,
                toss_winner=toss_winner,
                toss_choice=toss_choice,
                winner=winner,
                result=result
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
