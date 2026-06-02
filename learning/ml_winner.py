"""
Match Winner ML Classifier — Mechanism 4b.

Trains a Gradient Boosting classifier on 2135+ completed T20 matches to
predict P(batting-first team wins).

Training data: historical_matches.json — every match has first_innings
(target setter's score) and second_innings (chaser's score), so the ground
truth label is trivially derived: batting_team_won = first > second.

RECENCY WEIGHTING: Each year decays exponentially (decay=0.5).
  2026=1.0, 2025=0.61, 2024=0.37, 2023=0.22, 2022=0.13, 2021=0.08
This matters because bat-first win rates shift significantly year-to-year:
  IPL 2026 = 37% bat-first (vs 48% historical avg)
  PSL 2026 = 35%           (vs 55% historical avg)
  T20 Blast 2026 = 40%     (vs 52% historical avg)
Without recency weighting the model would be off by 10-15% on current season.

Blend weight: 40% ML / 60% rule-based (pre-match, no live data).
             60% ML / 40% rule-based (live, after powerplay).

Usage:
    python3 -m learning.ml_winner          # train and report
    python3 -m learning.ml_winner --test   # train + test a prediction
"""
import json
import math
import pickle
from datetime import datetime
from pathlib import Path
from typing import Optional

_ROOT       = Path(__file__).parent.parent
_HIST_PATH  = _ROOT / "database" / "historical_matches.json"
WINNER_MODEL_PATH = _ROOT / "database" / "ml_winner.pkl"

_LEAGUES   = ["IPL", "PSL", "T20_BLAST", "THE_HUNDRED", "CPL", "ILT20", "SA20", "BBL", "MLC", "T20_MUMBAI"]
_DEW_SCORE = {"HIGH": 1, "MEDIUM": 0, "LOW": -1, "NONE": -1}
RECENCY_DECAY = 0.5   # same as ml_projection


def recency_weight(date_str: str) -> float:
    """2026=1.0, 2025=0.607, 2024=0.368, 2023=0.223, 2022=0.135, 2021=0.082"""
    try:
        years_ago = max(0, datetime.now().year - int(str(date_str)[:4]))
        return math.exp(-RECENCY_DECAY * years_ago)
    except Exception:
        return 0.5


FEATURE_NAMES = [
    "first_innings",          # actual (training) or projected (inference)
    "first_innings_vs_avg",   # how far above/below venue average
    "pp_runs",
    "pp_wickets",
    "pp_run_rate",            # pp_runs / 6
    "first_innings_wickets",  # wickets lost by batting team — scrappy 180/9 vs clean 180/4
    "death_run_rate",         # death overs (16–20) run rate — captures batting depth/finishers
    "is_night_game",
    "venue_avg",              # venue first_innings average
    "venue_chase_win_pct",    # how often chaser wins at this venue
    "venue_dew_score",        # dew factor encoded
    "match_year",             # captures year-over-year bat/chase trend shifts
    # League one-hot
    "lg_IPL", "lg_PSL", "lg_T20_BLAST", "lg_THE_HUNDRED",
    "lg_CPL", "lg_ILT20", "lg_SA20", "lg_BBL", "lg_MLC", "lg_T20_MUMBAI",
]


# ── Venue stats lookup ─────────────────────────────────────────────────────────

def _get_venue_stats(venue_key: str) -> tuple:
    """Returns (avg_first_innings, chase_win_pct, dew_score)."""
    try:
        from data.venues import get_venue
        v = get_venue(venue_key)
        if v:
            dew = _DEW_SCORE.get(getattr(v, "dew_factor", "NONE"), 0)
            return (
                float(v.effective_avg()),
                float(getattr(v, "chase_win_pct", 0.50)),
                dew,
            )
    except Exception:
        pass
    return (170.0, 0.50, 0)


def _build_winner_features(record: dict) -> list:
    """Convert a match dict to the classifier feature vector."""
    league    = record.get("league", "")
    venue_key = record.get("venue_key", "")
    first     = float(record.get("first_innings") or record.get("projection_mid", 170))
    pp_r      = float(record.get("pp_runs", 0) or 0)
    pp_w      = float(record.get("pp_wickets", 0) or 0)
    night     = int(bool(record.get("is_night_game", False)))
    # Year feature — lets model learn that 2026 is more chase-dominant than 2022
    date_str   = record.get("date") or record.get("_date") or ""
    match_year = int(str(date_str)[:4]) if len(str(date_str)) >= 4 else datetime.now().year

    v_avg, v_cwp, v_dew = _get_venue_stats(venue_key)
    vs_avg = first - v_avg
    pp_rr  = pp_r / 6.0 if pp_r > 0 else 0.0
    fi_wkts = float(record.get("wickets") or record.get("first_innings_wickets") or 5)
    death_r = float(record.get("death_runs") or 0)
    death_w = float(record.get("death_wickets") or 0)
    death_overs = 5.0 - (death_w * 0.1)  # rough over equivalent
    # Use mean (10.55) when death data absent — keeps feature on the neutral training distribution.
    # Pre-match inference always passes death_run_rate=0 marker; training uses 10.55 mean for missing.
    _MEAN_DEATH_RR = 10.55
    death_rr = death_r / max(death_overs, 1.0) if death_r > 0 else _MEAN_DEATH_RR

    return [
        first, vs_avg, pp_r, pp_w, pp_rr, fi_wkts, death_rr, night,
        v_avg, v_cwp, v_dew, match_year,
        1 if league == "IPL"         else 0,
        1 if league == "PSL"         else 0,
        1 if league == "T20_BLAST"   else 0,
        1 if league == "THE_HUNDRED" else 0,
        1 if league == "CPL"         else 0,
        1 if league == "ILT20"       else 0,
        1 if league == "SA20"        else 0,
        1 if league == "BBL"         else 0,
        1 if league == "MLC"         else 0,
        1 if league == "T20_MUMBAI"  else 0,
    ]


# ── Training ───────────────────────────────────────────────────────────────────

def train_winner_model(verbose: bool = False) -> dict:
    """
    Train the match winner classifier.
    Returns a report dict with accuracy, AUC, and feature importances.
    """
    try:
        from sklearn.ensemble import GradientBoostingClassifier
        from sklearn.model_selection import cross_val_score, StratifiedKFold
        from sklearn.metrics import roc_auc_score
        import numpy as np
    except ImportError:
        return {"status": "error", "message": "scikit-learn not installed. Run: pip install scikit-learn"}

    if not _HIST_PATH.exists():
        return {"status": "error", "message": "historical_matches.json not found"}

    raw  = json.loads(_HIST_PATH.read_text())
    matches = raw.get("matches", []) if isinstance(raw, dict) else raw

    records = []
    labels  = []
    weights = []
    for m in matches:
        first  = m.get("first_innings", 0)
        second = m.get("second_innings", 0)
        if first < 50 or second < 50:
            continue   # abandoned / rain-affected
        records.append(m)
        labels.append(1 if first > second else 0)   # 1 = batting team won
        weights.append(recency_weight(m.get("date", "")))

    if len(records) < 100:
        return {"status": "insufficient_data", "message": f"Only {len(records)} usable matches"}

    X       = np.array([_build_winner_features(r) for r in records])
    y       = np.array(labels)
    W       = np.array(weights)

    model = GradientBoostingClassifier(
        n_estimators=400,
        learning_rate=0.05,
        max_depth=3,
        subsample=0.8,
        random_state=42,
    )
    # sample_weight makes 2026 matches ~12× more influential than 2021
    model.fit(X, y, sample_weight=W)

    # Cross-validated accuracy and AUC
    # Note: sample_weight not passed to CV (sklearn version compat) — model was
    # already fit with weights; CV measures generalisation on unweighted held-out data.
    cv     = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    acc_cv = cross_val_score(model, X, y, cv=cv, scoring="accuracy")
    auc_cv = cross_val_score(model, X, y, cv=cv, scoring="roc_auc")

    acc = float(acc_cv.mean())
    auc = float(auc_cv.mean())

    importances = dict(zip(FEATURE_NAMES, model.feature_importances_.tolist()))
    top = sorted(importances.items(), key=lambda x: x[1], reverse=True)[:7]

    # Class balance overall
    bat_win_rate = float(y.mean())

    # ── True out-of-sample 2026 accuracy ─────────────────────────────────
    # Train a shadow model on pre-2026 data only, then test on 2026 matches.
    # This is genuinely unseen data for the shadow model — honest holdout.
    # (The main model above still trains on everything for best live accuracy.)
    current_year = str(datetime.now().year)
    pre_idx  = [i for i, r in enumerate(records) if str(r.get("date", ""))[:4] != current_year]
    cur_idx  = [i for i, r in enumerate(records) if str(r.get("date", ""))[:4] == current_year]
    acc_2026 = None
    bat_win_rate_2026 = None
    if len(cur_idx) >= 20 and len(pre_idx) >= 100:
        X_pre = X[pre_idx];  y_pre = y[pre_idx];  W_pre = W[pre_idx]
        X_cur = X[cur_idx];  y_cur = y[cur_idx]
        shadow = GradientBoostingClassifier(
            n_estimators=400, learning_rate=0.05,
            max_depth=3, subsample=0.8, random_state=42,
        )
        shadow.fit(X_pre, y_pre, sample_weight=W_pre)
        preds        = shadow.predict(X_cur)
        acc_2026     = float((preds == y_cur).mean())
        bat_win_rate_2026 = float(y_cur.mean())

    WINNER_MODEL_PATH.parent.mkdir(exist_ok=True)
    with open(WINNER_MODEL_PATH, "wb") as f:
        pickle.dump({
            "model":              model,
            "trained_at":         datetime.utcnow().isoformat(),
            "accuracy":           acc,
            "accuracy_2026":      acc_2026,
            "auc":                auc,
            "n_matches":          len(records),
            "bat_first_win_rate": bat_win_rate,
            "feature_importances": importances,
            "recency_decay":      RECENCY_DECAY,
        }, f)

    if verbose:
        _print_training_report(acc, auc, bat_win_rate, len(records), top,
                               acc_2026=acc_2026,
                               n_2026=len(cur_idx))

    return {
        "status":             "success",
        "matches_trained":    len(records),
        "accuracy_overall":   round(acc, 4),
        "accuracy_2026":      round(acc_2026, 4) if acc_2026 else None,
        "auc":                round(auc, 4),
        "bat_first_win_rate": round(bat_win_rate, 3),
        "trained_at":         datetime.utcnow().isoformat(),
        "recency_decay":      RECENCY_DECAY,
        "top_features":       top,
    }


# ── Inference ──────────────────────────────────────────────────────────────────

def ml_winner_predict(
    league: str,
    venue_key: str,
    projected_score: int,
    pp_runs: int = 0,
    pp_wickets: int = 0,
    is_night_game: bool = False,
    first_innings_wickets: int = 0,
    death_run_rate: float = 0.0,
) -> Optional[float]:
    """
    Predict P(batting-first team wins).
    Returns None if model not trained yet.

    Args:
        league:          e.g. "T20_BLAST"
        venue_key:       e.g. "rose_bowl"
        projected_score: first innings projection (or actual if live)
        pp_runs:         powerplay runs scored (0 if pre-match)
        pp_wickets:      powerplay wickets lost (0 if pre-match)
        is_night_game:   True for day-night or floodlit games
    """
    if not WINNER_MODEL_PATH.exists():
        return None
    try:
        import numpy as np
        with open(WINNER_MODEL_PATH, "rb") as f:
            bundle = pickle.load(f)
        model = bundle["model"]
        _MEAN_DEATH_RR = 10.55
        features = _build_winner_features({
            "league":                 league,
            "venue_key":              venue_key,
            "first_innings":          projected_score,
            "pp_runs":                pp_runs,
            "pp_wickets":             pp_wickets,
            "is_night_game":          is_night_game,
            "wickets":                first_innings_wickets or 5,
            # Pass death_runs so _build_winner_features can compute death_rr;
            # 0 → mean imputation handles the pre-match / no-data case.
            "death_runs":             round(death_run_rate * 5) if death_run_rate else 0,
            "death_wickets":          0,
        })
        X = np.array([features])
        prob = float(model.predict_proba(X)[0][1])   # P(class=1) = P(bat team wins)
        return round(prob, 4)
    except Exception:
        return None


def blend_with_rules(rule_prob: float, ml_prob: Optional[float], is_live: bool = False) -> float:
    """
    Blend rule-based probability with ML probability.
    Pre-match: 40% ML, 60% rules.
    Live (post-PP): 60% ML, 40% rules.
    Falls back to rule_prob if ML not available.
    """
    if ml_prob is None:
        return rule_prob
    ml_weight = 0.60 if is_live else 0.40
    blended = (1 - ml_weight) * rule_prob + ml_weight * ml_prob
    return round(max(0.05, min(0.95, blended)), 4)


def get_winner_model_info() -> dict:
    if not WINNER_MODEL_PATH.exists():
        return {"status": "not_trained", "message": "Match winner ML model not yet trained"}
    try:
        with open(WINNER_MODEL_PATH, "rb") as f:
            bundle = pickle.load(f)
        top = sorted(
            bundle.get("feature_importances", {}).items(),
            key=lambda x: x[1], reverse=True
        )[:5]
        return {
            "status":            "active",
            "trained_at":        bundle.get("trained_at"),
            "accuracy":          bundle.get("accuracy"),
            "auc":               bundle.get("auc"),
            "n_matches":         bundle.get("n_matches"),
            "bat_first_win_rate": bundle.get("bat_first_win_rate"),
            "top_features":      top,
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


# ── Report ─────────────────────────────────────────────────────────────────────

def _print_training_report(acc, auc, bat_win_rate, n, top_features,
                            acc_2026=None, n_2026=0):
    print("\n" + "=" * 65)
    print(f"  MATCH WINNER ML MODEL — Trained {datetime.now().strftime('%Y-%m-%d')}")
    print(f"  Recency-weighted (decay={RECENCY_DECAY}: 2026×1.0, 2025×0.61, older↓)")
    print("=" * 65)
    print(f"  Training matches : {n}  (all years, recency-weighted)")
    print(f"  Accuracy (CV-5)  : {acc:.1%}  ← overall across all years")
    if acc_2026 is not None:
        marker = "✅" if acc_2026 >= 0.60 else "⚠️"
        print(f"  Accuracy 2026    : {acc_2026:.1%}  ← {n_2026} matches, TRUE holdout (shadow model trained pre-2026 only) {marker}")
    print(f"  AUC (CV-5)       : {auc:.4f}  (0.5=random, 1.0=perfect)")
    print(f"  Bat-first wins   : {bat_win_rate:.1%}  (historical avg — 2026 is lower)")
    print(f"\n  Top predictive features:")
    for name, imp in top_features:
        bar = "█" * int(imp * 200)
        print(f"    {name:<28} {imp:.4f}  {bar}")
    print("=" * 65)


if __name__ == "__main__":
    import sys
    print("Training match winner classifier...")
    result = train_winner_model(verbose=True)
    if result["status"] == "success":
        acc_str = f"{result['accuracy_overall']:.1%}"
        acc_2026_str = f", 2026-only: {result['accuracy_2026']:.1%}" if result.get('accuracy_2026') else ""
        print(f"\n  Model ready. Accuracy: {acc_str}{acc_2026_str}, AUC: {result['auc']:.4f}")
        if "--test" in sys.argv:
            print("\n  Test predictions:")
            tests = [
                ("Rose Bowl — Hampshire vs Essex",  "T20_BLAST", "rose_bowl",    175, 0,  0, False),
                ("Dharamsala — RCB vs GT (Q1)",     "IPL",       "himachal",     188, 62, 1, True),
                ("Eden Gardens — MI vs KKR",        "IPL",       "eden_gardens", 165, 48, 2, True),
                ("Rose Bowl — 200 posted (live)",   "T20_BLAST", "rose_bowl",    200, 58, 1, True),
            ]
            for label, lg, vk, score, pp_r, pp_w, night in tests:
                p = ml_winner_predict(lg, vk, score, pp_r, pp_w, night)
                print(f"  {label}: bat-first wins {p:.1%}" if p else f"  {label}: model not ready")
    else:
        print(f"  Training failed: {result}")