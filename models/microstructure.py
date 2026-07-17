"""
Market microstructure tracker for Betfair T20 markets.

Tracks per-match price history across polls and derives microstructure
signals from the implied overround + price drift:

  liquidity_score:     0.0-1.0 based on effective spread (overround proxy)
  spread_velocity:     Δoverround per poll — negative = market tightening
  order_flow:          BACK_PRESSURE | LAY_PRESSURE | NEUTRAL (price-direction proxy)
  is_stale:            prices unchanged across 3+ consecutive polls
  thin_market_warning: overround > 5%

Betfair background: a liquid T20 match-winner market has ~1-3% overround
(their commission + bid-ask spread).  Values above 5% indicate either a
thin market (few active traders) or stale data.

Without Betfair L2 order-book data, true order-flow imbalance is unavailable.
The order_flow signal is a price-direction proxy: sustained price movement
in one direction implies net flow pressure toward that side.

Note: all signals are NEUTRAL/stale when odds_source == "default" (no live
exchange data).  The caller should suppress microstructure signals in that case.
"""
import time
from collections import deque
from dataclasses import dataclass, field

_MAX_HISTORY  = 8      # keep last 8 snapshots per match
_STALE_POLLS  = 3      # N identical polls → stale flag
_STALE_THRESH = 0.002  # <0.2 pp change in bat_implied across N polls → stale
_THIN_THRESH  = 0.05   # overround > 5% → thin market warning
_STRONG_THIN  = 0.10   # overround > 10% → strong warning
_LIQ_FLOOR    = 0.08   # 8%+ overround → liquidity_score = 0.0
_FLOW_THRESH  = 0.015  # >1.5 pp price movement across 2 polls → directional flow


@dataclass
class MicrostructureSignal:
    liquidity_score:     float         # 0.0-1.0 (higher = more liquid)
    effective_spread:    float         # MW implied overround (spread proxy)
    spread_velocity:     float         # Δspread this poll (negative = tightening)
    order_flow:          str           # BACK_PRESSURE | LAY_PRESSURE | NEUTRAL
    is_stale:            bool
    thin_market_warning: bool
    is_live_market:      bool
    notes:               list = field(default_factory=list)
    flow_delta:          float = 0.0   # signed magnitude behind order_flow (bat_implied
                                        # change across 2 polls) — 0.0 when NEUTRAL/no
                                        # history yet; previously only available as a
                                        # formatted string inside notes

    def to_dict(self) -> dict:
        return {
            "liquidity_score":     round(self.liquidity_score, 3),
            "effective_spread":    round(self.effective_spread, 4),
            "spread_velocity":     round(self.spread_velocity, 4),
            "order_flow":          self.order_flow,
            "is_stale":            self.is_stale,
            "thin_market_warning": self.thin_market_warning,
            "is_live_market":      self.is_live_market,
            "notes":               self.notes,
            "flow_delta":          round(self.flow_delta, 4),
        }


_OFFLINE = MicrostructureSignal(
    liquidity_score=0.0, effective_spread=0.0, spread_velocity=0.0,
    order_flow="NEUTRAL", is_stale=True, thin_market_warning=False,
    is_live_market=False, notes=["No live market data (source=default)"],
)


class MicrostructureTracker:
    """
    Per-session singleton handling all concurrent matches keyed by match_id.

    Each snapshot stored as (timestamp, bat_implied_prob, overround).
    """

    def __init__(self):
        self._history: dict[str, deque] = {}

    def _get_hist(self, match_id: str) -> deque:
        if match_id not in self._history:
            self._history[match_id] = deque(maxlen=_MAX_HISTORY)
        return self._history[match_id]

    def update(
        self,
        match_id:    str,
        bat_odds:    float,
        bowl_odds:   float,
        odds_source: str = "default",
    ) -> MicrostructureSignal:
        """
        Process one odds snapshot and return microstructure signal.

        bat_odds / bowl_odds: decimal back prices from the exchange.
        odds_source: pass "default" when no live exchange data is available.
        """
        if odds_source == "default" or bat_odds <= 1.0 or bowl_odds <= 1.0:
            return _OFFLINE

        bat_implied = 1.0 / bat_odds
        overround   = bat_implied + (1.0 / bowl_odds) - 1.0

        hist = self._get_hist(match_id)
        hist.append((time.time(), bat_implied, overround))

        # ── Liquidity score ──────────────────────────────────────────────────
        # Linear from 1.0 (overround=0) to 0.0 (overround=_LIQ_FLOOR).
        # Clamped to [0, 1]: negative overround (sub-100% book) caps at 1.0.
        liq_score = round(max(0.0, min(1.0, 1.0 - overround / _LIQ_FLOOR)), 3)

        # ── Thin market warning ──────────────────────────────────────────────
        thin = overround > _THIN_THRESH

        # ── Spread velocity ──────────────────────────────────────────────────
        spread_vel = 0.0
        if len(hist) >= 2:
            spread_vel = round(overround - hist[-2][2], 4)

        # ── Stale detection ─────────────────────────────────────────────────
        is_stale = False
        if len(hist) >= _STALE_POLLS:
            recent_implied = [h[1] for h in list(hist)[-_STALE_POLLS:]]
            is_stale = (max(recent_implied) - min(recent_implied)) < _STALE_THRESH

        # ── Order flow (price-direction proxy) ───────────────────────────────
        order_flow = "NEUTRAL"
        flow_delta = 0.0
        if len(hist) >= 3:
            flow_delta = bat_implied - hist[-3][1]   # change across last 2 polls
            if flow_delta > _FLOW_THRESH:
                order_flow = "BACK_PRESSURE"   # market moving toward batting team
            elif flow_delta < -_FLOW_THRESH:
                order_flow = "LAY_PRESSURE"    # market moving away from batting team

        # ── Notes ────────────────────────────────────────────────────────────
        notes = []
        if thin:
            sev = "STRONG" if overround > _STRONG_THIN else "MODERATE"
            notes.append(
                f"{sev} thin market: overround {overround:.1%} "
                f"(normal range 1-3%)"
            )
        if is_stale:
            notes.append(f"Market stale: bat_implied unchanged across "
                         f"last {_STALE_POLLS} polls")
        if order_flow != "NEUTRAL":
            notes.append(
                f"Order flow {order_flow}: bat implied {flow_delta:+.1%} "
                f"across 2 polls"
            )
        if spread_vel > 0.005:
            notes.append(f"Spread WIDENING: overround +{spread_vel:.2%}")
        elif spread_vel < -0.005:
            notes.append(f"Spread TIGHTENING: overround {spread_vel:.2%}")

        return MicrostructureSignal(
            liquidity_score     = liq_score,
            effective_spread    = round(overround, 4),
            spread_velocity     = spread_vel,
            order_flow          = order_flow,
            is_stale            = is_stale,
            thin_market_warning = thin,
            is_live_market      = True,
            notes               = notes,
            flow_delta          = flow_delta,
        )

    def clear_match(self, match_id: str) -> None:
        """Remove history for a finished match."""
        self._history.pop(match_id, None)
