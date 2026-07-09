"""
Team recent-form lookup from local historical_matches.json.
Replaces the CricAPI-based get_team_recent_form — zero API calls.
"""
import json
import os
import sys

_DB_PATH = os.path.join(os.path.dirname(__file__), "..", "database", "historical_matches.json")
_EMPTY   = {"wins": 0, "losses": 0, "matches": 0, "win_rate": 0.5, "streak": 0, "momentum": "unknown"}

# Use config.team_matches() for reliable alias resolution across all leagues.
# This covers Birmingham Bears → Warwickshire, Notts Outlaws → Nottinghamshire, etc.
# Fallback to simple substring if import fails (e.g. during unit tests).
try:
    _cfg_dir = os.path.join(os.path.dirname(__file__), "..")
    if _cfg_dir not in sys.path:
        sys.path.insert(0, _cfg_dir)
    from config import team_matches as _cfg_team_matches
    _USE_CONFIG_MATCH = True
except ImportError:
    _USE_CONFIG_MATCH = False

# Keep a lightweight alias table as a secondary fallback / for teams not yet
# in config.TEAM_CANONICAL_NAMES (e.g. brand-new franchises).
_CANONICAL_NAMES: dict[str, str] = {
    "notts outlaws":              "nottinghamshire",
    "notts":                      "nottinghamshire",
    "derbyshire falcons":         "derbyshire",
    "yorkshire vikings":          "yorkshire",
    "lancashire lightning":       "lancashire",
    "kent spitfires":             "kent",
    "northamptonshire steelbacks":"northamptonshire",
    "warwickshire bears":         "warwickshire",
    "birmingham bears":           "warwickshire",   # 2025 franchise brand → county
    "worcestershire rapids":      "worcestershire",
    "leicestershire foxes":       "leicestershire",
    "sussex sharks":              "sussex",
    "hampshire hawks":            "hampshire",
    "durham dynamos":             "durham",
    "glamorgan dragons":          "glamorgan",
    "gloucestershire gladiators": "gloucestershire",
    "middlesex panthers":         "middlesex",
    "somerset sabres":            "somerset",
    "surrey brown caps":          "surrey",
    # IPL franchises
    "royal challengers bengaluru":"royal challengers bangalore",
    "rcb":                        "royal challengers bangalore",
    "csk":                        "chennai super kings",
    "mi":                         "mumbai indians",
    "kkr":                        "kolkata knight riders",
    "srh":                        "sunrisers hyderabad",
    "rr":                         "rajasthan royals",
    "pbks":                       "punjab kings",
    "dc":                         "delhi capitals",
    "lsg":                        "lucknow super giants",
    "gt":                         "gujarat titans",
}


# Module cache keyed by file mtime — this function is called 3-4× per
# projection (batting form, bowling form, chase-quality gate), and re-reading
# + re-sorting a ~1MB JSON each time dominated projection latency.
_matches_cache: list | None = None
_matches_cache_mtime: float = 0.0


def _load_sorted_matches() -> list:
    global _matches_cache, _matches_cache_mtime
    try:
        mtime = os.path.getmtime(_DB_PATH)
    except Exception:
        mtime = 0.0
    if _matches_cache is not None and mtime == _matches_cache_mtime:
        return _matches_cache
    try:
        with open(_DB_PATH) as f:
            data = json.load(f)
        raw = data.get("matches", [])
    except Exception:
        return []
    # Sort all matches by date descending so most-recent are always first.
    # Fall back to empty string for missing dates so they sort last.
    _matches_cache = sorted(
        [m for m in raw if isinstance(m, dict)],
        key=lambda m: m.get("date") or "",
        reverse=True,
    )
    _matches_cache_mtime = mtime
    return _matches_cache


def get_team_recent_form(team_name: str, n: int = 5, league: str = None) -> dict:
    """
    Compute recent form for a team from historical match data.
    Returns: wins, losses, matches, win_rate, streak, momentum

    IMPORTANT: matches are sorted by date (descending) before scanning so that
    matches appended out-of-order to historical_matches.json don't cause form
    to skip recent seasons.  File-insertion order is NOT the same as date order.
    """
    matches = _load_sorted_matches()
    if not matches:
        return _EMPTY

    # Normalise franchise/nickname → canonical county name
    team_lower = team_name.lower().strip()
    team_lower = _CANONICAL_NAMES.get(team_lower, team_lower)

    team_words = [w for w in team_lower.split() if len(w) >= 3]
    if not team_words:
        return _EMPTY

    def _matches_team(name: str) -> bool:
        """
        Check whether a DB team name refers to the same team as our query.
        Uses config.team_matches() (alias-aware, e.g. Birmingham Bears = Warwickshire)
        with a substring fallback for any team not yet in TEAM_CANONICAL_NAMES.
        """
        if _USE_CONFIG_MATCH:
            if _cfg_team_matches(team_lower, name):
                return True
        # Fallback: substring check on normalised canonical name
        nl = name.lower()
        # Also resolve DB name via _CANONICAL_NAMES so "Birmingham Bears" → "warwickshire"
        nl_canon = _CANONICAL_NAMES.get(nl, nl)
        return any(w in nl_canon for w in team_words)

    # Detect gender from input name: if "women" not in team_name, only count men's games.
    _query_is_women = "women" in team_lower
    _query_is_men   = not _query_is_women

    def _scan(match_list, max_results):
        res = []
        for m in match_list:
            if league and m.get("league") != league:
                continue
            bat  = m.get("batting_team", "") or ""
            bowl = m.get("bowling_team", "") or ""
            fi   = m.get("first_innings") or 0
            si   = m.get("second_innings") or 0
            # Require both innings substantive: fi>0 with si=0 (unfinished/rain)
            # was previously counted as a bat-first WIN in the form record.
            if fi < 50 or si < 50:
                continue
            _match_is_women = "women" in bat.lower() or "women" in bowl.lower()
            if _query_is_men and _match_is_women:
                continue
            if _query_is_women and not _match_is_women:
                continue
            if _matches_team(bat):
                res.append(fi > si)
            elif _matches_team(bowl):
                res.append(si > fi)
            else:
                continue
            if len(res) >= max_results:
                break
        return res

    # Use today's calendar year as the current-season boundary so that T20 Blast
    # (and any other league that starts in the same calendar year as IPL) correctly
    # anchors to the running season even when the DB's most-recent entry is an IPL
    # game.  Previously used the date of the last DB entry, which caused county teams
    # to fall back to 2025 form whenever no 2026 T20B matches were in the DB yet.
    import datetime as _dt_mod
    _current_year = str(_dt_mod.date.today().year)
    _current_season = [m for m in matches if (m.get("date") or "").startswith(_current_year)]
    results = _scan(_current_season, n)
    if not results:
        # Truly no data this season — fall back to last season as a prior only.
        # Recency guard (Jul 2026): cap the fallback at ~18 months. Momentum from
        # two seasons ago (different squad, different coach) is noise, not form —
        # previously this scanned the entire multi-year history.
        _cutoff = (_dt_mod.date.today() - _dt_mod.timedelta(days=550)).strftime("%Y-%m-%d")
        _recent_window = [m for m in matches if (m.get("date") or "") >= _cutoff]
        results = _scan(_recent_window, n)

    if len(results) < 2:
        return _EMPTY

    wins  = sum(results)
    total = len(results)
    wr    = wins / total

    streak = 0
    for res in results:
        if res and streak >= 0:
            streak += 1
        elif not res and streak <= 0:
            streak -= 1
        else:
            break

    momentum = (
        "hot"     if wr >= 0.70 else
        "warm"    if wr >= 0.55 else
        "cold"    if wr <= 0.30 else
        "neutral"
    )

    return {
        "wins":     wins,
        "losses":   total - wins,
        "matches":  total,
        "win_rate": round(wr, 3),
        "streak":   streak,
        "momentum": momentum,
    }
