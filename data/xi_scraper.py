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

# Country code mapping for team names
_TEAM_COUNTRY_MAP = {
    "india": "IND", "bangladesh": "BAN", "pakistan": "PAK", "new zealand": "NZ",
    "west indies": "WI", "australia": "AUS", "england": "ENG", "south africa": "SA",
    "ireland": "IRE", "afghanistan": "AFG", "scotland": "SCO", "netherlands": "NED",
    "sri lanka": "SL", "zimbabwe": "ZIM", "thailand": "THA", "oman": "OMA",
    "namibia": "NAM", "uae": "UAE", "kenya": "KEN", "nepal": "NEP",
}

def _extract_country_from_team(team_name: str) -> str:
    """Extract country code from team name."""
    team_lower = team_name.lower().replace(" women", "").replace(" men", "").strip()
    for team_key, code in _TEAM_COUNTRY_MAP.items():
        if team_key in team_lower:
            return code
    # Fallback: take first word as country code
    words = team_lower.split()
    return words[0][:3].upper() if words else ""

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

def _bss_from_players(players: list[Player], league: str = "") -> str:
    """Derive batting strength score from a list of resolved players.

    For domestic T20 leagues (T20_MUMBAI, T20_BLAST, etc.) all players are
    T2 tier — that is the expected baseline, not a weakness. Floor BSS at
    AVERAGE for these leagues so we don't penalise every team equally.
    """
    if not players:
        return "AVERAGE"
    score = sum(_TIER_SCORE.get(p.tier, 2) for p in players if p.tier != "BOWLER")
    n     = max(1, sum(1 for p in players if p.tier != "BOWLER"))
    avg   = score / n
    raw = (
        "ELITE"    if avg >= 4.2 else
        "STRONG"   if avg >= 3.5 else
        "AVERAGE"  if avg >= 2.5 else
        "WEAK"     if avg >= 1.8 else
        "DEPLETED"
    )
    # Domestic leagues: T2 = average, not weak. Floor at AVERAGE.
    _DOMESTIC = {"T20_MUMBAI", "T20_BLAST", "THE_HUNDRED", "STATE"}
    if raw in ("WEAK", "DEPLETED") and league in _DOMESTIC:
        return "AVERAGE"
    return raw


# ---------------------------------------------------------------------------
# Name normalisation & matching
# ---------------------------------------------------------------------------
def _normalise(name: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", name.lower()).strip()


# Cache for auto-added/placeholder players (keyed by normalized name)
_auto_added_cache: dict[str, Player] = {}

def _create_placeholder_player(name: str, country: str = "") -> Player:
    """Create a minimal Player object for auto-added/unknown players."""
    player = Player(
        player_id=_normalise(name).replace(" ", "_"),
        name=name,
        country=country or "Unknown",
        role="BOWLER",
        tier="T2",
        t20_sr=100.0,
        batting_adj=0,
        batting_sr_trigger=0,
        batting_cut_no_sr=0,
        over_trigger=999,
        bowling_adj=0,
        absence_batting_adj=0,
        absence_bowling_adj=0,
        absence_prob_adj=0,
        teams=[],
        flags=["AUTO_ADDED"],
        notes="Auto-added unknown player"
    )
    # Cache it for future lookups
    _auto_added_cache[_normalise(name)] = player
    return player

def _match_player(raw_name: str) -> Optional[Player]:
    """Fuzzy-match a scraped name against PLAYER_DATABASE, with fallback to auto-added cache."""
    # Strip "TeamName: " or "TeamName - " prefixes that appear in some
    # scorecard / paste formats (e.g. "Hampshire: James Vince").
    if ":" in raw_name:
        raw_name = raw_name.split(":", 1)[1].strip()
    elif " - " in raw_name:
        raw_name = raw_name.split(" - ", 1)[1].strip()
    norm = _normalise(raw_name)

    # Check auto-added cache first (recent discoveries)
    if norm in _auto_added_cache:
        return _auto_added_cache[norm]

    # 1. Exact key match in PLAYER_DATABASE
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


def _match_player_with_stage(raw_name: str) -> tuple[Optional[Player], int]:
    """
    Fuzzy-match a player name and return both the player and the matching stage.

    Stages:
    - 1: Exact key match (highest confidence)
    - 2: Full name match
    - 3: Last-name + first-initial heuristic (lower confidence)
    - 4: Surname only, if unique (lowest confidence)
    - 0: No match (fuzzy matching failed)

    Returns: (Player object or None, stage number)
    """
    # Strip prefixes
    if ":" in raw_name:
        raw_name = raw_name.split(":", 1)[1].strip()
    elif " - " in raw_name:
        raw_name = raw_name.split(" - ", 1)[1].strip()
    norm = _normalise(raw_name)

    # Check auto-added cache (treat as stage 1 since it's cached)
    if norm in _auto_added_cache:
        return _auto_added_cache[norm], 1

    # Stage 1: Exact key match
    key = norm.replace(" ", "_")
    if key in PLAYER_DATABASE:
        return PLAYER_DATABASE[key], 1

    # Stage 2: Full name match
    for p in PLAYER_DATABASE.values():
        if _normalise(p.name) == norm:
            return p, 2

    # Stage 3: Last-name + first-initial heuristic
    parts = norm.split()
    if len(parts) >= 2:
        last = parts[-1]
        for p in PLAYER_DATABASE.values():
            pparts = _normalise(p.name).split()
            if pparts and pparts[-1] == last:
                if parts[0][0] == pparts[0][0]:
                    return p, 3

    # Stage 4: Surname only (if unique)
    if len(parts) == 1 or (len(parts) >= 2 and len(parts[0]) <= 2):
        last = parts[-1]
        hits = [p for p in PLAYER_DATABASE.values()
                if _normalise(p.name).split()[-1] == last]
        if len(hits) == 1:
            return hits[0], 4

    # No match
    return None, 0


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

    # Additional patterns for names that might be in different HTML structures
    # Look for names in divs, spans, or other elements
    names.extend(re.findall(r'>([A-Z][a-zA-Z]+ [A-Z][a-z][a-z]+)<', html))  # Firstname Lastname in any tag
    names.extend(re.findall(r'"playerName"[^:]*:\s*"([A-Z][a-zA-Z][^"]*)"', html))  # playerName in JSON

    # Filter and deduplicate — reject JS identifiers and HTML artefacts
    _JS_JUNK = {
        "RenderLeaderBoardAds", "KWordsScript", "CTNonLoggedIn", "BlankStateCard",
        "MatchSquadsContainer", "TaboolaAdUnit", "TaboolaAdProvider", "CbScreenNameEvent",
        "About Us", "Privacy Notice", "Terms of Service",
        # Cricket UI elements and headers
        "Points Table", "Bowling Allrounder", "Batting Allrounder", "Head Coach",
        "Bowling Coach", "Fielding Coach", "Batting Coach", "More Videos",
        "Navbharat Times", "Full Commentary", "Browse", "Stats",
    }

    def _is_likely_player_name(name: str) -> bool:
        """Check if string looks like a cricket player name."""
        # Common UI/non-player words found in Cricbuzz HTML
        _NON_PLAYER_WORDS = {
            "live", "scores", "now", "updates", "commentary", "videos",
            "team", "cup", "league", "series", "tournament", "match",
            "test", "women", "men", "county", "domestic", "international",
            "browsing", "leicestershire", "yorkshire", "surrey", "essex",
            "kent", "middlesex", "worcestershire", "hampshire", "viking",
            "history", "ratings", "upcoming", "recent", "photos", "stats",
            "schedule", "fixtures", "results", "table", "standings",
        }

        # Must have at least one space (first + last name)
        if ' ' not in name:
            return False
        # Should be 2-4 words max (First, Middle?, Last, Suffix?)
        words = name.split()
        if len(words) > 4:
            return False

        # Check if contains non-player words
        name_lower = name.lower()
        if any(word in name_lower for word in _NON_PLAYER_WORDS):
            return False

        # Each word should start with capital (except particles like "de", "van", "O'", etc)
        for word in words:
            if not word or word[0].islower() and word not in ("de", "van", "von", "la", "le"):
                if not re.match(r"^[A-Z][a-z]+$|^O'[A-Z]|^Mc[A-Z]", word):
                    return False
        # Should not be all uppercase (acronyms are artifacts)
        if name.isupper():
            return False
        # Should not contain numbers
        if any(c.isdigit() for c in name):
            return False
        return True

    seen: set[str] = set()
    unique = []
    for n in names:
        n = n.strip()
        if not n or len(n) <= 4 or n in seen or n in _JS_JUNK:
            continue
        # Reject camelCase JS identifiers (no space, mixes lower+uppercase)
        if ' ' not in n and re.search(r'[a-z][A-Z]', n):
            continue
        # Reject strings with code characters
        if any(c in n for c in ('<', '>', '{', '}', '(', ')', '=', ';', '/', '_')):
            continue
        # Reject if doesn't look like a player name
        if not _is_likely_player_name(n):
            continue
        seen.add(n)
        unique.append(n)

    # Split between two teams. Cricbuzz lists team A then team B, but the
    # exact midpoint is unreliable when JS scraping adds noise tokens.
    # Heuristic: find the natural gap by looking for a run of >=3 consecutive
    # names that match PLAYER_DATABASE — the split falls between the two clusters.
    # Fall back to equal split if clustering fails.
    def _find_split(names: list) -> int:
        """Find the index where team A ends and team B begins."""
        n = len(names)
        if n < 4:
            return n // 2
        # Score each candidate split point: prefer splits where both halves
        # have a reasonable number of matched players
        best_split = n // 2
        best_score = -1
        for i in range(max(3, n // 3), min(n - 3, (2 * n) // 3) + 1):
            a_hits = sum(1 for nm in names[:i] if _match_player(nm))
            b_hits = sum(1 for nm in names[i:] if _match_player(nm))
            # Prefer split where both halves have the most combined hits
            # and are roughly balanced (within 4 players of each other)
            balance = 1.0 - abs(i - n // 2) / (n // 2 + 1)
            score = (a_hits + b_hits) * balance
            if score > best_score:
                best_score = score
                best_split = i
        return best_split

    mid = _find_split(unique)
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
    league: str = "",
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
            # Bug fix: require ALL significant words to match, not just any one.
            # "any" match caused "mi cape town" to match "cape cobras" via "cape".
            _bat_sig_words = [w for w in bat_lower.split() if len(w) >= 3]
            _a_lo = a_name.lower()
            _match_a = (all(w in _a_lo for w in _bat_sig_words) if _bat_sig_words
                        else bat_lower in _a_lo)
            if _match_a:
                raw_bat, raw_bowl = manual["team_a_xi"], manual["team_b_xi"]
                impact_bat_name  = manual.get("team_a_impact")
                impact_bowl_name = manual.get("team_b_impact")
            else:
                raw_bat, raw_bowl = manual["team_b_xi"], manual["team_a_xi"]
                impact_bat_name  = manual.get("team_b_impact")
                impact_bowl_name = manual.get("team_a_impact")
            bat_players  = []
            for name in raw_bat:
                p = _match_player(name)
                if p:
                    bat_players.append(p)
                else:
                    bat_players.append(_create_placeholder_player(name, _extract_country_from_team(batting_team)))
            bowl_players = []
            for name in raw_bowl:
                p = _match_player(name)
                if p:
                    bowl_players.append(p)
                else:
                    bowl_players.append(_create_placeholder_player(name, _extract_country_from_team(bowling_team)))
            return {
                "batting_xi":        bat_players,
                "bowling_xi":        bowl_players,
                "batting_bss":       _bss_from_players(bat_players, league=league),
                "raw_bat_names":     raw_bat,
                "raw_bowl_names":    raw_bowl,
                "batting_impact_sub":  impact_bat_name or "",
                "bowling_impact_sub":  impact_bowl_name or "",
                "source":            "manual_override",
                "ts":                manual.get("ts", time.time()),
            }
    except Exception:
        pass

    # Include batting_team in cache key: _attach_projection (post-toss) and
    # _compute_conviction (pre-toss, team_a as batting) call with different batting_team
    # values. Without this, one caller's cached result returns wrong batting_xi/bowling_xi
    # to the other — XI assignments are silently swapped.
    cache_key = f"{match_id}::{batting_team.lower()[:6]}"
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

        # Accept squad page if we got some players for both teams (>=5 each)
        # Don't require exactly 11 — Cricbuzz HTML parsing may extract incomplete lists
        # especially for women's cricket or less-popular teams
        if len(a_names) >= 5 and len(b_names) >= 5:
            # Assign to batting/bowling team by checking team name keywords.
            # Bug fix: slug words like "ham","sus","mi" are all <=3 chars so the
            # old `len(w) > 3` guard always failed, silently swapping teams.
            # Now check full team name words against the slug (any length >= 2).
            slug_lo = slug.lower()
            bat_words = [w for w in bat_lower.split() if len(w) >= 2]
            if any(w in slug_lo for w in bat_words[:2]):
                raw_bat, raw_bowl = a_names, b_names
            else:
                raw_bat, raw_bowl = b_names, a_names
            source = "squad_page"

            # Auto-add missing players from online sources
            auto_added_players = {}
            try:
                from data.player_auto_discovery import auto_add_missing_players
                import logging
                missing_bat = [n for n in raw_bat if not _match_player(n)]
                missing_bowl = [n for n in raw_bowl if not _match_player(n)]

                if missing_bat:
                    result_bat = auto_add_missing_players(
                        player_names=missing_bat,
                        team=batting_team,
                        league=league,
                        team_country=_extract_country_from_team(batting_team)
                    )
                    added = result_bat.get("added", 0)
                    failed = result_bat.get("failed", 0)
                    if added > 0 or failed > 0:
                        logging.info(f"Auto-discovery batting: {added} added, {failed} failed for {batting_team}")
                    # Track ALL missing players as auto-added (use placeholders even if DB write failed)
                    for pname in missing_bat:
                        auto_added_players[pname] = True

                if missing_bowl:
                    result_bowl = auto_add_missing_players(
                        player_names=missing_bowl,
                        team=bowling_team,
                        league=league,
                        team_country=_extract_country_from_team(bowling_team)
                    )
                    added = result_bowl.get("added", 0)
                    failed = result_bowl.get("failed", 0)
                    if added > 0 or failed > 0:
                        logging.info(f"Auto-discovery bowling: {added} added, {failed} failed for {bowling_team}")
                    # Track ALL missing players as auto-added (use placeholders even if DB write failed)
                    for pname in missing_bowl:
                        auto_added_players[pname] = True
            except Exception as e:
                import logging
                logging.debug(f"Auto-add players failed: {e}")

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
        elif name in auto_added_players:
            # Use placeholder for recently auto-added players
            bat_players.append(_create_placeholder_player(name))
    for name in raw_bowl[:11]:
        p = _match_player(name)
        if p:
            bowl_players.append(p)
        elif name in auto_added_players:
            # Use placeholder for recently auto-added players
            bowl_players.append(_create_placeholder_player(name))

    batting_bss = _bss_from_players(bat_players, league=league)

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

    # ── Auto-save to xi_store when we have a clean scraped result ─────────
    # scorecard_page only — it has the confirmed playing XI (exactly 11 per team).
    # squad_page lists the FULL squad (15-22 players) not the XI, so auto-saving
    # it would store wrong players. Only save scorecard once match is live.
    _auto_save_sources = {"scorecard_page"}

    def _looks_like_player(name: str) -> bool:
        """Reject JS identifiers, script tags, and other HTML/code artefacts."""
        import re as _re_n
        if len(name) < 3 or len(name) > 40:
            return False
        if any(c in name for c in ('<', '>', '{', '}', '(', ')', '=', ';', '/')):
            return False
        # JS camelCase identifiers have no spaces and mix lower+uppercase runs
        if ' ' not in name and _re_n.search(r'[a-z][A-Z]', name):
            return False
        # Must contain at least one letter
        if not _re_n.search(r'[A-Za-z]', name):
            return False
        return True

    _clean_bat  = [n for n in raw_bat  if _looks_like_player(n)]
    _clean_bowl = [n for n in raw_bowl if _looks_like_player(n)]

    if source in _auto_save_sources and len(_clean_bat) >= 8 and len(_clean_bowl) >= 8:
        try:
            from data.xi_store import get_xi as _get_xi_s, set_xi as _set_xi_s
            _existing_s = _get_xi_s(match_id)
            _existing_source = (_existing_s or {}).get("source", "")
            _existing_total  = len((_existing_s or {}).get("team_a_xi", [])) + len((_existing_s or {}).get("team_b_xi", []))
            _new_total = len(raw_bat) + len(raw_bowl)
            # Only save if no XI exists yet — never overwrite any existing entry
            _new_total = len(_clean_bat) + len(_clean_bowl)
            if not _existing_s:
                _set_xi_s(match_id,
                          batting_team, _clean_bat[:11],
                          bowling_team, _clean_bowl[:11],
                          source="scorecard_auto")
        except Exception:
            pass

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