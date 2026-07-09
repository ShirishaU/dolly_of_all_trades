"""
Odds Movement Model — forecasts closing-line direction from in-play price history.

Item 18 fix: closing odds are recorded for CLV but were never predicted.
This module tracks per-match price history and fits a linear trend to
project where odds are heading, enabling:
  - Pre-exit CLV estimation (will my entry likely beat the closing line?)
  - Directional signal (SHORTENING / STABLE / DRIFTING) for exit timing

NOT currently wired into the reduce/exit engine: live_trader.py only prints
the forecast and pushes it to dashboard state — it's never passed into
risk_engine.should_reduce_or_exit()/evaluate_open_positions(), so a
DRIFTING signal does not actually trigger a reduce/exit recommendation
today, despite that being this module's original intent.

Works in implied-probability space (1/bat_odds) rather than decimal odds
because probability drifts more linearly in-play than the nonlinear odds scale.
"""
import math
import time
from collections import deque
from dataclasses import dataclass
from typing import Optional


_MAX_HISTORY   = 12     # keep last 12 polls per match
_STABLE_THRESH = 0.003  # <0.3 pp/min velocity → STABLE
_STRONG_THRESH = 0.015  # >1.5 pp/min → strong directional signal
_MIN_OBS       = 3      # need at least 3 points to fit a trend


@dataclass
class OddsMovementForecast:
    match_id:              str
    current_bat_odds:      float
    predicted_bat_odds:    float   # extrapolated N minutes ahead
    predicted_bat_implied: float   # 1/predicted_bat_odds
    direction:             str     # SHORTENING | STABLE | DRIFTING
    velocity_pp_per_min:   float   # +ve = shortening (prob rising), -ve = drifting
    confidence:            float   # 0.0–1.0 (scales with n_obs and R²)
    minutes_ahead:         float

    def to_dict(self) -> dict:
        return {
            "match_id":              self.match_id,
            "current_bat_odds":      self.current_bat_odds,
            "predicted_bat_odds":    self.predicted_bat_odds,
            "predicted_bat_implied": self.predicted_bat_implied,
            "direction":             self.direction,
            "velocity_pp_per_min":   self.velocity_pp_per_min,
            "confidence":            self.confidence,
            "minutes_ahead":         self.minutes_ahead,
        }


class OddsMovementForecaster:
    """
    Tracks per-match in-play odds sequences and forecasts future prices.

    Usage
    -----
        forecaster.update(match_id, bat_odds)        # on each poll
        fc = forecaster.forecast(match_id, minutes_ahead=10.0)

    If fewer than _MIN_OBS observations exist, forecast() returns None.
    """

    def __init__(self, max_history: int = _MAX_HISTORY):
        self._max = max_history
        # match_id → deque of (timestamp_seconds, bat_odds)
        self._history: dict = {}

    def update(
        self,
        match_id: str,
        bat_odds: float,
        ts: Optional[float] = None,
    ) -> None:
        """Record a new price observation for this match."""
        if ts is None:
            ts = time.time()
        if bat_odds <= 1.0:
            return
        h = self._history.setdefault(match_id, deque(maxlen=self._max))
        h.append((float(ts), float(bat_odds)))

    def forecast(
        self,
        match_id: str,
        minutes_ahead: float = 5.0,
    ) -> Optional[OddsMovementForecast]:
        """
        Fit OLS on implied-probability history and extrapolate forward.

        Returns None if fewer than _MIN_OBS observations are available.
        Confidence = R² * (n_obs / max_history), clamped to [0.0, 1.0].
        """
        h = self._history.get(match_id)
        if not h or len(h) < _MIN_OBS:
            return None

        pts = [(t, 1.0 / odds) for t, odds in h if odds > 1.0]
        if len(pts) < _MIN_OBS:
            return None

        n  = len(pts)
        t0 = pts[0][0]                          # anchor: numerical stability
        xs = [(t - t0) / 60.0 for t, _ in pts]  # minutes since first obs
        ys = [p for _, p in pts]

        # OLS: y = slope * x + intercept
        sx  = sum(xs)
        sy  = sum(ys)
        sxx = sum(x * x for x in xs)
        sxy = sum(x * y for x, y in zip(xs, ys))
        det = n * sxx - sx * sx
        slope     = (n * sxy - sx * sy) / det if abs(det) > 1e-9 else 0.0
        intercept = (sy - slope * sx) / n

        t_last = xs[-1]
        t_proj = t_last + minutes_ahead
        p_proj = max(0.02, min(0.98, intercept + slope * t_proj))

        predicted_bat_odds = round(max(1.01, 1.0 / p_proj), 3)
        current_bat_odds   = h[-1][1]

        # R² for confidence score
        mean_y  = sy / n
        ss_tot  = sum((y - mean_y) ** 2 for y in ys)
        ss_res  = sum((y - (intercept + slope * xs[i])) ** 2 for i, y in enumerate(ys))
        r2      = max(0.0, 1.0 - ss_res / ss_tot) if ss_tot > 1e-9 else 0.0
        conf    = round(r2 * min(1.0, n / self._max), 3)

        velocity_pp_min = round(slope * 100, 4)  # fraction/min → pp/min

        if abs(slope) < _STABLE_THRESH:
            direction = "STABLE"
        elif slope > 0:
            direction = "SHORTENING"   # implied prob rising → odds falling (BACK winning)
        else:
            direction = "DRIFTING"     # implied prob falling → odds lengthening (BACK losing)

        return OddsMovementForecast(
            match_id=match_id,
            current_bat_odds=round(current_bat_odds, 3),
            predicted_bat_odds=predicted_bat_odds,
            predicted_bat_implied=round(p_proj, 4),
            direction=direction,
            velocity_pp_per_min=velocity_pp_min,
            confidence=conf,
            minutes_ahead=float(minutes_ahead),
        )

    def clear(self, match_id: str) -> None:
        """Remove history for a completed/inactive match."""
        self._history.pop(match_id, None)
