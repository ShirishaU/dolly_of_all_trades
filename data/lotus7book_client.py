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
from typing import Optional

try:
    from curl_cffi import requests as _cf_requests
    _CURL_OK = True
except ImportError:
    _cf_requests = None
    _CURL_OK = False

_BASE_URL    = os.environ.get("LOTUS7BOOK_URL", "https://lotus7book.com")
_TIMEOUT     = 8
_CACHE_TTL   = 15   # seconds
_COOKIE_FILE = os.path.join(os.path.dirname(__file__), ".lotus7book_cookies")
_CRED_FILE   = os.path.join(os.path.dirname(__file__), ".lotus7book_creds")

_cache: dict = {}        # key → (timestamp, data)
_last_login_attempt: float = 0
_LOGIN_RETRY_INTERVAL = 3600  # re-try auto-login at most once per hour


def _load_cookies() -> str:
    """Load persisted cookies: env var > cookie file > empty."""
    env = os.environ.get("LOTUS7BOOK_COOKIES", "").strip()
    if env:
        return env
    try:
        with open(_COOKIE_FILE) as f:
            return f.read().strip()
    except FileNotFoundError:
        return ""


def _load_credentials() -> tuple[str, str]:
    """Load saved credentials: env vars > creds file > empty."""
    u = os.environ.get("LOTUS7BOOK_USERNAME", "").strip()
    p = os.environ.get("LOTUS7BOOK_PASSWORD", "").strip()
    if u and p:
        return u, p
    try:
        with open(_CRED_FILE) as f:
            parts = f.read().strip().split("\n", 1)
            if len(parts) == 2:
                return parts[0].strip(), parts[1].strip()
    except FileNotFoundError:
        pass
    return "", ""


def _save_credentials(username: str, password: str) -> None:
    """Persist credentials to disk for auto-refresh."""
    try:
        with open(_CRED_FILE, "w") as f:
            f.write(f"{username}\n{password}")
        os.chmod(_CRED_FILE, 0o600)  # owner-read only
    except OSError:
        pass


def _auto_login() -> bool:
    """
    Try to log in automatically using saved credentials.
    Returns True if login succeeded and new cookies are ready.
    Throttled to once per hour to avoid hammering the server.
    """
    global _last_login_attempt
    if not _CURL_OK:
        return False
    if time.time() - _last_login_attempt < _LOGIN_RETRY_INTERVAL:
        return False

    username, password = _load_credentials()
    if not username or not password:
        return False

    _last_login_attempt = time.time()
    print("  [Lotus7Book] Cookies expired — auto-logging in...")
    result = login_with_credentials(username, password)
    if result.get("ok"):
        print("  [Lotus7Book] ✅ Auto-login successful, cookies refreshed.")
        return True
    print(f"  [Lotus7Book] ⚠️  Auto-login failed: {result.get('error', '')}")
    return False


_session_cookies: str = _load_cookies()


def set_session_cookies(cookie_str: str) -> None:
    """
    Persist cookies to disk so they survive server restarts and work for
    all users — one admin sets them once, everyone gets live odds.
    """
    global _session_cookies
    _session_cookies = cookie_str.strip()
    _cache.clear()
    try:
        with open(_COOKIE_FILE, "w") as f:
            f.write(_session_cookies)
    except OSError:
        pass   # read-only filesystem (e.g. Lambda) — in-memory only


def has_cookies() -> bool:
    return bool(_session_cookies)


def login_with_credentials(username: str, password: str) -> dict:
    """
    Log in to Lotus7Book with username + password, capture the session cookies
    and persist them automatically. No manual browser/DevTools step needed.

    Returns {"ok": True, "cookies": str} on success or {"ok": False, "error": str}.

    The cookies are stored to disk and used for all subsequent API calls.
    Call this once; cookies typically last 24h before needing a refresh.
    """
    if not _CURL_OK:
        return {"ok": False, "error": "curl_cffi not installed. Run: pip install curl-cffi"}

    login_endpoints = [
        "/api/auth/login",
        "/api/v2/login",
        "/api/login",
        "/member/login",
        "/api/user/login",
    ]
    common_headers = {
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-GB,en;q=0.9",
        "Content-Type": "application/json",
        "Origin":  _BASE_URL,
        "Referer": f"{_BASE_URL}/login",
        "sec-ch-ua": '"Chromium";v="124","Google Chrome";v="124","Not-A.Brand";v="99"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"macOS"',
    }
    payload_variants = [
        # Exact payload format observed from lotus7book.com login
        {
            "username": username,
            "password": password,
            "token": "",
            "answer": "",
            "twoFacCode": "",
            "reCaptchaToken": "",
            "reCaptchaVersion": None,
        },
        {"username": username, "password": password},
        {"loginId":  username, "password": password},
        {"userId":   username, "password": password},
        {"user":     username, "pass":     password},
    ]

    for endpoint in login_endpoints:
        for payload in payload_variants:
            try:
                r = _cf_requests.post(
                    f"{_BASE_URL}{endpoint}",
                    json=payload,
                    headers=common_headers,
                    impersonate="chrome124",
                    timeout=_TIMEOUT,
                )
                # Accept any 2xx response that looks like a login success
                if r.status_code in (200, 201):
                    try:
                        body = r.json()
                    except Exception:
                        body = {}
                    # Success signals differ across platforms — check common patterns
                    is_success = (
                        body.get("status") in ("SUCCESS", "success", True, 1, "ok", "OK")
                        or body.get("success") in (True, 1, "true")
                        or body.get("code") in (0, 200, "0", "200")
                        or "token" in body
                        or "sessionToken" in body
                        or r.cookies
                    )
                    if not is_success:
                        continue

                    # Extract cookies from response
                    cookie_parts = []
                    for name, value in r.cookies.items():
                        cookie_parts.append(f"{name}={value}")

                    # Some platforms return the token in the body — add as a header cookie too
                    for key in ("token", "sessionToken", "access_token", "authToken"):
                        if key in body:
                            cookie_parts.append(f"{key}={body[key]}")

                    if not cookie_parts:
                        # Some platforms set cookies via Set-Cookie header directly
                        raw_sc = r.headers.get("Set-Cookie", "")
                        if raw_sc:
                            cookie_parts = [raw_sc.split(";")[0]]

                    if cookie_parts:
                        cookie_str = "; ".join(cookie_parts)
                        set_session_cookies(cookie_str)
                        # Save credentials so future auto-refresh works
                        _save_credentials(username, password)
                        return {"ok": True, "cookies": cookie_str, "endpoint": endpoint}
            except Exception:
                continue

    return {
        "ok": False,
        "error": (
            "Could not log in automatically. "
            "Try the manual approach: log in via your browser, open DevTools → "
            "Application → Cookies → copy all cookies for lotus7book.com, then POST them to "
            "/api/set-lotus7-cookies as {\"cookies\": \"<paste here>\"}."
        ),
    }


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
            "Accept-Language": "en-GB,en;q=0.9",
            "Referer": f"{_BASE_URL}/exchange/cricket",
            "sec-ch-ua": '"Chromium";v="124","Google Chrome";v="124","Not-A.Brand";v="99"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"macOS"',
        }
        if _session_cookies:
            headers["Cookie"] = _session_cookies

        r = _cf_requests.get(
            url,
            headers=headers,
            impersonate="chrome124",
            timeout=_TIMEOUT,
        )
        if r.status_code != 200:
            return None

        body = r.json()
        if not body.get("success"):
            # Cookies may have expired — try auto-login once then retry
            if _auto_login():
                return _fetch_raw()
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
