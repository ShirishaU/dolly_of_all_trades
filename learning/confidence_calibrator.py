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


def _iter_outcome_rows() -> list[tuple]:
    """
    Shared parsing/repair/league-inference for every outcomes.json row.
    Returns (locked_prob, outcome, recency_weight, logged_at, league) 5-tuples,
    one per usable row (rain-affected / missing-prob / unresolvable-correctness
    rows already dropped).

    _load_outcomes_from_json() (hot-path shape: (p,o,w) triplets + by_league
    dict) and walk_forward_backtest() (needs chronological order, hence the
    raw logged_at) both build on this so the read-time repairs and
    league-inference rules below live in exactly one place.
    """
    path = _ROOT / "database" / "outcomes.json"
    if not path.exists():
        return []
    raw: list = json.loads(path.read_text())

    from learning.outcomes_bridge import _infer_league

    try:
        from config import team_matches as _tm
    except Exception:
        _tm = lambda a, b: a.lower() in b.lower()

    rows = []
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

        rows.append((p, o, w, logged_at, league))

    return rows


def _load_outcomes_from_json() -> tuple[list, dict]:
    """
    Returns (all_outcomes_pairs, by_league_dict).
    Each pair is (locked_prob, 1 if correct else 0, recency_weight).
    Recent predictions weighted more heavily — last season's results
    matter more than what happened in 2022 with completely different squads.
    """
    all_pairs = []
    by_league: dict = defaultdict(list)
    for p, o, w, _logged_at, league in _iter_outcome_rows():
        triplet = (p, o, w)
        all_pairs.append(triplet)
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


_SHRINKAGE_PRIOR_K = 20.0   # effective prior sample size — same bar _MIN_BUCKET_N uses


def _bucket_stats(outcomes: list, n_buckets: int = 10) -> list:
    """(n, weighted_win_rate) per confidence bucket [0,1/n)...[  (n-1)/n, 1], for
    every raw_prob beyond _trust_boundary's domain to be shrunk toward
    instead of passed through unchanged (see apply_calibration_with_interval).

    Mirrors each (p, outcome) into (1-p, 1-outcome) first, matching
    _fit_isotonic_breakpoints's own rationale: raw data alone has almost no
    support below 0.5 (only the favoured side ever gets locked), so without
    mirroring every low-confidence bucket would look thin regardless of how
    much data exists at the equivalent high-confidence level.
    """
    step = 1.0 / n_buckets
    mirrored = []
    for t in outcomes:
        p, o = t[0], t[1]
        w = t[2] if len(t) > 2 else 1.0
        mirrored.append((p, o, w))
        mirrored.append((1 - p, 1 - o, w))

    stats = []
    for i in range(n_buckets):
        lo, hi = i * step, i * step + step
        in_bucket = [t for t in mirrored
                     if lo <= t[0] < hi or (i == n_buckets - 1 and t[0] == hi)]
        if not in_bucket:
            stats.append((0, 0.0))
            continue
        w_total = sum(t[2] for t in in_bucket)
        w_wins  = sum(t[1] * t[2] for t in in_bucket)
        stats.append((len(in_bucket), round(w_wins / w_total, 4) if w_total else 0.0))
    return stats


def _beta_binomial_shrink(n_league: int, rate_league: float,
                           n_pool: int, rate_pool: float,
                           k: float = _SHRINKAGE_PRIOR_K) -> tuple:
    """
    Empirical-Bayes (Beta-Binomial) shrinkage of a thin/absent per-league
    estimate toward a pooled (cross-league) rate for the same confidence
    bucket — replaces _trust_boundary's hard cliff (19 samples: zero
    correction: 20 samples: full correction) with a continuous blend that
    has no discontinuity and degrades gracefully to "trust the pool" as
    n_league -> 0.

    Treats rate_pool as a Beta(alpha0, beta0) prior with effective sample
    size k (k=20 matches the same bar _MIN_BUCKET_N already uses elsewhere
    in this file, so the two mechanisms agree on "how much data counts as
    real"), updates with this league's own bucket outcomes, and returns
    (posterior_mean, lower95, upper95).

    The interval uses a normal approximation to the Beta posterior's
    variance rather than an exact Beta quantile (scipy.stats.beta.ppf) —
    deliberately avoids adding scipy as a hard dependency purely for a
    quantile lookup, consistent with _apply_isotonic_breakpoints's own
    choice to do plain linear interpolation rather than depend on sklearn
    at apply time. Accurate enough once alpha+beta isn't tiny, which the
    k=20 floor already guarantees even at n_league=0.
    """
    if n_pool == 0 and n_league == 0:
        return 0.5, 0.0, 1.0   # no information anywhere — maximally uncertain
    # If the pool itself has no data for this bucket, there's nothing to
    # shrink toward — fall back to the league's own rate unshrunk (equal to
    # k=0), rather than dividing by a meaningless empty pool.
    pool_rate = rate_pool if n_pool > 0 else rate_league
    alpha0 = k * pool_rate
    beta0  = k * (1.0 - pool_rate)
    s_league = n_league * rate_league
    alpha = alpha0 + s_league
    beta  = beta0 + (n_league - s_league)
    total = alpha + beta
    mean  = alpha / total
    var   = (alpha * beta) / (total ** 2 * (total + 1))
    sd    = math.sqrt(max(var, 0.0))
    lower = max(0.0, mean - 1.96 * sd)
    upper = min(1.0, mean + 1.96 * sd)
    return mean, lower, upper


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


def _save_isotonic_to_json(global_bp: Optional[list], league_bp: dict, n: int,
                            bucket_stats: Optional[dict] = None):
    """Persist isotonic breakpoints as plain JSON (global + per-league).

    bucket_stats (added alongside the breakpoints, not replacing them) is
    what apply_calibration_with_interval shrinks toward for any raw_prob
    that falls outside the breakpoints' own fitted domain — see
    _beta_binomial_shrink. Optional/backward-compatible: old callers that
    don't pass it just get {} written, and apply_calibration_with_interval
    falls back to raw-prob-passthrough for anything beyond the trust
    boundary in that case, same as the pre-shrinkage behavior.
    """
    payload = {
        "fitted_at":     datetime.utcnow().isoformat(),
        "n_samples":     n,
        "global":        global_bp or [],
        "by_league":     league_bp,
        "bucket_stats":  bucket_stats or {},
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


def _apply_calibration_from_fit(raw_prob: float, league: str | None, data: dict) -> tuple:
    """
    Core calibration lookup — isotonic breakpoints where the fit is trusted,
    empirical-Bayes shrinkage otherwise. Factored out of
    apply_calibration_with_interval so walk_forward_backtest can score a
    fold against an in-memory, fold-specific fit (built only from strictly
    earlier folds) instead of the saved JSON — the backtest's whole point is
    to measure how well THIS lookup logic performs on genuinely future data,
    so it must run the identical code path production uses, not a
    reimplementation that could quietly drift from it.

    `data` shape matches what _load_isotonic_from_json()/_save_isotonic_to_json()
    use: {"global": [[x,y],...], "by_league": {lg: [[x,y],...]},
          "bucket_stats": {"global": [[n,rate],...], "by_league": {lg: [...]}}}.

    Returns (calibrated_prob, lower95, upper95, n_league) — see
    apply_calibration_with_interval's docstring for the return contract.
    """
    breakpoints = (data.get("by_league", {}).get(league) if league else None) or data.get("global")
    if breakpoints and breakpoints[0][0] <= raw_prob <= breakpoints[-1][0]:
        corrected = round(max(0.01, min(0.99, _apply_isotonic_breakpoints(raw_prob, breakpoints))), 4)
        return corrected, corrected, corrected, -1

    bucket_stats = data.get("bucket_stats") or {}
    global_buckets = bucket_stats.get("global") or []
    league_buckets = (bucket_stats.get("by_league") or {}).get(league) or []

    i = min(int(raw_prob * 10), 9)
    n_pool,   rate_pool   = tuple(global_buckets[i]) if i < len(global_buckets) else (0, raw_prob)
    n_league, rate_league = tuple(league_buckets[i]) if i < len(league_buckets) else (0, raw_prob)

    if n_pool == 0 and n_league == 0:
        return raw_prob, raw_prob, raw_prob, 0

    mean, lower, upper = _beta_binomial_shrink(n_league, rate_league, n_pool, rate_pool)
    return round(mean, 4), round(lower, 4), round(upper, 4), n_league


def apply_calibration_with_interval(raw_prob: float, league: str | None = None):
    """
    Like apply_calibration, but also returns how much this specific number
    should be trusted — a 95% interval plus the sample count backing it —
    instead of silently returning a bare point estimate.

    Returns (calibrated_prob, lower95, upper95, n_league):
      n_league == -1  → raw_prob fell within the isotonic fit's own trust
                         boundary (already well-supported; lower/upper both
                         equal calibrated_prob, no extra shrinkage applied).
      n_league >= 0   → raw_prob was beyond that boundary. calibrated_prob
                         is now an empirical-Bayes shrinkage estimate toward
                         the pooled (cross-league) rate for the same
                         confidence bucket — see _beta_binomial_shrink —
                         rather than the previous behavior of returning
                         raw_prob completely unchanged. n_league is how many
                         of this league's own outcomes back the estimate;
                         0 means it's entirely pool-derived.

    A caller that only wants the point estimate should keep using
    apply_calibration(), which wraps this. Callers deciding whether to act
    on a thin estimate (e.g. models/entry_alerter.py's flip-risk alert)
    should gate on lower95, not calibrated_prob — a 35% gap backed by
    n=200 and the same 35% gap backed by n=2 are not equally trustworthy,
    even though the point estimate looks identical.
    """
    data = _load_isotonic_from_json()
    if not data:
        return raw_prob, raw_prob, raw_prob, 0
    return _apply_calibration_from_fit(raw_prob, league, data)


def apply_calibration(raw_prob: float, league: str | None = None) -> float:
    """
    Apply the learned calibration curve to a raw probability — point
    estimate only. See apply_calibration_with_interval for the same
    correction plus a trust interval and sample count.

    Replaces the old single-factor + hand-coded-taper approach: instead of
    one multiplicative correction applied uniformly below a manually chosen
    cutoff, this looks up where raw_prob falls on a curve fit directly from
    the calibration data — so a bucket that needs inflating (e.g. 50-70%,
    historically underconfident) and a bucket that needs deflating (e.g.
    80-100%, historically overconfident) each get the correction the data
    actually supports, with no manually-set taper boundary.

    Falls back to raw_prob unchanged if nothing has been fit yet (fresh
    install / not enough outcomes anywhere) — same graceful-degradation
    behavior the old factor==1.0 case had.
    """
    calibrated, _, _, _ = apply_calibration_with_interval(raw_prob, league)
    return calibrated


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

    # Per-bucket (n, rate) for apply_calibration_with_interval's shrinkage —
    # covers every raw_prob beyond the isotonic fit's own trust boundary,
    # which the tiny per-bucket counts at the confidence extremes mean is
    # most raw_probs a flip-risk-style feature actually sees in practice.
    bucket_stats = {
        "global":    _bucket_stats(all_outcomes),
        "by_league": {league: _bucket_stats(pairs) for league, pairs in by_league.items()},
    }

    if save_correction:
        _save_correction_to_db(factor, brier, len(all_outcomes), league_factors=league_factors)
        _save_isotonic_to_json(global_bp, league_bp, len(all_outcomes), bucket_stats=bucket_stats)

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


_BACKTEST_N_FOLDS = 5   # chronological folds. Coarser than per-match walk-forward
                         # (the textbook definition) on purpose: refitting an
                         # isotonic curve ~2,300 times for a diagnostic report is
                         # wasted work when a handful of expanding-window folds
                         # already answers the real question (does calibrating on
                         # the past help on genuinely future matches?) without
                         # shrinking most folds below the isotonic min-sample bar.


def walk_forward_backtest(n_folds: int = _BACKTEST_N_FOLDS) -> dict:
    """
    Chronological (not in-sample) validation of the calibration pipeline.

    run_calibration_report() fits breakpoints on all_outcomes and immediately
    scores Brier/log-loss on that SAME all_outcomes — every point the curve is
    scored against also helped shape the curve, which flatters the result (a
    curve fit including a match's own outcome will always look closer to that
    outcome than a curve that never saw it). This answers the question that
    actually matters for deciding whether to trust the pipeline: does
    calibrating on past results improve predictions on matches that hadn't
    happened yet, or not?

    Sorts every outcome by logged_at, splits into n_folds contiguous
    chronological blocks, and for each fold fits breakpoints + bucket_stats
    using ONLY strictly-earlier folds (an expanding window), then scores that
    fold's own raw vs. calibrated predictions against that fit via
    _apply_calibration_from_fit — the exact same lookup apply_calibration_with_
    interval() uses in production, just fed an in-memory fold-specific fit
    instead of the saved JSON, so nothing here can leak future data into a
    fold's own calibration and the backtest measures the real code path.

    The first fold (and any fold with <_ISOTONIC_MIN_SAMPLES of prior training
    data) has nothing trustworthy to fit yet and is scored raw-only — that's
    real cold-start behavior, not a gap in the backtest.

    Read-only: never writes to isotonic_calibration.json or trades.db. Run
    manually (`python3 -m learning.confidence_calibrator --backtest`) as an
    ongoing check, not on any hot path.
    """
    rows = _iter_outcome_rows()
    if len(rows) < n_folds * 10:
        msg = f"Too few outcomes ({len(rows)}) for a {n_folds}-fold walk-forward backtest."
        print(f"[calibrator] {msg}")
        return {"error": msg}

    rows.sort(key=lambda r: r[3])  # chronological by logged_at ("" sorts first)

    fold_size = len(rows) // n_folds
    folds = [rows[i * fold_size:(i + 1) * fold_size] for i in range(n_folds - 1)]
    folds.append(rows[(n_folds - 1) * fold_size:])  # last fold absorbs the remainder

    fold_reports: list = []
    pooled_raw_all: list = []       # every fold, incl. unfittable cold-start — FYI only
    pooled_raw_matched: list = []   # only folds that also got calibrated — fair baseline
    pooled_cal: list = []
    league_raw: dict = defaultdict(list)
    league_cal: dict = defaultdict(list)

    train: list = []                       # (p, o, w) accumulated from earlier folds
    train_by_league: dict = defaultdict(list)

    for fold_idx, fold in enumerate(folds):
        test_triplets = [(p, o, w) for p, o, w, _logged_at, _lg in fold]
        raw_brier, raw_ll = _brier_score(test_triplets), _log_loss(test_triplets)
        pooled_raw_all.extend(test_triplets)

        if len(train) < _ISOTONIC_MIN_SAMPLES:
            fold_reports.append({
                "fold": fold_idx, "n": len(fold), "n_train": len(train),
                "raw_brier": raw_brier, "raw_log_loss": raw_ll,
                "calibrated_brier": None, "calibrated_log_loss": None,
                "improvement_brier": None,
                "note": "insufficient prior data to fit — scored raw only (real cold start)",
            })
        else:
            global_bp = _fit_isotonic_breakpoints(train, _ISOTONIC_MIN_SAMPLES)
            league_bp = {}
            for lg, pairs in train_by_league.items():
                bp = _fit_isotonic_breakpoints(pairs, _ISOTONIC_MIN_SAMPLES_LEAGUE)
                if bp:
                    league_bp[lg] = bp
            fit_data = {
                "global":       global_bp or [],
                "by_league":    league_bp,
                "bucket_stats": {
                    "global":    _bucket_stats(train),
                    "by_league": {lg: _bucket_stats(pairs) for lg, pairs in train_by_league.items()},
                },
            }

            calibrated_triplets = []
            for p, o, w, _logged_at, lg in fold:
                cal, _lo, _hi, _n = _apply_calibration_from_fit(p, lg, fit_data)
                calibrated_triplets.append((cal, o, w))
                league_raw[lg].append((p, o, w))
                league_cal[lg].append((cal, o, w))

            cal_brier, cal_ll = _brier_score(calibrated_triplets), _log_loss(calibrated_triplets)
            fold_reports.append({
                "fold": fold_idx, "n": len(fold), "n_train": len(train),
                "raw_brier": raw_brier, "raw_log_loss": raw_ll,
                "calibrated_brier": cal_brier, "calibrated_log_loss": cal_ll,
                "improvement_brier": round(raw_brier - cal_brier, 4),
            })
            pooled_raw_matched.extend(test_triplets)
            pooled_cal.extend(calibrated_triplets)

        # Expanding window: this fold becomes training data for the next one.
        train.extend(test_triplets)
        for p, o, w, _logged_at, lg in fold:
            train_by_league[lg].append((p, o, w))

    # raw_brier_all/n_total cover every row (incl. the cold-start fold that never
    # got calibrated) — reference only. The actual before/after comparison below
    # must use the SAME subset on both sides (pooled_raw_matched vs pooled_cal),
    # or a fold with an inherently different raw score (e.g. cold-start fold 0,
    # which happens to have the lowest raw Brier of any fold here) would silently
    # bias the "raw" baseline it's being compared against.
    pooled = {
        "n_total":      len(pooled_raw_all),
        "raw_brier_all": _brier_score(pooled_raw_all),
    }
    if pooled_cal:
        pooled["n"]                   = len(pooled_cal)
        pooled["raw_brier"]           = _brier_score(pooled_raw_matched)
        pooled["raw_log_loss"]        = _log_loss(pooled_raw_matched)
        pooled["calibrated_brier"]    = _brier_score(pooled_cal)
        pooled["calibrated_log_loss"] = _log_loss(pooled_cal)
        pooled["improvement_brier"]   = round(pooled["raw_brier"] - pooled["calibrated_brier"], 4)
    else:
        pooled["n"] = 0
        pooled["raw_brier"] = None
        pooled["raw_log_loss"] = None
        pooled["calibrated_brier"] = None
        pooled["calibrated_log_loss"] = None
        pooled["improvement_brier"] = None

    league_summary = {}
    for lg in league_cal:
        if len(league_cal[lg]) < 5:
            continue
        league_summary[lg] = {
            "n":                    len(league_cal[lg]),
            "raw_brier":            _brier_score(league_raw[lg]),
            "calibrated_brier":     _brier_score(league_cal[lg]),
            "raw_log_loss":         _log_loss(league_raw[lg]),
            "calibrated_log_loss":  _log_loss(league_cal[lg]),
        }

    report = {
        "n_folds":        n_folds,
        "total_outcomes":  len(rows),
        "folds":           fold_reports,
        "pooled":          pooled,
        "by_league":       league_summary,
    }
    _print_backtest_report(report)
    return report


def _print_backtest_report(r: dict):
    print("\n" + "=" * 65)
    print(f"  WALK-FORWARD BACKTEST — {datetime.now().strftime('%Y-%m-%d')} "
          f"({r['n_folds']} chronological folds, {r['total_outcomes']} outcomes)")
    print("=" * 65)
    print("\n  PER FOLD (train = strictly earlier folds only):")
    print("  " + "-" * 60)
    for f in r["folds"]:
        if f["calibrated_brier"] is None:
            print(f"  fold {f['fold']}  n={f['n']:<4} train={f['n_train']:<5} "
                  f"raw brier {f['raw_brier']:.4f}  ({f['note']})")
        else:
            imp = f["improvement_brier"]
            flag = "✅" if imp > 0 else ("⚠️" if imp < -0.005 else "≈")
            print(f"  fold {f['fold']}  n={f['n']:<4} train={f['n_train']:<5} "
                  f"raw brier {f['raw_brier']:.4f} → calibrated {f['calibrated_brier']:.4f}  "
                  f"({imp:+.4f}) {flag}")

    p = r["pooled"]
    print(f"\n  POOLED (folds with a fit only — n={p['n']} of {p['n_total']} total, "
          f"same rows on both sides):")
    print("  " + "-" * 60)
    if p["calibrated_brier"] is not None:
        print(f"  raw brier {p['raw_brier']:.4f} → calibrated {p['calibrated_brier']:.4f}  "
              f"({p['improvement_brier']:+.4f})")
        print(f"  raw log-loss {p['raw_log_loss']:.4f} → calibrated {p['calibrated_log_loss']:.4f}")
    else:
        print(f"  No fold had enough prior data to fit — raw brier across all "
              f"{p['n_total']} outcomes: {p['raw_brier_all']:.4f} only.")

    if r["by_league"]:
        print("\n  BY LEAGUE (out-of-sample, folds with a fit only):")
        print("  " + "-" * 60)
        for lg, s in sorted(r["by_league"].items(), key=lambda x: -x[1]["n"]):
            imp = round(s["raw_brier"] - s["calibrated_brier"], 4)
            flag = "✅" if imp > 0 else ("⚠️" if imp < -0.005 else "≈")
            print(f"  {lg:<16} n={s['n']:<5} raw {s['raw_brier']:.4f} → "
                  f"calibrated {s['calibrated_brier']:.4f}  ({imp:+.4f}) {flag}")
    print("=" * 65)


if __name__ == "__main__":
    import sys
    if "--backtest" in sys.argv:
        walk_forward_backtest()
    else:
        run_calibration_report()