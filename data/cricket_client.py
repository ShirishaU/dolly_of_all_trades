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

from config import LEAGUE_REGISTRY

SERVER_URL = "http://localhost:8000"
CRICBUZZ_API = "https://www.cricbuzz.com/api/cricket-schedule/upcoming-series/league"
REQUEST_TIMEOUT = 5

# Poll interval in seconds — every 30s is one ball every ~2 deliveries, fine for in-play
POLL_INTERVAL = 30

# League IDs for direct Cricbuzz API calls — derived from config.LEAGUE_REGISTRY.
# KPL/MPPL have no known-good ID (their old ones returned stale Global Super
# League data for the 2026 season) — registry leaves cricbuzz_schedule_league_id
# as None for them, so they're correctly excluded here; sourced via slug cache
# (_supplement_blast_from_slugs in app.py) instead.
CRICBUZZ_LEAGUE_IDS = {
    lg: cfg["cricbuzz_schedule_league_id"]
    for lg, cfg in LEAGUE_REGISTRY.items()
    if cfg["cricbuzz_schedule_league_id"]
}

# Leagues we trade — mapped from Cricbuzz series name keywords.
# Derived from config.LEAGUE_REGISTRY — was a second, separately hand-maintained
# copy of the same keyword list that data/cricbuzz_scraper.py also kept (now
# also derived from the registry). Note: keywords work in both normal text
# (series name) and slug format (hyphenated).
LEAGUE_KEYWORDS = {lg: cfg["series_keywords"] for lg, cfg in LEAGUE_REGISTRY.items()}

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
    # NOT bare "national stadium" — collides with any "...International
    # Stadium" ground, since "international" itself contains "national" as a
    # substring ("inter" + "national"). Confirmed real, 2026-07-25: Rangiri
    # Dambulla International Stadium (LPL) resolved to Karachi — both
    # keywords tied at 16 chars, and the bare one, registered earlier in this
    # dict, won the tie-break in _detect_venue's longest-first sort.
    # learning/historical_loader.py already uses the space-separated form for
    # this identical venue; both forms registered here since raw venue
    # strings from different Cricbuzz endpoints have used both conventions
    # elsewhere in this file (e.g. "county ground, bristol").
    "national stadium karachi":  "national_stadium_karachi",
    "national stadium, karachi": "national_stadium_karachi",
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
    # LPL — none of these 5 had a keyword entry at all (confirmed 2026-07-18),
    # so every LPL match fell through to the 2nd-pass title-inclusive fallback
    # regardless of venue, which is what let the marvel/Marvels collision above
    # actually trigger. Full names only, never bare city names, since "colombo"
    # alone would collide with any Colombo-based team/series text.
    "r premadasa":     "premadasa",
    "premadasa":       "premadasa",
    "mahinda rajapaksa": "hambantota",
    "pallekele":       "pallekele",
    "rangiri dambulla": "dambulla",
    "sinhalese sports club": "sinhalese_sports_club",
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
    "marvel stadium":  "marvel_stadium",  # NOT bare "marvel" — collides with team
                                            # names like LPL's "Galle Marvels" once
                                            # the title gets appended to the search
                                            # string in _attach_projection's 2nd-pass
                                            # fallback (confirmed real, 2026-07-18:
                                            # resolved to an Australian BBL venue for
                                            # a Sri Lankan match). Same bug class as
                                            # the "leicester"/"leicestershire" fix above.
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
    # True once the 1st innings is over (2nd innings underway / innings break).
    # live_trader gates the innings-total hedger on this — referencing it
    # without the field existing crashed the trader loop on every live match.
    innings_complete: bool = False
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


_LEAGUE_KW_PAIRS_BY_LEN = sorted(
    ((kw, league) for league, kws in LEAGUE_KEYWORDS.items() for kw in kws),
    key=lambda pair: len(pair[0]), reverse=True,
)


def _detect_league(title: str) -> str:
    """Longest keyword first, not dict insertion order — otherwise a short
    men's-league keyword (e.g. T20_BLAST's "t20 blast") shadows a longer
    women's-league keyword that contains it (e.g. WTB's "women's t20
    blast"), silently misclassifying every WTB match as T20_BLAST. Confirmed
    real: "Women's T20 Blast" and "Vitality Blast Women" titles both matched
    T20_BLAST's shorter keywords first under plain dict-order iteration —
    every WTB match would get the men's league's calibration, H2H bucket,
    and team-strength baseline instead of its own.
    """
    title_lower = title.lower()
    for kw, league in _LEAGUE_KW_PAIRS_BY_LEN:
        if kw in title_lower:
            return league
    return "UNKNOWN"


_VENUE_FRAGMENTS_BY_LEN = sorted(VENUE_KEYWORD_MAP.keys(), key=len, reverse=True)


def _detect_venue(title: str) -> str:
    """Longest fragment first, not dict insertion order — otherwise a short,
    generic fragment (e.g. "bristol") added earlier permanently shadows a
    longer, more specific one added later (e.g. "county ground, bristol", the
    WT20WC/WTB-specific entry) for every title containing both as substrings.
    That exact case was confirmed dead code: every match there silently
    resolved to the men's county venue key instead of its own entry.
    """
    title_lower = title.lower()
    for fragment in _VENUE_FRAGMENTS_BY_LEN:
        if fragment in title_lower:
            return VENUE_KEYWORD_MAP[fragment]
    return "unknown"


def _parse_score(score_str: str) -> tuple[int, int, float]:
    """Parse '145/3 (14.2)' → (145, 3, 14.2)"""
    try:
        score_str = score_str.strip()
        # e.g. "SRH 145/3 (14.2)" or "145/3 (14.2)" or "145/3 (14.2 ov)"
        m = re.search(r'(\d+)/(\d+)\s*\((\d+\.?\d*)', score_str)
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
    """'SRH vs MI - IPL 2026' → ('SRH', 'MI')

    Terminator is specifically '-'/',' or end-of-string, not bare
    whitespace — a plain \\s terminator stops at team2's FIRST internal
    space, truncating any multi-word team name to one word ('West Indies'
    -> 'West', 'Los Angeles Knight Riders' -> 'Los'). Confirmed this was
    already wrong even with no suffix at all ('West Indies Women vs
    Ireland Women' -> ('West Indies Women', 'Ireland') under the old
    pattern) — single-word IPL abbreviations in the docstring example never
    exposed it.
    """
    m = re.match(r'^(.+?)\s+vs\s+(.+?)(?:\s*[-,]\s|\s*$)', title, re.IGNORECASE)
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
    # TG20 always plays at Rajiv Gandhi, Uppal — use TG20-specific venue key to
    # avoid inheriting IPL (rajiv_gandhi) scoring stats which are very different
    if league == "TG20":
        from data.venues import TG20_VENUE_KEY
        venue_key = TG20_VENUE_KEY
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
        # 2nd innings markers: chase text ("need N runs") or innings break.
        # Was also: "opt to bowl.*\d+/\d+" — removed. "X opt to bowl" is the
        # SAME short-form toss-decision text this codebase's own scraper
        # (cricbuzz_scraper.py) documents as appearing at the START of a
        # match, before or during the 1st innings; the unanchored `.*` let
        # it match against a same-innings score if the status text ever
        # combined a toss recap with a live score, which would flip
        # innings_complete=True while the 1st innings was still live and
        # silently suppress all trading for that match (live_trader.py
        # gates on `not innings_complete`). A genuine chase almost always
        # also surfaces "need N runs", already covered by the first
        # alternative — this one added false-positive risk without
        # covering a case the other markers miss.
        innings_complete=bool(re.search(
            r"need\s+\d+\s+runs|innings\s+break",
            (update or "").lower())) or " | " in (live_score or ""),
        raw=raw,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Public API
# ─────────────────────────────────────────────────────────────────────────────

_live_matches_cache: dict = {"ts": 0.0, "data": []}
_LIVE_MATCHES_TTL = 8.0   # seconds


def get_live_matches() -> List[dict]:
    """Returns list of live match stubs.

    Short TTL cache — _title_from_live_listing() (used once per live match,
    every poll cycle) calls this again internally to resolve a title, so
    without caching, 5 live matches means 6 calls to this endpoint per
    30s poll (1 from the outer loop + 5 redundant ones) instead of 1. 8s is
    comfortably longer than one poll cycle's internal call burst but short
    enough that the next real 30s poll always gets fresh data, not stale
    cache.

    Was: hit the local Node server's /v1/matches/live (SERVER_URL, a
    separate cricbuzz-live-master process). That process is started by
    start.sh for local dev but never by entrypoint.sh (what EB actually
    runs), so on any EB deployment this always returned empty and
    live_trader.py/live_hedger.py never detected a single live match —
    same root cause get_match_score() was already fixed for (see its own
    docstring). Now sources from cricbuzz_scraper.get_home_matches()
    directly, same pattern, no local server dependency. Filtered to
    actually-live states — get_home_matches() returns the full home feed
    (live + upcoming + recently completed); "Preview" (not started) and
    "Complete" (finished) aren't "live" by this function's own contract,
    and downstream (live_trader.py's current_over<=0 gate) doesn't reliably
    exclude a just-finished "Complete" match, which can still carry a
    nonzero current_over from its last over bowled.
    """
    now = time.time()
    if now - _live_matches_cache["ts"] < _LIVE_MATCHES_TTL:
        return _live_matches_cache["data"]
    from data.cricbuzz_scraper import get_home_matches
    try:
        all_matches = get_home_matches()
    except Exception:
        return _live_matches_cache["data"]  # transient failure — return last-known, don't cache it
    data = [m for m in all_matches if m.get("state") in ("Toss", "In Progress", "Innings Break")]
    _live_matches_cache["ts"] = now
    _live_matches_cache["data"] = data
    return data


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

                # Detect league from series name (longest keyword first — see
                # _detect_league docstring for why raw dict-order is wrong here)
                detected = _detect_league(series_name)
                league = detected if detected != "UNKNOWN" else None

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

                # Check keywords in both series name and slug (longest keyword
                # first — see _detect_league docstring for why raw dict-order
                # iteration here would misclassify e.g. WTB as T20_BLAST)
                detected = _detect_league(series_name + " " + slug)
                league = detected if detected != "UNKNOWN" else None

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


def _title_from_live_listing(match_id: str) -> str:
    """The Node server's match-LISTING endpoint (fetchMatches) was updated for
    Cricbuzz's React redesign and still works — only its score endpoint
    (fetchScore) wasn't. Use the listing as the title source for the
    cricbuzz_scraper.py-based score fetch below.

    Appends slug + seriesName after the team names ('Team1 vs Team2 -
    Series 2026', matching _extract_teams_from_title's own documented
    format) — a bare 'Mumbai Indians vs Chennai Super Kings' title has no
    league keyword in it at all, so _detect_league/_detect_venue need that
    extra context to correctly classify an actual tradeable-league match,
    not just the internationals/Tests that happen to be live right now.
    """
    try:
        for stub in get_live_matches():
            sid = str(stub.get("matchId") or stub.get("id") or "")
            if sid == str(match_id):
                title = stub.get("title") or stub.get("name") or ""
                # Some LEAGUE_KEYWORDS/VENUE_KEYWORD_MAP entries are space-
                # separated ("major league cricket"), others are deliberately
                # hyphenated for slug matching ("icc-womens-t20-world-cup").
                # Include the raw slug AND a space-converted copy so either
                # style matches — converting only one direction silently
                # breaks the other (confirmed: WT20WC's hyphenated keyword
                # variant stopped matching once spaces replaced its hyphens).
                slug = stub.get("slug", "")
                extra = " ".join(filter(None, [slug, slug.replace("-", " "), stub.get("seriesName", "")]))
                return f"{title} - {extra}" if title and extra else title
    except Exception:
        pass
    return ""


def _match_bat_team(bat_team_short: str, team1_full: str, team2_full: str) -> Optional[str]:
    """Match Cricbuzz's short bat_team code ('WI', 'ENG', 'IREW', 'MI') against
    full team names. Not one consistent algorithm on Cricbuzz's side —
    initials for some ('West Indies' -> 'WI'), first-3-letters+initials for
    women's teams ('Ireland Women' -> 'IREW'), plain initials for franchise
    names ('Mumbai Indians' -> 'MI') — so try several strategies rather than
    one pattern. Returns None (not a guess) if nothing matches, rather than
    defaulting to either team — a wrong guess here is worse than admitting
    we don't know, since it would silently corrupt batting_team/bowling_team
    for the projection engine.
    """
    if not bat_team_short:
        return None
    bts = bat_team_short.lower().strip()

    def _initials(name: str) -> str:
        return "".join(w[0] for w in name.split() if w).lower()

    def _score(full: str) -> int:
        full_lo = full.lower()
        words = full_lo.split()
        if bts == full_lo.replace(" ", ""):
            return 100
        if bts == _initials(full):
            return 90
        if len(words) >= 2 and bts == (words[0][:3] + _initials(" ".join(words[1:]))):
            return 85
        # startswith is a genuine prefix (e.g. "ham" -> "Hampshire") — safe.
        # A bare `bts in full_lo` is not: it also matched "ham" embedded at
        # the END of "durHAM" with no word-boundary, tying two real fixtures
        # ('Durham vs Hampshire') at the same score and resolving the tie
        # arbitrarily. Require a real word boundary for the non-prefix case.
        if full_lo.startswith(bts):
            return 50
        if re.search(rf'(?<![a-z0-9]){re.escape(bts)}(?![a-z0-9])', full_lo):
            return 50
        return 0

    s1, s2 = _score(team1_full), _score(team2_full)
    if s1 == 0 and s2 == 0:
        return None
    return team1_full if s1 >= s2 else team2_full


def _fetch_score_via_scraper(match_id: str) -> Optional[dict]:
    """Replaces the local Node server's fetchScore(), which has been
    silently broken since Cricbuzz's React redesign — its CSS selectors
    were never updated (unlike fetchMatches(), which was), so it returns
    HTTP 200 with every field empty rather than erroring. Confirmed by
    reading the Node source directly.

    Uses data/cricbuzz_scraper.py instead — calls Cricbuzz's JSON API
    directly rather than scraping rendered HTML, already proven this
    session across dashboard/app.py's live pipeline. Returns the SAME
    {"code": 200, "data": {...}} shape the Node server used to return, so
    parse_match_score() below needs zero changes — only the upstream
    source changes, not any of the already-tested derivation logic
    (league/venue detection, team determination, score parsing).
    """
    from data.cricbuzz_scraper import get_live_score

    try:
        score = get_live_score(str(match_id))
    except Exception:
        return None
    if not score:
        return None

    title = _title_from_live_listing(match_id)
    team1, team2 = _extract_teams_from_title(title) if title else ("Team1", "Team2")

    # Prefer over-by-over's directly-computed total_runs/total_wickets over
    # reconstructing from batter1+batter2 — that reconstruction silently
    # assumes zero wickets fell to any batter before the two currently at
    # the crease, which is wrong whenever the innings isn't 0 wickets down.
    current_score = int(score.get("total_runs") or 0)
    current_wickets = int(score.get("total_wickets") or 0)
    current_over = float(score.get("obo_current_over") or 0.0)

    live_score_str = score.get("liveScore", "") or ""
    if current_score == 0 and current_over == 0.0:
        m = re.search(r'(\d+)/(\d+)\s*\((\d+\.?\d*)', live_score_str)
        if m:
            current_score, current_wickets, current_over = int(m.group(1)), int(m.group(2)), float(m.group(3))

    b1 = score.get("batter1") or {}
    b2 = score.get("batter2") or {}
    if current_score == 0 and current_over == 0.0:
        # Last-resort fallback only — see _match_bat_team docstring for why
        # this path can't determine wickets reliably (kept only because some
        # data, even if imprecise, beats none for an otherwise-undetected match).
        b1r, b2r = int(b1.get("runs", 0) or 0), int(b2.get("runs", 0) or 0)
        b1b, b2b = int(b1.get("balls", 0) or 0), int(b2.get("balls", 0) or 0)
        if b1r + b2r > 0:
            current_score = b1r + b2r
            tot_balls = b1b + b2b
            current_over = round(tot_balls / 6, 1) if tot_balls > 0 else 0.0

    # Prefix the team name onto the score string so the EXISTING, unchanged
    # _determine_batting_team() (substring-matches a team name inside this
    # string) resolves correctly. bat_team is the reliable live signal —
    # correct across both innings, unlike a toss-derived "who batted first"
    # field which is wrong for the chasing team in the 2nd innings.
    batting_name = _match_bat_team(score.get("bat_team", ""), team1, team2)
    score_body = f"{current_score}/{current_wickets} ({current_over})"
    if batting_name:
        rebuilt_live_score = f"{batting_name}: {score_body}"
    elif current_score or current_over:
        rebuilt_live_score = score_body
    else:
        rebuilt_live_score = live_score_str

    run_rate = score.get("runRate") or (round(current_score / current_over, 2) if current_over else "")

    bl1 = score.get("bowler1") or {}
    bl2 = score.get("bowler2") or {}

    data = {
        "title": title,
        "liveScore": rebuilt_live_score,
        "update": score.get("update", ""),
        "runRate": str(run_rate),
        "batsmanOne": b1.get("name", ""),
        "batsmanOneRun": str(b1.get("runs", "") or ""),
        "batsmanOneBall": f"({b1.get('balls', '') or ''})",
        "batsmanOneSR": str(b1.get("sr", "") or ""),
        "batsmanTwo": b2.get("name", ""),
        "batsmanTwoRun": str(b2.get("runs", "") or ""),
        "batsmanTwoBall": f"({b2.get('balls', '') or ''})",
        "batsmanTwoSR": str(b2.get("sr", "") or ""),
        "bowlerOne": bl1.get("name", ""),
        "bowlerOneOver": str(bl1.get("overs", "") or ""),
        "bowlerOneRun": str(bl1.get("runs", "") or ""),
        "bowlerOneWickets": str(bl1.get("wkts", "") or ""),
        "bowlerOneEconomy": str(bl1.get("eco", "") or ""),
        "bowlerTwo": bl2.get("name", ""),
        "bowlerTwoEconomy": str(bl2.get("eco", "") or ""),
    }
    return {"code": 200, "data": data}


def get_match_score(match_id: str) -> Optional[LiveMatchInfo]:
    """Fetch full live score for a specific match and parse it.

    Was: hit the local Node server's /v1/score/{id} (fetchScore), which has
    been silently broken since Cricbuzz's redesign — see
    _fetch_score_via_scraper's docstring. Now uses the working
    cricbuzz_scraper.py pipeline instead.

    No fallback to the old Node path: confirmed directly (not assumed) that
    it always returns HTTP 200 with every field blank, which parse_match_score
    happily accepts as a TRUTHY LiveMatchInfo — title='', team1='Team1',
    team2='Team2', league='UNKNOWN' — a deceptive "looks successful but is
    garbage" result that would pass live_trader.py's `if info:` check. It's
    only saved from causing real harm right now by the coincidence that
    UNKNOWN isn't in TRADEABLE_LEAGUES. A fallback for a scenario that's been
    proven impossible isn't a safety net, it's a latent footgun — removed.
    """
    resp = _fetch_score_via_scraper(match_id)
    if resp and resp.get("code") == 200 and resp.get("data", {}).get("title"):
        return parse_match_score(match_id, resp)
    return None


def is_server_running() -> bool:
    """True if the live-match data source is reachable.

    Was: checked the local Node server's /health endpoint. Since
    get_live_matches()/get_match_score() no longer depend on that server
    (see their own docstrings — both route through cricbuzz_scraper.py
    directly now), this checked a dependency that no longer exists, always
    returning False on any deployment that never runs the Node server
    (i.e. every EB deployment, since entrypoint.sh doesn't start it) —
    which permanently blocked live_trader.py's startup gate and kept
    dashboard/app.py's local-Node-server fallback path permanently dead.
    Now checks reachability of the thing actually being used: Cricbuzz
    itself.
    """
    try:
        from data.cricbuzz_scraper import BASE as _cricbuzz_base
        r = requests.get(_cricbuzz_base, timeout=3)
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


def toss_confirmed(info: LiveMatchInfo) -> bool:
    """
    True once the toss result (who's actually batting) is positively
    confirmed, not just assumed from info.batting_team.

    Shared by live_trader.py and live_hedger.py — both need the same gate
    (never surface a signal/hedge recommendation while the toss outcome is
    unresolved, since info.batting_team can be a stale/default guess from a
    transient scraper timing gap before the real toss is known). Lives here,
    not in either trading module, specifically so both can import it without
    a circular import: live_trader.py already imports process_hedge_for_match
    FROM live_hedger.py, so live_hedger.py importing back from live_trader.py
    isn't possible.

    Any real deliveries bowled are themselves confirmation the toss happened
    and the batting side is genuine; before that, fall back to parsing the
    toss announcement out of the live update text.
    """
    if info.current_over > 0.0 or info.current_score > 0 or info.current_wickets > 0:
        return True
    toss = parse_toss_from_update(info.update_text, info.team1, info.team2)
    return bool(toss.get("toss_winner"))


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