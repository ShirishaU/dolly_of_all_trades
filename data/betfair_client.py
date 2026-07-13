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
_MARKET_TTL       = 300    # market catalogue cached 5 min once a real match-odds market
                            # exists (runners/markets don't change after that)
_MARKET_TTL_EMPTY = 30     # ...but only 30s if none was found yet. Betfair often creates
                            # session/runs-total markets before the win market — a snapshot
                            # taken in that gap would otherwise cache "no match odds" for the
                            # full 5 minutes even after the real market appears seconds later.
_ODDS_TTL   = 3            # runner prices cached 3s — refreshes every ball in-play

# Market names that are never the match-winner market, shared by _has_match_odds_market()
# (decides cache TTL) and get_match_odds() (picks the actual market) so the two stay in sync.
_GENERIC_MARKET_NAMES = {"yes", "no", "tie", "total runs", "the draw", "tie/no result"}


def _has_match_odds_market(markets: list) -> bool:
    """True if `markets` already contains a usable match-winner market — either an
    explicit MATCH_ODDS type, or a plain 2-runner market that isn't one of the
    generic non-winner markets (session totals, yes/no, etc.)."""
    for m in markets:
        if m.get("description", {}).get("marketType") == "MATCH_ODDS":
            return True
        names = [r.get("runnerName", "").lower() for r in m.get("runners", [])]
        if len(names) == 2 and not any(n in _GENERIC_MARKET_NAMES for n in names):
            return True
    return False


def _app_key() -> str:
    return os.environ.get("BETFAIR_APP_KEY", "")

def _username() -> str:
    return os.environ.get("BETFAIR_USERNAME", "")

def _password() -> str:
    return os.environ.get("BETFAIR_PASSWORD", "")


def is_configured() -> bool:
    """Read env vars live each call so a server restart isn't required."""
    return bool(_app_key() and _username() and _password())


def _login() -> bool:
    global _session_token, _token_ts
    if not is_configured():
        return False
    # Reuse valid token
    if _session_token and (time.time() - _token_ts) < _TOKEN_TTL:
        return True
    try:
        payload = urllib.parse.urlencode({
            "username": _username(),
            "password": _password(),
        }).encode()
        req = urllib.request.Request(
            LOGIN_URL, data=payload,
            headers={
                "X-Application": _app_key(),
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
        # Return the error message so callers can surface it
        _login._last_error = resp.get("error", "UNKNOWN")
    except Exception as e:
        _login._last_error = str(e)
    return False

_login._last_error = ""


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
            "X-Application": _app_key(),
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


def _initials(name: str) -> str:
    """Return uppercase initials of significant words: 'Royal Challengers Bengaluru' → 'RCB'."""
    return "".join(w[0].upper() for w in name.split() if len(w) > 2)


def _fuzzy_match(a: str, b: str) -> bool:
    """True if two team/event names are likely the same match.

    Handles Betfair's abbreviated team names, e.g. 'RC Bengaluru' matching
    'Royal Challengers Bengaluru', and 'v' vs 'vs' separators.
    """
    a_n, b_n = _normalize(a), _normalize(b)
    if a_n == b_n:
        return True

    # Word overlap (standard: 2+ significant words in common)
    a_words = {w for w in a_n.split() if len(w) > 3}
    b_words = {w for w in b_n.split() if len(w) > 3}
    if len(a_words & b_words) >= 2:
        return True

    # Abbreviation check: a short token in b (2-3 chars, uppercase) matches
    # initials of a multi-word chunk in a, or vice-versa.
    # e.g. "RC" in "RC Bengaluru" matches "Royal Challengers" in our title.
    def _abbrev_match(long_str: str, short_str: str) -> bool:
        long_words = [w for w in long_str.split() if len(w) > 2]
        short_tokens = short_str.upper().split()
        for tok in short_tokens:
            if len(tok) < 2 or len(tok) > 4:
                continue
            # Check if tok is initials of any consecutive group in long_words
            for i in range(len(long_words)):
                for j in range(i + 1, min(i + 5, len(long_words) + 1)):
                    if _initials(" ".join(long_words[i:j])) == tok:
                        return True
        return False

    if _abbrev_match(a_n, b_n) or _abbrev_match(b_n, a_n):
        # Also require at least one city/place word in common to avoid false positives
        a_all = {w for w in a_n.split() if len(w) > 4}
        b_all = {w for w in b_n.split() if len(w) > 4}
        if a_all & b_all:
            return True

    return False


# Cache for the all-events fallback (refreshed every 2 min)
_all_events_cache: tuple = (0.0, [])   # (timestamp, events)
_ALL_EVENTS_TTL = 120


def _find_cricket_event(match_title: str) -> Optional[str]:
    """Find a Betfair event ID for a match title. Returns event_id or None.

    Strategy:
      1. textQuery with team1 → fast, works when Betfair uses full name
      2. textQuery with team2 → catches cases where team1 is abbreviated
      3. Full event list (cached 2 min) → catches all abbreviation mismatches
    """
    global _all_events_cache
    sep = " vs " if " vs " in match_title else " v "
    parts = match_title.split(sep, 1)
    team1 = parts[0].strip()
    team2 = parts[1].strip() if len(parts) > 1 else ""

    def _search(query: str) -> Optional[str]:
        result = _rpc("listEvents", {
            "filter": {
                "eventTypeIds": [CRICKET_EVENT_TYPE_ID],
                "textQuery":    query,
            }
        })
        for item in (result or []):
            event = item.get("event", {})
            if _fuzzy_match(event.get("name", ""), match_title):
                return event.get("id")
        return None

    # Pass 1 & 2: targeted textQuery
    event_id = _search(team1) or (team2 and _search(team2))
    if event_id:
        return event_id

    # Pass 3: fallback — list all cricket events (2-min cache) and fuzzy scan
    now = time.time()
    if now - _all_events_cache[0] > _ALL_EVENTS_TTL:
        all_evts = _rpc("listEvents", {"filter": {"eventTypeIds": [CRICKET_EVENT_TYPE_ID]}}) or []
        _all_events_cache = (now, all_evts)
    for item in _all_events_cache[1]:
        event = item.get("event", {})
        if _fuzzy_match(event.get("name", ""), match_title):
            return event.get("id")

    return None


def _get_markets(event_id: str) -> list:
    """Fetch and cache market catalogue for an event.

    Cached for 5 min once a real match-odds market is present; only 30s if
    not, so a snapshot taken before Betfair creates the win market doesn't
    block it from being picked up for the rest of the 5-minute window —
    see _MARKET_TTL_EMPTY.
    """
    cached = _market_cache.get(event_id)
    if cached:
        ts, markets = cached
        ttl = _MARKET_TTL if _has_match_odds_market(markets) else _MARKET_TTL_EMPTY
        if time.time() - ts < ttl:
            return markets
    # MARKET_NAME is blocked on delayed keys; MARKET_DESCRIPTION (marketType) is allowed.
    result = _rpc("listMarketCatalogue", {
        "filter": {"eventIds": [event_id]},
        "marketProjection": ["EVENT", "RUNNER_DESCRIPTION", "MARKET_DESCRIPTION"],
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

    # Step 1: explicit marketType == MATCH_ODDS via MARKET_DESCRIPTION projection
    match_mkt = None
    for m in markets:
        if m.get("description", {}).get("marketType") == "MATCH_ODDS":
            match_mkt = m
            break

    # Step 2: if MARKET_DESCRIPTION is blocked on the key, gather all 2-runner non-generic
    # candidates and pick the most liquid one (Match Odds always has >> money than toss market)
    if not match_mkt:
        candidates = []
        for m in markets:
            runners = m.get("runners", [])
            names   = [r.get("runnerName", "").lower() for r in runners]
            if len(names) == 2 and not any(n in _GENERIC_MARKET_NAMES for n in names):
                candidates.append(m)

        if len(candidates) == 1:
            match_mkt = candidates[0]
        elif len(candidates) > 1:
            # Bulk-fetch prices for all candidates, pick the market with most total back size
            cand_ids = [c.get("marketId", "") for c in candidates]
            bulk = _rpc("listMarketBook", {
                "marketIds": cand_ids,
                "priceProjection": {"priceData": ["EX_BEST_OFFERS"]},
            }) or []
            # Map marketId → total back size
            liquidity: dict = {}
            for book in bulk:
                mid = book.get("marketId", "")
                total = sum(
                    p.get("size", 0)
                    for r in book.get("runners", [])
                    for p in r.get("ex", {}).get("availableToBack", [])
                )
                liquidity[mid] = total
            # Pick candidate with highest liquidity
            candidates.sort(key=lambda c: liquidity.get(c.get("marketId", ""), 0), reverse=True)
            match_mkt = candidates[0]

    if not match_mkt:
        return None

    market_id    = match_mkt.get("marketId", "")
    market_name  = match_mkt.get("event", {}).get("name", "Match Odds")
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
