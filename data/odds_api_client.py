"""
The Odds API client — free tier (500 req/month).
https://the-odds-api.com

Fetches pre-match h2h odds for cricket leagues.
Used as fallback when Betfair Exchange is unavailable.

Returns same dict shape as betfair_client.get_match_odds() so callers
are transparent to which source is active.
"""
import json
import os
import re
import ssl
import time
import urllib.request
from typing import Optional

ODDS_API_KEY = os.environ.get("ODDS_API_KEY", "")
BASE_URL     = "https://api.the-odds-api.com/v4"
TIMEOUT      = 10

# SSL context (macOS cert fix)
_SSL_CTX = ssl.create_default_context()
_SSL_CTX.check_hostname = False
_SSL_CTX.verify_mode = ssl.CERT_NONE

# Two cache TTLs: pre-match (5 min) and live (15 min to pace 400 calls/month)
# Budget math: 400 calls - 50 reserve = 350 usable; ~25 IPL matches = 14 calls/match
# 4h match / 14 calls = ~17 min/call → 15 min TTL fits comfortably
_cache: dict = {}        # sport_key → (ts, data)
_CACHE_TTL       = 300   # 5 min — pre-match
_CACHE_TTL_LIVE  = 900   # 15 min — live (~16 calls per 4h match)

# Map our league names → The Odds API sport keys
LEAGUE_SPORT_MAP = {
    "IPL":       "cricket_ipl",
    "T20_BLAST": "cricket_t20_blast",
    "BBL":       "cricket_big_bash",
    "PSL":       "cricket_pakistan_super_league",
    "CPL":       "cricket_caribbean_premier_league",
    "SA20":      "cricket_sa20",
    "ILT20":     "cricket_international_t20",
    "IT20":      "cricket_international_t20",
    "T20":       "cricket_international_t20",
}

# Requests remaining (updated from response headers)
_requests_remaining: int = 500
_requests_used:      int = 0


def is_configured() -> bool:
    return bool(ODDS_API_KEY)


def requests_remaining() -> int:
    return _requests_remaining


def _normalize(name: str) -> str:
    name = name.lower().strip()
    name = re.sub(r"\s+", " ", name)
    # Strip common suffixes that differ between sources
    for suffix in ["super kings", "super giants", "knight riders",
                   "royal challengers", "sunrisers", "capitals", "kings",
                   "royals", "titans", "strikers", "hurricanes", "renegades",
                   "heat", "sixers", "thunder", "stars", "scorchers"]:
        name = name.replace(suffix, "").strip()
    return name


def _fuzzy_match(a: str, b: str) -> bool:
    a_n, b_n = _normalize(a), _normalize(b)
    if a_n == b_n:
        return True
    a_words = {w for w in a_n.split() if len(w) >= 3}
    b_words = {w for w in b_n.split() if len(w) >= 3}
    return len(a_words & b_words) >= 1


def _fetch_sport(sport_key: str, live: bool = False) -> Optional[list]:
    """
    Fetch odds for a sport, with caching.
    live=True uses a longer cache TTL to conserve quota during in-play usage.
    Requests h2h + h2h_lay so we get Betfair back AND lay prices in one call.
    Cost: 2 credits per call (2 markets × 1 region).
    """
    global _requests_remaining, _requests_used

    ttl = _CACHE_TTL_LIVE if live else _CACHE_TTL
    cached = _cache.get(sport_key)
    if cached and time.time() - cached[0] < ttl:
        return cached[1]

    if not is_configured():
        return None

    # h2h_lay gives Betfair lay prices at no extra structural cost — worth the 2 credits
    url = (
        f"{BASE_URL}/sports/{sport_key}/odds/"
        f"?apiKey={ODDS_API_KEY}"
        f"&regions=uk"
        f"&markets=h2h,h2h_lay"
        f"&oddsFormat=decimal"
        f"&dateFormat=iso"
    )
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=_SSL_CTX) as r:
            # Update quota tracking from headers
            rem = r.headers.get("x-requests-remaining")
            used = r.headers.get("x-requests-used")
            if rem:  _requests_remaining = int(rem)
            if used: _requests_used = int(used)
            data = json.loads(r.read())
        _cache[sport_key] = (time.time(), data)
        return data
    except Exception as e:
        return None


def get_match_odds(match_title: str, league: str = "", live: bool = False) -> Optional[dict]:
    """
    Get match winner odds from The Odds API.
    live=True uses a 10-min cache (vs 5-min pre-match) to conserve quota.
    Returns h2h back prices + h2h_lay lay prices when available (Betfair exchange).
    Cost: 2 credits per API call (h2h + h2h_lay, 1 region).
    """
    if not is_configured():
        return None

    sport_keys = []
    if league and league.upper() in LEAGUE_SPORT_MAP:
        sport_keys = [LEAGUE_SPORT_MAP[league.upper()]]
    else:
        sport_keys = list(set(LEAGUE_SPORT_MAP.values()))

    sep = " vs " if " vs " in match_title else " v "
    parts = match_title.split(sep, 1)
    team1 = parts[0].strip() if parts else ""
    team2 = parts[1].strip() if len(parts) > 1 else ""

    for sport_key in sport_keys:
        matches = _fetch_sport(sport_key, live=live)
        if not matches:
            continue

        for match in matches:
            home = match.get("home_team", "")
            away = match.get("away_team", "")

            t1_match = _fuzzy_match(team1, home) or _fuzzy_match(team1, away)
            t2_match = _fuzzy_match(team2, home) or _fuzzy_match(team2, away)
            if not (t1_match and t2_match):
                continue

            bookmakers = match.get("bookmakers", [])
            if not bookmakers:
                continue

            # Prefer Betfair exchange for most accurate prices
            bm = next((b for b in bookmakers if "betfair" in b.get("key", "")), bookmakers[0])
            markets = bm.get("markets", [])

            h2h     = next((m for m in markets if m.get("key") == "h2h"),     None)
            h2h_lay = next((m for m in markets if m.get("key") == "h2h_lay"), None)

            if not h2h:
                continue

            def get_price(outcomes, team_name, fallback_idx=0):
                for o in outcomes:
                    if _fuzzy_match(o.get("name", ""), team_name):
                        return round(o.get("price", 0.0), 2)
                return round(outcomes[fallback_idx].get("price", 0.0), 2) if outcomes else 0.0

            back_outcomes = h2h.get("outcomes", [])
            lay_outcomes  = h2h_lay.get("outcomes", []) if h2h_lay else []

            if len(back_outcomes) < 2:
                continue

            price_a      = get_price(back_outcomes, team1, 0)
            price_b      = get_price(back_outcomes, team2, 1)
            lay_price_a  = get_price(lay_outcomes,  team1, 0) if lay_outcomes else None
            lay_price_b  = get_price(lay_outcomes,  team2, 1) if lay_outcomes else None

            prob_a = round(1 / price_a, 4) if price_a > 1 else 0.5
            prob_b = round(1 / price_b, 4) if price_b > 1 else 0.5

            return {
                "team_a": {"name": team1, "back": price_a, "lay": lay_price_a, "implied_prob": prob_a},
                "team_b": {"name": team2, "back": price_b, "lay": lay_price_b, "implied_prob": prob_b},
                "market_id":          match.get("id", ""),
                "market_name":        "Match Odds",
                "source":             "odds_api",
                "bookmaker":          bm.get("title", ""),
                "commence_time":      match.get("commence_time", ""),
                "requests_remaining": _requests_remaining,
            }

    return None


def get_all_cricket_odds() -> dict:
    """
    Fetch all upcoming cricket match odds across all supported leagues.
    Returns dict keyed by normalised match title.
    Uses only ONE API request per sport (cached 5 min).
    """
    all_odds = {}
    seen_sport_keys = set()

    for sport_key in set(LEAGUE_SPORT_MAP.values()):
        if sport_key in seen_sport_keys:
            continue
        seen_sport_keys.add(sport_key)

        matches = _fetch_sport(sport_key)
        if not matches:
            continue

        for match in matches:
            home = match.get("home_team", "")
            away = match.get("away_team", "")
            bookmakers = match.get("bookmakers", [])
            if not bookmakers:
                continue

            bm = next((b for b in bookmakers if "betfair" in b.get("key", "")), bookmakers[0])
            markets = bm.get("markets", [])
            h2h = next((m for m in markets if m.get("key") == "h2h"), None)
            if not h2h:
                continue

            outcomes = h2h.get("outcomes", [])
            if len(outcomes) < 2:
                continue

            key = f"{home} vs {away}".lower()
            home_price = next((o["price"] for o in outcomes if o["name"] == home), None)
            away_price = next((o["price"] for o in outcomes if o["name"] == away), None)

            if home_price and away_price:
                all_odds[key] = {
                    "home": home,
                    "away": away,
                    "home_back": home_price,
                    "away_back": away_price,
                    "home_prob": round(1 / home_price, 4),
                    "away_prob": round(1 / away_price, 4),
                    "bookmaker": bm.get("title", ""),
                    "sport": sport_key,
                    "commence_time": match.get("commence_time", ""),
                }

    return all_odds
