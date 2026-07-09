"""
Monte Carlo simulation engine for T20 innings projection.

Simulates the remainder of an innings N times (over-by-over), producing a
full score distribution.  Path-dependent wicket effects are modelled
explicitly — something a static normal distribution cannot capture:

  - Wicket cascade: each wicket reduces subsequent run rate (tail-heavy
    batting sides score less even at the same "current rate")
  - Phase structure: PP/middle/death have distinct run and wicket patterns
  - All-out scenarios: innings can end in <20 overs

All pre-match quality adjustments (batting XI, bowling XI, venue, weather)
are baked into projection.midpoint — this engine uses that as its anchor
and only adds within-innings variance via phase structure + wicket effects.

For 2nd-innings chases: pass target to get win_prob = P(final_score > target).
LiveMatchInfo does not currently provide the target directly; pass it from
the match context when available.
"""
import math
import random
from dataclasses import dataclass
from typing import List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from models.projection_engine import ProjectionRange


# ── Per-over P(wicket falls) by phase ────────────────────────────────────────
# Derived from historical T20 averages (PP ≈ 1.5 wkts per innings, etc.)
_WKT_PROB: dict[str, float] = {
    "PP":     0.22,   # 1.5 wkts per 6-over powerplay
    "MIDDLE": 0.27,   # 2.8 wkts per 9-over middle phase
    "DEATH":  0.30,   # 1.8 wkts per 5-over death phase
}

# Run-rate multiplier indexed by wickets already fallen.
# Models reduced stroke-play as tail-enders enter — key for collapse scenarios.
_WKTS_MULT: list = [
    1.00,  # 0 down
    1.00,  # 1 down
    0.97,  # 2 down
    0.88,  # 3 down
    0.82,  # 4 down
    0.72,  # 5 down
    0.64,  # 6 down
    0.52,  # 7 down
    0.40,  # 8 down
    0.25,  # 9 down (last pair)
]

# Per-phase run variance (total runs across the phase, converted to per-over below)
_PHASE_SIGMA: dict[str, float] = {"PP": 10.0, "MIDDLE": 13.0, "DEATH": 11.0}
_PHASE_OVERS: dict[str, int]   = {"PP": 6,    "MIDDLE": 9,     "DEATH": 5}
_PHASE_KEY:   dict[str, str]   = {"PP": "pp", "MIDDLE": "middle", "DEATH": "death"}


def _phase_of(over_1idx: int) -> str:
    if over_1idx <= 6:
        return "PP"
    if over_1idx <= 15:
        return "MIDDLE"
    return "DEATH"


@dataclass
class SimulationResult:
    n_sims:      int
    mean:        float
    std:         float
    p10:         int
    p25:         int
    median:      int
    p75:         int
    p90:         int
    win_prob:    float        # P(score > target); 0.5 if no target given
    all_out_pct: float        # fraction of sims that ended all out
    target:      Optional[int] = None

    def summary(self) -> str:
        base = (
            f"MC({self.n_sims}):  mean {self.mean:.0f}  σ {self.std:.0f}  "
            f"[P10={self.p10}  P25={self.p25}  med={self.median}  "
            f"P75={self.p75}  P90={self.p90}]  "
            f"all-out {self.all_out_pct:.0%}"
        )
        if self.target is not None:
            base += f"\n  Chase {self.target}: win prob {self.win_prob:.1%}"
        return base

    def to_dict(self) -> dict:
        return {
            "n_sims":      self.n_sims,
            "mean":        round(self.mean, 1),
            "std":         round(self.std, 1),
            "p10":         self.p10,
            "p25":         self.p25,
            "median":      self.median,
            "p75":         self.p75,
            "p90":         self.p90,
            "win_prob":    round(self.win_prob, 4),
            "all_out_pct": round(self.all_out_pct, 3),
            "target":      self.target,
        }


def _pct(sorted_scores: List[int], p: float) -> int:
    idx = max(0, min(len(sorted_scores) - 1, int(p * len(sorted_scores))))
    return sorted_scores[idx]


def simulate(
    projection:      "ProjectionRange",
    current_over:    float        = 0.0,
    current_score:   int          = 0,
    current_wickets: int          = 0,
    target:          Optional[int] = None,
    n_sims:          int          = 1000,
    seed:            Optional[int] = None,
) -> SimulationResult:
    """
    Monte Carlo simulation of a T20 innings from its current state.

    projection:      output of calculate_projection() — midpoint is the anchor
    current_over:    overs completed (0 = pre-match)
    current_score:   runs scored so far
    current_wickets: wickets fallen so far
    target:          2nd-innings total to beat (None for 1st innings)
    n_sims:          number of simulations (default 1000, ~30 ms pure Python)
    seed:            fix for reproducible unit tests; leave None for live use
    """
    if seed is not None:
        random.seed(seed)

    overs_done      = int(current_over)
    overs_remaining = max(0, 20 - overs_done)

    if overs_remaining == 0:
        wp = 1.0 if (target is not None and current_score > target) else 0.0
        return SimulationResult(
            n_sims=1, mean=float(current_score), std=0.0,
            p10=current_score, p25=current_score, median=current_score,
            p75=current_score, p90=current_score,
            win_prob=wp, all_out_pct=0.0, target=target,
        )

    # ── Build per-over mu / sigma / wicket-prob for remaining overs ───────────
    from config import LEAGUE_PHASE_AVERAGES, CURRENT_SEASON_PHASE_AVGS

    phases = (
        CURRENT_SEASON_PHASE_AVGS.get(projection.league)
        or LEAGUE_PHASE_AVERAGES.get(projection.league)
        or LEAGUE_PHASE_AVERAGES["UNKNOWN"]
    )

    raw_mu:    list = []
    sigma_ov:  list = []
    wkt_prob:  list = []

    for ov in range(overs_done + 1, 21):   # 1-indexed overs still to be bowled
        ph    = _phase_of(ov)
        ph_ov = _PHASE_OVERS[ph]
        raw_mu.append(phases[_PHASE_KEY[ph]] / ph_ov)
        sigma_ov.append(_PHASE_SIGMA[ph] / math.sqrt(ph_ov))
        wkt_prob.append(_WKT_PROB[ph])

    # Scale raw_mu so that the SIMULATED mean (after wicket penalties are applied)
    # equals expected_remaining.  Without correction, wicket penalties cause the
    # simulated mean to undershoot the projection midpoint by ~10-15%.
    #
    # Correction: trace the expected wicket count at each remaining over and
    # compute the time-weighted average of _WKTS_MULT.  Dividing by this gives
    # the inflate factor that makes simulated_mean = expected_remaining.
    expected_remaining = max(0.0, float(projection.midpoint) - current_score)

    running_wkts   = float(current_wickets)
    total_wkt_mult = 0.0
    for i in range(overs_remaining):
        total_wkt_mult += _WKTS_MULT[min(int(running_wkts), 9)]
        running_wkts    = min(running_wkts + wkt_prob[i], 9.5)
    avg_wkt_mult = total_wkt_mult / overs_remaining if overs_remaining > 0 else 1.0
    expected_remaining_adj = expected_remaining / avg_wkt_mult if avg_wkt_mult > 0 else expected_remaining

    raw_total = sum(raw_mu)
    if raw_total > 0:
        scale = expected_remaining_adj / raw_total
        per_over_mu = [x * scale for x in raw_mu]
    else:
        per_over_mu = raw_mu[:]

    # ── Monte Carlo inner loop ────────────────────────────────────────────────
    scores:        List[int] = []
    all_out_count: int       = 0

    for _ in range(n_sims):
        score   = float(current_score)
        wkts    = current_wickets
        all_out = False

        for i in range(overs_remaining):
            if all_out:
                break
            wkt_mult = _WKTS_MULT[min(wkts, 9)]
            runs     = random.gauss(per_over_mu[i] * wkt_mult, sigma_ov[i])
            score   += max(0.0, runs)

            if random.random() < wkt_prob[i]:
                wkts += 1
                if wkts >= 10:
                    all_out = True
                    all_out_count += 1

        scores.append(round(score))

    scores.sort()
    n   = len(scores)
    avg = sum(scores) / n
    std = math.sqrt(sum((s - avg) ** 2 for s in scores) / n)

    win_prob = 0.5
    if target is not None:
        win_prob = sum(1 for s in scores if s > target) / n

    return SimulationResult(
        n_sims      = n_sims,
        mean        = round(avg, 1),
        std         = round(std, 1),
        p10         = _pct(scores, 0.10),
        p25         = _pct(scores, 0.25),
        median      = _pct(scores, 0.50),
        p75         = _pct(scores, 0.75),
        p90         = _pct(scores, 0.90),
        win_prob    = round(win_prob, 4),
        all_out_pct = round(all_out_count / n_sims, 3),
        target      = target,
    )
