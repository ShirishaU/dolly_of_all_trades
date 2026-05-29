"""
Playing XI scraper — fetches announced lineups from Cricbuzz match pages.

Tries two sources in order:
  1. /cricket-match-squads/{id}/{slug}  — pre-match squad/XI announcement page
  2. /live-cricket-scorecard/{id}/{slug} — in-play scorecard (has batted/bowling XI)

Returns batting_xi, bowling_xi lists that feed directly into MatchData.
Also auto-computes a team BSS rating from the detected star players.

Cache TTL: 5 min for pre-match (XI can change), 60 s once match is live.
"""
import re
import json
import ssl
import time
import urllib.request
from typing import Optional

from data.players import PLAYER_DATABASE, get_player, Player

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
}
BASE    = "https://www.cricbuzz.com"
TIMEOUT = 8

_ssl_ctx = ssl.create_default_context()
_ssl_ctx.check_hostname = False
_ssl_ctx.verify_mode    = ssl.CERT_NONE

# Cache: match_id → {"bat_xi": [...], "bowl_xi": [...], "bss": str, "ts": float}
_xi_cache: dict = {}
_TTL_PREMATCH = 300   # 5 min — XI can change pre-toss
_TTL_LIVE     = 60    # 1 min — refresh if something unexpected

# ---------------------------------------------------------------------------
# Tier weights for BSS auto-computation
# ---------------------------------------------------------------------------
_TIER_SCORE = {
    "T1_EXPLOSIVE": 5,
    "T1_POWER":     4,
    "T2":           2,
    "BOWLER":       1,   # bowler in batting XI = weak spot
    "KEEPER":       2,
}

def _bss_from_players(players: list[Player]) -> str:
    """Derive batting strength score from a list of resolved players."""
    if not players:
        return "AVERAGE"
    score = sum(_TIER_SCORE.get(p.tier, 2) for p in players if p.tier != "BOWLER")
    n     = max(1, sum(1 for p in players if p.tier != "BOWLER"))
    avg   = score / n
    if avg >= 4.2:  return "ELITE"
    if avg >= 3.5:  return "STRONG"
    if avg >= 2.5:  return "AVERAGE"
    if avg >= 1.8:  return "WEAK"
    return "DEPLETED"


# ---------------------------------------------------------------------------
# Name normalisation & matching
# ---------------------------------------------------------------------------
def _normalise(name: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", name.lower()).strip()


def _match_player(raw_name: str) -> Optional[Player]:
    """Fuzzy-match a scraped name against PLAYER_DATABASE."""
    # Strip "TeamName: " or "TeamName - " prefixes that appear in some
    # scorecard / paste formats (e.g. "Hampshire: James Vince").
    if ":" in raw_name:
        raw_name = raw_name.split(":", 1)[1].strip()
    elif " - " in raw_name:
        raw_name = raw_name.split(" - ", 1)[1].strip()
    norm = _normalise(raw_name)
    # 1. Exact key match
    key = norm.replace(" ", "_")
    if key in PLAYER_DATABASE:
        return PLAYER_DATABASE[key]
    # 2. Full name match
    for p in PLAYER_DATABASE.values():
        if _normalise(p.name) == norm:
            return p
    # 3. Last-name + first-initial heuristic  (e.g. "V Kohli" → "virat_kohli")
    parts = norm.split()
    if len(parts) >= 2:
        last = parts[-1]
        for p in PLAYER_DATABASE.values():
            pparts = _normalise(p.name).split()
            if pparts and pparts[-1] == last:
                # First initial check
                if parts[0][0] == pparts[0][0]:
                    return p
    # 4. Surname only (accept if unique)
    if len(parts) == 1 or (len(parts) >= 2 and len(parts[0]) <= 2):
        last = parts[-1]
        hits = [p for p in PLAYER_DATABASE.values()
                if _normalise(p.name).split()[-1] == last]
        if len(hits) == 1:
            return hits[0]
    return None


# ---------------------------------------------------------------------------
# HTML fetching
# ---------------------------------------------------------------------------
def _fetch(url: str) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=_ssl_ctx) as r:
        return r.read().decode("utf-8", errors="ignore")


# ---------------------------------------------------------------------------
# Parsers
# ---------------------------------------------------------------------------
def _parse_squad_page(html: str) -> tuple[list[str], list[str]]:
    """
    Parse /cricket-match-squads page.
    Cricbuzz embeds squad data in Next.js payloads AND in visible HTML spans.
    Returns (team_a_players, team_b_players) as raw name lists.
    """
    names: list[str] = []

    # --- Next.js JSON payloads ---
    pushes = re.findall(
        r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', html
    )
    for raw in pushes:
        try:
            decoded = raw.encode().decode("unicode_escape")
        except Exception:
            decoded = raw
        # Look for player name patterns in embedded JSON
        found = re.findall(r'"(?:name|fullName|playerName)"\s*:\s*"([A-Z][a-zA-Z .\']{3,30})"', decoded)
        names.extend(found)

    # --- Visible HTML: player name spans ---
    html_names = re.findall(
        r'<a[^>]*href="/profiles/\d+/[^"]*"[^>]*>\s*([A-Z][a-zA-Z .\']{3,28})\s*</a>',
        html
    )
    names.extend(html_names)

    # Also try simpler span pattern
    names.extend(re.findall(r'class="[^"]*cb-col[^"]*"[^>]*>\s*([A-Z][a-zA-Z]{2,} [A-Z][a-zA-Z]{2,}[a-zA-Z .\']*)\s*<', html))

    # Deduplicate while preserving order
    seen: set[str] = set()
    unique = []
    for n in names:
        n = n.strip()
        if n and n not in seen and len(n) > 4:
            seen.add(n)
            unique.append(n)

    # Split roughly in half between two teams (Cricbuzz lists team A then team B)
    mid = len(unique) // 2
    return unique[:mid], unique[mid:]


def _parse_scorecard_page(html: str) -> tuple[list[str], list[str]]:
    """
    Parse /live-cricket-scorecard page.
    Returns (batting_xi_names, bowling_xi_names) from the scorecard tables.
    Batting XI = all batsmen listed in the first innings table.
    Bowling XI = all bowlers listed in the second/bowling table.
    """
    bat_names: list[str] = []
    bowl_names: list[str] = []

    # Batsmen rows: usually anchored with a href to profiles
    bat_hits = re.findall(
        r'href="/profiles/\d+/[^"]*"[^>]*>\s*([A-Z][a-zA-Z .\'-]{3,28})\s*</a>',
        html
    )
    bat_names.extend(bat_hits)

    # Bowler rows from bowling figures table
    # Pattern: bowler name in first column of bowling table
    bowl_section = re.search(r'Bowling.*?(?=Batting|Fall of|$)', html, re.DOTALL | re.IGNORECASE)
    if bowl_section:
        bowl_hits = re.findall(
            r'href="/profiles/\d+/[^"]*"[^>]*>\s*([A-Z][a-zA-Z .\'-]{3,28})\s*</a>',
            bowl_section.group(0)
        )
        bowl_names.extend(bowl_hits)

    # Deduplicate
    seen: set[str] = set()
    bat_clean: list[str] = []
    for n in bat_names:
        n = n.strip()
        if n and n not in seen:
            seen.add(n)
            bat_clean.append(n)

    bowl_clean: list[str] = []
    for n in bowl_names:
        n = n.strip()
        if n and n not in seen:
            seen.add(n)
            bowl_clean.append(n)

    return bat_clean, bowl_clean


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def get_playing_xi(
    match_id: str,
    slug: str,
    batting_team: str,
    bowling_team: str,
    is_live: bool = False,
) -> dict:
    """
    Return dict with:
      batting_xi   – list of matched Player objects for batting team
      bowling_xi   – list of matched Player objects for bowling team
      batting_bss  – BSS string ("ELITE" / "STRONG" / "AVERAGE" / "WEAK" / "DEPLETED")
      raw_bat_names – raw scraped names (for debug / logging)
      raw_bowl_names
      source       – which page was used

    Priority order:
      1. Manual override (set via /api/set-xi) — always wins
      2. Cache
      3. Cricbuzz squad page HTML
      4. Cricbuzz live scorecard HTML
      5. Local squad JSON database (full squad, not XI)
    """
    # ── 1. Manual override — always takes priority ────────────────────────
    try:
        from data.xi_store import get_xi as _get_manual
        manual = _get_manual(match_id)
        if manual:
            bat_lower = batting_team.lower()
            a_name = manual.get("team_a_name", "")
            if any(w in a_name.lower() for w in bat_lower.split() if len(w) >= 3):
                raw_bat, raw_bowl = manual["team_a_xi"], manual["team_b_xi"]
                impact_bat_name  = manual.get("team_a_impact")
                impact_bowl_name = manual.get("team_b_impact")
            else:
                raw_bat, raw_bowl = manual["team_b_xi"], manual["team_a_xi"]
                impact_bat_name  = manual.get("team_b_impact")
                impact_bowl_name = manual.get("team_a_impact")
            bat_players  = [p for name in raw_bat  if (p := _match_player(name))]
            bowl_players = [p for name in raw_bowl if (p := _match_player(name))]
            return {
                "batting_xi":        bat_players,
                "bowling_xi":        bowl_players,
                "batting_bss":       _bss_from_players(bat_players),
                "raw_bat_names":     raw_bat,
                "raw_bowl_names":    raw_bowl,
                "batting_impact_sub":  impact_bat_name or "",
                "bowling_impact_sub":  impact_bowl_name or "",
                "source":            "manual_override",
                "ts":                manual.get("ts", time.time()),
            }
    except Exception:
        pass

    cache_key = match_id
    ttl = _TTL_LIVE if is_live else _TTL_PREMATCH
    cached = _xi_cache.get(cache_key)
    if cached and (time.time() - cached["ts"]) < ttl:
        return cached

    bat_lower  = batting_team.lower()
    bowl_lower = bowling_team.lower()

    raw_bat: list[str]  = []
    raw_bowl: list[str] = []
    source = "none"

    # --- Try squad page first (pre-toss / squad announcement) ---
    try:
        squad_url = f"{BASE}/cricket-match-squads/{match_id}/{slug}"
        html = _fetch(squad_url)
        a_names, b_names = _parse_squad_page(html)
        if a_names or b_names:
            # Assign to batting/bowling team by checking team name keywords
            if any(w in bat_lower for w in slug.split("-")[:3] if len(w) > 3):
                raw_bat, raw_bowl = a_names, b_names
            else:
                raw_bat, raw_bowl = b_names, a_names
            source = "squad_page"
    except Exception:
        pass

    # --- Fallback: scorecard page (live or completed) ---
    if not raw_bat:
        try:
            sc_url = f"{BASE}/live-cricket-scorecard/{match_id}/{slug}"
            html   = _fetch(sc_url)
            raw_bat, raw_bowl = _parse_scorecard_page(html)
            source = "scorecard_page"
        except Exception:
            pass

    # --- Fallback: local 2026 squad database ---
    if not raw_bat:
        try:
            from data.squad_loader import get_squad
            bat_sq  = get_squad(batting_team)
            bowl_sq = get_squad(bowling_team)
            if bat_sq or bowl_sq:
                raw_bat  = bat_sq[:15]
                raw_bowl = bowl_sq[:15]
                source   = "local_squad_db"
        except Exception:
            pass

    # --- Match raw names → Player objects ---
    bat_players:  list[Player] = []
    bowl_players: list[Player] = []
    for name in raw_bat[:11]:
        p = _match_player(name)
        if p:
            bat_players.append(p)
    for name in raw_bowl[:11]:
        p = _match_player(name)
        if p:
            bowl_players.append(p)

    batting_bss = _bss_from_players(bat_players)

    result = {
        "batting_xi":        bat_players,
        "bowling_xi":        bowl_players,
        "batting_bss":       batting_bss,
        "raw_bat_names":     raw_bat[:11],
        "raw_bowl_names":    raw_bowl[:11],
        "batting_impact_sub":  "",   # scraped sources don't announce impact sub pre-match
        "bowling_impact_sub":  "",
        "source":            source,
        "ts":                time.time(),
    }
    _xi_cache[cache_key] = result
    return result


def get_absent_players(
    match_id: str,
    slug: str,
    full_squad: list[str],
    actual_xi: list[str],
) -> list[str]:
    """
    Given a known full squad and actual playing XI, return absent players.
    Used to detect late scratches (injury replacements, rests).
    """
    xi_norm = {_normalise(n) for n in actual_xi}
    absent  = []
    for name in full_squad:
        if _normalise(name) not in xi_norm:
            p = _match_player(name)
            if p and (p.absence_batting_adj != 0 or p.absence_bowling_adj != 0):
                absent.append(name)
    return absent
