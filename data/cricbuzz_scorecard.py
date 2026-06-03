"""
Cricbuzz scorecard API client.
GET /api/mcenter/scorecard/{matchId}  — full innings scorecard with playing XI.

Used to:
  1. Extract playing XI for both teams at/after toss.
  2. Cross-reference with player_stats_2026.json to compute
     a player-strength adjustment for conviction probabilities.
"""
import json
import ssl
import time
import urllib.request
from pathlib import Path
from typing import Optional

HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}
BASE    = "https://www.cricbuzz.com"
TIMEOUT = 8

_ssl_ctx = ssl.create_default_context()
_ssl_ctx.check_hostname = False
_ssl_ctx.verify_mode    = ssl.CERT_NONE

_cache: dict = {}
_TTL  = 120   # 2 min — playing XI doesn't change mid-match

# Player stats loaded once
_STATS_PATH  = Path(__file__).parent.parent / "database" / "player_stats_2026.json"
_PLAYER_STATS: dict = {}
_SQUADS: dict = {}   # normalised_team_name → [player_name, ...]

def _load_player_stats():
    global _PLAYER_STATS
    try:
        _PLAYER_STATS = json.loads(_STATS_PATH.read_text())
    except Exception:
        _PLAYER_STATS = {}

def _load_squads():
    """Load squads for all leagues via the unified squad_loader."""
    global _SQUADS
    try:
        from data.squad_loader import _ensure_loaded, _SQUADS as _sl_squads
        _ensure_loaded()
        merged: dict[str, list[str]] = {}
        for league_squads in _sl_squads.values():
            for team_key, players in league_squads.items():
                merged[team_key] = players
        _SQUADS = merged
    except Exception:
        # Fallback: try the old IPL-only path
        try:
            path = Path(__file__).parent.parent / "database" / "ipl_squads.json"
            raw = json.loads(path.read_text())
            sq  = raw.get("squads", raw) if isinstance(raw, dict) else {}
            _SQUADS = {k.lower(): [p["name"] for p in v] for k, v in sq.items()}
        except Exception:
            _SQUADS = {}

_load_player_stats()
_load_squads()


def get_scorecard(match_id: str) -> dict:
    """Fetch /api/mcenter/scorecard/{matchId}. Returns raw JSON or {}."""
    key = f"sc_{match_id}"
    cached = _cache.get(key)
    if cached and time.time() - cached["ts"] < _TTL:
        return cached["data"]
    try:
        url = f"{BASE}/api/mcenter/scorecard/{match_id}"
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=_ssl_ctx) as r:
            data = json.loads(r.read())
        _cache[key] = {"data": data, "ts": time.time()}
        return data
    except Exception:
        return {}


def get_playing_xi(match_id: str) -> dict:
    """
    Returns {"team_a": [names], "team_b": [names], "team_a_name": str, "team_b_name": str}
    Extracted from the scorecard's batsmenData + bowlersData (union = full XI).
    """
    data = get_scorecard(match_id)
    sc   = data.get("scoreCard", [])
    if not sc:
        return {}

    teams: dict = {}
    for innings in sc:
        bat  = innings.get("batTeamDetails", {})
        bowl = innings.get("bowlTeamDetails", {})

        # Batting team — get all batsmen
        t_id, t_name = bat.get("batTeamId"), bat.get("batTeamName", "")
        if t_id:
            if t_id not in teams:
                teams[t_id] = {"name": t_name, "players": set()}
            for p in bat.get("batsmenData", {}).values():
                if p.get("batName"): teams[t_id]["players"].add(p["batName"])

        # Bowling team — get all bowlers
        b_id, b_name = bowl.get("bowlTeamId"), bowl.get("bowlTeamName", "")
        if b_id:
            if b_id not in teams:
                teams[b_id] = {"name": b_name, "players": set()}
            for p in bowl.get("bowlersData", {}).values():
                if p.get("bowlName"): teams[b_id]["players"].add(p["bowlName"])

    team_list = [{"name": v["name"], "players": list(v["players"])} for v in teams.values()]
    if len(team_list) < 2:
        return {}
    return {
        "team_a_name": team_list[0]["name"],
        "team_a":      team_list[0]["players"],
        "team_b_name": team_list[1]["name"],
        "team_b":      team_list[1]["players"],
    }


def _fuzzy_match(name: str) -> Optional[dict]:
    """
    Match a player name against _PLAYER_STATS keys.
    Priority order:
      1. Exact key match (case-insensitive)
      2. Full name substring match
      3. Initial + surname: "RG Sharma" matches "Rohit Sharma"
         — surname equal AND first character of query matches first char of initials block
      4. First name match: handles "CV Varun" vs "Varun Chakaravarthy"
         — query's first name matches key's last word (some keys are "Initials Firstname")
      5. Unique surname match
    Avoids collisions like "Rohit Sharma" → "Kartik Sharma".
    """
    if not _PLAYER_STATS:
        return None

    name_lo  = name.lower().strip()
    parts    = name_lo.split()
    if not parts:
        return None

    surname   = parts[-1]
    firstname = parts[0]
    first_ch  = firstname[0]   # first character only — NOT "in" check

    # 1. Exact key match
    if name_lo in _PLAYER_STATS:
        return _PLAYER_STATS[name_lo]

    # 2. Full name substring match
    for key, val in _PLAYER_STATS.items():
        key_lo = key.lower()
        if name_lo in key_lo or key_lo in name_lo:
            return val

    # 3. Initial + surname match
    # Key format "XY Surname": key_parts[-1] == surname AND key_parts[0][0] == first_ch
    # Key format "Firstname Surname": key_parts[-1] == surname AND key_parts[0][0] == first_ch
    initial_surname_matches = []
    for key, val in _PLAYER_STATS.items():
        key_lo    = key.lower()
        key_parts = key_lo.split()
        if len(key_parts) < 2:
            continue
        key_surname   = key_parts[-1]
        key_first_blk = key_parts[0]       # "rg" or "rohit"
        if key_surname == surname and key_first_blk[0] == first_ch:
            initial_surname_matches.append((key, val))

    if len(initial_surname_matches) == 1:
        return initial_surname_matches[0][1]
    if len(initial_surname_matches) > 1:
        # Priority 1: full first name match (e.g. "rohit" == "rohit" in "Rohit Sharma")
        for key, val in initial_surname_matches:
            if key.lower().startswith(firstname + " "):
                return val
        # Priority 2: initials-format key preferred when query first name doesn't match
        # any key's full first name — initials keys have short first blocks (1-3 chars)
        # while full-name keys have long first blocks (4+ chars)
        initials_keys = [(k, v) for k, v in initial_surname_matches
                         if len(k.split()[0]) <= 3]
        fullname_keys = [(k, v) for k, v in initial_surname_matches
                         if len(k.split()[0]) > 3]
        # If the query first name doesn't match any full-name key's first name, prefer initials
        fullname_first_match = [k for k, v in fullname_keys
                                 if k.lower().split()[0] == firstname]
        if not fullname_first_match and initials_keys:
            return initials_keys[0][1]
        # Otherwise return first full-name match or first overall
        return (fullname_keys[0][1] if fullname_first_match
                else initial_surname_matches[0][1])

    # 4. First-name match: handles "CV Varun" where key's LAST word is the first name
    # e.g. query "Varun Chakaravarthy" → firstname="varun" → matches key "CV Varun"
    firstname_as_last = [(k, v) for k, v in _PLAYER_STATS.items()
                         if k.lower().split()[-1] == firstname]
    if len(firstname_as_last) == 1:
        return firstname_as_last[0][1]

    # 5. Unique surname match
    surname_matches = [(k, v) for k, v in _PLAYER_STATS.items()
                       if k.lower().endswith(surname)]
    if len(surname_matches) == 1:
        return surname_matches[0][1]

    return None


def get_team_xi_strength(match_id: str, team_name: str,
                         players: list | None = None) -> dict:
    """
    Compute batting + bowling strength score for a team's actual playing XI.

    `players` — optional pre-resolved name list (from xi_store / manual XI).
    When supplied it takes priority over the Cricbuzz scorecard fetch so that
    a manually-entered XI (or a fully-matched scraper result) is used instead
    of the partial scorecard that only lists batters/bowlers seen so far.

    Returns {
        "avg_bat_sr": float,      # average strike rate of top-6
        "avg_bowl_econ": float,   # average economy of bowlers
        "xi_adj": float,          # probability adjustment (-0.08 to +0.08)
        "players_found": int,
        "notes": [str],
    }
    """
    team_lo = team_name.lower()

    # Use caller-supplied list when available (manual XI / scraper XI already resolved)
    if not players:
        xi = get_playing_xi(match_id)
        if xi:
            if any(w in xi["team_a_name"].lower() for w in team_lo.split() if len(w) > 3):
                players = xi["team_a"]
            elif any(w in xi["team_b_name"].lower() for w in team_lo.split() if len(w) > 3):
                players = xi["team_b"]

    # Pre-match fallback: use registered squad when scorecard not yet available
    if not players:
        for squad_key, squad_list in _SQUADS.items():
            if any(w in squad_key for w in team_lo.split() if len(w) > 3):
                players = squad_list
                break

    if not players:
        return {"xi_adj": 0.0, "players_found": 0, "notes": [], "source": "none"}

    bat_srs   = []
    bowl_econs = []
    notes     = []
    found     = 0

    for p in players:
        stats = _fuzzy_match(p)
        if not stats:
            continue
        found += 1
        sr = stats.get("sr")
        if sr and stats.get("balls", 0) >= 30:
            bat_srs.append(sr)
        econ = stats.get("economy")
        if econ and stats.get("bowl_balls", 0) >= 18:
            bowl_econs.append(econ)

    if found < 3:
        return {"xi_adj": 0.0, "players_found": found, "notes": ["Insufficient player data"]}

    # Baseline IPL 2026 averages
    LEAGUE_AVG_SR   = 155.0
    LEAGUE_AVG_ECON = 9.0

    bat_adj  = 0.0
    bowl_adj = 0.0

    if bat_srs:
        avg_sr  = sum(bat_srs) / len(bat_srs)
        bat_adj = (avg_sr - LEAGUE_AVG_SR) / LEAGUE_AVG_SR * 0.12
        bat_adj = max(-0.06, min(0.06, bat_adj))
        notes.append(f"Batting SR {avg_sr:.0f} vs league {LEAGUE_AVG_SR:.0f} → {bat_adj:+.3f}")

    if bowl_econs:
        avg_econ  = sum(bowl_econs) / len(bowl_econs)
        bowl_adj  = (LEAGUE_AVG_ECON - avg_econ) / LEAGUE_AVG_ECON * 0.08
        bowl_adj  = max(-0.04, min(0.04, bowl_adj))
        notes.append(f"Bowling econ {avg_econ:.1f} vs league {LEAGUE_AVG_ECON:.1f} → {bowl_adj:+.3f}")

    xi_adj = round(bat_adj + bowl_adj, 4)
    return {
        "avg_bat_sr":   round(sum(bat_srs)/len(bat_srs), 1)   if bat_srs   else None,
        "avg_bowl_econ": round(sum(bowl_econs)/len(bowl_econs),2) if bowl_econs else None,
        "xi_adj":        xi_adj,
        "players_found": found,
        "notes":         notes,
    }


def get_match_result(match_id: str) -> dict:
    """
    Returns {"winner": str, "complete": bool} from scorecard matchHeader.
    Used for auto-logging outcomes.
    """
    data = get_scorecard(match_id)
    header = data.get("matchHeader", {})
    complete = not data.get("isMatchComplete", True) or header.get("complete", False)
    # Try to extract winner from result
    result  = header.get("result", {})
    winner  = result.get("winningTeam", "")
    if not winner:
        status = header.get("status", "")
        import re
        m = re.match(r'^(.+?)\s+won\b', status, re.IGNORECASE)
        if m:
            winner = m.group(1).strip()
    return {"winner": winner, "complete": complete, "status": header.get("status", "")}
