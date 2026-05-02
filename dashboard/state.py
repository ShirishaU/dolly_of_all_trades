"""
Shared state store — live_trader.py writes here, dashboard reads it.
Uses a JSON file so both processes stay in sync without a message broker.
"""
import json
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

STATE_FILE = Path(__file__).parent.parent / "database" / "live_state.json"
_lock = threading.Lock()

_DEFAULT = {
    "last_updated": None,
    "cricket_server": False,
    "live_matches": [],       # list of match dicts currently being tracked
    "signals": [],            # last 20 signals generated
    "recent_trades": [],      # last 10 trades from DB
    "hedge_lines": {},        # match_id → manually entered bookie line
    "hedge_books": {},        # match_id → serialised hedge book summary + bets
    "stats": {
        "total_trades": 0,
        "win_rate": 0.0,
        "total_pnl": 0.0,
        "sharpe": 0.0,
        "today_signals": 0,
        "today_wins": 0,
        "today_pnl": 0.0,
    },
    "ml_model": {"status": "not_trained", "r2": None},
    "active_patterns": 0,
    "poll_count": 0,
}


def _read() -> dict:
    STATE_FILE.parent.mkdir(exist_ok=True)
    if STATE_FILE.exists():
        try:
            with open(STATE_FILE) as f:
                return json.load(f)
        except Exception:
            pass
    return dict(_DEFAULT)


def _write(state: dict):
    STATE_FILE.parent.mkdir(exist_ok=True)
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, default=str)


def get() -> dict:
    with _lock:
        return _read()


def update(patch: dict):
    with _lock:
        state = _read()
        _deep_update(state, patch)
        state["last_updated"] = datetime.now().isoformat()
        _write(state)


def push_match(match_dict: dict):
    """Add or update a live match in state."""
    with _lock:
        state = _read()
        matches = state.get("live_matches", [])
        mid = match_dict.get("match_id")
        existing = [m for m in matches if m.get("match_id") != mid]
        existing.append(match_dict)
        state["live_matches"] = existing[-10:]   # keep last 10
        state["last_updated"] = datetime.now().isoformat()
        _write(state)


def push_signal(signal_dict: dict):
    """Prepend a new signal to the signals list."""
    with _lock:
        state = _read()
        signals = state.get("signals", [])
        signals.insert(0, signal_dict)
        state["signals"] = signals[:20]   # keep last 20
        state["last_updated"] = datetime.now().isoformat()
        _write(state)


def set_hedge_line(match_id: str, line: float, yes_price: float = 1.90, no_price: float = 1.90):
    """Store a manually entered bookie line for a match."""
    with _lock:
        state = _read()
        state.setdefault("hedge_lines", {})[match_id] = {
            "line": line,
            "yes_price": yes_price,
            "no_price": no_price,
            "set_at": datetime.now().isoformat(),
        }
        state["last_updated"] = datetime.now().isoformat()
        _write(state)


def get_hedge_line(match_id: str) -> dict | None:
    """Retrieve a manually entered bookie line."""
    with _lock:
        return _read().get("hedge_lines", {}).get(match_id)


def push_hedge_book(match_id: str, book_data: dict):
    """Update the serialised hedge book for a match (for dashboard display)."""
    with _lock:
        state = _read()
        state.setdefault("hedge_books", {})[match_id] = book_data
        state["last_updated"] = datetime.now().isoformat()
        _write(state)


def clear_live_matches():
    with _lock:
        state = _read()
        state["live_matches"] = []
        state["last_updated"] = datetime.now().isoformat()
        _write(state)


def _deep_update(base: dict, patch: dict):
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_update(base[k], v)
        else:
            base[k] = v
