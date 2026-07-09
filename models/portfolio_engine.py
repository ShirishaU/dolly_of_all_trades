"""
Portfolio & Correlation Engine.

Kelly sizing in risk_engine.py sizes every signal as if it were an
independent bet with its own slice of bankroll. It has no idea that
MATCH_WINNER_BACK and 20_OVER_YES signals on the same match_id are
both riding on largely the same underlying outcome — so real exposure on a
single match can be silently 2-3x higher than any one Kelly calculation
believes. This module groups currently-open positions (trade_logger.
get_open_positions()) by match_id and scales new stakes down when that
match already carries exposure.
"""
import math
from dataclasses import dataclass
from typing import Optional

from learning.trade_logger import get_open_positions


# ── Cross-market correlation within the same match ───────────────────────────
# Two signals on the same match share a common underlying outcome, so they
# are NOT independent. Values are conservative estimates: 1.0 = perfect
# co-movement, 0.0 = independent, -1.0 = perfect inverse.
#
# Keys must match the real signal_type strings trade_logger actually stores
# (models/signal_generator.py's Signal.signal_type / live_hedger.py's
# log_trade calls) — this dict previously used placeholder names
# ("INNINGS_TOTAL_OVER"/"UNDER") that never matched anything real, so every
# lookup silently fell through to the 0.30 default regardless of the actual
# pair. 20_OVER_YES = backing the total to finish OVER the line (what
# "INNINGS_TOTAL_OVER" meant); 20_OVER_NO = UNDER.
_MARKET_CORR: dict = {
    frozenset({"MATCH_WINNER_BACK", "20_OVER_YES"}):  +0.55,
    frozenset({"MATCH_WINNER_BACK", "20_OVER_NO"}):   -0.45,
    frozenset({"MATCH_WINNER_LAY",  "20_OVER_NO"}):   +0.55,
    frozenset({"MATCH_WINNER_LAY",  "20_OVER_YES"}):  -0.45,
    frozenset({"MATCH_WINNER_BACK", "MATCH_WINNER_LAY"}): -1.00,
    frozenset({"20_OVER_YES",       "20_OVER_NO"}):   -1.00,
}

# ── Cross-league correlations (different matches) ─────────────────────────────
# Cricket leagues are largely independent (different players, venues, climates).
# Same-league matches share season conditions slightly.
_SAME_LEAGUE_CORR      = 0.12
_CROSS_LEAGUE_CORR     = 0.04


def _market_corr(sig_a: str, sig_b: str) -> float:
    """Correlation between two signal types on the SAME match.

    sig_a == sig_b (e.g. two MATCH_WINNER_BACK positions opened on the same
    match at different polls) must be handled before the frozenset lookup:
    frozenset({x, x}) collapses to a 1-element set, which is never a key in
    _MARKET_CORR, so it silently fell through to the 0.30 "loosely related"
    default instead of reflecting that identical bets on the same outcome
    move together almost exactly.
    """
    if sig_a == sig_b:
        return 1.00
    return _MARKET_CORR.get(frozenset({sig_a, sig_b}), 0.30)


def _league_corr(league_a: str, league_b: str) -> float:
    """Correlation between positions in DIFFERENT matches."""
    return _SAME_LEAGUE_CORR if league_a == league_b else _CROSS_LEAGUE_CORR


@dataclass
class MatchExposure:
    match_id: str
    open_count: int
    total_stake: float
    signal_types: list
    markets: list


def get_portfolio_snapshot() -> dict:
    """Current open exposure across the whole book, grouped by match.
    The single authoritative view of "what do we currently have at risk" —
    read this instead of querying trades.db directly from new code.
    """
    positions = get_open_positions()
    by_match: dict = {}
    for p in positions:
        mid = p.get("match_id") or ""
        if not mid:
            continue   # can't attribute to a match — excluded from correlation view
        by_match.setdefault(mid, []).append(p)

    matches = []
    total_stake = 0.0
    for mid, pos_list in by_match.items():
        stake_sum = sum(p.get("stake") or 0.0 for p in pos_list)
        total_stake += stake_sum
        matches.append(MatchExposure(
            match_id=mid,
            open_count=len(pos_list),
            total_stake=round(stake_sum, 2),
            signal_types=sorted({p.get("signal_type", "") for p in pos_list}),
            markets=sorted({p.get("market", "") for p in pos_list}),
        ))

    correlated = [m for m in matches if m.open_count > 1]

    return {
        "total_open_positions": len(positions),
        "total_stake_at_risk": round(total_stake, 2),
        "matches_with_open_exposure": len(matches),
        "matches_with_correlated_exposure": len(correlated),
        "exposure_by_match": {m.match_id: m for m in matches},
    }


def existing_exposure_for_match(match_id: str) -> float:
    """Total stake already open on this specific match, summed across all
    markets/signal types — the number a new stake decision needs to see
    before adding more risk to the same underlying outcome."""
    if not match_id:
        return 0.0
    snapshot = get_portfolio_snapshot()
    m = snapshot["exposure_by_match"].get(match_id)
    return m.total_stake if m else 0.0


def adjust_stake_for_correlation(
    stake_amount: float,
    stake_pct_bankroll: float,
    match_id: str,
    bankroll: float,
    max_match_exposure_pct: float = 0.08,
) -> dict:
    """Scale down a proposed stake if this match already carries exposure
    from other open positions (e.g. a hedge already placed, or another
    market on the same match winner).

    max_match_exposure_pct: hard cap on TOTAL exposure (existing + new) to
    any single match_id, regardless of how many independently-Kelly-sized
    signals want a piece of it. Default 8% — meaningfully above one normal
    single-signal Kelly stake (capped at 5% via MAX_STAKE_PCT_BANKROLL) but
    well below "two or three independent signals each take their own 5%".
    """
    existing = existing_exposure_for_match(match_id)
    existing_pct = (existing / bankroll) if bankroll > 0 else 0.0
    proposed_total_pct = existing_pct + stake_pct_bankroll / 100.0

    if proposed_total_pct <= max_match_exposure_pct or existing <= 0:
        return {
            "stake_amount": stake_amount,
            "stake_pct_bankroll": stake_pct_bankroll,
            "adjusted": False,
            "existing_match_exposure": round(existing, 2),
            "reasoning": "No correlated exposure on this match — stake unchanged.",
        }

    # Scale the NEW stake down so existing + new lands at the cap, not above it
    headroom_pct = max(0.0, max_match_exposure_pct - existing_pct)
    capped_stake_pct = headroom_pct * 100.0
    capped_stake = bankroll * headroom_pct

    return {
        "stake_amount": round(capped_stake, 2),
        "stake_pct_bankroll": round(capped_stake_pct, 2),
        "adjusted": True,
        "existing_match_exposure": round(existing, 2),
        "reasoning": (
            f"Correlated exposure: ₹{existing:,.0f} ({existing_pct:.1%} bankroll) already open "
            f"on match {match_id}. Capping combined exposure at {max_match_exposure_pct:.0%} "
            f"→ new stake reduced from {stake_pct_bankroll:.1f}% to {capped_stake_pct:.1f}%."
        ),
    }


def compute_portfolio_var(
    bankroll: float,
    confidence: float = 0.95,
) -> dict:
    """
    Parametric portfolio VaR using the variance-covariance method.

    Accounts for cross-market correlation (same match, different signal types)
    and cross-league correlation (different matches in the same vs different
    leagues) via _MARKET_CORR and _league_corr().

    Each position P&L is modelled as Bernoulli(p_win) where p_win is
    approximated from the stored odds + edge_pct.  Off-diagonal covariance
    terms use the correlation structure above.

    Returns a dict with keys: var_95, cvar_95, expected_pnl, std, max_loss,
    var_pct_bankroll, n_positions.

    NOT currently called by live_trader.py or any automated gate — nothing
    halts or resizes a trade based on this today. Call it on-demand
    (dashboard/reporting) or wire it into a real halt condition (e.g.
    alongside check_circuit_breaker() in risk_engine.py) with an explicit
    threshold before treating it as active protection.
    """
    raw = get_open_positions()
    if not raw:
        return {
            "n_positions": 0, "expected_pnl": 0.0, "std": 0.0,
            "var_95": 0.0, "cvar_95": 0.0, "max_loss": 0.0,
            "var_pct_bankroll": 0.0,
        }

    records = []
    for p in raw:
        stake = p.get("stake") or 0.0
        odds  = p.get("odds") or 2.0
        edge  = p.get("edge_pct") or 0.0
        if stake <= 0 or odds <= 1:
            continue
        implied = 1.0 / odds
        p_win   = min(0.95, max(0.05, implied + edge))
        win_pnl  =  stake * (odds - 1)
        loss_pnl = -stake
        ev      = p_win * win_pnl + (1 - p_win) * loss_pnl
        std_pos = math.sqrt(p_win * (1 - p_win)) * (win_pnl - loss_pnl)
        records.append({
            "match_id":    p.get("match_id", ""),
            "league":      p.get("league", "UNKNOWN"),
            "signal_type": p.get("signal_type", ""),
            "ev":          ev,
            "std":         std_pos,
            "stake":       stake,
        })

    if not records:
        return {
            "n_positions": 0, "expected_pnl": 0.0, "std": 0.0,
            "var_95": 0.0, "cvar_95": 0.0, "max_loss": 0.0,
            "var_pct_bankroll": 0.0,
        }

    # Portfolio variance: Σ var_i  +  2 * Σ_{i<j} corr_ij * std_i * std_j
    port_ev  = sum(r["ev"] for r in records)
    port_var = sum(r["std"] ** 2 for r in records)
    n = len(records)
    for i in range(n):
        ri = records[i]
        for j in range(i + 1, n):
            rj = records[j]
            if ri["match_id"] and ri["match_id"] == rj["match_id"]:
                corr = _market_corr(ri["signal_type"], rj["signal_type"])
            else:
                corr = _league_corr(ri["league"], rj["league"])
            port_var += 2 * corr * ri["std"] * rj["std"]

    port_std = math.sqrt(max(0.0, port_var))
    z_scores = {0.90: 1.282, 0.95: 1.645, 0.99: 2.326}
    z = z_scores.get(confidence, 1.645)
    var_amount  = max(0.0, -(port_ev - z * port_std))
    cvar_amount = max(0.0, -(port_ev - (z + 0.5) * port_std))
    max_loss    = sum(r["stake"] for r in records)

    return {
        "n_positions":     n,
        "expected_pnl":    round(port_ev, 2),
        "std":             round(port_std, 2),
        "var_95":          round(var_amount, 2),
        "cvar_95":         round(cvar_amount, 2),
        "max_loss":        round(max_loss, 2),
        "var_pct_bankroll": round(var_amount / bankroll, 4) if bankroll > 0 else 0.0,
    }
