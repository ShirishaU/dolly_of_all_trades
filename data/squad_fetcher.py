"""
IPL squad fetcher — loads full registered squads from Cricbuzz series-squads API.
Fetched once at startup, cached in memory. Used to enrich XI scraper with
player roles and styles even before playing XI is confirmed.
"""
import json
import time
import logging
from pathlib import Path
from typing import Optional

import requests

logger = logging.getLogger(__name__)

HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}
CACHE_FILE = Path(__file__).parent.parent / "database" / "ipl_squads.json"

# Series ID → team name → team ID
SERIES_TEAMS = {
    9241: {  # IPL 2026
        "Chennai Super Kings":         99705,
        "Delhi Capitals":              99716,
        "Gujarat Titans":              99727,
        "Royal Challengers Bengaluru": 99738,
        "Punjab Kings":                99749,
        "Kolkata Knight Riders":       99760,
        "Sunrisers Hyderabad":         99771,
        "Rajasthan Royals":            99782,
        "Lucknow Super Giants":        99793,
        "Mumbai Indians":              99804,
    }
}

_SQUADS: dict = {}   # team_name → list of player dicts


def _fetch_squad(series_id: int, team_id: int) -> list:
    url = f"https://www.cricbuzz.com/api/cricket-series/series-squads/{series_id}/{team_id}"
    try:
        r = requests.get(url, headers=HEADERS, timeout=10)
        r.raise_for_status()
        data = r.json()
        return [p for p in data.get("player", []) if not p.get("isHeader")]
    except Exception as e:
        logger.warning(f"Squad fetch failed for team {team_id}: {e}")
        return []


def load_squads(series_id: int = 9241, force_refresh: bool = False) -> dict:
    """
    Load all team squads for a series. Uses cached file if available and fresh.
    Returns dict: team_name → list of player dicts.
    """
    global _SQUADS

    if _SQUADS and not force_refresh:
        return _SQUADS

    # Try loading from cache first
    if CACHE_FILE.exists() and not force_refresh:
        try:
            cached = json.loads(CACHE_FILE.read_text())
            if cached.get("series_id") == series_id and cached.get("squads"):
                _SQUADS = cached["squads"]
                logger.info(f"Loaded {len(_SQUADS)} team squads from cache")
                return _SQUADS
        except Exception:
            pass

    # Fetch fresh from Cricbuzz
    teams = SERIES_TEAMS.get(series_id, {})
    squads = {}
    for team_name, team_id in teams.items():
        players = _fetch_squad(series_id, team_id)
        if players:
            squads[team_name] = players
            logger.info(f"Fetched {len(players)} players for {team_name}")
        time.sleep(0.4)

    if squads:
        _SQUADS = squads
        CACHE_FILE.write_text(json.dumps({
            "series_id": series_id,
            "squads": squads,
        }, indent=2))
        logger.info(f"Saved squad cache for {len(squads)} teams")

    return _SQUADS


def get_team_squad(team_name: str) -> list:
    """Return registered squad for a team. Fuzzy-matches team name."""
    if not _SQUADS:
        load_squads()

    # Exact match
    if team_name in _SQUADS:
        return _SQUADS[team_name]

    # Fuzzy match
    tl = team_name.lower()
    for name, players in _SQUADS.items():
        if tl in name.lower() or name.lower() in tl:
            return players
        # Last-word match (e.g. "Kings" matches "Punjab Kings")
        if tl.split()[-1] in name.lower():
            return players

    return []


def get_player_role(player_name: str, team_name: str = "") -> Optional[str]:
    """Return role string for a player: 'Batsman', 'Bowler', 'Batting Allrounder', etc."""
    squads_to_search = [get_team_squad(team_name)] if team_name else list(_SQUADS.values())
    pl = player_name.lower()
    for squad in squads_to_search:
        for p in squad:
            if p.get("name", "").lower() == pl:
                return p.get("role")
    return None


def is_keeper(player_name: str, team_name: str = "") -> bool:
    role = get_player_role(player_name, team_name)
    return bool(role and "WK" in role)


def is_bowler(player_name: str, team_name: str = "") -> bool:
    role = get_player_role(player_name, team_name)
    return bool(role and ("Bowler" in role or "Allrounder" in role))
