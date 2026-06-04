"""
Manual playing-XI override store.

Shared between app.py (writes) and xi_scraper.py (reads).
Keeps a flat JSON file so overrides survive a server restart.

Schema:
  {
    "<match_id>": {
      "team_a_name":   "Rajasthan Royals",
      "team_a_xi":     ["Yashasvi Jaiswal", ...],      # confirmed XI (11 names)
      "team_a_impact": "Shimron Hetmyer",               # optional impact sub name
      "team_b_name":   "Mumbai Indians",
      "team_b_xi":     ["Ryan Rickelton", ...],
      "team_b_impact": null,
      "ts":            1716000000.0
    }
  }

Impact sub notes (IPL rule):
  - Each team can nominate 1 impact player from the remaining squad.
  - The sub replaces a non-batting/non-bowling player mid-match.
  - We include the impact sub's player adjustment ON TOP of the XI
    (additive, since they add to the team's effective batting depth).
"""
import json
import re
import time
from pathlib import Path

_STORE_PATH = Path(__file__).parent.parent / "database" / "manual_xi.json"

_store: dict = {}


# ── Persistence ───────────────────────────────────────────────────────────────

def load() -> None:
    global _store
    try:
        _store = json.loads(_STORE_PATH.read_text())
    except Exception:
        _store = {}


def _save() -> None:
    try:
        _STORE_PATH.write_text(json.dumps(_store, indent=2, default=str))
    except Exception:
        pass


# ── Name cleaner ─────────────────────────────────────────────────────────────

def _clean_name(raw: str) -> str:
    """Strip role markers: 'Ryan Rickelton(w)' → 'Ryan Rickelton'."""
    name = re.sub(r'\s*[\(\[].*?[\)\]]', '', raw).strip()
    name = re.sub(r'\s*[†*c]$', '', name).strip()   # wicket keeper dagger, captain *
    return name


def parse_xi_string(raw: str) -> tuple[list[str], str | None]:
    """
    Parse a comma/newline-separated list of player names.

    Handles standard XI (11 names) and XI + impact sub (12 names).
    The 12th name is treated as the impact sub and returned separately.

    Also handles:
      "Yashasvi Jaiswal, Vaibhav Sooryavanshi, Dhruv Jurel(w), Riyan Parag(c)..."
      "1. Jaiswal  2. Sooryavanshi ..."
      Names separated by newlines
      "Impact sub: Shimron Hetmyer"  ← explicit label

    Returns:
      (xi_11: list[str], impact_sub: str | None)
    """
    # Normalise separators
    raw = raw.replace('\n', ',').replace(';', ',')
    # Remove leading numbering  "1. Name" → "Name"
    raw = re.sub(r'\b\d+\.\s*', '', raw)

    # Check for explicit "impact sub: NAME" annotation anywhere in the string
    impact_explicit: str | None = None
    impact_match = re.search(r'impact\s*(?:sub|player|substitute)?\s*[:=\-]\s*([A-Za-z][A-Za-z .\']{2,28})',
                              raw, re.IGNORECASE)
    if impact_match:
        impact_explicit = _clean_name(impact_match.group(1))
        # Remove the annotation from the main string so it doesn't get parsed as a player
        raw = raw[:impact_match.start()] + raw[impact_match.end():]

    parts = [_clean_name(p) for p in raw.split(',')]
    seen = set()
    deduped = []
    for p in parts:
        if len(p) > 3 and p.lower() not in seen:
            seen.add(p.lower())
            deduped.append(p)

    if impact_explicit and impact_explicit.lower() not in seen:
        return deduped[:11], impact_explicit

    # No explicit label — if 12 names given, treat 12th as impact sub
    if len(deduped) >= 12:
        return deduped[:11], deduped[11]

    return deduped[:11], None


# ── Public API ────────────────────────────────────────────────────────────────

def set_xi(match_id: str,
           team_a_name: str, team_a_xi: list[str],
           team_b_name: str, team_b_xi: list[str],
           team_a_impact: str | None = None,
           team_b_impact: str | None = None,
           absent_players: list[str] | None = None,
           source: str = "manual") -> None:
    """Store confirmed playing XIs (and optional impact subs) for a match.

    source values:
      "manual"        — entered by user via Set XI & Re-run (never auto-overwritten)
      "scorecard_auto" — fetched from Cricbuzz scorecard; can be updated if
                         a subsequent fetch returns more players
    """
    _store[str(match_id)] = {
        "team_a_name":    team_a_name,
        "team_a_xi":      team_a_xi,
        "team_a_impact":  team_a_impact,
        "team_b_name":    team_b_name,
        "team_b_xi":      team_b_xi,
        "team_b_impact":  team_b_impact,
        "absent_players": absent_players or [],
        "source":         source,
        "ts":             time.time(),
    }
    _save()


def get_xi(match_id: str) -> dict | None:
    """Return stored XI entry for a match, or None."""
    return _store.get(str(match_id))


def clear_xi(match_id: str) -> None:
    """Remove manual override for a match (e.g. after it ends)."""
    _store.pop(str(match_id), None)
    _save()


def all_xi() -> dict:
    return dict(_store)


# Load on import
load()
