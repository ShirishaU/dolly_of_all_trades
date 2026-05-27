"""
Trades Enricher — backfills trades.db with match data from historical_matches.json.

For every outcome we predicted, we have a matching historical_matches record
(for 1274/1311 outcomes, 97%) that contains:
  - first_innings, second_innings (actual scores)
  - pp_runs, pp_wickets (powerplay — #1 most important ML feature)
  - middle_runs/wickets, death_runs/wickets (phase breakdown)
  - venue_key

The join key is match_id — the only reliable key across all three data stores.
(team+date join fails because 1275/1311 outcomes share logged_at = "2026-05-08",
the bulk import date, not the actual match date.)

Join path:
    trades.db.match_id
        ↓ direct
    historical_matches.json[match_id]   → scores, PP, venue

Safe to re-run — only updates NULL or 0-valued fields.

Usage:
    python3 -m learning.trades_enricher          # enrich all, print summary
    python3 -m learning.trades_enricher --report # also show post-enrich stats
"""
import json
import sqlite3
from pathlib import Path

_ROOT       = Path(__file__).parent.parent
_HIST_PATH  = _ROOT / "database" / "historical_matches.json"
_DB_PATH    = _ROOT / "database" / "trades.db"

# ── Night-game heuristics (fill where is_night_game missing) ──────────────────
_NIGHT_GAME_LEAGUES = {
    "IPL":         True,   # 98%+ matches are D/N (7:30 PM IST)
    "PSL":         True,   # evening games throughout
    "ILT20":       True,   # Gulf timezone — all evening
    "SA20":        False,  # mixed day/evening
    "MLC":         True,   # evening US timezone
    "BBL":         True,   # most are evening
    "CPL":         True,   # Caribbean evening
    "T20_BLAST":   False,  # mixed — afternoon and evening
    "THE_HUNDRED": False,  # mixed
    "TNPL":        True,   # evening
}


def _load_historical_map() -> dict:
    """Returns {match_id: match_dict} for fast lookup."""
    if not _HIST_PATH.exists():
        return {}
    raw   = json.loads(_HIST_PATH.read_text())
    mlist = raw.get("matches", []) if isinstance(raw, dict) else raw
    return {str(m["match_id"]): m for m in mlist if m.get("match_id")}


def _get_night_game(match: dict) -> int:
    """Best-effort day/night flag: use stored value, else league heuristic."""
    stored = match.get("is_night_game")
    if stored:
        return 1
    league = match.get("league", "")
    return 1 if _NIGHT_GAME_LEAGUES.get(league, False) else 0


def enrich_trades(verbose: bool = False) -> dict:
    """
    Direct match_id join:
        trades.db.match_id → historical_matches.json[match_id]

    Fills in: first_innings, second_innings, pp_runs/wickets, venue,
    is_night_game, projection_gap, win_margin, middle_runs, death_runs.

    Safe to re-run — only updates NULL or zero-valued fields.
    """
    if not _DB_PATH.exists():
        return {"status": "error", "message": "trades.db not found — run outcomes_bridge first"}

    hist = _load_historical_map()
    if not hist:
        return {"status": "error", "message": "historical_matches.json not found"}

    conn = sqlite3.connect(str(_DB_PATH))
    conn.row_factory = sqlite3.Row
    _ensure_columns(conn)

    # Load all trades that have a match_id
    trades = conn.execute(
        "SELECT id, match_id, projection_mid FROM trades WHERE match_id IS NOT NULL AND match_id != ''"
    ).fetchall()

    enriched        = 0
    no_hist_match   = 0
    no_match_id     = 0

    # Also count trades with no match_id (so we can report the gap)
    total_trades = conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
    trades_with_id = len(trades)
    no_match_id  = total_trades - trades_with_id

    for row in trades:
        trade_id  = row["id"]
        match_id  = str(row["match_id"])
        proj_mid  = row["projection_mid"] or 0

        hist_rec = hist.get(match_id)
        if not hist_rec:
            no_hist_match += 1
            continue

        # Extract enrichment data
        first   = hist_rec.get("first_innings", 0) or 0
        second  = hist_rec.get("second_innings", 0) or 0
        pp_r    = hist_rec.get("pp_runs", 0) or 0
        pp_w    = hist_rec.get("pp_wickets", 0) or 0
        mid_r   = hist_rec.get("middle_runs", 0) or 0
        dth_r   = hist_rec.get("death_runs", 0) or 0
        venue   = hist_rec.get("venue_key", "") or ""
        night   = _get_night_game(hist_rec)
        margin  = abs(first - second) if first > 50 and second > 50 else 0
        proj_gap = (first - proj_mid) if (first > 50 and proj_mid > 0) else None

        conn.execute("""
            UPDATE trades SET
                actual_final_score = CASE WHEN actual_final_score IS NULL OR actual_final_score = 0
                                          THEN ? ELSE actual_final_score END,
                current_score      = CASE WHEN (current_score IS NULL OR current_score = 0) AND ? > 0
                                          THEN ? ELSE current_score END,
                current_wickets    = CASE WHEN (current_wickets IS NULL OR current_wickets = 0) AND ? > 0
                                          THEN ? ELSE current_wickets END,
                current_over       = CASE WHEN (current_over IS NULL OR current_over = 0) AND ? > 0
                                          THEN 6.0 ELSE current_over END,
                venue              = CASE WHEN venue IS NULL OR venue = ''
                                          THEN ? ELSE venue END,
                is_night_game      = CASE WHEN (is_night_game IS NULL OR is_night_game = 0) AND ? > 0
                                          THEN ? ELSE is_night_game END,
                projection_gap     = CASE WHEN projection_gap IS NULL AND ? IS NOT NULL
                                          THEN ? ELSE projection_gap END,
                second_innings     = CASE WHEN second_innings IS NULL OR second_innings = 0
                                          THEN ? ELSE second_innings END,
                win_margin         = CASE WHEN win_margin IS NULL OR win_margin = 0
                                          THEN ? ELSE win_margin END,
                pp_middle_runs     = CASE WHEN pp_middle_runs IS NULL OR pp_middle_runs = 0
                                          THEN ? ELSE pp_middle_runs END,
                pp_death_runs      = CASE WHEN pp_death_runs IS NULL OR pp_death_runs = 0
                                          THEN ? ELSE pp_death_runs END
            WHERE id = ?
        """, (
            first if first > 50 else None,
            pp_r, pp_r,
            pp_w, pp_w,
            pp_r,
            venue,
            night, night,
            proj_gap, proj_gap,
            second if second > 50 else None,
            margin,
            mid_r, dth_r,
            trade_id,
        ))
        enriched += 1

        if verbose and enriched <= 10:
            print(f"  [{trade_id}] match_id={match_id:<8} | {first}/{second} | PP: {pp_r}/{pp_w} | {venue}")

    conn.commit()
    conn.close()

    return {
        "status":           "ok",
        "total_trades":     total_trades,
        "trades_with_id":   trades_with_id,
        "no_match_id":      no_match_id,
        "enriched":         enriched,
        "no_hist_match":    no_hist_match,
    }


def _ensure_columns(conn: sqlite3.Connection):
    """Add enrichment columns to trades table if they don't exist yet."""
    new_cols = [
        ("second_innings",   "INTEGER DEFAULT 0"),
        ("win_margin",       "INTEGER DEFAULT 0"),
        ("pp_middle_runs",   "INTEGER DEFAULT 0"),
        ("pp_death_runs",    "INTEGER DEFAULT 0"),
    ]
    existing = {row[1] for row in conn.execute("PRAGMA table_info(trades)").fetchall()}
    for col, defn in new_cols:
        if col not in existing:
            conn.execute(f"ALTER TABLE trades ADD COLUMN {col} {defn}")
    conn.commit()


def print_enrichment_stats():
    """Show what's now populated in trades.db after enrichment."""
    if not _DB_PATH.exists():
        print("trades.db not found")
        return
    conn = sqlite3.connect(str(_DB_PATH))
    total = conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
    fields = [
        ("match_id",            "match_id IS NOT NULL AND match_id != ''"),
        ("actual_final_score",  "actual_final_score > 0"),
        ("second_innings",      "second_innings > 0"),
        ("pp_runs (curr_score)","current_score > 0"),
        ("pp_wickets (curr_w)", "current_wickets > 0"),
        ("venue_key",           "venue != '' AND venue IS NOT NULL"),
        ("is_night_game",       "is_night_game = 1"),
        ("projection_gap",      "projection_gap IS NOT NULL"),
        ("win_margin",          "win_margin > 0"),
        ("middle_runs",         "pp_middle_runs > 0"),
        ("death_runs",          "pp_death_runs > 0"),
    ]
    print(f"\n  Trades.db enrichment status ({total} trades):")
    print("  " + "-" * 55)
    for name, condition in fields:
        count = conn.execute(f"SELECT COUNT(*) FROM trades WHERE {condition}").fetchone()[0]
        pct   = count / total * 100 if total else 0
        bar   = "█" * int(pct / 5)
        print(f"  {name:<25} {count:>5}/{total}  ({pct:>5.1f}%)  {bar}")
    conn.close()


if __name__ == "__main__":
    import sys
    verbose = "--verbose" in sys.argv

    print("Enriching trades.db from historical_matches.json ...")
    result = enrich_trades(verbose=verbose)
    print(f"\n  Total trades        : {result['total_trades']}")
    print(f"  Trades with match_id: {result['trades_with_id']}")
    print(f"  No match_id         : {result['no_match_id']}  (logged without match_id)")
    print(f"  Enriched            : {result['enriched']}")
    print(f"  No historical data  : {result['no_hist_match']}  (match not in historical_matches.json)")

    if "--report" in sys.argv or True:
        print_enrichment_stats()

        # Re-run calibration to update factors with richer data
        print("\n  Re-running confidence calibration...")
        from learning.confidence_calibrator import run_calibration_report
        run_calibration_report(save_correction=True)
