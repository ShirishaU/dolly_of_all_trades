"""
ML Projection Layer — Mechanism 4.
Trains a Gradient Boosting model on historical match data.

Two training sources (used in priority order):
  1. historical_matches.json — 2135+ completed T20 matches with full scores.
     Always available. Used as primary training set.
  2. trades.db (actual_final_score) — real scored trades from live system.
     Appended to historical data as it accumulates.

Predicts: first innings score (used to generate YES/NO on 20-over total).
Separate ml_winner.py handles match winner probability.

RECENCY WEIGHTING: Each year gets exponentially less weight as it ages.
Current year = 1.0, prior year ≈ 0.60, two years ago ≈ 0.37, etc.
This ensures the model is calibrated to THIS season's conditions, not
averaged across years where rosters, pitches and rules differed.

Retrains every Sunday night automatically.
"""
import math
import pickle
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple

MODEL_PATH = Path(__file__).parent.parent / "database" / "ml_model.pkl"
MIN_TRADES = 100
_HIST_PATH = Path(__file__).parent.parent / "database" / "historical_matches.json"

# How steeply to decay past seasons. 0.5 = prior year at 61%, 2 yrs ago 37%.
# Higher value = more aggressive recency bias toward current season.
RECENCY_DECAY = 0.5


def recency_weight(date_str: str) -> float:
    """
    Exponential decay: current year = 1.0, each prior year multiplied by e^-DECAY.
    2026=1.0, 2025=0.607, 2024=0.368, 2023=0.223, 2022=0.135, 2021=0.082
    """
    try:
        match_year   = int(str(date_str)[:4])
        current_year = datetime.now().year
        years_ago    = max(0, current_year - match_year)
        return math.exp(-RECENCY_DECAY * years_ago)
    except Exception:
        return 0.5


_BSS_SCORE = {"ELITE": 2, "STRONG": 1, "AVERAGE": 0, "WEAK": -1, "DEPLETED": -2}

# Per-league expected MAE from backtest (May 2026) — gives the model a calibration signal.
_LEAGUE_MAE = {
    "IPL": 29.6, "PSL": 29.9, "BBL": 27.0, "SA20": 28.8, "ILT20": 22.5,
    "CPL": 21.9, "T20_BLAST": 26.3, "THE_HUNDRED": 24.7, "MLC": 29.2,
}

FEATURE_NAMES = [
    "projection_mid", "current_score", "current_wickets", "current_over",
    "weather_cloud_cover", "is_night_game", "edge_pct", "confidence",
    "league_mae", "match_year",   # ← year captures scoring era drift
    "lg_IPL", "lg_PSL", "lg_T20_BLAST", "lg_THE_HUNDRED",
    "lg_CPL", "lg_ILT20", "lg_SA20", "lg_BBL", "lg_MLC",
    "bat_bss_score", "bowl_bss_score",
    "absent_count", "trigger_count",
    "powerplay_runs", "powerplay_wickets",
]


def _build_feature_vector(trade: dict) -> list:
    """Convert a trade dict to a numeric feature vector. All values are None-safe."""
    league   = trade.get("league") or ""
    bat_bss  = trade.get("batting_team_bss") or "AVERAGE"
    bowl_bss = trade.get("bowling_team_bss") or "AVERAGE"
    # Encode year so model can learn era drift (scoring up +17 runs 2021→2026)
    date_str   = trade.get("_date") or trade.get("logged_at") or trade.get("timestamp") or ""
    match_year = int(str(date_str)[:4]) if len(str(date_str)) >= 4 else datetime.now().year
    # PP data: live trades store in current_score/current_wickets (after enrichment),
    # pre-built historical records use powerplay_runs/powerplay_wickets directly
    pp_runs = (trade.get("powerplay_runs") or trade.get("current_score") or 0)
    pp_wkts = (trade.get("powerplay_wickets") or trade.get("current_wickets") or 0)
    return [
        float(trade.get("projection_mid") or 175),
        float(trade.get("current_score") or 0),
        float(trade.get("current_wickets") or 0),
        float(trade.get("current_over") or 0.0),
        float(trade.get("weather_cloud_cover") or 0.0),
        int(bool(trade.get("is_night_game") or 1)),
        float(trade.get("edge_pct") or 0.0),
        float(trade.get("confidence") or 0.6),
        float(_LEAGUE_MAE.get(league, 27.0)),
        float(match_year),           # era drift: scores +17 runs from 2021→2026
        # League one-hot (all major leagues now covered)
        1 if league == "IPL" else 0,
        1 if league == "PSL" else 0,
        1 if league == "T20_BLAST" else 0,
        1 if league == "THE_HUNDRED" else 0,
        1 if league == "CPL" else 0,
        1 if league == "ILT20" else 0,
        1 if league == "SA20" else 0,
        1 if league == "BBL" else 0,
        1 if league == "MLC" else 0,
        # Team strength as ordinal score instead of sparse dummies
        float(_BSS_SCORE.get(bat_bss, 0)),
        float(_BSS_SCORE.get(bowl_bss, 0)),
        float(len(trade.get("absent_players") or [])),
        float(len(trade.get("trigger_variables") or [])),
        # Phase data — 0 when not yet bowled (pre-match or still in PP)
        float(pp_runs),
        float(pp_wkts),
    ]


def _load_historical_records() -> list:
    """
    Load historical_matches.json and convert to feature-vector-ready dicts.
    These are the primary training records for the score projector.

    Key: projection_mid is set to the VENUE AVERAGE (what we know before
    the match), NOT the actual score. The actual score is only the label (y).
    This ensures the model learns to correct projection errors, not memorise scores.
    """
    import json
    if not _HIST_PATH.exists():
        return []
    try:
        from data.venues import get_venue
        raw = json.loads(_HIST_PATH.read_text())
        matches = raw.get("matches", []) if isinstance(raw, dict) else raw
        records = []
        for m in matches:
            score = m.get("first_innings", 0)
            if score < 50:   # skip abandoned / rain-affected
                continue
            # Use venue average as baseline projection (what we'd know pre-match)
            venue_key = m.get("venue_key", "")
            venue = get_venue(venue_key, m.get("league", "")) if venue_key else None
            venue_avg = int(venue.effective_avg()) if venue else 170

            pp_runs = m.get("pp_runs", 0) or 0
            pp_wkts = m.get("pp_wickets", 0) or 0
            date_str = m.get("date", "2024-01-01")
            records.append({
                "league":              m.get("league", ""),
                "is_night_game":       int(bool(m.get("is_night_game", False))),
                "projection_mid":      venue_avg,   # venue baseline — NOT actual score
                "current_score":       pp_runs,
                "current_wickets":     pp_wkts,
                "current_over":        6.0 if pp_runs > 0 else 0.0,
                "weather_cloud_cover": 0.0,
                "edge_pct":            0.0,
                "confidence":          0.60,
                "batting_team_bss":    "AVERAGE",
                "bowling_team_bss":    "AVERAGE",
                "absent_players":      [],
                "trigger_variables":   [],
                "powerplay_runs":      pp_runs,
                "powerplay_wickets":   pp_wkts,
                "actual_final_score":  score,
                "_date":               date_str,     # kept for sample_weight calc
                "_recency_weight":     recency_weight(date_str),
            })
        return records
    except Exception as e:
        print(f"[ml_projection] Warning loading history: {e}")
        return []


def train_ml_model() -> dict:
    """
    Train Gradient Boosting score projector.
    Primary source: historical_matches.json (2135+ matches).
    Secondary: scored trades from trades.db (appended if available).
    Returns a training report.
    """
    try:
        from sklearn.ensemble import GradientBoostingRegressor
        from sklearn.model_selection import cross_val_score
        import numpy as np
    except ImportError:
        return {"status": "error", "message": "scikit-learn not installed. Run: pip install scikit-learn"}

    # Primary: historical match data
    all_records = _load_historical_records()

    # Secondary: append any scored live trades
    try:
        from learning.trade_logger import get_all_completed_trades
        live_trades = [t for t in get_all_completed_trades()
                       if t.get("actual_final_score") is not None]
        all_records.extend(live_trades)
    except Exception:
        pass

    if len(all_records) < MIN_TRADES:
        return {
            "status": "insufficient_data",
            "message": f"Need {MIN_TRADES} records, found {len(all_records)}",
        }

    X       = [_build_feature_vector(r) for r in all_records]
    y       = [r["actual_final_score"] for r in all_records]
    weights = [r.get("_recency_weight", 1.0) for r in all_records]

    X       = np.array(X)
    y       = np.array(y)
    weights = np.array(weights)

    model = GradientBoostingRegressor(
        n_estimators=500,
        learning_rate=0.05,
        max_depth=4,
        subsample=0.8,
        random_state=42,
    )
    # sample_weight: 2026 data = 1.0, older years decay exponentially.
    # Current year effectively dominates: 171 matches × 1.0 vs 485 × 0.61 for 2025.
    model.fit(X, y, sample_weight=weights)

    cv_scores  = cross_val_score(model, X, y, cv=5, scoring="r2")
    r2         = float(cv_scores.mean())
    mae_scores = -cross_val_score(model, X, y, cv=5, scoring="neg_mean_absolute_error")
    mae        = float(mae_scores.mean())

    importances = dict(zip(FEATURE_NAMES, model.feature_importances_.tolist()))
    top_features = sorted(importances.items(), key=lambda x: x[1], reverse=True)[:5]

    MODEL_PATH.parent.mkdir(exist_ok=True)
    with open(MODEL_PATH, "wb") as f:
        pickle.dump({
            "model":              model,
            "trained_at":         datetime.utcnow().isoformat(),
            "r2":                 r2,
            "mae":                mae,
            "n_historical":       len(_load_historical_records()),
            "n_live":             len(all_records) - len(_load_historical_records()),
            "feature_importances": importances,
        }, f)

    return {
        "status":        "success",
        "records_used":  len(all_records),
        "r2":            round(r2, 4),
        "mae_runs":      round(mae, 1),
        "trained_at":    datetime.utcnow().isoformat(),
        "model_version": f"v{datetime.now().strftime('%Y%m%d')}",
        "top_features":  top_features,
    }


def ml_predict(trade_features: dict) -> Optional[int]:
    """
    Use the trained ML model to predict the final score.
    Falls back to None if model not available.
    """
    if not MODEL_PATH.exists():
        return None
    try:
        import numpy as np
        with open(MODEL_PATH, "rb") as f:
            bundle = pickle.load(f)
        model = bundle["model"]
        X = np.array([_build_feature_vector(trade_features)])
        return int(round(model.predict(X)[0]))
    except Exception:
        return None


def get_model_info() -> dict:
    if not MODEL_PATH.exists():
        return {"status": "not_trained", "message": "ML model not yet trained"}
    try:
        with open(MODEL_PATH, "rb") as f:
            bundle = pickle.load(f)
        importances = bundle.get("feature_importances", {})
        top = sorted(importances.items(), key=lambda x: x[1], reverse=True)[:5] if importances else []
        return {
            "status": "active",
            "trained_at": bundle.get("trained_at"),
            "r2": bundle.get("r2"),
            "top_features": top,
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}
