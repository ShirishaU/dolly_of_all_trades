"""
Central SQLite database module for the cricket prediction model.

Two tables cover the hot-path data:
  historical_matches — match results used for H2H, form, team-stats queries
  outcomes           — locked predictions + actual results (PRIMARY KEY on match_id
                       permanently eliminates the JSON dedup bug)

Usage:
  from database.db import get_historical_matches, insert_outcome, get_all_outcomes
"""
import json
import sqlite3
import threading
import time
from pathlib import Path

_DB_PATH = Path(__file__).parent / "cricket.db"
_conn: sqlite3.Connection | None = None
_lock = threading.Lock()


def get_conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(str(_DB_PATH), check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        # WAL mode: concurrent readers don't block each other
        _conn.execute("PRAGMA journal_mode=WAL")
        # NORMAL sync: safe but not as slow as FULL
        _conn.execute("PRAGMA synchronous=NORMAL")
        _conn.execute("PRAGMA cache_size=-8000")   # 8 MB page cache
    return _conn


# ── Schema ────────────────────────────────────────────────────────────────────

_DDL = """
CREATE TABLE IF NOT EXISTS historical_matches (
    match_id      TEXT PRIMARY KEY,
    date          TEXT NOT NULL,
    league        TEXT NOT NULL,
    venue_key     TEXT DEFAULT '',
    venue_name    TEXT DEFAULT '',
    batting_team  TEXT NOT NULL,
    bowling_team  TEXT NOT NULL,
    first_innings  INTEGER DEFAULT 0,
    second_innings INTEGER DEFAULT 0,
    wickets        INTEGER DEFAULT 0,
    is_night_game  INTEGER DEFAULT 0,
    event_name     TEXT DEFAULT '',
    pp_runs        INTEGER DEFAULT 0,
    pp_wickets     INTEGER DEFAULT 0,
    middle_runs    INTEGER DEFAULT 0,
    middle_wickets INTEGER DEFAULT 0,
    death_runs     INTEGER DEFAULT 0,
    death_wickets  INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_hm_league_date  ON historical_matches(league, date);
CREATE INDEX IF NOT EXISTS idx_hm_teams        ON historical_matches(batting_team, bowling_team);

CREATE TABLE IF NOT EXISTS outcomes (
    match_id          TEXT PRIMARY KEY,   -- UNIQUE by design: fixes the dedup bug forever
    title             TEXT DEFAULT '',
    locked_team       TEXT DEFAULT '',
    locked_prob       REAL,
    calibrated_prob   REAL,
    entry_back        REAL,
    entry_lay         REAL,
    entry_implied_prob REAL,
    entry_edge        REAL,
    market_prob       REAL,
    market_divergence REAL,
    winner            TEXT DEFAULT '',
    correct           INTEGER DEFAULT 0,
    rain_affected     INTEGER DEFAULT 0,
    result            TEXT DEFAULT '',
    logged_at         TEXT DEFAULT '',
    tossWinner        TEXT DEFAULT '',
    tossChoice        TEXT DEFAULT '',
    team1_xi          TEXT DEFAULT '',   -- JSON-encoded list of 11 names
    team2_xi          TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_outcomes_logged_at ON outcomes(logged_at);
"""


def init_db():
    """Create tables and sync from JSON on every startup (JSON is source of truth)."""
    conn = get_conn()
    conn.executescript(_DDL)
    conn.commit()
    # Migration guard: add columns that may be missing in DBs created before the DDL update
    for _col, _defn in [("tossWinner", "TEXT DEFAULT ''"), ("tossChoice", "TEXT DEFAULT ''"),
                         ("team1_xi", "TEXT DEFAULT ''"), ("team2_xi", "TEXT DEFAULT ''")]:
        try:
            conn.execute(f"ALTER TABLE outcomes ADD COLUMN {_col} {_defn}")
            conn.commit()
        except sqlite3.OperationalError:
            pass  # Column already exists
    _sync_from_json(conn)


# ── Startup sync: JSON → SQLite (always runs, INSERT OR IGNORE is idempotent) ─

def _sync_from_json(conn: sqlite3.Connection):
    """Always sync from JSON files into SQLite on startup.
    INSERT OR IGNORE means re-running is safe — only new rows are added.
    This ensures a fresh App Runner container is always up-to-date with the
    JSON files (which are the durable source of truth committed to git).
    """
    _migrate_historical_matches(conn)
    _migrate_outcomes(conn)


def _migrate_historical_matches(conn: sqlite3.Connection):
    json_path = _DB_PATH.parent / "historical_matches.json"
    if not json_path.exists():
        return
    try:
        data    = json.loads(json_path.read_text())
        matches = data.get("matches", [])
        rows = [
            (str(m.get("match_id", "")), m.get("date", ""), m.get("league", ""),
             m.get("venue_key", ""), m.get("venue_name", ""),
             m.get("batting_team", ""), m.get("bowling_team", ""),
             m.get("first_innings", 0), m.get("second_innings", 0),
             m.get("wickets", 0), int(bool(m.get("is_night_game", False))),
             m.get("event_name", ""),
             m.get("pp_runs", 0), m.get("pp_wickets", 0),
             m.get("middle_runs", 0), m.get("middle_wickets", 0),
             m.get("death_runs", 0), m.get("death_wickets", 0))
            for m in matches
            if m.get("match_id") and m.get("batting_team") and m.get("bowling_team")
        ]
        conn.executemany("""
            INSERT OR IGNORE INTO historical_matches
            (match_id, date, league, venue_key, venue_name,
             batting_team, bowling_team, first_innings, second_innings,
             wickets, is_night_game, event_name,
             pp_runs, pp_wickets, middle_runs, middle_wickets,
             death_runs, death_wickets)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, rows)
        conn.commit()
        n_new = conn.execute("SELECT COUNT(*) FROM historical_matches").fetchone()[0]
        if n_new > 0:
            print(f"[db] Synced historical_matches from JSON: {n_new} total rows")
    except Exception as e:
        print(f"[db] Warning: historical_matches migration failed: {e}")


def _migrate_outcomes(conn: sqlite3.Connection):
    json_path = _DB_PATH.parent / "outcomes.json"
    if not json_path.exists():
        return
    try:
        raw = json.loads(json_path.read_text())
        # Keep earliest logged_at per match_id (same dedup rule as the old API)
        seen: dict = {}
        for o in sorted(raw, key=lambda x: x.get("logged_at", "")):
            mid = str(o.get("match_id", ""))
            if mid and mid not in seen:
                seen[mid] = o
        rows = [
            (str(o.get("match_id", "")), o.get("title", ""), o.get("locked_team", ""),
             o.get("locked_prob"), o.get("calibrated_prob"),
             o.get("entry_back"), o.get("entry_lay"),
             o.get("entry_implied_prob"), o.get("entry_edge"),
             o.get("market_prob"), o.get("market_divergence"),
             o.get("winner", ""), int(bool(o.get("correct", False))),
             int(bool(o.get("rain_affected", False))),
             o.get("result", ""), o.get("logged_at", ""),
             o.get("tossWinner", ""), o.get("tossChoice", ""),
             json.dumps(o["team1_xi"]) if o.get("team1_xi") else "",
             json.dumps(o["team2_xi"]) if o.get("team2_xi") else "")
            for o in seen.values()
        ]
        conn.executemany("""
            INSERT OR IGNORE INTO outcomes
            (match_id, title, locked_team, locked_prob, calibrated_prob,
             entry_back, entry_lay, entry_implied_prob, entry_edge,
             market_prob, market_divergence, winner, correct, rain_affected,
             result, logged_at, tossWinner, tossChoice, team1_xi, team2_xi)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, rows)
        conn.commit()
        print(f"[db] Migrated {len(rows)} outcomes from JSON → SQLite (deduped from {len(raw)})")
    except Exception as e:
        print(f"[db] Warning: outcomes migration failed: {e}")


# ── historical_matches queries ─────────────────────────────────────────────────

def get_historical_matches(
    league: str | None = None,
    year: int | None   = None,
    exclude_women: bool = False,
) -> list[dict]:
    """Return list of match dicts. Filters are ANDed together."""
    conn  = get_conn()
    query = "SELECT * FROM historical_matches WHERE 1=1"
    params: list = []
    if league:
        query += " AND league=?"
        params.append(league)
    if year:
        query += " AND date LIKE ?"
        params.append(f"{year}%")
    if exclude_women:
        query += " AND batting_team NOT LIKE '%omen%' AND bowling_team NOT LIKE '%omen%'"
    rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def get_all_match_ids() -> set[str]:
    """Fast set of all match_ids already in historical_matches (for dedup checks)."""
    conn = get_conn()
    rows = conn.execute("SELECT match_id FROM historical_matches").fetchall()
    return {r[0] for r in rows}


def insert_historical_match(record: dict):
    """Upsert a match record. Silently skips duplicates."""
    conn = get_conn()
    with _lock:
        conn.execute("""
            INSERT OR IGNORE INTO historical_matches
            (match_id, date, league, venue_key, venue_name,
             batting_team, bowling_team, first_innings, second_innings,
             wickets, is_night_game, event_name,
             pp_runs, pp_wickets, middle_runs, middle_wickets,
             death_runs, death_wickets)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            str(record.get("match_id", "")), record.get("date", ""), record.get("league", ""),
            record.get("venue_key", ""), record.get("venue_name", ""),
            record.get("batting_team", ""), record.get("bowling_team", ""),
            record.get("first_innings", 0), record.get("second_innings", 0),
            record.get("wickets", 0), int(bool(record.get("is_night_game", False))),
            record.get("event_name", ""),
            record.get("pp_runs", 0), record.get("pp_wickets", 0),
            record.get("middle_runs", 0), record.get("middle_wickets", 0),
            record.get("death_runs", 0), record.get("death_wickets", 0),
        ))
        conn.commit()


# ── outcomes queries ──────────────────────────────────────────────────────────

def get_all_outcomes() -> list[dict]:
    """Return all outcome records ordered by logged_at ascending."""
    conn = get_conn()
    rows = conn.execute("SELECT * FROM outcomes ORDER BY logged_at").fetchall()
    return [dict(r) for r in rows]


def get_logged_match_ids() -> set[str]:
    """Return set of match_ids that have a real result logged (winner != '').
    Pre-logged schedule entries with no winner are intentionally excluded so that
    _log_outcome can overwrite them when the actual result arrives."""
    conn = get_conn()
    rows = conn.execute("SELECT match_id FROM outcomes WHERE winner != ''").fetchall()
    return {r[0] for r in rows}


def outcome_exists(match_id: str) -> bool:
    conn = get_conn()
    row = conn.execute(
        "SELECT 1 FROM outcomes WHERE match_id=?", (str(match_id),)
    ).fetchone()
    return row is not None


def insert_outcome(record: dict):
    """Insert outcome. INSERT OR IGNORE on match_id — dedup is guaranteed by the schema.
    Also syncs the new entry to trades.db so the self-learning system updates in real time.
    Saves toss data (tossWinner, tossChoice) and playing XI (team1_xi, team2_xi,
    JSON-encoded) for persistent storage.
    """
    conn = get_conn()
    mid = str(record.get("match_id", ""))
    winner = record.get("winner", "")

    # Shared between INSERT and UPDATE — built once so the two statements
    # (and their value tuples) can't drift out of sync with each other.
    shared_cols = ("title", "locked_team", "locked_prob", "calibrated_prob",
                   "entry_back", "entry_lay", "entry_implied_prob", "entry_edge",
                   "market_prob", "market_divergence", "winner", "correct",
                   "rain_affected", "result", "logged_at")
    shared_vals = (
        record.get("title", ""), record.get("locked_team", ""),
        record.get("locked_prob"), record.get("calibrated_prob"),
        record.get("entry_back"), record.get("entry_lay"),
        record.get("entry_implied_prob"), record.get("entry_edge"),
        record.get("market_prob"), record.get("market_divergence"),
        winner, int(bool(record.get("correct", False))),
        int(bool(record.get("rain_affected", False))),
        record.get("result", ""), record.get("logged_at", ""),
    )

    team1_xi = json.dumps(record["team1_xi"]) if record.get("team1_xi") else ""
    team2_xi = json.dumps(record["team2_xi"]) if record.get("team2_xi") else ""

    with _lock:
        insert_cols = ("match_id",) + shared_cols + ("tossWinner", "tossChoice", "team1_xi", "team2_xi")
        conn.execute(
            f"INSERT OR IGNORE INTO outcomes ({', '.join(insert_cols)}) "
            f"VALUES ({', '.join('?' * len(insert_cols))})",
            (mid,) + shared_vals + (record.get("tossWinner", ""), record.get("tossChoice", ""), team1_xi, team2_xi),
        )
        # If a pre-logged schedule entry (winner='') exists and we now have the real
        # result, overwrite the outcome fields — INSERT OR IGNORE skips duplicates
        # so we need an explicit UPDATE for this case.
        if winner:
            _update_cols = shared_cols + ("tossWinner", "tossChoice", "team1_xi", "team2_xi")
            conn.execute(
                f"UPDATE outcomes SET {', '.join(c + '=?' for c in _update_cols)} "
                f"WHERE match_id=? AND winner=''",
                shared_vals + (record.get("tossWinner", ""), record.get("tossChoice", ""), team1_xi, team2_xi, mid),
            )
        conn.commit()

    # ── Real-time sync to trades.db (self-learning feed) ──────────────────
    # Every logged outcome immediately feeds the recalibrator and confidence
    # calibrator so the learning system always reflects the latest results.
    try:
        from learning.outcomes_bridge import run_post_match_sync
        from learning.confidence_calibrator import run_calibration_report
        run_post_match_sync(record)
        # Re-run calibration silently to keep correction factor current
        run_calibration_report(save_correction=True)
    except Exception:
        pass   # Never let learning errors block the main outcome write


def log_toss_data(match_id: str, title: str, toss_winner: str, toss_choice: str, league: str = ""):
    """Log toss data for ANY match (including domestic leagues without predictions).
    Creates a minimal outcomes record if one doesn't exist, ensuring toss persists across restarts.
    """
    conn = get_conn()
    with _lock:
        match_id_str = str(match_id)
        # Check if outcome already exists
        existing = conn.execute("SELECT 1 FROM outcomes WHERE match_id = ?", (match_id_str,)).fetchone()
        if existing:
            # Update existing
            conn.execute("""
                UPDATE outcomes
                SET tossWinner = ?, tossChoice = ?
                WHERE match_id = ?
            """, (toss_winner, toss_choice, match_id_str))
        else:
            # Create minimal record (toss-only, no prediction)
            conn.execute("""
                INSERT OR IGNORE INTO outcomes
                (match_id, title, tossWinner, tossChoice, logged_at)
                VALUES (?, ?, ?, ?, datetime('now'))
            """, (match_id_str, title, toss_winner, toss_choice))
        conn.commit()


def update_toss_data(match_id: str, toss_winner: str, toss_choice: str):
    """Update toss data for a match. Saves to outcomes table so toss persists across restarts."""
    conn = get_conn()
    with _lock:
        conn.execute("""
            UPDATE outcomes
            SET tossWinner = ?, tossChoice = ?
            WHERE match_id = ?
        """, (toss_winner, toss_choice, str(match_id)))
        conn.commit()


# ── Bootstrap ─────────────────────────────────────────────────────────────────
init_db()
