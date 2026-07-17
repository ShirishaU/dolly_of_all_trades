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
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# Force line-buffered stdout/stderr regardless of how this is launched.
# CPython fully block-buffers stdout when it's redirected to a file (not a
# TTY) — every print() sat in an in-memory buffer for hours with nothing
# reaching logs/trader.log, a real blind spot on a live-trading loop (if
# something broke, nobody watching the log would see it until the buffer
# happened to flush). start.sh's launch command is also fixed to pass -u,
# but reconfiguring here too means this holds even when run directly.
try:
    sys.stdout.reconfigure(line_buffering=True)
    sys.stderr.reconfigure(line_buffering=True)
except Exception:
    pass  # Python <3.7 or non-standard stdout — best effort only

# Load .env from project root
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent / ".env")
except ImportError:
    pass

from config import LEAGUE_REGISTRY
from data.cricket_client import (
    get_live_matches, get_match_score, is_server_running,
    to_match_data, POLL_INTERVAL, LiveMatchInfo, parse_toss_from_update, toss_confirmed,
)
from data.weather_client import fetch_weather, WEATHER_SENSITIVE_LEAGUES
from data.odds_aggregator import aggregate_odds
from data.news_monitor import scan_match_for_alerts, clear_match_cache
from models.projection_engine import calculate_projection
from models.market_pricer import compute_market_sheet
from models.live_repricer import DynamicRepricer
from models.monte_carlo import simulate as mc_simulate
from models.microstructure import MicrostructureTracker
from models.signal_generator import scan_all_signals
from models.risk_engine import (
    calculate_stake, get_league_multiplier, check_circuit_breaker,
    evaluate_open_positions,
)
from models.odds_movement import OddsMovementForecaster
from models.league_reliability import get_league_reliability
from models.portfolio_engine import adjust_stake_for_correlation
from learning.trade_logger import (
    init_db, log_trade, set_closing_odds, get_session_stats, get_open_positions,
)
from learning.drift_tracker import load_venue_calibrations, calibrate_venues_from_history
from learning.ml_projection import get_model_info
from learning.pattern_discovery import get_active_patterns
from dashboard.state import update as state_update, push_match, push_signal
from learning.backtester import record_match
from live_hedger import process_hedge_for_match

BANKROLL = 100_000   # set your real bankroll in INR here

# Circuit-breaker session state — reset each time run() is called, and again
# on every UTC day rollover (see the poll loop in run()). Without the
# rollover reset, a process left running past UTC midnight keeps measuring
# "daily loss" against a stale start-of-day anchor forever — silently
# changing what the 10%-daily-loss gate actually protects against, since
# get_session_stats()'s daily_pnl itself IS freshly scoped to "today" on
# every call but this anchor wasn't.
_cb_session: dict = {
    "start_bankroll": BANKROLL,
    "high_bankroll":  BANKROLL,
    "anchor_day":     "",
}
_repricer        = DynamicRepricer()
_microstructure  = MicrostructureTracker()
_odds_forecaster = OddsMovementForecaster()
# Derived from config.LEAGUE_REGISTRY's "tradeable" flag — seeded to match this
# set's pre-refactor membership exactly, so this is a pure consolidation, not a
# trading-behavior change. Opening a new league to trading is now a one-line
# edit to its registry entry instead of a hand-maintained set here.
TRADEABLE_LEAGUES = {lg for lg, cfg in LEAGUE_REGISTRY.items() if cfg["tradeable"]}


def _reset_cb_session_anchors_if_new_day() -> None:
    """(Re)anchor the circuit breaker's start-of-day/session-high bankroll
    whenever the UTC calendar day changes from the last time this ran.
    get_session_stats()'s daily_pnl is always scoped to "today", so without
    this the anchor drifts stale the moment a long-running process crosses
    UTC midnight."""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if _cb_session["anchor_day"] == today:
        return
    stats = get_session_stats()
    _cb_session["start_bankroll"] = BANKROLL + stats["daily_pnl"]
    _cb_session["high_bankroll"]  = _cb_session["start_bankroll"]
    _cb_session["anchor_day"]     = today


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

    # Toss must be positively confirmed before any advice (hedge call or
    # signal) is generated for this match — see cricket_client.toss_confirmed().
    toss_ok = toss_confirmed(info)
    if not toss_ok:
        print(f"  [TOSS GATE] Toss/batting side not yet confirmed — holding all calls for this match.")

    # ── News / injury monitor (Item 13) ──────────────────────────────────────
    news_alerts = scan_match_for_alerts(info.match_id, info.update_text)
    for alert in news_alerts:
        print(f"  [NEWS] {alert}")
        if alert.alert_type in ("INJURY", "ABSENT", "RETIRED_HURT") and alert.player_name:
            if alert.player_name not in match.absent_players:
                match.absent_players = list(match.absent_players) + [alert.player_name]

    # Run projection
    projection = calculate_projection(match)

    # ── Dynamic repricing (Item 9) ────────────────────────────────────────────
    # Track win-prob trajectory across polls; apply a small velocity-based nudge
    # and penalise confidence when the match is highly volatile.
    repr_out = _repricer.update(
        info.match_id, info.current_over, projection.batting_team_win_prob
    )
    if repr_out.adjusted_win_prob != repr_out.raw_win_prob:
        projection.batting_team_win_prob = repr_out.adjusted_win_prob
    if repr_out.confidence_penalty > 0.0:
        projection.confidence = max(0.0, projection.confidence - repr_out.confidence_penalty)
    for note in repr_out.notes:
        print(f"  [REPRICER] {note}")

    print(f"\n  {projection}")

    # ── Monte Carlo simulation (Item 11) ─────────────────────────────────────
    try:
        mc_result = mc_simulate(
            projection,
            current_over    = info.current_over,
            current_score   = info.current_score,
            current_wickets = info.current_wickets,
            n_sims          = 1000,
        )
        print(f"  {mc_result.summary()}")
    except Exception as _mce:
        mc_result = None

    # ── O/U schedule (Item 10) ────────────────────────────────────────────────
    # Build full innings-total probability distribution at 5-run intervals.
    try:
        _market_sheet = compute_market_sheet(projection)
        _ou_raw = _market_sheet.generate_ou_schedule(step=5.0)
        ou_schedule = {
            str(k): {
                "yes_prob": v["yes_prob"],
                "no_prob":  v["no_prob"],
                "fair_yes": v["fair_yes"],
                "fair_no":  v["fair_no"],
            }
            for k, v in _ou_raw.items()
        }
    except Exception as _oe:
        ou_schedule = {}

    # Run live hedger — YES/NO calls on the innings total line.
    # Deliberately NOT gated on `not info.innings_complete` /
    # `current_over < 20.0` here: process_hedge_for_match's own first check
    # already handles both "still in progress" (falls through to normal
    # bet-evaluation logic) and "complete" (settles any open book and
    # returns None) correctly. Pre-filtering innings_complete out at the
    # CALLER meant a match that goes all-out never got a settlement call at
    # all — its hedge book (real bets a human placed on this system's
    # recommendations) just silently leaked with no final P&L ever computed
    # or logged. `current_over > 0` is kept — a genuinely not-yet-started
    # match has no book to settle and no meaningful state to evaluate.
    if toss_ok and info.current_over > 0:
        try:
            process_hedge_for_match(info, projection)
        except Exception as _he:
            print(f"  [HEDGE ERR] {_he}")

    # Fetch live exchange odds — multi-source with quality scoring (Item 14)
    live_odds   = aggregate_odds(info.title, info.batting_team, league=info.league)
    innings_line = live_odds.get("innings_line_from_market") or projection.midpoint
    odds_source  = live_odds.get("source", "default")
    odds_quality = live_odds.get("odds_quality", "DEFAULT")
    match.context["edge_threshold_mult"] = live_odds.get("edge_threshold_mult", 2.0)
    print(f"  Odds source: {odds_source} [{odds_quality}]"
          + (f" · {live_odds.get('market_name', '')}" if odds_source != "default" else "")
          + f"  |  bat={live_odds['batting_team_odds']:.2f}  bowl={live_odds['bowling_team_odds']:.2f}"
          + f"  yes={live_odds['yes_price']:.2f}  no={live_odds['no_price']:.2f}"
          + (f"  (edge×{live_odds['edge_threshold_mult']:.1f})" if live_odds.get("edge_threshold_mult", 1.0) > 1.0 else ""))

    # ── Market microstructure (Item 12) ──────────────────────────────────────
    ms_signal = _microstructure.update(
        info.match_id,
        live_odds["batting_team_odds"],
        live_odds["bowling_team_odds"],
        odds_source,
    )
    for note in ms_signal.notes:
        print(f"  [MARKET] {note}")

    # CLV capture: this is the first live odds snapshot we see for this match
    # (pre-match fixtures aren't in this loop at all), so it's a reasonable
    # proxy for the closing line on any MATCH_WINNER signal placed earlier.
    # No-ops after the first successful write per trade — safe every poll.
    if odds_source != "default":
        set_closing_odds(info.match_id, live_odds["batting_team_odds"], live_odds["bowling_team_odds"])

    # ── Odds Movement Model (Item 18) ─────────────────────────────────────────
    if odds_source != "default":
        _odds_forecaster.update(info.match_id, live_odds["batting_team_odds"])
    odds_fc = _odds_forecaster.forecast(info.match_id, minutes_ahead=10.0)
    if odds_fc:
        print(f"  [ODDS TREND] {odds_fc.direction}  vel={odds_fc.velocity_pp_per_min:+.2f}pp/min"
              f"  → predicted {odds_fc.predicted_bat_odds:.2f} in 10min"
              f"  (conf={odds_fc.confidence:.0%})")

    # ── Reduce / Exit evaluation (Item 17) ────────────────────────────────────
    open_pos = get_open_positions()
    match_open = [p for p in open_pos if p.get("match_id") == info.match_id]
    if match_open:
        exit_recs = evaluate_open_positions(
            match_open,
            {info.match_id: live_odds},
        )
        for rec in exit_recs:
            print(f"  [EXIT SIGNAL] {rec.action} trade#{rec.trade_id}: {rec.reasoning}")

    # Scan for signals — withheld entirely until toss_ok (see cricket_client.toss_confirmed)
    signals = scan_all_signals(
        match,
        innings_line=innings_line,
        yes_price=live_odds["yes_price"],
        no_price=live_odds["no_price"],
        batting_team_odds=live_odds["batting_team_odds"],
        bowling_team_odds=live_odds["bowling_team_odds"],
        batters_at_crease=[info.batter1_name, info.batter2_name],
        bowlers_bowling=[info.bowler1_name, info.bowler2_name],
        projection=projection,
    ) if toss_ok else []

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
        "ou_schedule": ou_schedule,
        "repricer": {
            "momentum":           repr_out.momentum_label,
            "velocity":           repr_out.velocity,
            "adjusted_win_prob":  repr_out.adjusted_win_prob,
            "raw_win_prob":       repr_out.raw_win_prob,
            "confidence_penalty": repr_out.confidence_penalty,
        },
        "simulation": mc_result.to_dict() if mc_result is not None else {},
        "microstructure": ms_signal.to_dict(),
        "weather": {"cloud_cover": cloud_cover, "wind_kmh": wind_kmh},
        "signals": [
            {
                "signal_type": s.signal_type,
                "direction": s.direction,
                "market": s.market,
                "line": s.line,
                "price": s.price,
                "edge_pct": s.edge_pct,
                "confidence": s.confidence,
                "reasoning": s.recommended_action,
            }
            for s in signals
        ],
        "exchange_odds": {
            "source":           live_odds.get("source", "default"),
            "market_name":      live_odds.get("market_name", ""),
            "batting_team_odds": live_odds["batting_team_odds"],
            "bowling_team_odds": live_odds["bowling_team_odds"],
            "yes_price":        live_odds["yes_price"],
            "no_price":         live_odds["no_price"],
            "innings_line":     innings_line,
            "odds_quality":     odds_quality,
            "odds_age_seconds": live_odds.get("odds_age_seconds", None),
            "edge_threshold_mult": live_odds.get("edge_threshold_mult", 2.0),
        },
        "news_alerts": [
            {"type": a.alert_type, "severity": a.severity,
             "player": a.player_name, "snippet": a.snippet, "source": a.source}
            for a in news_alerts
        ],
        "odds_movement": odds_fc.to_dict() if odds_fc else None,
    }
    push_match(match_state)

    if signals:
        # ── Circuit-breaker guard ─────────────────────────────────────────────
        stats = get_session_stats()
        current_br = BANKROLL + stats["daily_pnl"]
        _cb_session["high_bankroll"] = max(_cb_session["high_bankroll"], current_br)
        cb = check_circuit_breaker(
            current_bankroll=current_br,
            start_of_day_bankroll=_cb_session["start_bankroll"],
            session_high_bankroll=_cb_session["high_bankroll"],
            recent_outcomes=stats["recent_outcomes"],
        )
        if cb.triggered:
            print(f"\n  [CIRCUIT BREAKER] {cb.reason}")
            print(f"  Daily loss: {cb.daily_loss_pct:.1%}  "
                  f"Drawdown: {cb.drawdown_pct:.1%}  "
                  f"Consec losses: {cb.consecutive_losses}")
            return   # skip all signal processing this poll

        print(f"\n  {'─' * 50}")
        print(f"  *** {len(signals)} SIGNAL(S) GENERATED ***")
        for s in signals:
            print(f"\n  {s}")
            league_mult = get_league_multiplier(info.league, get_league_reliability(info.league))
            stake = calculate_stake(s, BANKROLL, league_mult)
            if stake:
                # Kelly above sizes this signal as if it were independent —
                # cap combined exposure if this match already has open
                # positions from another signal/hedge (see portfolio_engine).
                corr = adjust_stake_for_correlation(
                    stake.stake_amount, stake.stake_pct_bankroll, info.match_id, BANKROLL,
                )
                stake.stake_amount = corr["stake_amount"]
                stake.stake_pct_bankroll = corr["stake_pct_bankroll"]
                print(f"  Recommended stake: ₹{stake.stake_amount:,.0f} "
                      f"({stake.stake_pct_bankroll:.1f}% bankroll)")
                if corr["adjusted"]:
                    print(f"  [PORTFOLIO] {corr['reasoning']}")
            # Push signal to dashboard state
            push_signal({
                "match_id": info.match_id,
                "match_title": info.title,
                "league": info.league,
                "signal_type": s.signal_type,
                "direction": s.direction,
                "market": s.market,
                "line": s.line,
                "price": s.price,
                "edge_pct": s.edge_pct,
                "confidence": s.confidence,
                "stake": stake.stake_amount if stake else 0,
                "stake_pct": stake.stake_pct_bankroll if stake else 0,
                "timestamp": datetime.now().isoformat(),
            })
            # Log to database — only for signals that actually cleared the
            # staking threshold. get_open_positions() treats every row here
            # as a real open position; a stake=0 row for a signal we decided
            # NOT to act on isn't a position, it's noise that inflates
            # position counts fed to circuit-breaker/correlation logic.
            if stake:
                log_trade(
                    match_id=info.match_id,
                    league=info.league,
                    venue=info.venue_key,
                    batting_team=info.batting_team,
                    bowling_team=info.bowling_team,
                    signal_type=s.signal_type,
                    direction=s.direction,
                    market=s.market,
                    line=s.line or 0,
                    odds=s.price or s.line or 2.0,
                    stake=stake.stake_amount,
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
            else:
                print(f"  [not logged — edge {s.edge_pct:.1%} below staking threshold]")
        print(f"  {'─' * 50}")
    elif not toss_ok:
        pass  # already printed the [TOSS GATE] message above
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

    # Initialise circuit-breaker session anchors from today's settled P&L
    _reset_cb_session_anchors_if_new_day()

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
        # Whole-iteration safety net. Without this, ANY uncaught exception
        # anywhere below (a malformed API response, an unexpected data shape,
        # anything) kills this while-loop and the process exits — entrypoint.sh
        # starts this once in the background with no supervisor/restart, so a
        # single bad poll permanently freezes poll_count/last_updated in
        # dashboard/state.py forever, with nothing else in the system flagging
        # it. Confirmed this exact failure mode live in production (2026-07-16):
        # poll_count stuck for 4+ hours while the Flask app's own match-tracking
        # kept working fine, making it look like the whole system had silently
        # died. Same "log and keep running" pattern already used for the
        # per-match cleanup loop just below — extended here to the rest of the
        # iteration so nothing in a single poll cycle can take the process down.
        try:
            poll_count += 1
            now = datetime.now().strftime("%H:%M:%S")
            _reset_cb_session_anchors_if_new_day()

            live = get_live_matches()
            current_live_ids = {
                str(m.get("matchId") or m.get("id") or "") for m in live
            } - {""}

            # Purge per-match tracker state for matches that dropped off the live
            # list since the last poll (finished / no longer live). Without this,
            # _odds_forecaster/_repricer/_microstructure/news_monitor's caches
            # each grow by match_id forever for the life of this process — none
            # of their .clear()/.clear_match() methods had a caller anywhere.
            # seen_match_ids existed for exactly this diff but was never read.
            for _done_id in (seen_match_ids - current_live_ids):
                try:
                    _odds_forecaster.clear(_done_id)
                    _repricer.clear_match(_done_id)
                    _microstructure.clear_match(_done_id)
                    clear_match_cache(_done_id)
                except Exception as _ce:
                    print(f"  [CLEANUP ERR] {_done_id}: {_ce}")
            seen_match_ids &= current_live_ids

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

                    # Per-match isolation — one match with bad/unexpected data
                    # shouldn't stop every other live match from being processed
                    # this cycle, and shouldn't take the whole process down.
                    try:
                        info = get_match_score(match_id)
                        if info:
                            process_match(info)
                            seen_match_ids.add(match_id)
                    except Exception as _me:
                        print(f"  [MATCH ERR] {match_id}: {_me}")
        except Exception as _e:
            print(f"  [POLL LOOP ERR] {_e}")
            import traceback
            traceback.print_exc()

        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    run()
