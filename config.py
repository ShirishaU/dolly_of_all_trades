from dataclasses import dataclass, field
from typing import Dict

# ── Era adjustment — accounts for modern T20 scoring being higher than
#    historical venue averages. Derived from backtest bias (+34 runs, Apr 2026).
#    Applied per-league; update after every 20+ match backtest run.
ERA_ADJUSTMENT: Dict[str, int] = {
    # Residual bias after full venue recalibration from 1284-match dataset (Apr 2026).
    # Updated May 2026 from 800-match backtest post-weather-fix: ERA += round(observed_bias).
    # Prior values had weather-bug masking effect (live cloud-cover was suppressing projections
    # during backtest, making leagues look calibrated when they weren't). Now corrected.
    # Formula: new_ERA = old_ERA + round(observed_bias). Rerun after every 100+ match backtest.
    "IPL":         13,   # bias +13.1 (was 0, but weather-bug was masking gap; IPL 2026 avg ~189)
    "PSL":          2,   # bias +2.5 — small, bump to 2
    "T20_BLAST":    5,   # bias +1.5 with ERA=4 → bump to 5
    "THE_HUNDRED": -5,   # bias -12.8 with ERA=8 → 8-13=-5 (100-ball format scoring lower than modelled)
    "CPL":         17,   # bias +21.4 with ERA=-4 → -4+21=17 (Caribbean scoring inflated)
    "ILT20":       12,   # bias +12.0 with ERA=0 → UAE flat tracks underestimated
    "SA20":         3,   # bias +2.7 — small, bump to 3
    "BBL":          9,   # bias +10.5 with ERA=-2 → -2+11=9 (Aus scoring higher than historical)
    "MLC":          5,   # bias -3.3 with ERA=8 → 8-3=5 (USA pitches corrected)
    "UNKNOWN":      0,
}

# ── League identifiers ────────────────────────────────────────────────────────
LEAGUES = [
    "IPL", "PSL", "T20_BLAST", "THE_HUNDRED", "CPL",
    "ILT20", "SA20", "BBL", "MLC", "LPL", "TNPL", "STATE",
]

# ── Minimum edge % to generate a signal (per league) ─────────────────────────
EDGE_THRESHOLDS: Dict[str, float] = {
    "IPL":         0.06,
    "PSL":         0.12,
    "T20_BLAST":   0.15,
    "THE_HUNDRED": 0.12,
    "CPL":         0.15,
    "ILT20":       0.15,
    "SA20":        0.12,
    "BBL":         0.10,
    "MLC":         0.20,
    "LPL":         0.15,
    "TNPL":        0.25,
    "STATE":       0.30,
}

# ── Market efficiency label per league ────────────────────────────────────────
MARKET_EFFICIENCY: Dict[str, str] = {
    "IPL":         "HIGH",
    "PSL":         "LOW",
    "T20_BLAST":   "LOW_MEDIUM",
    "THE_HUNDRED": "LOW",
    "CPL":         "VERY_LOW",
    "ILT20":       "VERY_LOW",
    "SA20":        "LOW",
    "BBL":         "MEDIUM",
    "MLC":         "ZERO",
    "TNPL":        "ZERO",
    "STATE":       "ZERO",
}

# ── Format multiplier — The Hundred is 100 balls, others are 120 ──────────────
FORMAT_MULTIPLIER: Dict[str, float] = {
    "THE_HUNDRED": 0.833,  # 100 balls / 120 balls — scale venue avg down to 100-ball format
}

# ── Dew factor map (impact on chasing probability) ───────────────────────────
DEW_CHASE_BOOST: Dict[str, float] = {
    "HIGH":   0.08,   # +8% probability boost for chasing team
    "MEDIUM": 0.04,
    "LOW":    0.00,
    "NONE":   0.00,
}

# ── BSS (Batting Strength Score) adjustments to base projection ───────────────
BSS_ADJUSTMENT: Dict[str, int] = {
    "ELITE":    +12,
    "STRONG":   +6,
    "AVERAGE":   0,
    "WEAK":     -6,
    "DEPLETED": -12,
}

# ── Home advantage by league (fallback when team-specific data unavailable) ───
# NOTE: TEAM_HOME_EDGE below takes precedence over these values.
# IPL overall home win rate is 50.4% ≈ neutral; BBL has the strongest real effect.
HOME_ADVANTAGE: Dict[str, float] = {
    "IPL":         0.02,   # 50.4% vs 50.6% neutral — near zero (revised Apr 2026 backtest)
    "PSL":         0.00,   # Behind closed doors 2026
    "PSL_PLAYOFF": 0.03,
    "T20_BLAST":   0.04,
    "CPL":         0.06,
    "ILT20":       0.02,
    "SA20":        0.04,
    "BBL":         0.07,   # 57.1% home win rate — strongest league effect
    "MLC":         0.01,
    "THE_HUNDRED": 0.03,
}

# ── Team-venue specific win rates — derived from IPL 212-match backtest ──────
# Only included where n >= 6 games at the venue (noisy below that).
# Format: {venue_key: {team_keyword: {bat: win_pct, chs: win_pct}}}
# Use when team is batting first (bat) or chasing (chs) at a specific venue.
# These are applied as a small Bayesian-adjusted tweak ON TOP of venue + home signals.
TEAM_VENUE_WIN_RATE: Dict[str, Dict[str, Dict[str, float]]] = {
    "narendra_modi": {
        "gujarat titans": {"bat": 0.75, "chs": 0.33},  # 9/12 bat, 3/9 chs — GT fortress
    },
    "wankhede": {
        "mumbai indians": {"bat": 0.71, "chs": 0.57},  # 5/7 bat, 8/14 chs
    },
    "ma_chidambaram": {
        "chennai super kings": {"bat": 0.43, "chs": 0.71},  # 6/14 bat, 5/7 chs — CSK POOR bat-first
        "kolkata knight riders": {"bat": None, "chs": 0.75},  # 3/4 chs (small sample)
    },
    "eden_gardens": {
        "kolkata knight riders": {"bat": 0.45, "chs": 0.44},  # 5/11 bat, 4/9 chs — KKR poor at home
    },
    "ekana": {
        "lucknow super giants": {"bat": 0.31, "chs": 0.67},  # 4/13 bat, 4/6 chs — LSG weak bat-first
    },
    "rajiv_gandhi": {
        "sunrisers hyderabad": {"bat": 0.50, "chs": 0.67},  # 6/12 bat, 4/6 chs
    },
    "chinnaswamy": {
        "royal challengers": {"bat": 0.50, "chs": 0.71},  # 5/10 bat, 5/7 chs — RCB strong chasing
    },
    "mullanpur": {
        "punjab kings": {"bat": 0.33, "chs": 0.50},  # 3/9 bat, 3/6 chs — PBKS poor bat-first
    },
}

# ── Venue → home franchise (lowercase match substring) ────────────────────────
# Used to identify which team is "at home" and apply TEAM_HOME_EDGE below.
VENUE_HOME_TEAM: Dict[str, str] = {
    # IPL — keys must match VENUE_KEYWORD_MAP values exactly
    "wankhede":                  "mumbai indians",
    "narendra_modi":             "gujarat titans",
    "ma_chidambaram":            "chennai super kings",
    "chinnaswamy":               "royal challengers",
    "eden_gardens":              "kolkata knight riders",
    "sawai_mansingh":            "rajasthan royals",
    "mullanpur":                 "punjab kings",
    "rajiv_gandhi":              "sunrisers hyderabad",
    "arun_jaitley":              "delhi capitals",
    "ekana":                     "lucknow super giants",
    # BBL
    "gabba":                     "brisbane heat",
    "perth_stadium":             "perth scorchers",
    "adelaide_oval":             "adelaide strikers",
    "scg":                       "sydney sixers",
    "manuka_oval":               "sydney sixers",
    "mcg":                       "melbourne stars",
    "marvel_stadium":            "melbourne renegades",
    # PSL
    "national_stadium_karachi":  "karachi kings",
    "gaddafi_lahore":            "lahore qalandars",
    "rawalpindi":                "islamabad united",
    "multan_stadium":            "multan sultans",
    # SA20
    "newlands":                  "cape town blitz",
    "wanderers":                 "joburg super kings",
    "kingsmead":                 "durban super giants",
    # ILT20
    "dubai_international":       "dubai capitals",
    "sharjah":                   "sharjah warriors",
    "zayed_abu_dhabi":           "abu dhabi knight riders",
    # T20 Blast 2026 — county/franchise keyword that appears in Cricbuzz team names
    "edgbaston":                 "warwickshire",   # Warwickshire / Birmingham Bears
    "old_trafford":              "lancashire",
    "headingley":                "yorkshire",
    "kia_oval":                  "surrey",
    "lords":                     "middlesex",
    "trent_bridge":              "notts",            # matches both "Notts Outlaws" and "Nottinghamshire"
    "taunton":                   "somerset",
    "sophia_gardens":            "glamorgan",
    "rose_bowl":                 "hampshire",
    "hove":                      "sussex",
    "chelmsford":                "essex",
    "spitfire_ground":           "kent",
    "worcester":                 "worcestershire",
    "northampton":               "northamptonshire",
    "riverside":                 "durham",
    "grace_road":                "leicestershire",
    "county_bristol":            "gloucestershire",
    "county_derby":              "derbyshire",
}

# ── Per-team home advantage: bat-first vs chasing ─────────────────────────────
# Derived from 3-year, 1296-match cricsheet backtest (Apr 2026).
# bat:   prob added to batting_win_prob when this team bats first at home
# chase: prob subtracted from batting_win_prob when this team chases at home
#        (positive = strong home chasers → batting-first away team less likely to win)
TEAM_HOME_EDGE: Dict[str, Dict[str, float]] = {
    # IPL — n=135 home games across franchises
    "mumbai indians":         {"bat": +0.12, "chase": +0.13},  # 61.9%H/33.3%A (+28.6%)
    "chennai super kings":    {"bat": +0.05, "chase": +0.10},  # 50.0%H/35.0%A (+15.0%)
    "gujarat titans":         {"bat": +0.13, "chase": -0.04},  # 75% bat-first, 46% chasing
    "royal challengers":      {"bat": -0.04, "chase": -0.08},  # 58.8%H but 66.7%A (better away)
    "kolkata knight riders":  {"bat": -0.08, "chase": -0.10},  # 45%H/63.2%A (-18.2%)
    "punjab kings":           {"bat": -0.10, "chase": -0.10},  # 40%H/60.7%A (-20.7%)
    "lucknow super giants":   {"bat": -0.06, "chase": -0.07},  # 36.8%H/50%A (-13.2%)
    "rajasthan royals":       {"bat": +0.03, "chase": +0.03},
    "sunrisers hyderabad":    {"bat": +0.02, "chase": +0.02},
    "delhi capitals":         {"bat": +0.00, "chase": +0.00},
    # BBL — n=77 home games, strongest home effect of any league
    "brisbane heat":          {"bat": +0.18, "chase": +0.15},  # 71.4%H/37.5%A (+33.9%)
    "perth scorchers":        {"bat": +0.10, "chase": +0.08},  # 66.7%H/50.0%A (+16.7%)
    "adelaide strikers":      {"bat": +0.14, "chase": +0.12},  # 57.1%H/29.4%A (+27.7%)
    "sydney sixers":          {"bat": -0.01, "chase": -0.02},  # near-neutral
    "melbourne stars":        {"bat": +0.05, "chase": +0.04},
    "melbourne renegades":    {"bat": +0.03, "chase": +0.03},
    "sydney thunder":         {"bat": -0.03, "chase": -0.02},
    # PSL — limited home game data
    "karachi kings":          {"bat": +0.04, "chase": +0.03},
    "lahore qalandars":       {"bat": +0.03, "chase": +0.03},
    "islamabad united":       {"bat": +0.02, "chase": +0.02},
    "multan sultans":         {"bat": +0.03, "chase": +0.03},
    # SA20
    "cape town blitz":        {"bat": +0.03, "chase": +0.03},
    "joburg super kings":     {"bat": +0.05, "chase": +0.04},
    "durban super giants":    {"bat": +0.04, "chase": +0.04},
    "paarl royals":           {"bat": +0.07, "chase": +0.06},  # 66.7%H
}

# ── Raw home record per team — for UI display only (not used in probability math) ─
# Derived from 3-year cricsheet backtest (Apr 2026).
# bat_w/bat_g = wins/games batting first at home; chase_w/chase_g = wins/games chasing
TEAM_HOME_RECORD: Dict[str, Dict] = {
    # IPL
    "gujarat titans":         {"bat_w": 9,  "bat_g": 12, "chase_w": 6,  "chase_g": 13, "home_pct": 57.1, "away_pct": 47.8},
    "mumbai indians":         {"bat_w": 13, "bat_g": 21, "chase_w": 0,  "chase_g": 0,  "home_pct": 61.9, "away_pct": 33.3},
    "chennai super kings":    {"bat_w": 11, "bat_g": 22, "chase_w": 0,  "chase_g": 0,  "home_pct": 50.0, "away_pct": 35.0},
    "royal challengers":      {"bat_w": 10, "bat_g": 17, "chase_w": 0,  "chase_g": 0,  "home_pct": 58.8, "away_pct": 66.7},
    "kolkata knight riders":  {"bat_w": 9,  "bat_g": 20, "chase_w": 0,  "chase_g": 0,  "home_pct": 45.0, "away_pct": 63.2},
    "punjab kings":           {"bat_w": 6,  "bat_g": 15, "chase_w": 0,  "chase_g": 0,  "home_pct": 40.0, "away_pct": 60.7},
    "lucknow super giants":   {"bat_w": 7,  "bat_g": 19, "chase_w": 0,  "chase_g": 0,  "home_pct": 36.8, "away_pct": 50.0},
    "rajasthan royals":       {"bat_w": 0,  "bat_g": 0,  "chase_w": 0,  "chase_g": 0,  "home_pct": 50.0, "away_pct": 50.0},
    # BBL
    "brisbane heat":          {"bat_w": 10, "bat_g": 14, "chase_w": 0,  "chase_g": 0,  "home_pct": 71.4, "away_pct": 37.5},
    "perth scorchers":        {"bat_w": 12, "bat_g": 18, "chase_w": 0,  "chase_g": 0,  "home_pct": 66.7, "away_pct": 50.0},
    "adelaide strikers":      {"bat_w": 8,  "bat_g": 14, "chase_w": 0,  "chase_g": 0,  "home_pct": 57.1, "away_pct": 29.4},
    "sydney sixers":          {"bat_w": 7,  "bat_g": 13, "chase_w": 0,  "chase_g": 0,  "home_pct": 53.8, "away_pct": 65.0},
}

# ── Current-season phase averages — used in live projection ──────────────────
# Updated each season from ball-by-ball data for the active leagues.
# These replace LEAGUE_PHASE_AVERAGES for predictions when present.
# Only include leagues that are currently active / have enough 2026-season matches.
CURRENT_SEASON_PHASE_AVGS: Dict[str, Dict[str, int]] = {
    # IPL 2026 — updated May 2026 from 9 completed matches (avg bat-first: 189)
    "IPL": {"pp": 55, "middle": 79, "death": 53},
    # PSL 2026 — updated Apr 2026
    "PSL": {"pp": 55, "middle": 76, "death": 52},
}

# ── Phase averages: powerplay (ov 1-6), middle (ov 7-15), death (ov 16-20) ───
# Multi-year aggregate (3-year cricsheet backtest, Apr 2026).
# Used ONLY as fallback when CURRENT_SEASON_PHASE_AVGS has no entry for the league,
# and for backtesting / ML training.
LEAGUE_PHASE_AVERAGES: Dict[str, Dict[str, int]] = {
    # Derived from 1,296-match cricsheet ball-by-ball backtest (Apr 2026).
    # Format: powerplay (ov 1-6), middle (ov 7-15), death (ov 16-20).
    "IPL":        {"pp": 56, "middle": 80, "death": 54},  # n=215: IPL 2024-26
    "PSL":        {"pp": 54, "middle": 75, "death": 51},  # n=106: PSL 2024-26
    "T20_BLAST":  {"pp": 52, "middle": 75, "death": 48},  # n=386: county grounds
    "THE_HUNDRED":{"pp": 42, "middle": 61, "death": 41},  # n=98:  100-ball scaling
    "CPL":        {"pp": 47, "middle": 70, "death": 54},  # n=96:  Caribbean pitches
    "ILT20":      {"pp": 46, "middle": 68, "death": 47},  # n=102: UAE flat tracks
    "SA20":       {"pp": 47, "middle": 69, "death": 50},  # n=94:  SA varied surfaces
    "BBL":        {"pp": 46, "middle": 72, "death": 46},  # n=124: Aus large grounds
    "MLC":        {"pp": 50, "middle": 74, "death": 48},  # n=75:  USA pitches
    "UNKNOWN":    {"pp": 48, "middle": 72, "death": 48},  # conservative default
}

# ── Projection range half-widths (data-driven, ±runs from midpoint) ───────────
# Based on backtest in_range_pct: ±20 gives ~47% coverage across all leagues.
# Widen slightly for high-variance leagues. Used as base before live narrowing.
PROJ_HALF_WIDTH: Dict[str, int] = {
    # Calibrated May 2026 from 800-match post-weather-fix backtest.
    # Target ~55% in_range_pct. ERA adjustments shift midpoint; half-width controls band coverage.
    "IPL":        35,  # MAE=33.6, in_range 63.3% — wide bands needed; SRH/DC explosions (+112/+94)
    "PSL":        30,  # MAE=30.6, in_range 57.1% — keep (Karachi extremes)
    "T20_BLAST":  22,  # MAE=26.0, in_range 50.3% — ERA fix brings to ~52-53%
    "THE_HUNDRED":22,  # MAE=25.0, in_range 50.0% — slight widen
    "CPL":        30,  # MAE=32.5, in_range 40.9% → widen; Caribbean scores highly variable
    "ILT20":      26,  # MAE=25.2, in_range 44.1% → widen; ERA fix + wider band targets 55%
    "SA20":       26,  # MAE=29.4, in_range 54.0% — keep (Newlands/Wanderers variance)
    "BBL":        24,  # MAE=27.4, in_range 57.1% — good after ERA fix
    "MLC":        28,  # MAE=27.1, in_range 61.1% — ERA correction + keep width
    "UNKNOWN":    25,
}

# ── Per-team variance bonus — added to PROJ_HALF_WIDTH for known explosive/erratic teams ──
# Derived from IPL/PSL 2026 backtest: these teams have >35 run std dev first innings.
# Extra half-width keeps in-range % high without inflating all-league bands.
HIGH_VAR_TEAMS: Dict[str, int] = {
    # IPL — explosive batting lineups with high floor AND ceiling
    "sunrisers hyderabad":         6,
    "royal challengers bengaluru": 6,
    "royal challengers bangalore": 6,
    "punjab kings":                5,
    "delhi capitals":              8,   # most erratic — scored 75 AND 264 in same season
    # PSL — new/unproven franchises
    "hyderabad kingsmen":          8,   # brand-new PSL franchise, high data uncertainty
    "rawalpindiz":                 6,
    # BBL — Renegades historically low but occasionally explode
    "melbourne renegades":         6,
}

# ── Squad-level bowling strength — applied pre-match when bowling XI is unknown ──
# Used in conviction calculation (where bowling_xi=[]) so elite attacks are not invisible.
# Value = expected runs suppression vs league-average attack.
# Derived from known ace bowlers in each squad (50% pre-match discount already baked in).
# Update each season when squads finalise.
TEAM_BOWLING_STRENGTH: Dict[str, int] = {
    # IPL 2026
    "gujarat titans":              -12,  # Rashid Khan (-20) + Rabada (-20) → 50% pre-match discount = -20, then 60% applied = -12
    "mumbai indians":              -12,  # Bumrah elite pace
    "kolkata knight riders":        -9,  # Varun Chakaravarthy + Narine
    "rajasthan royals":             -6,  # Sandeep Sharma + depth
    "sunrisers hyderabad":          -6,  # Cummins + spinners
    "chennai super kings":          -5,  # Pathirana + Chahar
    "royal challengers bengaluru":  -4,  # Hazlewood + Siraj
    "delhi capitals":               -4,  # Nortje + Axar
    "lucknow super giants":         -3,  # Average attack
    "punjab kings":                 -5,  # Arshdeep Singh the standout
    # PSL 2026
    "lahore qalandars":            -10,  # Shaheen Shah Afridi
    "peshawar zalmi":               -6,
    "islamabad united":             -5,
    "multan sultans":               -5,
    "karachi kings":                -4,
    "quetta gladiators":            -4,
    "hyderabad kingsmen":           -2,  # new franchise, unproven
    "rawalpindiz":                  -3,
    # T20 Blast 2026  (50% pre-match discount applied; bowl_quality_adj caps at ±8)
    "sussex":                      -10,  # Jofra Archer — elite pace
    "sussex sharks":               -10,  # alternate key
    "northamptonshire":             -8,  # Yuzvendra Chahal — elite legspinner
    "northamptonshire steelbacks":  -8,
    "essex":                        -7,  # Mohammad Amir + Shardul Thakur
    "surrey":                       -9,  # Zampa + Rahul Chahar + Mitch Santner = elite spin trio; Topley + Atkinson pace
    "lancashire":                   -7,  # Saqib Mahmood + Liam Livingstone (legspin) + Anderson Phillip
    "lancashire lightning":         -7,
    "durham":                       -6,  # Mark Wood (express) + Brydon Carse + Stokes
    "yorkshire":                    -6,  # Adil Rashid (elite legspin) + England depth
    "warwickshire":                 -5,  # Moeen Ali off-spin + Chris Woakes seam
    "warwickshire bears":           -5,
    "birmingham bears":             -5,
    "hampshire":                    -5,  # Washington Sundar off-spin + Brad Wheal pace
    "hampshire hawks":              -5,
    "glamorgan":                    -4,  # Imad Wasim left-arm + Asitha Fernando pace
    "gloucestershire":              -4,  # Cameron Green pace all-round + David Payne
    "leicestershire":               -3,  # Rehan Ahmed + van Beek
    "leicestershire foxes":         -3,
    "nottinghamshire":              -3,  # Moises Henriques + domestic depth
    "notts outlaws":                -3,
    "middlesex":                    -3,  # Josh Little left-arm swing
    "derbyshire":                   -2,
    "derbyshire falcons":           -2,
    "kent":                         -2,
    "kent spitfires":               -2,
    "somerset":                     -2,
    "worcestershire":               -2,
    "worcestershire rapids":        -2,
    "sussex":                       -2,  # Jofra Archer (absence signal captured separately)
    "sussex sharks":                -2,
}

# Win probability adjustment from bowling attack quality.
# Applied to the BATTING team's win prob (negative = elite bowling suppresses batting team).
TEAM_BOWLING_WIN_ADJ: Dict[str, float] = {
    # IPL 2026
    "gujarat titans":              -0.06,  # Rashid + Rabada: elite dual threat
    "mumbai indians":              -0.06,  # Bumrah: match-winning impact
    "kolkata knight riders":       -0.04,
    "rajasthan royals":            -0.03,
    "sunrisers hyderabad":         -0.03,
    "chennai super kings":         -0.02,
    "royal challengers bengaluru": -0.02,
    "delhi capitals":              -0.02,
    "lucknow super giants":        -0.01,
    "punjab kings":                -0.02,
    # PSL 2026
    "lahore qalandars":            -0.05,  # Shaheen
    "peshawar zalmi":              -0.03,
    "islamabad united":            -0.02,
    "multan sultans":              -0.02,
    # T20 Blast 2026
    "sussex":                      -0.06,  # Jofra Archer — match-winning impact
    "sussex sharks":               -0.06,
    "northamptonshire":            -0.05,  # Chahal — elite legspinner in English conditions
    "northamptonshire steelbacks": -0.05,
    "essex":                       -0.04,  # Amir + Thakur
    "surrey":                      -0.06,  # Zampa + Chahar + Santner — three overseas spinners elite spin trio
    "lancashire":                  -0.04,  # Mahmood + Livingstone spin + Phillip
    "lancashire lightning":        -0.04,
    "durham":                      -0.04,  # Mark Wood express pace
    "yorkshire":                   -0.04,  # Adil Rashid elite legspin
    "warwickshire":                -0.03,  # Moeen Ali + Woakes
    "warwickshire bears":          -0.03,
    "birmingham bears":            -0.03,
    "hampshire":                   -0.03,  # Washington Sundar + depth
    "hampshire hawks":             -0.03,
    "glamorgan":                   -0.02,
    "gloucestershire":             -0.02,  # Cameron Green pace
    "leicestershire":              -0.02,
    "leicestershire foxes":        -0.02,
    "glamorgan":                   -0.02,
}

# ── Stake sizing limits ───────────────────────────────────────────────────────
MAX_STAKE_PCT_BANKROLL = 0.05    # Never risk more than 5% of bankroll per trade
MIN_EDGE_FOR_BET       = 0.05    # Minimum 5% edge before betting anything
KELLY_FRACTION         = 0.25    # Fractional Kelly (conservative)

# ── Confidence thresholds ─────────────────────────────────────────────────────
HIGH_CONFIDENCE_THRESHOLD  = 0.75
MED_CONFIDENCE_THRESHOLD   = 0.65
LOW_CONFIDENCE_THRESHOLD   = 0.55

# ── Self-learning thresholds ──────────────────────────────────────────────────
MIN_TRADES_FOR_RECALIBRATION = 5
WEIGHT_BOOST_HIGH   = 1.05   # accuracy > 75%
WEIGHT_BOOST_MED    = 1.00   # accuracy 65-75%
WEIGHT_CUT_MILD     = 0.95   # accuracy 55-65%
WEIGHT_CUT_HARD     = 0.85   # accuracy < 55%

DRIFT_CORRECTION_THRESHOLD = 8    # auto-correct if projection drifts >8 runs
DRIFT_CORRECTION_FACTOR    = 0.5  # correct 50% of observed drift

MIN_TRADES_FOR_ML        = 100
MIN_TRADES_FOR_PATTERNS  = 1000
PATTERN_MIN_SAMPLE       = 20
PATTERN_WIN_RATE_THRESHOLD = 0.80
