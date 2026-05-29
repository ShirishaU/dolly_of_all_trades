"""
Team recent-form lookup from local historical_matches.json.
Replaces the CricAPI-based get_team_recent_form — zero API calls.
"""
import json
import os

_DB_PATH = os.path.join(os.path.dirname(__file__), "..", "database", "historical_matches.json")
_EMPTY   = {"wins": 0, "losses": 0, "matches": 0, "win_rate": 0.5, "streak": 0, "momentum": "unknown"}

# Franchise/nickname → canonical county name as it appears in historical_matches.json.
# Required because the API returns "Notts Outlaws" but the DB stores "Nottinghamshire".
_CANONICAL_NAMES: dict[str, str] = {
    "notts outlaws":              "nottinghamshire",
    "notts":                      "nottinghamshire",
    "derbyshire falcons":         "derbyshire",
    "yorkshire vikings":          "yorkshire",
    "lancashire lightning":       "lancashire",
    "kent spitfires":             "kent",
    "northamptonshire steelbacks":"northamptonshire",
    "warwickshire bears":         "warwickshire",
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
    "royal challengers bengaluru":"royal challengers",
    "rcb":                        "royal challengers",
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


def get_team_recent_form(team_name: str, n: int = 5, league: str = None) -> dict:
    """
    Compute recent form for a team from historical match data.
    Returns: wins, losses, matches, win_rate, streak, momentum

    IMPORTANT: matches are sorted by date (descending) before scanning so that
    matches appended out-of-order to historical_matches.json don't cause form
    to skip recent seasons.  File-insertion order is NOT the same as date order.
    """
    try:
        with open(_DB_PATH) as f:
            data = json.load(f)
        raw = data.get("matches", [])
    except Exception:
        return _EMPTY

    # Sort all matches by date descending so most-recent are always first.
    # Fall back to empty string for missing dates so they sort last.
    matches = sorted(
        [m for m in raw if isinstance(m, dict)],
        key=lambda m: m.get("date") or "",
        reverse=True,
    )

    # Normalise franchise/nickname → canonical county name
    team_lower = team_name.lower().strip()
    team_lower = _CANONICAL_NAMES.get(team_lower, team_lower)

    team_words = [w for w in team_lower.split() if len(w) >= 3]
    if not team_words:
        return _EMPTY

    def _matches_team(name: str) -> bool:
        nl = name.lower()
        return any(w in nl for w in team_words)

    results: list[bool] = []
    for m in matches:  # already sorted most-recent first
        if league and m.get("league") != league:
            continue
        bat  = m.get("batting_team", "")
        bowl = m.get("bowling_team", "")
        fi   = m.get("first_innings") or 0
        si   = m.get("second_innings") or 0
        if not (fi or si):
            continue
        if _matches_team(bat):
            results.append(fi > si)  # batting_team won if they scored more
        elif _matches_team(bowl):
            results.append(si > fi)  # bowling_team won if chase succeeded
        else:
            continue
        if len(results) >= n:
            break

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
