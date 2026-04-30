"""
Risk engine — Kelly-criterion stake sizing with hard guardrails.
"""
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

    # Use edge as proxy for win probability estimate
    p_win = min(0.90, 0.50 + edge)
    q_win = 1.0 - p_win

    line = signal.line or 2.0
    b = line - 1.0                   # net decimal odds

    if b <= 0:
        return None

    kelly_full = (b * p_win - q_win) / b
    kelly_full = max(0.0, kelly_full)

    # Apply fractional Kelly and confidence-based scaling
    kelly_scaled = kelly_full * KELLY_FRACTION * confidence * league_multiplier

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


def get_league_multiplier(league: str) -> float:
    """Scale stakes down for thin markets to control liquidity risk."""
    return {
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


def hedge_position(
    original_stake: float,
    original_odds: float,
    current_odds: float,
    target_lock_profit: float = 0.0,
) -> dict:
    """
    Calculates hedge stake to lock in profit regardless of result.
    original_stake: amount placed at original_odds
    current_odds: current price of the bet (now shorter = we're winning)
    target_lock_profit: minimum profit to lock in (0 = break-even hedge)
    """
    liability = original_stake * (original_odds - 1)
    # Hedge stake to guarantee target_lock_profit
    hedge_stake = (liability + original_stake + target_lock_profit) / current_odds
    hedge_stake = round(hedge_stake, 2)
    locked_profit = round(original_stake * (original_odds - 1) - hedge_stake * (current_odds - 1), 2)

    return {
        "hedge_stake": hedge_stake,
        "locked_profit": locked_profit,
        "original_stake": original_stake,
        "original_odds": original_odds,
        "current_odds": current_odds,
    }
