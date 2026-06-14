"""
Downloads and parses historical T20 match data from cricsheet.org.
Stores parsed matches in database/historical_matches.json for the backtester.

Usage:
    python3 -m learning.historical_loader           # download all leagues
    python3 -m learning.historical_loader --league IPL
    python3 -m learning.historical_loader --years 3  # last 3 years only
"""
import io
import json
import time
import zipfile
import argparse
import urllib.request
import ssl
from datetime import datetime, timedelta
from pathlib import Path

import requests

CACHE_DIR  = Path(__file__).parent.parent / "database" / "cricsheet_cache"
OUTPUT     = Path(__file__).parent.parent / "database" / "historical_matches.json"
BASE_URL   = "https://cricsheet.org/downloads"

# cricsheet zip name → our league key
LEAGUE_ZIPS = {
    "IPL":         "ipl_json.zip",
    "PSL":         "psl_json.zip",
    "BBL":         "bbl_json.zip",
    "CPL":         "cpl_json.zip",
    "ILT20":       "ilt_json.zip",
    "SA20":        "sat_male_json.zip",
    "T20_BLAST":   "ntb_male_json.zip",
    "THE_HUNDRED": "hnd_male_json.zip",
    "MLC":         "mlc_json.zip",
    "WTB":         "wtb_json.zip",
}

# No event-name filtering needed — each league has its own zip
T20S_FILTER: dict = {}

# Venue name fragments in cricsheet → our venue_key
# Longer/more-specific fragments first to avoid false matches
VENUE_MAP = {
    # ── IPL / India ─────────────────────────────────────────────────────────
    "wankhede":              "wankhede",
    "chinnaswamy":           "chinnaswamy",
    "m chinnaswamy":         "chinnaswamy",
    "eden gardens":          "eden_gardens",
    "chepauk":               "chepauk",
    "m.a. chidambaram":      "chepauk",
    "ma chidambaram":        "chepauk",
    "arun jaitley":          "feroz_shah_kotla",
    "feroz shah kotla":      "feroz_shah_kotla",
    "rajiv gandhi":          "rajiv_gandhi",
    "uppal":                 "rajiv_gandhi",
    "narendra modi":         "narendra_modi",
    "sardar patel":          "narendra_modi",
    "maharaja yadavindra":   "mullanpur",   # new Chandigarh stadium
    "punjab cricket":        "mullanpur",
    "mullanpur":             "mullanpur",
    "is bindra":             "mullanpur",
    "sawai mansingh":        "sawai_mansingh",
    "bharat ratna shri atal bihari vajpayee ekana": "ekana",
    "ekana":                 "ekana",
    "brabourne":             "brabourne",
    "dy patil":              "dy_patil",
    "himachal pradesh cricket": "himachal",
    "dharamsala":            "himachal",
    "dharamshala":           "himachal",
    "barsapara":             "barsapara",
    "guwahati":              "barsapara",
    "aca-vdca":              "vizag",
    "y.s. rajasekhara":      "vizag",
    "visakhapatnam":         "vizag",
    # ── PSL / Pakistan ──────────────────────────────────────────────────────
    "gaddafi":               "gaddafi",
    "national stadium karachi": "karachi_nsc",
    "karachi":               "karachi_nsc",
    "lahore":                "gaddafi",
    "rawalpindi":            "rawalpindi",
    "multan":                "multan",
    # ── BBL / Australia ─────────────────────────────────────────────────────
    "gabba":                 "gabba",
    "woolloongabba":         "gabba",
    "brisbane cricket ground": "gabba",
    "sydney cricket ground": "scg",
    "scg":                   "scg",
    "mcg":                   "mcg",
    "melbourne cricket ground": "mcg",
    "perth stadium":         "optus_perth",
    "optus":                 "optus_perth",
    "adelaide oval":         "adelaide_oval",
    "docklands":             "docklands",
    "marvel stadium":        "docklands",
    "bellerive":             "bellerive",
    "hobart":                "bellerive",
    "sydney showground":     "sydney_showground",
    "manuka oval":           "manuka_oval",
    "canberra":              "manuka_oval",
    "heritage bank":         "heritage_bank",
    "metricon":              "heritage_bank",
    "gmhba":                 "kardinia_park",
    "south geelong":         "kardinia_park",
    "carrara":               "carrara_oval",
    "coffs harbour":         "coffs_harbour",
    "launceston":            "launceston",
    # ── T20 Blast / England ──────────────────────────────────────────────────
    "edgbaston":             "edgbaston",
    "headingley":            "headingley",
    "old trafford":          "old_trafford",
    "kennington oval":       "kia_oval",
    "the oval":              "kia_oval",
    "trent bridge":          "trent_bridge",
    "lord's":                "lords",
    "lord\u2019s":           "lords",    # unicode apostrophe variant
    "sophia gardens":        "sophia_gardens",
    "county ground, taunton": "taunton",
    "cooper associates":     "taunton",
    "taunton":               "taunton",
    "county ground, hove":   "hove",
    "1st central county":    "hove",
    "hove":                  "hove",
    "county ground, chelmsford": "chelmsford",
    "cloudfm county":        "chelmsford",
    "chelmsford":            "chelmsford",
    "st lawrence":           "spitfire_ground",
    "spitfire ground":       "spitfire_ground",
    "county ground, new road": "worcester",
    "worcester":             "worcester",
    "county ground, northampton": "northampton",
    "northampton":           "northampton",
    "riverside ground":      "riverside",
    "chester-le-street":     "riverside",
    "county ground, bristol": "county_bristol",
    "county ground, derby":  "county_derby",
    "derby":                 "county_derby",
    "merchant taylors":      "merchant_northwood",
    "college ground, cheltenham": "county_cheltenham",
    "cheltenham":            "county_cheltenham",
    "grace road":            "grace_road",
    "leicester":             "grace_road",
    "utilita bowl":          "rose_bowl",
    "rose bowl":             "rose_bowl",
    "southampton":           "rose_bowl",
    # ── The Hundred (uses same T20 Blast venues) ──────────────────────────
    # ── ILT20 / UAE ──────────────────────────────────────────────────────────
    "dubai international":   "dubai_international",
    "sheikh zayed stadium":  "zayed_abu_dhabi",
    "zayed cricket":         "zayed_abu_dhabi",
    "zayed stadium":         "zayed_abu_dhabi",
    "abu dhabi":             "zayed_abu_dhabi",
    "sharjah":               "sharjah",
    # ── SA20 / South Africa ──────────────────────────────────────────────────
    "newlands":              "newlands",
    "wanderers":             "wanderers",
    "kingsmead":             "kingsmead",
    "durban":                "kingsmead",
    "boland":                "boland_park",
    "paarl":                 "boland_park",
    "supersport park":       "supersport_centurion",
    "centurion":             "supersport_centurion",
    "st george's park":      "st_georges",
    "st georges park":       "st_georges",
    "gqeberha":              "st_georges",
    "port elizabeth":        "st_georges",
    "buffalo park":          "buffalo_park",
    "east london":           "buffalo_park",
    "diamond oval":          "diamond_oval",
    "kimberley":             "diamond_oval",
    # ── CPL / Caribbean ──────────────────────────────────────────────────────
    "kensington oval":       "kensington_oval",
    "bridgetown":            "kensington_oval",
    "sabina park":           "sabina_park",
    "kingston":              "sabina_park",
    "providence":            "providence",
    "warner park":           "warner_park",
    "basseterre":            "warner_park",
    "daren sammy":           "darren_sammy",
    "gros islet":            "darren_sammy",
    "sir vivian":            "sir_vivian_richards",
    "north sound":           "sir_vivian_richards",
    "antigua":               "sir_vivian_richards",
    "queen's park oval":     "queens_park_oval",
    "queen\u2019s park oval": "queens_park_oval",
    "queens park oval":      "queens_park_oval",
    "port of spain":         "queens_park_oval",
    "brian lara stadium":    "brian_lara",
    "tarouba":               "brian_lara",
    # ── MLC / USA ───────────────────────────────────────────────────────────
    "grand prairie":         "grand_prairie",
    "church street park":    "church_street_park",
    "morrisville":           "church_street_park",
    "central broward":       "central_broward",
    "lauderhill":            "central_broward",
    "oakland coliseum":      "oakland_coliseum",
    "oakland":               "oakland_coliseum",
}


def _detect_venue(venue_str: str) -> str:
    v = venue_str.lower()
    for frag, key in VENUE_MAP.items():
        if frag in v:
            return key
    return "unknown"


def _parse_innings(innings_data: dict) -> tuple[int, int]:
    """Return (runs, wickets) for an innings from cricsheet JSON."""
    total_runs = 0
    wickets = 0
    for over in innings_data.get("overs", []):
        for delivery in over.get("deliveries", []):
            total_runs += delivery.get("runs", {}).get("total", 0)
            if delivery.get("wickets"):
                wickets += len(delivery["wickets"])
    return total_runs, min(wickets, 10)


def _parse_innings_phases(innings_data: dict) -> dict:
    """Parse ball-by-ball data into phase-level stats (powerplay, middle, death)."""
    phases = {
        "pp_runs": 0, "pp_wickets": 0,
        "middle_runs": 0, "middle_wickets": 0,
        "death_runs": 0, "death_wickets": 0,
    }
    for over_entry in innings_data.get("overs", []):
        over_num = over_entry.get("over", 0)  # 0-indexed
        for delivery in over_entry.get("deliveries", []):
            runs = delivery.get("runs", {}).get("total", 0)
            wkts = len(delivery.get("wickets", []))
            if over_num < 6:          # overs 0-5 = powerplay
                phases["pp_runs"]     += runs
                phases["pp_wickets"]  += wkts
            elif over_num < 15:       # overs 6-14 = middle
                phases["middle_runs"]    += runs
                phases["middle_wickets"] += wkts
            else:                     # overs 15-19 = death
                phases["death_runs"]    += runs
                phases["death_wickets"] += wkts
    return phases


def _download_zip(league: str, zip_name: str) -> bytes | None:
    cache_file = CACHE_DIR / zip_name
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    # Use cache if less than 24 hours old
    if cache_file.exists():
        age = time.time() - cache_file.stat().st_mtime
        if age < 86400:
            print(f"    Using cached {zip_name} ({int(age/3600)}h old)")
            return cache_file.read_bytes()

    url = f"{BASE_URL}/{zip_name}"
    print(f"    Downloading {url} ...", end="", flush=True)
    try:
        resp = requests.get(url, timeout=60, verify=False)
        resp.raise_for_status()
        data = resp.content
        cache_file.write_bytes(data)
        print(f" {len(data)//1024}KB")
        return data
    except Exception as e:
        print(f" FAILED: {e}")
        return None


def load_league(league: str, years: int = 3) -> list[dict]:
    """Parse cricsheet zip and return list of match dicts for the given league."""
    zip_name = LEAGUE_ZIPS.get(league)
    if not zip_name:
        print(f"  Unknown league: {league}")
        return []

    cutoff = datetime.now() - timedelta(days=years * 365)
    data = _download_zip(league, zip_name)
    if not data:
        return []

    t20s_keywords = T20S_FILTER.get(league, [])
    matches = []

    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        json_files = sorted([f for f in zf.namelist() if f.endswith(".json") and "README" not in f])
        for fname in json_files:
            try:
                with zf.open(fname) as f:
                    doc = json.load(f)

                info = doc.get("info", {})
                date_str = info.get("dates", ["1900-01-01"])[0]
                date = datetime.strptime(date_str, "%Y-%m-%d")

                if date < cutoff:
                    continue

                # For t20s_json.zip, filter by event name
                event_name = (info.get("event", {}).get("name") or "").lower()
                if t20s_keywords:
                    if not any(kw in event_name for kw in t20s_keywords):
                        continue

                # Only completed matches with 2 innings
                innings_list = doc.get("innings", [])
                if len(innings_list) < 1:
                    continue

                teams = info.get("teams", [])
                if len(teams) < 2:
                    continue

                venue_str = info.get("venue", "")
                venue_key = _detect_venue(venue_str)

                # First innings
                inn1_data = innings_list[0]
                batting_team = inn1_data.get("team", teams[0])
                bowling_team = teams[1] if batting_team == teams[0] else teams[0]
                runs1, wkts1 = _parse_innings(inn1_data)

                if runs1 < 60:   # skip very short/abandoned innings
                    continue

                phases = _parse_innings_phases(inn1_data)

                # Second innings (for context)
                runs2 = 0
                if len(innings_list) > 1:
                    runs2, _ = _parse_innings(innings_list[1])

                is_night = any(x in event_name for x in
                               ["ipl", "psl", "ilt20", "sa20", "bbl", "cpl"])

                matches.append({
                    "match_id":     Path(fname).stem,
                    "date":         date_str,
                    "league":       league,
                    "venue_key":    venue_key,
                    "venue_name":   venue_str,
                    "batting_team": batting_team,
                    "bowling_team": bowling_team,
                    "first_innings": runs1,
                    "wickets":      wkts1,
                    "second_innings": runs2,
                    "is_night_game": is_night,
                    "event_name":   info.get("event", {}).get("name", ""),
                    # Phase-level ball-by-ball stats
                    "pp_runs":         phases["pp_runs"],
                    "pp_wickets":      phases["pp_wickets"],
                    "middle_runs":     phases["middle_runs"],
                    "middle_wickets":  phases["middle_wickets"],
                    "death_runs":      phases["death_runs"],
                    "death_wickets":   phases["death_wickets"],
                })
            except Exception:
                continue

    print(f"    {league}: {len(matches)} matches (last {years} years)")
    return matches


def download_all(years: int = 3, leagues: list[str] | None = None) -> list[dict]:
    target = leagues or list(LEAGUE_ZIPS.keys())
    all_matches = []
    seen_ids = set()

    for league in target:
        print(f"\n  [{league}]")
        ms = load_league(league, years=years)
        for m in ms:
            if m["match_id"] not in seen_ids:
                seen_ids.add(m["match_id"])
                all_matches.append(m)

    # Sort newest first
    all_matches.sort(key=lambda m: m["date"], reverse=True)

    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(json.dumps({
        "generated":    datetime.now().isoformat(),
        "years":        years,
        "total":        len(all_matches),
        "leagues":      {lg: sum(1 for m in all_matches if m["league"] == lg) for lg in target},
        "matches":      all_matches,
    }, indent=2))

    print(f"\n  Saved {len(all_matches)} matches to {OUTPUT}")
    return all_matches


def load_cached() -> list[dict]:
    if OUTPUT.exists():
        return json.loads(OUTPUT.read_text()).get("matches", [])
    return []


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--years", type=int, default=3)
    parser.add_argument("--league", type=str, default=None)
    args = parser.parse_args()

    leagues = [args.league.upper()] if args.league else None
    print(f"\n  Cricsheet Historical Loader — last {args.years} years")
    download_all(years=args.years, leagues=leagues)
