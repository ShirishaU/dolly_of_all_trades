"""
Betfair Exchange API client — free Delayed App Key.
Fetches cricket market odds (innings totals, match winner).

Setup (one-time):
  1. Create account at https://developer.betfair.com/
  2. Get a free "Delayed" App Key (no cost, just register)
  3. Set environment variables:
       export BETFAIR_APP_KEY=your_delayed_app_key
       export BETFAIR_USERNAME=your_username
       export BETFAIR_PASSWORD=your_password

Delayed key = market odds with ~1 min delay. Fine for pre-match.
For real-time in-play odds you need a paid subscription.
"""
import json
import os
import urllib.request
import urllib.parse
from typing import Optional

BETFAIR_APP_KEY  = os.environ.get("BETFAIR_APP_KEY", "")
BETFAIR_USERNAME = os.environ.get("BETFAIR_USERNAME", "")
BETFAIR_PASSWORD = os.environ.get("BETFAIR_PASSWORD", "")

LOGIN_URL    = "https://identitysso.betfair.com/api/login"
API_URL      = "https://api.betfair.com/exchange/betting/json-rpc/v1"
TIMEOUT      = 8

_session_token: str = ""


def login() -> bool:
    """Log in and cache session token. Returns True on success."""
    global _session_token
    if not all([BETFAIR_APP_KEY, BETFAIR_USERNAME, BETFAIR_PASSWORD]):
        return False
    try:
        payload = urllib.parse.urlencode({
            "username": BETFAIR_USERNAME,
            "password": BETFAIR_PASSWORD,
        }).encode()
        req = urllib.request.Request(
            LOGIN_URL, data=payload,
            headers={"X-Application": BETFAIR_APP_KEY,
                     "Accept": "application/json",
                     "Content-Type": "application/x-www-form-urlencoded"},
        )
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            resp = json.loads(r.read())
        if resp.get("status") == "SUCCESS":
            _session_token = resp["token"]
            return True
    except Exception:
        pass
    return False


def _rpc(method: str, params: dict) -> Optional[dict]:
    global _session_token
    if not _session_token:
        if not login():
            return None
    body = json.dumps([{"jsonrpc":"2.0","method":f"SportsAPING/v1.0/{method}","params":params,"id":1}]).encode()
    req  = urllib.request.Request(
        API_URL, data=body,
        headers={"X-Application": BETFAIR_APP_KEY,
                 "X-Authentication": _session_token,
                 "Content-Type": "application/json",
                 "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            resp = json.loads(r.read())
        return resp[0].get("result") if resp else None
    except Exception:
        return None


# ── Cricket market helpers ─────────────────────────────────────────────────

CRICKET_EVENT_TYPE_ID = "4"   # Betfair event type ID for cricket

def get_cricket_events(team1: str, team2: str) -> list:
    """Find Betfair events matching a team name pair."""
    result = _rpc("listEvents", {
        "filter": {
            "eventTypeIds": [CRICKET_EVENT_TYPE_ID],
            "textQuery": f"{team1}",
        }
    })
    return result or []


def get_markets_for_event(event_id: str) -> list:
    """List all markets for a Betfair event (match odds, innings totals, etc.)."""
    result = _rpc("listMarketCatalogue", {
        "filter": {"eventIds": [event_id]},
        "marketProjection": ["MARKET_NAME", "RUNNER_DESCRIPTION", "EVENT"],
        "maxResults": "20",
    })
    return result or []


def get_best_odds(market_id: str) -> Optional[dict]:
    """
    Get best available back/lay odds for a market.
    Returns dict: {runner_name: {"back": float, "lay": float}, ...}
    """
    result = _rpc("listMarketBook", {
        "marketIds": [market_id],
        "priceProjection": {"priceData": ["EX_BEST_OFFERS"]},
    })
    if not result:
        return None
    book    = result[0]
    runners = book.get("runners", [])
    odds    = {}
    for r in runners:
        name = r.get("runnerName") or r.get("selectionId", "?")
        ex   = r.get("ex", {})
        back = ex.get("availableToBack", [{}])[0].get("price", 0)
        lay  = ex.get("availableToLay",  [{}])[0].get("price", 0)
        odds[str(name)] = {"back": back, "lay": lay}
    return odds


def get_innings_total_line(match_title: str) -> Optional[float]:
    """
    Try to find the innings total (runs line) for a match.
    Returns the over/under line as a float, or None if not found.
    This is best-effort — Betfair structures vary.
    """
    team1 = match_title.split(" vs ")[0].strip() if " vs " in match_title else match_title
    events = get_cricket_events(team1, "")
    if not events:
        return None
    event_id = events[0].get("event", {}).get("id")
    if not event_id:
        return None
    markets = get_markets_for_event(event_id)
    for mkt in markets:
        name = mkt.get("marketName", "").lower()
        if "total runs" in name or "innings runs" in name or "over/under" in name:
            mid = mkt.get("marketId")
            odds = get_best_odds(mid)
            if odds:
                # The line is often the market name, e.g. "Over/Under 185.5 Runs"
                import re
                nm = mkt.get("marketName", "")
                m  = re.search(r'(\d+\.?\d*)', nm)
                if m:
                    return float(m.group(1))
    return None


def is_configured() -> bool:
    return bool(BETFAIR_APP_KEY and BETFAIR_USERNAME and BETFAIR_PASSWORD)
