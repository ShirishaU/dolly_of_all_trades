"""
League configuration, ERA adjustments, team mappings, and conflict windows.

Centralizes all league-specific settings used by projection_engine, build_player_stats,
and other modules. Eliminates hardcoded constants scattered across the codebase.
"""

# ─────────────────────────────────────────────────────────────────────────────
# WT20WC Conflict Window: Jun 12–Jul 5, 2026
# ─────────────────────────────────────────────────────────────────────────────
# During the Women's T20 World Cup, county players are unavailable for domestic matches.
# This window defines the dates when automatic absence adjustment applies.

WT20WC_CONFLICT_WINDOW = ("2026-06-12", "2026-07-05")


def is_wt20wc_window(match_date: str) -> bool:
    """Check if a match date falls in the WT20WC conflict window.

    Args:
        match_date: ISO format string (YYYY-MM-DD)

    Returns:
        True if date is between Jun 12 and Jul 5 2026 (inclusive)
    """
    if not match_date or not isinstance(match_date, str):
        return False
    return WT20WC_CONFLICT_WINDOW[0] <= match_date <= WT20WC_CONFLICT_WINDOW[1]


# ─────────────────────────────────────────────────────────────────────────────
# League Configuration Dictionary
# ─────────────────────────────────────────────────────────────────────────────
# Each league has baseline scoring, ERA factors, absence scales, dew settings, etc.

LEAGUE_CONFIGS = {
    "IPL": {
        "format": "T20",
        "overs": 20,
        "era_adjustment": 1.0,
        "dew_factor": "HIGH",
        "absence_batting_scale": 0.08,
        "absence_bowling_scale": 0.10,
        "knockout_format": True,
    },
    "PSL": {
        "format": "T20",
        "overs": 20,
        "era_adjustment": 0.95,
        "dew_factor": "MEDIUM",
        "absence_batting_scale": 0.07,
        "absence_bowling_scale": 0.09,
        "knockout_format": True,
    },
    "T20_BLAST": {
        "format": "T20",
        "overs": 20,
        "era_adjustment": 0.90,
        "dew_factor": "LOW",
        "absence_batting_scale": 0.05,
        "absence_bowling_scale": 0.06,
        "knockout_format": False,
    },
    "T20_MUMBAI": {
        "format": "T20",
        "overs": 20,
        "era_adjustment": 0.98,
        "dew_factor": "HIGH",
        "absence_batting_scale": 0.06,
        "absence_bowling_scale": 0.08,
        "knockout_format": False,
    },
    "MLC": {
        "format": "T20",
        "overs": 20,
        "era_adjustment": 0.92,
        "dew_factor": "MEDIUM",
        "absence_batting_scale": 0.07,
        "absence_bowling_scale": 0.08,
        "knockout_format": True,
    },
    "WT20WC": {
        "format": "T20",
        "overs": 20,
        "era_adjustment": 1.05,
        "dew_factor": "VARIES",
        "absence_batting_scale": 0.00,  # No absence in international tournament
        "absence_bowling_scale": 0.00,
        "knockout_format": True,
    },
    "WBlast": {
        "format": "T20",
        "overs": 20,
        "era_adjustment": 0.88,
        "dew_factor": "LOW",
        "absence_batting_scale": 0.06,
        "absence_bowling_scale": 0.07,
        "knockout_format": False,
        "conflict_window": WT20WC_CONFLICT_WINDOW,  # WT20WC players absent during this window
    },
}


# ─────────────────────────────────────────────────────────────────────────────
# ERA Adjustment Multipliers
# ─────────────────────────────────────────────────────────────────────────────
# Calibrated from historical data to adjust player stats across eras and conditions.
# Format: (batting_multiplier, bowling_multiplier, spin_multiplier, pace_multiplier)

ERA_ADJUSTMENT = {
    "IPL": (1.10, 0.95, 0.98, 0.92),      # Explosive batting, pace-friendly
    "PSL": (1.05, 1.00, 1.02, 0.98),      # Balanced, slightly favors pace
    "T20_BLAST": (0.95, 1.05, 1.08, 1.02), # Seam-friendly, English conditions
    "T20_MUMBAI": (1.00, 1.00, 0.95, 1.05), # Batting-friendly, spinner-weak
    "MLC": (1.02, 0.98, 1.00, 0.97),      # New league, slight uncertainty
    "WT20WC": (0.98, 1.02, 1.03, 0.99),   # Conservative, higher variance
    "WBlast": (0.92, 1.08, 1.10, 1.04),   # English seam, challenging conditions
}


# ─────────────────────────────────────────────────────────────────────────────
# Team to League Mapping
# ─────────────────────────────────────────────────────────────────────────────
# Maps team names (exact or partial match) to their league.

TEAM_TO_LEAGUE = {
    # IPL
    "Rajasthan Royals": "IPL",
    "Chennai Super Kings": "IPL",
    "Mumbai Indians": "IPL",
    "Delhi Capitals": "IPL",
    "Kolkata Knight Riders": "IPL",
    "Royal Challengers": "IPL",
    "Punjab Kings": "IPL",
    "Lucknow Super Giants": "IPL",

    # PSL
    "Karachi Kings": "PSL",
    "Lahore Qalandars": "PSL",
    "Multan Sultans": "PSL",
    "Peshawar Zalmi": "PSL",
    "Islamabad United": "PSL",
    "Quetta Gladiators": "PSL",

    # T20 Mumbai
    "Bandra Blasters": "T20_MUMBAI",
    "North Mumbai Panthers": "T20_MUMBAI",
    "Eagle Thane Strikers": "T20_MUMBAI",
    "Aakash Tigers": "T20_MUMBAI",
    "Triumph Knights": "T20_MUMBAI",
    "Cape Comorin Kings": "T20_MUMBAI",

    # MLC (USA)
    "MI New York": "MLC",
    "Washington Freedom": "MLC",
    "SF Unicorns": "MLC",
    "Texas Super Kings": "MLC",
    "Seattle Orcas": "MLC",
    "LA Knight Riders": "MLC",

    # WT20WC Women (International)
    "Australia Women": "WT20WC",
    "India Women": "WT20WC",
    "South Africa Women": "WT20WC",
    "Pakistan Women": "WT20WC",
    "Bangladesh Women": "WT20WC",
    "Netherlands Women": "WT20WC",
    "England Women": "WT20WC",
    "New Zealand Women": "WT20WC",
    "West Indies Women": "WT20WC",
    "Sri Lanka Women": "WT20WC",
    "Ireland Women": "WT20WC",
    "Scotland Women": "WT20WC",
}


# ─────────────────────────────────────────────────────────────────────────────
# WT20WC Absent Players Registry (Jun 12–Jul 5 2026)
# ─────────────────────────────────────────────────────────────────────────────
# County players unavailable for WBlast matches during WT20WC.
# Maps county codes to list of absent player names.

WT20WC_ABSENT_REGISTRY = {
    "SUR_W": ["Alyssa Heather", "Natalie Wraith"],           # Surrey Women
    "LAN_W": ["Georgia Adams"],                               # Lancashire Women
    "ECB_W": ["Sophie Ecclestone", "Ami Campbell"],          # (representative example)
    "YOR_W": ["Bess Heath"],                                 # Yorkshire Women
    "NTH_W": ["Natasha Wraith"],                             # Northamptonshire Women
    # Add more as needed based on actual squad selections
}


def get_league(team_name: str) -> str | None:
    """Get league for a team.

    Args:
        team_name: Full or partial team name

    Returns:
        League code (e.g., 'IPL', 'PSL', 'T20_MUMBAI') or None if not found
    """
    team_lower = team_name.lower()
    for team, league in TEAM_TO_LEAGUE.items():
        if team.lower() in team_lower or team_lower in team.lower():
            return league
    return None


def get_era(league: str, stat_type: str = "batting") -> float:
    """Get ERA multiplier for a league and stat type.

    Args:
        league: League code (e.g., 'IPL', 'T20_BLAST')
        stat_type: 'batting', 'bowling', 'spin', or 'pace'

    Returns:
        Float multiplier (e.g., 1.10 for explosive batting leagues)
    """
    if league not in ERA_ADJUSTMENT:
        return 1.0

    eras = ERA_ADJUSTMENT[league]
    stat_idx = {
        "batting": 0,
        "bowling": 1,
        "spin": 2,
        "pace": 3,
    }.get(stat_type, 0)

    return eras[stat_idx] if stat_idx < len(eras) else 1.0


def get_league_config(league: str) -> dict | None:
    """Get full config dict for a league."""
    return LEAGUE_CONFIGS.get(league)


def get_absent_players(county_code: str) -> list[str]:
    """Get list of players absent from a county during WT20WC window."""
    return WT20WC_ABSENT_REGISTRY.get(county_code.upper(), [])
