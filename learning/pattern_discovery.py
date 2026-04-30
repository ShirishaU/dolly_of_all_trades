"""
Pattern Discovery Engine — Mechanism 5 (activates after 1000+ trades).
Finds 3-variable combos that win 80%+ together.
Auto-adds new micro-patterns to the signal generator.
"""
import json
from datetime import datetime
from itertools import combinations
from typing import List, Dict

from config import PATTERN_MIN_SAMPLE, PATTERN_WIN_RATE_THRESHOLD
from learning.trade_logger import get_all_completed_trades, _get_conn, init_db

MIN_TRADES = 1000


def _win_rate(trades: list) -> float:
    wins = sum(1 for t in trades if t.get("outcome") == "WIN")
    return wins / len(trades) if trades else 0.0


def discover_patterns() -> Dict[str, list]:
    """
    Search through all 3-variable combinations.
    Any combo winning >= PATTERN_WIN_RATE_THRESHOLD with >= PATTERN_MIN_SAMPLE
    trades is saved as a discovered pattern.
    """
    from learning.trade_logger import get_total_trade_count
    total = get_total_trade_count()
    if total < MIN_TRADES:
        return {
            "status": "insufficient_data",
            "message": f"Need {MIN_TRADES} trades, have {total}",
            "patterns": [],
        }

    init_db()
    trades = get_all_completed_trades()

    # Collect all unique variables
    all_vars = set()
    for t in trades:
        for v in t.get("trigger_variables", []):
            all_vars.add(v)

    new_patterns = []
    conn = _get_conn()

    for combo in combinations(all_vars, 3):
        matching = [t for t in trades if all(v in t.get("trigger_variables", []) for v in combo)]
        if len(matching) < PATTERN_MIN_SAMPLE:
            continue
        wr = _win_rate(matching)
        if wr >= PATTERN_WIN_RATE_THRESHOLD:
            pattern = {
                "variables": list(combo),
                "win_rate": round(wr, 3),
                "sample_size": len(matching),
                "discovered_at": datetime.utcnow().isoformat(),
            }
            new_patterns.append(pattern)
            # Save to DB (avoid duplicates)
            existing = conn.execute(
                "SELECT id FROM discovered_patterns WHERE variables = ?",
                (json.dumps(sorted(combo)),)
            ).fetchone()
            if not existing:
                conn.execute("""
                    INSERT INTO discovered_patterns (variables, win_rate, sample_size, discovered_at)
                    VALUES (?, ?, ?, ?)
                """, (json.dumps(sorted(combo)), wr, len(matching), datetime.utcnow().isoformat()))

    conn.commit()
    conn.close()

    return {
        "status": "complete",
        "new_patterns_found": len(new_patterns),
        "patterns": sorted(new_patterns, key=lambda p: p["win_rate"], reverse=True)[:20],
    }


def get_active_patterns() -> List[dict]:
    """Retrieve all active discovered patterns from DB."""
    init_db()
    conn = _get_conn()
    rows = conn.execute(
        "SELECT variables, win_rate, sample_size, discovered_at FROM discovered_patterns WHERE active = 1"
    ).fetchall()
    conn.close()
    return [
        {
            "variables": json.loads(r[0]),
            "win_rate": r[1],
            "sample_size": r[2],
            "discovered_at": r[3],
        }
        for r in rows
    ]


def check_pattern_match(trigger_variables: List[str]) -> List[dict]:
    """
    Check if current trade triggers any known high-confidence patterns.
    Returns matching patterns.
    """
    patterns = get_active_patterns()
    matches = []
    for p in patterns:
        if all(v in trigger_variables for v in p["variables"]):
            matches.append(p)
    return matches


def print_patterns_report(result: dict):
    print("\n" + "=" * 60)
    print(f"PATTERN DISCOVERY REPORT — {datetime.now().strftime('%Y-%m-%d')}")
    print("=" * 60)
    if result.get("status") != "complete":
        print(f"  {result.get('message', 'Not run')}")
    else:
        print(f"  New patterns found: {result['new_patterns_found']}")
        for p in result.get("patterns", []):
            print(
                f"  [{p['win_rate']:.0%} | n={p['sample_size']:>3}] "
                + " + ".join(p["variables"][:3])
            )
    print("=" * 60)
