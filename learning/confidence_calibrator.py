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
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Optional

_ROOT = Path(__file__).parent.parent

_last_report_at: float = 0.0   # debounce guard for run_calibration_report
_MIN_REPORT_INTERVAL_SECS = 60.0

_ISOTONIC_PATH = _ROOT / "database" / "isotonic_calibration.json"
_ISOTONIC_MIN_SAMPLES = 30          # below this, isotonic is too noisy to trust — same
_ISOTONIC_MIN_SAMPLES_LEAGUE = 40   # threshold the old per-league factor used (≥30)

# In-memory cache so the hot path (apply_calibration runs on every single
# projection calc, pre-match and live) doesn't re-read+re-parse this JSON file
# on every call. Invalidated by mtime, not by a fixed TTL, so a fresh
# run_calibration_report() save is picked up on the very next call.
_isotonic_cache: dict | None = None
_isotonic_cache_mtime: float = 0.0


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

    try:
        from config import team_matches as _tm
    except Exception:
        _tm = lambda a, b: a.lower() in b.lower()

    for entry in raw:
        prob      = entry.get("locked_prob")
        correct   = entry.get("correct")
        rain      = entry.get("rain_affected", False)
        logged_at = entry.get("logged_at", "")

        if prob is None or rain:
            continue

        # READ-TIME REPAIR (Jul 2026): the stored `correct` flag was computed
        # with `locked_team in winner` — substring in the wrong direction, so
        # franchise-nickname locks ("Lancashire Lightning") were scored WRONG
        # against plain winners ("Lancashire") even when they won. Those false
        # losses trained the calibrator to deflate everything. Recompute from
        # winner + locked_team alias-aware whenever both are present.
        _winner = (entry.get("winner") or "").strip()
        _lt     = (entry.get("locked_team") or "").strip()
        if _winner and _lt and _winner.lower() != "tie":
            correct = bool(_tm(_lt, _winner) or _tm(_winner, _lt))
        if correct is None:
            continue

        p = float(prob)
        o = 1 if correct else 0
        w = _recency_weight(logged_at)
        triplet = (p, o, w)

        all_pairs.append(triplet)
        # League: TEXT evidence first (team names in title/result/winner are
        # authoritative), stored tag only as fallback. File-routing bugs put
        # KPL/TG20/MPPL/county rows in the MLC bucket — a corrupted stored tag
        # must not beat what the team names plainly say.
        # EXCEPTION: women's Blast rows are title-identical to men's ("Essex vs
        # Surrey", no "Women") — county-name inference says T20_BLAST but the
        # stored WTB tag knows the gender. Keep stored for that pair only.
        _stored_lg = (entry.get("league") or "").strip().upper().replace(" ", "_")
        _inferred = _infer_league(
            entry.get("title", ""),
            extra=f"{entry.get('result', '')} {entry.get('winner', '')}",
        )
        if _inferred == "T20_BLAST" and _stored_lg in ("WTB", "WBLAST", "T20_BLAST_WOMEN"):
            league = "WTB"
        elif _inferred != "UNKNOWN":
            league = _inferred
        else:
            league = _stored_lg or "UNKNOWN"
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
    # Cap at 1.50 — kept only as a human-readable diagnostic in the printed
    # report now (see run_calibration_report). The number actually applied to
    # live predictions comes from _fit_isotonic_breakpoints below.
    return round(max(0.60, min(1.50, factor)), 3)


_MIN_BUCKET_N = 20   # same bar _compute_correction_factor's global gate uses


def _trust_boundary(outcomes: list, min_bucket_n: int) -> float:
    """
    Find how far from 50% the calibration data can be trusted, using the same
    10%-wide buckets _calibration_curve uses. Scans outward from 0.5 and stops
    at the first bucket with fewer than min_bucket_n samples — e.g. if 80-90%
    has only 8 outcomes, the trust boundary is 0.80, not 1.0.

    This exists because isotonic regression's monotonicity constraint pools
    adjacent buckets together (pool-adjacent-violators): a tiny, noisy bucket
    at the tail doesn't just get ignored, it drags its neighbours down/up to
    stay monotonic with it. Without this guard, an 8-sample 80-90% bucket
    that happened to lose more than expected can flatten the entire
    well-populated 65-100% range to match it. Restricting the fit's domain to
    only where there's real support, and passing inputs beyond it straight
    through unchanged, keeps one thin tail bucket from corrupting corrections
    in the well-populated range below it.
    """
    if not outcomes:
        return 0.5
    step = 0.1
    boundary = 0.5
    i = 5   # bucket index for [0.5, 0.6)
    while i < 10:
        lo, hi = i * step, i * step + step
        count = sum(1 for t in outcomes if lo <= t[0] < hi)
        if count < min_bucket_n:
            break
        boundary = hi
        i += 1
    return boundary


def _fit_isotonic_breakpoints(outcomes: list, min_samples: int) -> Optional[list]:
    """
    Fit an isotonic regression mapping raw_prob -> calibrated_prob and return
    just the (x, y) breakpoints as plain floats — NOT a pickled sklearn model.

    Why not pickle the fitted model: a pickled sklearn object silently broke
    across an sklearn version upgrade (ml_winner.pkl, 2026-06-27) and stayed
    broken for an unknown stretch of time with zero visible error, because
    unpickling needs the exact internal module layout sklearn shipped with at
    save time. Storing plain (x, y) floats as JSON means the apply-time path
    has zero sklearn dependency and can never suffer that failure mode again.

    Replaces the single global correction factor + hand-coded taper schedule:
    isotonic naturally fits whatever non-uniform shape the calibration curve
    actually has (e.g. underconfident 50-70%, overconfident 80-100%) instead
    of assuming one multiplicative factor applies everywhere below a cutoff —
    but only within _trust_boundary's domain; see that docstring for why the
    tail is excluded rather than trusted to self-correct via pooling.
    """
    if len(outcomes) < min_samples:
        return None
    try:
        from sklearn.isotonic import IsotonicRegression
        import numpy as np
    except Exception:
        return None

    boundary = _trust_boundary(outcomes, _MIN_BUCKET_N)
    trusted = [t for t in outcomes if (1 - boundary) <= t[0] <= boundary]
    if len(trusted) < min_samples:
        return None

    # locked_prob is ~always >= 0.5 (we only lock the favoured side), so the
    # raw data alone has almost no real support below 0.5. Mirroring each
    # (p, outcome) into (1-p, 1-outcome) makes the fit symmetric around 50%
    # instead of letting out_of_bounds='clip' flatten the whole <0.5 range to
    # one edge value — matches the old factor system's symmetric edge-based
    # correction (same bias applies to backing favourites and underdogs).
    ps = [t[0] for t in trusted]
    os_ = [t[1] for t in trusted]
    ws = [t[2] if len(t) > 2 else 1.0 for t in trusted]
    X = np.array(ps + [1 - p for p in ps])
    y = np.array(os_ + [1 - o for o in os_])
    w = np.array(ws + ws)

    iso = IsotonicRegression(y_min=0.01, y_max=0.99, out_of_bounds="clip")
    iso.fit(X, y, sample_weight=w)
    return [[round(float(x), 4), round(float(y), 4)]
            for x, y in zip(iso.X_thresholds_, iso.y_thresholds_)]


def _apply_isotonic_breakpoints(raw_prob: float, breakpoints: list) -> float:
    """Pure-Python linear interpolation over fitted breakpoints — no sklearn
    import here, so this path can't break the way ml_winner.pkl did.

    Outside the fitted domain, returns raw_prob unchanged rather than
    clipping to the edge breakpoint's value — _trust_boundary already
    excluded that region for having too little data to correct responsibly,
    so it should pass through untouched, not get pinned to whatever the
    nearest trustworthy breakpoint happened to be.
    """
    if not breakpoints:
        return raw_prob
    if raw_prob < breakpoints[0][0] or raw_prob > breakpoints[-1][0]:
        return raw_prob
    for (x0, y0), (x1, y1) in zip(breakpoints, breakpoints[1:]):
        if x0 <= raw_prob <= x1:
            if x1 == x0:
                return y0
            t = (raw_prob - x0) / (x1 - x0)
            return y0 + t * (y1 - y0)
    return raw_prob   # unreachable given the bounds checks above


def _save_isotonic_to_json(global_bp: Optional[list], league_bp: dict, n: int):
    """Persist isotonic breakpoints as plain JSON (global + per-league)."""
    payload = {
        "fitted_at":  datetime.utcnow().isoformat(),
        "n_samples":  n,
        "global":     global_bp or [],
        "by_league":  league_bp,
    }
    _ISOTONIC_PATH.parent.mkdir(exist_ok=True)
    _ISOTONIC_PATH.write_text(json.dumps(payload, indent=2))


def _load_isotonic_from_json() -> dict:
    """Load isotonic breakpoints, cached in memory until the file's mtime
    changes (i.e. until the next run_calibration_report() save)."""
    global _isotonic_cache, _isotonic_cache_mtime
    if not _ISOTONIC_PATH.exists():
        return {}
    mtime = _ISOTONIC_PATH.stat().st_mtime
    if _isotonic_cache is not None and mtime == _isotonic_cache_mtime:
        return _isotonic_cache
    try:
        data = json.loads(_ISOTONIC_PATH.read_text())
    except Exception:
        return _isotonic_cache or {}
    _isotonic_cache = data
    _isotonic_cache_mtime = mtime
    return data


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


def apply_calibration(raw_prob: float, league: str | None = None) -> float:
    """
    Apply the learned isotonic calibration curve to a raw probability.

    Replaces the old single-factor + hand-coded-taper approach: instead of
    one multiplicative correction applied uniformly below a manually chosen
    cutoff, this looks up where raw_prob falls on a curve fit directly from
    the calibration data — so a bucket that needs inflating (e.g. 50-70%,
    historically underconfident) and a bucket that needs deflating (e.g.
    80-100%, historically overconfident) each get the correction the data
    actually supports, with no manually-set taper boundary.

    Falls back to raw_prob unchanged if isotonic hasn't been fit yet (fresh
    install / not enough outcomes) — same graceful-degradation behavior the
    old factor==1.0 case had.
    """
    data = _load_isotonic_from_json()
    if not data:
        return raw_prob

    breakpoints = (data.get("by_league", {}).get(league) if league else None) or data.get("global")
    if not breakpoints:
        return raw_prob

    corrected = _apply_isotonic_breakpoints(raw_prob, breakpoints)
    return round(max(0.01, min(0.99, corrected)), 4)


# ── Main report ────────────────────────────────────────────────────────────────

def run_calibration_report(save_correction: bool = True) -> dict:
    """
    Full calibration analysis. Prints report, optionally saves correction factor.
    Returns the full report dict.

    Debounced to at most once every 60s. insert_outcome() calls this on every
    single outcome write — a burst of newly-completed matches (e.g. at dashboard
    startup) used to trigger one full recompute over the entire outcome history
    *per match*, each redoing Brier/log-loss/per-league factors from scratch.
    That synchronous work held the GIL long enough to race Flask's startup
    against start.sh's 10s health check and lose.
    """
    global _last_report_at
    now = time.time()
    if now - _last_report_at < _MIN_REPORT_INTERVAL_SECS:
        _wait = _MIN_REPORT_INTERVAL_SECS - (now - _last_report_at)
        print(f"  [calibration] debounced — a report ran {_MIN_REPORT_INTERVAL_SECS - _wait:.0f}s ago, "
              f"try again in {_wait:.0f}s")
        return {}
    _last_report_at = now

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

    # Per-league correction factors (require ≥30 outcomes for reliability) —
    # kept as a diagnostic shown in the printed report alongside the curve.
    league_factors = {}
    for league, pairs in by_league.items():
        if len(pairs) >= 30:
            lf = _compute_correction_factor(pairs)
            league_factors[league] = lf

    # The correction actually applied to live predictions: isotonic
    # breakpoints, fit globally and per-league wherever there's enough data.
    global_bp = _fit_isotonic_breakpoints(all_outcomes, _ISOTONIC_MIN_SAMPLES)
    league_bp = {}
    for league, pairs in by_league.items():
        bp = _fit_isotonic_breakpoints(pairs, _ISOTONIC_MIN_SAMPLES_LEAGUE)
        if bp:
            league_bp[league] = bp

    if save_correction:
        _save_correction_to_db(factor, brier, len(all_outcomes), league_factors=league_factors)
        _save_isotonic_to_json(global_bp, league_bp, len(all_outcomes))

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
        "isotonic_fitted":     bool(global_bp),
        "isotonic_n_breakpoints": len(global_bp) if global_bp else 0,
        "isotonic_leagues":    sorted(league_bp.keys()),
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
    print(f"  Correction factor  : {r['calibration_factor']:.3f}  (diagnostic only — see isotonic below)")
    if r.get("isotonic_fitted"):
        lg_str = ", ".join(r["isotonic_leagues"]) if r["isotonic_leagues"] else "none"
        print(f"  Isotonic curve     : ✅ fitted ({r['isotonic_n_breakpoints']} breakpoints) "
              f"— THIS is what's applied to live predictions. Per-league: {lg_str}")
    else:
        print(f"  Isotonic curve     : not enough data yet (<{_ISOTONIC_MIN_SAMPLES} outcomes) "
              f"— predictions pass through uncorrected")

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