"""
Extended performance metrics for the backtesting / analytics layer.

Addresses the Item 19 audit gap: the existing stack (ROI, CLV, simplified
Sharpe) is missing Information Ratio, max drawdown, and calibration error.

  max_drawdown()             — largest peak-to-trough cumulative P&L decline
  information_ratio()        — mean CLV / std CLV (signal consistency)
  calibration_error()        — Brier score + per-bucket probability calibration
  extended_performance_report() — single call combining all three
"""
import math
from typing import Optional


# ── Max Drawdown ──────────────────────────────────────────────────────────────

def max_drawdown(trades: list) -> dict:
    """
    Maximum drawdown of cumulative P&L across the settled trade history.

    Trades are sorted by timestamp so order of settlement determines the
    cumulative equity curve.

    Returns
    -------
    max_drawdown_abs : float — largest absolute decline from any peak (₹/units)
    max_drawdown_pct : float — same as a fraction of the preceding peak
    peak_pnl         : float — cumulative P&L at the drawdown peak
    trough_pnl       : float — cumulative P&L at the drawdown trough
    n_trades         : int
    """
    settled = sorted(
        [t for t in trades if t.get("actual_pnl") is not None],
        key=lambda t: t.get("timestamp", ""),
    )
    if not settled:
        return {
            "max_drawdown_abs": 0.0, "max_drawdown_pct": 0.0,
            "peak_pnl": 0.0, "trough_pnl": 0.0, "n_trades": 0,
        }

    cum       = 0.0
    peak      = 0.0
    max_dd    = 0.0
    peak_snap = 0.0
    trough_snap = 0.0

    for t in settled:
        cum += t.get("actual_pnl") or 0.0
        if cum > peak:
            peak = cum
        dd = peak - cum
        if dd > max_dd:
            max_dd      = dd
            peak_snap   = peak
            trough_snap = cum

    return {
        "max_drawdown_abs": round(max_dd, 2),
        "max_drawdown_pct": round(max_dd / peak_snap, 4) if peak_snap > 0 else 0.0,
        "peak_pnl":         round(peak_snap, 2),
        "trough_pnl":       round(trough_snap, 2),
        "n_trades":         len(settled),
    }


# ── Information Ratio ─────────────────────────────────────────────────────────

def information_ratio(trades: list) -> Optional[float]:
    """
    Information Ratio using CLV (Closing Line Value) as the excess-return signal.

    IR = mean_clv / std_clv  across trades that have a closing line recorded.

    A persistently positive CLV shows the model beats the market; IR adds
    consistency: an IR of 0.5+ is considered good in quantitative finance.

    Returns None if fewer than 5 CLV observations exist.
    """
    from learning.trade_logger import compute_clv

    clvs = []
    for t in trades:
        c = compute_clv(t.get("odds"), t.get("closing_odds"), t.get("direction"))
        if c is not None:
            clvs.append(c)

    if len(clvs) < 5:
        return None

    n    = len(clvs)
    mean = sum(clvs) / n
    std  = math.sqrt(sum((c - mean) ** 2 for c in clvs) / n)
    if std < 1e-9:
        return None
    return round(mean / std, 3)


# ── Calibration Error ─────────────────────────────────────────────────────────

def calibration_error(trades: list) -> dict:
    """
    Compare model-implied win probabilities (derived from entry odds) to
    actual win rates per probability bucket.

    A well-calibrated model has win_rate ≈ implied_prob in each bucket.
    Also computes the Brier score (mean squared error of probability forecasts).

    Buckets: 10 uniform intervals over [0.0, 1.0].

    Returns
    -------
    brier_score       : float — lower is better; 0.0 = perfect, 1.0 = worst
    mean_calib_error  : float — mean |predicted − actual| across non-empty buckets
    n_buckets         : int   — non-empty buckets
    buckets           : list[dict] — per-bucket breakdown
    """
    usable = [
        t for t in trades
        if (t.get("odds") or 0) > 1.0 and t.get("outcome") in ("WIN", "LOSS")
    ]
    if not usable:
        return {
            "brier_score": None, "mean_calib_error": None,
            "n_buckets": 0, "buckets": [],
        }

    # Brier score: mean((p_pred − outcome)²)
    brier_sum = sum(
        (1.0 / t["odds"] - (1.0 if t["outcome"] == "WIN" else 0.0)) ** 2
        for t in usable
    )
    brier = brier_sum / len(usable)

    # Bucket by implied prob
    n_b         = 10
    bucket_size = 1.0 / n_b
    buckets = [{"lo": i * bucket_size, "hi": (i + 1) * bucket_size,
                "preds": [], "wins": 0, "total": 0}
               for i in range(n_b)]

    for t in usable:
        p   = 1.0 / t["odds"]
        idx = min(int(p / bucket_size), n_b - 1)
        buckets[idx]["preds"].append(p)
        buckets[idx]["total"] += 1
        if t["outcome"] == "WIN":
            buckets[idx]["wins"] += 1

    result_buckets = []
    calib_errors   = []
    for b in buckets:
        if b["total"] == 0:
            continue
        mean_pred   = sum(b["preds"]) / len(b["preds"])
        actual_rate = b["wins"] / b["total"]
        err         = abs(mean_pred - actual_rate)
        calib_errors.append(err)
        result_buckets.append({
            "range":  f"{b['lo']:.1f}–{b['hi']:.1f}",
            "n":      b["total"],
            "pred":   round(mean_pred, 3),
            "actual": round(actual_rate, 3),
            "error":  round(err, 3),
        })

    return {
        "brier_score":      round(brier, 4),
        "mean_calib_error": round(sum(calib_errors) / len(calib_errors), 4)
                            if calib_errors else None,
        "n_buckets":        len(result_buckets),
        "buckets":          result_buckets,
    }


# ── Combined Report ───────────────────────────────────────────────────────────

def extended_performance_report(trades: list) -> dict:
    """
    Full performance report: max_drawdown + information_ratio + calibration_error.

    Filters to settled trades only.  Safe to call with an empty list.
    """
    settled = [t for t in trades if t.get("outcome") in ("WIN", "LOSS", "VOID")]

    if not settled:
        return {
            "max_drawdown_abs":    0.0,
            "max_drawdown_pct":    0.0,
            "information_ratio":   None,
            "brier_score":         None,
            "mean_calib_error":    None,
            "calibration_buckets": [],
        }

    dd    = max_drawdown(settled)
    ir    = information_ratio(settled)
    calib = calibration_error(settled)

    return {
        "max_drawdown_abs":    dd["max_drawdown_abs"],
        "max_drawdown_pct":    dd["max_drawdown_pct"],
        "information_ratio":   ir,
        "brier_score":         calib["brier_score"],
        "mean_calib_error":    calib["mean_calib_error"],
        "calibration_buckets": calib["buckets"],
    }
