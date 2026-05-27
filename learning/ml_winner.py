"""
Match Winner ML Classifier — Mechanism 4b.

Trains a Gradient Boosting classifier on 2135+ completed T20 matches to
predict P(batting-first team wins).

Training data: historical_matches.json — every match has first_innings
(target setter's score) and second_innings (chaser's score), so the ground
truth label is trivially derived: batting_team_won = first > second.

The model learns which combination of league, venue profile, score, and
powerplay performance correlates with the batting team winning. This is
then blended into the rule-based win probability from projection_engine.py,
adding a data-driven layer on top of the manual coefficients.

Blend weight: 30% ML / 70% rule-based (pre-match, no live data).
             50% ML / 50% rule-based (live, after powerplay).

Usage:
    python3 -m learning.ml_winner          # train and report
    python3 -m learning.ml_winner --test   # train + test a prediction
"""
import json
import pickle
from datetime import datetime
from pathlib import Path
from typing import Optional

_ROOT       = Path(__file__).parent.parent
_HIST_PATH  = _ROOT / "database" / "historical_matches.json"
WINNER_MODEL_PATH = _ROOT / "database" / "ml_winner.pkl"

_LEAGUES = ["IPL", "PSL", "T20_BLAST", "THE_HUNDRED", "CPL", "ILT20", "SA20", "BBL", "MLC"]
_DEW_SCORE = {"HIGH": 1, "MEDIUM": 0, "LOW": -1, "NONE": -1}

FEATURE_NAMES = [
    "first_innings",          # actual (training) or projected (inference)
    "first_innings_vs_avg",   # how far above/below venue average
    "pp_runs",
    "pp_wickets",
    "pp_run_rate",            # pp_runs / 6
    "is_night_game",
    "venue_avg",              # venue first_innings average
    "venue_chase_win_pct",    # how often chaser wins at this venue
    "venue_dew_score",        # dew factor encoded
    # League one-hot
    "lg_IPL", "lg_PSL", "lg_T20_BLAST", "lg_THE_HUNDRED",
    "lg_CPL", "lg_ILT20", "lg_SA20", "lg_BBL", "lg_MLC",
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

    v_avg, v_cwp, v_dew = _get_venue_stats(venue_key)
    vs_avg = first - v_avg
    pp_rr  = pp_r / 6.0 if pp_r > 0 else 0.0

    return [
        first, vs_avg, pp_r, pp_w, pp_rr, night,
        v_avg, v_cwp, v_dew,
        1 if league == "IPL"         else 0,
        1 if league == "PSL"         else 0,
        1 if league == "T20_BLAST"   else 0,
        1 if league == "THE_HUNDRED" else 0,
        1 if league == "CPL"         else 0,
        1 if league == "ILT20"       else 0,
        1 if league == "SA20"        else 0,
        1 if league == "BBL"         else 0,
        1 if league == "MLC"         else 0,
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
    for m in matches:
        first  = m.get("first_innings", 0)
        second = m.get("second_innings", 0)
        if first < 50 or second < 50:
            continue   # abandoned / rain-affected
        records.append(m)
        labels.append(1 if first > second else 0)   # 1 = batting team won

    if len(records) < 100:
        return {"status": "insufficient_data", "message": f"Only {len(records)} usable matches"}

    X = np.array([_build_winner_features(r) for r in records])
    y = np.array(labels)

    model = GradientBoostingClassifier(
        n_estimators=400,
        learning_rate=0.05,
        max_depth=3,
        subsample=0.8,
        random_state=42,
    )
    model.fit(X, y)

    # Cross-validated accuracy and AUC
    cv     = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    acc_cv = cross_val_score(model, X, y, cv=cv, scoring="accuracy")
    auc_cv = cross_val_score(model, X, y, cv=cv, scoring="roc_auc")

    acc = float(acc_cv.mean())
    auc = float(auc_cv.mean())

    importances = dict(zip(FEATURE_NAMES, model.feature_importances_.tolist()))
    top = sorted(importances.items(), key=lambda x: x[1], reverse=True)[:7]

    # Class balance
    bat_win_rate = float(y.mean())

    WINNER_MODEL_PATH.parent.mkdir(exist_ok=True)
    with open(WINNER_MODEL_PATH, "wb") as f:
        pickle.dump({
            "model":              model,
            "trained_at":         datetime.utcnow().isoformat(),
            "accuracy":           acc,
            "auc":                auc,
            "n_matches":          len(records),
            "bat_first_win_rate": bat_win_rate,
            "feature_importances": importances,
        }, f)

    if verbose:
        _print_training_report(acc, auc, bat_win_rate, len(records), top)

    return {
        "status":            "success",
        "matches_trained":   len(records),
        "accuracy":          round(acc, 4),
        "auc":               round(auc, 4),
        "bat_first_win_rate": round(bat_win_rate, 3),
        "trained_at":        datetime.utcnow().isoformat(),
        "top_features":      top,
    }


# ── Inference ──────────────────────────────────────────────────────────────────

def ml_winner_predict(
    league: str,
    venue_key: str,
    projected_score: int,
    pp_runs: int = 0,
    pp_wickets: int = 0,
    is_night_game: bool = False,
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
        features = _build_winner_features({
            "league":       league,
            "venue_key":    venue_key,
            "first_innings": projected_score,
            "pp_runs":      pp_runs,
            "pp_wickets":   pp_wickets,
            "is_night_game": is_night_game,
        })
        X = np.array([features])
        prob = float(model.predict_proba(X)[0][1])   # P(class=1) = P(bat team wins)
        return round(prob, 4)
    except Exception:
        return None


def blend_with_rules(rule_prob: float, ml_prob: Optional[float], is_live: bool = False) -> float:
    """
    Blend rule-based probability with ML probability.
    Pre-match: 30% ML, 70% rules.
    Live (post-PP): 50% ML, 50% rules.
    Falls back to rule_prob if ML not available.
    """
    if ml_prob is None:
        return rule_prob
    ml_weight = 0.50 if is_live else 0.30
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

def _print_training_report(acc, auc, bat_win_rate, n, top_features):
    print("\n" + "=" * 65)
    print(f"  MATCH WINNER ML MODEL — Trained {datetime.now().strftime('%Y-%m-%d')}")
    print("=" * 65)
    print(f"  Training matches : {n}")
    print(f"  Accuracy (CV-5)  : {acc:.1%}")
    print(f"  AUC (CV-5)       : {auc:.4f}  (0.5=random, 1.0=perfect)")
    print(f"  Bat-first wins   : {bat_win_rate:.1%}  (historical base rate)")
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
        print(f"\n  Model ready. Accuracy: {result['accuracy']:.1%}, AUC: {result['auc']:.4f}")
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
