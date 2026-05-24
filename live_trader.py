"""
Live trading loop — polls every 30 seconds, runs projection + signal scan
on every live T20 match, prints actionable signals.

Usage:
    # Terminal 1 — start the cricket data server:
    cd ~/PyCharmMiscProject/cricbuzz-live-master && npm start

    # Terminal 2 — start the trading loop:
    python3 live_trader.py
"""
import re
import time
from datetime import datetime
from pathlib import Path

# Load .env from project root
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent / ".env")
except ImportError:
    pass

from data.cricket_client import (
    get_live_matches, get_match_score, is_server_running,
    to_match_data, POLL_INTERVAL, LiveMatchInfo,
)
from data.weather_client import fetch_weather, WEATHER_SENSITIVE_LEAGUES
from data.lotus7book_client import odds_for_match
from models.projection_engine import calculate_projection
from models.signal_generator import scan_all_signals
from models.risk_engine import calculate_stake, get_league_multiplier
from learning.trade_logger import init_db, log_trade
from learning.drift_tracker import load_venue_calibrations, calibrate_venues_from_history
from learning.ml_projection import get_model_info
from learning.pattern_discovery import get_active_patterns
from dashboard.state import update as state_update, push_match, push_signal
from learning.backtester import record_match
from live_hedger import process_hedge_for_match

BANKROLL = 100_000   # set your real bankroll in INR here
TRADEABLE_LEAGUES = {"IPL", "PSL", "T20_BLAST", "THE_HUNDRED", "CPL", "ILT20", "SA20", "BBL"}


def print_header():
    print("\n" + "=" * 70)
    print(f"  BALLERS ANALYTICS — LIVE TRADER  |  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)


def process_match(info: LiveMatchInfo):
    """Run projection + signals on one live match."""
    if info.league not in TRADEABLE_LEAGUES:
        return

    print(f"\n  [{info.league}] {info.title}")
    print(f"  Score: {info.live_score}  |  RR: {info.run_rate:.2f}  |  {info.update_text}")
    print(f"  Batters: {info.batter1_name} {info.batter1_runs}({info.batter1_balls}) SR:{info.batter1_sr:.0f}  "
          f"{info.batter2_name} {info.batter2_runs}({info.batter2_balls}) SR:{info.batter2_sr:.0f}")
    print(f"  Bowling: {info.bowler1_name} {info.bowler1_overs}ov {info.bowler1_runs}r "
          f"{info.bowler1_wickets}w Eco:{info.bowler1_economy:.1f}")

    # Auto-fetch live weather for weather-sensitive leagues
    cloud_cover, wind_kmh = 0.0, 0.0
    if info.league in WEATHER_SENSITIVE_LEAGUES:
        reading = fetch_weather(info.venue_key)
        if reading:
            cloud_cover = reading.cloud_cover
            wind_kmh = reading.wind_kmh
            print(f"  Weather: {reading}")

    # Build MatchData
    match = to_match_data(info)
    match.weather_cloud_cover = cloud_cover
    match.weather_wind_kmh = wind_kmh

    # Run projection
    projection = calculate_projection(match)
    print(f"\n  {projection}")

    # Run live hedger — YES/NO calls on the innings total line
    if not info.innings_complete and info.current_over < 20.0:
        try:
            process_hedge_for_match(info, projection)
        except Exception as _he:
            print(f"  [HEDGE ERR] {_he}")

    # Fetch live exchange odds (falls back to neutral defaults if unavailable)
    live_odds = odds_for_match(info.title, info.batting_team)
    innings_line = live_odds.get("innings_line_from_market") or projection.midpoint
    odds_source = live_odds.get("source", "default")
    print(f"  Odds source: {odds_source}"
          + (f" · {live_odds.get('market_name', '')}" if odds_source != "default" else "")
          + f"  |  bat={live_odds['batting_team_odds']:.2f}  bowl={live_odds['bowling_team_odds']:.2f}"
          + f"  yes={live_odds['yes_price']:.2f}  no={live_odds['no_price']:.2f}")

    # Scan for signals
    signals = scan_all_signals(
        match,
        innings_line=innings_line,
        yes_price=live_odds["yes_price"],
        no_price=live_odds["no_price"],
        batting_team_odds=live_odds["batting_team_odds"],
        bowling_team_odds=live_odds["bowling_team_odds"],
        batters_at_crease=[info.batter1_name, info.batter2_name],
        bowlers_bowling=[info.bowler1_name, info.bowler2_name],
    )

    # Record this match ID so backtest can use it later
    _slug = re.sub(r'[^a-z0-9]+', '-', info.title.lower()).strip('-')
    record_match(info.match_id, _slug, info.title, info.league)

    # Push match state to dashboard
    match_state = {
        "match_id": info.match_id,
        "title": info.title,
        "league": info.league,
        "live_score": info.live_score,
        "run_rate": info.run_rate,
        "update_text": info.update_text,
        "batting_team": info.batting_team,
        "bowling_team": info.bowling_team,
        "venue": info.venue_key,
        "current_over": info.current_over,
        "current_score": info.current_score,
        "current_wickets": info.current_wickets,
        "batter1": {"name": info.batter1_name, "runs": info.batter1_runs, "balls": info.batter1_balls, "sr": info.batter1_sr},
        "batter2": {"name": info.batter2_name, "runs": info.batter2_runs, "balls": info.batter2_balls, "sr": info.batter2_sr},
        "bowler1": {"name": info.bowler1_name, "overs": info.bowler1_overs, "runs": info.bowler1_runs, "wickets": info.bowler1_wickets, "economy": info.bowler1_economy},
        "projection": {"low": projection.low, "mid": projection.midpoint, "high": projection.high},
        "weather": {"cloud_cover": cloud_cover, "wind_kmh": wind_kmh},
        "signals": [
            {
                "signal_type": s.signal_type,
                "direction": s.direction,
                "market": s.market,
                "line": s.line,
                "edge_pct": s.edge_pct,
                "confidence": s.confidence,
                "reasoning": s.reasoning if hasattr(s, "reasoning") else "",
            }
            for s in signals
        ],
        "exchange_odds": {
            "source": live_odds.get("source", "default"),
            "market_name": live_odds.get("market_name", ""),
            "batting_team_odds": live_odds["batting_team_odds"],
            "bowling_team_odds": live_odds["bowling_team_odds"],
            "yes_price": live_odds["yes_price"],
            "no_price": live_odds["no_price"],
            "innings_line": innings_line,
        },
    }
    push_match(match_state)

    if signals:
        print(f"\n  {'─' * 50}")
        print(f"  *** {len(signals)} SIGNAL(S) GENERATED ***")
        for s in signals:
            print(f"\n  {s}")
            stake = calculate_stake(s, BANKROLL, get_league_multiplier(info.league))
            if stake:
                print(f"  Recommended stake: ₹{stake.stake_amount:,.0f} "
                      f"({stake.stake_pct_bankroll:.1f}% bankroll)")
            # Push signal to dashboard state
            push_signal({
                "match_id": info.match_id,
                "match_title": info.title,
                "league": info.league,
                "signal_type": s.signal_type,
                "direction": s.direction,
                "market": s.market,
                "line": s.line,
                "edge_pct": s.edge_pct,
                "confidence": s.confidence,
                "stake": stake.stake_amount if stake else 0,
                "stake_pct": stake.stake_pct_bankroll if stake else 0,
                "timestamp": datetime.now().isoformat(),
            })
            # Log to database
            log_trade(
                league=info.league,
                venue=info.venue_key,
                batting_team=info.batting_team,
                bowling_team=info.bowling_team,
                signal_type=s.signal_type,
                direction=s.direction,
                market=s.market,
                line=s.line or 0,
                odds=s.line or 2.0,
                stake=stake.stake_amount if stake else 0,
                edge_pct=s.edge_pct,
                confidence=s.confidence,
                trigger_variables=s.trigger_variables,
                projection_low=projection.low,
                projection_high=projection.high,
                projection_mid=projection.midpoint,
                is_night_game=match.is_night_game,
                weather_cloud_cover=cloud_cover,
                batting_team_bss=match.batting_team_bss,
                current_over=info.current_over,
                current_score=info.current_score,
                current_wickets=info.current_wickets,
            )
            print(f"  [logged to database]")
        print(f"  {'─' * 50}")
    else:
        print(f"  No edge found vs current market line ({innings_line:.0f})")


def _sync_learning_state():
    """Push ML model info and active pattern count to dashboard state."""
    try:
        ml_info  = get_model_info()
        patterns = get_active_patterns()
        state_update({"ml_model": ml_info, "active_patterns": len(patterns)})
    except Exception as _e:
        print(f"  [learning state sync] {_e}")


def run():
    print_header()
    print(f"\n  Bankroll: ₹{BANKROLL:,.0f}  |  Poll interval: {POLL_INTERVAL}s")

    init_db()
    calibrate_venues_from_history()
    load_venue_calibrations()
    _sync_learning_state()   # push ML + pattern status to dashboard on startup

    seen_match_ids = set()
    poll_count = 0

    # Wait for cricket server — keep retrying so the container stays alive
    print("  Waiting for cricket data server...")
    while not is_server_running():
        print(f"  Cricket server not ready — retrying in {POLL_INTERVAL}s...")
        state_update({"cricket_server": False})
        time.sleep(POLL_INTERVAL)

    print("  ✅ Cricket data server is running")
    state_update({"cricket_server": True, "live_trader": True})

    while True:
        poll_count += 1
        now = datetime.now().strftime("%H:%M:%S")

        live = get_live_matches()

        # Keep learning-layer status fresh in the dashboard (every 10 polls ≈ 5 min)
        if poll_count % 10 == 0:
            _sync_learning_state()

        if not live:
            print(f"  [{now}] No live matches — waiting {POLL_INTERVAL}s...")
            state_update({"poll_count": poll_count, "live_matches": []})
        else:
            print(f"\n  [{now}] {len(live)} live match(es) found")
            state_update({"poll_count": poll_count})
            for match_stub in live:
                match_id = str(match_stub.get("matchId") or match_stub.get("id") or "")
                if not match_id:
                    continue

                info = get_match_score(match_id)
                if info:
                    process_match(info)
                    seen_match_ids.add(match_id)

        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    run()
