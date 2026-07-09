"""
Live Innings Hedging Engine
===========================
Makes sequential YES/NO calls on the bookmaker's 20-over runs line throughout
a 1st innings. Sizes each bet so the combined P&L profile is positive across
the widest possible score range.

HOW IT WORKS
------------
Every significant event (wicket, exceptional over, line movement) triggers
recommend(). The engine:
  1. Computes P(score > line) and P(score ≤ line) from the current projection
  2. Calculates EV for each direction
  3. Picks the higher-EV side
  4. Sizes the bet to:
     a. Maximise the worst-case (floor) P&L across all possible final scores
     b. Stay within Kelly and total-exposure limits

After ~20-30 bets you end up with a "book" that looks like a step-function
P&L graph. The goal is to keep that graph above zero (or at least flat) across
the most likely score band (roughly mid ± 40 runs).

USAGE (until live API is wired up)
-----------------------------------
    engine = HedgingEngine(bankroll=1000)

    # Each ball or trigger event:
    rec = engine.recommend(
        current_over=3.2,
        current_score=38,
        current_wickets=0,
        line_yes=192,           # bookie's ask price (you pay this to go YES)
        line_no=190,            # bookie's bid price (you pay this to go NO)
        odds_yes=1.90,          # decimal odds for YES
        odds_no=1.90,
        projection_mid=196,
        projection_low=166,
        projection_high=226,
        confidence=0.68,
    )
    print(rec["reason"])
    print(engine.pnl_grid())

    # After placing the bet:
    engine.record_bet(**rec["bet_to_place"])

    # At end of innings:
    print(engine.final_settlement(actual_score=201))
"""

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Dict


# ─────────────────────────────────────────────────────────────────────────────
# Data structures
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class HedgeBet:
    """A single YES or NO position on the runs line."""
    over: float          # innings over when placed (e.g. 3.2)
    line: float          # runs threshold
    direction: str       # "YES" (score > line) or "NO" (score ≤ line)
    stake: float         # amount risked
    decimal_odds: float  # e.g. 1.90 → win = stake × 0.90 profit
    projection_mid: int  # model projection at time of bet
    confidence: float    # model confidence 0-1

    @property
    def payout(self) -> float:
        """Profit if this bet wins."""
        return round(self.stake * (self.decimal_odds - 1), 2)

    def result(self, final_score: int) -> float:
        """Net P&L for this individual bet given the final score."""
        won = (final_score > self.line) if self.direction == "YES" else (final_score <= self.line)
        return self.payout if won else -self.stake

    def __str__(self):
        return (
            f"Ov {self.over:.1f} | {self.direction} @ {self.line} | "
            f"£{self.stake:.0f} @ {self.decimal_odds} | proj was {self.projection_mid}"
        )


class HedgeBook:
    """Tracks all positions and computes the running P&L profile."""

    def __init__(self, bankroll: float):
        self.bankroll = bankroll
        self.bets: List[HedgeBet] = []

    def add(self, bet: HedgeBet):
        self.bets.append(bet)

    # ── P&L maths ──────────────────────────────────────────────────────────

    def pnl_at_score(self, score: int) -> float:
        return sum(b.result(score) for b in self.bets)

    def pnl_profile(self, lo: int = 80, hi: int = 300) -> Dict[int, float]:
        return {s: self.pnl_at_score(s) for s in range(lo, hi + 1)}

    def worst_case(self) -> Tuple[float, int]:
        if not self.bets:
            return 0.0, 0
        profile = self.pnl_profile()
        ws = min(profile, key=profile.__getitem__)
        return round(profile[ws], 2), ws

    def best_case(self) -> Tuple[float, int]:
        if not self.bets:
            return 0.0, 0
        profile = self.pnl_profile()
        bs = max(profile, key=profile.__getitem__)
        return round(profile[bs], 2), bs

    def profit_range(self) -> Tuple[int, int]:
        """Score band where net P&L is positive."""
        if not self.bets:
            return 0, 0
        profile = self.pnl_profile()
        pos = [s for s, v in profile.items() if v > 0]
        return (min(pos), max(pos)) if pos else (0, 0)

    def total_staked(self) -> float:
        return round(sum(b.stake for b in self.bets), 2)

    def summary(self) -> dict:
        wc, ws = self.worst_case()
        bc, bs = self.best_case()
        lo, hi = self.profit_range()
        return {
            "bets":         len(self.bets),
            "total_staked": self.total_staked(),
            "worst_pnl":    wc,
            "worst_score":  ws,
            "best_pnl":     bc,
            "best_score":   bs,
            "profit_range": f"{lo}–{hi}" if lo else "none yet",
        }


# ─────────────────────────────────────────────────────────────────────────────
# Core engine
# ─────────────────────────────────────────────────────────────────────────────

class HedgingEngine:
    """
    Recommends YES/NO bets on the live runs line throughout a 1st innings.

    Parameters
    ----------
    bankroll : float
        Total capital for this innings session.
    max_exposure_pct : float
        Max fraction of bankroll to risk in total across all bets (default 30%).
    kelly_fraction : float
        Fractional Kelly multiplier — 0.25 = conservative (default).
    min_edge_runs : int
        Minimum gap (runs) between projection and line before betting.
    rebet_threshold : int
        Minimum change in projection (runs) before recommending another bet.
    """

    def __init__(
        self,
        bankroll: float,
        max_exposure_pct: float = 0.30,
        kelly_fraction: float = 0.25,
        min_edge_runs: int = 4,
        rebet_threshold: int = 8,
    ):
        self.bankroll = bankroll
        self.max_exposure_pct = max_exposure_pct
        self.kelly_fraction = kelly_fraction
        self.min_edge_runs = min_edge_runs
        self.rebet_threshold = rebet_threshold

        self.book = HedgeBook(bankroll)
        self._last_bet_projection: Optional[int] = None
        self._calls: int = 0

    # ── Probability helpers ─────────────────────────────────────────────────

    @staticmethod
    def _norm_cdf(z: float) -> float:
        return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))

    def _p_yes(self, line: float, proj: int, sigma: float) -> float:
        """P(final_score > line) under Normal(proj, sigma²)."""
        return 1.0 - self._norm_cdf((line - proj) / max(sigma, 1))

    def _p_no(self, line: float, proj: int, sigma: float) -> float:
        """P(final_score ≤ line)."""
        return self._norm_cdf((line - proj) / max(sigma, 1))

    # ── Stake sizing ────────────────────────────────────────────────────────

    def _kelly_stake(self, p_win: float, decimal_odds: float) -> float:
        b = decimal_odds - 1.0
        if b <= 0 or p_win <= 0:
            return 0.0
        raw_kelly = (p_win * b - (1.0 - p_win)) / b
        if raw_kelly <= 0:
            return 0.0
        return self.bankroll * raw_kelly * self.kelly_fraction

    def _maximin_stake(self, direction: str, line: float, decimal_odds: float) -> float:
        """
        Find the stake that maximises the floor (worst-case P&L) across all scores.
        Iterates over candidate stake sizes and picks the one that lifts the floor most.
        """
        current_floor = self.book.worst_case()[0]
        best_stake = 0.0
        best_floor = current_floor

        for pct in [0.01, 0.02, 0.03, 0.05, 0.07, 0.10, 0.15, 0.20, 0.25, 0.30]:
            trial = self.bankroll * pct
            if trial < 1:
                continue
            trial_bet = HedgeBet(
                over=0, line=line, direction=direction,
                stake=trial, decimal_odds=decimal_odds,
                projection_mid=0, confidence=0,
            )
            trial_floor = min(
                self.book.pnl_at_score(s) + trial_bet.result(s)
                for s in range(80, 301)
            )
            if trial_floor > best_floor:
                best_floor = trial_floor
                best_stake = trial

        return best_stake

    # ── Main recommendation ─────────────────────────────────────────────────

    def recommend(
        self,
        current_over: float,
        current_score: int,
        current_wickets: int,
        line_yes: float,
        line_no: float,
        odds_yes: float,
        odds_no: float,
        projection_mid: int,
        projection_low: int,
        projection_high: int,
        confidence: float,
        force: bool = False,
    ) -> dict:
        """
        Evaluate the current line and return a recommendation.

        Parameters
        ----------
        current_over    : innings progress (e.g. 6.3 = 3 balls into 7th over)
        current_score   : runs on board right now
        current_wickets : wickets fallen
        line_yes        : bookmaker's YES price (the ask — higher number)
        line_no         : bookmaker's NO price  (the bid — lower number)
        odds_yes        : decimal odds for YES side (e.g. 1.90)
        odds_no         : decimal odds for NO  side (e.g. 1.90)
        projection_mid  : model's projected final score (midpoint)
        projection_low  : model's low end
        projection_high : model's high end
        confidence      : model confidence 0–1
        force           : bypass the rebet_threshold guard (e.g. after a wicket)

        Returns
        -------
        dict with keys:
          direction     : "YES" | "NO" | "PASS"
          line          : which line was used
          stake         : recommended stake (0 if PASS)
          reason        : human-readable explanation
          bet_to_place  : kwargs ready to pass to record_bet()
          book_summary  : current P&L profile summary
          p_win         : win probability for the recommended bet
          ev            : expected value per unit staked
        """
        self._calls += 1
        sigma = max(10, (projection_high - projection_low) / 2)

        # ── Guard: reject a degenerate/unset line ─────────────────────────
        # Both current callers already validate their line source before
        # calling recommend(), so this isn't reachable today — but a
        # line <= 0 flowing into _p_yes/_p_no wouldn't crash (no division by
        # line), it'd silently compute P(final_score > 0) ≈ 1.0 and produce
        # a confidently-wrong, fully-staked YES recommendation. Defend here
        # too rather than trust every future caller to re-derive the guard.
        if line_yes <= 0 or line_no <= 0:
            return self._pass(f"Invalid line (yes={line_yes}, no={line_no}) — refusing to bet on it")

        # ── Guard: don't spam bets when projection is stable ─────────────
        if (
            not force
            and self._last_bet_projection is not None
            and abs(projection_mid - self._last_bet_projection) < self.rebet_threshold
            and len(self.book.bets) > 0
        ):
            return self._pass(
                f"Projection stable ({projection_mid} vs last bet at {self._last_bet_projection}) "
                f"— need {self.rebet_threshold}+ run shift to rebet"
            )

        # ── Evaluate EV on both sides ─────────────────────────────────────
        p_y  = self._p_yes(line_yes, projection_mid, sigma)
        p_n  = self._p_no(line_no,  projection_mid, sigma)
        ev_y = p_y * (odds_yes - 1) - (1 - p_y)
        ev_n = p_n * (odds_no  - 1) - (1 - p_n)

        # ── Minimum edge check ────────────────────────────────────────────
        edge_yes = projection_mid - line_yes   # positive → model above line → YES edge
        edge_no  = line_no - projection_mid    # positive → model below line → NO  edge

        if ev_y <= 0 and ev_n <= 0:
            return self._pass(
                f"No edge — proj {projection_mid} vs line {line_no}/{line_yes} | "
                f"EV YES {ev_y:+.1%}, EV NO {ev_n:+.1%}"
            )

        # ── Pick direction ────────────────────────────────────────────────
        if ev_y >= ev_n:
            direction, line, odds, ev, p_win, edge = "YES", line_yes, odds_yes, ev_y, p_y, edge_yes
        else:
            direction, line, odds, ev, p_win, edge = "NO", line_no, odds_no, ev_n, p_n, edge_no

        # ── Minimum edge check ────────────────────────────────────────────
        # A positive EV alone can come from just a 1-2 run gap combined with
        # a favorable odds/sigma combination — exactly the noisy, low-
        # confidence regime min_edge_runs exists to filter out. It's
        # documented in this class's own docstring as a real safety rail but
        # was computed (edge_yes/edge_no above) and never actually checked —
        # not bypassed by `force`, since that flag's documented scope is the
        # rebet_threshold staleness guard specifically, not edge quality; a
        # wicket falling doesn't make a thin-edge bet a good idea.
        if edge < self.min_edge_runs:
            return self._pass(
                f"Edge too thin ({edge:+.1f} runs, need {self.min_edge_runs}+) — "
                f"proj {projection_mid} vs line {line_no}/{line_yes} | EV {ev:+.1%}"
            )

        # ── Exposure guard ────────────────────────────────────────────────
        remaining_capacity = self.bankroll * self.max_exposure_pct * 6 - self.book.total_staked()
        if remaining_capacity <= self.bankroll * 0.01:
            return self._pass(f"Exposure limit reached (staked £{self.book.total_staked():.0f})")

        # ── Size: take the larger of Kelly and maximin ────────────────────
        k_stake = self._kelly_stake(p_win, odds)
        m_stake = self._maximin_stake(direction, line, odds)
        stake   = max(k_stake, m_stake)
        stake   = max(stake, self.bankroll * 0.01)      # floor: at least 1%
        stake   = min(stake, remaining_capacity)
        stake   = round(stake, 2)

        bet_kwargs = dict(
            over=current_over,
            line=line,
            direction=direction,
            stake=stake,
            decimal_odds=odds,
            projection_mid=projection_mid,
            confidence=confidence,
        )

        wc, ws = self.book.worst_case()
        reason = (
            f"Ov {current_over:.1f} | {current_score}/{current_wickets}w | "
            f"Proj {projection_mid} ({projection_low}–{projection_high}) | "
            f"Line {line_no}/{line_yes} → {direction} @ {line} | "
            f"p_win {p_win:.0%} | EV {ev:+.1%} | stake £{stake:.0f} | "
            f"Book floor: £{wc:.0f} @ score {ws}"
        )

        return {
            "direction":    direction,
            "line":         line,
            "odds":         odds,
            "stake":        stake,
            "p_win":        round(p_win, 3),
            "ev":           round(ev, 4),
            "reason":       reason,
            "bet_to_place": bet_kwargs,
            "book_summary": self.book.summary(),
        }

    def record_bet(
        self,
        over: float,
        line: float,
        direction: str,
        stake: float,
        decimal_odds: float,
        projection_mid: int,
        confidence: float,
        **_,  # absorb any extra kwargs from recommend()
    ):
        """Call this after the bet is placed to update the book."""
        self.book.add(HedgeBet(
            over=over, line=line, direction=direction,
            stake=stake, decimal_odds=decimal_odds,
            projection_mid=projection_mid, confidence=confidence,
        ))
        self._last_bet_projection = projection_mid

    def final_settlement(self, actual_score: int) -> dict:
        """Call at end of innings with the actual final score."""
        pnl = self.book.pnl_at_score(actual_score)
        bets_won  = sum(1 for b in self.book.bets if b.result(actual_score) > 0)
        bets_lost = len(self.book.bets) - bets_won
        return {
            "actual_score":  actual_score,
            "net_pnl":       round(pnl, 2),
            "total_staked":  self.book.total_staked(),
            "roi":           round(pnl / self.book.total_staked(), 4) if self.book.total_staked() else 0,
            "bets_won":      bets_won,
            "bets_lost":     bets_lost,
            "result":        "PROFIT" if pnl > 0 else "LOSS" if pnl < 0 else "BREAKEVEN",
        }

    # ── Display helpers ─────────────────────────────────────────────────────

    def pnl_grid(self, step: int = 10) -> str:
        """Printable P&L table across all likely scores."""
        lines = [
            "  Score │  Net P&L  │ Status",
            "────────┼───────────┼────────",
        ]
        for score in range(100, 281, step):
            pnl = self.book.pnl_at_score(score)
            bar = "▓" * min(20, max(0, int(abs(pnl) / max(self.bankroll * 0.005, 1))))
            tick = "✓" if pnl >= 0 else "✗"
            sign = "+" if pnl >= 0 else ""
            lines.append(f"   {score:>3}  │ {sign}£{abs(pnl):>7.0f}  │ {tick} {bar}")
        return "\n".join(lines)

    def positions_table(self) -> str:
        """Printable list of all bets placed."""
        if not self.book.bets:
            return "No bets placed yet."
        lines = [
            f"  {'Over':<6} {'Dir':<4} {'Line':>5} {'Stake':>7} {'Odds':>5} {'Payout':>8} {'Proj':>5}",
            "  " + "─" * 50,
        ]
        for b in self.book.bets:
            lines.append(
                f"  {b.over:<6.1f} {b.direction:<4} {b.line:>5.0f} "
                f"£{b.stake:>6.0f} {b.decimal_odds:>5.2f} £{b.payout:>7.0f} {b.projection_mid:>5}"
            )
        s = self.book.summary()
        lines += [
            "  " + "─" * 50,
            f"  Total staked: £{s['total_staked']:.0f} | "
            f"Worst: £{s['worst_pnl']:.0f} @ {s['worst_score']} | "
            f"Best: £{s['best_pnl']:.0f} @ {s['best_score']} | "
            f"Profit band: {s['profit_range']}",
        ]
        return "\n".join(lines)

    def _pass(self, reason: str) -> dict:
        return {
            "direction": "PASS",
            "line": None,
            "stake": 0,
            "reason": reason,
            "bet_to_place": None,
            "book_summary": self.book.summary(),
            "p_win": None,
            "ev": None,
        }
