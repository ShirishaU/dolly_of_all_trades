"""
Weekly Weight Recalibrator — Mechanism 2.
Runs every Monday at 6 AM. Reviews last 7 days of trades.
Adjusts variable weights up or down based on accuracy.
"""
import json
import sqlite3
from datetime import datetime
from typing import Dict, List

from config import (
    MIN_TRADES_FOR_RECALIBRATION,
    WEIGHT_BOOST_HIGH, WEIGHT_BOOST_MED, WEIGHT_CUT_MILD, WEIGHT_CUT_HARD,
)
from learning.trade_logger import get_trades, _get_conn, init_db


def _get_all_variables_from_trades(trades: List[dict]) -> set:
    variables = set()
    for t in trades:
        for v in t.get("trigger_variables", []):
            variables.add(v)
    return variables


def recalibrate(days: int = 21) -> Dict[str, dict]:
    """
    For each trigger variable seen in recent trades, compute win rate
    and adjust its weight. Returns a report dict.
    """
    init_db()
    trades = get_trades(days=days)
    if not trades:
        # Fall back to 90 days if recent window is empty (e.g. off-season)
        trades = get_trades(days=90)
    if not trades:
        return {"status": "no_trades", "message": f"No completed trades in last {days} days"}

    # Parse JSON trigger variables
    for t in trades:
        if isinstance(t.get("trigger_variables"), str):
            t["trigger_variables"] = json.loads(t["trigger_variables"])

    all_variables = _get_all_variables_from_trades(trades)
    report = {}

    conn = _get_conn()

    for variable in all_variables:
        triggered = [t for t in trades if variable in t.get("trigger_variables", [])]
        if len(triggered) < MIN_TRADES_FOR_RECALIBRATION:
            report[variable] = {
                "trades": len(triggered),
                "status": "insufficient_sample",
                "message": f"Only {len(triggered)} trades — need {MIN_TRADES_FOR_RECALIBRATION}",
            }
            continue

        wins = sum(1 for t in triggered if t.get("outcome") == "WIN")
        accuracy = wins / len(triggered)

        if accuracy > 0.75:
            weight_change = WEIGHT_BOOST_HIGH
            status = "STRENGTHENING ✅"
        elif accuracy > 0.65:
            weight_change = WEIGHT_BOOST_MED
            status = "STABLE ✅"
        elif accuracy > 0.55:
            weight_change = WEIGHT_CUT_MILD
            status = "WEAKENING ⚠️"
        else:
            weight_change = WEIGHT_CUT_HARD
            status = "UNDERPERFORMING ❌ — ALERT"

        # Update DB
        conn.execute("""
            INSERT INTO variable_weights (variable_name, weight, last_updated, total_trades, wins, win_rate)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(variable_name) DO UPDATE SET
                weight       = weight * ?,
                last_updated = ?,
                total_trades = total_trades + ?,
                wins         = wins + ?,
                win_rate     = ?
        """, (
            variable, weight_change, datetime.utcnow().isoformat(),
            len(triggered), wins, accuracy,
            weight_change, datetime.utcnow().isoformat(),
            len(triggered), wins, accuracy,
        ))

        report[variable] = {
            "trades": len(triggered),
            "wins": wins,
            "accuracy": f"{accuracy:.1%}",
            "weight_change": weight_change,
            "status": status,
        }

    conn.commit()
    conn.close()
    return report


def get_variable_weight(variable_name: str) -> float:
    """Fetch current weight for a variable (default 1.0 if not calibrated)."""
    init_db()
    conn = _get_conn()
    row = conn.execute(
        "SELECT weight FROM variable_weights WHERE variable_name = ?", (variable_name,)
    ).fetchone()
    conn.close()
    return row[0] if row else 1.0


def print_recalibration_report(report: dict):
    print("\n" + "=" * 60)
    print(f"WEEKLY RECALIBRATION REPORT — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 60)
    for var, data in report.items():
        if data.get("status") == "insufficient_sample":
            continue
        print(
            f"  {var[:50]:<50} | {data['trades']:>4} trades | "
            f"Win rate: {data['accuracy']:>6} | Weight ×{data['weight_change']} | {data['status']}"
        )
    print("=" * 60)
