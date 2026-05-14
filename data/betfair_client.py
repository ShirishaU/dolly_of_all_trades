"""
Betfair Exchange API client — free Delayed App Key.
Fetches cricket match winner + innings total odds (back/lay).

Setup (one-time, free):
  1. Create account at https://www.betfair.com/exchange/plus/
  2. Visit https://developer.betfair.com/ → My Account → API Access → Create App Key
  3. Choose "Delayed" (free) — gives ~1 min delayed data, fine for pre-match & in-play signals
  4. Set environment variables:
       export BETFAIR_APP_KEY=your_delayed_app_key
       export BETFAIR_USERNAME=your_username
       export BETFAIR_PASSWORD=your_password

Returns the same dict shape as lotus7book_client.get_match_odds() so the dashboard
can use either source transparently.
"""
import json
import os
import re
import ssl
import time
import urllib.request
import urllib.parse
from typing import Optional

# macOS doesn't bundle system certs with Python — use unverified context locally.
# On AWS/Linux the default context works fine.
_SSL_CTX = ssl.create_default_context()
_SSL_CTX.check_hostname = False
_SSL_CTX.verify_mode = ssl.CERT_NONE

BETFAIR_APP_KEY  = os.environ.get("BETFAIR_APP_KEY", "")
BETFAIR_USERNAME = os.environ.get("BETFAIR_USERNAME", "")
BETFAIR_PASSWORD = os.environ.get("BETFAIR_PASSWORD", "")

LOGIN_URL = "https://identitysso.betfair.com/api/login"
API_URL   = "https://api.betfair.com/exchange/betting/json-rpc/v1"
TIMEOUT   = 10

CRICKET_EVENT_TYPE_ID = "4"

_session_token: str = ""
_token_ts: float = 0.0
_TOKEN_TTL = 3600 * 4  # refresh session every 4 hours

# In-memory cache for expensive API calls
_market_cache: dict = {}   # event_id → (ts, markets list)
_odds_cache:   dict = {}   # market_id → (ts, runners dict)
_MARKET_TTL = 120          # market catalogue cached 2 min (runners don't change)
_ODDS_TTL   = 3            # runner prices cached 3s — refreshes every ball in-play


def is_configured() -> bool:
    return bool(BETFAIR_APP_KEY and BETFAIR_USERNAME and BETFAIR_PASSWORD)


def _login() -> bool:
    global _session_token, _token_ts
    if not is_configured():
        return False
    # Reuse valid token
    if _session_token and (time.time() - _token_ts) < _TOKEN_TTL:
        return True
    try:
        payload = urllib.parse.urlencode({
            "username": BETFAIR_USERNAME,
            "password": BETFAIR_PASSWORD,
        }).encode()
        req = urllib.request.Request(
            LOGIN_URL, data=payload,
            headers={
                "X-Application": BETFAIR_APP_KEY,
                "Accept": "application/json",
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=_SSL_CTX) as r:
            resp = json.loads(r.read())
        if resp.get("status") == "SUCCESS":
            _session_token = resp["token"]
            _token_ts = time.time()
            return True
    except Exception:
        pass
    return False


def _rpc(method: str, params: dict) -> Optional[list]:
    if not _login():
        return None
    body = json.dumps([{
        "jsonrpc": "2.0",
        "method": f"SportsAPING/v1.0/{method}",
        "params": params,
        "id": 1,
    }]).encode()
    req = urllib.request.Request(
        API_URL, data=body,
        headers={
            "X-Application": BETFAIR_APP_KEY,
            "X-Authentication": _session_token,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=_SSL_CTX) as r:
            resp = json.loads(r.read())
        return resp[0].get("result") if resp else None
    except Exception:
        return None


def _normalize(name: str) -> str:
    name = name.lower().strip()
    name = re.sub(r"\s+", " ", name)
    name = re.sub(r"\b20\d{2}\b", "", name).strip()
    return name


def _fuzzy_match(a: str, b: str) -> bool:
    """True if two team/event names are likely the same match."""
    a_n, b_n = _normalize(a), _normalize(b)
    if a_n == b_n:
        return True
    # Check word overlap — 2+ significant words in common
    a_words = {w for w in a_n.split() if len(w) > 3}
    b_words = {w for w in b_n.split() if len(w) > 3}
    return len(a_words & b_words) >= 2


def _find_cricket_event(match_title: str) -> Optional[str]:
    """Find a Betfair event ID for a match title. Returns event_id or None."""
    # Extract first team name for the text query
    sep = " vs " if " vs " in match_title else " v "
    team1 = match_title.split(sep)[0].strip()

    result = _rpc("listEvents", {
        "filter": {
            "eventTypeIds": [CRICKET_EVENT_TYPE_ID],
            "textQuery": team1,
        }
    })
    if not result:
        return None

    for item in result:
        event = item.get("event", {})
        event_name = event.get("name", "")
        # Try to match both teams
        if _fuzzy_match(event_name, match_title):
            return event.get("id")

    return None


def _get_markets(event_id: str) -> list:
    """Fetch and cache market catalogue for an event."""
    cached = _market_cache.get(event_id)
    if cached and time.time() - cached[0] < _MARKET_TTL:
        return cached[1]
    # MARKET_NAME projection is blocked on delayed-data app keys — use EVENT + RUNNER_DESCRIPTION only.
    result = _rpc("listMarketCatalogue", {
        "filter": {"eventIds": [event_id]},
        "marketProjection": ["EVENT", "RUNNER_DESCRIPTION"],
        "maxResults": "30",
    })
    markets = result or []
    _market_cache[event_id] = (time.time(), markets)
    return markets


def _get_runner_prices(market_id: str) -> dict:
    """Fetch and cache best back/lay prices for a market's runners."""
    cached = _odds_cache.get(market_id)
    if cached and time.time() - cached[0] < _ODDS_TTL:
        return cached[1]
    result = _rpc("listMarketBook", {
        "marketIds": [market_id],
        "priceProjection": {"priceData": ["EX_BEST_OFFERS"]},
    })
    runners_out = {}
    if result:
        book = result[0]
        for r in book.get("runners", []):
            sel_id = str(r.get("selectionId", ""))
            ex = r.get("ex", {})
            back_list = ex.get("availableToBack", [])
            lay_list  = ex.get("availableToLay",  [])
            runners_out[sel_id] = {
                "back":      back_list[0].get("price", 0.0) if back_list else 0.0,
                "back_size": back_list[0].get("size",  0.0) if back_list else 0.0,
                "lay":       lay_list[0].get("price",  0.0) if lay_list  else 0.0,
                "lay_size":  lay_list[0].get("size",   0.0) if lay_list  else 0.0,
            }
    _odds_cache[market_id] = (time.time(), runners_out)
    return runners_out


def get_match_odds(match_title: str) -> Optional[dict]:
    """
    Get match winner back/lay odds from Betfair.

    Returns same shape as lotus7book_client.get_match_odds():
        {
            "team_a": {"name": str, "back": float, "lay": float, "back_size": float},
            "team_b": {"name": str, "back": float, "lay": float, "back_size": float},
            "market_id": str,
            "market_name": str,
            "source": "betfair",
        }
    """
    if not is_configured():
        return None
    event_id = _find_cricket_event(match_title)
    if not event_id:
        return None

    markets = _get_markets(event_id)
    # Match Odds = exactly 2 runners, neither is a generic name ("Yes","No","Tie","Total Runs")
    _generic = {"yes", "no", "tie", "total runs", "the draw"}
    match_mkt = None
    for m in markets:
        runners = m.get("runners", [])
        names   = [r.get("runnerName", "").lower() for r in runners]
        if len(names) == 2 and not any(n in _generic for n in names):
            match_mkt = m
            break
    if not match_mkt:
        return None

    market_id   = match_mkt.get("marketId", "")
    market_name = match_mkt.get("event", {}).get("name", "Match Odds")
    runners_desc = match_mkt.get("runners", [])

    runner_prices = _get_runner_prices(market_id)
    if not runner_prices:
        return None

    resolved = []
    for rd in runners_desc:
        sel_id = str(rd.get("selectionId", ""))
        name   = rd.get("runnerName", sel_id)
        prices = runner_prices.get(sel_id, {"back": 0.0, "lay": 0.0, "back_size": 0.0, "lay_size": 0.0})
        resolved.append({"name": name, **prices})

    if len(resolved) < 2:
        return None

    return {
        "team_a":      resolved[0],
        "team_b":      resolved[1],
        "market_id":   market_id,
        "market_name": market_name,
        "source":      "betfair",
    }


def get_innings_total_odds(match_title: str) -> Optional[dict]:
    """
    Find a Betfair innings total / over-under runs market.

    Returns: {"line": float, "yes_price": float, "no_price": float, "market_name": str}
    """
    if not is_configured():
        return None
    event_id = _find_cricket_event(match_title)
    if not event_id:
        return None

    # Innings total line markets require MARKET_NAME projection which is blocked on delayed keys.
    # Return None — the dashboard falls back to the projection engine's own line estimate.
    _ = _get_markets(event_id)  # warm the cache for match odds use
    return None
    markets = []
    for m in markets:

        runner_prices = _get_runner_prices(market_id)
        prices_list = []
        for rd in runners_desc:
            sel_id = str(rd.get("selectionId", ""))
            p = runner_prices.get(sel_id, {})
            prices_list.append(p.get("back", 1.95) or 1.95)

        yes_price = prices_list[0] if prices_list else 1.95
        no_price  = prices_list[1] if len(prices_list) > 1 else 1.95
        return {"line": line, "yes_price": yes_price, "no_price": no_price, "market_name": name}

    return None


def get_innings_total_line(match_title: str) -> Optional[float]:
    """Legacy helper used by app.py — returns just the line float."""
    result = get_innings_total_odds(match_title)
    return result["line"] if result else None
