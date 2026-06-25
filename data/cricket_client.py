"""
Cricket live data client — connects to the local cricbuzz-live-master server.
Fetches live scores, match lists, and populates MatchData for the prediction engine.

Start the server first:
    cd ~/PyCharmMiscProject/cricbuzz-live-master && npm start

Then run the prediction loop:
    python3 live_trader.py
"""
import re
import time
from dataclasses import dataclass, field
from typing import Optional, List

import requests

SERVER_URL = "http://localhost:8000"
CRICBUZZ_API = "https://www.cricbuzz.com/api/cricket-schedule/upcoming-series/league"
REQUEST_TIMEOUT = 5

# Poll interval in seconds — every 30s is one ball every ~2 deliveries, fine for in-play
POLL_INTERVAL = 30

# League IDs for direct Cricbuzz API calls
CRICBUZZ_LEAGUE_IDS = {
    "MLC": "1781901000000",      # Major League Cricket 2026
    "WTB": "1781900000000",      # Women's T20 Blast (to be verified)
    "WT20WC": "1781902000000",   # Women's T20 World Cup (to be verified)
    # KPL/MPPL sourced via slug cache (_supplement_blast_from_slugs in app.py)
    # These IDs return wrong data (Global Super League) for 2026 season.
    # "KPL": "1785100000000",   # stale — returns Global Super League
    # "MPPL": "1785200000000",  # stale — returns Global Super League / LPL
}

# Leagues we trade — mapped from Cricbuzz series name keywords
# Note: keywords work in both normal text (series name) and slug format (hyphenated)
LEAGUE_KEYWORDS = {
    "IPL":         ["indian premier league", "ipl"],
    "PSL":         ["pakistan super league", "psl"],
    "T20_BLAST":   ["vitality blast", "t20 blast"],
    "THE_HUNDRED": ["the hundred"],
    "CPL":         ["caribbean premier league", "cpl"],
    "ILT20":       ["ilt20", "international league t20"],
    "SA20":        ["sa20"],
    "BBL":         ["big bash league", "bbl"],
    "MLC":         ["major league cricket", "mlc"],
    "TNPL":        ["tnpl", "tamil nadu premier league"],
    "T20_MUMBAI":  ["t20 mumbai", "mumbai t20", "mca t20"],
    "WTB":         ["women's t20 blast", "vitality blast women", "wtb", "womens-t20-blast"],
    "WT20WC":      ["women's t20 world cup", "icc women's t20 world cup", "wt20wc", "womens-t20-world-cup", "icc-womens-t20-world-cup"],
    "KPL":         ["maharaja trophy", "maharaja", "ksca", "karnataka premier", "kpl"],
    "MPPL":        ["madhya pradesh premier", "madhya pradesh", "mppl"],
    "TG20":        ["tg20", "telangana t20"],
}

# Venue name fragments → venue_key in our database
VENUE_KEYWORD_MAP = {
    "chinnaswamy":     "chinnaswamy",
    "m. chinnaswamy":  "chinnaswamy",
    "arun jaitley":    "arun_jaitley",
    "wankhede":        "wankhede",
    "eden gardens":    "eden_gardens",
    "ekana":           "ekana",
    "sawai mansingh":  "sawai_mansingh",
    "narendra modi":   "narendra_modi",
    "chidambaram":     "ma_chidambaram",
    "chepauk":         "ma_chidambaram",
    "mullanpur":       "mullanpur",
    "himachal":        "himachal",
    "dharamsala":      "himachal",
    "barsapara":       "barsapara",
    "raipur":          "raipur",
    "shaheed veer":    "raipur",
    "narayan singh":   "raipur",
    "rajiv gandhi":    "rajiv_gandhi",
    "uppal":           "rajiv_gandhi",
    "national stadium": "national_stadium_karachi",
    "gaddafi":         "gaddafi_lahore",
    "rawalpindi":      "rawalpindi",
    "multan":          "multan_stadium",
    "edgbaston":       "edgbaston",
    "old trafford":    "old_trafford",
    "the oval":        "the_oval",
    "kennington":      "kia_oval",
    "lord's":          "lords",
    "lords":           "lords",
    "headingley":      "headingley",
    "trent bridge":    "trent_bridge",
    "sophia gardens":  "sophia_gardens",
    "utilita":         "utilita_bowl",
    "rose bowl":       "rose_bowl",
    "grace road":      "grace_road",
    "hove":            "hove",
    "chelmsford":      "chelmsford",
    "spitfire":        "spitfire_ground",
    "st lawrence":     "spitfire_ground",
    "worcester":       "worcester",
    "northampton":     "northampton",
    "riverside":       "riverside",
    "chester-le-street": "riverside",
    # NOTE: "leicester" removed — matched "leicestershire" in team names causing
    # away matches to be wrongly mapped to grace_road. "grace road" (line above)
    # already covers the actual venue name. Do NOT re-add bare city fragments
    # that appear in county team names (derbyshire/gloucestershire/etc. are safe
    # because their city fragment *is* their home venue key).
    "county ground, leicester": "grace_road",  # explicit full name only
    "bristol":         "county_bristol",
    "derby":           "county_derby",
    "brian lara":      "brian_lara",
    "kensington":      "kensington_oval",
    "providence":      "providence",
    "sabina":          "sabina_park",
    "darren sammy":    "darren_sammy",
    "dubai":           "dubai_international",
    "sharjah":         "sharjah",
    "abu dhabi":       "zayed_abu_dhabi",
    "zayed":           "zayed_abu_dhabi",
    "newlands":        "newlands",
    "wanderers":       "wanderers",
    "kingsmead":       "kingsmead",
    "st george":       "st_georges",
    "supersport":      "supersport_park",
    "diamond oval":    "diamond_oval",
    "mcg":             "mcg",
    "scg":             "scg",
    "gabba":           "gabba",
    "perth":           "perth_stadium",
    "adelaide":        "adelaide_oval",
    "manuka":          "manuka_oval",
    "marvel":          "marvel_stadium",
    "metricon":        "metricon_stadium",
    "grand prairie":   "grand_prairie",
    "church street":   "church_street_park",
    "broward":         "central_broward",
    # WT20WC + WTB venues
    "county ground, bristol": "county_ground_bristol",
    "ageas bowl":      "rose_bowl_southampton",
}

# Team name (lowercase substring) → home venue_key
# Used as fallback when the API doesn't return a venue field
TEAM_HOME_VENUE = {
    # IPL
    "mumbai indians":               "wankhede",
    "sunrisers hyderabad":          "rajiv_gandhi",
    "chennai super kings":          "chepauk",
    "royal challengers":            "chinnaswamy",
    "kolkata knight riders":        "eden_gardens",
    "delhi capitals":               "feroz_shah_kotla",
    "rajasthan royals":             "sawai_mansingh",
    "punjab kings":                 "mullanpur",
    "lucknow super giants":         "ekana",
    "gujarat titans":               "narendra_modi",
    # T20 Blast
    "birmingham bears":             "edgbaston",
    "lancashire lightning":         "old_trafford",
    "surrey":                       "kia_oval",
    "middlesex":                    "lords",
    "yorkshire vikings":            "headingley",
    "nottinghamshire outlaws":      "trent_bridge",
    "somerset":                     "taunton",
    "glamorgan":                    "sophia_gardens",
    "hampshire hawks":              "rose_bowl",
    "sussex sharks":                "hove",
    "essex eagles":                 "chelmsford",
    "kent spitfires":               "spitfire_ground",
    "worcestershire rapids":        "worcester",
    "northamptonshire steelbacks":  "northampton",
    "durham":                       "riverside",
    "leicestershire foxes":         "grace_road",
    "gloucestershire":              "county_bristol",
    "derbyshire falcons":           "county_derby",
    # The Hundred
    "birmingham phoenix":           "edgbaston",
    "northern superchargers":       "headingley",
    "oval invincibles":             "kia_oval",
    "london spirit":                "lords",
    "trent rockets":                "trent_bridge",
    "welsh fire":                   "sophia_gardens",
    "southern brave":               "rose_bowl",
    "manchester originals":         "old_trafford",
    # PSL
    "multan sultans":               "multan",
    "lahore qalandars":             "gaddafi",
    "karachi kings":                "karachi_nsc",
    "quetta gladiators":            "rawalpindi",
    "peshawar zalmi":               "rawalpindi",
    "islamabad united":             "rawalpindi",
    # BBL
    "sydney sixers":                "scg",
    "sydney thunder":               "sydney_showground",
    "melbourne stars":              "mcg",
    "melbourne renegades":          "docklands",
    "brisbane heat":                "gabba",
    "perth scorchers":              "optus_perth",
    "hobart hurricanes":            "bellerive",
    "adelaide strikers":            "adelaide_oval",
    # SA20
    "mi cape town":                 "newlands",
    "paarl royals":                 "boland_park",
    "durban":                       "kingsmead",
    "johannesburg super kings":     "wanderers",
    "pretoria capitals":            "supersport_centurion",
    "sunrisers eastern cape":       "st_georges",
    # ILT20
    "desert vipers":                "dubai_international",
    "mi emirates":                  "dubai_international",
    "gulf giants":                  "dubai_international",
    "sharjah warriors":             "sharjah",
    "abu dhabi knight riders":      "zayed_abu_dhabi",
    # CPL
    "trinbago knight riders":       "queens_park_oval",
    "guyana amazon warriors":       "providence",
    "barbados royals":              "kensington_oval",
    "jamaica tallawahs":            "sabina_park",
    "st kitts":                     "warner_park",
    "st lucia kings":               "darren_sammy",
    "antigua":                      "sir_vivian_richards",
    # MLC
    "texas super kings":            "grand_prairie",
    "los angeles knight riders":    "grand_prairie",
    "mi new york":                  "central_broward",
    "washington freedom":           "church_street_park",
    "san francisco unicorns":       "oakland_coliseum",
    "seattle orcas":                "central_broward",
}


def _detect_home_venue(batting_team: str, bowling_team: str, home_hint: str = "") -> str:
    """Look up the home team's venue when the API returns no venue field.
    home_hint: toss winner name or first team in title — tried first since
    toss winner is almost always the home team in IPL/franchise T20.
    """
    bt = batting_team.lower()
    bl = bowling_team.lower()
    hint = home_hint.lower()

    # 1. Try the home hint (toss winner / first team in title)
    if hint:
        for name, key in TEAM_HOME_VENUE.items():
            if name in hint:
                return key

    # 2. Try bowling team (home teams in IPL often win toss and field)
    for name, key in TEAM_HOME_VENUE.items():
        if name in bl:
            return key

    # 3. Fall back to batting team
    for name, key in TEAM_HOME_VENUE.items():
        if name in bt:
            return key

    return "unknown"


@dataclass
class LiveMatchInfo:
    """Structured live match data from cricbuzz-live-master."""
    match_id: str
    title: str
    league: str
    venue_key: str
    team1: str
    team2: str
    batting_team: str
    bowling_team: str
    live_score: str          # e.g. "SRH 145/3 (14.2)"
    current_score: int
    current_wickets: int
    current_over: float
    run_rate: float
    update_text: str         # e.g. "SRH need 45 runs in 34 balls"
    batter1_name: str
    batter1_runs: int
    batter1_balls: int
    batter1_sr: float
    batter2_name: str
    batter2_runs: int
    batter2_balls: int
    batter2_sr: float
    bowler1_name: str
    bowler1_overs: float
    bowler1_runs: int
    bowler1_wickets: int
    bowler1_economy: float
    bowler2_name: str
    bowler2_economy: float
    is_live: bool = True
    raw: dict = field(default_factory=dict)


def _get(endpoint: str) -> Optional[dict]:
    try:
        r = requests.get(f"{SERVER_URL}{endpoint}", timeout=REQUEST_TIMEOUT)
        if r.status_code == 200:
            return r.json()
    except requests.exceptions.ConnectionError:
        print(f"  [cricket] Cannot connect to local server at {SERVER_URL}")
        print(f"  [cricket] Start it with: cd ~/PyCharmMiscProject/cricbuzz-live-master && npm start")
    except Exception as e:
        print(f"  [cricket] Error calling {endpoint}: {e}")
    return None


def _detect_league(title: str) -> str:
    title_lower = title.lower()
    for league, keywords in LEAGUE_KEYWORDS.items():
        if any(kw in title_lower for kw in keywords):
            return league
    return "UNKNOWN"


def _detect_venue(title: str) -> str:
    title_lower = title.lower()
    for fragment, key in VENUE_KEYWORD_MAP.items():
        if fragment in title_lower:
            return key
    return "unknown"


def _parse_score(score_str: str) -> tuple[int, int, float]:
    """Parse '145/3 (14.2)' → (145, 3, 14.2)"""
    try:
        score_str = score_str.strip()
        # e.g. "SRH 145/3 (14.2)" or "145/3 (14.2)"
        m = re.search(r'(\d+)/(\d+)\s*\((\d+\.?\d*)\)', score_str)
        if m:
            return int(m.group(1)), int(m.group(2)), float(m.group(3))
        # All out: "145 (18.4)"
        m2 = re.search(r'(\d+)\s*\((\d+\.?\d*)\)', score_str)
        if m2:
            return int(m2.group(1)), 10, float(m2.group(2))
    except Exception:
        pass
    return 0, 0, 0.0


def _safe_float(val) -> float:
    try:
        return float(str(val).replace("*", "").strip())
    except (ValueError, TypeError):
        return 0.0


def _safe_int(val) -> int:
    try:
        cleaned = re.sub(r'[^\d]', '', str(val))
        return int(cleaned) if cleaned else 0
    except (ValueError, TypeError):
        return 0


def _extract_teams_from_title(title: str) -> tuple[str, str]:
    """'SRH vs MI - IPL 2026' → ('SRH', 'MI')"""
    m = re.match(r'^(.+?)\s+vs\s+(.+?)[\s,\-]', title, re.IGNORECASE)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return "Team1", "Team2"


def _determine_batting_team(score_str: str, team1: str, team2: str) -> tuple[str, str]:
    """Determine which team is currently batting from score string."""
    score_lower = score_str.lower()
    if team1.lower() in score_lower:
        return team1, team2
    if team2.lower() in score_lower:
        return team2, team1
    return team1, team2


def parse_match_score(match_id: str, raw: dict) -> Optional[LiveMatchInfo]:
    """Convert raw API response into a structured LiveMatchInfo."""
    data = raw.get("data", {})
    if not data:
        return None

    title = data.get("title", "")
    live_score = data.get("liveScore", "")
    update = data.get("update", "")
    run_rate = _safe_float(data.get("runRate", 0))

    league = _detect_league(title)
    venue_key = _detect_venue(title)
    team1, team2 = _extract_teams_from_title(title)
    batting_team, bowling_team = _determine_batting_team(live_score, team1, team2)

    runs, wickets, overs = _parse_score(live_score)

    # Batters
    b1_name = data.get("batsmanOne", "")
    b1_runs = _safe_int(data.get("batsmanOneRun", 0))
    b1_balls_str = str(data.get("batsmanOneBall", "0")).replace("(","").replace(")","")
    b1_balls = _safe_int(b1_balls_str)
    b1_sr = _safe_float(data.get("batsmanOneSR", 0))

    b2_name = data.get("batsmanTwo", "")
    b2_runs = _safe_int(data.get("batsmanTwoRun", 0))
    b2_balls_str = str(data.get("batsmanTwoBall", "0")).replace("(","").replace(")","")
    b2_balls = _safe_int(b2_balls_str)
    b2_sr = _safe_float(data.get("batsmanTwoSR", 0))

    # Bowlers
    bl1_name = data.get("bowlerOne", "")
    bl1_overs = _safe_float(data.get("bowlerOneOver", 0))
    bl1_runs = _safe_int(data.get("bowlerOneRun", 0))
    bl1_wkts = _safe_int(data.get("bowlerOneWickets", 0))
    bl1_eco = _safe_float(data.get("bowlerOneEconomy", 0))
    bl2_name = data.get("bowlerTwo", "")
    bl2_eco = _safe_float(data.get("bowlerTwoEconomy", 0))

    return LiveMatchInfo(
        match_id=match_id,
        title=title,
        league=league,
        venue_key=venue_key,
        team1=team1,
        team2=team2,
        batting_team=batting_team,
        bowling_team=bowling_team,
        live_score=live_score,
        current_score=runs,
        current_wickets=wickets,
        current_over=overs,
        run_rate=run_rate,
        update_text=update,
        batter1_name=b1_name, batter1_runs=b1_runs, batter1_balls=b1_balls, batter1_sr=b1_sr,
        batter2_name=b2_name, batter2_runs=b2_runs, batter2_balls=b2_balls, batter2_sr=b2_sr,
        bowler1_name=bl1_name, bowler1_overs=bl1_overs, bowler1_runs=bl1_runs,
        bowler1_wickets=bl1_wkts, bowler1_economy=bl1_eco,
        bowler2_name=bl2_name, bowler2_economy=bl2_eco,
        raw=raw,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Public API
# ─────────────────────────────────────────────────────────────────────────────

def get_live_matches() -> List[dict]:
    """Returns list of live match stubs from the local server."""
    resp = _get("/v1/matches/live")
    if resp:
        return resp.get("data", {}).get("matches", [])
    return []


def get_recent_matches() -> List[dict]:
    resp = _get("/v1/matches/recent")
    if resp:
        return resp.get("data", {}).get("matches", [])
    return []


def get_upcoming_matches_from_cricbuzz(league_id: str) -> List[dict]:
    """Fetch upcoming matches directly from Cricbuzz API for a specific league."""
    enriched = []

    try:
        url = f"{CRICBUZZ_API}/{league_id}"
        import requests
        resp = requests.get(url, timeout=10, verify=False)
        if resp.status_code != 200:
            return enriched

        data = resp.json()
        if not isinstance(data, list):
            return enriched

        # Parse the schedule wrappers (date-grouped matches)
        for wrapper in data:
            schedule = wrapper.get("scheduleAdWrapper", {})
            match_list = schedule.get("matchScheduleList", [])

            for series_group in match_list:
                series_name = series_group.get("seriesName", "")
                league = None

                # Detect league from series name
                for lg, keywords in LEAGUE_KEYWORDS.items():
                    if any(kw in series_name.lower() for kw in keywords):
                        league = lg
                        break

                # Parse each match in this series
                for match in series_group.get("matchInfo", []):
                    team1 = match.get("team1", {})
                    team2 = match.get("team2", {})
                    venue = match.get("venueInfo", {})

                    enriched.append({
                        "match_id": str(match.get("matchId")),
                        "team_a": team1.get("teamName"),
                        "team_b": team2.get("teamName"),
                        "team_a_short": team1.get("teamSName"),
                        "team_b_short": team2.get("teamSName"),
                        "title": f"{team1.get('teamName')} vs {team2.get('teamName')}",
                        "league": league,
                        "series": series_name,
                        "match_desc": match.get("matchDesc"),
                        "status": "Upcoming",
                        "venue": venue.get("ground"),
                        "city": venue.get("city"),
                        "country": venue.get("country"),
                        "timezone": venue.get("timezone"),
                        "match_format": match.get("matchFormat"),
                        "start_timestamp": match.get("startDate"),
                        "end_timestamp": match.get("endDate"),
                        "raw": match,
                    })
    except Exception as e:
        print(f"Error fetching Cricbuzz data: {e}")

    return enriched


def get_upcoming_matches() -> List[dict]:
    """Fetch and enrich upcoming matches with parsed team and league info.

    Tries Cricbuzz API first, falls back to local server if needed.
    """
    enriched = []

    # Try fetching from Cricbuzz API for known leagues
    for league, league_id in CRICBUZZ_LEAGUE_IDS.items():
        matches = get_upcoming_matches_from_cricbuzz(league_id)
        enriched.extend(matches)

    # Fall back to local server if no matches found
    if not enriched:
        resp = _get("/v1/matches/upcoming")
        if resp:
            raw_matches = resp.get("data", {}).get("matches", [])

            for raw in raw_matches:
                # Parse teams from title (e.g. "India Women vs Pakistan Women")
                title = raw.get("title", "")
                teams = title.split(" vs ")
                team_a = teams[0].strip() if len(teams) > 0 else None
                team_b = teams[1].strip() if len(teams) > 1 else None

                # Detect league from series name and slug
                series_name = raw.get("seriesName", "").lower()
                slug = raw.get("slug", "").lower()
                league = None

                # Check keywords in both series name and slug
                for lg, keywords in LEAGUE_KEYWORDS.items():
                    if any(kw in series_name for kw in keywords) or any(kw in slug for kw in keywords):
                        league = lg
                        break

                enriched.append({
                    "match_id": raw.get("id"),
                    "team_a": team_a,
                    "team_b": team_b,
                    "title": title,
                    "league": league,
                    "series": raw.get("seriesName"),
                    "status": raw.get("status"),
                    "venue": raw.get("timeAndPlace", {}).get("place"),
                    "match_date": raw.get("timeAndPlace", {}).get("date"),
                    "match_time": raw.get("timeAndPlace", {}).get("time"),
                    "slug": raw.get("slug"),
                    "raw": raw,
                })

    return enriched


def get_match_score(match_id: str) -> Optional[LiveMatchInfo]:
    """Fetch full live score for a specific match and parse it."""
    resp = _get(f"/v1/score/{match_id}")
    if resp and resp.get("code") == 200:
        return parse_match_score(match_id, resp)
    return None


def is_server_running() -> bool:
    try:
        r = requests.get(f"{SERVER_URL}/health", timeout=2)
        return r.status_code == 200
    except Exception:
        return False


def parse_toss_from_update(update_text: str, team1: str = "", team2: str = "") -> dict:
    """
    Parse toss from Cricbuzz update text.
    E.g. "Gujarat Titans won the toss and elected to bat"
    Returns {"toss_winner": str, "toss_choice": "bat"|"bowl", "batting_first": str}
    """
    import re
    if not update_text:
        return {}
    # Match common Cricbuzz toss phrasings:
    #   "Gujarat Titans won the toss and elected to bat"
    #   "Surrey won the toss and opted to bat"
    #   "Surrey opted to bat"  (short status from comm API)
    #   "Surrey opt to bat"    (home API short status)
    m = re.search(
        r'(.+?)\s+won\s+the\s+toss\s+and\s+(?:elected|opt(?:ed)?|chose)\s+to\s+(bat|bowl|field)',
        update_text, re.IGNORECASE
    )
    if not m:
        # Short-form: "Surrey opted/opt to bat" without "won the toss" prefix
        m = re.search(
            r'(.+?)\s+(?:opt(?:ed)?|elected|chose)\s+to\s+(bat|bowl|field)',
            update_text, re.IGNORECASE
        )
    if not m:
        return {}
    winner = m.group(1).strip()
    choice = "bat" if "bat" in m.group(2).lower() else "bowl"
    batting_first = ""
    if choice == "bat":
        batting_first = winner
    elif team1 and team2:
        winner_lo = winner.lower()
        t1_lo = team1.lower()
        # Match by significant words (≥3 chars) or by exact/prefix match for short abbreviations
        t1_words = [w for w in t1_lo.split() if len(w) >= 3]
        winner_is_t1 = (
            any(w in winner_lo for w in t1_words)
            or winner_lo == t1_lo
            or t1_lo.startswith(winner_lo)
            or winner_lo.startswith(t1_lo)
        )
        batting_first = team2 if winner_is_t1 else team1
    return {"toss_winner": winner, "toss_choice": choice, "batting_first": batting_first}


def to_match_data(info: LiveMatchInfo):
    """Convert a LiveMatchInfo into a MatchData object for the projection engine."""
    from models.projection_engine import MatchData
    # Pick highest SR batter at crease for live projection
    batter_sr = max(info.batter1_sr, info.batter2_sr)
    bowler_eco = info.bowler1_economy if info.bowler1_economy > 0 else info.bowler2_economy

    # Bug fix: previously only passed 2 batters + 2 bowlers as XI.
    # scan_player_flags only fires for players in batting_xi/bowling_xi —
    # all other players' absence, form, and bowling signals were silently missed.
    # Now try to fetch full XI from xi_store first, fall back to live names only.
    _full_bat_xi  = [info.batter1_name, info.batter2_name]
    _full_bowl_xi = [info.bowler1_name, info.bowler2_name]
    try:
        from data.xi_store import get_xi as _get_xi_cc
        _stored = _get_xi_cc(str(info.match_id))
        if _stored:
            _bat_lo = info.batting_team.lower()
            _a_lo   = (_stored.get("team_a_name") or "").lower()
            if any(w in _a_lo for w in _bat_lo.split() if len(w) >= 3):
                _full_bat_xi  = _stored.get("team_a_xi", _full_bat_xi)
                _full_bowl_xi = _stored.get("team_b_xi", _full_bowl_xi)
            else:
                _full_bat_xi  = _stored.get("team_b_xi", _full_bat_xi)
                _full_bowl_xi = _stored.get("team_a_xi", _full_bowl_xi)
    except Exception:
        pass

    return MatchData(
        league=info.league,
        venue_key=info.venue_key,
        batting_team=info.batting_team,
        bowling_team=info.bowling_team,
        batting_xi=_full_bat_xi,
        bowling_xi=_full_bowl_xi,
        absent_players=[],
        is_night_game=True,   # can be refined with match time
        batting_team_bss="AVERAGE",
        current_score=info.current_score,
        current_wickets=info.current_wickets,
        current_over=info.current_over,
        current_batter_sr=batter_sr,
        current_bowler_economy=bowler_eco,
    )