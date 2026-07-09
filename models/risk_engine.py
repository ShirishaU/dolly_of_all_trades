"""
Risk engine — Kelly-criterion stake sizing with hard guardrails.

New in this version:
  - compute_var()           — parametric VaR for open positions
  - run_stress_tests()      — scenario P&L under adverse conditions
  - check_circuit_breaker() — hard halt on daily loss / drawdown / losing streak
"""
import math
from dataclasses import dataclass
from typing import Optional

from config import MAX_STAKE_PCT_BANKROLL, MIN_EDGE_FOR_BET, KELLY_FRACTION
from models.signal_generator import Signal


@dataclass
class StakeRecommendation:
    signal_type: str
    stake_amount: float           # in base currency units (GBP / INR etc.)
    stake_pct_bankroll: float
    kelly_fraction_used: float
    edge_pct: float
    confidence: float
    reasoning: str


def calculate_stake(
    signal: Signal,
    bankroll: float,
    league_multiplier: float = 1.0,   # scale down for low-volume markets
) -> Optional[StakeRecommendation]:
    """
    Fractional Kelly criterion:
      f* = (bp - q) / b
    where b = net odds - 1, p = win probability, q = 1 - p
    Kelly_stake = f* * KELLY_FRACTION * bankroll
    """
    if signal.edge_pct < MIN_EDGE_FOR_BET:
        return None

    confidence = signal.confidence
    edge = signal.edge_pct

    # Use the model's real win probability for match-winner signals — it's
    # exactly available on signal.projection, not something to approximate.
    # Verified this mattered: at odds=3.00 the old proxy (0.5+edge) gave
    # p_win=0.78 against a real model probability of 0.61, recommending
    # 1.6x the mathematically correct Kelly stake. BACK backs the batting
    # team (wins iff they win = batting_team_win_prob); LAY lays the
    # bowling team (wins iff the bowling team loses = batting team wins =
    # ALSO batting_team_win_prob) — same probability for both directions
    # in this specific market.
    #
    # No equivalent single win-probability field exists for the
    # innings-total market (it's a runs distribution, not a binary
    # outcome), so the edge-based proxy remains the practical
    # approximation there.
    if signal.market == "MATCH_WINNER" and signal.direction in ("BACK", "LAY"):
        p_win = min(0.90, signal.projection.batting_team_win_prob)
    else:
        p_win = min(0.90, 0.50 + edge)
    q_win = 1.0 - p_win

    # signal.price is the actual decimal odds to enter at. signal.line is
    # NOT interchangeable with it for 20-over signals — .line there holds
    # the runs total (e.g. 175.5), and using that as "odds" (b=174.5
    # instead of ~0.95) blew Kelly's cap wide open: every 20-over signal,
    # regardless of edge size, saturated MAX_STAKE_PCT_BANKROLL (verified:
    # an 11%-edge and a 45%-edge signal both recommended the same 5% max).
    # Fall back to .line only for older/other callers that never set price
    # (match-winner signals set both to the same value, so this is a no-op
    # there). No real caller leaves both unset today, but if one ever did,
    # silently defaulting to 2.0 would produce a confident-looking stake
    # off a fabricated price with no indication anything was wrong — treat
    # it as a degenerate signal instead, same as the b<=0 case below.
    if not signal.price and not signal.line:
        return None
    price = signal.price or signal.line
    b = price - 1.0                  # net decimal odds

    if b <= 0:
        return None

    if signal.direction == "LAY":
        # LAY payout is the mirror of BACK: a win returns +1x the matched
        # stake, a loss costs the liability (-b x stake) — not +b/-1 like a
        # BACK bet. Using the BACK-shaped formula here overstated LAY stakes
        # ~5x at typical odds (b=1.5, p_win=0.65 -> 0.417 vs correct 0.083).
        kelly_full = (p_win - q_win * b) / b
    else:
        kelly_full = (b * p_win - q_win) / b
    kelly_full = max(0.0, kelly_full)

    # Apply fractional Kelly and confidence-based scaling. kelly_full is
    # already clamped >= 0 above, but confidence/league_multiplier come from
    # signal_generator and league_reliability respectively — nothing here
    # re-derives them, so re-clamp the product rather than trust every
    # upstream source never returns a negative scaling factor.
    kelly_scaled = max(0.0, kelly_full * KELLY_FRACTION * confidence * league_multiplier)

    # Hard cap
    kelly_scaled = min(kelly_scaled, MAX_STAKE_PCT_BANKROLL)

    stake = bankroll * kelly_scaled

    return StakeRecommendation(
        signal_type=signal.signal_type,
        stake_amount=round(stake, 2),
        stake_pct_bankroll=round(kelly_scaled * 100, 2),
        kelly_fraction_used=KELLY_FRACTION,
        edge_pct=edge,
        confidence=confidence,
        reasoning=(
            f"Kelly: {kelly_full:.3f} → Fractional {KELLY_FRACTION}× Kelly × confidence {confidence:.0%} "
            f"× league mult {league_multiplier:.1f} = {kelly_scaled:.3f} bankroll. "
            f"Stake: {stake:.2f}"
        ),
    )


def get_league_multiplier(league: str, reliability_score: float = 1.0) -> float:
    """Scale stakes down for thin markets to control liquidity risk.

    reliability_score (0.0-1.0, default 1.0 = no change) optionally folds in
    models.league_reliability.get_league_reliability()'s data-quality signal.
    Callers that don't pass it get identical behavior to before this
    parameter existed.
    """
    base = {
        "IPL":         1.0,
        "PSL":         0.7,
        "T20_BLAST":   0.7,
        "THE_HUNDRED": 0.6,
        "CPL":         0.5,
        "ILT20":       0.5,
        "SA20":        0.6,
        "BBL":         0.7,
        "MLC":         0.3,
        "TNPL":        0.3,
        "STATE":       0.2,
    }.get(league, 0.5)
    return base * reliability_score


# ── Reduce / Exit signal logic ────────────────────────────────────────────────

# Thresholds expressed as implied-probability movement since entry
_LOCK_PROFIT_THRESHOLD = 0.15   # ≥15pp moved in our favour → lock profit
_REDUCE_THRESHOLD      = 0.15   # ≥15pp moved against us   → halve exposure
_EXIT_THRESHOLD        = 0.28   # ≥28pp moved against us   → close position


@dataclass
class ExitRecommendation:
    action:          str    # HOLD | REDUCE | EXIT | LOCK_PROFIT
    trade_id:        int
    direction:       str    # BACK | LAY
    entry_implied:   float  # 1/entry_odds at the time we placed the bet
    current_implied: float  # 1/current_market_odds now
    prob_move:       float  # +ve = moved in our favour; -ve = moved against
    unrealised_pnl:  float  # estimated P&L if we exit (trade out) at current_odds
    reasoning:       str


def should_reduce_or_exit(
    trade_id:     int,
    direction:    str,
    entry_odds:   float,
    current_odds: float,
    stake:        float,
) -> ExitRecommendation:
    """
    Evaluate whether an open position should be HELD, REDUCED, EXITED, or
    used to LOCK_PROFIT via an offsetting trade.

    BACK/YES bets want odds to FALL (implied-prob to rise) — YES on the
    20-over total is its own independent priced side (like BACK), not a lay
    of NO, so it gets the same formula. Same for NO: it's an independent
    back-style bet on the "under" price, not a lay of YES — calculate_stake()
    already treats BACK/YES/NO identically for this same reason (only LAY
    gets the mirrored Kelly formula there too). LAY is the only direction
    that wants odds to RISE (implied-prob to fall).

    prob_move is always +ve when the market has moved in our favour:
      BACK/YES/NO: current_implied - entry_implied  (+ve = odds shortened = winning)
      LAY:         entry_implied  - current_implied  (+ve = odds lengthened = winning)
    """
    if entry_odds <= 1.0 or current_odds <= 1.0:
        return ExitRecommendation(
            action="HOLD", trade_id=trade_id, direction=direction,
            entry_implied=0.0, current_implied=0.0, prob_move=0.0,
            unrealised_pnl=0.0, reasoning="Invalid odds — hold by default.",
        )

    entry_implied   = 1.0 / entry_odds
    current_implied = 1.0 / current_odds

    if direction.upper() != "LAY":
        prob_move = current_implied - entry_implied
    else:
        prob_move = entry_implied - current_implied

    # Trade-out P&L: the GUARANTEED profit/loss if we place an offsetting
    # hedge at current_odds sized to equalize both outcomes, reduced to
    # closed form (verify: hedge_stake = stake*entry_odds/current_odds;
    # locked = stake*(entry_odds-1) - hedge_stake*(current_odds-1)
    # simplifies to the line below).
    if direction.upper() != "LAY":
        trade_out_pnl = stake * (entry_odds - current_odds) / current_odds
    else:
        trade_out_pnl = stake * (current_odds - entry_odds) / current_odds

    if prob_move >= _LOCK_PROFIT_THRESHOLD:
        action = "LOCK_PROFIT"
        reason = (
            f"Odds moved {prob_move:.1%} in our favour since entry. "
            f"Trading out now locks ≈{trade_out_pnl:+,.0f}."
        )
    elif prob_move <= -_EXIT_THRESHOLD:
        action = "EXIT"
        reason = (
            f"Odds moved {abs(prob_move):.1%} against us (≥{_EXIT_THRESHOLD:.0%} exit threshold). "
            f"Cut loss ≈{trade_out_pnl:+,.0f}."
        )
    elif prob_move <= -_REDUCE_THRESHOLD:
        action = "REDUCE"
        reason = (
            f"Odds moved {abs(prob_move):.1%} against us (≥{_REDUCE_THRESHOLD:.0%} reduce threshold). "
            f"Halve stake to cut exposure."
        )
    else:
        action = "HOLD"
        reason = f"Move {prob_move:+.1%} within normal in-play range — hold."

    return ExitRecommendation(
        action=action,
        trade_id=trade_id,
        direction=direction,
        entry_implied=round(entry_implied, 4),
        current_implied=round(current_implied, 4),
        prob_move=round(prob_move, 4),
        unrealised_pnl=round(trade_out_pnl, 2),
        reasoning=reason,
    )


def evaluate_open_positions(
    open_positions: list,
    current_odds_by_match: dict,
) -> list:
    """
    Run should_reduce_or_exit() across all open positions.

    current_odds_by_match: match_id → {"batting_team_odds": float, "bowling_team_odds": float,
                                         "yes_price": float, "no_price": float}
    (live_trader.py passes its `live_odds` dict here directly, which already
    carries all four keys from aggregate_odds().)
    Returns only positions whose action != HOLD.

    Direction-to-price mapping — this used to only branch BACK vs "everything
    else" (assuming LAY), so a 20-over YES/NO position (direction="YES"/"NO",
    an unrelated market) silently got priced against the MATCH_WINNER
    batting/bowling odds instead of its own market's yes/no price, producing
    a fabricated exit/reduce/lock-profit recommendation from two unrelated
    numbers.
    """
    _PRICE_KEY = {
        "BACK": "batting_team_odds",
        "LAY":  "bowling_team_odds",
        "YES":  "yes_price",
        "NO":   "no_price",
    }
    recs = []
    for pos in open_positions:
        mid          = pos.get("match_id", "")
        current_odds = current_odds_by_match.get(mid)
        if not current_odds:
            continue
        direction  = pos.get("direction") or "BACK"
        entry_odds = pos.get("odds") or 2.0
        stake      = pos.get("stake") or 0.0
        trade_id   = pos.get("id") or 0

        price_key = _PRICE_KEY.get(direction.upper())
        if price_key is None:
            continue  # unknown direction — don't fabricate a recommendation
        # `or entry_odds`, not `.get(price_key, entry_odds)` — the default in
        # .get() only applies when the key is absent, not when it's present
        # but None (a real possibility from a partial-failure odds source).
        # should_reduce_or_exit() does `current_odds <= 1.0`, which raises
        # TypeError on None.
        live_price = current_odds.get(price_key) or entry_odds
        rec = should_reduce_or_exit(trade_id, direction, entry_odds, live_price, stake)
        if rec.action != "HOLD":
            recs.append(rec)
    return recs


# ── Value at Risk ─────────────────────────────────────────────────────────────

def compute_var(
    open_positions: list,
    bankroll: float,
    confidence: float = 0.95,
) -> dict:
    """
    Parametric VaR across a flat list of open positions (no cross-position
    correlation — use portfolio_engine.compute_portfolio_var() for the
    correlation-aware version).

    Each position needs: stake, odds, edge_pct.
    win_prob is approximated as 1/odds + edge_pct.

    Returns: expected_pnl, std, var_95, cvar_95, max_loss, var_pct_bankroll.

    NOT currently called by live_trader.py's trading loop or any automated
    gate — nothing halts or resizes a trade based on this today. Call it
    on-demand (dashboard/reporting) or wire it into a real halt condition in
    check_circuit_breaker()/the staking path, with an explicit threshold,
    before treating it as active protection.
    """
    if not open_positions:
        return {
            "n_positions": 0, "expected_pnl": 0.0, "std": 0.0,
            "var_95": 0.0, "cvar_95": 0.0, "max_loss": 0.0,
            "var_pct_bankroll": 0.0, "max_loss_pct_bankroll": 0.0,
        }

    ev_total  = 0.0
    var_total = 0.0
    max_loss  = 0.0

    for pos in open_positions:
        stake = pos.get("stake") or 0.0
        odds  = pos.get("odds") or 2.0
        edge  = pos.get("edge_pct") or 0.0
        if stake <= 0 or odds <= 1:
            continue
        p_win    = min(0.95, max(0.05, 1.0 / odds + edge))
        win_pnl  =  stake * (odds - 1)
        loss_pnl = -stake
        ev_total  += p_win * win_pnl + (1 - p_win) * loss_pnl
        var_total += p_win * (1 - p_win) * (win_pnl - loss_pnl) ** 2
        max_loss  += stake

    port_std = math.sqrt(var_total)
    z = {0.90: 1.282, 0.95: 1.645, 0.99: 2.326}.get(confidence, 1.645)
    var_amount  = max(0.0, -(ev_total - z * port_std))
    cvar_amount = max(0.0, -(ev_total - (z + 0.5) * port_std))

    return {
        "n_positions":            len(open_positions),
        "expected_pnl":           round(ev_total, 2),
        "std":                    round(port_std, 2),
        "var_95":                 round(var_amount, 2),
        "cvar_95":                round(cvar_amount, 2),
        "max_loss":               round(max_loss, 2),
        "var_pct_bankroll":       round(var_amount  / bankroll, 4) if bankroll > 0 else 0.0,
        "max_loss_pct_bankroll":  round(max_loss    / bankroll, 4) if bankroll > 0 else 0.0,
    }


# ── Stress Testing ────────────────────────────────────────────────────────────

def run_stress_tests(
    open_positions: list,
    bankroll: float,
) -> dict:
    """
    Scenario P&L for the current open book under four adverse conditions.

    Scenarios
    ---------
    all_lose       — every bet settles against us (absolute worst case)
    model_off_15pp — model win-probabilities are 15 pp too optimistic
    model_off_10pp — model win-probabilities are 10 pp too optimistic
    half_win_rate  — all bets settle at exactly 50% win rate (zero edge world)

    Each scenario returns pnl (absolute) and pnl_pct_bankroll.

    NOT currently called by live_trader.py or any automated gate — same
    caveat as compute_var() above.
    """
    scenario_adj: dict = {
        "all_lose":       0.0,   # p_win forced to 0
        "model_off_15pp": -0.15,
        "model_off_10pp": -0.10,
        "half_win_rate":  None,  # p_win forced to 0.50
    }

    results: dict = {}
    for name, adj in scenario_adj.items():
        total_pnl = 0.0
        for pos in open_positions:
            stake = pos.get("stake") or 0.0
            odds  = pos.get("odds") or 2.0
            edge  = pos.get("edge_pct") or 0.0
            if stake <= 0 or odds <= 1:
                continue
            p_base = min(0.95, max(0.05, 1.0 / odds + edge))
            if adj is None:
                p = 0.50
            elif adj == 0.0:
                p = 0.0
            else:
                p = max(0.0, min(1.0, p_base + adj))
            total_pnl += stake * (p * (odds - 1) - (1 - p))
        results[name] = {
            "pnl":               round(total_pnl, 2),
            "pnl_pct_bankroll":  round(total_pnl / bankroll, 4) if bankroll > 0 else 0.0,
        }
    return results


# ── Circuit Breaker ───────────────────────────────────────────────────────────

# Hard-stop thresholds — tune in config.py if needed
_DAILY_LOSS_HALT  = 0.10   # halt if daily drawdown ≥ 10% of start-of-day bankroll
_SESSION_DD_HALT  = 0.20   # halt if drawdown from session high ≥ 20%
_CONSEC_LOSS_HALT = 5      # halt after N consecutive losses without a win


@dataclass
class CircuitBreakerState:
    triggered:         bool
    reason:            str    # empty string when not triggered
    daily_loss_pct:    float  # today's losses as fraction of start-of-day bankroll
    drawdown_pct:      float  # current drawdown from session high-water mark
    consecutive_losses: int


def check_circuit_breaker(
    current_bankroll:      float,
    start_of_day_bankroll: float,
    session_high_bankroll: float,
    recent_outcomes:       list,   # list[bool] — True=win, False=loss, newest last
) -> CircuitBreakerState:
    """
    Evaluate all three circuit-breaker conditions.  Returns triggered=True
    if any threshold is breached; callers must halt all new signals until the
    next trading session resets the state.

    Conditions checked (in priority order):
      1. Daily loss ≥ _DAILY_LOSS_HALT (10%) of start-of-day bankroll
      2. Session drawdown from high-water mark ≥ _SESSION_DD_HALT (20%)
      3. Consecutive losing trades ≥ _CONSEC_LOSS_HALT (5)
    """
    daily_loss     = max(0.0, start_of_day_bankroll - current_bankroll)
    daily_loss_pct = daily_loss / start_of_day_bankroll if start_of_day_bankroll > 0 else 0.0

    drawdown     = max(0.0, session_high_bankroll - current_bankroll)
    drawdown_pct = drawdown / session_high_bankroll if session_high_bankroll > 0 else 0.0

    consec = 0
    for outcome in reversed(recent_outcomes):
        if not outcome:
            consec += 1
        else:
            break

    if daily_loss_pct >= _DAILY_LOSS_HALT:
        return CircuitBreakerState(
            triggered=True,
            reason=(
                f"Daily loss {daily_loss_pct:.1%} ≥ {_DAILY_LOSS_HALT:.0%} of start-of-day "
                f"bankroll — halting all new positions."
            ),
            daily_loss_pct=round(daily_loss_pct, 4),
            drawdown_pct=round(drawdown_pct, 4),
            consecutive_losses=consec,
        )

    if drawdown_pct >= _SESSION_DD_HALT:
        return CircuitBreakerState(
            triggered=True,
            reason=(
                f"Session drawdown {drawdown_pct:.1%} from high-water mark ≥ "
                f"{_SESSION_DD_HALT:.0%} — halting all new positions."
            ),
            daily_loss_pct=round(daily_loss_pct, 4),
            drawdown_pct=round(drawdown_pct, 4),
            consecutive_losses=consec,
        )

    if consec >= _CONSEC_LOSS_HALT:
        return CircuitBreakerState(
            triggered=True,
            reason=(
                f"{consec} consecutive losses ≥ {_CONSEC_LOSS_HALT} — "
                f"halting to review model assumptions."
            ),
            daily_loss_pct=round(daily_loss_pct, 4),
            drawdown_pct=round(drawdown_pct, 4),
            consecutive_losses=consec,
        )

    return CircuitBreakerState(
        triggered=False, reason="",
        daily_loss_pct=round(daily_loss_pct, 4),
        drawdown_pct=round(drawdown_pct, 4),
        consecutive_losses=consec,
    )
