"""
Ballers Analytics — Global Cricket Prediction Model
System status runner. Shows real data only — no demos.

Usage:
    python main.py          # show system status + learning state
    python main.py --live   # start the live trading loop
"""
import sys

from data.venues import VENUE_DATABASE
from data.players import PLAYER_DATABASE
from learning.trade_logger import init_db
from learning.recalibrator import recalibrate, print_recalibration_report
from learning.drift_tracker import load_venue_calibrations, calibrate_venues_from_history
from learning.ml_projection import get_model_info
from learning.daily_report import generate_daily_report


def divider(title: str):
    print(f"\n{'─' * 70}")
    print(f"  {title}")
    print('─' * 70)


def show_database_summary():
    divider("DATABASE SUMMARY")
    print(f"\n  Total venues loaded: {len(VENUE_DATABASE)}")
    leagues = {}
    for v in VENUE_DATABASE.values():
        leagues.setdefault(v.league, []).append(v.name)
    for league, venues in sorted(leagues.items()):
        print(f"    {league:<15} {len(venues):>3} venues")

    print(f"\n  Total players loaded: {len(PLAYER_DATABASE)}")
    roles = {}
    for p in PLAYER_DATABASE.values():
        roles.setdefault(p.tier, 0)
        roles[p.tier] += 1
    for tier, count in sorted(roles.items()):
        print(f"    {tier:<20} {count:>3} players")


def show_learning_status():
    divider("SELF-LEARNING SYSTEM STATUS")
    init_db()
    from learning.trade_logger import get_total_trade_count
    total = get_total_trade_count()
    print(f"\n  Total trades logged: {total}")
    print(f"  Weekly recalibrator: {'ACTIVE' if total >= 10 else 'WAITING (need 10+ trades)'}")
    print(f"  ML layer:            {'ACTIVE' if total >= 500 else f'WAITING (need {500 - total} more trades)'}")
    print(f"  Pattern discovery:   {'ACTIVE' if total >= 1000 else f'WAITING (need {1000 - total} more trades)'}")
    ml = get_model_info()
    print(f"  ML model:            {ml.get('status')} | R²={ml.get('r2', 'N/A')}")


def main():
    calibrate_venues_from_history()   # auto-set venue avgs from 2026 match data
    load_venue_calibrations()          # then apply any manual trade-log corrections on top

    print("\n" + "=" * 70)
    print("  BALLERS ANALYTICS — Global Cricket Prediction Model v2.0")
    print("  All major T20 leagues | Dynamic hedging | Self-learning")
    print("=" * 70)

    show_database_summary()
    show_learning_status()

    if "--live" in sys.argv:
        from live_trader import run_live
        run_live()
        return

    from learning.trade_logger import get_total_trade_count
    total = get_total_trade_count()
    if total >= 10:
        divider("SELF-LEARNING: Recalibration")
        report = recalibrate(days=30)
        print_recalibration_report(report)

        divider("SELF-LEARNING: Daily Report")
        generate_daily_report(print_report=True)
    else:
        print(f"\n  No real trade data yet. Start the live trader to begin accumulating.")
        print(f"  Dashboard: http://localhost:5050")


if __name__ == "__main__":
    main()
