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
MIN_TRADES = 500


def _build_feature_vector(trade: dict) -> list:
    """Convert a trade dict to a numeric feature vector."""
    return [
        trade.get("projection_mid", 175),
        trade.get("current_score", 0),
        trade.get("current_wickets", 0),
        trade.get("current_over", 0.0),
        trade.get("weather_cloud_cover", 0.0),
        trade.get("is_night_game", 1),
        trade.get("edge_pct", 0.0),
        trade.get("confidence", 0.6),
        1 if trade.get("league") == "IPL" else 0,
        1 if trade.get("league") == "PSL" else 0,
        1 if trade.get("league") == "T20_BLAST" else 0,
        1 if trade.get("league") == "CPL" else 0,
        1 if trade.get("league") == "ILT20" else 0,
        1 if trade.get("batting_team_bss") == "ELITE" else 0,
        1 if trade.get("batting_team_bss") == "STRONG" else 0,
        1 if trade.get("batting_team_bss") == "WEAK" else 0,
        len(trade.get("absent_players") or []),
        len(trade.get("trigger_variables") or []),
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

    MODEL_PATH.parent.mkdir(exist_ok=True)
    with open(MODEL_PATH, "wb") as f:
        pickle.dump({"model": model, "trained_at": datetime.utcnow().isoformat(), "r2": r2}, f)

    return {
        "status": "success",
        "trades_used": len(trades_with_score),
        "r2": round(r2, 4),
        "trained_at": datetime.utcnow().isoformat(),
        "model_version": f"v{datetime.now().strftime('%Y%m%d')}",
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
        return {
            "status": "active",
            "trained_at": bundle.get("trained_at"),
            "r2": bundle.get("r2"),
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}
