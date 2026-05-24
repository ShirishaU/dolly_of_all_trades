"""
Manual playing-XI override store.

Shared between app.py (writes) and xi_scraper.py (reads).
Keeps a flat JSON file so overrides survive a server restart.

Schema:
  {
    "<match_id>": {
      "team_a_name": "Rajasthan Royals",
      "team_a_xi":   ["Yashasvi Jaiswal", "Vaibhav Sooryavanshi", ...],
      "team_b_name": "Mumbai Indians",
      "team_b_xi":   ["Ryan Rickelton", "Naman Dhir", ...],
      "ts":          1716000000.0
    }
  }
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


def parse_xi_string(raw: str) -> list[str]:
    """
    Parse a comma-separated XI string as pasted from a scorecard or
    toss announcement.

    Handles:
      "Yashasvi Jaiswal, Vaibhav Sooryavanshi, Dhruv Jurel(w), Riyan Parag(c)..."
      "1. Jaiswal  2. Sooryavanshi ..."
      Names separated by newlines
    """
    # Normalise separators
    raw = raw.replace('\n', ',').replace(';', ',')
    # Remove leading numbering  "1. Name" → "Name"
    raw = re.sub(r'\b\d+\.\s*', '', raw)
    parts = [_clean_name(p) for p in raw.split(',')]
    seen = set()
    deduped = []
    for p in parts:
        if len(p) > 3 and p.lower() not in seen:
            seen.add(p.lower())
            deduped.append(p)
    return deduped


# ── Public API ────────────────────────────────────────────────────────────────

def set_xi(match_id: str,
           team_a_name: str, team_a_xi: list[str],
           team_b_name: str, team_b_xi: list[str]) -> None:
    """Store confirmed playing XIs for a match."""
    _store[str(match_id)] = {
        "team_a_name": team_a_name,
        "team_a_xi":   team_a_xi,
        "team_b_name": team_b_name,
        "team_b_xi":   team_b_xi,
        "ts":          time.time(),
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
