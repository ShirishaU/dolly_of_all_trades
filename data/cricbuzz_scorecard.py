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

# Player stats loaded once — merged across all leagues
_STATS_PATH  = Path(__file__).parent.parent / "database" / "player_stats_2026.json"
_PLAYER_STATS: dict = {}
_SQUADS: dict = {}   # normalised_team_name → [player_name, ...]

# League-average SR and economy for XI quality comparison
# Used in get_team_xi_strength to benchmark vs correct league baseline.
_LEAGUE_BASELINES: dict[str, dict] = {
    "IPL":        {"sr": 155.0, "econ": 9.0},
    "T20_BLAST":  {"sr": 140.0, "econ": 8.5},
    "T20_MUMBAI": {"sr": 140.0, "econ": 8.5},
    "PSL":        {"sr": 140.0, "econ": 8.5},
    "SA20":       {"sr": 150.0, "econ": 9.0},
    "BBL":        {"sr": 145.0, "econ": 8.8},
    "CPL":        {"sr": 140.0, "econ": 8.5},
    "MLC":        {"sr": 148.0, "econ": 8.8},
    "ILT20":      {"sr": 145.0, "econ": 8.8},
}
_DEFAULT_BASELINE = {"sr": 145.0, "econ": 8.8}

# Per-league stats files (built from player_match_log by build_player_stats.py)
_LEAGUE_STATS_FILES: dict[str, Path] = {
    "T20_MUMBAI": Path(__file__).parent.parent / "database" / "player_stats_t20mumbai.json",
    "T20_BLAST":  Path(__file__).parent.parent / "database" / "player_stats_t20b.json",
    "PSL":        Path(__file__).parent.parent / "database" / "player_stats_psl.json",
    "SA20":       Path(__file__).parent.parent / "database" / "player_stats_sa20.json",
    "BBL":        Path(__file__).parent.parent / "database" / "player_stats_bbl.json",
    "CPL":        Path(__file__).parent.parent / "database" / "player_stats_cpl.json",
    "MLC":        Path(__file__).parent.parent / "database" / "player_stats_mlc.json",
    "ILT20":      Path(__file__).parent.parent / "database" / "player_stats_ilt20.json",
    # Added last on purpose: _load_player_stats merges dict values in order, so
    # LPL's own numbers win the update() on any name collision with an earlier
    # league (e.g. Ben McDermott / Rassie van der Dussen / Mohammad Nawaz also
    # appear in BBL/MLC/PSL files above). Without this entry, _fuzzy_match had
    # no LPL data at all and could silently score an LPL player off a different
    # league's SR/economy instead.
    "LPL":        Path(__file__).parent.parent / "database" / "player_stats_lpl.json",
}

def _load_player_stats():
    global _PLAYER_STATS
    # Rebuild stats files from match log first
    try:
        from data.build_player_stats import auto_build
        auto_build()
    except Exception:
        pass
    # Load IPL base stats
    try:
        _PLAYER_STATS = json.loads(_STATS_PATH.read_text())
    except Exception:
        _PLAYER_STATS = {}
    # Merge all other league stats so _fuzzy_match covers every league
    for path in _LEAGUE_STATS_FILES.values():
        if path.exists():
            try:
                _PLAYER_STATS.update(json.loads(path.read_text()))
            except Exception:
                pass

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

    # Merge spelling variants before reporting — batsmenData uses initials
    # form ("J Denly") while bowlersData/other innings use full names
    # ("Joe Denly"), so a raw set-union double-counts players and can claim
    # 11+ players while really holding 8-9 people.
    from data.player_name_dedup import dedupe_players
    team_list = [{"name": v["name"], "players": dedupe_players(sorted(v["players"]))}
                 for v in teams.values()]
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

    Tiers 1-2 defer to tier 3+ instead of returning immediately when the match
    they found has no real data (bat_innings == bowl_innings == 0) — confirmed
    real: "Jimmy Neesham" (nickname, empty placeholder) vs "James Neesham"
    (formal name real match logs use, real stats) and "MJ Ackerman" vs
    "Marques Ackerman" both split the same person across two keys. The old
    code returned the empty exact/substring match and never reached tier 3's
    surname+initial logic, which finds the real one.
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

    def _has_data(val: dict) -> bool:
        return bool(val.get("bat_innings") or val.get("bowl_innings"))

    fallback: Optional[dict] = None

    # 1. Exact key match
    exact = _PLAYER_STATS.get(name_lo)
    if exact is not None:
        if _has_data(exact):
            return exact
        fallback = exact

    # 2. Full name substring match
    for key, val in _PLAYER_STATS.items():
        key_lo = key.lower()
        if name_lo in key_lo or key_lo in name_lo:
            if _has_data(val):
                return val
            if fallback is None:
                fallback = val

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

    if initial_surname_matches:
        # Prefer real-data candidates over empty placeholders before applying
        # the disambiguation rules below. Without this, a query string that
        # happens to exactly equal an empty candidate's own key trivially
        # wins Priority 1 (full first-name match) against ITSELF, even when
        # a different real-data candidate matches just as well — confirmed
        # real: querying "MJ Ackerman" still self-matched the empty LPL
        # placeholder here even after tiers 1-2 were fixed to defer, because
        # "MJ Ackerman" is *also* a trivial tier-3 candidate for its own query.
        with_data  = [(k, v) for k, v in initial_surname_matches if _has_data(v)]
        candidates = with_data or initial_surname_matches

        if len(candidates) == 1:
            tier3 = candidates[0][1]
        else:
            # Priority 1: full first name match (e.g. "rohit" == "rohit" in "Rohit Sharma")
            tier3 = next((val for key, val in candidates
                          if key.lower().startswith(firstname + " ")), None)
            if tier3 is None:
                # Priority 2: initials-format key preferred when query first name doesn't
                # match any key's full first name — initials keys have short first blocks
                # (1-3 chars) while full-name keys have long first blocks (4+ chars)
                initials_keys = [(k, v) for k, v in candidates if len(k.split()[0]) <= 3]
                fullname_keys = [(k, v) for k, v in candidates if len(k.split()[0]) > 3]
                fullname_first_match = [k for k, v in fullname_keys
                                         if k.lower().split()[0] == firstname]
                if not fullname_first_match and initials_keys:
                    tier3 = initials_keys[0][1]
                else:
                    tier3 = fullname_keys[0][1] if fullname_first_match else candidates[0][1]
        if _has_data(tier3):
            return tier3
        if fallback is None:
            fallback = tier3

    # 4. First-name match: handles "CV Varun" where key's LAST word is the first name
    # e.g. query "Varun Chakaravarthy" → firstname="varun" → matches key "CV Varun"
    firstname_as_last = [(k, v) for k, v in _PLAYER_STATS.items()
                         if k.lower().split()[-1] == firstname]
    if len(firstname_as_last) == 1:
        tier4 = firstname_as_last[0][1]
        if _has_data(tier4):
            return tier4
        if fallback is None:
            fallback = tier4

    # 5. Unique surname match
    surname_matches = [(k, v) for k, v in _PLAYER_STATS.items()
                       if k.lower().endswith(surname)]
    if len(surname_matches) == 1:
        tier5 = surname_matches[0][1]
        if _has_data(tier5):
            return tier5
        if fallback is None:
            fallback = tier5

    return fallback


def get_team_xi_strength(match_id: str, team_name: str,
                         players: list | None = None,
                         league: str = "IPL") -> dict:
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

    # Pre-match fallback: use registered squad when scorecard not yet available.
    # Calls squad_loader.get_squad() directly instead of matching inline
    # against this file's own flattened, all-leagues-merged _SQUADS — that
    # flattening is exactly the problem: "Sunrisers Leeds" (Hundred) and
    # "Sunrisers Hyderabad" (IPL) both sit in one merged namespace with no
    # per-entry league tag, so the old inline loop could silently match the
    # wrong league's team on a shared word regardless of the `league` this
    # function already receives as a parameter. squad_loader.get_squad()
    # already does the right thing — try the caller's own league first,
    # only fall back to a cross-league search if that comes up empty — so
    # reuse it rather than reimplementing a second, less-correct version.
    # Confirmed real: this exact path returned IPL's Sunrisers Hyderabad
    # squad (25 players) for a Hundred "Sunrisers Leeds" query, 2026-07-21.
    if not players:
        from data.squad_loader import get_squad as _get_registered_squad
        found = _get_registered_squad(team_name, league)
        if found:
            players = found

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
        # Require ≥60 balls faced (≥3 innings worth) to avoid 1-game noise
        if sr and stats.get("balls", 0) >= 60:
            bat_srs.append(sr)
        econ = stats.get("economy")
        # Require ≥36 balls bowled (≥2 full spells) to avoid 1-game noise
        if econ and stats.get("bowl_balls", 0) >= 36:
            bowl_econs.append(econ)

    if found < 3:
        return {"xi_adj": 0.0, "players_found": found, "notes": ["Insufficient player data"]}

    # Use league-specific baseline SR and economy
    _baseline      = _LEAGUE_BASELINES.get(league, _DEFAULT_BASELINE)
    LEAGUE_AVG_SR   = _baseline["sr"]
    LEAGUE_AVG_ECON = _baseline["econ"]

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
