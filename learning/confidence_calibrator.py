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
    """Lower is better. Perfect = 0, random = 0.25."""
    if not outcomes:
        return 0.25
    total = sum((p - o) ** 2 for p, o in outcomes)
    return round(total / len(outcomes), 4)


def _log_loss(outcomes: list) -> float:
    """Lower is better. Log-likelihood loss."""
    if not outcomes:
        return 1.0
    eps = 1e-7
    total = sum(
        -(o * math.log(max(p, eps)) + (1 - o) * math.log(max(1 - p, eps)))
        for p, o in outcomes
    )
    return round(total / len(outcomes), 4)


def _calibration_curve(outcomes: list, bins: int = 10) -> list:
    """
    Returns list of dicts:
      { prob_low, prob_high, predicted_mean, actual_win_rate, count }

    Bins the outcomes by predicted probability and computes actual win rate
    in each bin. A perfectly calibrated model has predicted_mean ≈ actual_win_rate.
    """
    if not outcomes:
        return []
    step = 1.0 / bins
    result = []
    for i in range(bins):
        lo = i * step
        hi = lo + step
        bucket = [(p, o) for p, o in outcomes if lo <= p < hi]
        if not bucket:
            continue
        pred_mean  = sum(p for p, _ in bucket) / len(bucket)
        actual_wr  = sum(o for _, o in bucket) / len(bucket)
        result.append({
            "prob_low":       round(lo, 2),
            "prob_high":      round(hi, 2),
            "predicted_mean": round(pred_mean, 3),
            "actual_win_rate": round(actual_wr, 3),
            "count":          len(bucket),
            "gap":            round(actual_wr - pred_mean, 3),
        })
    return result


# ── Data loading ───────────────────────────────────────────────────────────────

def _load_outcomes_from_json() -> tuple[list, dict]:
    """
    Returns (all_outcomes_pairs, by_league_dict).
    Each pair is (locked_prob, 1 if correct else 0).
    """
    path = _ROOT / "database" / "outcomes.json"
    if not path.exists():
        return [], {}
    raw: list = json.loads(path.read_text())

    all_pairs = []
    by_league: dict = defaultdict(list)

    from learning.outcomes_bridge import _infer_league

    for entry in raw:
        prob    = entry.get("locked_prob")
        correct = entry.get("correct")
        rain    = entry.get("rain_affected", False)

        if prob is None or correct is None or rain:
            continue

        p = float(prob)
        o = 1 if correct else 0
        pair = (p, o)

        all_pairs.append(pair)
        league = _infer_league(entry.get("title", ""))
        by_league[league].append(pair)

    return all_pairs, dict(by_league)


# ── Calibration correction ─────────────────────────────────────────────────────

def _compute_correction_factor(outcomes: list) -> float:
    """
    Simple correction: if mean_predicted > mean_actual, we're overconfident.
    Returns a multiplicative correction factor to apply to raw probabilities.

    e.g. if we call 65% avg but win 60% → factor = 60/65 = 0.923
    Applied as: corrected_prob = 0.5 + (raw_prob - 0.5) * factor
    (shrinks toward 50% by the factor, preserving direction)
    """
    if len(outcomes) < 20:
        return 1.0  # Not enough data to correct

    mean_pred   = sum(p for p, _ in outcomes) / len(outcomes)
    mean_actual = sum(o for _, o in outcomes) / len(outcomes)

    if mean_pred <= 0.50 or mean_actual <= 0.0:
        return 1.0

    # How far above 50% is our mean prediction vs actual win rate above 50%?
    pred_edge   = mean_pred - 0.50
    actual_edge = mean_actual - 0.50

    if pred_edge <= 0:
        return 1.0

    factor = actual_edge / pred_edge
    # Clamp to sensible range: [0.6, 1.2]
    return round(max(0.60, min(1.20, factor)), 3)


def _save_correction_to_db(factor: float, brier: float, n: int):
    """Persist the calibration factor to variable_weights table."""
    from learning.trade_logger import init_db, _get_conn
    init_db()
    conn = _get_conn()
    conn.execute("""
        INSERT INTO variable_weights (variable_name, weight, last_updated, total_trades, wins, win_rate)
        VALUES ('__calibration_factor__', ?, ?, ?, ?, ?)
        ON CONFLICT(variable_name) DO UPDATE SET
            weight       = ?,
            last_updated = ?,
            total_trades = ?,
            win_rate     = ?
    """, (
        factor, datetime.utcnow().isoformat(), n, 0, brier,
        factor, datetime.utcnow().isoformat(), n, brier,
    ))
    conn.commit()
    conn.close()


def get_calibration_factor() -> float:
    """
    Retrieve the current calibration factor from DB.
    Returns 1.0 (no correction) if not yet computed.
    """
    from learning.trade_logger import init_db, _get_conn
    try:
        init_db()
        conn = _get_conn()
        row = conn.execute(
            "SELECT weight FROM variable_weights WHERE variable_name = '__calibration_factor__'"
        ).fetchone()
        conn.close()
        return float(row[0]) if row else 1.0
    except Exception:
        return 1.0


def apply_calibration(raw_prob: float) -> float:
    """
    Apply the learned calibration correction to a raw probability.
    Shrinks/expands the edge above 50% by the correction factor.

    e.g. raw_prob=0.70, factor=0.90 → corrected = 0.5 + 0.20*0.90 = 0.68
    """
    factor = get_calibration_factor()
    if factor == 1.0:
        return raw_prob
    corrected = 0.5 + (raw_prob - 0.5) * factor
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

    overall_wr     = sum(o for _, o in all_outcomes) / len(all_outcomes)
    mean_conf      = sum(p for p, _ in all_outcomes) / len(all_outcomes)
    overconfidence = mean_conf - overall_wr

    if save_correction:
        _save_correction_to_db(factor, brier, len(all_outcomes))

    # Per-league stats
    league_stats = {}
    for league, pairs in by_league.items():
        if len(pairs) < 5:
            continue
        wr  = sum(o for _, o in pairs) / len(pairs)
        mc  = sum(p for p, _ in pairs) / len(pairs)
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
