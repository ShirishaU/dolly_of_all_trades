"""
Trade Logger — logs every signal and outcome to SQLite.
This is Mechanism 1 of the self-learning system.
Every trade logged here becomes training data for the ML layer.
"""
import sqlite3
import json
from datetime import datetime
from pathlib import Path
from typing import List, Optional


DB_PATH = Path(__file__).parent.parent / "database" / "trades.db"


def _get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create all tables if they don't exist."""
    conn = _get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS trades (
            id                  INTEGER PRIMARY KEY AUTOINCREMENT,
            match_id            TEXT DEFAULT '',   -- cricbuzz/cricsheet match ID (join key)
            timestamp           TEXT NOT NULL,
            league              TEXT NOT NULL,
            venue               TEXT NOT NULL,
            batting_team        TEXT NOT NULL,
            bowling_team        TEXT NOT NULL,
            signal_type         TEXT NOT NULL,
            direction           TEXT NOT NULL,
            market              TEXT NOT NULL,
            line                REAL,
            odds                REAL,
            stake               REAL,
            edge_pct            REAL,
            confidence          REAL,
            trigger_variables   TEXT,      -- JSON list
            projection_low      INTEGER,
            projection_high     INTEGER,
            projection_mid      INTEGER,
            -- filled in after match
            actual_final_score  INTEGER,
            outcome             TEXT,      -- WIN | LOSS | VOID
            actual_pnl          REAL,
            projection_gap      INTEGER,   -- actual_score - projection_mid
            -- context flags
            is_night_game       INTEGER,
            weather_cloud_cover REAL,
            batting_team_bss    TEXT,
            absent_players      TEXT,      -- JSON list
            current_over        REAL,
            current_score       INTEGER,
            current_wickets     INTEGER
        );

        CREATE TABLE IF NOT EXISTS variable_weights (
            variable_name   TEXT PRIMARY KEY,
            weight          REAL DEFAULT 1.0,
            last_updated    TEXT,
            total_trades    INTEGER DEFAULT 0,
            wins            INTEGER DEFAULT 0,
            win_rate        REAL DEFAULT 0.0
        );

        CREATE TABLE IF NOT EXISTS venue_calibration (
            venue_key           TEXT PRIMARY KEY,
            original_avg        INTEGER,
            adjusted_avg        INTEGER,
            last_calibrated     TEXT,
            sample_size         INTEGER DEFAULT 0,
            avg_projection_gap  REAL DEFAULT 0.0
        );

        CREATE TABLE IF NOT EXISTS discovered_patterns (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            variables       TEXT NOT NULL,   -- JSON list of variable names
            win_rate        REAL,
            sample_size     INTEGER,
            discovered_at   TEXT,
            active          INTEGER DEFAULT 1
        );
    """)
    conn.commit()
    conn.close()


def log_trade(
    league: str,
    venue: str,
    batting_team: str,
    bowling_team: str,
    signal_type: str,
    direction: str,
    market: str,
    line: float,
    odds: float,
    stake: float,
    edge_pct: float,
    confidence: float,
    trigger_variables: List[str],
    projection_low: int,
    projection_high: int,
    projection_mid: int,
    is_night_game: bool = True,
    weather_cloud_cover: float = 0.0,
    batting_team_bss: str = "AVERAGE",
    absent_players: Optional[List[str]] = None,
    current_over: float = 0.0,
    current_score: int = 0,
    current_wickets: int = 0,
    match_id: str = "",
) -> int:
    """Insert a new trade record. Returns the trade ID."""
    init_db()
    conn = _get_conn()
    cursor = conn.execute("""
        INSERT INTO trades (
            match_id, timestamp, league, venue, batting_team, bowling_team,
            signal_type, direction, market, line, odds, stake, edge_pct, confidence,
            trigger_variables, projection_low, projection_high, projection_mid,
            is_night_game, weather_cloud_cover, batting_team_bss, absent_players,
            current_over, current_score, current_wickets
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        match_id,
        datetime.utcnow().isoformat(),
        league, venue, batting_team, bowling_team,
        signal_type, direction, market, line, odds, stake, edge_pct, confidence,
        json.dumps(trigger_variables),
        projection_low, projection_high, projection_mid,
        int(is_night_game), weather_cloud_cover, batting_team_bss,
        json.dumps(absent_players or []),
        current_over, current_score, current_wickets,
    ))
    trade_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return trade_id


def update_outcome(trade_id: int, actual_score: int, outcome: str, actual_pnl: float):
    """Fill in the result once the match is over."""
    init_db()
    conn = _get_conn()
    conn.execute("""
        UPDATE trades
        SET actual_final_score = ?,
            outcome = ?,
            actual_pnl = ?,
            projection_gap = actual_final_score - projection_mid
        WHERE id = ?
    """, (actual_score, outcome, actual_pnl, trade_id))
    conn.commit()
    conn.close()


def get_trades(days: int = 7, league: Optional[str] = None) -> List[dict]:
    """Fetch recent trades for analysis."""
    init_db()
    conn = _get_conn()
    query = """
        SELECT * FROM trades
        WHERE timestamp >= datetime('now', ?)
        AND outcome IS NOT NULL
    """
    params: list = [f"-{days} days"]
    if league:
        query += " AND league = ?"
        params.append(league)
    rows = conn.execute(query, params).fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        d["trigger_variables"] = json.loads(d.get("trigger_variables") or "[]")
        d["absent_players"] = json.loads(d.get("absent_players") or "[]")
        result.append(d)
    return result


def get_all_completed_trades() -> List[dict]:
    init_db()
    conn = _get_conn()
    rows = conn.execute("SELECT * FROM trades WHERE outcome IS NOT NULL").fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        d["trigger_variables"] = json.loads(d.get("trigger_variables") or "[]")
        d["absent_players"] = json.loads(d.get("absent_players") or "[]")
        result.append(d)
    return result


def get_total_trade_count() -> int:
    init_db()
    conn = _get_conn()
    count = conn.execute("SELECT COUNT(*) FROM trades WHERE outcome IS NOT NULL").fetchone()[0]
    conn.close()
    return count
