from dataclasses import dataclass, field
from typing import Dict

# ── Era adjustment — accounts for modern T20 scoring being higher than
#    historical venue averages. Derived from backtest bias (+34 runs, Apr 2026).
#    Applied per-league; update after every 20+ match backtest run.
ERA_ADJUSTMENT: Dict[str, int] = {
    # Residual bias after full venue recalibration.
    # Formula: new_ERA = old_ERA + round(observed_bias). bias = actual − proj_mid (+ = underestimate).
    # Updated May 2026 from 2128-match backtest post T20 Blast venue corrections.
    # Rerun after every 200+ match backtest.
    "IPL":          7,   # was 13 | bias −6.3 (overestimating) → 13−6=7
    "PSL":          5,   # was 2  | bias +3.4 (underestimating) → 2+3=5
    "T20_BLAST":    4,   # was 5→4 | May 2026 venue recalib raised 9 venues; bias now −0.0
    "THE_HUNDRED":  2,   # was −5 | bias +7.4 (underestimating) → −5+7=2
    "CPL":         13,   # was 11 | bias +2.5 after warner_park −7 over-corrected → 11+2=13
    "ILT20":        8,   # was 11 | bias −3.4 after zayed +10 over-shot → 11−3=8
    "SA20":         9,   # was 3  | bias −5.6 (underestimating) → 3+6=9
    "BBL":          6,   # was 9  | bias −3.5 (overestimating) → 9−4=5→6 (round up, sample 245)
    "MLC":          3,   # was 5  | bias −2.4 (overestimating) → 5−2=3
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
    # Recalibrated May 2026 from 389-match IPL dataset in historical_matches.json.
    # Previous values were from small-sample backtest; updated to full dataset.
    "narendra_modi": {
        "gujarat titans": {"bat": 0.72, "chs": 0.54},  # 13/18 bat, 7/13 chs — bat fortress; chs was 0.33 (WRONG)
    },
    "wankhede": {
        "mumbai indians": {"bat": 0.56, "chs": 0.57},  # 5/9 bat, 13/23 chs — bat was 0.71 (overestimated)
    },
    "chepauk": {
        "chennai super kings": {"bat": 0.41, "chs": 0.73},  # 7/17 bat, 8/11 chs — CSK POOR bat-first, elite chaser at home
    },
    "ma_chidambaram": {
        "chennai super kings": {"bat": 0.41, "chs": 0.73},  # same as chepauk (alternate key)
    },
    "eden_gardens": {
        "kolkata knight riders": {"bat": 0.50, "chs": 0.43},  # 7/14 bat, 6/14 chs — bat was 0.45 (slight underestimate)
    },
    "ekana": {
        "lucknow super giants": {"bat": 0.39, "chs": 0.50},  # 7/18 bat, 5/10 chs — chs was 0.67 (WRONG — was overestimated)
    },
    "rajiv_gandhi": {
        "sunrisers hyderabad": {"bat": 0.53, "chs": 0.45},  # 8/15 bat, 5/11 chs — chs was 0.67 (WRONG — overestimated)
    },
    "chinnaswamy": {
        "royal challengers": {"bat": 0.50, "chs": 0.71},  # 5/10 bat, 5/7 chs — unchanged (OK)
    },
    "mullanpur": {
        "punjab kings": {"bat": 0.36, "chs": 0.38},  # 4/11 bat, 3/8 chs — chs was 0.50 (neutral; actual below avg)
    },
    # ── T20 Blast 2022-25 — team-venue records (n≥6) ──────────────────────────
    "edgbaston": {
        "somerset": {"bat": None, "chs": 0.67},  # 4/6 chs — Somerset elite chasers here (venue avg 46%)
    },
    "old_trafford": {
        "lancashire": {"bat": None, "chs": 0.76},  # 13/17 chs — Lancashire dominate home chases
    },
    "kia_oval": {
        "surrey": {"bat": None, "chs": 0.71},  # 12/17 chs — Surrey elite home chasers with dew factor
    },
    "trent_bridge": {
        "notts": {"bat": 0.75, "chs": 0.50},  # 9/12 bat, 11/22 chs — Notts dominate bat-first at home (n=34); key "notts" matches both "Notts Outlaws" and "Nottinghamshire"
    },
    "hove": {
        "sussex": {"bat": 0.47, "chs": 0.28},  # 7/15 bat, 5/18 chs — Sussex weak both ways at their own ground (n=33)
    },
    "county_bristol": {
        "gloucestershire": {"bat": 0.27, "chs": 0.53},  # 3/11 bat, 8/15 chs — Glou poor bat-first at home, average chasers (n=26)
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

# ── Venue chasing profiles — T20 Blast 2022-2025 data, min 25 matches ────────
# Values are win probability adjustments for the CHASING team.
# Positive  = chasing team benefits vs baseline.
# Negative  = defending/bat-first team benefits vs baseline.
# Source: T20 Blast match records, validated against Cricsheet 2022-25 data.
# Applied in signal_generator trigger notes. Engine uses venues.py chase_win_pct
# (calibrated to produce matching adjustments via the 0.80 scaling factor).
VENUE_CHASE_PROFILE: Dict[str, float] = {
    # ── Chase-favoured ────────────────────────────────────────────────────────
    "kia_oval":         +0.06,  # 60.0% chase win rate (n=35) — updated from +0.04
    "grace_road":       +0.05,  # 60.0% chase win rate (n=35) — Leicester
    "county_bristol":   +0.05,  # 61.5% chase win rate (n=26) — Bristol swing
    "chelmsford":       +0.02,  # 54.3% chase win rate (n=35) — updated from +0.03
    "worcester":        +0.01,  # 51.5% chase win rate (n=33) — near-neutral
    # ── Broadly neutral ──────────────────────────────────────────────────────
    "county_derby":     +0.00,  # 48% chase — neutral
    "spitfire_ground":  +0.00,  # 50.0% chase win rate (n=36) — neutral; updated from +0.00 (was incorrectly 57% in venues.py)
    "old_trafford":     +0.00,  # 51.5% chase win rate (n=33) — near-neutral
    "riverside":        +0.00,  # 50.0% chase win rate (n=36) — genuinely neutral
    # ── Bat-first favoured ───────────────────────────────────────────────────
    "hove":             -0.06,  # 39.4% chase win rate (n=33) — bat-first ground
    "trent_bridge":     -0.04,  # 43.8% chase win rate (n=32)
    "taunton":          -0.04,  # 45.9% chase win rate (n=37)
    "rose_bowl":        -0.03,  # 52.9% chase win rate (n=34) — swing conditions
    "edgbaston":        -0.04,  # 41.1% chase win rate (n=56) — updated from -0.02
    "northampton":      -0.04,  # 38.2% chase win rate (n=34) — updated from -0.02
    "sophia_gardens":   -0.07,  # 35.3% chase win rate (n=34) — strongly bat-first; updated from -0.03
    "headingley":       -0.06,  # 30.3% chase win rate (n=33) — strongly bat-first; was incorrectly +0.01
    "lords":            -0.07,  # 26.3% chase win rate (n=19) — very strongly bat-first; was incorrectly +0.03
}

# ── Par scores by venue — "competitive" 1st innings total at each T20 Blast ground ──
# Used for contextual framing in signal trigger output. Not used in probability maths.
VENUE_PAR_SCORE: Dict[str, int] = {
    "taunton":          183,  # highest in county circuit, flat/short
    "chelmsford":       183,  # flat Essex pitch
    "kia_oval":         173,  # dew factor at night
    "hove":             181,  # batter-friendly, scores rising — corrected from backtest
    "trent_bridge":     172,  # bat-first ground, corrected from backtest
    "edgbaston":        170,  # corrected May 2026: avg_first_innings=170 (was 175)
    "county_bristol":   165,  # corrected May 2026: avg_first_innings=165 (was 170, wide variance 101-231)
    "worcester":        178,  # flat New Road
    "lords":            169,  # slope helps seamers
    "headingley":       168,  # variable conditions
    "northampton":      180,  # corrected May 2026: avg_first_innings=180 (was 172, +8 bias fix)
    "sophia_gardens":   168,  # Cardiff, tougher for batters
    "rose_bowl":        163,  # corrected May 2026: avg_first_innings=163 (was 173, −10 bias fix)
    "spitfire_ground":  174,  # Canterbury, mid-high range
    "grace_road":       167,  # Leicester, mid-range
    "riverside":        168,  # corrected May 2026: avg_first_innings=168 (was 165, −14 bias fix)
    "old_trafford":     163,  # Manchester: swing, lowest county par
    "county_derby":     165,  # Derby, mid-range
}

# ── Per-team home advantage: bat-first vs chasing ─────────────────────────────
# Derived from 3-year, 1296-match cricsheet backtest (Apr 2026).
# bat:   prob added to batting_win_prob when this team bats first at home
# chase: prob subtracted from batting_win_prob when this team chases at home
#        (positive = strong home chasers → batting-first away team less likely to win)
TEAM_HOME_EDGE: Dict[str, Dict[str, float]] = {
    # IPL — recalibrated May 2026 from 389-match historical dataset.
    # bat:   home bat-first win% minus away bat-first win% (× 40% scaling).
    # chase: home chase win% minus away chase win% (× 40% scaling). Positive = good HOME chaser.
    # Sign flips corrected: KKR bat, RR bat+chase, LSG chase, DC bat+chase.
    "mumbai indians":         {"bat": +0.09, "chase": +0.11},  # H=56%/A=33% bat; H=57%/A=30% chs
    "chennai super kings":    {"bat": +0.00, "chase": +0.15},  # H=41%/A=41% bat (neutral); H=73%/A=36% chs (elite home chaser)
    "gujarat titans":         {"bat": +0.09, "chase": -0.04},  # H=72%/A=50% bat; H=54%/A=63% chs (chases better away)
    "royal challengers":      {"bat": -0.04, "chase": +0.00},  # H=50%/A=60% bat; H=71%/A=71% chs (same rate, no home effect)
    "kolkata knight riders":  {"bat": +0.04, "chase": -0.09},  # H=50%/A=41% bat (SIGN FLIP: better at home). H=43%/A=66% chs.
    "punjab kings":           {"bat": -0.04, "chase": -0.11},  # H=36%/A=45% bat; H=38%/A=65% chs (very poor home chasers)
    "lucknow super giants":   {"bat": -0.10, "chase": +0.09},  # H=39%/A=65% bat (SIGN FLIP stronger). H=60%/A=38% chs (SIGN FLIP: good HOME chaser)
    "rajasthan royals":       {"bat": -0.09, "chase": -0.07},  # H=33%/A=55% bat (SIGN FLIP). H=40%/A=57% chs (SIGN FLIP: bad home chasers)
    "sunrisers hyderabad":    {"bat": +0.05, "chase": +0.00},  # H=53%/A=41% bat; H=45%/A=44% chs (near identical — no chase home effect)
    "delhi capitals":         {"bat": -0.10, "chase": -0.06},  # H=31%/A=55% bat (BOTH SIGN FLIPS). H=36%/A=51% chs.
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
    # T20 Blast 2026 — seeded from 9 May 22 matches (avg 1st innings ~187, avg 2nd ~182)
    # Essex 191, Derby 203, Notts 167, Leics 188 batting first → early-season flat pitches
    # Replaces 3-year fallback (pp=52, mid=75, death=48). Revisit after 20+ matches.
    "T20_BLAST": {"pp": 54, "middle": 78, "death": 54},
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
    "T20_BLAST":  28,  # was 22 | in_band 54% → target 65%; empirical: hw=28 → 65.1% (n=512)
    "THE_HUNDRED":22,  # MAE=25.0, in_range 50.0% — slight widen
    "CPL":        30,  # MAE=32.5, in_range 40.9% → widen; Caribbean scores highly variable
    "ILT20":      26,  # MAE=25.2, in_range 44.1% → widen; ERA fix + wider band targets 55%
    "SA20":       30,  # was 26 | 62.7% → 65%; hw=30 → 65.3% (n=118)
    "BBL":        29,  # was 24 | 58.6% → 65%; hw=29 → 65.3% (n=239)
    "MLC":        31,  # was 28 | 64.4% → 65%; hw=31 → 65.8% (n=73)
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
    "sussex":                      -10,  # Jofra Archer in squad — elite pace; absence captured separately
    "sussex sharks":               -10,  # alternate key
    "northamptonshire":             -4,  # Yuzvendra Chahal NOT in 2026 squad; domestic attack
    "northamptonshire steelbacks":  -4,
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
    "gloucestershire":              -6,  # Marchant de Lange IS in squad — express SA pace upgrade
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
    "sussex":                      -0.06,  # Jofra Archer in squad — match-winning pace impact
    "sussex sharks":               -0.06,
    "northamptonshire":            -0.02,  # Chahal NOT in 2026 squad; domestic attack only
    "northamptonshire steelbacks": -0.02,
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
    "gloucestershire":             -0.03,  # Marchant de Lange IS in squad — de Lange upgrade
    "leicestershire":              -0.02,
    "leicestershire foxes":        -0.02,
}

# ── Team-specific chase batting quality — T20 Blast 2022-2025 (n≥26 per team) ──
# Applied when this team is the BOWLING/CHASING side (reduces bat-first win prob if
# positive adj = strong chasers; increases if negative adj = poor chasers).
# Values are relative to the league-average 50% chase rate.
# Derived from T20 Blast historical records: Somerset 74% (+27pp), Middlesex 27% (-20pp).
# Applied in projection_engine after squad_bowl_prob_adj block.
# xi_weight = 0.60 when bowling_xi is known (half-strength: pitch conditions may override).
TEAM_CHASE_WIN_ADJ: Dict[str, float] = {
    # ── Elite chasers ────────────────────────────────────────────────────────
    # Recalibrated May 2026 from 635-match T20 Blast historical dataset (2022-25).
    # Formula: adj ≈ 40% of (actual_chase_pct − 0.50). Capped at ±0.10.
    "somerset":                    -0.10,  # 74% all-time chs (n=50) — elite. Was -0.07; actual gap demands -0.10
    "lancashire":                  -0.06,  # 62% actual chs (n=37). Was -0.04; upgraded.
    "lancashire lightning":        -0.06,
    "surrey":                      -0.04,  # 60% actual chs (n=30) — Kia Oval dew factor. OK.
    "hampshire":                   -0.02,  # 53% actual chs (n=30) — slightly above average. Added.
    "hampshire hawks":             -0.02,
    # ── Borderline / neutral ─────────────────────────────────────────────────
    "leicestershire":              +0.06,  # 37% actual chs (n=35). Was +0.02 — still underestimated.
                                          # multi-yr 44.9% was wrong; 637-match DB shows 37.1%. 2026 winless.
    "leicestershire foxes":        +0.06,
    "kent":                        +0.05,  # 41% actual chs (n=29) — SIGN FLIP WAS WRONG. Was -0.02.
                                          # 2025 67% was single-season anomaly; all-time = 41% = below avg.
    "kent spitfires":              +0.05,
    "durham":                      +0.02,  # 44% actual chs (n=27) — SIGN FLIP. Was -0.02.
                                          # 60% in 2025 was one good season; 3-yr all-time = 44%.
    "birmingham bears":            +0.01,  # 47% actual chs (n=34) — near-neutral. OK.
    "warwickshire":                +0.01,
    "warwickshire bears":          +0.01,
    # ── Weak chasers ─────────────────────────────────────────────────────────
    "middlesex":                   +0.10,  # 26% actual chs (n=38) — worst in circuit. Was +0.06; increased cap.
    "glamorgan":                   +0.08,  # 32% actual chs (n=34). Was +0.04; doubled.
    "glamorgan dragons":           +0.08,
    "yorkshire":                   +0.07,  # 36% actual chs (n=33). Was +0.05; increased.
    "yorkshire vikings":           +0.07,
    "worcestershire":              +0.08,  # 33% actual chs (n=33). Was +0.02 — badly wrong. Tripled.
    "worcestershire rapids":       +0.08,
    "sussex":                      +0.04,  # 39% actual chs (n=33). Confirmed poor.
    "sussex sharks":               +0.04,
    "derbyshire":                  +0.04,  # 41% actual chs (n=42). OK — confirmed.
    "derbyshire falcons":          +0.04,
    "essex":                       +0.00,  # 50% actual chs (n=42) — NEUTRAL in historical data!
                                          # 2025 33% was an outlier. Was +0.06 — too aggressive.
    "essex eagles":                +0.00,
    "gloucestershire":             +0.03,  # 43% actual chs (n=37). Reasonable.
    "northamptonshire":            +0.03,  # 44% actual chs (n=34). Reasonable.
    "northamptonshire steelbacks": +0.03,
    "nottinghamshire":             +0.04,  # 41% actual chs (n=42). OK.
    "nottinghamshire outlaws":     +0.04,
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
