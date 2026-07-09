"""
Live news + injury signal monitor for in-play T20 matches.

Scans Cricbuzz commentary pages for injury/absence patterns. This
replaces the fully-manual player-flag workflow with automated detection:

  1. _fetch_commentary_pages() (already in cricbuzz_scraper) is called
     once per match to pull the raw commText stream.
  2. Regex patterns match injury, absence, doubtful, and substitution
     phrases — the same vocabulary used in Cricbuzz's own reporting.
  3. A player name is extracted from the surrounding 60-character window
     using a simple capitalized-token heuristic.
  4. Per-match dedup: the same alert never fires twice in a session.

Usage in live_trader.py:
    from data.news_monitor import scan_match_for_alerts, InjuryAlert
    alerts = scan_match_for_alerts(info.match_id, info.update_text)
    for a in alerts:
        print(f"  [NEWS] {a}")

Social/Twitter signal ingestion is NOT implemented: the X API requires
a paid tier.  Cricbuzz commentary is the primary live source for
structured cricket news; it reliably carries injury announcements,
substitute notifications, and toss/XI changes ahead of social media.
"""
import re
import time
from dataclasses import dataclass
from typing import Optional

# ── Injury/absence keyword patterns ──────────────────────────────────────────
# Patterns are matched case-insensitively against raw commentary text.
# Each tuple: (regex_pattern, alert_type, severity)
_PATTERNS: list[tuple] = [
    # Confirmed absences
    (r"ruled\s+out",                    "ABSENT",       "HIGH"),
    (r"not\s+(?:available|playing|fit)", "ABSENT",       "HIGH"),
    (r"withdrawn|withdrew",             "ABSENT",       "HIGH"),
    (r"unable\s+to\s+(?:bat|bowl|field|play)", "ABSENT","HIGH"),
    # Injuries (often followed by body part)
    (r"injur(?:ed|y|ies)",              "INJURY",       "HIGH"),
    (r"concussion",                     "INJURY",       "HIGH"),
    (r"fractur(?:ed|e)",               "INJURY",       "HIGH"),
    (r"hamstring|shoulder\s+strain|knee\s+injury|ankle\s+injury|thigh\s+strain|quad\s+injury|groin\s+strain", "INJURY", "HIGH"),
    # Doubtful / fitness concerns
    (r"doubtful|fitness\s+test|fitness\s+concern|fitness\s+scare", "DOUBTFUL", "MEDIUM"),
    (r"to\s+be\s+assessed|assessed\s+later|scan\s+(?:result|on\s+his)", "DOUBTFUL", "MEDIUM"),
    # Player substitution signals
    (r"(?:comes?\s+in\s+for|replaces?|in\s+place\s+of)",  "SUBSTITUTION", "MEDIUM"),
    (r"impact\s+(?:sub|player|substitute)",                "IMPACT_SUB",   "LOW"),
    # Retirement / retired hurt
    (r"retired\s+hurt|retires?\s+hurt",  "RETIRED_HURT", "HIGH"),
]

# Pre-compile all patterns
_COMPILED: list[tuple] = [
    (re.compile(pat, re.IGNORECASE), atype, sev)
    for pat, atype, sev in _PATTERNS
]

# Named entity: multi-word first (handles "Hardik Pandya", "T Natarajan")
# then single-word fallback (handles "Dhoni", "Buttler", "Stokes")
_NAME_RE      = re.compile(r"\b(?:[A-Z][a-zA-Z']{1,}\s+){1,3}[A-Z][a-zA-Z']{1,}\b")
_SINGLENAME_RE = re.compile(r"\b[A-Z][a-z]{3,}\b")   # ≥4 chars to skip "The/His/Her"

# Per-match alert dedup: match_id → set of (alert_type, snippet_hash)
_seen: dict[str, set] = {}

# Commentary fetch cache: match_id → (ts, texts_list)
_commentary_cache: dict[str, tuple] = {}
_COMMENTARY_TTL = 120   # re-fetch at most once per 2 minutes


@dataclass
class InjuryAlert:
    player_name: str        # best-guess player name (may be empty if not found)
    alert_type:  str        # INJURY | ABSENT | DOUBTFUL | SUBSTITUTION | IMPACT_SUB | RETIRED_HURT
    severity:    str        # HIGH | MEDIUM | LOW
    snippet:     str        # raw text window around the keyword
    source:      str        # "commentary" | "update_text"

    def __str__(self) -> str:
        name = self.player_name or "(player unknown)"
        return f"[{self.severity}] {self.alert_type} — {name}: \"{self.snippet}\""


def _extract_player_name(text: str, keyword_pos: int) -> str:
    """
    Look for a capitalized-name sequence in the 80-char window around the keyword.
    Returns the closest match, preferring text BEFORE the keyword (the subject).
    """
    window_start = max(0, keyword_pos - 60)
    window_end   = min(len(text), keyword_pos + 60)
    window       = text[window_start:window_end]

    names = _NAME_RE.findall(window)
    if not names:
        # Fallback: single capitalized word (Dhoni, Buttler, Stokes, etc.)
        names = _SINGLENAME_RE.findall(window)
    if not names:
        return ""
    # Prefer the name closest to the keyword
    best, best_dist = "", 9999
    kw_centre = keyword_pos - window_start
    for name in names:
        pos = window.find(name)
        dist = abs(pos - kw_centre)
        if dist < best_dist:
            best, best_dist = name, dist
    return best.strip()


def _scan_texts(
    match_id: str,
    texts: list[str],
    source: str,
) -> list[InjuryAlert]:
    """Scan a list of text strings and return new (unseen) InjuryAlert objects."""
    seen_set = _seen.setdefault(match_id, set())
    alerts   = []

    for text in texts:
        line_id = hash(text[:80])   # one alert per (player, source-line)
        for pattern, atype, severity in _COMPILED:
            for m in pattern.finditer(text):
                # 80-char snippet around match
                s = max(0, m.start() - 30)
                e = min(len(text), m.end() + 50)
                snippet = text[s:e].replace("\n", " ").strip()

                player    = _extract_player_name(text, m.start())
                dedup_key = (player.lower()[:20], line_id)
                if dedup_key in seen_set:
                    continue
                seen_set.add(dedup_key)

                alerts.append(InjuryAlert(
                    player_name = player,
                    alert_type  = atype,
                    severity    = severity,
                    snippet     = snippet,
                    source      = source,
                ))

    return alerts


def _get_commentary(match_id: str) -> list[str]:
    """Fetch (cached) commentary commText strings for this match."""
    cached = _commentary_cache.get(match_id)
    if cached and (time.time() - cached[0]) < _COMMENTARY_TTL:
        return cached[1]

    try:
        from data.cricbuzz_scraper import _fetch_commentary_pages
        texts = _fetch_commentary_pages(match_id, max_pages=4)
    except Exception:
        texts = []

    _commentary_cache[match_id] = (time.time(), texts)
    return texts


def scan_match_for_alerts(
    match_id:    str,
    update_text: str = "",
) -> list[InjuryAlert]:
    """
    Scan Cricbuzz commentary + the current update_text for injury/absence signals.

    Returns only NEW alerts not previously seen for this match_id.
    Results are sorted HIGH → MEDIUM → LOW severity.
    """
    alerts: list[InjuryAlert] = []

    # 1. Commentary pages (injury announcements, substitute notifications)
    texts = _get_commentary(match_id)
    if texts:
        alerts.extend(_scan_texts(match_id, texts, source="commentary"))

    # 2. Live update_text from the current poll
    if update_text:
        alerts.extend(_scan_texts(match_id, [update_text], source="update_text"))

    # Sort HIGH first
    _order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    alerts.sort(key=lambda a: _order.get(a.severity, 3))
    return alerts


def clear_match_cache(match_id: str) -> None:
    """Remove cached commentary and seen alerts for a finished match."""
    _commentary_cache.pop(match_id, None)
    _seen.pop(match_id, None)
