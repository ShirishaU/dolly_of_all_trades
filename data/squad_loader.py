"""
Unified squad loader for all supported leagues (2026 season).

Provides:
  get_squad(team, league)  → list of player name strings
  get_key_players(team)    → list of overseas/star players with roles
  squad_contains(team, player_name) → bool

Data sources:
  database/t20_blast_2026_squads.json  — 18 T20 Blast teams, player names + overseas stars
  database/ipl_2026_squads.json        — 10 IPL teams, player names + roles + captain
  database/ipl_squads.json             — IPL Cricbuzz API format (fallback)
  database/kpl_squads.json             — 7 KPL teams (Karnataka Premier League)
  database/lpl_squads.json             — 5 LPL teams (Lanka Premier League)
  database/dpl_squads.json             — 8 DPL teams (Delhi Premier League)
"""
import json
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

_DB = Path(__file__).parent.parent / "database"

# league_key → {normalised_team_name → [player_names]}
_SQUADS: dict[str, dict[str, list[str]]] = {}
# normalised_team_name → [{"name": str, "role": str, "country": str}]
_KEY_PLAYERS: dict[str, list[dict]] = {}


def _norm(s: str) -> str:
    return s.lower().strip()


def _load_t20_blast():
    path = _DB / "t20_blast_2026_squads.json"
    if not path.exists():
        return
    try:
        raw = json.loads(path.read_text())
        teams = raw.get("teams", {})
        result: dict[str, list[str]] = {}
        for team_name, data in teams.items():
            result[_norm(team_name)] = data.get("squad", [])
        _SQUADS["T20_BLAST"] = result

        # Overseas/key players
        for team_name, stars in raw.get("overseas_stars_by_team", {}).items():
            _KEY_PLAYERS[_norm(team_name)] = stars
    except Exception as e:
        logger.warning(f"T20 Blast squad load failed: {e}")


def _load_ipl():
    # Prefer ipl_2026_squads.json (has roles)
    for fname in ("ipl_2026_squads.json", "ipl_squads.json"):
        path = _DB / fname
        if not path.exists():
            continue
        try:
            raw = json.loads(path.read_text())
            teams = raw.get("teams", raw.get("squads", {}))
            result: dict[str, list[str]] = {}
            for team_name, data in teams.items():
                if isinstance(data, list):
                    # ipl_squads.json format: list of player dicts
                    result[_norm(team_name)] = [p["name"] for p in data if isinstance(p, dict)]
                elif isinstance(data, dict):
                    # ipl_2026_squads.json format: {captain, coach, players}
                    players = data.get("players", [])
                    result[_norm(team_name)] = [p["name"] for p in players if isinstance(p, dict)]
            if result:
                _SQUADS["IPL"] = result
                return
        except Exception as e:
            logger.warning(f"IPL squad load ({fname}) failed: {e}")


def _load_kpl():
    path = _DB / "kpl_squads.json"
    if not path.exists():
        return
    try:
        raw = json.loads(path.read_text())
        result: dict[str, list[str]] = {}
        for team_name, players in raw.items():
            result[_norm(team_name)] = players
        _SQUADS["KPL"] = result
    except Exception as e:
        logger.warning(f"KPL squad load failed: {e}")


def _load_lpl():
    path = _DB / "lpl_squads.json"
    if not path.exists():
        return
    try:
        raw = json.loads(path.read_text())
        result: dict[str, list[str]] = {}
        for team_name, players in raw.items():
            result[_norm(team_name)] = players
        _SQUADS["LPL"] = result
    except Exception as e:
        logger.warning(f"LPL squad load failed: {e}")


def _load_dpl():
    path = _DB / "dpl_squads.json"
    if not path.exists():
        return
    try:
        raw = json.loads(path.read_text())
        result: dict[str, list[str]] = {}
        for team_name, players in raw.items():
            result[_norm(team_name)] = players
        _SQUADS["DPL"] = result
    except Exception as e:
        logger.warning(f"DPL squad load failed: {e}")


def _load_hundred():
    """Men's Hundred 2026 only — sourced from the 2026 post-auction squad
    announcements (web research, 2026-07-20), same provenance as LPL's own
    squad file. No real source found yet for Women's Hundred squads (tried
    several plausible Cricbuzz endpoints directly, all 404) — until one
    exists, Women's Hundred XI/strength lookups fall through to whatever
    real playing XI Cricbuzz publishes match-by-match (that path already
    takes priority over this squad fallback), not to a fabricated roster.
    """
    path = _DB / "hundred_squads.json"
    if not path.exists():
        return
    try:
        raw = json.loads(path.read_text())
        result: dict[str, list[str]] = {}
        for team_name, players in raw.items():
            result[_norm(team_name)] = players
        _SQUADS["THE_HUNDRED"] = result
    except Exception as e:
        logger.warning(f"Hundred squad load failed: {e}")


def _load_tg20():
    path = _DB / "tg20_squads.json"
    if not path.exists():
        return
    try:
        raw = json.loads(path.read_text())
        result: dict[str, list[str]] = {}
        for team_name, team_data in raw.items():
            if team_name.startswith("_"):
                continue
            players = [p["name"] for p in team_data.get("players", []) if p.get("name")]
            result[_norm(team_name)] = players
        _SQUADS["TG20"] = result
    except Exception as e:
        logger.warning(f"TG20 squad load failed: {e}")


def _ensure_loaded():
    if not _SQUADS:
        _load_t20_blast()
        _load_ipl()
        _load_kpl()
        _load_tg20()
        _load_lpl()
        _load_dpl()
        _load_hundred()


def _gender_mismatch(a: str, b: str) -> bool:
    """True if exactly one of the two (already-_norm'd) strings says "women".
    A hard disqualifier, not a fuzziness detail — confirmed real: with no
    Women's Hundred squad data loaded, "sunrisers leeds women" fuzzy-matched
    onto the stored men's "sunrisers leeds" key via plain substring
    containment (stored_key in key), silently handing men's players to a
    women's-match XI-strength lookup. Same risk for any other league that
    ever has a men's squad loaded but no women's one yet (or vice versa)."""
    return ("women" in a) != ("women" in b)


def _fuzzy_find(team: str, league_squads: dict[str, list[str]]) -> Optional[list[str]]:
    """Case-insensitive fuzzy lookup within a single league's squad dict."""
    key = _norm(team)
    if key in league_squads:
        return league_squads[key]
    # Substring match (both directions)
    for stored_key, players in league_squads.items():
        if _gender_mismatch(key, stored_key):
            continue
        if key in stored_key or stored_key in key:
            return players
        # Word overlap — whole-word match only (e.g. "Bears" → "warwickshire bears")
        # Bug fix: old guard `len(w) > 3` excluded all 3-char abbreviations
        # (HAM, SUS, SRH etc.) which never matched the squad DB.
        # Now use >= 2 for overlap matching, but also check if the query is a
        # known abbreviation/prefix of the stored key (e.g. "ham" in "hampshire").
        words = [w for w in key.split() if len(w) >= 2]
        stored_words = stored_key.split()
        # Check if any query word is a prefix of any stored word (covers abbrevs)
        if words and any(
            sw.startswith(w) or w == sw
            for w in words for sw in stored_words
        ):
            return players
    return None


def get_squad(team: str, league: str = "") -> list[str]:
    """
    Return registered 2026 squad for a team.
    Searches the specified league first, then all leagues.
    Returns empty list if not found.
    """
    _ensure_loaded()
    league_up = league.upper()

    # Try specified league first
    if league_up in _SQUADS:
        result = _fuzzy_find(team, _SQUADS[league_up])
        if result:
            return result

    # Fall back to any league
    for lg, squads in _SQUADS.items():
        result = _fuzzy_find(team, squads)
        if result:
            return result

    return []


def get_key_players(team: str) -> list[dict]:
    """Return overseas/star players for a team with name, role, country."""
    _ensure_loaded()
    key = _norm(team)
    if key in _KEY_PLAYERS:
        return _KEY_PLAYERS[key]
    # Fuzzy match
    words = [w for w in key.split() if len(w) > 3]
    for stored_key, players in _KEY_PLAYERS.items():
        if key in stored_key or stored_key in key:
            return players
        if words and any(w in stored_key for w in words):
            return players
    return []


def squad_contains(team: str, player_name: str, league: str = "") -> bool:
    """Return True if the player is in the team's registered squad."""
    from data.player_form import _names_match  # shared fuzzy matcher (surname +
                                                # initial, nickname/formal drift —
                                                # e.g. "James Neesham" vs the
                                                # roster's "Jimmy Neesham") instead
                                                # of reimplementing a weaker
                                                # exact/substring-only check here.
    squad = get_squad(team, league)
    return any(_names_match(player_name, p) for p in squad)


def all_leagues() -> list[str]:
    _ensure_loaded()
    return list(_SQUADS.keys())