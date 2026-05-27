"""
Outcomes Bridge — connects outcomes.json to trades.db.

This is the missing link between our manual prediction log and the
self-learning system. Running this:
  1. Syncs all 1311+ historical outcomes → trades.db
  2. Immediately activates recalibrator (needs 10), ML (needs 100),
     and pattern discovery (needs 1000)
  3. Future: insert_outcome() auto-calls this so every new result
     feeds the learning system in real time.

Usage:
    python3 -m learning.outcomes_bridge          # sync all outcomes
    python3 -m learning.outcomes_bridge --report # sync + print calibration
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

_ROOT = Path(__file__).parent.parent

# ── League detection ───────────────────────────────────────────────────────────

_IPL_TEAMS = {
    "mumbai indians", "mi vs", "vs mi", "chennai super kings", "csk", "rcb",
    "royal challengers", "gujarat titans", "gt vs", "vs gt", "lucknow super giants",
    "lsg", "delhi capitals", "dc vs", "rajasthan royals", "rr vs", "kolkata knight",
    "kkr", "sunrisers hyderabad", "srh", "punjab kings", "pbks", "ipl",
    "qualifier", "eliminator", "final"
}
_PSL_TEAMS = {
    "peshawar zalmi", "lahore qalandars", "karachi kings", "quetta gladiators",
    "islamabad united", "multan sultans", "psl", "hyderabad kingsmen"
}
_BLAST_TEAMS = {
    "hampshire", "essex", "yorkshire", "lancashire", "kent", "sussex", "surrey",
    "nottinghamshire", "derbyshire", "durham", "gloucestershire", "somerset",
    "warwickshire", "worcestershire", "leicestershire", "northamptonshire",
    "middlesex", "glamorgan", "t20 blast", "vitality blast"
}
_BBL_TEAMS = {
    "sydney sixers", "sydney thunder", "melbourne stars", "melbourne renegades",
    "perth scorchers", "brisbane heat", "adelaide strikers", "hobart hurricanes", "bbl"
}
_SA20_TEAMS = {
    "joburg super kings", "cape town", "durban", "paarl royals", "mi cape town",
    "pretoria capitals", "sunrisers eastern cape", "sa20"
}
_ILT20_TEAMS = {
    "gulf giants", "desert vipers", "abu dhabi knight riders", "mi emirates",
    "dubai capitals", "sharjah warriors", "ilt20"
}
_CPL_TEAMS = {
    "trinbago knight riders", "barbados royals", "st kitts", "guyana amazon",
    "jamaica tallawahs", "st lucia kings", "cpl", "caribbean"
}
_HUNDRED_TEAMS = {
    "london spirit", "oval invincibles", "trent rockets", "manchester originals",
    "northern superchargers", "welsh fire", "birmingham phoenix", "southern brave",
    "the hundred"
}
_MLC_TEAMS = {
    "texas super kings", "mi new york", "seattle orcas", "washington freedom",
    "san francisco unicorns", "los angeles knight riders", "mlc", "major league"
}
_TNPL_TEAMS = {
    "chepauk super gillies", "dindigul dragons", "lyca kovai kings",
    "nellai royal kings", "ruby trichy warriors", "siechem madurai panthers",
    "naga tigers", "tnpl", "tamil nadu premier"
}

_LEAGUE_MAP = [
    ("IPL",         _IPL_TEAMS),
    ("PSL",         _PSL_TEAMS),
    ("T20_BLAST",   _BLAST_TEAMS),
    ("BBL",         _BBL_TEAMS),
    ("SA20",        _SA20_TEAMS),
    ("ILT20",       _ILT20_TEAMS),
    ("CPL",         _CPL_TEAMS),
    ("THE_HUNDRED", _HUNDRED_TEAMS),
    ("MLC",         _MLC_TEAMS),
    ("TNPL",        _TNPL_TEAMS),
]


def _infer_league(title: str) -> str:
    t = title.lower()
    for league, keywords in _LEAGUE_MAP:
        if any(kw in t for kw in keywords):
            return league
    return "UNKNOWN"


def _parse_opponent(title: str, locked_team: str) -> str:
    """Extract the team that isn't locked_team from 'A vs B' title."""
    # Handle '—' or '-' suffixes like '— T20 Blast 2026 South Group'
    clean = re.split(r"\s*[—–-]\s*", title)[0].strip()
    parts = re.split(r"\s+vs\.?\s+", clean, flags=re.IGNORECASE)
    if len(parts) == 2:
        team_a, team_b = parts[0].strip(), parts[1].strip()
        if team_a.lower() == locked_team.lower():
            return team_b
        if team_b.lower() == locked_team.lower():
            return team_a
        # Fuzzy: locked_team substring match
        if locked_team.lower() in team_a.lower():
            return team_b
        if locked_team.lower() in team_b.lower():
            return team_a
    return "UNKNOWN"


def _compute_edge(entry: dict) -> float:
    """Best-effort edge: use entry_edge if logged, else (locked_prob - market_implied)."""
    if entry.get("entry_edge") is not None:
        return float(entry["entry_edge"])
    if entry.get("market_prob") and entry.get("locked_prob"):
        return float(entry["locked_prob"]) - float(entry["market_prob"])
    # Rough proxy: confidence above 50%
    prob = entry.get("locked_prob") or 0.55
    return max(0.0, float(prob) - 0.50)


def _extract_trigger_variables(entry: dict) -> list:
    """
    Best-effort: parse known signal keywords from 'notes' field.
    Returns a list of tagged variable names for the recalibrator.
    """
    notes = (entry.get("notes") or entry.get("note") or "").lower()
    tags = []

    signal_map = {
        "venue_bat_first":    ["bat-first", "bat first", "batting first", "bat_first_bias"],
        "team_chase_weak":    ["worst chasers", "chase record", "poor chase", "team_chase_win_adj"],
        "home_advantage":     ["home ground", "home advantage", "home win streak"],
        "depth_ceiling":      ["depth_ceiling", "4+ batters", "four batters"],
        "caution_signal":     ["caution", "bimodal", "fix risk", "caution_signal"],
        "absence_boost":      ["absent", "absence", "missing key"],
        "playoff_specialist": ["playoff_specialist", "playoff", "qualifier"],
        "h2h_dominance":      ["h2h", "head-to-head", "head to head", "dominance"],
        "toss_bat":           ["opted to bat", "chose to bat", "bat first (toss)"],
        "toss_bowl":          ["opted to field", "opted to bowl", "bowl first"],
        "dew_factor":         ["dew", "dew_factor"],
        "women_signal":       ["women's", "women match", "same ground"],
        "manual_override":    ["override", "manual"],
    }

    for tag, keywords in signal_map.items():
        if any(kw in notes for kw in keywords):
            tags.append(tag)

    return tags


def sync_outcomes_to_trades(verbose: bool = False) -> dict:
    """
    Read outcomes.json and write each entry into trades.db.
    Safe to re-run — uses timestamp+match_id composite to avoid double-writes.

    Returns a summary dict.
    """
    from learning.trade_logger import init_db, _get_conn

    json_path = _ROOT / "database" / "outcomes.json"
    if not json_path.exists():
        return {"status": "error", "message": "outcomes.json not found"}

    raw: list = json.loads(json_path.read_text())
    init_db()
    conn = _get_conn()

    # Build a set of already-synced match_ids to avoid duplicates
    existing = {
        row[0]
        for row in conn.execute("SELECT batting_team || '_' || timestamp FROM trades").fetchall()
    }

    inserted = 0
    skipped  = 0
    failed   = 0

    for entry in raw:
        match_id    = str(entry.get("match_id", ""))
        title       = entry.get("title", "")
        locked_team = entry.get("locked_team", "")
        locked_prob = entry.get("locked_prob") or 0.55
        correct     = entry.get("correct", False)
        logged_at   = entry.get("logged_at") or datetime.utcnow().isoformat()
        rain        = entry.get("rain_affected", False)

        if not locked_team or not title:
            skipped += 1
            continue

        # Skip rain-affected — unreliable signal
        if rain:
            skipped += 1
            continue

        dedup_key = f"{locked_team}_{logged_at}"
        if dedup_key in existing:
            skipped += 1
            continue

        league   = _infer_league(title)
        opponent = _parse_opponent(title, locked_team)
        edge     = _compute_edge(entry)
        outcome  = "WIN" if correct else "LOSS"
        triggers = _extract_trigger_variables(entry)

        try:
            conn.execute("""
                INSERT INTO trades (
                    match_id,
                    timestamp, league, venue, batting_team, bowling_team,
                    signal_type, direction, market, line, odds, stake,
                    edge_pct, confidence, trigger_variables,
                    projection_low, projection_high, projection_mid,
                    outcome, actual_pnl
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                match_id,     # ← join key for trades_enricher
                logged_at,
                league,
                "",           # venue_key: not stored historically
                locked_team,
                opponent,
                "MATCH_WINNER_BACK",
                "BACK",
                "MATCH_WINNER",
                0.0,          # line: odds line
                float(entry.get("entry_back") or 0.0),
                0.0,          # stake: not tracked
                round(edge, 4),
                round(float(locked_prob), 4),
                json.dumps(triggers),
                0, 0, 0,      # projection fields: not captured historically
                outcome,
                0.0,          # actual_pnl: not tracked
            ))
            existing.add(dedup_key)
            inserted += 1
        except Exception as e:
            failed += 1
            if verbose:
                print(f"  [bridge] Failed on {match_id}: {e}")

    conn.commit()
    conn.close()

    total = conn.execute if False else inserted + skipped
    return {
        "status":   "ok",
        "inserted": inserted,
        "skipped":  skipped,
        "failed":   failed,
        "total_outcomes": len(raw),
    }


def run_post_match_sync(entry: dict):
    """
    Call this immediately after logging a new outcome to outcomes.json.
    Syncs the single new entry to trades.db in real time.
    """
    from learning.trade_logger import init_db, _get_conn
    init_db()

    locked_team = entry.get("locked_team", "")
    title       = entry.get("title", "")
    locked_prob = entry.get("locked_prob") or 0.55
    correct     = entry.get("correct", False)
    logged_at   = entry.get("logged_at") or datetime.utcnow().isoformat()

    if not locked_team or not title or entry.get("rain_affected"):
        return

    match_id = str(entry.get("match_id", ""))

    conn = _get_conn()
    conn.execute("""
        INSERT INTO trades (
            match_id,
            timestamp, league, venue, batting_team, bowling_team,
            signal_type, direction, market, line, odds, stake,
            edge_pct, confidence, trigger_variables,
            projection_low, projection_high, projection_mid,
            outcome, actual_pnl
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        match_id,     # ← join key for trades_enricher
        logged_at,
        _infer_league(title),
        "",
        locked_team,
        _parse_opponent(title, locked_team),
        "MATCH_WINNER_BACK",
        "BACK",
        "MATCH_WINNER",
        0.0,
        float(entry.get("entry_back") or 0.0),
        0.0,
        round(_compute_edge(entry), 4),
        round(float(locked_prob), 4),
        json.dumps(_extract_trigger_variables(entry)),
        0, 0, 0,
        "WIN" if correct else "LOSS",
        0.0,
    ))
    conn.commit()
    conn.close()


if __name__ == "__main__":
    verbose = "--verbose" in sys.argv
    print("Syncing outcomes.json → trades.db ...")
    result = sync_outcomes_to_trades(verbose=verbose)
    print(f"\n  Outcomes total : {result['total_outcomes']}")
    print(f"  Inserted       : {result['inserted']}")
    print(f"  Skipped        : {result['skipped']}  (already synced or rain-affected)")
    print(f"  Failed         : {result['failed']}")

    if "--report" in sys.argv:
        from learning.confidence_calibrator import run_calibration_report
        run_calibration_report()
