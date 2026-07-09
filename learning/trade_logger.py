"""
Trade Logger — logs every signal and outcome to SQLite.
This is Mechanism 1 of the self-learning system.
Every trade logged here becomes training data for the ML layer.
"""
import sqlite3
import json
import threading
from datetime import datetime
from pathlib import Path
from typing import List, Optional


DB_PATH = Path(__file__).parent.parent / "database" / "trades.db"
# Guards write operations only (log_trade/update_outcome/set_closing_odds) —
# mirrors database/db.py's pattern. live_trader.py/live_hedger.py write from
# separate OS processes (SQLite handles that safely on its own), but
# dashboard/app.py imports this module and spawns several background
# threads; without a lock, two of those threads calling a write function
# concurrently would have no serialization within this one process.
_lock = threading.Lock()


def _get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


_VENUE_CAL_NEW_SCHEMA = """
    venue_key           TEXT NOT NULL,
    league              TEXT NOT NULL DEFAULT '',
    original_avg        INTEGER,
    adjusted_avg        INTEGER,
    last_calibrated     TEXT,
    sample_size         INTEGER DEFAULT 0,
    avg_projection_gap  REAL DEFAULT 0.0,
    PRIMARY KEY (venue_key, league)
"""


def _migrate_venue_calibration(conn: sqlite3.Connection) -> None:
    """venue_key alone used to be venue_calibration's PRIMARY KEY, which let
    two different leagues sharing a physical ground (e.g. a men's T20_BLAST
    county ground that's also a WTB venue) silently overwrite each other's
    calibration under the same row. SQLite can't ALTER a PRIMARY KEY in
    place, so rebuild the table when an old-shape one is found.

    Must run BEFORE the main `CREATE TABLE IF NOT EXISTS venue_calibration`
    below, and must complete in one transaction — both matter for the same
    reason. If a process is ever killed between renaming the old table away
    and finishing the rebuild, a naive "CREATE IF NOT EXISTS venue_calibration
    (new shape); then check for an old-shape table" ordering would silently
    create a fresh EMPTY new-shape table on the next startup, the migration
    guard would then see "league" already present and skip entirely, and the
    real data sitting in venue_calibration_old would be orphaned forever —
    confirmed by reproducing exactly that sequence against a scratch copy of
    the real database, and by deliberately SIGKILLing a real subprocess at
    three separate pre-commit checkpoints (after RENAME, after CREATE, after
    the row-copy) — SQLite's own hot-journal rollback restores the clean
    pre-transaction state every time, closing the ordering hole and the
    partial-completion hole together.

    Two narrower, lower-probability cases handled below, both requiring a
    SECOND failure/intervention on top of the already-solid single-crash
    recovery above (a single crash can produce at most one venue_calibration_old,
    always old-shape):
    - Uses a UNIQUE temp table name instead of the fixed "venue_calibration_old"
      when renaming — a fixed name would collide and crash app startup outright
      if a leftover venue_calibration_old ALSO already exists (e.g. after
      manual DBA intervention, or restoring a stray backup file) at the same
      time as a live old-shape table.
    - Merges by "freshest last_calibrated wins" (ON CONFLICT DO UPDATE with a
      WHERE guard), not a blanket "keep whatever's already live" — the latter
      would silently keep a stale row over a fresher one if a previous
      crash-recovery attempt already wrote partial data before failing again.
    """
    _old_tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'venue_calibration_old%'"
    ).fetchall()]
    _live_cols = {r[1] for r in conn.execute("PRAGMA table_info(venue_calibration)").fetchall()}
    _live_is_old_shape = _live_cols and "league" not in _live_cols

    if not _old_tables and not _live_is_old_shape:
        return  # already migrated (or nothing to migrate yet) — no-op

    conn.execute("BEGIN")
    if _live_is_old_shape:
        _temp_name = "venue_calibration_old_migrating"
        conn.execute(f"ALTER TABLE venue_calibration RENAME TO {_temp_name}")
        _old_tables.append(_temp_name)
    conn.execute(f"CREATE TABLE IF NOT EXISTS venue_calibration ({_VENUE_CAL_NEW_SCHEMA})")
    # SQLite's `ON CONFLICT ... DO UPDATE` upsert clause only works with the
    # VALUES(...) form of INSERT, not INSERT...SELECT (confirmed by testing —
    # `INSERT INTO t SELECT ... FROM src ON CONFLICT ... DO UPDATE` is a
    # syntax error even though `INSERT INTO t VALUES (...) ON CONFLICT ...`
    # is fine) — so fetch old rows into Python first, then upsert one at a
    # time with the VALUES form, which DOES support per-row upsert.
    for _old_table in _old_tables:
        _old_cols = {r[1] for r in conn.execute(f"PRAGMA table_info({_old_table})").fetchall()}
        _league_expr = "league" if "league" in _old_cols else "''"
        _rows = conn.execute(f"""
            SELECT venue_key, {_league_expr}, original_avg, adjusted_avg,
                   last_calibrated, sample_size, avg_projection_gap
            FROM {_old_table}
        """).fetchall()
        for _row in _rows:
            conn.execute("""
                INSERT INTO venue_calibration
                    (venue_key, league, original_avg, adjusted_avg, last_calibrated,
                     sample_size, avg_projection_gap)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(venue_key, league) DO UPDATE SET
                    original_avg       = excluded.original_avg,
                    adjusted_avg       = excluded.adjusted_avg,
                    last_calibrated    = excluded.last_calibrated,
                    sample_size        = excluded.sample_size,
                    avg_projection_gap = excluded.avg_projection_gap
                -- last_calibrated can be NULL (never-calibrated row); a bare
                -- `>` comparison against NULL is never true in either
                -- direction in SQL, which would silently block a real value
                -- from ever overwriting a NULL one. COALESCE to '' so any
                -- real timestamp outranks a NULL/missing one.
                WHERE COALESCE(excluded.last_calibrated, '') > COALESCE(venue_calibration.last_calibrated, '')
            """, _row)
        conn.execute(f"DROP TABLE {_old_table}")
    conn.commit()


def init_db():
    """Create all tables if they don't exist."""
    conn = _get_conn()
    _migrate_venue_calibration(conn)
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

        CREATE TABLE IF NOT EXISTS discovered_patterns (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            variables       TEXT NOT NULL,   -- JSON list of variable names
            win_rate        REAL,
            sample_size     INTEGER,
            discovered_at   TEXT,
            active          INTEGER DEFAULT 1
        );
    """)
    conn.execute(f"CREATE TABLE IF NOT EXISTS venue_calibration ({_VENUE_CAL_NEW_SCHEMA})")
    conn.commit()
    # Migration guard — additive column, safe to run on every startup
    for _col, _defn in [("closing_odds", "REAL"), ("closing_odds_captured_at", "TEXT")]:
        try:
            conn.execute(f"ALTER TABLE trades ADD COLUMN {_col} {_defn}")
            conn.commit()
        except sqlite3.OperationalError:
            pass  # column already exists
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
    with _lock:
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
    with _lock:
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


def get_open_positions() -> List[dict]:
    """Every trade not yet resolved (outcome IS NULL) — the single
    authoritative view of "what do we currently have at risk", grouped by
    match_id by the caller (see models/portfolio_engine.py). This is the
    canonical source dashboard/app.py, live_trader.py, and any future risk
    code should all read from instead of maintaining separate, divergent
    views of current exposure.
    """
    init_db()
    conn = _get_conn()
    rows = conn.execute("SELECT * FROM trades WHERE outcome IS NULL").fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        d["trigger_variables"] = json.loads(d.get("trigger_variables") or "[]")
        d["absent_players"] = json.loads(d.get("absent_players") or "[]")
        result.append(d)
    return result


def get_session_stats() -> dict:
    """
    Returns today's settled P&L and a list of recent trade outcomes for the
    circuit-breaker in models.risk_engine.check_circuit_breaker().

    recent_outcomes: list[bool] (True=WIN, False=LOSS), newest last, capped
                     at the last 20 WIN/LOSS-settled trades. VOID (rained
                     off / no result) trades carry no signal about model
                     quality and are excluded entirely rather than counted
                     as a loss — a run of voided matches during a
                     monsoon-affected season shouldn't trip the
                     consecutive-losses halt the same way real losses would.
    daily_pnl:       sum of actual_pnl for trades settled today (UTC).
    """
    from datetime import datetime, timezone
    init_db()
    conn = _get_conn()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    rows = conn.execute(
        "SELECT outcome, actual_pnl FROM trades WHERE outcome IN ('WIN', 'LOSS') "
        "ORDER BY id DESC LIMIT 20"
    ).fetchall()
    daily_rows = conn.execute(
        "SELECT actual_pnl FROM trades "
        "WHERE outcome IS NOT NULL AND timestamp LIKE ?",
        (f"{today}%",),
    ).fetchall()
    conn.close()

    recent_outcomes = []
    for r in reversed(rows):   # oldest → newest
        outcome = (r["outcome"] or "").upper()
        recent_outcomes.append(outcome == "WIN")

    daily_pnl = sum((r["actual_pnl"] or 0.0) for r in daily_rows)
    return {"daily_pnl": round(daily_pnl, 2), "recent_outcomes": recent_outcomes}


# ─────────────────────────────────────────────────────────────────────────────
# Closing Line Value — measures whether a signal's edge was real, independent
# of whether the specific match it was on happened to win or lose. ROI and
# win-rate are too noisy to judge skill at low trade volume; CLV isn't.
# ─────────────────────────────────────────────────────────────────────────────

def set_closing_odds(match_id: str, batting_team_odds: float, bowling_team_odds: float) -> int:
    """Record the closing line for every still-open trade on this match that
    doesn't have one yet. Picks the side-relevant price per trade — a
    MATCH_WINNER_BACK trade backed the batting team, so its closing
    reference is batting_team_odds; a MATCH_WINNER_LAY trade laid the
    bowling team, so its reference is bowling_team_odds. Different open
    trades on the same match can be on different sides, so one universal
    number per match would be wrong for whichever side it didn't match.

    Safe to call on every poll while a match is live — the WHERE clause
    makes it a no-op after the first successful write per trade, so callers
    don't need to track "have I already captured this" themselves.
    live_trader.py only ever sees matches that are already live (pre-match
    fixtures aren't in its polling loop at all), so the first live odds
    snapshot it observes for a given match is a reasonable proxy for the
    closing line on any signal placed before the match went live.
    """
    if not match_id:
        return 0
    init_db()
    with _lock:
        conn = _get_conn()
        n = 0
        if batting_team_odds and batting_team_odds > 1.0:
            cursor = conn.execute("""
                UPDATE trades
                SET closing_odds = ?, closing_odds_captured_at = ?
                WHERE match_id = ? AND outcome IS NULL AND closing_odds IS NULL
                AND signal_type = 'MATCH_WINNER_BACK'
            """, (batting_team_odds, datetime.utcnow().isoformat(), match_id))
            n += cursor.rowcount
        if bowling_team_odds and bowling_team_odds > 1.0:
            cursor = conn.execute("""
                UPDATE trades
                SET closing_odds = ?, closing_odds_captured_at = ?
                WHERE match_id = ? AND outcome IS NULL AND closing_odds IS NULL
                AND signal_type = 'MATCH_WINNER_LAY'
            """, (bowling_team_odds, datetime.utcnow().isoformat(), match_id))
            n += cursor.rowcount
        conn.commit()
        conn.close()
    return n


def compute_clv(entry_odds: float, closing_odds: float, direction: str) -> Optional[float]:
    """CLV as a probability-point difference. Positive means the market
    moved toward agreeing with the bet after entry (e.g. backed at 2.20,
    closed at 1.95 -> market now thinks the back side is MORE likely than
    when we entered -> positive CLV for a BACK bet, sign flips for LAY)."""
    if not entry_odds or not closing_odds or entry_odds <= 1.0 or closing_odds <= 1.0:
        return None
    p_entry = 1.0 / entry_odds
    p_close = 1.0 / closing_odds
    clv = p_close - p_entry
    return -clv if direction == "LAY" else clv


