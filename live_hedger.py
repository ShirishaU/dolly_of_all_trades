"""
Live Innings Hedger
===================
Runs alongside the live_trader loop. For every active 1st-innings match it:

  1. Pulls REAL match state from Cricbuzz (score, wickets, overs, PP data)
  2. Gets the innings-total line from:
        a. Betfair Exchange API     (if BETFAIR_APP_KEY / USERNAME / PASSWORD are set)
        b. Manual line entered via dashboard → POST /api/hedge/set-line/<match_id>
  3. Runs the projection engine for a live projection
  4. Calls HedgingEngine.recommend() → YES / NO / PASS + stake
  5. Logs every bet to the trade DB
  6. Pushes the running P&L book to the dashboard (GET /api/hedge/book/<match_id>)

Usage
-----
Standalone (own poll loop):
    python3 live_hedger.py

Integrated into live_trader.py:
    from live_hedger import process_hedge_for_match
    process_hedge_for_match(info, projection, innings_odds)

Setting the line manually (when no exchange API is wired up):
    curl -X POST http://localhost:5050/api/hedge/set-line/<match_id> \\
         -H "Content-Type: application/json" \\
         -d '{"line": 192, "yes_price": 1.90, "no_price": 1.90}'

Betfair setup (one-time):
    export BETFAIR_APP_KEY=xxx
    export BETFAIR_USERNAME=xxx
    export BETFAIR_PASSWORD=xxx
"""

import time
from datetime import datetime
from typing import Dict, Optional

from data.cricket_client import get_live_matches, get_match_score, to_match_data, LiveMatchInfo, POLL_INTERVAL, toss_confirmed
from models.projection_engine import calculate_projection
from learning.hedging_engine import HedgingEngine
from learning.trade_logger import init_db, log_trade
from dashboard.state import get_hedge_line, push_hedge_book
from config import LEAGUE_REGISTRY

BANKROLL = 100_000   # match live_trader.py

# Derived from LEAGUE_REGISTRY (matches live_trader.py's TRADEABLE_LEAGUES) —
# was a hand-maintained literal set kept separately in sync with the
# registry, which is exactly the kind of duplicate-copy drift this codebase
# has hit before: flip a league to tradeable in the registry and live_trader
# picks it up immediately while this set silently keeps ignoring it.
TRADEABLE = {lg for lg, cfg in LEAGUE_REGISTRY.items() if cfg["tradeable"]}

# One HedgingEngine per active 1st-innings, keyed by match_id
_engines: Dict[str, HedgingEngine] = {}
_last_state: Dict[str, dict] = {}    # match_id → {wickets, over, score}


# ─────────────────────────────────────────────────────────────────────────────
# Line resolution — real APIs first, manual dashboard input as fallback
# ─────────────────────────────────────────────────────────────────────────────

def _resolve_innings_odds(match_id: str, match_title: str) -> Optional[dict]:
    """
    Try exchange APIs in priority order.
    Falls back to manually entered line from the dashboard.
    Returns {"line": float, "yes_price": float, "no_price": float, "source": str} or None.
    """
    # 1. Betfair Exchange API
    try:
        from data.betfair_client import get_innings_total_odds as bf, is_configured
        if is_configured():
            result = bf(match_title)
            if result:
                return {**result, "source": "betfair"}
    except Exception:
        pass

    # 2. Manual line entered through the dashboard
    manual = get_hedge_line(match_id)
    if manual:
        return {
            "line":      manual["line"],
            "yes_price": manual.get("yes_price", 1.90),
            "no_price":  manual.get("no_price",  1.90),
            "source":    "manual",
        }

    return None


# ─────────────────────────────────────────────────────────────────────────────
# Trigger detection
# ─────────────────────────────────────────────────────────────────────────────

def _should_trigger(match_id: str, score: int, wickets: int, over: float) -> tuple[bool, bool]:
    """Returns (trigger, force). force=True when a wicket fell."""
    last = _last_state.get(match_id, {})
    wicket_fell     = last and wickets > last.get("wickets", wickets)
    new_even_over   = int(over) > int(last.get("over", -1)) and int(over) % 2 == 0
    big_swing       = last and abs(score - last.get("score", score)) >= 20

    _last_state[match_id] = {"wickets": wickets, "over": over, "score": score}

    if wicket_fell:
        return True, True
    if new_even_over or big_swing:
        return True, False
    return False, False


# ─────────────────────────────────────────────────────────────────────────────
# Core per-match function
# ─────────────────────────────────────────────────────────────────────────────

def process_hedge_for_match(
    info: LiveMatchInfo,
    projection,
    innings_odds: Optional[dict] = None,
) -> Optional[dict]:
    """
    Called once per poll cycle per live 1st-innings match.
    innings_odds can be pre-fetched by the caller or will be resolved here.
    Returns the recommendation dict, or None if PASS / not triggered.
    """
    match_id = info.match_id

    # Innings complete — settle and clean up
    if info.current_over >= 20.0 or info.innings_complete:
        if match_id in _engines:
            engine = _engines.pop(match_id)
            last = _last_state.pop(match_id, None)
            # current_score/current_wickets/current_over always reflect
            # whichever innings is CURRENTLY live, not specifically "the 1st
            # innings' final score" — there's no separate field for that
            # (confirmed: LiveMatchInfo has no si_score/first_innings_score
            # equivalent). When the innings ends at over 20 this happens to
            # be safe (the API is still reporting the just-finished innings
            # at that exact boundary), but when it ends via all-out earlier,
            # the SAME poll that flips innings_complete=True could already
            # be showing 2nd-innings data if Cricbuzz updates both fields
            # together. Detect that via the over count: a genuine 1st-innings
            # reading can't have a LOWER over count than the last confirmed
            # 1st-innings poll (overs only increase within one innings) — if
            # it did drop, the API has already moved on, so fall back to the
            # last known-good pre-completion reading instead of settling
            # against a wrong (2nd-innings) score.
            if last and info.current_over < last.get("over", 0):
                settle_score = last["score"]
            else:
                settle_score = info.current_score
            settlement = engine.final_settlement(settle_score)
            _log_settlement(info, engine, settlement)
        return None

    # Create engine for new innings
    if match_id not in _engines:
        _engines[match_id] = HedgingEngine(bankroll=BANKROLL)
        print(f"\n  [HEDGE] Session started: {info.title}")

    engine = _engines[match_id]

    should_call, force = _should_trigger(
        match_id, info.current_score, info.current_wickets, info.current_over
    )
    if not should_call:
        return None

    # Resolve line — API or manual
    if innings_odds is None:
        innings_odds = _resolve_innings_odds(match_id, info.title)

    if not innings_odds:
        print(f"  [HEDGE] No line available for {info.title}. "
              f"Enter it via: POST /api/hedge/set-line/{match_id}  "
              f'body: {{"line": {projection.midpoint}, "yes_price": 1.90, "no_price": 1.90}}')
        return None

    line      = innings_odds["line"]
    yes_price = innings_odds["yes_price"]
    no_price  = innings_odds["no_price"]
    source    = innings_odds.get("source", "unknown")

    rec = engine.recommend(
        current_over=info.current_over,
        current_score=info.current_score,
        current_wickets=info.current_wickets,
        line_yes=line,
        line_no=line,
        odds_yes=yes_price,
        odds_no=no_price,
        projection_mid=projection.midpoint,
        projection_low=projection.low,
        projection_high=projection.high,
        confidence=projection.confidence,
        force=force,
    )

    _print_rec(info, rec, innings_odds, source)

    if rec["direction"] != "PASS" and rec["bet_to_place"]:
        engine.record_bet(**rec["bet_to_place"])

        log_trade(
            match_id=match_id,
            league=info.league,
            venue=info.venue_key,
            batting_team=info.batting_team,
            bowling_team=info.bowling_team,
            signal_type="HEDGE",
            direction=rec["direction"],
            market="INNINGS_TOTAL_HEDGE",
            line=line,
            odds=yes_price if rec["direction"] == "YES" else no_price,
            stake=rec["stake"],
            edge_pct=rec["ev"] or 0,
            confidence=projection.confidence,
            trigger_variables=[f"hedge_{rec['direction'].lower()}"],
            projection_low=projection.low,
            projection_high=projection.high,
            projection_mid=projection.midpoint,
            is_night_game=info.is_night_game,
            absent_players=[],
            batting_team_bss="AVERAGE",
        )

    # Always push current book state to dashboard
    _push_book_state(match_id, info, engine, rec, innings_odds)

    return rec


# ─────────────────────────────────────────────────────────────────────────────
# Dashboard + terminal output
# ─────────────────────────────────────────────────────────────────────────────

def _push_book_state(match_id, info, engine, rec, odds):
    """Serialise the hedge book and push to dashboard state."""
    profile = engine.book.pnl_profile(lo=80, hi=300)
    push_hedge_book(match_id, {
        "match_title":  info.title,
        "league":       info.league,
        "current_over": info.current_over,
        "current_score":info.current_score,
        "line":         odds["line"],
        "line_source":  odds.get("source", "unknown"),
        "last_rec":     rec["direction"],
        "last_rec_at":  datetime.now().isoformat(),
        "summary":      engine.book.summary(),
        "bets": [
            {
                "over": b.over, "direction": b.direction,
                "line": b.line, "stake": b.stake,
                "odds": b.decimal_odds, "payout": b.payout,
                "proj": b.projection_mid,
            }
            for b in engine.book.bets
        ],
        # P&L profile sampled every 5 runs (keeps payload small)
        "pnl_profile": {str(s): round(v, 2) for s, v in profile.items() if s % 5 == 0},
    })


def _print_rec(info, rec, odds, source):
    ts = datetime.now().strftime("%H:%M:%S")
    d  = rec["direction"]
    print(f"\n  [{ts}] HEDGE [{source.upper()}] {info.title}")
    print(f"  {info.current_score}/{info.current_wickets} ov {info.current_over:.1f} "
          f"| Line {odds['line']:.0f} | YES {odds['yes_price']:.2f} / NO {odds['no_price']:.2f}")
    if d == "PASS":
        print(f"  ⏸  PASS — {rec['reason']}")
    else:
        s = rec["book_summary"]
        print(f"  ✅ {d} @ {rec['line']:.0f} | ₹{rec['stake']:,.0f} | "
              f"p_win {rec['p_win']:.0%} | EV {rec['ev']:+.1%}")
        print(f"     Book after: {s['bets']} bets | ₹{s['total_staked']:,.0f} staked | "
              f"Floor ₹{s['worst_pnl']:,.0f} @ {s['worst_score']} | "
              f"Profit band: {s['profit_range']}")


def _log_settlement(info, engine, s):
    sign = "+" if s["net_pnl"] >= 0 else ""
    print(f"\n  {'='*60}")
    print(f"  HEDGE SETTLED: {info.title}")
    print(f"  Score {s['actual_score']} | {s['result']} | "
          f"P&L: {sign}₹{s['net_pnl']:,.0f} | ROI: {s['roi']:+.1%} | "
          f"Won {s['bets_won']}/{s['bets_won']+s['bets_lost']} bets")
    print(engine.pnl_grid(step=10))
    print(f"  {'='*60}")


# ─────────────────────────────────────────────────────────────────────────────
# Standalone poll loop
# ─────────────────────────────────────────────────────────────────────────────

def run():
    init_db()
    print("\n" + "=" * 60)
    print("  LIVE HEDGER — real data, polling every 30s")
    print("  No exchange credentials? Enter the line via the dashboard:")
    print("  POST /api/hedge/set-line/<match_id>")
    print("=" * 60)

    while True:
        try:
            # get_live_matches() returns List[dict] — raw Cricbuzz listing
            # stubs, per its own type signature and its other real callers
            # (live_trader.py:484 does m.get("matchId"), never m.match_id).
            # This loop used to iterate that raw list and access .match_id/
            # .league/.current_over directly, which is dataclass-style
            # attribute access on a plain dict — guaranteed AttributeError
            # on the very first live match, every poll, confirmed by direct
            # reproduction. That means this standalone loop (the mode this
            # file's own module docstring documents as "python3
            # live_hedger.py") could never have run past its first live
            # match; start.sh never actually invokes it, so nothing in the
            # real deployment exercised this path or caught it. Mirrors
            # live_trader.py's own pattern: pull raw stubs for their IDs
            # only, then resolve each to a real LiveMatchInfo via
            # get_match_score(), same as live_trader.py:518 does.
            raw_matches = get_live_matches()
            match_ids = {str(m.get("matchId") or m.get("id") or "") for m in raw_matches} - {""}
            live_ids   = set(match_ids)
            active_ids = set()

            for mid in match_ids:
                info = get_match_score(mid)
                if info is None:
                    continue
                if info.league not in TRADEABLE:
                    continue
                # current_over>0 only — innings_complete is deliberately NOT
                # skipped here: process_hedge_for_match's own first check
                # needs to see it to settle any open book. Skipping it at
                # this layer (as this loop used to) meant a match that ends
                # via all-out before over 20 never got a settlement call at
                # all, and its hedge book (real bets a human placed on this
                # system's recommendations) silently leaked with no final
                # P&L ever computed or logged.
                if info.current_over <= 0:
                    continue
                # Toss must be positively confirmed before any hedge
                # recommendation is generated — same gate live_trader.py
                # applies on its own (correctly gated) call into this same
                # function. This standalone loop is documented as a
                # first-class usage mode in this file's own module
                # docstring ("Standalone (own poll loop): python3
                # live_hedger.py"), so it needs the identical protection,
                # not just the integrated-via-live_trader.py path.
                if not toss_confirmed(info):
                    continue
                active_ids.add(info.match_id)

                # Per-match, not per-cycle: one match's malformed data
                # shouldn't suppress hedge coverage for every OTHER
                # concurrently-live match this cycle — this used to be one
                # try/except around the whole for-loop, so a single bad
                # match's exception aborted evaluation (and even the stale-
                # engine cleanup below) for every match, every cycle, for as
                # long as the bad data persisted.
                try:
                    match = to_match_data(info)
                    proj  = calculate_projection(match)
                    process_hedge_for_match(info, proj)
                except Exception as e:
                    print(f"  [HEDGE ERROR] {info.match_id}: {e}")

            # Clean up engines for matches that vanished from the live list
            # entirely (API outage/data gap) rather than properly
            # transitioning through innings_complete — the common case
            # (all-out, full 20 overs) is now settled above, in-loop, with
            # accurate live data; this is only the rarer "match disappeared
            # without a clean transition" case. Best-effort settle using the
            # last state we actually observed rather than silently dropping
            # the book with no P&L record at all.
            #
            # Checked against live_ids (every match_id get_live_matches()
            # returned this poll), NOT active_ids (only those that also
            # passed this poll's current_over>0/toss_confirmed gates).
            # Confirmed reproducible with active_ids here: a single
            # transient scraper parse failure (current_over resets to 0 for
            # one poll — an ordinary hiccup, not an innings end) made a
            # still-live match miss active_ids for that cycle, which this
            # loop then misread as "left the live list entirely" — force-
            # settling a real staked position at a stale intermediate score
            # and popping its engine, so the next poll silently opened a
            # brand-new EMPTY engine for what was actually the same still-
            # ongoing innings. live_ids only excludes a match once the live
            # API itself stops reporting it, which is what "vanished" is
            # actually supposed to mean here.
            for mid in [m for m in list(_engines) if m not in live_ids]:
                engine = _engines.pop(mid)
                last = _last_state.pop(mid, None)
                if last:
                    settlement = engine.final_settlement(last["score"])
                    print(f"\n  [HEDGE] {mid} left live list — best-effort settlement "
                          f"from last known state (over {last['over']}): "
                          f"P&L ₹{settlement['net_pnl']:,.0f}")
                else:
                    print(f"\n  [HEDGE] {mid} left live list — {len(engine.book.bets)} bets "
                          f"placed, no prior state to estimate a settlement from.")

        except KeyboardInterrupt:
            print("\n  Stopped.")
            break
        except Exception as e:
            print(f"  [HEDGE ERROR] {e}")

        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    run()
