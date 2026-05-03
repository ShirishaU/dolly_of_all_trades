"""
Lotus7Book exchange odds client.

Fetches live Betfair-format exchange odds (back/lay) for cricket matches.
The API returns a base64-encoded payload with a 10-byte custom header before
raw deflate data. Decompression: skip 10 bytes, then zlib.decompress(..., -15).

Usage:
    from data.lotus7book_client import get_match_odds
    odds = get_match_odds("Rajasthan Royals v Delhi Capitals")
    # odds = {"team_a": {"back": 1.84, "lay": 1.86}, "team_b": {"back": 2.1, "lay": 2.14}}
"""
import base64
import json
import os
import re
import time
import zlib
from datetime import datetime, timedelta
from typing import Optional

try:
    from curl_cffi import requests as _cf_requests
    _CURL_OK = True
except ImportError:
    _cf_requests = None
    _CURL_OK = False

_BASE_URL       = os.environ.get("LOTUS7BOOK_URL", "https://www.lotus7book.com")
_PROXY          = os.environ.get("LOTUS7BOOK_PROXY", "").strip()  # e.g. "socks5://127.0.0.1:1080"
_TIMEOUT        = 8
_CACHE_TTL      = 15
_COOKIE_FILE    = os.path.join(os.path.dirname(__file__), ".lotus7book_cookies")
_AUTH_FILE      = os.path.join(os.path.dirname(__file__), ".lotus7book_auth")
_META_FILE      = os.path.join(os.path.dirname(__file__), ".lotus7book_cookie_meta")
_PROXY_FILE     = os.path.join(os.path.dirname(__file__), ".lotus7book_proxy")
_TOKEN_TTL_HRS  = 4   # JWT expires every ~4 hours

_cache: dict = {}
_token_set_at: Optional[datetime] = None


def _load_cookies() -> str:
    env = os.environ.get("LOTUS7BOOK_COOKIES", "").strip()
    if env:
        return env
    try:
        with open(_COOKIE_FILE) as f:
            return f.read().strip()
    except FileNotFoundError:
        return ""


def _load_auth_token() -> str:
    env = os.environ.get("LOTUS7BOOK_AUTH_TOKEN", "").strip()
    if env:
        return env
    try:
        with open(_AUTH_FILE) as f:
            return f.read().strip()
    except FileNotFoundError:
        return ""


def _load_token_set_at() -> Optional[datetime]:
    try:
        with open(_META_FILE) as f:
            return datetime.fromisoformat(f.read().strip())
    except Exception:
        return None


def _load_proxy() -> str:
    if _PROXY:
        return _PROXY
    try:
        with open(_PROXY_FILE) as f:
            return f.read().strip()
    except FileNotFoundError:
        return ""


_session_cookies: str = _load_cookies()
_auth_token: str = _load_auth_token()
_token_set_at: Optional[datetime] = _load_token_set_at()
_proxy: str = _load_proxy()


def set_session_cookies(cookie_str: str, auth_token: str = "", proxy: str = "") -> None:
    """Persist cookies + auth token + optional proxy. All needed for API calls."""
    global _session_cookies, _auth_token, _token_set_at, _proxy
    _session_cookies = cookie_str.strip()
    if auth_token:
        raw = auth_token.strip()
        _auth_token = re.sub(r'^Bearer\s+', '', raw, flags=re.IGNORECASE)
    if proxy:
        _proxy = proxy.strip()
    _token_set_at = datetime.now()
    _cache.clear()
    try:
        with open(_COOKIE_FILE, "w") as f:
            f.write(_session_cookies)
        if _auth_token:
            with open(_AUTH_FILE, "w") as f:
                f.write(_auth_token)
        with open(_META_FILE, "w") as f:
            f.write(_token_set_at.isoformat())
        if _proxy:
            with open(_PROXY_FILE, "w") as f:
                f.write(_proxy)
    except OSError:
        pass


def has_cookies() -> bool:
    return bool(_auth_token or _session_cookies)


def cookie_expiry_info() -> dict:
    if not has_cookies():
        return {"has_cookies": False, "expires_at": None, "expires_in_hrs": None, "expired": True}
    if not _token_set_at:
        return {"has_cookies": True, "expires_at": None, "expires_in_hrs": None, "expired": False}
    expires_at = _token_set_at + timedelta(hours=_TOKEN_TTL_HRS)
    hours_left = (expires_at - datetime.now()).total_seconds() / 3600
    return {
        "has_cookies": True,
        "expires_at": expires_at.strftime("%d %b %H:%M"),
        "expires_in_hrs": round(hours_left, 1),
        "expired": hours_left <= 0,
        "warning": hours_left < 1,
    }



def auto_login(username: str, password: str) -> bool:
    """
    Login to Lotus7Book from this machine, storing the resulting JWT + cookies.
    The JWT loginIP will match this server's outbound IP — no manual token copy needed.
    Returns True on success.
    """
    if not _CURL_OK:
        return False
    try:
        sess = _cf_requests.Session()
        # Step 1: hit main page to get initial cookies + anon JWT
        r0 = sess.get(
            f"{_BASE_URL}/index.html",
            headers={
                "Accept": "text/html,application/xhtml+xml,*/*",
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            },
            impersonate="chrome124", timeout=_TIMEOUT,
        )
        init_cookies = "; ".join(f"{k}={v}" for k, v in sess.cookies.items())

        # Step 2: POST login
        r1 = sess.post(
            f"{_BASE_URL}/api/player/login",
            json={"loginName": username, "password": password, "loginDevice": "WEB"},
            headers={
                "Accept": "application/json, text/plain, */*",
                "Content-Type": "application/json",
                "Referer": f"{_BASE_URL}/",
                "x-app-version": "4.105.1",
                "x-client": "mobile",
            },
            impersonate="chrome124", timeout=_TIMEOUT,
        )
        if r1.status_code != 200:
            return False
        body = r1.json()
        if not body.get("success"):
            return False

        token = body.get("result", {}).get("token") or body.get("token", "")
        if not token:
            return False

        # Collect all session cookies after login
        cookie_str = "; ".join(f"{k}={v}" for k, v in sess.cookies.items())
        set_session_cookies(cookie_str, token)
        return True
    except Exception:
        return False


def _fetch_raw() -> Optional[list]:
    """Fetch and decompress all cricket exchange markets using curl_cffi (Chrome impersonation)."""
    cache_key = "all_markets"
    cached = _cache.get(cache_key)
    if cached and (time.time() - cached[0]) < _CACHE_TTL:
        return cached[1]

    if not _CURL_OK:
        return None

    try:
        url = f"{_BASE_URL}/api/exchange/odds/eventType/4?includeOutrights=true"
        headers = {
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "en-GB,en-US;q=0.9,en;q=0.8",
            "Referer": f"{_BASE_URL}/",
            "sec-ch-ua": '"Chromium";v="146","Not-A.Brand";v="24","Google Chrome";v="146"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"macOS"',
            "x-app-version": "4.105.1",
            "x-client": "mobile",
        }
        if _session_cookies:
            headers["Cookie"] = _session_cookies
        if _auth_token:
            headers["Authorization"] = _auth_token

        kwargs = dict(headers=headers, impersonate="chrome124", timeout=_TIMEOUT)
        if _proxy:
            kwargs["proxies"] = {"https": _proxy, "http": _proxy}
        r = _cf_requests.get(url, **kwargs)
        if r.status_code != 200:
            return None

        body = r.json()
        if not body.get("success"):
            return None

        compressed_b64 = body.get("result", "")
        raw_bytes = base64.b64decode(compressed_b64)
        # Try known skip=10 header first, then auto-detect
        markets = None
        for skip in [10, 0, 4, 8, 12, 16]:
            try:
                markets = json.loads(zlib.decompress(raw_bytes[skip:], -15))
                break
            except Exception:
                continue
        if markets is None:
            return None

        _cache[cache_key] = (time.time(), markets)
        return markets
    except Exception:
        return None


def _normalize(name: str) -> str:
    """Lowercase, strip extra spaces, remove common suffixes for fuzzy matching."""
    name = name.lower().strip()
    name = re.sub(r"\s+", " ", name)
    # remove season year suffixes like "2026", "t20 2026"
    name = re.sub(r"\b20\d{2}\b", "", name).strip()
    return name


def _teams_from_title(title: str) -> tuple[str, str]:
    """Split 'Team A v Team B' or 'Team A vs Team B' into (team_a, team_b)."""
    sep = " vs " if " vs " in title else " v " if " v " in title else None
    if sep:
        parts = title.split(sep, 1)
        return parts[0].strip(), parts[1].strip()
    return title, ""


def _match_score(market_name: str, match_title: str) -> int:
    """Fuzzy match score between a market name and our match title (higher = better)."""
    mn = _normalize(market_name)
    mt = _normalize(match_title)

    # Exact match
    if mn == mt:
        return 100

    # Both teams present in market name
    ta, tb = _teams_from_title(mt)
    ta_n, tb_n = _normalize(ta), _normalize(tb)
    score = 0
    if ta_n and ta_n in mn:
        score += 40
    if tb_n and tb_n in mn:
        score += 40
    # Partial team word overlap
    for word in ta_n.split():
        if len(word) > 3 and word in mn:
            score += 5
    for word in tb_n.split():
        if len(word) > 3 and word in mn:
            score += 5
    return score


def _find_market(markets: list, match_title: str, market_type: str = "match_odds") -> Optional[dict]:
    """Find the best-matching market for a match title."""
    type_keywords = {
        "match_odds": ["match odds", "to win the match", "winner"],
        "innings_total": ["total runs", "innings runs", "over/under", "runs scored"],
    }
    keywords = type_keywords.get(market_type, ["match odds"])

    best_score, best_market = -1, None

    for mkt in markets:
        name = mkt.get("name", "")
        name_lower = name.lower()

        # Filter by market type
        is_type_match = any(k in name_lower for k in keywords)
        if not is_type_match:
            # For match_odds, also accept markets with no specific type tag if it's the
            # main market (often just named "Rajasthan Royals v Delhi Capitals")
            if market_type == "match_odds":
                has_other_keyword = any(
                    k in name_lower
                    for kw_list in type_keywords.values()
                    for k in kw_list
                    if kw_list != keywords
                )
                if has_other_keyword:
                    continue
            else:
                continue

        score = _match_score(name, match_title)
        if score > best_score and score >= 30:
            best_score = score
            best_market = mkt

    return best_market


def _extract_runner_odds(market: dict) -> dict:
    """
    Extract best back/lay price for each runner in the market.
    Returns {runner_name: {"back": float, "lay": float, "back_size": float, "lay_size": float}}
    """
    result = {}
    for runner in market.get("runners", []):
        name = runner.get("runnerName") or runner.get("team") or str(runner.get("selectionId", ""))
        ex = runner.get("ex", {})
        back_offers = ex.get("availableToBack", [])
        lay_offers = ex.get("availableToLay", [])
        back_price = back_offers[0].get("price", 0.0) if back_offers else 0.0
        back_size = back_offers[0].get("size", 0.0) if back_offers else 0.0
        lay_price = lay_offers[0].get("price", 0.0) if lay_offers else 0.0
        lay_size = lay_offers[0].get("size", 0.0) if lay_offers else 0.0
        if name:
            result[name] = {
                "back": back_price,
                "lay": lay_price,
                "back_size": back_size,
                "lay_size": lay_size,
            }
    return result


def get_match_odds(match_title: str) -> Optional[dict]:
    """
    Get match winner back/lay odds for both teams.

    Returns:
        {
            "team_a": {"name": str, "back": float, "lay": float},
            "team_b": {"name": str, "back": float, "lay": float},
            "market_id": str,
            "market_name": str,
        }
        or None if not found.
    """
    markets = _fetch_raw()
    if not markets:
        return None

    market = _find_market(markets, match_title, "match_odds")
    if not market:
        return None

    runner_odds = _extract_runner_odds(market)
    runners = list(runner_odds.items())
    if len(runners) < 2:
        return None

    # runners are in order: home team first
    ta_name, ta_odds = runners[0]
    tb_name, tb_odds = runners[1]

    return {
        "team_a": {"name": ta_name, "back": ta_odds["back"], "lay": ta_odds["lay"],
                   "back_size": ta_odds["back_size"]},
        "team_b": {"name": tb_name, "back": tb_odds["back"], "lay": tb_odds["lay"],
                   "back_size": tb_odds["back_size"]},
        "market_id": market.get("id", ""),
        "market_name": market.get("name", ""),
    }


def get_innings_total_odds(match_title: str) -> Optional[dict]:
    """
    Get over/under innings total odds (yes_price / no_price for the signal generator).

    Returns:
        {"line": float, "yes_price": float, "no_price": float, "market_name": str}
        or None if not found.
    """
    markets = _fetch_raw()
    if not markets:
        return None

    market = _find_market(markets, match_title, "innings_total")
    if not market:
        return None

    runner_odds = _extract_runner_odds(market)

    # runners: "Over X.5" and "Under X.5", or "Yes" / "No"
    line = None
    yes_price, no_price = 1.95, 1.95

    market_name = market.get("name", "")
    m = re.search(r"(\d+\.?\d*)", market_name)
    if m:
        line = float(m.group(1))

    runners = list(runner_odds.items())
    if runners:
        # First runner = Over / Yes
        yes_price = runners[0][1]["back"] or 1.95
        if len(runners) > 1:
            no_price = runners[1][1]["back"] or 1.95

    if not line:
        return None

    return {
        "line": line,
        "yes_price": yes_price,
        "no_price": no_price,
        "market_name": market_name,
    }


def get_all_live_markets() -> list:
    """Return all decoded cricket markets (for debugging / dashboard display)."""
    return _fetch_raw() or []


def odds_for_match(match_title: str, batting_team: str) -> dict:
    """
    Convenience wrapper for live_trader.py.

    Returns dict with keys usable directly in scan_all_signals():
        yes_price, no_price, batting_team_odds, bowling_team_odds
    Falls back to neutral 1.95 / 2.0 if API unavailable.
    """
    defaults = {
        "yes_price": 1.95,
        "no_price": 1.95,
        "batting_team_odds": 2.0,
        "bowling_team_odds": 2.0,
        "source": "default",
    }

    mw = get_match_odds(match_title)
    if mw:
        batting_norm = _normalize(batting_team)
        ta_norm = _normalize(mw["team_a"]["name"])
        tb_norm = _normalize(mw["team_b"]["name"])

        # Decide which runner is the batting team
        if batting_norm in ta_norm or any(w in ta_norm for w in batting_norm.split() if len(w) > 3):
            bat_back = mw["team_a"]["back"] or 2.0
            bowl_back = mw["team_b"]["back"] or 2.0
        elif batting_norm in tb_norm or any(w in tb_norm for w in batting_norm.split() if len(w) > 3):
            bat_back = mw["team_b"]["back"] or 2.0
            bowl_back = mw["team_a"]["back"] or 2.0
        else:
            bat_back, bowl_back = 2.0, 2.0

        defaults.update({
            "batting_team_odds": bat_back,
            "bowling_team_odds": bowl_back,
            "source": "lotus7book",
            "market_name": mw["market_name"],
        })

    it = get_innings_total_odds(match_title)
    if it:
        defaults.update({
            "yes_price": it["yes_price"],
            "no_price": it["no_price"],
            "innings_line_from_market": it["line"],
        })

    return defaults
