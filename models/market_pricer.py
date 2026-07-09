"""
Multi-market pricing from a ProjectionRange.

Converts score projection (midpoint + range-derived sigma) and win
probability into fair decimal odds for several T20 markets:

  Match winner
    - Fair odds: 1/prob (no overround/vig)
    - Confidence-adjusted odds: win prob shrunk toward 50/50 by the model's
      confidence score — expresses genuine model uncertainty. A 65% call at
      40% confidence becomes ~56%; at 80% confidence becomes ~62%.

  Innings total O/U (any line)
    - Fits a normal distribution to the score projection band.
      σ = (high - low) / 1.87  (projection bands target 65% coverage,
      which corresponds to ±0.935σ for a standard normal).

  Powerplay total O/U (overs 1-6 / first 25 balls for THE_HUNDRED)
    - Uses league phase average PP runs as mu.
    - σ from empirical per-league estimates.

  First-10-overs total O/U
    - mu = pp_mu + middle_mu × (4/9)   (PP + first 4 of 9 middle overs)
    - σ = sqrt(pp_sigma² + partial_middle_sigma²)
"""
import math
from dataclasses import dataclass
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from models.projection_engine import ProjectionRange


# ── Normal CDF (no scipy dependency) ────────────────────────────────────────
# Abramowitz & Stegun 26.2.17; max absolute error ≈ 7.5 × 10⁻⁸.
def _ncdf(x: float) -> float:
    """Standard normal CDF."""
    if x >= 0:
        t   = 1.0 / (1.0 + 0.2316419 * x)
        pdf = 0.3989422804 * math.exp(-0.5 * x * x)
        poly = t * (0.319381530
               + t * (-0.356563782
               + t * (1.781477937
               + t * (-1.821255978
               + t * 1.330274429))))
        return 1.0 - pdf * poly
    return 1.0 - _ncdf(-x)


def _ou_prices(mu: float, sigma: float, line: float) -> dict:
    """
    Fair Over/Under probabilities and decimal odds given N(mu, sigma).

    Clamps probabilities to [0.02, 0.98] so odds are always finite.
    YES = score exceeds line; NO = score at or below line.
    """
    if sigma <= 0:
        return {"yes_prob": 0.5, "no_prob": 0.5, "fair_yes": 2.0, "fair_no": 2.0}
    z        = (line - mu) / sigma
    no_prob  = round(_ncdf(z), 4)
    yes_prob = round(1.0 - no_prob, 4)
    yes_prob = max(0.02, min(0.98, yes_prob))
    no_prob  = max(0.02, min(0.98, 1.0 - yes_prob))
    return {
        "yes_prob": yes_prob,
        "no_prob":  no_prob,
        "fair_yes": round(1.0 / yes_prob, 3),
        "fair_no":  round(1.0 / no_prob,  3),
    }


# Per-league powerplay sigma (runs, empirical; T20 = overs 1-6, 100-ball = first 25 balls)
_PP_SIGMA: dict[str, float] = {
    "IPL":          10.5,
    "PSL":          10.0,
    "T20_BLAST":     9.0,
    "THE_HUNDRED":   7.5,   # 25-ball powerplay is shorter → less variance
    "BBL":           9.5,
    "SA20":         10.0,
    "MLC":          11.0,
    "CPL":          10.5,
    "ILT20":        10.0,
    "TG20":         11.0,
    "T20_MUMBAI":   10.5,
}
_PP_SIGMA_DEFAULT = 10.0

# Partial-middle sigma (overs 7-10 in a T20 = 4/9 of middle phase ≈ 8 runs std dev)
_PARTIAL_MID_SIGMA = 8.0


@dataclass
class MarketSheet:
    """
    Fair prices for all T20 markets derived from one innings projection.

    All odds are decimal (>1.0). All probabilities are 0.0–1.0 fractions.
    """
    # ── Match winner ──────────────────────────────────────────────────────────
    batting_win_prob:          float   # raw model win probability
    bowling_win_prob:          float   # = 1 − batting_win_prob
    fair_bat_odds:             float   # 1 / batting_win_prob
    fair_bowl_odds:            float   # 1 / bowling_win_prob
    confidence_adj_bat_odds:   float   # prob shrunk toward 50/50 by confidence
    confidence_adj_bowl_odds:  float

    # ── Innings total ─────────────────────────────────────────────────────────
    innings_mu:         float  # projected midpoint (model's "fair line")
    innings_sigma:      float  # estimated score std dev
    innings_fair_line:  float  # mu rounded to nearest 0.5 (standard betting line)

    # ── Powerplay total ───────────────────────────────────────────────────────
    pp_mu:    float
    pp_sigma: float

    # ── First-10-overs total ──────────────────────────────────────────────────
    f10_mu:    float
    f10_sigma: float

    # ── Metadata ─────────────────────────────────────────────────────────────
    league:     str
    confidence: float

    # ── Pricing helpers ───────────────────────────────────────────────────────
    def price_innings_ou(self, line: float) -> dict:
        """Fair YES/NO prices for any innings total O/U line.
        Returns {yes_prob, no_prob, fair_yes, fair_no}."""
        return _ou_prices(self.innings_mu, self.innings_sigma, line)

    def price_pp_ou(self, line: float) -> dict:
        """Fair YES/NO prices for any powerplay total O/U line."""
        return _ou_prices(self.pp_mu, self.pp_sigma, line)

    def price_f10_ou(self, line: float) -> dict:
        """Fair YES/NO prices for any first-10-overs O/U line."""
        return _ou_prices(self.f10_mu, self.f10_sigma, line)

    def generate_ou_schedule(self, step: float = 5.0) -> dict:
        """
        Full O/U probability schedule at every `step`-run interval.

        Returns {line → {yes_prob, no_prob, fair_yes, fair_no}} for lines
        spanning mu ± 2.5σ, aligned to .5-run intervals (standard Betfair
        spacing).  Clamps to [50.5, 349.5] — no T20 innings goes outside.
        """
        sigma = self.innings_sigma
        # Snap to the nearest .5-line at or below (mu - 2.5σ)
        start_line = math.floor((self.innings_mu - 2.5 * sigma - 0.5) / step) * step + 0.5
        end_line   = math.ceil( (self.innings_mu + 2.5 * sigma - 0.5) / step) * step + 0.5
        start_line = max(50.5, start_line)
        end_line   = min(349.5, end_line)

        schedule: dict[float, dict] = {}
        line = start_line
        while line <= end_line + 0.01:   # +0.01 guards float rounding drift
            schedule[line] = self.price_innings_ou(line)
            line = round(line + step, 1)
        return schedule

    def to_dict(self) -> dict:
        """Serialisable snapshot for logging / dashboard."""
        return {
            "batting_win_prob":         self.batting_win_prob,
            "bowling_win_prob":         self.bowling_win_prob,
            "fair_bat_odds":            self.fair_bat_odds,
            "fair_bowl_odds":           self.fair_bowl_odds,
            "confidence_adj_bat_odds":  self.confidence_adj_bat_odds,
            "confidence_adj_bowl_odds": self.confidence_adj_bowl_odds,
            "innings_fair_line":        self.innings_fair_line,
            "innings_mu":               self.innings_mu,
            "innings_sigma":            self.innings_sigma,
            "pp_mu":                    self.pp_mu,
            "pp_sigma":                 self.pp_sigma,
            "f10_mu":                   self.f10_mu,
            "f10_sigma":                self.f10_sigma,
            "league":                   self.league,
            "confidence":               self.confidence,
        }


def compute_market_sheet(projection: "ProjectionRange") -> MarketSheet:
    """
    Derive fair market prices from a ProjectionRange.

    Innings sigma formula:
        The projection [low, high] band targets ≈65% coverage, which for a
        normal distribution corresponds to ±0.935σ (since Φ(0.935)=0.825,
        giving 65% probability mass).  Rearranging:
            σ = (high − low) / (2 × 0.935) = (high − low) / 1.87

    Confidence shrinkage:
        adj_prob = 0.5 + (win_prob − 0.5) × confidence
        A 65% win call at 40% confidence → adj = 50% + 15% × 0.4 = 56%.
        A 65% call at 90% confidence → adj = 50% + 15% × 0.9 = 63.5%.
        This correctly inflates odds (reduces edge) when confidence is low.
    """
    from config import LEAGUE_PHASE_AVERAGES, CURRENT_SEASON_PHASE_AVGS

    win_prob  = max(0.02, min(0.98, projection.batting_team_win_prob))
    lose_prob = 1.0 - win_prob
    conf      = max(0.0, min(1.0, projection.confidence))

    # ── Match winner ──────────────────────────────────────────────────────────
    fair_bat  = round(1.0 / win_prob,  3)
    fair_bowl = round(1.0 / lose_prob, 3)

    adj_bat_prob = max(0.02, min(0.98, 0.5 + (win_prob - 0.5) * conf))
    adj_bowl_prob = max(0.02, min(0.98, 1.0 - adj_bat_prob))
    cadj_bat  = round(1.0 / adj_bat_prob,  3)
    cadj_bowl = round(1.0 / adj_bowl_prob, 3)

    # ── Innings total ─────────────────────────────────────────────────────────
    innings_mu    = float(projection.midpoint)
    raw_sigma     = (projection.high - projection.low) / 1.87
    innings_sigma = round(max(10.0, raw_sigma), 1)   # floor: never over-confident
    innings_fair_line = round(innings_mu * 2) / 2.0  # nearest 0.5

    # ── Powerplay & first-10 ─────────────────────────────────────────────────
    league = projection.league
    phases = (CURRENT_SEASON_PHASE_AVGS.get(league)
              or LEAGUE_PHASE_AVERAGES.get(league)
              or LEAGUE_PHASE_AVERAGES["UNKNOWN"])

    pp_mu    = float(phases.get("pp", 48))
    pp_sigma = float(_PP_SIGMA.get(league, _PP_SIGMA_DEFAULT))

    mid_mu  = float(phases.get("middle", 52))
    f10_mu  = round(pp_mu + mid_mu * (4.0 / 9.0), 1)
    f10_sigma = round(math.sqrt(pp_sigma ** 2 + _PARTIAL_MID_SIGMA ** 2), 1)

    return MarketSheet(
        batting_win_prob=round(win_prob,  4),
        bowling_win_prob=round(lose_prob, 4),
        fair_bat_odds=fair_bat,
        fair_bowl_odds=fair_bowl,
        confidence_adj_bat_odds=cadj_bat,
        confidence_adj_bowl_odds=cadj_bowl,
        innings_mu=round(innings_mu, 1),
        innings_sigma=innings_sigma,
        innings_fair_line=innings_fair_line,
        pp_mu=round(pp_mu, 1),
        pp_sigma=round(pp_sigma, 1),
        f10_mu=f10_mu,
        f10_sigma=f10_sigma,
        league=league,
        confidence=round(conf, 3),
    )
