"""
Scorecard logger — writes per-match player performance to player_match_log.json.

Two entry points:
  1. backfill_from_cricsheet(league, zip_path, from_date=None)
       → parses delivery-by-delivery JSON from cricsheet ZIP,
         extracts batting + bowling lines, appends to log.

  2. log_match_from_cricbuzz(match_id, league)
       → fetches completed scorecard from Cricbuzz API,
         extracts batting/bowling lines, appends to log.

  3. log_match_dict(match_dict, league)
       → directly log a pre-fetched Cricbuzz scorecard dict.

Deduplication: each match is keyed as "{LEAGUE}_{match_id}" — re-logging is a no-op.

Called automatically by the dashboard after a match is marked complete, or
manually via:
    python -m data.scorecard_logger backfill IPL
"""

from __future__ import annotations

import json
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Optional

_LOG_PATH = Path(__file__).parent.parent / "database" / "player_match_log.json"
_CS_DIR   = Path(__file__).parent.parent / "database" / "cricsheet_cache"

# ── cricsheet zip filenames per league ──────────────────────────────────────
_CS_ZIPS: dict[str, str] = {
    "IPL":         "ipl_json.zip",
    "PSL":         "psl_json.zip",
    "SA20":        "sat_male_json.zip",
    "ILT20":       "ilt_json.zip",
    "BBL":         "bbl_json.zip",
    "CPL":         "cpl_json.zip",
    "MLC":         "mlc_json.zip",
    "THE_HUNDRED": "hnd_male_json.zip",
    "T20_BLAST":   "ntb_male_json.zip",
    "WTB":         "wtb_json.zip",
}

# ── internal league names used by cricsheet ─────────────────────────────────
_CS_LEAGUE_NAMES: dict[str, list[str]] = {
    "IPL":         ["Indian Premier League"],
    "PSL":         ["Pakistan Super League"],
    "SA20":        ["SA20"],
    "ILT20":       ["DP World ILT20", "ILT20"],
    "BBL":         ["Big Bash League"],
    "CPL":         ["Caribbean Premier League"],
    "MLC":         ["Major League Cricket"],
    "THE_HUNDRED": ["The Hundred"],
    "T20_BLAST":   ["NatWest T20 Blast", "Vitality Blast", "T20 Blast"],
    "WTB":         ["Vitality Blast Women", "Women's T20 Blast"],
}


def _load_log() -> dict:
    try:
        return json.loads(_LOG_PATH.read_text())
    except Exception:
        return {"version": 1, "last_updated": "", "matches": {}}


def _save_log(log: dict) -> None:
    log["last_updated"] = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    _LOG_PATH.write_text(json.dumps(log, indent=2, ensure_ascii=False))
    # Invalidate the in-memory cache in player_form.py
    try:
        from data.player_form import invalidate_cache
        invalidate_cache()
    except Exception:
        pass


# ── cricsheet parser ─────────────────────────────────────────────────────────
def _parse_cricsheet_match(raw: dict, league: str) -> Optional[dict]:
    """Parse one cricsheet JSON match dict → player_match_log entry, or None."""
    info    = raw.get("info", {})
    teams   = info.get("teams", [])
    dates   = info.get("dates", [])
    if not teams or not dates:
        return None

    match_date = dates[0]
    event      = info.get("event", {})
    match_num  = event.get("match_number", "")
    cs_id      = info.get("cricsheet_id", str(match_num))
    if not cs_id:
        # Derive from date + teams
        cs_id = f"{match_date}_{teams[0][:3]}_{teams[1][:3]}"
    match_key  = f"{league}_{cs_id}"

    batting_records: list[dict] = []
    bowling_records: list[dict] = []

    innings_list = raw.get("innings", [])
    for inning in innings_list:
        bat_team  = inning.get("team", "")
        bowl_team = next((t for t in teams if t != bat_team), "")
        overs     = inning.get("overs", [])

        # ── aggregate batting per player ─────────────────────────────────
        batters: dict[str, dict] = {}
        bowlers: dict[str, dict] = {}

        for over_obj in overs:
            over_num = over_obj.get("over", 0)
            for delivery in over_obj.get("deliveries", []):
                batter  = delivery.get("batter", "")
                bowler  = delivery.get("bowler", "")
                runs    = delivery.get("runs", {})
                extras  = delivery.get("extras", {})
                wickets = delivery.get("wickets", [])

                # ── batting stats ────────────────────────────────────────
                if batter:
                    if batter not in batters:
                        batters[batter] = {"runs": 0, "balls": 0, "fours": 0,
                                           "sixes": 0, "out": False}
                    b_stat = batters[batter]
                    bat_runs = runs.get("batter", 0)
                    b_stat["runs"]  += bat_runs
                    # Wides are not balls faced
                    if "wides" not in extras:
                        b_stat["balls"] += 1
                    if bat_runs == 4:
                        b_stat["fours"] += 1
                    if bat_runs == 6:
                        b_stat["sixes"] += 1
                    for w in wickets:
                        if w.get("player_out") == batter:
                            b_stat["out"] = True

                # ── bowling stats ────────────────────────────────────────
                if bowler:
                    if bowler not in bowlers:
                        bowlers[bowler] = {"balls": 0, "runs": 0, "wickets": 0}
                    bwl = bowlers[bowler]
                    # Wides + no-balls count against bowler
                    if "wides" not in extras and "noballs" not in extras:
                        bwl["balls"] += 1
                    else:
                        bwl["balls"] += 1  # include for economy calculation
                    bwl["runs"] += runs.get("total", 0)
                    for w in wickets:
                        kind = w.get("kind", "")
                        # Don't credit bowler for run-outs
                        if kind not in ("run out", "obstructing the field",
                                        "timed out", "retired hurt"):
                            bwl["wickets"] += 1

        # ── convert dicts to records ──────────────────────────────────────
        for name, stat in batters.items():
            balls = stat["balls"]
            sr = round(stat["runs"] / balls * 100, 1) if balls > 0 else 0.0
            batting_records.append({
                "player":  name,
                "team":    bat_team,
                "runs":    stat["runs"],
                "balls":   balls,
                "fours":   stat["fours"],
                "sixes":   stat["sixes"],
                "sr":      sr,
                "out":     stat["out"],
            })

        for name, stat in bowlers.items():
            balls = stat["balls"]
            overs = round(balls // 6 + (balls % 6) / 10, 1)
            economy = round(stat["runs"] / (balls / 6), 2) if balls >= 6 else None
            bowling_records.append({
                "player":        name,
                "team":          bowl_team,
                "overs":         overs,
                "runs_conceded": stat["runs"],
                "wickets":       stat["wickets"],
                "economy":       economy,
            })

    return {
        "match_id":  str(cs_id),
        "date":      match_date,
        "league":    league,
        "teams":     teams,
        "batting":   batting_records,
        "bowling":   bowling_records,
    }


# ── public: backfill from cricsheet ──────────────────────────────────────────
def backfill_from_cricsheet(
    league: str,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    verbose: bool = True,
) -> int:
    """
    Parse all matches for *league* from its cricsheet ZIP and append to the log.

    from_date / to_date: "YYYY-MM-DD" strings — only process matches in range.
    Returns number of newly-added matches.
    """
    zip_name = _CS_ZIPS.get(league)
    if not zip_name:
        raise ValueError(f"Unknown league: {league}. Valid: {list(_CS_ZIPS)}")

    zip_path = _CS_DIR / zip_name
    if not zip_path.exists():
        raise FileNotFoundError(f"Cricsheet ZIP not found: {zip_path}")

    log = _load_log()
    existing = set(log["matches"].keys())

    added = 0
    skipped = 0

    with zipfile.ZipFile(zip_path) as zf:
        json_names = sorted(n for n in zf.namelist() if n.endswith(".json"))
        for fname in json_names:
            try:
                with zf.open(fname) as f:
                    raw = json.load(f)
            except Exception:
                continue

            # Date filter
            info  = raw.get("info", {})
            dates = info.get("dates", [])
            if not dates:
                continue
            match_date = dates[0]
            if from_date and match_date < from_date:
                continue
            if to_date and match_date > to_date:
                continue

            entry = _parse_cricsheet_match(raw, league)
            if entry is None:
                continue

            key = f"{league}_{entry['match_id']}"
            if key in existing:
                skipped += 1
                continue

            log["matches"][key] = entry
            existing.add(key)
            added += 1

    if added > 0:
        _save_log(log)
        if verbose:
            print(f"[scorecard_logger] {league}: +{added} matches added "
                  f"({skipped} already present). "
                  f"Total log: {len(log['matches'])} matches.")
    else:
        if verbose:
            print(f"[scorecard_logger] {league}: nothing new ({skipped} already present).")
    return added


# ── public: log from Cricbuzz scorecard ──────────────────────────────────────
def _parse_cricbuzz_scorecard(data: dict, match_id: str, league: str) -> Optional[dict]:
    """
    Parse a Cricbuzz scorecard API response into a log entry.
    Expects data["scoreCard"] list of innings objects.
    """
    sc = data.get("scoreCard", [])
    if not sc:
        return None

    header = data.get("matchHeader", {})
    date_str = header.get("matchDescription", "")[:10]  # "2026-05-28T..."
    if not date_str or not date_str[:4].isdigit():
        date_str = datetime.utcnow().strftime("%Y-%m-%d")

    teams: list[str] = []
    batting_records:  list[dict] = []
    bowling_records:  list[dict] = []

    for innings in sc:
        bat_team  = innings.get("batTeamDetails", {}).get("batTeamName", "")
        bowl_team = innings.get("bowlTeamDetails", {}).get("bowlTeamName", "")
        if bat_team and bat_team not in teams:
            teams.append(bat_team)
        if bowl_team and bowl_team not in teams:
            teams.append(bowl_team)

        # ── batting ──────────────────────────────────────────────────────
        for _pid, bat in innings.get("batTeamDetails", {}).get("batsmenData", {}).items():
            name    = bat.get("batName", "")
            runs    = bat.get("runs", 0) or 0
            balls   = bat.get("balls", 0) or 0
            fours   = bat.get("fours", 0) or 0
            sixes   = bat.get("sixes", 0) or 0
            out_desc = bat.get("outDesc", "")
            out     = bool(out_desc and out_desc.lower() not in ("not out", "dnb", ""))
            sr_raw  = bat.get("strikeRate", 0) or 0
            sr      = round(float(sr_raw), 1) if sr_raw else (
                      round(runs / balls * 100, 1) if balls > 0 else 0.0)
            if name:
                batting_records.append({
                    "player": name,
                    "team":   bat_team,
                    "runs":   runs,
                    "balls":  balls,
                    "fours":  fours,
                    "sixes":  sixes,
                    "sr":     sr,
                    "out":    out,
                })

        # ── bowling ──────────────────────────────────────────────────────
        for _bid, bwl in innings.get("bowlTeamDetails", {}).get("bowlersData", {}).items():
            name = bwl.get("bowlName", "")
            overs_str = str(bwl.get("overs", "0") or "0")
            try:
                overs = float(overs_str)
            except ValueError:
                overs = 0.0
            runs_c  = bwl.get("runs", 0) or 0
            wickets = bwl.get("wickets", 0) or 0
            econ_raw = bwl.get("economy", None)
            economy = round(float(econ_raw), 2) if econ_raw else (
                      round(runs_c / overs, 2) if overs > 0 else None)
            if name:
                bowling_records.append({
                    "player":        name,
                    "team":          bowl_team,
                    "overs":         overs,
                    "runs_conceded": runs_c,
                    "wickets":       wickets,
                    "economy":       economy,
                })

    return {
        "match_id":  str(match_id),
        "date":      date_str,
        "league":    league,
        "teams":     teams,
        "batting":   batting_records,
        "bowling":   bowling_records,
    }


def _fetch_all_commentary(match_id: str, innings_id: int, max_pages: int = 300) -> list:
    """Paginate through all Cricbuzz commentary for one innings, newest→oldest.

    URL pattern: /api/mcenter/commentary-pagination/{match_id}/{innings_id}/{timestamp}
    Each page returns ~20 items.  The next page starts from the oldest timestamp
    in the current page, walking backwards through the innings.

    NOTE: Cricbuzz ignores the innings_id URL parameter and returns items from ALL
    innings. We filter by the inningsId field on each item to isolate one innings.
    """
    import urllib.request as _ur
    import ssl as _ssl
    import time as _time

    # macOS Python doesn't use the system cert store — use certifi if available
    try:
        import certifi as _cf
        _ctx = _ssl.create_default_context(cafile=_cf.where())
    except ImportError:
        _ctx = _ssl.create_default_context()

    all_items: list = []
    ts = 9_999_999_999_999  # far-future ms timestamp → gets most recent page first
    seen_all_innings = False  # stop once we've walked past all items for our innings

    for _ in range(max_pages):
        url = (
            f"https://www.cricbuzz.com/api/mcenter/commentary-pagination"
            f"/{match_id}/{innings_id}/{ts}"
        )
        try:
            req = _ur.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                              "AppleWebKit/537.36 (KHTML, like Gecko) "
                              "Chrome/124.0 Safari/537.36",
                "Accept": "application/json",
                "Referer": f"https://www.cricbuzz.com/live-cricket-scorecard/{match_id}/",
            })
            with _ur.urlopen(req, timeout=15, context=_ctx) as resp:
                items = json.loads(resp.read())
        except Exception:
            break

        if not items:
            break

        # Filter to the requested innings — the API ignores the innings_id path param
        filtered = [it for it in items if it.get("inningsId") == innings_id]
        all_items.extend(filtered)
        ts = items[-1]["timestamp"]  # use unfiltered last ts to walk backwards

        # If this page had no items for our innings, we've gone past it — stop
        if not filtered:
            break

        _time.sleep(0.25)  # polite rate-limit

    return all_items


def _parse_commentary_stats(items: list) -> tuple[dict, dict, dict]:
    """Extract batting and bowling stats from a list of commentary items.

    Uses overSeparator objects (emitted at end of each over) for cumulative
    stats, and per-ball event arrays for boundary/wicket flags.

    Returns:
        bat_stats:  {player_name: {runs, balls, fours, sixes, out}}
        bowl_stats: {player_name: {overs, runs, wickets}}
        team_map:   {player_name: team_short_name}
    """
    import re

    bat_stats:  dict = {}
    bowl_stats: dict = {}
    team_map:   dict = {}

    def _bat_score(s: str) -> tuple[int, int]:
        m = re.match(r'(\d+)\((\d+)\)', s or '')
        return (int(m.group(1)), int(m.group(2))) if m else (0, 0)

    def _bowl_score(s: str) -> tuple[float, int, int]:
        p = (s or '').split('-')
        if len(p) == 4:
            try:
                return float(p[0]), int(p[2]), int(p[3])
            except ValueError:
                pass
        return 0.0, 0, 0

    for item in items:
        team   = item.get("teamName", "")
        events = item.get("event", [])
        bat_d  = item.get("batsmanDetails") or {}
        bowl_d = item.get("bowlerDetails")  or {}
        batter = bat_d.get("playerName", "")
        bowler = bowl_d.get("playerName", "")

        if batter and team:
            team_map[batter] = team

        if batter:
            entry = bat_stats.setdefault(batter, {"runs": 0, "balls": 0, "fours": 0, "sixes": 0, "out": False})
            if "four" in events:
                entry["fours"] += 1
            if "six" in events:
                entry["sixes"] += 1
            if "wicket" in events:
                entry["out"] = True

        sep = item.get("overSeparator")
        if not sep:
            continue

        bat_team_obj  = sep.get("batTeamObj") or {}
        bat_team_name = bat_team_obj.get("teamName", team)

        for field in ("batStrikerObj", "batNonStrikerObj"):
            obj = sep.get(field) or {}
            name  = obj.get("playerName", "")
            score = obj.get("playerScore", "")
            if not name:
                continue
            runs, balls = _bat_score(score)
            entry = bat_stats.setdefault(name, {"runs": 0, "balls": 0, "fours": 0, "sixes": 0, "out": False})
            # Scores are cumulative — take maximum seen
            if runs > entry["runs"] or (runs == entry["runs"] and balls > entry["balls"]):
                entry["runs"]  = runs
                entry["balls"] = balls
            team_map[name] = bat_team_name

        bowl_obj  = sep.get("bowlerObj") or {}
        bowl_name = bowl_obj.get("playerName", "")
        if bowl_name:
            overs, runs, wkts = _bowl_score(bowl_obj.get("playerScore", ""))
            entry = bowl_stats.setdefault(bowl_name, {"overs": 0.0, "runs": 0, "wickets": 0})
            if overs > entry["overs"] or runs > entry["runs"]:
                entry["overs"]   = overs
                entry["runs"]    = runs
                entry["wickets"] = wkts

    return bat_stats, bowl_stats, team_map


def get_xi_from_commentary(match_id: str) -> dict | None:
    """Extract playing XI for both teams from commentary pagination.

    Logic:
      innings 1 → batting team = team A;  bowling team = team B
      innings 2 → batting team = team B;  bowling team = team A

    Every player who batted OR bowled appears in batsmanDetails or bowlerDetails.
    teamName on each ball = the BATTING team, so bowlers need to be assigned
    to the opposite team.

    Returns:
        {"team_a": name, "xi_a": [...], "team_b": name, "xi_b": [...]}
        or None if no commentary available.
    """
    # Fetch both innings
    items1 = _fetch_all_commentary(str(match_id), 1)
    items2 = _fetch_all_commentary(str(match_id), 2)

    if not items1 and not items2:
        return None

    def _add_player_name(players: set, name: str) -> None:
        """Add a player name, merging variants of a name already seen.
        Cricbuzz commentary inconsistently refers to the same player as e.g.
        'Redmayne' in one entry and 'Georgia Redmayne' in another, or
        'Niamh Holland' vs 'Niamh Fiona Holland' (middle name dropped), or
        'Davidson Richards' vs 'Alice Davidson-Richards' (hyphen + first
        name dropped) — without this, every variant ends up in the XI as a
        separate player. Hyphens are normalised to spaces before comparing
        so a hyphenated surname still matches its de-hyphenated form.
        """
        if not name:
            return
        norm   = name.replace("-", " ")
        tokens = norm.split()
        for existing in players:
            if existing == name:
                return
            e_norm   = existing.replace("-", " ")
            e_tokens = e_norm.split()
            same_player = (
                e_norm.endswith(" " + norm) or norm.endswith(" " + e_norm)
                # Same first+last token with a *different* token count only —
                # i.e. a middle name/word was dropped (Niamh Holland vs Niamh
                # Fiona Holland). Requiring unequal counts stops this from also
                # matching two different real people who share a first AND last
                # name but differ in the middle (e.g. different middle initials),
                # since same-length names hitting this clause would mean two
                # distinct middle tokens that were never actually compared.
                or (len(tokens) != len(e_tokens)
                    and tokens[0] == e_tokens[0] and tokens[-1] == e_tokens[-1])
            )
            if same_player:
                if len(name) > len(existing):
                    players.discard(existing)
                    players.add(name)
                return
        players.add(name)

    def _extract_teams_and_players(items: list) -> tuple[str, set, set]:
        """Return (batting_team, batting_players, bowling_players)."""
        bat_team_name = ""
        bat_players:  set = set()
        bowl_players: set = set()

        for item in items:
            t = item.get("teamName", "")
            if t and not bat_team_name:
                bat_team_name = t

            bat_d  = item.get("batsmanDetails") or {}
            bowl_d = item.get("bowlerDetails")  or {}
            batter = bat_d.get("playerName", "")
            bowler = bowl_d.get("playerName", "")
            if batter:
                _add_player_name(bat_players, batter)
            if bowler:
                _add_player_name(bowl_players, bowler)

            sep = item.get("overSeparator") or {}
            bat_team_obj = sep.get("batTeamObj") or {}
            bat_t = bat_team_obj.get("teamName", "")
            if bat_t:
                bat_team_name = bat_t
            for field in ("batStrikerObj", "batNonStrikerObj"):
                obj = sep.get(field) or {}
                if obj.get("playerName"):
                    _add_player_name(bat_players, obj["playerName"])
            bowl_obj = sep.get("bowlerObj") or {}
            if bowl_obj.get("playerName"):
                _add_player_name(bowl_players, bowl_obj["playerName"])

        return bat_team_name, bat_players, bowl_players

    # innings 1: team_a bats, team_b bowls
    team_a_name, team_a_batters, team_b_bowlers = _extract_teams_and_players(items1)
    # innings 2: team_b bats, team_a bowls
    team_b_name, team_b_batters, team_a_bowlers = _extract_teams_and_players(items2)

    if not team_a_name and not team_b_name:
        return None

    # Full XI = everyone who batted OR bowled for each side
    xi_a = sorted(team_a_batters | team_a_bowlers)
    xi_b = sorted(team_b_batters | team_b_bowlers)

    # Need at least 6 players per side to be useful
    if len(xi_a) < 6 or len(xi_b) < 6:
        return None

    return {
        "team_a": team_a_name,
        "xi_a":   xi_a,
        "team_b": team_b_name,
        "xi_b":   xi_b,
        "source": "commentary_pagination",
    }


def log_match_from_commentary(match_id: str, league: str,
                               num_innings: int = 2, verbose: bool = True) -> bool:
    """Fetch full commentary via pagination and log player stats.

    Paginates through all commentary pages for each innings, extracting
    batting/bowling stats from overSeparator objects and per-ball events.
    More reliable than the scorecard API because commentary pages stay
    available longer after a match ends.
    """
    key = f"{league}_{match_id}"
    log = _load_log()
    if key in log["matches"]:
        return False

    all_bat:  dict = {}
    all_bowl: dict = {}
    all_teams: dict = {}

    for innings_id in range(1, num_innings + 1):
        items = _fetch_all_commentary(str(match_id), innings_id)
        if not items:
            continue
        bat, bowl, teams = _parse_commentary_stats(items)
        for name, s in bat.items():
            # Keep the innings where the player had the most balls (their primary innings)
            if name not in all_bat or s["balls"] > all_bat[name]["balls"]:
                all_bat[name] = s
        for name, s in bowl.items():
            if name not in all_bowl or s["overs"] > all_bowl[name]["overs"]:
                all_bowl[name] = s
        all_teams.update(teams)

    if not all_bat and not all_bowl:
        if verbose:
            print(f"[scorecard_logger] No commentary data for match {match_id}")
        return False

    batting_lines = []
    for name, s in all_bat.items():
        if s["balls"] == 0 and not s["out"]:
            continue  # never actually faced a ball (e.g. DRS entry in batsmanDetails)
        sr = round(s["runs"] / s["balls"] * 100, 2) if s["balls"] > 0 else 0.0
        batting_lines.append({
            "player": name,
            "team":   all_teams.get(name, ""),
            "runs":   s["runs"],
            "balls":  s["balls"],
            "fours":  s["fours"],
            "sixes":  s["sixes"],
            "sr":     sr,
            "out":    s["out"],
        })

    bowling_lines = []
    for name, s in all_bowl.items():
        eco = round(s["runs"] / s["overs"], 2) if s["overs"] > 0 else 0.0
        bowling_lines.append({
            "player":        name,
            "team":          all_teams.get(name, ""),
            "overs":         s["overs"],
            "runs_conceded": s["runs"],
            "wickets":       s["wickets"],
            "economy":       eco,
        })

    entry = {
        "match_id": str(match_id),
        "date":     str(datetime.today().date()),
        "league":   league,
        "batting":  batting_lines,
        "bowling":  bowling_lines,
        "source":   "commentary_pagination",
    }

    log["matches"][key] = entry
    _save_log(log)
    if verbose:
        print(f"[scorecard_logger] Commentary-logged {key}: "
              f"{len(batting_lines)} batting, {len(bowling_lines)} bowling lines.")
    return True


def log_match_from_cricbuzz(match_id: str, league: str, verbose: bool = True) -> bool:
    """Log a completed match — tries commentary pagination first, then scorecard API.

    Commentary pagination stays available longer after a match ends than the
    scorecard API, so it's tried first. The scorecard API is the fallback.
    Returns True if newly added, False if already present or failed.
    """
    # Try commentary pagination first
    ok = log_match_from_commentary(match_id, league, verbose=verbose)
    if ok:
        return True

    key = f"{league}_{match_id}"
    log = _load_log()
    if key in log["matches"]:
        return False  # already logged (possibly by commentary path above)

    try:
        from data.cricbuzz_scorecard import get_scorecard
        data = get_scorecard(str(match_id))
    except Exception as e:
        if verbose:
            print(f"[scorecard_logger] Failed to fetch scorecard {match_id}: {e}")
        return False

    entry = _parse_cricbuzz_scorecard(data, match_id, league)
    if not entry or not entry["batting"]:
        if verbose:
            print(f"[scorecard_logger] No scorecard data for {match_id}")
        return False

    log["matches"][key] = entry
    _save_log(log)
    if verbose:
        print(f"[scorecard_logger] Logged {key}: "
              f"{len(entry['batting'])} batting, {len(entry['bowling'])} bowling lines.")
    return True


def log_match_dict(match_data: dict, match_id: str, league: str) -> bool:
    """Log a Cricbuzz scorecard dict that you've already fetched."""
    key = f"{league}_{match_id}"
    log = _load_log()
    if key in log["matches"]:
        return False

    entry = _parse_cricbuzz_scorecard(match_data, match_id, league)
    if not entry or not entry["batting"]:
        return False

    log["matches"][key] = entry
    _save_log(log)
    return True


# ── League inference from match title ────────────────────────────────────────
_IPL_TEAMS = {
    "Mumbai Indians", "Chennai Super Kings", "Royal Challengers",
    "Kolkata Knight Riders", "Delhi Capitals", "Punjab Kings",
    "Rajasthan Royals", "Sunrisers Hyderabad", "Lucknow Super Giants",
    "Gujarat Titans",
}
_PSL_TEAMS = {
    "Lahore Qalandars", "Karachi Kings", "Peshawar Zalmi",
    "Quetta Gladiators", "Multan Sultans", "Islamabad United",
    "Hyderabad Kingsmen", "Rawalpindi", "Rawalpindiz",
}
_T20B_TEAMS = {
    "Derbyshire", "Leicestershire", "Yorkshire", "Lancashire", "Surrey",
    "Sussex", "Hampshire", "Warwickshire", "Somerset", "Kent", "Essex",
    "Durham", "Nottinghamshire", "Middlesex", "Gloucestershire",
    "Worcestershire", "Northamptonshire", "Glamorgan",
}
_SA20_TEAMS = {
    "Sunrisers Eastern Cape", "MI Cape Town", "Joburg Super Kings",
    "Pretoria Capitals", "Durban Super Giants", "Paarl Royals",
}
_BBL_TEAMS = {
    "Sydney Sixers", "Sydney Thunder", "Melbourne Stars",
    "Melbourne Renegades", "Brisbane Heat", "Adelaide Strikers",
    "Perth Scorchers", "Hobart Hurricanes",
}
_ILT20_TEAMS = {
    "Dubai Capitals", "Abu Dhabi Knight Riders", "Desert Vipers",
    "Gulf Giants", "MI Emirates", "Sharjah Warriorz",
}
_HUNDRED_TEAMS = {
    "Oval Invincibles", "London Spirit", "Manchester Originals",
    "Northern Superchargers", "Birmingham Phoenix", "Welsh Fire",
    "Trent Rockets", "Southern Brave",
}
_CPL_TEAMS = {
    "Trinbago Knight Riders", "Guyana Amazon Warriors", "Jamaica Tallawahs",
    "Barbados Royals", "Saint Lucia Kings", "Antigua and Barbuda Falcons",
}
_MLC_TEAMS = {
    "MI New York", "San Francisco Unicorns", "Seattle Orcas",
    "Texas Super Kings", "Washington Freedom", "LA Knight Riders",
}


def _infer_league_from_title(title: str) -> Optional[str]:
    """Infer league from a match title string. Returns league key or None."""
    t = title or ""
    # Keyword shortcuts first (fast path)
    if "PSL" in t:                                              return "PSL"
    if "IPL" in t:                                              return "IPL"
    if "T20 Blast" in t or "Vitality Blast" in t:              return "T20_BLAST"
    if "SA20" in t:                                             return "SA20"
    if "BBL" in t or "Big Bash" in t:                          return "BBL"
    if "ILT20" in t or "DP World ILT20" in t:                  return "ILT20"
    if "The Hundred" in t or "Hundred" in t:                   return "THE_HUNDRED"
    if "MLC" in t or "Major League Cricket" in t:              return "MLC"
    if "CPL" in t or "Caribbean Premier" in t:                 return "CPL"
    # Team-name matching as fallback
    for team in _PSL_TEAMS:
        if team in t: return "PSL"
    for team in _IPL_TEAMS:
        if team in t: return "IPL"
    for team in _T20B_TEAMS:
        if team in t: return "T20_BLAST"
    for team in _SA20_TEAMS:
        if team in t: return "SA20"
    for team in _BBL_TEAMS:
        if team in t: return "BBL"
    for team in _ILT20_TEAMS:
        if team in t: return "ILT20"
    for team in _HUNDRED_TEAMS:
        if team in t: return "THE_HUNDRED"
    for team in _MLC_TEAMS:
        if team in t: return "MLC"
    for team in _CPL_TEAMS:
        if team in t: return "CPL"
    return None


def backfill_from_outcomes(
    outcomes_path: Optional[Path] = None,
    outcomes: Optional[list] = None,
    verbose: bool = True,
    delay_secs: float = 0.5,
    only_completed: bool = False,
    max_fetch: int = 0,
) -> dict[str, int]:
    """
    Backfill player_match_log.json from completed matches in outcomes.

    For each outcome that:
      - has a match_id + resolvable league (from explicit field or title inference)
      - is NOT already present in player_match_log

    ... attempts to fetch the Cricbuzz scorecard and log it.

    Args:
        outcomes_path:   path to outcomes.json (default: database/outcomes.json).
                         Ignored when `outcomes` is provided.
        outcomes:        pre-built list of outcome dicts (from main file + league
                         subdirs combined). Takes priority over outcomes_path.
        verbose:         print progress
        delay_secs:      seconds between Cricbuzz requests (rate-limit courtesy)
        only_completed:  if True, skip entries that have no 'result' field set —
                         avoids wasting API calls on upcoming/live matches
        max_fetch:       cap the number of API calls per run (0 = unlimited).
                         Use 50 in the 24h background worker to stay polite.

    Returns:
        dict  {"added": N, "skipped": N, "failed": N, "no_league": N}
    """
    import time

    if outcomes is None:
        # Fall back to loading from file (original behaviour — no callers break)
        if outcomes_path is None:
            outcomes_path = Path(__file__).parent.parent / "database" / "outcomes.json"
        if not outcomes_path.exists():
            if verbose:
                print(f"[backfill_outcomes] outcomes file not found: {outcomes_path}")
            return {"added": 0, "skipped": 0, "failed": 0, "no_league": 0}
        outcomes = json.loads(outcomes_path.read_text())
    log = _load_log()
    log_keys = set(log["matches"].keys())

    stats = {"added": 0, "skipped": 0, "failed": 0, "no_league": 0}

    # Build a deduplicated work list: (match_id, league)
    # Only Cricbuzz "mcenter" match IDs (≤6 digits) return scorecards.
    # 7-digit IDs (e.g. 1529283) are internal schedule IDs from a different
    # API and always return empty — skip them silently.
    seen: set[str] = set()
    work: list[tuple[str, str]] = []
    skipped_bad_id = 0
    for o in outcomes:
        mid = str(o.get("match_id", "")).strip()
        if not mid:
            continue
        # Skip 7-digit (or longer) numeric IDs — not valid scorecard IDs
        if mid.isdigit() and len(mid) >= 7:
            skipped_bad_id += 1
            continue
        # Skip matches without a real completion result when only_completed=True.
        # Check for actual completion keywords, not just any non-empty result string —
        # some entries have result="Match starts at..." from older worker versions.
        if only_completed:
            _res = str(o.get("result", "")).lower()
            if not any(w in _res for w in ("won by", "tied", "no result", "abandoned", "called off")):
                continue
        league = (o.get("league") or "").strip() or _infer_league_from_title(o.get("title", ""))
        if not league:
            stats["no_league"] += 1
            continue
        key = f"{league}_{mid}"
        if key in seen:
            continue
        seen.add(key)
        if key in log_keys:
            stats["skipped"] += 1
            continue
        work.append((mid, league))

    if verbose and skipped_bad_id:
        print(f"[backfill_outcomes] Skipped {skipped_bad_id} non-scorecard IDs (7-digit internal IDs)")

    fetch_list = work[:max_fetch] if max_fetch > 0 else work
    if verbose:
        cap_note = f", capped at {max_fetch}" if max_fetch > 0 and len(work) > max_fetch else ""
        print(f"[backfill_outcomes] {len(fetch_list)} matches to fetch{cap_note}  "
              f"({stats['skipped']} already logged, {stats['no_league']} no-league skipped)")

    for idx, (mid, league) in enumerate(fetch_list, 1):
        try:
            ok = log_match_from_cricbuzz(mid, league, verbose=False)
            if ok:
                stats["added"] += 1
                if verbose:
                    print(f"  [{idx}/{len(fetch_list)}] ✓ {league}_{mid}")
            else:
                stats["failed"] += 1
                if verbose:
                    print(f"  [{idx}/{len(fetch_list)}] ✗ {league}_{mid}  (no data)")
        except Exception as e:
            stats["failed"] += 1
            if verbose:
                print(f"  [{idx}/{len(fetch_list)}] ✗ {league}_{mid}  ({e})")
        if delay_secs > 0:
            time.sleep(delay_secs)

    if verbose:
        print(f"\n[backfill_outcomes] Done — added:{stats['added']}  "
              f"failed:{stats['failed']}  no_league:{stats['no_league']}")
    return stats


# ── CLI entry point ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys

    args = sys.argv[1:]
    if not args:
        print("Usage:")
        print("  python -m data.scorecard_logger backfill <LEAGUE> [from_date] [to_date]")
        print("  python -m data.scorecard_logger backfill ALL [from_date]")
        print("  python -m data.scorecard_logger backfill-outcomes [delay_secs]")
        print("  python -m data.scorecard_logger log <match_id> <LEAGUE>")
        print("  python -m data.scorecard_logger summary")
        sys.exit(0)

    cmd = args[0].lower()

    if cmd == "backfill":
        league_arg = args[1].upper() if len(args) > 1 else "ALL"
        from_d = args[2] if len(args) > 2 else None
        to_d   = args[3] if len(args) > 3 else None
        leagues = list(_CS_ZIPS.keys()) if league_arg == "ALL" else [league_arg]
        total = 0
        for lg in leagues:
            try:
                total += backfill_from_cricsheet(lg, from_date=from_d, to_date=to_d)
            except FileNotFoundError as e:
                print(f"  Skipping {lg}: {e}")
        print(f"\nTotal added: {total} matches")

    elif cmd == "backfill-outcomes":
        delay = float(args[1]) if len(args) > 1 else 0.5
        backfill_from_outcomes(delay_secs=delay)

    elif cmd == "log":
        if len(args) < 3:
            print("Usage: python -m data.scorecard_logger log <match_id> <LEAGUE>")
            sys.exit(1)
        mid = args[1]
        lg  = args[2].upper()
        ok  = log_match_from_cricbuzz(mid, lg)
        print("Added." if ok else "Already present or failed.")

    elif cmd == "summary":
        from data.player_form import get_log_summary
        summary = get_log_summary()
        print(f"Total matches: {summary['total_matches']}")
        print(f"Last updated:  {summary['last_updated']}")
        print(f"Batting rows:  {summary['batting_records']}")
        print(f"Bowling rows:  {summary['bowling_records']}")
        print("By league:")
        for lg, n in sorted(summary["by_league"].items()):
            print(f"  {lg}: {n}")
    else:
        print(f"Unknown command: {cmd}")
        sys.exit(1)
