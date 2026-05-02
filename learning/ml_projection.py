"""
ML Projection Layer — Mechanism 4 (activates after 500+ trades).
Trains a Gradient Boosting model on accumulated trade data.
Retrains every Sunday night automatically.
"""
import pickle
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple

MODEL_PATH = Path(__file__).parent.parent / "database" / "ml_model.pkl"
MIN_TRADES = 100


_BSS_SCORE = {"ELITE": 2, "STRONG": 1, "AVERAGE": 0, "WEAK": -1, "DEPLETED": -2}

# Per-league expected MAE from backtest (May 2026) — gives the model a calibration signal.
_LEAGUE_MAE = {
    "IPL": 29.6, "PSL": 29.9, "BBL": 27.0, "SA20": 28.8, "ILT20": 22.5,
    "CPL": 21.9, "T20_BLAST": 26.3, "THE_HUNDRED": 24.7, "MLC": 29.2,
}

FEATURE_NAMES = [
    "projection_mid", "current_score", "current_wickets", "current_over",
    "weather_cloud_cover", "is_night_game", "edge_pct", "confidence",
    "league_mae",
    "lg_IPL", "lg_PSL", "lg_T20_BLAST", "lg_THE_HUNDRED",
    "lg_CPL", "lg_ILT20", "lg_SA20", "lg_BBL", "lg_MLC",
    "bat_bss_score", "bowl_bss_score",
    "absent_count", "trigger_count",
    "powerplay_runs", "powerplay_wickets",
]


def _build_feature_vector(trade: dict) -> list:
    """Convert a trade dict to a numeric feature vector."""
    league = trade.get("league", "")
    bat_bss = trade.get("batting_team_bss", "AVERAGE")
    bowl_bss = trade.get("bowling_team_bss", "AVERAGE")
    return [
        trade.get("projection_mid", 175),
        trade.get("current_score", 0),
        trade.get("current_wickets", 0),
        trade.get("current_over", 0.0),
        trade.get("weather_cloud_cover", 0.0),
        int(trade.get("is_night_game", 1)),
        trade.get("edge_pct", 0.0),
        trade.get("confidence", 0.6),
        _LEAGUE_MAE.get(league, 27.0),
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
        _BSS_SCORE.get(bat_bss, 0),
        _BSS_SCORE.get(bowl_bss, 0),
        len(trade.get("absent_players") or []),
        len(trade.get("trigger_variables") or []),
        # Phase data — 0 when not yet bowled (pre-match or still in PP)
        trade.get("powerplay_runs", 0) or 0,
        trade.get("powerplay_wickets", 0) or 0,
    ]


def train_ml_model() -> dict:
    """
    Train Gradient Boosting on all accumulated trade data.
    Returns a training report.
    """
    try:
        from sklearn.ensemble import GradientBoostingRegressor
        from sklearn.model_selection import cross_val_score
        import numpy as np
    except ImportError:
        return {"status": "error", "message": "scikit-learn not installed. Run: pip install scikit-learn"}

    from learning.trade_logger import get_all_completed_trades, get_total_trade_count

    total = get_total_trade_count()
    if total < MIN_TRADES:
        return {
            "status": "insufficient_data",
            "message": f"Need {MIN_TRADES} trades, have {total}. ML activates in {MIN_TRADES - total} more trades.",
        }

    trades = get_all_completed_trades()
    trades_with_score = [t for t in trades if t.get("actual_final_score") is not None]

    if len(trades_with_score) < MIN_TRADES:
        return {"status": "insufficient_data", "message": "Not enough completed score trades"}

    X = [_build_feature_vector(t) for t in trades_with_score]
    y = [t["actual_final_score"] for t in trades_with_score]

    X = np.array(X)
    y = np.array(y)

    model = GradientBoostingRegressor(
        n_estimators=500,
        learning_rate=0.05,
        max_depth=4,
        random_state=42,
    )
    model.fit(X, y)

    # Cross-validation R²
    cv_scores = cross_val_score(model, X, y, cv=5, scoring="r2")
    r2 = cv_scores.mean()

    # Feature importances for diagnostics
    importances = dict(zip(FEATURE_NAMES, model.feature_importances_.tolist()))
    top_features = sorted(importances.items(), key=lambda x: x[1], reverse=True)[:5]

    MODEL_PATH.parent.mkdir(exist_ok=True)
    with open(MODEL_PATH, "wb") as f:
        pickle.dump({
            "model": model,
            "trained_at": datetime.utcnow().isoformat(),
            "r2": r2,
            "feature_importances": importances,
        }, f)

    return {
        "status": "success",
        "trades_used": len(trades_with_score),
        "r2": round(r2, 4),
        "trained_at": datetime.utcnow().isoformat(),
        "model_version": f"v{datetime.now().strftime('%Y%m%d')}",
        "top_features": top_features,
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
