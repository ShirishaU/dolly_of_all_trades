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

# Cache: "{match_id}::{batting_team_prefix}" → {"bat_xi": [...], "bowl_xi": [...], "bss": str, "ts": float}
_xi_cache: dict = {}
_TTL_PREMATCH = 300   # 5 min — XI can change pre-toss
_TTL_LIVE     = 60    # 1 min — refresh if something unexpected


def clear_xi_cache(match_id) -> None:
    """Purge every cached entry for a match, regardless of which batting_team
    prefix it was keyed under. Cache keys are "{match_id}::{batting_team_prefix}",
    not bare match_id — callers must not pop(match_id) directly, that's a no-op.
    """
    match_id = str(match_id)
    prefix = f"{match_id}::"
    for k in [k for k in _xi_cache if k == match_id or k.startswith(prefix)]:
        _xi_cache.pop(k, None)

# ---------------------------------------------------------------------------
# Tier weights for BSS auto-computation
# ---------------------------------------------------------------------------
_TIER_SCORE = {
    "T1_EXPLOSIVE": 5,
    "T1_POWER":     4,
    "T2":           2,
    "T3":           1.5,  # below-average batter (build_dynamic_ratings.py) —
                           # was falling through to the T2 default (2),
                           # scoring a below-average batter as average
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
    # Bowlers ARE counted (at their low BOWLER score) rather than excluded —
    # a bowler-heavy batting XI should drag the average down, not be ignored.
    score = sum(_TIER_SCORE.get(p.tier, 2) for p in players)
    n     = max(1, len(players))
    avg   = score / n
    raw = (
        "ELITE"    if avg >= 4.2 else
        "STRONG"   if avg >= 3.5 else
        "AVERAGE"  if avg >= 2.5 else
        "WEAK"     if avg >= 1.8 else
        "DEPLETED"
    )
    # Domestic leagues: T2 = average, not weak. Floor at AVERAGE.
    # KPL added: config.py's LEAGUE_REGISTRY shows it's structurally
    # identical to its MPPL/TG20 neighbors already in this set (same
    # needs_slug_fallback, cricbuzz_schedule_league_id=None,
    # has_cricsheet_history=False) — it was inconsistently left out here,
    # penalising KPL team-strength inputs that its peer leagues are
    # correctly floored against.
    _DOMESTIC = {"T20_MUMBAI", "T20_BLAST", "THE_HUNDRED", "STATE", "TG20", "MPPL", "KPL"}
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
    #    Only commit when the match is unique — two different real players
    #    sharing both a surname AND a first initial (e.g. two different
    #    "R Sharma"s) would otherwise resolve to whichever happens to be
    #    first in PLAYER_DATABASE's iteration order, not necessarily the
    #    player who's actually playing.
    parts = norm.split()
    if len(parts) >= 2:
        last = parts[-1]
        hits3 = []
        for p in PLAYER_DATABASE.values():
            pparts = _normalise(p.name).split()
            if pparts and pparts[-1] == last and parts[0][0] == pparts[0][0]:
                hits3.append(p)
        if len(hits3) == 1:
            return hits3[0]
    # 4. Surname only (accept if unique)
    if len(parts) == 1 or (len(parts) >= 2 and len(parts[0]) <= 2):
        last = parts[-1]
        hits = [p for p in PLAYER_DATABASE.values()
                if (pp := _normalise(p.name).split()) and pp[-1] == last]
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


def _extract_profile_urls(html: str) -> dict[str, str]:
    """name -> full Cricbuzz profile URL ("/profiles/8733/virat-kohli"), for
    every player whose name is hyperlinked in this page.

    Separate from _parse_squad_page/_parse_scorecard_page on purpose — those
    two return plain name lists consumed by several callers, and changing
    their return shape would mean touching every one of those call sites.
    This is purely additive: same HTML, a second pass, used only where a
    real Cricbuzz profile lookup is wanted (see auto_add_missing_players
    call site below). A name missing from this dict (auto-complete/JSON
    embedded names, not all of which are hyperlinked) just means no real
    fetch is attempted for that one — same as before this existed.
    """
    return {
        name.strip(): url
        for url, name in re.findall(
            r'href="(/profiles/\d+/[^"]*)"[^>]*>\s*([A-Z][a-zA-Z .\'-]{3,28})\s*</a>',
            html,
        )
    }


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
            # Match-state and venue text that matches the "Firstname Lastname"
            # shape (two capitalised words) and was confirmed leaking into
            # auto-discovery as if it were a player name — e.g. "Innings
            # Break", "Clifton Park Ground" — both passed every check here
            # (has a space, <=4 words, no digits, each word capitalised).
            "innings", "break", "over", "overs", "ground", "stadium", "oval",
            "park", "field", "drinks", "interval", "lunch", "tea", "rain",
            "delay", "review", "decision", "umpire", "referee", "toss",
            "won", "elected", "bat", "bowl", "first", "second", "powerplay",
        }

        # Must have at least one space (first + last name)
        if ' ' not in name:
            return False
        # Should be 2-4 words max (First, Middle?, Last, Suffix?)
        words = name.split()
        if len(words) > 4:
            return False

        # Check if any individual word matches a known non-player word.
        # Word-exact, not substring: substring matching here would reject
        # real players whose name happens to CONTAIN a denylist word — e.g.
        # "over" as a substring would reject Jamie Overton, "park" would
        # reject Matt Parkinson, "bat"/"bowl" would reject Gareth Batty or
        # any -bowler surname. Exact word match avoids that while still
        # catching "Innings Break" (both words match exactly) and "Clifton
        # Park Ground" ("ground" matches exactly).
        name_words_lower = {w.lower() for w in words}
        if name_words_lower & _NON_PLAYER_WORDS:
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
    auto_added_players: dict = {}  # populated inside squad-page block; defined here to prevent NameError on fallback paths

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
            bat_words  = [w for w in bat_lower.split()  if len(w) >= 2]
            bowl_words = [w for w in bowl_lower.split() if len(w) >= 2]
            bat_in_slug  = any(w in slug_lo for w in bat_words[:2])
            bowl_in_slug = any(w in slug_lo for w in bowl_words[:2])
            if bat_in_slug and not bowl_in_slug:
                raw_bat, raw_bowl = a_names, b_names
                source = "squad_page"
            elif bowl_in_slug and not bat_in_slug:
                raw_bat, raw_bowl = b_names, a_names
                source = "squad_page"
            elif bat_in_slug and bowl_in_slug:
                # Both teams' words appear in the slug (e.g. generic/short words) —
                # can't disambiguate from the slug alone, but at least one side
                # matched, so keep the original default rather than aborting.
                raw_bat, raw_bowl = a_names, b_names
                source = "squad_page"
            # else: NEITHER team's name words appear in the slug at all — the
            # keyword check has zero signal here (abbreviation, alternate
            # spelling, etc.). Don't guess a swap with no evidence; leave
            # raw_bat empty so the scorecard-page fallback below (a different,
            # independent signal) gets tried instead of committing to a coin flip.

            # Auto-add missing players from online sources
            auto_added_players = {}
            try:
                from data.player_auto_discovery import auto_add_missing_players
                import logging
                missing_bat = [n for n in raw_bat if not _match_player(n)]
                missing_bowl = [n for n in raw_bowl if not _match_player(n)]

                # Real Cricbuzz profile URLs for any missing players whose
                # name is hyperlinked on this same squad page — lets
                # auto_add_missing_players fetch genuine career stats
                # instead of falling straight to placeholder defaults.
                profile_urls = _extract_profile_urls(html) if missing_bat or missing_bowl else {}

                if missing_bat:
                    result_bat = auto_add_missing_players(
                        player_names=missing_bat,
                        team=batting_team,
                        league=league,
                        team_country=_extract_country_from_team(batting_team),
                        profile_urls=profile_urls,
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
                        team_country=_extract_country_from_team(bowling_team),
                        profile_urls=profile_urls,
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
    # scorecard_page has the confirmed playing XI (exactly 11 per team) —
    # always safe to save. squad_page lists the FULL squad (15-22 players)
    # pre-match, not the confirmed XI, so auto-saving a squad_page result in
    # general risks storing wrong players — EXCEPT once the match is
    # actually live: by then Cricbuzz's squad page itself typically reflects
    # the announced lineup rather than the wider squad, so a near-complete
    # (>=10 a side) squad_page result while live is trustworthy too. Without
    # this, a match whose XI only ever resolved via squad_page (never
    # scorecard_page) ran a perfectly good, complete prediction the whole
    # game, but xi_store — and therefore the dashboard's "Playing XI
    # entered" readiness check and "no confirmed XI" banner — never found
    # out, staying stuck on "pending" indefinitely (confirmed real,
    # 2026-07-29: GAG vs KRL, LPL, locked call KRL 54.9% already live and
    # tracking correctly at over 4.6, yet still showing "fetch XI to see
    # call").
    _auto_save_sources = {"scorecard_page"}
    _squad_live_confident = (
        is_live and source == "squad_page"
        and len(raw_bat) >= 10 and len(raw_bowl) >= 10
    )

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

    if (source in _auto_save_sources or _squad_live_confident) and len(_clean_bat) >= 8 and len(_clean_bowl) >= 8:
        try:
            from data.xi_store import get_xi as _get_xi_s, set_xi as _set_xi_s
            _existing_s = _get_xi_s(match_id)
            # Only save if no XI exists yet — never overwrite any existing entry
            if not _existing_s:
                _set_xi_s(match_id,
                          batting_team, _clean_bat[:11],
                          bowling_team, _clean_bowl[:11],
                          source="scorecard_auto" if source == "scorecard_page" else "squad_page_live")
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


def scrape_xi_from_cricbuzz(match_id: int) -> dict:
    """
    Compatibility shim: scrape playing XI from Cricbuzz live-scores page HTML.
    Returns {"success": bool, "team_a": str, "xi_a": list, "team_b": str, "xi_b": list}.
    Used as a fallback in the background worker when commentary parsing fails.
    """
    url = f"{BASE}/live-cricket-scores/{match_id}/"
    try:
        html = _fetch(url)
        team1_match = re.search(
            r'"team1":\{"id":\d+,"name":"([^"]+)"[^}]*"playerDetails":\[(.*?)\]',
            html, re.DOTALL
        )
        team2_match = re.search(
            r'"team2":\{"id":\d+,"name":"([^"]+)"[^}]*"playerDetails":\[(.*?)\]',
            html, re.DOTALL
        )
        if not (team1_match and team2_match):
            return {"success": False, "error": "Could not find team data in page"}

        def _extract_players(json_str: str) -> list[str]:
            players = re.findall(r'"name":"([^"]+)"', json_str)
            players = [re.sub(r'\s*\([^)]*\)', '', p).strip() for p in players if p.strip()]
            return players[:11]

        t1_name, t1_xi = team1_match.group(1), _extract_players(team1_match.group(2))
        t2_name, t2_xi = team2_match.group(1), _extract_players(team2_match.group(2))

        if len(t1_xi) < 11 or len(t2_xi) < 11:
            return {"success": False, "error": f"Incomplete XI: {t1_name}={len(t1_xi)}, {t2_name}={len(t2_xi)}"}

        return {"success": True, "team_a": t1_name, "xi_a": t1_xi, "team_b": t2_name, "xi_b": t2_xi}
    except Exception as e:
        return {"success": False, "error": str(e)}