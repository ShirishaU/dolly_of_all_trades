"""
Daily Learning Report — Mechanism 6.
Generates the 6 AM summary: win rates, weight changes, drift corrections,
ML model version, cumulative P&L.
"""
from datetime import datetime
from typing import Optional

from learning.trade_logger import get_trades, get_all_completed_trades, get_total_trade_count
from learning.recalibrator import recalibrate, print_recalibration_report
from learning.drift_tracker import track_drift, print_drift_report
from learning.ml_projection import get_model_info
from learning.pattern_discovery import get_active_patterns


def generate_daily_report(print_report: bool = True) -> dict:
    today_trades = get_trades(days=1)
    week_trades = get_trades(days=7)
    all_trades = get_all_completed_trades()
    total_count = get_total_trade_count()

    # Yesterday's stats
    y_wins = sum(1 for t in today_trades if t.get("outcome") == "WIN")
    y_total = len(today_trades)
    y_wr = y_wins / y_total if y_total else 0.0
    y_pnl = sum(t.get("actual_pnl", 0) for t in today_trades)
    y_avg_pnl = y_pnl / y_total if y_total else 0.0

    # Weekly
    w_wins = sum(1 for t in week_trades if t.get("outcome") == "WIN")
    w_total = len(week_trades)
    w_wr = w_wins / w_total if w_total else 0.0

    # Cumulative
    total_pnl = sum(t.get("actual_pnl", 0) for t in all_trades)
    total_wins = sum(1 for t in all_trades if t.get("outcome") == "WIN")
    cumulative_wr = total_wins / total_count if total_count else 0.0

    # Best performing variables today
    var_perf: dict = {}
    for t in today_trades:
        for v in t.get("trigger_variables", []):
            if v not in var_perf:
                var_perf[v] = {"wins": 0, "total": 0}
            var_perf[v]["total"] += 1
            if t.get("outcome") == "WIN":
                var_perf[v]["wins"] += 1

    top_vars = sorted(
        [(v, d) for v, d in var_perf.items() if d["total"] >= 2],
        key=lambda x: x[1]["wins"] / x[1]["total"],
        reverse=True,
    )[:5]
    under_vars = sorted(
        [(v, d) for v, d in var_perf.items() if d["total"] >= 2],
        key=lambda x: x[1]["wins"] / x[1]["total"],
    )[:3]

    # ML model info
    ml_info = get_model_info()

    # Active patterns
    patterns = get_active_patterns()

    # Sharpe (simplified: annualised using daily P&L std)
    sharpe = _estimate_sharpe(all_trades)

    report = {
        "generated_at": datetime.now().isoformat(),
        "yesterday": {
            "signals": y_total,
            "win_rate": y_wr,
            "wins": y_wins,
            "total_pnl": round(y_pnl, 2),
            "avg_pnl_per_trade": round(y_avg_pnl, 2),
        },
        "week": {
            "signals": w_total,
            "win_rate": w_wr,
        },
        "cumulative": {
            "total_trades": total_count,
            "win_rate": cumulative_wr,
            "total_pnl": round(total_pnl, 2),
            "sharpe": round(sharpe, 2),
        },
        "top_variables": [(v, d) for v, d in top_vars],
        "underperforming_variables": [(v, d) for v, d in under_vars],
        "ml_model": ml_info,
        "active_patterns": len(patterns),
    }

    if print_report:
        _print_report(report)

    return report


def _estimate_sharpe(all_trades: list) -> float:
    if len(all_trades) < 10:
        return 0.0
    import statistics
    daily: dict = {}
    for t in all_trades:
        day = t.get("timestamp", "")[:10]
        daily.setdefault(day, 0.0)
        daily[day] += t.get("actual_pnl", 0.0)
    pnls = list(daily.values())
    if len(pnls) < 5:
        return 0.0
    mean_pnl = statistics.mean(pnls)
    std_pnl = statistics.stdev(pnls) if len(pnls) > 1 else 1.0
    if std_pnl == 0:
        return 0.0
    return (mean_pnl / std_pnl) * (252 ** 0.5)


def _print_report(r: dict):
    y = r["yesterday"]
    c = r["cumulative"]
    ml = r["ml_model"]
    print("\n" + "=" * 70)
    print(f"  BALLERS ANALYTICS — DAILY LEARNING REPORT | {r['generated_at'][:10]}")
    print("=" * 70)
    print(
        f"  YESTERDAY: {y['signals']} signals | "
        f"Win rate: {y['win_rate']:.0%} ({y['wins']}/{y['signals']}) | "
        f"Avg P&L: {y['avg_pnl_per_trade']:+.0f}/trade"
    )
    if r["top_variables"]:
        top_str = " | ".join(
            f"{v[:30]} {d['wins']}/{d['total']}" for v, d in r["top_variables"][:3]
        )
        print(f"  TOP VARIABLES: {top_str}")
    if r["underperforming_variables"]:
        under_str = " | ".join(
            f"{v[:30]} {d['wins']}/{d['total']} ❌" for v, d in r["underperforming_variables"][:2]
        )
        print(f"  UNDERPERFORMING: {under_str}")
    print(
        f"  ML MODEL: {ml.get('status', 'N/A')} | "
        f"R²={ml.get('r2', 'N/A')} | trained {ml.get('trained_at', 'N/A')}"
    )
    print(
        f"  CUMULATIVE: {c['total_trades']} trades | "
        f"{c['win_rate']:.1%} win rate | "
        f"Total P&L: {c['total_pnl']:+.0f} | "
        f"Sharpe: {c['sharpe']:.2f}"
    )
    print(f"  ACTIVE PATTERNS: {r['active_patterns']} discovered patterns in use")
    print("=" * 70)
