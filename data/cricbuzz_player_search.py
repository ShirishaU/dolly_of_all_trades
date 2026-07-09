"""
Real Cricbuzz player-stats fetch, by profile URL.

Cricbuzz's player-search endpoints are blocked for non-browser requests
(confirmed: /match-api/cricketer/search returns 403 regardless of query
params or headers; every guessed /api/... search variant 404s). There is
no working "search by name" path. But /profiles/{id}/{slug} pages ARE
fetchable directly when the full path is already known — and that path is
exactly what data/xi_scraper.py's playing-XI scraper already sees in
scorecard HTML, since player names there are hyperlinked to their own
profile page. It was being discarded before reaching this module; see
xi_scraper.py's regex changes for where it's now captured instead.

So this module's job is narrow and honest about its own limit: given a
known profile URL, pull real T20 career stats. It cannot look a player up
by name alone.
"""
import re
import time
from typing import Dict, Optional

from data.cricbuzz_scraper import BASE, _fetch_html

# Short-lived HTML cache so back-to-back calls for the same profile URL
# (fetch_cricbuzz_player_stats + fetch_cricbuzz_player_style on the same
# discovery event) share one HTTP request instead of making two.
_PAGE_CACHE: Dict[str, tuple] = {}  # {url: (html_str, timestamp)}
_PAGE_CACHE_TTL = 60  # seconds — long enough to cover a single discovery event


def _fetch_html_cached(url: str) -> str:
    now = time.time()
    # Evict expired entries on every call to prevent unbounded growth.
    # Player discovery is rare, so this dict stays tiny in practice, but
    # a long-running server should never hold stale 100KB+ pages forever.
    for k in list(_PAGE_CACHE.keys()):
        if now - _PAGE_CACHE[k][1] >= _PAGE_CACHE_TTL:
            del _PAGE_CACHE[k]
    hit = _PAGE_CACHE.get(url)
    if hit:
        return hit[0]
    html = _fetch_html(url)
    _PAGE_CACHE[url] = (html, now)
    return html


def _extract_row(section: str, label: str) -> Optional[list]:
    """Find a career-summary row by its label, return its data-column
    values in header order (e.g. [Test, ODI, T20, IPL])."""
    idx = section.find(f">{label}</td>")
    if idx == -1:
        return None
    vals = re.findall(r"<td[^>]*>\s*([^<]*?)\s*</td>", section[idx:idx + 3000])
    return vals or None


def fetch_cricbuzz_player_stats(
    player_name: str,
    league: str,
    profile_url: Optional[str] = None,
) -> Optional[Dict]:
    """
    Fetch real T20 career stats from a Cricbuzz profile page.

    profile_url must be the full relative path (e.g. "/profiles/8733/virat-kohli")
    — fetching by numeric ID alone 404s, Cricbuzz requires the slug too.

    Returns None for any genuine failure (no URL supplied, page didn't load,
    player has no published T20 column, or no genuine batting record) — the
    caller falls back to placeholder stats in every one of these cases, same
    as if this function didn't exist. This is the difference from before:
    when a real URL is available, real numbers are used; when it isn't,
    behavior is unchanged from the placeholder-only path.
    """
    if not profile_url:
        return None
    try:
        html = _fetch_html_cached(f"{BASE}{profile_url}")
    except Exception:
        return None
    if not html or "Batting Career Summary" not in html:
        return None

    section_start = html.find("Batting Career Summary")
    bowl_start = html.find("Bowling Career Summary", section_start)
    section_end = bowl_start if bowl_start != -1 else section_start + 6000
    section = html[section_start:section_end]
    thead = html[section_start:section_start + 1000]

    # Column set varies by player (a non-IPL player has no IPL column at
    # all, shifting indices) — read the header row rather than assuming
    # "T20 is always column 2".
    headers = re.findall(r"<th[^>]*>([A-Za-z0-9]*)</th>", thead)
    if "T20" not in headers:
        return None  # no T20 stats published for this player — honest miss
    t20_idx = headers.index("T20") - 1  # -1: first <th> is the blank label column

    def _t20_val(label: str) -> Optional[str]:
        vals = _extract_row(section, label)
        if not vals or t20_idx >= len(vals):
            return None
        return vals[t20_idx]

    try:
        innings = int(_t20_val("Innings") or 0)
        runs = int(_t20_val("Runs") or 0)
        balls = int(_t20_val("Balls") or 0)
        not_out = int(_t20_val("Not Out") or 0)
        avg_raw = _t20_val("Average")
        sr_raw = _t20_val("SR")
        avg = float(avg_raw) if avg_raw and avg_raw not in ("-", "") else (
            runs / max(1, innings - not_out)
        )
        sr = float(sr_raw) if sr_raw and sr_raw not in ("-", "") else (
            runs / max(1, balls) * 100
        )
    except (TypeError, ValueError):
        return None

    if innings == 0 or runs == 0:
        return None  # no genuine T20 batting record (e.g. specialist bowler)

    return {
        "team": "Unknown",
        "league": league,
        "bat_innings": innings,
        "runs": runs,
        "balls": balls,
        "outs": max(0, innings - not_out),
        "avg": round(avg, 2),
        "sr": round(sr, 2),
        "source": "cricbuzz_profile",
    }


def _normalize_bat_style(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    lo = raw.lower()
    if "left" in lo:
        return "LHB"
    if "right" in lo:
        return "RHB"
    return None


def _normalize_bowl_style(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    lo = raw.lower()
    is_left = "left" in lo
    arm = "LA" if is_left else ("RA" if "right" in lo else "")
    is_pace = any(w in lo for w in ("fast", "medium", "seam", "swing"))
    # "slow" means spin in cricket context; "slow medium" has "medium" so pace wins below
    is_spin = any(w in lo for w in ("spin", "orthodox", "unorthodox", "break", "leg", "off", "googly", "chinaman", "wrist", "slow"))
    if is_pace:
        return f"pace_{arm}" if arm else "pace"
    if is_spin:
        return f"spin_{arm}" if arm else "spin"
    return None


def fetch_cricbuzz_player_style(
    player_name: str,
    profile_url: Optional[str] = None,
) -> Optional[Dict]:
    """Fetch batting/bowling style from a Cricbuzz profile page.

    Parses the same page already fetched for stats — no extra HTTP request
    if the caller fetches HTML themselves.  Returns a dict with keys
    "bat_style" (RHB/LHB) and "bowl_style" (pace_RA, spin_LA, etc.) or
    None for unrecognised/missing.  Returns None entirely if the page can't
    be reached or no style info is found.
    """
    if not profile_url:
        return None
    try:
        html = _fetch_html_cached(f"{BASE}{profile_url}")
    except Exception:
        return None
    if not html:
        return None

    def _extract_info(label: str) -> Optional[str]:
        idx = html.find(label)
        if idx == -1:
            return None
        after = html[idx + len(label): idx + len(label) + 600]
        m = re.search(r"<div[^>]*cb-col-60[^>]*>\s*([^<]+?)\s*</div>", after)
        return m.group(1).strip() if m else None

    bat_raw  = _extract_info("Batting Style")
    bowl_raw = _extract_info("Bowling Style")

    bat_style  = _normalize_bat_style(bat_raw)
    bowl_style = _normalize_bowl_style(bowl_raw)

    if bat_style is None and bowl_style is None:
        return None

    return {
        "bat_style": bat_style,
        "bowl_style": bowl_style,
        "source": "cricbuzz_profile",
    }
