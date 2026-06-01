"""
Confidence Calibrator — Mechanism 6.

Reads all outcomes (from outcomes.json OR trades.db) and answers:
  1. Are our probability estimates accurate? (Brier score)
  2. When we say 70%, do we win 70% of the time? (calibration curve)
  3. Which leagues are we best/worst calibrated for?
  4. What correction factor should we apply? (auto-calibration offset)

A well-calibrated model has all points on the diagonal of the calibration
curve. If our 70% bin wins only 60%, we're overconfident — we need to
deflate probabilities. The correction is stored in trades.db and applied
by signal_generator when computing locked_prob.

Activates: immediately (works from outcomes.json, no minimum trade count).

Usage:
    python3 -m learning.confidence_calibrator
"""
import json
import math
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Optional

_ROOT = Path(__file__).parent.parent


# ── Core stats ─────────────────────────────────────────────────────────────────

def _brier_score(outcomes: list) -> float:
    """Weighted Brier score. Lower is better. Perfect = 0, random = 0.25."""
    if not outcomes:
        return 0.25
    # Support both (p, o) and (p, o, w) tuples
    total_w = sum(t[2] if len(t) > 2 else 1.0 for t in outcomes)
    if total_w == 0:
        return 0.25
    total = sum(((t[0] - t[1]) ** 2) * (t[2] if len(t) > 2 else 1.0) for t in outcomes)
    return round(total / total_w, 4)


def _log_loss(outcomes: list) -> float:
    """Weighted log-loss."""
    if not outcomes:
        return 1.0
    eps = 1e-7
    total_w = sum(t[2] if len(t) > 2 else 1.0 for t in outcomes)
    if total_w == 0:
        return 1.0
    total = sum(
        (-(t[1] * math.log(max(t[0], eps)) + (1 - t[1]) * math.log(max(1 - t[0], eps))))
        * (t[2] if len(t) > 2 else 1.0)
        for t in outcomes
    )
    return round(total / total_w, 4)


def _calibration_curve(outcomes: list, bins: int = 10) -> list:
    """
    Weighted calibration curve.
    Each (p, o, w) triplet contributes w to the bin totals so recent
    predictions dominate the bin statistics.
    """
    if not outcomes:
        return []
    step = 1.0 / bins
    result = []
    for i in range(bins):
        lo = i * step
        hi = lo + step
        bucket = [t for t in outcomes if lo <= t[0] < hi]
        if not bucket:
            continue
        total_w    = sum(t[2] if len(t) > 2 else 1.0 for t in bucket)
        pred_mean  = sum(t[0] * (t[2] if len(t) > 2 else 1.0) for t in bucket) / total_w
        actual_wr  = sum(t[1] * (t[2] if len(t) > 2 else 1.0) for t in bucket) / total_w
        result.append({
            "prob_low":        round(lo, 2),
            "prob_high":       round(hi, 2),
            "predicted_mean":  round(pred_mean, 3),
            "actual_win_rate": round(actual_wr, 3),
            "count":           len(bucket),
            "eff_weight":      round(total_w, 1),
            "gap":             round(actual_wr - pred_mean, 3),
        })
    return result


# ── Data loading ───────────────────────────────────────────────────────────────

def _recency_weight(logged_at: str, decay: float = 0.5) -> float:
    """
    Exponential decay so recent predictions dominate calibration.
    Uses months rather than full years for finer granularity.
    Within current season: weight ≈ 1.0. One year ago: ≈ 0.61.
    """
    import math
    try:
        from datetime import datetime as dt
        match_date   = dt.fromisoformat(logged_at[:10])
        days_ago     = (dt.now() - match_date).days
        years_ago    = days_ago / 365.25
        return math.exp(-decay * years_ago)
    except Exception:
        return 0.5


def _load_outcomes_from_json() -> tuple[list, dict]:
    """
    Returns (all_outcomes_pairs, by_league_dict).
    Each pair is (locked_prob, 1 if correct else 0, recency_weight).
    Recent predictions weighted more heavily — last season's results
    matter more than what happened in 2022 with completely different squads.
    """
    path = _ROOT / "database" / "outcomes.json"
    if not path.exists():
        return [], {}
    raw: list = json.loads(path.read_text())

    all_pairs = []
    by_league: dict = defaultdict(list)

    from learning.outcomes_bridge import _infer_league

    for entry in raw:
        prob      = entry.get("locked_prob")
        correct   = entry.get("correct")
        rain      = entry.get("rain_affected", False)
        logged_at = entry.get("logged_at", "")

        if prob is None or correct is None or rain:
            continue

        p = float(prob)
        o = 1 if correct else 0
        w = _recency_weight(logged_at)
        triplet = (p, o, w)

        all_pairs.append(triplet)
        league = _infer_league(entry.get("title", ""))
        by_league[league].append(triplet)

    return all_pairs, dict(by_league)


# ── Calibration correction ─────────────────────────────────────────────────────

def _compute_correction_factor(outcomes: list) -> float:
    """
    Weighted correction factor — recent predictions count more.
    Returns a factor applied as: corrected = 0.5 + (raw - 0.5) * factor.
    Factor > 1.0: we've been underconfident. Factor < 1.0: overconfident.
    """
    if len(outcomes) < 20:
        return 1.0

    total_w     = sum(t[2] if len(t) > 2 else 1.0 for t in outcomes)
    mean_pred   = sum(t[0] * (t[2] if len(t) > 2 else 1.0) for t in outcomes) / total_w
    mean_actual = sum(t[1] * (t[2] if len(t) > 2 else 1.0) for t in outcomes) / total_w

    pred_edge   = mean_pred - 0.50
    actual_edge = mean_actual - 0.50

    if pred_edge <= 0:
        return 1.0

    factor = actual_edge / pred_edge
    # Cap at 1.50 — the taper in apply_calibration already protects high-confidence
    # predictions from runaway inflation (>0.82 raw prob → no expansion applied).
    return round(max(0.60, min(1.50, factor)), 3)


def _save_correction_to_db(factor: float, brier: float, n: int,
                            league_factors: dict | None = None):
    """Persist the calibration factor (global + per-league) to variable_weights table."""
    from learning.trade_logger import init_db, _get_conn
    init_db()
    conn = _get_conn()

    def _upsert(name, val, n_rows, score):
        conn.execute("""
            INSERT INTO variable_weights (variable_name, weight, last_updated, total_trades, wins, win_rate)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(variable_name) DO UPDATE SET
                weight       = ?,
                last_updated = ?,
                total_trades = ?,
                win_rate     = ?
        """, (
            name, val, datetime.utcnow().isoformat(), n_rows, 0, score,
            val, datetime.utcnow().isoformat(), n_rows, score,
        ))

    _upsert("__calibration_factor__", factor, n, brier)
    for league, lf in (league_factors or {}).items():
        _upsert(f"__calibration_factor__{league}__", lf, n, brier)

    conn.commit()
    conn.close()


def get_calibration_factor(league: str | None = None) -> float:
    """
    Retrieve the calibration factor from DB.
    If league is provided, returns the league-specific factor (falls back to global).
    Returns 1.0 (no correction) if not yet computed.
    """
    from learning.trade_logger import init_db, _get_conn
    try:
        init_db()
        conn = _get_conn()
        # Try league-specific first
        if league:
            row = conn.execute(
                "SELECT weight FROM variable_weights WHERE variable_name = ?",
                (f"__calibration_factor__{league}__",)
            ).fetchone()
            if row:
                conn.close()
                return float(row[0])
        # Fall back to global
        row = conn.execute(
            "SELECT weight FROM variable_weights WHERE variable_name = '__calibration_factor__'"
        ).fetchone()
        conn.close()
        return float(row[0]) if row else 1.0
    except Exception:
        return 1.0


def apply_calibration(raw_prob: float, league: str | None = None) -> float:
    """
    Apply the learned calibration correction to a raw probability.
    Shrinks/expands the edge above 50% by the correction factor.

    e.g. raw_prob=0.70, factor=0.90 → corrected = 0.5 + 0.20*0.90 = 0.68

    Tapering rule (prevents extreme inflation at high confidence):
    ──────────────────────────────────────────────────────────────
    The factor is learned from a dataset where 96% of calls sit in
    the 50–70% range. Applying it uniformly to 90%+ predictions
    caused 88% → 94% inflation on two calls that were both wrong
    (actual win rate in 90-100% bucket: 50% — pure coin flip).

    Taper schedule:
      raw < 0.65  → full factor applies
      0.65–0.75   → factor linearly tapered from 100% → 0%
      raw > 0.75  → factor = 1.0 (no correction — return as-is)
    """
    factor = get_calibration_factor(league=league)
    if factor == 1.0:
        return raw_prob

    # Mirror: work with the distance from 50%
    edge = raw_prob - 0.5
    if abs(edge) < 0.001:
        return raw_prob

    p = max(raw_prob, 1 - raw_prob)   # always the high side (e.g. 0.25 → 0.75)
    # Taper window derived from outcomes.json calibration curve:
    # 50–70% buckets are underconfident (need full expansion).
    # 70–80% bucket is well-calibrated (-0.9% gap) — start tapering at 0.65.
    # 80%+ bucket is overconfident (tiny sample, no expansion).
    if p < 0.65:
        effective_factor = factor
    elif p <= 0.75:
        # Linear taper: full at 0.65, zero at 0.75
        taper = (0.75 - p) / (0.75 - 0.65)
        effective_factor = 1.0 + (factor - 1.0) * taper
    else:
        effective_factor = 1.0   # no expansion above 75%

    corrected = 0.5 + edge * effective_factor
    return round(max(0.01, min(0.99, corrected)), 4)


# ── Main report ────────────────────────────────────────────────────────────────

def run_calibration_report(save_correction: bool = True) -> dict:
    """
    Full calibration analysis. Prints report, optionally saves correction factor.
    Returns the full report dict.
    """
    all_outcomes, by_league = _load_outcomes_from_json()

    if not all_outcomes:
        print("[calibrator] No outcomes data found.")
        return {}

    brier    = _brier_score(all_outcomes)
    logloss  = _log_loss(all_outcomes)
    curve    = _calibration_curve(all_outcomes)
    factor   = _compute_correction_factor(all_outcomes)

    total_w    = sum(t[2] if len(t) > 2 else 1.0 for t in all_outcomes)
    overall_wr = sum(t[1] * (t[2] if len(t) > 2 else 1.0) for t in all_outcomes) / total_w
    mean_conf  = sum(t[0] * (t[2] if len(t) > 2 else 1.0) for t in all_outcomes) / total_w
    overconfidence = mean_conf - overall_wr

    # Per-league correction factors (require ≥30 outcomes for reliability)
    league_factors = {}
    for league, pairs in by_league.items():
        if len(pairs) >= 30:
            lf = _compute_correction_factor(pairs)
            league_factors[league] = lf

    if save_correction:
        _save_correction_to_db(factor, brier, len(all_outcomes), league_factors=league_factors)

    # Per-league stats
    league_stats = {}
    for league, pairs in by_league.items():
        if len(pairs) < 5:
            continue
        tw = sum(t[2] if len(t) > 2 else 1.0 for t in pairs)
        wr = sum(t[1] * (t[2] if len(t) > 2 else 1.0) for t in pairs) / tw
        mc = sum(t[0] * (t[2] if len(t) > 2 else 1.0) for t in pairs) / tw
        league_stats[league] = {
            "count":        len(pairs),
            "win_rate":     round(wr, 3),
            "mean_conf":    round(mc, 3),
            "overconf":     round(mc - wr, 3),
            "brier":        _brier_score(pairs),
        }

    report = {
        "total_predictions":   len(all_outcomes),
        "overall_win_rate":    round(overall_wr, 3),
        "mean_confidence":     round(mean_conf, 3),
        "overconfidence":      round(overconfidence, 3),
        "brier_score":         brier,
        "log_loss":            logloss,
        "calibration_factor":  factor,
        "calibration_curve":   curve,
        "by_league":           league_stats,
    }

    _print_report(report)
    return report


def _print_report(r: dict):
    print("\n" + "=" * 65)
    print(f"  CONFIDENCE CALIBRATION REPORT — {datetime.now().strftime('%Y-%m-%d')}")
    print("=" * 65)
    print(f"\n  Total predictions  : {r['total_predictions']}")
    print(f"  Overall win rate   : {r['overall_win_rate']:.1%}")
    print(f"  Mean confidence    : {r['mean_confidence']:.1%}")
    oc = r['overconfidence']
    oc_label = f"OVERCONFIDENT by {oc:.1%}" if oc > 0.01 else (
               f"UNDERCONFIDENT by {abs(oc):.1%}" if oc < -0.01 else "WELL CALIBRATED ✅")
    print(f"  Calibration        : {oc_label}")
    print(f"  Brier score        : {r['brier_score']:.4f}  (0=perfect, 0.25=random)")
    print(f"  Log-loss           : {r['log_loss']:.4f}")
    print(f"  Correction factor  : {r['calibration_factor']:.3f}  (applied to future preds)")

    print("\n  CALIBRATION CURVE (predicted → actual win rate):")
    print("  " + "-" * 55)
    for row in r.get("calibration_curve", []):
        gap_str = f"{row['gap']:+.1%}"
        flag = " ✅" if abs(row['gap']) < 0.04 else (" ⚠️  OVER" if row['gap'] < 0 else " 📈 UNDER")
        print(
            f"  {row['prob_low']:.0%}–{row['prob_high']:.0%}  "
            f"pred {row['predicted_mean']:.1%} → actual {row['actual_win_rate']:.1%}  "
            f"({row['count']:>4} bets)  gap {gap_str}{flag}"
        )

    print("\n  BY LEAGUE:")
    print("  " + "-" * 55)
    for league, s in sorted(r.get("by_league", {}).items(), key=lambda x: -x[1]["count"]):
        oc = s['overconf']
        flag = "✅" if abs(oc) < 0.03 else ("⚠️ OVER" if oc > 0 else "📈 UNDER")
        print(
            f"  {league:<16} {s['count']:>4} bets  "
            f"win {s['win_rate']:.1%}  conf {s['mean_conf']:.1%}  "
            f"gap {oc:+.1%}  {flag}"
        )

    print("=" * 65)


if __name__ == "__main__":
    run_calibration_report()