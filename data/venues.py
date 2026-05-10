from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Venue:
    venue_id: str
    name: str
    city: str
    country: str
    league: str
    avg_first_innings: int       # midpoint of documented range
    avg_low: int
    avg_high: int
    pitch_type: str              # Flat | Spin | Swing | Bounce | Variable
    dew_factor: str              # HIGH | MEDIUM | LOW | NONE
    swing_risk: str              # HIGH | MEDIUM | LOW | NONE
    altitude_m: int = 0
    ground_size: str = "STANDARD"  # LARGE | STANDARD | SMALL
    notes: str = ""
    chase_win_pct: float = 0.50    # historical % of chasing teams winning at this venue
    # auto-updated by drift tracker
    adjusted_avg: Optional[int] = None

    def effective_avg(self) -> int:
        return self.adjusted_avg if self.adjusted_avg is not None else self.avg_first_innings


# ─────────────────────────────────────────────────────────────────────────────
# IPL — India  (averages from 3-year cricsheet backtest, Apr 2026)
# ─────────────────────────────────────────────────────────────────────────────
IPL_VENUES = {
    "chinnaswamy": Venue(
        "chinnaswamy", "M. Chinnaswamy Stadium", "Bangalore", "India", "IPL",
        avg_first_innings=192, avg_low=177, avg_high=207,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="NONE",
        chase_win_pct=0.80,  # 2026 actual: 4/5 = 80% chase wins (was 61% hist)
        notes="Short boundaries. High dew. 2026: overwhelmingly chase-dominant (80%).",
    ),
    "feroz_shah_kotla": Venue(
        "feroz_shah_kotla", "Arun Jaitley Stadium", "Delhi", "India", "IPL",
        avg_first_innings=204, avg_low=184, avg_high=224,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.80,  # 2026 actual: 4/5 = 80% chase wins (was 42% hist — massive shift)
        notes="2026: chase-dominant (80%). Historically bat-first but 2026 data flipped it.",
    ),
    "wankhede": Venue(
        "wankhede", "Wankhede Stadium", "Mumbai", "India", "IPL",
        avg_first_innings=202, avg_low=187, avg_high=217,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="NONE",
        chase_win_pct=0.67,  # 2026 actual: 4/6 = 67% chase wins (was 48% hist)
        notes="Massive dew. MI home fortress. 2026: chase-dominant (67%).",
    ),
    "eden_gardens": Venue(
        "eden_gardens", "Eden Gardens", "Kolkata", "India", "IPL",
        avg_first_innings=192, avg_low=177, avg_high=207,
        pitch_type="Spin", dew_factor="LOW", swing_risk="NONE",
        chase_win_pct=0.67,  # 2026 actual: 2/3 = 67% chase wins
        notes="2026: chase-friendly (67%). Evening dew helps chasers at Eden.",
    ),
    "ekana": Venue(
        "ekana", "Ekana Cricket Stadium", "Lucknow", "India", "IPL",
        avg_first_innings=177, avg_low=157, avg_high=197,
        pitch_type="Spin", dew_factor="LOW", swing_risk="NONE",
        chase_win_pct=0.50,  # 2026 actual: 2/4 = 50% chase wins (was 65% hist)
        notes="2026: neutral venue (50% chase). Historical chase-dominance not showing this season.",
    ),
    "sawai_mansingh": Venue(
        "sawai_mansingh", "Sawai Mansingh Stadium", "Jaipur", "India", "IPL",
        avg_first_innings=197, avg_low=182, avg_high=212,
        pitch_type="Spin", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.62,  # IPL 212-match backtest: 10/16 = 62% chase wins
        notes="RR fortress. Moderate dew. Flat pitch. Chase-friendly (62%).",
    ),
    "narendra_modi": Venue(
        "narendra_modi", "Narendra Modi Stadium", "Ahmedabad", "India", "IPL",
        avg_first_innings=196, avg_low=181, avg_high=211,
        pitch_type="Flat", dew_factor="LOW", swing_risk="NONE",
        ground_size="LARGE",
        chase_win_pct=0.60,  # 2026 actual: 3/5 = 60% chase wins (was 36% hist — significant shift)
        notes="2026: chase-friendly (60%). Historical bat-first dominance not showing this season.",
    ),
    "chepauk": Venue(
        "chepauk", "MA Chidambaram Stadium", "Chennai", "India", "IPL",
        avg_first_innings=170, avg_low=155, avg_high=185,
        pitch_type="Spin", dew_factor="LOW", swing_risk="NONE",
        chase_win_pct=0.60,  # 2026 actual: 3/5 = 60% chase wins (hist 58% — consistent)
        notes="CSK home. Slow spin pitch. Chasers adapt well — 60% chase wins in 2026.",
    ),
    "mullanpur": Venue(
        "mullanpur", "Maharaja Yadavindra Singh Stadium", "Mullanpur", "India", "IPL",
        avg_first_innings=193, avg_low=173, avg_high=213,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="LOW",
        chase_win_pct=0.75,  # 2026 actual: 3/4 = 75% chase wins
        notes="2026: strongly chase-dominant (75%). Dew factor at night in Mullanpur.",
    ),
    "himachal": Venue(
        "himachal", "HPCA Stadium", "Dharamsala", "India", "IPL",
        avg_first_innings=194, avg_low=179, avg_high=209,
        pitch_type="Flat", dew_factor="LOW", swing_risk="NONE",
        altitude_m=1457, chase_win_pct=0.52,
        notes="High altitude. Ball carries. Neutral chase conditions.",
    ),
    "barsapara": Venue(
        "barsapara", "Barsapara Cricket Stadium", "Guwahati", "India", "IPL",
        avg_first_innings=159, avg_low=144, avg_high=174,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.55,
        notes="Lower-scoring. Humid conditions favour chasing.",
    ),
    "rajiv_gandhi": Venue(
        "rajiv_gandhi", "Rajiv Gandhi International Stadium", "Hyderabad", "India", "IPL",
        avg_first_innings=200, avg_low=180, avg_high=220,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.33,  # 2026 actual: 2/6 = 33% chase wins — BAT-FIRST DOMINANT in 2026
        notes="Hyderabad 2026: strong bat-first venue (67% bat-first wins). SRH win 5/9 batting first.",
    ),
    "vizag": Venue(
        "vizag", "ACA-VDCA Stadium", "Visakhapatnam", "India", "IPL",
        avg_first_innings=209, avg_low=194, avg_high=224,
        pitch_type="Flat", dew_factor="LOW", swing_risk="NONE",
        notes="Rare IPL venue. High-scoring flat pitch near sea.",
    ),
    "brabourne": Venue(
        "brabourne", "Brabourne Stadium", "Mumbai", "India", "IPL",
        avg_first_innings=180, avg_low=165, avg_high=195,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="NONE",
        notes="Alternate Mumbai venue.",
    ),
    "dy_patil": Venue(
        "dy_patil", "DY Patil Stadium", "Navi Mumbai", "India", "IPL",
        avg_first_innings=177, avg_low=162, avg_high=192,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="NONE",
        notes="Alternate Mumbai venue.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# PSL — Pakistan  (averages from 3-year cricsheet backtest, Apr 2026)
# ─────────────────────────────────────────────────────────────────────────────
PSL_VENUES = {
    "karachi_nsc": Venue(
        "karachi_nsc", "National Stadium Karachi", "Karachi", "Pakistan", "PSL",
        avg_first_innings=174, avg_low=154, avg_high=194,
        pitch_type="Spin", dew_factor="MEDIUM", swing_risk="LOW",
        chase_win_pct=0.61,
        notes="Recalibrated Apr 2026: 1284-match dataset shows true avg 174 (was 163). Chase-friendly (61%).",
    ),
    "gaddafi": Venue(
        "gaddafi", "Gaddafi Stadium", "Lahore", "Pakistan", "PSL",
        avg_first_innings=181, avg_low=161, avg_high=201,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.63,
        notes="Recalibrated Apr 2026: 1284-match dataset shows true avg 181 (was 167). Chase-friendly (63%).",
    ),
    "rawalpindi": Venue(
        "rawalpindi", "Rawalpindi Cricket Stadium", "Rawalpindi", "Pakistan", "PSL",
        avg_first_innings=209, avg_low=194, avg_high=224,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.28,  # cricsheet backtest n=18: bat-first dominant (only 28% chase wins)
        notes="Corrected from 199→218→209 after two rounds of bias correction. Fastest PSL surface. Bat-first fortress.",
    ),
    "multan": Venue(
        "multan", "Multan Cricket Stadium", "Multan", "Pakistan", "PSL",
        avg_first_innings=170, avg_low=155, avg_high=185,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="LOW",
        notes="Lower-scoring than expected for a flat pitch.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# T20 Blast — England & Wales  (averages from 3-year cricsheet backtest)
# These averages are also used (×0.833) for The Hundred at same venues.
# ─────────────────────────────────────────────────────────────────────────────
BLAST_VENUES = {
    "edgbaston": Venue(
        "edgbaston", "Edgbaston", "Birmingham", "England", "T20_BLAST",
        avg_first_innings=165, avg_low=145, avg_high=185,
        pitch_type="Swing", dew_factor="NONE", swing_risk="HIGH",
        chase_win_pct=0.49,  # cricsheet backtest n=45: near-neutral (49% chase wins)
        notes="Recalibrated Apr 2026: true avg 165 (was 174). Swing conditions suppress scores.",
    ),
    "old_trafford": Venue(
        "old_trafford", "Emirates Old Trafford", "Manchester", "England", "T20_BLAST",
        avg_first_innings=190, avg_low=165, avg_high=215,
        pitch_type="Variable", dew_factor="NONE", swing_risk="MEDIUM",
        chase_win_pct=0.44,  # cricsheet backtest: bat-first favoured (44% chase wins)
        notes="Recalibrated May 2026: true avg 190 (was 160). Backtest bias +30 — modern pitch plays much flatter.",
    ),
    "kia_oval": Venue(
        "kia_oval", "Kennington Oval", "London", "England", "T20_BLAST",
        avg_first_innings=166, avg_low=146, avg_high=186,
        pitch_type="Flat", dew_factor="LOW", swing_risk="MEDIUM",
        chase_win_pct=0.57,  # cricsheet backtest: slight chase advantage (57% chase wins)
        notes="Recalibrated Apr 2026: true avg 166 (was 176). Good pitch but not as flat as reputation.",
    ),
    "lords": Venue(
        "lords", "Lord's Cricket Ground", "London", "England", "T20_BLAST",
        avg_first_innings=160, avg_low=145, avg_high=175,
        pitch_type="Variable", dew_factor="NONE", swing_risk="MEDIUM",
        chase_win_pct=0.27,  # cricsheet backtest n=26: strong bat-first venue (only 27% chase wins)
        notes="Slope affects batting. Lower scoring. Strong bat-first fortress — only 27% chase wins.",
    ),
    "headingley": Venue(
        "headingley", "Headingley", "Leeds", "England", "T20_BLAST",
        avg_first_innings=211, avg_low=185, avg_high=237,
        pitch_type="Flat", dew_factor="NONE", swing_risk="MEDIUM",
        chase_win_pct=0.31,  # cricsheet backtest n=32: strong bat-first (only 31% chase wins)
        notes="Recalibrated May 2026: true avg 211 (was 178). High-scoring but bat-first dominant — only 31% chase wins.",
    ),
    "trent_bridge": Venue(
        "trent_bridge", "Trent Bridge", "Nottingham", "England", "T20_BLAST",
        avg_first_innings=162, avg_low=147, avg_high=177,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.45,  # cricsheet backtest: slight bat-first edge (45% chase wins)
        notes="Good batting but bat-first slightly favoured — 45% chase wins.",
    ),
    "taunton": Venue(
        "taunton", "Cooper Associates County Ground", "Taunton", "England", "T20_BLAST",
        avg_first_innings=182, avg_low=167, avg_high=197,
        pitch_type="Flat", dew_factor="LOW", swing_risk="MEDIUM",
        notes="Highest-scoring county Blast venue. Flat small ground.",
    ),
    "sophia_gardens": Venue(
        "sophia_gardens", "Sophia Gardens", "Cardiff", "Wales", "T20_BLAST",
        avg_first_innings=179, avg_low=159, avg_high=199,
        pitch_type="Variable", dew_factor="NONE", swing_risk="MEDIUM",
        chase_win_pct=0.35,  # cricsheet backtest: bat-first dominant (35% chase wins)
        notes="Recalibrated May 2026: true avg 179 (was 161). Bat-first venue — only 35% chase wins.",
    ),
    "rose_bowl": Venue(
        "rose_bowl", "Utilita Bowl", "Southampton", "England", "T20_BLAST",
        avg_first_innings=153, avg_low=133, avg_high=173,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        chase_win_pct=0.62,  # cricsheet backtest: chase-friendly (62% chase wins)
        notes="Recalibrated Apr 2026: true avg 153 (was 160). Chase-friendly — 62% chase wins despite swing.",
    ),
    "hove": Venue(
        "hove", "County Ground", "Hove", "England", "T20_BLAST",
        avg_first_innings=185, avg_low=170, avg_high=200,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.41,  # cricsheet backtest: slight bat-first edge (41% chase wins)
        notes="Small flat ground. High-scoring but bat-first slightly favoured — 41% chase wins.",
    ),
    "chelmsford": Venue(
        "chelmsford", "County Ground", "Chelmsford", "England", "T20_BLAST",
        avg_first_innings=186, avg_low=171, avg_high=201,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.64,  # cricsheet backtest: chase-dominant (64% chase wins)
        notes="Highest-scoring English county venue. Chase-dominant — 64% chase wins.",
    ),
    "spitfire_ground": Venue(
        "spitfire_ground", "St Lawrence Ground", "Canterbury", "England", "T20_BLAST",
        avg_first_innings=173, avg_low=158, avg_high=188,
        pitch_type="Variable", dew_factor="NONE", swing_risk="MEDIUM",
        notes="Above-average scoring for an English county ground.",
    ),
    "worcester": Venue(
        "worcester", "County Ground New Road", "Worcester", "England", "T20_BLAST",
        avg_first_innings=174, avg_low=159, avg_high=189,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        notes="Riverside ground. Variable conditions.",
    ),
    "northampton": Venue(
        "northampton", "County Ground", "Northampton", "England", "T20_BLAST",
        avg_first_innings=177, avg_low=162, avg_high=192,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        notes="Good batting venue.",
    ),
    "riverside": Venue(
        "riverside", "Riverside Ground", "Chester-le-Street", "England", "T20_BLAST",
        avg_first_innings=170, avg_low=155, avg_high=185,
        pitch_type="Variable", dew_factor="NONE", swing_risk="MEDIUM",
        notes="Durham ground. Northern conditions.",
    ),
    "grace_road": Venue(
        "grace_road", "Grace Road", "Leicester", "England", "T20_BLAST",
        avg_first_innings=169, avg_low=154, avg_high=184,
        pitch_type="Variable", dew_factor="NONE", swing_risk="MEDIUM",
        chase_win_pct=0.67,  # cricsheet backtest: chase-dominant (67% chase wins)
        notes="Midlands county ground. Chase-dominant — 67% chase wins.",
    ),
    "county_bristol": Venue(
        "county_bristol", "County Ground", "Bristol", "England", "T20_BLAST",
        avg_first_innings=165, avg_low=150, avg_high=180,
        pitch_type="Swing", dew_factor="NONE", swing_risk="HIGH",
        notes="Western conditions. Swing-friendly.",
    ),
    "county_derby": Venue(
        "county_derby", "County Ground", "Derby", "England", "T20_BLAST",
        avg_first_innings=186, avg_low=171, avg_high=201,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.29,  # cricsheet backtest: strong bat-first venue (only 29% chase wins)
        notes="High-scoring Midlands ground. Strong bat-first venue — only 29% chase wins.",
    ),
    "merchant_northwood": Venue(
        "merchant_northwood", "Merchant Taylors' School Ground", "Northwood", "England", "T20_BLAST",
        avg_first_innings=184, avg_low=169, avg_high=199,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        notes="Alternative Middlesex venue.",
    ),
    "county_cheltenham": Venue(
        "county_cheltenham", "Cheltenham College Ground", "Cheltenham", "England", "T20_BLAST",
        avg_first_innings=181, avg_low=166, avg_high=196,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        notes="Festival ground. Flat and quick.",
    ),
}

# The Hundred uses the same venue keys as T20 Blast (edgbaston, headingley, etc.)
# The FORMAT_MULTIPLIER in config.py (0.833) automatically scales T20 avgs to 100-ball.

# ─────────────────────────────────────────────────────────────────────────────
# CPL — Caribbean  (averages from 3-year cricsheet backtest, Apr 2026)
# ─────────────────────────────────────────────────────────────────────────────
CPL_VENUES = {
    "brian_lara": Venue(
        "brian_lara", "Brian Lara Stadium", "Tarouba", "Trinidad", "CPL",
        avg_first_innings=168, avg_low=153, avg_high=183,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="NONE",
        chase_win_pct=0.67,  # cricsheet backtest: chase-dominant (67% chase wins, dew-heavy)
        notes="Flat CPL venue. Chase-dominant (67%) with strong night dew.",
    ),
    "kensington_oval": Venue(
        "kensington_oval", "Kensington Oval", "Bridgetown", "Barbados", "CPL",
        avg_first_innings=174, avg_low=159, avg_high=189,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="LOW",
        notes="Iconic venue. Sea breeze affects batting.",
    ),
    "providence": Venue(
        "providence", "Providence Stadium", "Georgetown", "Guyana", "CPL",
        avg_first_innings=164, avg_low=149, avg_high=179,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="NONE",
        notes="Humid conditions. Night dew significant.",
    ),
    "sabina_park": Venue(
        "sabina_park", "Sabina Park", "Kingston", "Jamaica", "CPL",
        avg_first_innings=162, avg_low=147, avg_high=177,
        pitch_type="Bounce", dew_factor="LOW", swing_risk="LOW",
        notes="Pace-friendly pitch.",
    ),
    "warner_park": Venue(
        "warner_park", "Warner Park", "Basseterre", "St Kitts", "CPL",
        avg_first_innings=188, avg_low=173, avg_high=203,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="NONE",
        notes="Highest-scoring CPL venue. Very flat pitch.",
    ),
    "darren_sammy": Venue(
        "darren_sammy", "Daren Sammy National Cricket Stadium", "Gros Islet", "St Lucia", "CPL",
        avg_first_innings=177, avg_low=162, avg_high=192,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="NONE",
        notes="St Lucia. Caribbean conditions.",
    ),
    "sir_vivian_richards": Venue(
        "sir_vivian_richards", "Sir Vivian Richards Stadium", "North Sound", "Antigua", "CPL",
        avg_first_innings=162, avg_low=147, avg_high=177,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="LOW",
        chase_win_pct=0.67,  # cricsheet backtest: chase-dominant (67% chase wins)
        notes="Antigua venue. Chase-dominant — 67% chase wins.",
    ),
    "queens_park_oval": Venue(
        "queens_park_oval", "Queen's Park Oval", "Port of Spain", "Trinidad", "CPL",
        avg_first_innings=166, avg_low=151, avg_high=181,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="NONE",
        notes="Historic Trinidad venue.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# ILT20 — UAE  (averages from 3-year cricsheet backtest, Apr 2026)
# ─────────────────────────────────────────────────────────────────────────────
ILT20_VENUES = {
    "dubai_international": Venue(
        "dubai_international", "Dubai International Cricket Stadium", "Dubai", "UAE", "ILT20",
        avg_first_innings=160, avg_low=145, avg_high=175,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="NONE",
        chase_win_pct=0.65,  # cricsheet backtest n=46: chase-dominant (65% chase wins, night dew)
        notes="Most-used ILT20 venue. Night dew from over 10. Chase-dominant — 65% chase wins.",
    ),
    "sharjah": Venue(
        "sharjah", "Sharjah Cricket Stadium", "Sharjah", "UAE", "ILT20",
        avg_first_innings=158, avg_low=138, avg_high=178,
        pitch_type="Spin", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.73,  # cricsheet backtest n=22: strongly chase-dominant (73% chase wins)
        notes="Recalibrated Apr 2026: true avg 158. Strongly chase-dominant — 73% chase wins.",
    ),
    "zayed_abu_dhabi": Venue(
        "zayed_abu_dhabi", "Zayed Cricket Stadium", "Abu Dhabi", "UAE", "ILT20",
        avg_first_innings=164, avg_low=149, avg_high=179,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="NONE",
        notes="Better batting surface than Dubai.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# SA20 — South Africa  (averages from 3-year cricsheet backtest, Apr 2026)
# ─────────────────────────────────────────────────────────────────────────────
SA20_VENUES = {
    "newlands": Venue(
        "newlands", "Newlands", "Cape Town", "South Africa", "SA20",
        avg_first_innings=161, avg_low=146, avg_high=176,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        notes="Cape Doctor wind -8 runs when 30+ km/h.",
    ),
    "wanderers": Venue(
        "wanderers", "Wanderers Stadium", "Johannesburg", "South Africa", "SA20",
        avg_first_innings=166, avg_low=151, avg_high=181,
        pitch_type="Flat", dew_factor="LOW", swing_risk="NONE",
        altitude_m=1700,
        notes="High altitude but not as high-scoring as expected.",
    ),
    "kingsmead": Venue(
        "kingsmead", "Kingsmead", "Durban", "South Africa", "SA20",
        avg_first_innings=171, avg_low=151, avg_high=191,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="LOW",
        chase_win_pct=0.29,  # cricsheet backtest: strong bat-first venue (only 29% chase wins)
        notes="Recalibrated Apr 2026: true avg 171. Strong bat-first venue — only 29% chase wins despite dew.",
    ),
    "st_georges": Venue(
        "st_georges", "St George's Park", "Gqeberha", "South Africa", "SA20",
        avg_first_innings=166, avg_low=151, avg_high=181,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        notes="Sea breeze. Tricky conditions.",
    ),
    "supersport_centurion": Venue(
        "supersport_centurion", "SuperSport Park", "Centurion", "South Africa", "SA20",
        avg_first_innings=177, avg_low=162, avg_high=192,
        pitch_type="Flat", dew_factor="LOW", swing_risk="NONE",
        chase_win_pct=0.40,  # cricsheet backtest: bat-first favoured (only 40% chase wins)
        notes="Best batting SA20 venue. Bat-first favoured — only 40% chase wins.",
    ),
    "boland_park": Venue(
        "boland_park", "Boland Park", "Paarl", "South Africa", "SA20",
        avg_first_innings=165, avg_low=150, avg_high=180,
        pitch_type="Variable", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.40,  # cricsheet backtest: bat-first favoured (40% chase wins)
        notes="Paarl valley conditions. Bat-first favoured — 40% chase wins.",
    ),
    "diamond_oval": Venue(
        "diamond_oval", "Diamond Oval", "Kimberley", "South Africa", "SA20",
        avg_first_innings=176, avg_low=161, avg_high=191,
        pitch_type="Flat", dew_factor="LOW", swing_risk="NONE",
        altitude_m=1200,
        notes="High altitude. Good batting.",
    ),
    "buffalo_park": Venue(
        "buffalo_park", "Buffalo Park", "East London", "South Africa", "SA20",
        avg_first_innings=165, avg_low=150, avg_high=180,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        notes="East London coastal venue.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# BBL — Australia  (averages from 3-year cricsheet backtest, Apr 2026)
# ─────────────────────────────────────────────────────────────────────────────
BBL_VENUES = {
    "mcg": Venue(
        "mcg", "Melbourne Cricket Ground", "Melbourne", "Australia", "BBL",
        avg_first_innings=149, avg_low=129, avg_high=169,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="NONE",
        ground_size="LARGE",
        chase_win_pct=0.75,  # cricsheet backtest n=12: strongly chase-dominant (75% chase wins)
        notes="Recalibrated Apr 2026: true avg 149. Massive ground but chase-dominant — 75% chase wins.",
    ),
    "scg": Venue(
        "scg", "Sydney Cricket Ground", "Sydney", "Australia", "BBL",
        avg_first_innings=171, avg_low=156, avg_high=186,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="NONE",
        notes="Good batting surface.",
    ),
    "gabba": Venue(
        "gabba", "The Gabba", "Brisbane", "Australia", "BBL",
        avg_first_innings=180, avg_low=160, avg_high=200,
        pitch_type="Flat", dew_factor="LOW", swing_risk="NONE",
        chase_win_pct=0.64,  # cricsheet backtest: chase-dominant (64% chase wins)
        notes="Recalibrated Apr 2026: true avg 180. High-scoring. Chase-dominant — 64% chase wins.",
    ),
    "optus_perth": Venue(
        "optus_perth", "Optus Stadium", "Perth", "Australia", "BBL",
        avg_first_innings=156, avg_low=136, avg_high=176,
        pitch_type="Flat", dew_factor="LOW", swing_risk="NONE",
        chase_win_pct=0.61,  # cricsheet backtest: chase-favoured (61% chase wins)
        notes="Recalibrated Apr 2026: true avg 156. Large ground but chase-favoured — 61% chase wins.",
    ),
    "adelaide_oval": Venue(
        "adelaide_oval", "Adelaide Oval", "Adelaide", "Australia", "BBL",
        avg_first_innings=175, avg_low=160, avg_high=190,
        pitch_type="Variable", dew_factor="LOW", swing_risk="NONE",
        chase_win_pct=0.64,  # cricsheet backtest: chase-dominant (64% chase wins)
        notes="Day-night changes significant. Chase-dominant — 64% chase wins.",
    ),
    "manuka_oval": Venue(
        "manuka_oval", "Manuka Oval", "Canberra", "Australia", "BBL",
        avg_first_innings=163, avg_low=148, avg_high=178,
        pitch_type="Variable", dew_factor="LOW", swing_risk="NONE",
        altitude_m=570,
        notes="Higher altitude. Ball carries well.",
    ),
    "docklands": Venue(
        "docklands", "Marvel Stadium", "Melbourne", "Australia", "BBL",
        avg_first_innings=165, avg_low=150, avg_high=180,
        pitch_type="Flat", dew_factor="NONE", swing_risk="NONE",
        chase_win_pct=0.82,  # cricsheet backtest n=11: strongly chase-dominant (82% chase wins, roof venue)
        notes="Roof = no dew. Consistent pitch. Strongly chase-dominant — 82% chase wins.",
    ),
    "heritage_bank": Venue(
        "heritage_bank", "Heritage Bank Stadium", "Gold Coast", "Australia", "BBL",
        avg_first_innings=170, avg_low=155, avg_high=185,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="NONE",
        notes="Humid Queensland. Night dew factor.",
    ),
    "bellerive": Venue(
        "bellerive", "Bellerive Oval", "Hobart", "Australia", "BBL",
        avg_first_innings=168, avg_low=153, avg_high=183,
        pitch_type="Variable", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.59,  # cricsheet backtest: slight chase advantage (59% chase wins)
        notes="Tasmanian conditions. Slight chase advantage — 59% chase wins.",
    ),
    "sydney_showground": Venue(
        "sydney_showground", "Sydney Showground Stadium", "Sydney", "Australia", "BBL",
        avg_first_innings=168, avg_low=153, avg_high=183,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.30,  # cricsheet backtest: bat-first dominant (only 30% chase wins)
        notes="Alternate Sydney venue. Bat-first dominant — only 30% chase wins.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# MLC — USA  (averages from 3-year cricsheet backtest, Apr 2026)
# ─────────────────────────────────────────────────────────────────────────────
MLC_VENUES = {
    "grand_prairie": Venue(
        "grand_prairie", "Grand Prairie Stadium", "Grand Prairie TX", "USA", "MLC",
        avg_first_innings=177, avg_low=157, avg_high=197,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="NONE",
        notes="Recalibrated Apr 2026: true avg 177 (was 187). Still above MLC avg but not extreme.",
    ),
    "church_street_park": Venue(
        "church_street_park", "Church Street Park", "Morrisville NC", "USA", "MLC",
        avg_first_innings=154, avg_low=139, avg_high=169,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.71,  # cricsheet backtest: chase-dominant (71% chase wins)
        notes="Lowest-scoring MLC venue. Chase-dominant — 71% chase wins despite humid NC conditions.",
    ),
    "central_broward": Venue(
        "central_broward", "Central Broward Regional Park", "Fort Lauderdale FL", "USA", "MLC",
        avg_first_innings=147, avg_low=132, avg_high=162,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="NONE",
        notes="Florida. Lowest-scoring MLC venue.",
    ),
    "oakland_coliseum": Venue(
        "oakland_coliseum", "Oakland Coliseum", "Oakland CA", "USA", "MLC",
        avg_first_innings=194, avg_low=179, avg_high=209,
        pitch_type="Flat", dew_factor="LOW", swing_risk="NONE",
        chase_win_pct=0.33,  # cricsheet backtest: bat-first dominant (only 33% chase wins)
        notes="Highest-scoring MLC venue. Fast outfield but bat-first dominant — only 33% chase wins.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# Indian State Leagues
# ─────────────────────────────────────────────────────────────────────────────
STATE_VENUES = {
    "tnpl_chidambaram": Venue(
        "tnpl_chidambaram", "MA Chidambaram Stadium", "Chennai", "India", "TNPL",
        avg_first_innings=163, avg_low=155, avg_high=172,
        pitch_type="Spin", dew_factor="LOW", swing_risk="NONE",
        notes="TNPL. Almost zero sharp money. Edge = massive.",
    ),
    "ksca_chinnaswamy": Venue(
        "ksca_chinnaswamy", "M. Chinnaswamy Stadium (KSCA)", "Bangalore", "India", "STATE",
        avg_first_innings=179, avg_low=170, avg_high=188,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="NONE",
        notes="KSCA. Bangalore flat pitch. Edge = enormous.",
    ),
    "mca_wankhede": Venue(
        "mca_wankhede", "Wankhede Stadium (MCA)", "Mumbai", "India", "STATE",
        avg_first_innings=176, avg_low=168, avg_high=185,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="NONE",
        notes="MCA. Zero institutional money.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# Master lookup — normalised venue name → Venue object
# ─────────────────────────────────────────────────────────────────────────────
VENUE_DATABASE: dict[str, Venue] = {
    **IPL_VENUES,
    **PSL_VENUES,
    **BLAST_VENUES,
    **CPL_VENUES,
    **ILT20_VENUES,
    **SA20_VENUES,
    **BBL_VENUES,
    **MLC_VENUES,
    **STATE_VENUES,
    # ── Legacy / alternate key aliases ──────────────────────────────────────
    # These ensure lookup works regardless of which key the caller generates.
    "arun_jaitley":            IPL_VENUES["feroz_shah_kotla"],
    "ma_chidambaram":          IPL_VENUES["chepauk"],
    "national_stadium_karachi": PSL_VENUES["karachi_nsc"],
    "gaddafi_lahore":          PSL_VENUES["gaddafi"],
    "multan_stadium":          PSL_VENUES["multan"],
    "perth_stadium":           BBL_VENUES["optus_perth"],
    "marvel_stadium":          BBL_VENUES["docklands"],
    "metricon_stadium":        BBL_VENUES["heritage_bank"],
    "the_oval":                BLAST_VENUES["kia_oval"],
    "utilita_bowl":            BLAST_VENUES["rose_bowl"],
    "county_ground_somerset":  BLAST_VENUES["taunton"],
    "spitfire_ground":         BLAST_VENUES["spitfire_ground"],
    "supersport_park":         SA20_VENUES["supersport_centurion"],
    "national_cricket_centre": CPL_VENUES["brian_lara"],
}


def get_venue(venue_key: str) -> Venue | None:
    """Case-insensitive lookup with partial-match fallback."""
    key = venue_key.lower().replace(" ", "_").replace("-", "_")
    if key in VENUE_DATABASE:
        return VENUE_DATABASE[key]
    for k, v in VENUE_DATABASE.items():
        if key in k or k in key:
            return v
    return None
