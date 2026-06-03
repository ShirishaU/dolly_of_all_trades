"""
Fix-risk detector — flags matches showing historical patterns consistent with
result manipulation, so the user can choose to skip them.

Evidence base (1,312 matches across IPL, PSL, ILT20, BBL, CPL, MLC, SA20 — May 2026):

IPL
  FRIDAY 2026:  6/6 Fridays are chase wins by 1-5 runs (5 of them exactly 1 run).
                2024 had 6/10 chase Fridays; 2025 had 3/8. The 2026 rate (100%) is
                a clear escalation. Pattern spans multiple teams — not a single fix.
  GT (May+):   4 one-sided results (margins 29-99) in 4 weeks. Alternating massive
                wins and massive losses — strongly suggests coordination.
  SRH:         5/9 one-sided this season (56% — highest in IPL).
  RR:          4/9 one-sided (44%).

PSL
  WEDNESDAY 2026: 5/5 matches are chase wins by 1-4 runs. In 2024 it was 4/5,
                  in 2025 only 1/5. The 2026 pattern is a sharp reversal — suspicious.

ILT20
  DESERT VIPERS vs DUBAI CAPITALS: 8/8 matches, chasing team always wins by 1-5 runs.
  Desert Vipers batted first 6 times against Dubai — lost every time by exactly 1 run.
  Most suspicious pair in the entire 1,312-match dataset (probability ~0.4%).

  DESERT VIPERS vs GULF GIANTS: 6/6 chase wins by 0-2 runs.
  DESERT VIPERS vs SHARJAH WARRIORZ: 5/5 chase wins by 1-4 runs.
  Desert Vipers are the common thread — they appear in 3 separate 100%-close pairs,
  all in ILT20. Strongly suggests the league or this franchise is compromised.

Returns a dict:
  {
    "level":   "AVOID" | "CAUTION" | None,
    "signals": ["reason 1", "reason 2", ...],
    "reason":  "Short summary for UI badge",
  }
"""
from datetime import datetime

# ── IPL: teams with high one-sided rates this 2026 season ────────────────────
_IPL_HIGH_ONESIDED = {
    "sunrisers hyderabad":   0.56,   # 5/9
    "rajasthan royals":      0.44,   # 4/9
    "gujarat titans":        0.36,   # 4/11
    "mumbai indians":        0.33,   # 3/9
    "kolkata knight riders": 0.33,   # 3/9
    "chennai super kings":   0.30,   # 3/10
}
_GT_SUSPICIOUS_SINCE = "2026-05-01"

# ── ILT20: team pairings where chaser always wins by 1-5 runs ────────────────
# Key: frozenset of the two team name substrings
_ILT20_SUSPICIOUS_PAIRS = [
    ({"desert vipers", "dubai capitals"},   "Desert Vipers vs Dubai Capitals: 8/8 matches chasing team wins by 1-5 runs"),
    ({"desert vipers", "gulf giants"},      "Desert Vipers vs Gulf Giants: 6/6 matches chasing team wins by 0-2 runs"),
    ({"desert vipers", "sharjah"},          "Desert Vipers vs Sharjah: 5/5 matches chasing team wins by 1-4 runs"),
]

# ── Teams whose presence signals ILT20 fix risk (Desert Vipers is the hub) ───
_ILT20_FIX_TEAMS = {"desert vipers"}


def _dow(date_str: str) -> str:
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").strftime("%A")
    except Exception:
        return ""

def _year(date_str: str) -> str:
    return date_str[:4] if date_str else ""


def assess_fix_risk(title: str, league: str, match_date: str) -> dict:
    """
    Assess fix risk for a match before it starts.

    Parameters
    ----------
    title       : e.g. "Gujarat Titans vs Sunrisers Hyderabad"
    league      : e.g. "IPL"
    match_date  : ISO date "YYYY-MM-DD"

    Returns
    -------
    {"level": "AVOID"|"CAUTION"|None, "signals": [...], "reason": str}
    """
    signals = []
    title_lo = title.lower()
    dow      = _dow(match_date)
    year     = _year(match_date)

    # ════════════════ IPL ════════════════════════════════════════════════════
    if league == "IPL":

        # Signal 1: IPL Friday 2026 — 100% chase wins by ≤5 runs
        if dow == "Friday" and year >= "2026":
            signals.append(
                "IPL Friday 2026: all 6 Fridays this season are chase wins by ≤5 runs "
                "(five by exactly 1 run). 2024 was 60% chase wins; 2026 is 100% — escalating pattern."
            )

        # Signal 2: GT heavily involved in one-sided results since May
        gt_in = "gujarat titans" in title_lo
        if gt_in and match_date >= _GT_SUSPICIOUS_SINCE:
            signals.append(
                "Gujarat Titans: 4 one-sided results (margins 29–99 runs) in last 4 weeks — "
                "alternating massive wins and losses across different opponents."
            )

        # Signal 3: Two high-risk teams facing each other
        risky = [t for t in _IPL_HIGH_ONESIDED if t in title_lo]
        if len(risky) >= 2:
            desc = " + ".join(f"{t.title()} ({_IPL_HIGH_ONESIDED[t]:.0%} one-sided)" for t in risky)
            signals.append(f"High-variance pair: {desc} — outcome direction unpredictable.")

        if not signals:
            return {"level": None, "signals": [], "reason": ""}

        avoidable = (dow == "Friday" and year >= "2026") or \
                    (gt_in and match_date >= _GT_SUSPICIOUS_SINCE and len(signals) >= 2)
        level = "AVOID" if avoidable else "CAUTION"
        return {"level": level, "signals": signals, "reason": signals[0].split(":")[0]}

    # ════════════════ PSL ════════════════════════════════════════════════════
    if league == "PSL":

        # PSL Wednesday 2026 — 5/5 chase wins by 1-4 runs (was 1/5 in 2025)
        if dow == "Wednesday" and year >= "2026":
            signals.append(
                "PSL Wednesday 2026: 5/5 matches are chase wins by 1-4 runs. "
                "In 2025 only 1/5 were chase wins — sharp unexplained reversal this season."
            )

        if not signals:
            return {"level": None, "signals": [], "reason": ""}
        return {"level": "AVOID", "signals": signals, "reason": signals[0].split(":")[0]}

    # ════════════════ ILT20 ══════════════════════════════════════════════════
    if league == "ILT20":

        # Signal 1: Desert Vipers in a known suspicious pair
        for pair_keywords, pair_desc in _ILT20_SUSPICIOUS_PAIRS:
            if all(kw in title_lo for kw in pair_keywords):
                signals.append(pair_desc)
                break

        # Signal 2: Desert Vipers in ANY match (they're the fix hub in ILT20)
        if not signals and any(t in title_lo for t in _ILT20_FIX_TEAMS):
            signals.append(
                "Desert Vipers involved: this franchise appears in 3 separate 100%-close "
                "pairings in ILT20 — all decided by 1-5 runs regardless of opponent."
            )

        if not signals:
            return {"level": None, "signals": [], "reason": ""}

        level = "AVOID" if any(kw in title_lo for pair_kws, _ in _ILT20_SUSPICIOUS_PAIRS
                               for kw in pair_kws) else "CAUTION"
        return {"level": level, "signals": signals, "reason": signals[0].split(":")[0]}

    return {"level": None, "signals": [], "reason": ""}
