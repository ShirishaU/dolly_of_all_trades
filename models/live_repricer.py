"""
Dynamic win-probability repricing for in-play T20 matches.

Tracks win probability history per match across polls and computes a
velocity/momentum signal. Used to detect momentum breakouts — e.g. a
collapse building faster than the physics model captures within one poll.

Key outputs per update():
  velocity:           Δwin_prob per over  (>0 = batting team gaining)
  momentum_label:     SURGING | RISING | STEADY | FALLING | COLLAPSING
  adjusted_win_prob:  win_prob nudged by velocity (max ±2 pp adjustment)
  confidence_penalty: subtract from projection.confidence for volatile matches
"""
from collections import deque
from dataclasses import dataclass, field
import time


# ── Velocity thresholds (fraction of win_prob change per over) ──────────────
_SURGE_THRESHOLD    =  0.04   # >+4 pp/over → SURGING
_RISING_THRESHOLD   =  0.02   # >+2 pp/over → RISING
_FALLING_THRESHOLD  = -0.02   # <-2 pp/over → FALLING
_COLLAPSE_THRESHOLD = -0.04   # <-4 pp/over → COLLAPSING

_MAX_ADJ           = 0.02    # cap velocity nudge at ±2 pp win prob
_MIN_DELTA_OVER    = 0.5     # need at least half an over between data points

# Win-prob swing thresholds → confidence penalty
_HIGH_VOL_SWING    = 0.20    # ≥20 pp swing → -15 pp confidence
_MED_VOL_SWING     = 0.12    # ≥12 pp swing → -8 pp confidence

_MAX_HISTORY       = 6       # keep last 6 readings per match (~3 min at 30s)


@dataclass
class RepricerOutput:
    adjusted_win_prob:  float
    raw_win_prob:       float
    velocity:           float        # pp/over; positive = batting team gaining
    momentum_label:     str          # SURGING | RISING | STEADY | FALLING | COLLAPSING
    confidence_penalty: float        # 0.0–0.15; caller subtracts from projection.confidence
    notes:              list = field(default_factory=list)


class DynamicRepricer:
    """
    Module-level singleton: one instance per live-trader process, handling
    all concurrent matches keyed by match_id.

    History auto-resets when overs go backwards (new innings detected).
    """

    def __init__(self):
        # match_id → deque of (timestamp: float, over: float, win_prob: float)
        self._history: dict[str, deque] = {}

    def _get_hist(self, match_id: str) -> deque:
        if match_id not in self._history:
            self._history[match_id] = deque(maxlen=_MAX_HISTORY)
        return self._history[match_id]

    def update(
        self,
        match_id: str,
        current_over: float,
        win_prob: float,
    ) -> RepricerOutput:
        """
        Record a new (over, win_prob) data point and return repricing output.

        current_over: overs completed as float (e.g. 10.0 = end of 10th over)
        win_prob:     batting team win probability (0.0–1.0) from physics model
        """
        hist = self._get_hist(match_id)

        # New innings: reset history when overs go backwards
        if hist and current_over < hist[-1][1] - 0.5:
            hist.clear()

        hist.append((time.time(), current_over, win_prob))

        # Not enough history for velocity — return neutral output
        if len(hist) < 2:
            return RepricerOutput(
                adjusted_win_prob=win_prob,
                raw_win_prob=win_prob,
                velocity=0.0,
                momentum_label="STEADY",
                confidence_penalty=0.0,
            )

        # ── Weighted velocity across the last 3 data points ──────────────────
        # Later intervals carry more weight (index = recency rank starting at 1).
        points = list(hist)[-3:]
        velocities, weights = [], []
        for i in range(1, len(points)):
            _, o_prev, p_prev = points[i - 1]
            _, o_curr, p_curr = points[i]
            d_over = o_curr - o_prev
            if d_over >= _MIN_DELTA_OVER:
                velocities.append((p_curr - p_prev) / d_over)
                weights.append(float(i))

        if not velocities:
            velocity = 0.0
        elif len(velocities) == 1:
            velocity = velocities[0]
        else:
            total_w = sum(weights)
            velocity = sum(v * w for v, w in zip(velocities, weights)) / total_w

        # ── Momentum label ────────────────────────────────────────────────────
        if velocity >= _SURGE_THRESHOLD:
            label = "SURGING"
        elif velocity >= _RISING_THRESHOLD:
            label = "RISING"
        elif velocity <= _COLLAPSE_THRESHOLD:
            label = "COLLAPSING"
        elif velocity <= _FALLING_THRESHOLD:
            label = "FALLING"
        else:
            label = "STEADY"

        # ── Velocity-based win prob adjustment ────────────────────────────────
        # Linear scale: 0 at ±2 pp/over → _MAX_ADJ at ±4 pp/over and above.
        v_mag = abs(velocity)
        if v_mag < _RISING_THRESHOLD:
            vel_adj = 0.0
        else:
            scale = min(1.0, (v_mag - _RISING_THRESHOLD) /
                        (_SURGE_THRESHOLD - _RISING_THRESHOLD))
            vel_adj = scale * _MAX_ADJ * (1.0 if velocity > 0 else -1.0)

        adjusted = round(max(0.02, min(0.98, win_prob + vel_adj)), 4)

        # ── Confidence penalty for volatile matches ───────────────────────────
        all_probs = [p for (_, _, p) in hist]
        swing = max(all_probs) - min(all_probs)
        if swing >= _HIGH_VOL_SWING:
            conf_penalty = 0.15
        elif swing >= _MED_VOL_SWING:
            conf_penalty = 0.08
        else:
            conf_penalty = 0.0

        # ── Notes for terminal / dashboard ────────────────────────────────────
        notes = []
        if label in ("SURGING", "COLLAPSING"):
            notes.append(
                f"Momentum {label}: {velocity:+.1%}/over "
                f"→ win prob adj {adjusted:.1%} (was {win_prob:.1%})"
            )
        elif label in ("RISING", "FALLING") and abs(vel_adj) > 0.005:
            notes.append(
                f"Momentum {label}: {velocity:+.1%}/over → adj {adjusted:.1%}"
            )
        if conf_penalty > 0.0:
            notes.append(
                f"Volatility: win-prob swung {swing:.0%} → "
                f"−{conf_penalty:.0%} confidence"
            )

        return RepricerOutput(
            adjusted_win_prob=adjusted,
            raw_win_prob=round(win_prob, 4),
            velocity=round(velocity, 4),
            momentum_label=label,
            confidence_penalty=round(conf_penalty, 3),
            notes=notes,
        )

    def clear_match(self, match_id: str) -> None:
        """Remove history for a match that has ended (optional)."""
        self._history.pop(match_id, None)
