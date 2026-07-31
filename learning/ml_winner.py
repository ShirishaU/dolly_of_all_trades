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

_LEAGUES   = ["IPL", "PSL", "T20_BLAST", "THE_HUNDRED", "CPL", "ILT20", "SA20", "BBL", "MLC", "T20_MUMBAI", "WTB",
              "THE_HUNDRED_WOMEN"]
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
    # ── Chronological team features (Jul 2026) — computed from PRIOR matches
    # only, so training has no look-ahead. The model previously had ZERO
    # team-quality signal: two identical scoreboards got identical
    # probabilities regardless of who was defending.
    "bat_form8",              # batting team win rate, last 8 completed games
    "bowl_form8",             # bowling team win rate, last 8
    "bowl_chase8",            # bowling team's chase win rate, last 8 chases
    "bat_scoring5",           # batting team mean 1st-inn score (last 5) − league avg
    "h2h_rate",               # batting team's win rate in prior meetings vs this opponent
    # League one-hot
    "lg_IPL", "lg_PSL", "lg_T20_BLAST", "lg_THE_HUNDRED",
    "lg_CPL", "lg_ILT20", "lg_SA20", "lg_BBL", "lg_MLC", "lg_T20_MUMBAI",
    "lg_WTB",   # Women's Blast — structurally lower scoring
    "lg_THE_HUNDRED_WOMEN",
]

_LEAGUE_BAT_AVG = {  # anchors for bat_scoring5 (from data/team_stats.py)
    "IPL": 189.4, "PSL": 180.6, "T20_BLAST": 172.0, "CPL": 171.1, "MLC": 171.1,
    "SA20": 167.5, "BBL": 165.1, "ILT20": 160.9, "THE_HUNDRED": 144.1,
    "T20_MUMBAI": 168.0, "WTB": 150.0,
    # measured directly from historical_matches (156 usable matches, 2026-07-24)
    "THE_HUNDRED_WOMEN": 126.3,
}


# ── Chronological team-state tracking ─────────────────────────────────────────

def _new_team_state():
    from collections import deque
    return {"results": deque(maxlen=8), "bat_scores": deque(maxlen=5),
            "chases": deque(maxlen=8)}


def _rolling_features(state: dict, h2h: dict, bat: str, bowl: str, league: str) -> dict:
    """Features for an upcoming match from the CURRENT state (prior matches only).

    state/h2h are keyed by (team, league), not bare team name — several county
    names (Surrey, Essex, Lancashire, etc.) are shared verbatim between men's
    T20_BLAST and WTB, and without the league qualifier their rolling form and
    H2H would silently blend across two unrelated competitions.
    """
    def _rate(d, default=0.5, min_n=3):
        return (sum(d) / len(d)) if len(d) >= min_n else default
    bs = state.get((bat, league)) or _new_team_state()
    ws = state.get((bowl, league)) or _new_team_state()
    key = (bat, bowl, league) if bat <= bowl else (bowl, bat, league)
    wins, n = h2h.get(key, (0, 0))
    if n >= 2:
        a_rate = wins / n
        h2h_rate = a_rate if bat <= bowl else 1.0 - a_rate
    else:
        h2h_rate = 0.5
    scores = bs["bat_scores"]
    scoring = (sum(scores) / len(scores) - _LEAGUE_BAT_AVG.get(league, 170.0)) if len(scores) >= 2 else 0.0
    return {
        "bat_form8":   _rate(bs["results"]),
        "bowl_form8":  _rate(ws["results"]),
        "bowl_chase8": _rate(ws["chases"]),
        "bat_scoring5": scoring,
        "h2h_rate":    h2h_rate,
    }


def _update_team_state(state: dict, h2h: dict, m: dict) -> None:
    """Fold one completed match into the rolling stores. Keyed by (team,
    league) — see _rolling_features' docstring for why."""
    bat    = (m.get("batting_team") or "").lower().strip()
    bowl   = (m.get("bowling_team") or "").lower().strip()
    league = (m.get("league") or "").strip()
    if not bat or not bowl:
        return
    bat_key, bowl_key = (bat, league), (bowl, league)
    bat_won = (m.get("first_innings") or 0) > (m.get("second_innings") or 0)
    state.setdefault(bat_key, _new_team_state())
    state.setdefault(bowl_key, _new_team_state())
    state[bat_key]["results"].append(1 if bat_won else 0)
    state[bowl_key]["results"].append(0 if bat_won else 1)
    state[bat_key]["bat_scores"].append(m.get("first_innings") or 0)
    state[bowl_key]["chases"].append(0 if bat_won else 1)
    key = (bat, bowl, league) if bat <= bowl else (bowl, bat, league)
    wins, n = h2h.get(key, (0, 0))
    a_won = bat_won if bat <= bowl else not bat_won
    h2h[key] = (wins + (1 if a_won else 0), n + 1)


def _load_training_matches() -> list:
    """All usable completed matches, chronologically sorted.

    Prefers SQLite (historical_matches table) which holds ~950 matches from
    older dataset versions that the JSON no longer carries — a 70% larger
    training set. Deduped by (date, teams): the dashboard recorder and the old
    bulk load assigned different match_ids to the same fixture in 26 cases.
    """
    matches = []
    try:
        from database.db import get_historical_matches
        matches = [dict(r) for r in get_historical_matches()]
    except Exception:
        pass
    if not matches and _HIST_PATH.exists():
        raw = json.loads(_HIST_PATH.read_text())
        matches = raw.get("matches", []) if isinstance(raw, dict) else raw

    seen = set()
    out = []
    for m in sorted(matches, key=lambda x: str(x.get("date") or "")):
        first  = m.get("first_innings") or 0
        second = m.get("second_innings") or 0
        if first < 50 or second < 50:
            continue
        key = (str(m.get("date") or ""), (m.get("batting_team") or "").lower().strip(),
               (m.get("bowling_team") or "").lower().strip())
        if key in seen:
            continue
        seen.add(key)
        out.append(m)
    return out


# ── Venue stats lookup ─────────────────────────────────────────────────────────

def _get_venue_stats(venue_key: str, league: str = "") -> tuple:
    """Returns (avg_first_innings, chase_win_pct, dew_score)."""
    try:
        from data.venues import get_venue
        v = get_venue(venue_key, league)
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


_NEUTRAL_ROLL = {"bat_form8": 0.5, "bowl_form8": 0.5, "bowl_chase8": 0.5,
                 "bat_scoring5": 0.0, "h2h_rate": 0.5}


def _build_winner_features(record: dict, roll: dict | None = None) -> list:
    """Convert a match dict to the classifier feature vector.

    roll: chronological team features from _rolling_features() — neutral
    defaults when unavailable (old callers, teams with no history).
    """
    league    = record.get("league", "")
    venue_key = record.get("venue_key", "")
    first     = float(record.get("first_innings") or record.get("projection_mid", 170))
    pp_r      = float(record.get("pp_runs", 0) or 0)
    pp_w      = float(record.get("pp_wickets", 0) or 0)
    night     = int(bool(record.get("is_night_game", False)))
    # Year feature — lets model learn that 2026 is more chase-dominant than 2022
    date_str   = record.get("date") or record.get("_date") or ""
    match_year = int(str(date_str)[:4]) if len(str(date_str)) >= 4 else datetime.now().year

    v_avg, v_cwp, v_dew = _get_venue_stats(venue_key, league)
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

    r = roll or _NEUTRAL_ROLL

    return [
        first, vs_avg, pp_r, pp_w, pp_rr, fi_wkts, death_rr, night,
        v_avg, v_cwp, v_dew, match_year,
        r["bat_form8"], r["bowl_form8"], r["bowl_chase8"],
        r["bat_scoring5"], r["h2h_rate"],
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
        1 if league == "WTB"         else 0,
        1 if league == "THE_HUNDRED_WOMEN" else 0,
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

    matches = _load_training_matches()   # SQLite ∪ JSON, deduped, date-sorted

    # Chronological pass: rolling team features computed from PRIOR matches
    # only, then the match is folded into the stores — zero look-ahead.
    _state: dict = {}
    _h2h:   dict = {}
    records, labels, weights, rolls = [], [], [], []
    for m in matches:
        first  = m.get("first_innings", 0)
        second = m.get("second_innings", 0)
        bat  = (m.get("batting_team") or "").lower().strip()
        bowl = (m.get("bowling_team") or "").lower().strip()
        roll = _rolling_features(_state, _h2h, bat, bowl, m.get("league", ""))
        _update_team_state(_state, _h2h, m)
        records.append(m)
        rolls.append(roll)
        labels.append(1 if first > second else 0)   # 1 = batting team won
        weights.append(recency_weight(m.get("date", "")))

    if len(records) < 100:
        return {"status": "insufficient_data", "message": f"Only {len(records)} usable matches"}

    X       = np.array([_build_winner_features(r, roll) for r, roll in zip(records, rolls)])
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

# Model cache keyed by pickle mtime — ml_winner_predict runs on every single
# projection (pre-match and live polling); unpickling the ~500KB bundle per
# call was pure waste. A retrain swaps the file, mtime changes, cache refreshes.
_model_cache: dict | None = None
_model_cache_mtime: float = 0.0


# Current team-state cache for inference — rebuilt when historical data changes
_state_cache: tuple | None = None   # (state, h2h)
_state_cache_mtime: float = 0.0


def _current_rolling(batting_team: str, bowling_team: str, league: str) -> dict:
    """Rolling features for an upcoming match from ALL recorded history.
    Returns neutral defaults when team names are missing/unknown."""
    global _state_cache, _state_cache_mtime
    if not batting_team or not bowling_team:
        return dict(_NEUTRAL_ROLL)
    try:
        mtime = _HIST_PATH.stat().st_mtime if _HIST_PATH.exists() else 0.0
        if _state_cache is None or mtime != _state_cache_mtime:
            state: dict = {}
            h2h: dict = {}
            for m in _load_training_matches():
                _update_team_state(state, h2h, m)
            _state_cache = (state, h2h)
            _state_cache_mtime = mtime
        state, h2h = _state_cache
        return _rolling_features(state, h2h,
                                 batting_team.lower().strip(),
                                 bowling_team.lower().strip(), league)
    except Exception:
        return dict(_NEUTRAL_ROLL)


def _load_model_bundle() -> Optional[dict]:
    global _model_cache, _model_cache_mtime
    if not WINNER_MODEL_PATH.exists():
        return None
    try:
        mtime = WINNER_MODEL_PATH.stat().st_mtime
        if _model_cache is not None and mtime == _model_cache_mtime:
            return _model_cache
        with open(WINNER_MODEL_PATH, "rb") as f:
            _model_cache = pickle.load(f)
        _model_cache_mtime = mtime
        return _model_cache
    except Exception as _e:
        # Cross-version sklearn pickles fail HERE (e.g. a 1.8-trained model
        # under 1.9 raises ModuleNotFoundError '_loss') — this except was
        # silent, which hid a completely dead ML blend behind rules-only
        # output. Log loudly: retrain with THIS environment's sklearn.
        import logging
        logging.getLogger(__name__).error(
            f"[ml_winner] MODEL LOAD FAILED ({type(_e).__name__}: {_e}) — "
            f"ML blend disabled. Retrain with this environment's sklearn: "
            f"python3 -m learning.ml_winner")
        return None


def ml_winner_predict(
    league: str,
    venue_key: str,
    projected_score: int,
    pp_runs: int = 0,
    pp_wickets: int = 0,
    is_night_game: bool = False,
    first_innings_wickets: int = 0,
    death_run_rate: float = 0.0,
    batting_team: str = "",
    bowling_team: str = "",
) -> Optional[float]:
    """
    Predict P(batting-first team wins).
    Returns None if model not trained yet, or if `league` isn't one this
    model was actually trained on.

    Args:
        league:          e.g. "T20_BLAST"
        venue_key:       e.g. "rose_bowl"
        projected_score: first innings projection (or actual if live)
        pp_runs:         powerplay runs scored (0 if pre-match)
        pp_wickets:      powerplay wickets lost (0 if pre-match)
        is_night_game:   True for day-night or floodlit games
    """
    if league not in _LEAGUES:
        # Confirmed real (2026-07-24): LPL was added to this codebase on
        # 2026-07-18, twelve days after this model's last training run
        # (2026-07-06) — it has no lg_LPL one-hot column at all. Without this
        # gate, _build_winner_features silently zeroes every league flag and
        # the model still returns a confident-looking prediction, blended in
        # at 40% weight pre-match — extrapolating blind for a league it has
        # literally never seen. Re-ran the real pipeline on both of that
        # day's LPL misses: the rules-only signal correctly favoured the
        # actual winner both times (53-57%, 62%), and the ML component pulled
        # the opposite direction both times (46%, 40%), dragging the blend
        # toward the wrong side. Any league not in _LEAGUES (LPL, KPL, TG20,
        # MPPL, TNPL, ...) falls back to rules-only via blend_with_rules'
        # existing `ml_prob is None` path, same as "model not trained yet".
        return None
    bundle = _load_model_bundle()
    if bundle is None:
        return None
    try:
        import numpy as np
        model = bundle["model"]
        _MEAN_DEATH_RR = 10.55
        roll = _current_rolling(batting_team, bowling_team, league)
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
        }, roll)
        # Feature-schema guard: a running process with stale code once fed a
        # 22-feature vector to a 28-feature model — sklearn raised, the bare
        # except swallowed it, and the ML blend was silently DEAD for a day.
        # Validate explicitly and log loudly so a schema mismatch is visible.
        _expected = getattr(model, "n_features_in_", None)
        if _expected is not None and len(features) != _expected:
            import logging
            logging.getLogger(__name__).error(
                f"[ml_winner] FEATURE MISMATCH: code built {len(features)} features "
                f"but model expects {_expected} — restart with matching code/model. "
                f"ML blend disabled until then.")
            return None
        X = np.array([features])
        prob = float(model.predict_proba(X)[0][1])   # P(class=1) = P(bat team wins)
        return round(prob, 4)
    except Exception as _e:
        import logging
        logging.getLogger(__name__).warning(f"[ml_winner] predict failed: {type(_e).__name__}: {_e}")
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