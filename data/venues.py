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
        avg_first_innings=215, avg_low=200, avg_high=230,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="NONE",
        altitude_m=920, chase_win_pct=0.62,
        notes="Highest-scoring IPL venue. Batter's paradise — flat pitch, short square boundaries "
              "(67-70m), fast outfield, 920m altitude (ball carries further). Teams post 220+ regularly. "
              "Death economy 15+ runs/over norm. Spinners ineffective (no grip/turn). "
              "Capacity 35,000 (reduced from 38,000 post-2025 stampede protocols). "
              "RCB home (5/7 games here, 2 at Raipur). RCB scored 250/3 vs CSK here in IPL 2026.",
    ),
    "feroz_shah_kotla": Venue(
        "feroz_shah_kotla", "Arun Jaitley Stadium", "Delhi", "India", "IPL",
        avg_first_innings=205, avg_low=190, avg_high=220,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="NONE",
        chase_win_pct=0.60,
        notes="HIGH-SCORING venue post-2023 renovation. Avg 195-220 — one of highest in IPL. "
              "Square 66-68m, straight 75-77m. Good pace and bounce. "
              "SRH scored 278/3 here in 2025 (ground record). "
              "IPL 2024 scoring rate 11.2 runs/over — highest of any IPL ground. "
              "Heavy dew — teams strongly prefer bowling first. 2026: 7/8 matches chased. "
              "DC scored 264/2, PBKS chased 265/4 here — highest successful chase in IPL history.",
    ),
    "wankhede": Venue(
        "wankhede", "Wankhede Stadium", "Mumbai", "India", "IPL",
        avg_first_innings=193, avg_low=178, avg_high=208,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="LOW",
        chase_win_pct=0.62,
        notes="Flat pitch, good bounce and true carry. Short square boundaries (65-67m). "
              "Avg 185-205. Pacers get early swing but surface flattens. "
              "HEAVY DEW — one of worst dew-affected venues. Chasing teams won 67/123 IPL matches here. "
              "Teams strongly prefer bowling first. Spinners struggle in 2nd innings (slippery ball).",
    ),
    "eden_gardens": Venue(
        "eden_gardens", "Eden Gardens", "Kolkata", "India", "IPL",
        avg_first_innings=190, avg_low=175, avg_high=205,
        pitch_type="Spin", dew_factor="MEDIUM", swing_risk="LOW",
        chase_win_pct=0.58,
        notes="India's oldest stadium (1864), 66,000 cap. Evolved from spin-friendly to high-scoring. "
              "Avg 180-200, 200+ possible. Short square boundaries (63-64m), straight 73m. "
              "New ball swings in cooler conditions near river. Dew sets in evening — teams prefer chasing. "
              "KKR record: 55W/42L in 99 IPL matches here. Still some spin assistance in middle overs.",
    ),
    "ekana": Venue(
        "ekana", "Bharat Ratna Shri Atal Bihari Vajpayee Ekana Stadium", "Lucknow", "India", "IPL",
        avg_first_innings=153, avg_low=138, avg_high=168,
        pitch_type="Variable", dew_factor="HIGH", swing_risk="NONE",
        chase_win_pct=0.55,
        notes="MOST BOWLER-FRIENDLY venue in IPL 2026. IPL 2026 avg 153 — lowest of all venues. "
              "Low, slow pitch — ball skids through low, hard to get under for sixes. "
              "Shot-making difficult. LSG only team yet to score 200+ here in IPL 2026. "
              "Spinners effective as match progresses (low bounce keeps ball down). "
              "Heavy dew in evening — aids batting side 2nd innings. Teams prefer bowling first. "
              "2025: chasing teams won 6/8 here.",
    ),
    "sawai_mansingh": Venue(
        "sawai_mansingh", "Sawai Mansingh Stadium", "Jaipur", "India", "IPL",
        avg_first_innings=183, avg_low=168, avg_high=198,
        pitch_type="Spin", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.55,
        notes="Small ground (~30,000 cap). Short square boundaries (65-67m). "
              "Avg 175-195. Balanced — good batting surface that offers turn as match progresses. "
              "Leg-spinners particularly effective. Pace gets early movement. "
              "Moderate dew (Rajasthan's dry climate limits it vs coastal venues). "
              "Afternoon matches very hot (40°C+) — affects 2nd innings scoring rate. RR home fortress.",
    ),
    "narendra_modi": Venue(
        "narendra_modi", "Narendra Modi Stadium", "Ahmedabad", "India", "IPL",
        avg_first_innings=195, avg_low=180, avg_high=210,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="NONE",
        ground_size="LARGE",
        chase_win_pct=0.50,
        notes="World's largest cricket stadium (1,32,000 cap). IPL 2026 Final venue (May 31). "
              "Blend of red+black soil — batting paradise that evolves as game progresses. Avg 195+. "
              "Large boundaries (sq 70-72m, str 78-82m) offset some batting advantage. "
              "HEAVY DEW — decisive factor. Temp drops from 35-40°C day to 24-26°C night. "
              "Teams strongly prefer bowling first. Rashid Khan very effective here for GT. "
              "GT record: 14W/11L in 25 matches. Also hosted 2023 WC Final and 2026 T20 WC Final.",
    ),
    "chepauk": Venue(
        "chepauk", "MA Chidambaram Stadium", "Chennai", "India", "IPL",
        avg_first_innings=158, avg_low=143, avg_high=173,
        pitch_type="Spin", dew_factor="LOW", swing_risk="NONE",
        chase_win_pct=0.45,
        notes="Most spin-friendly IPL venue. LOWEST-scoring aside from Ekana. Avg 150-165. "
              "Black soil (clay) — significant grip and turn, especially 2nd innings. Slow outfield. "
              "Boundaries large (sq 68-70m, str 75-77m). TOSS: teams prefer BATTING FIRST "
              "(2nd innings harder when pitch turns). Minimal dew (Chennai dry heat). "
              "Death economy ~10 runs/over — lowest any IPL ground. Only 11 sixes/match avg. "
              "Right-arm bowlers: 745 wkts here vs 277 left-arm. No team has reached 250 at Chepauk.",
    ),
    "mullanpur": Venue(
        "mullanpur", "Maharaja Yadavindra Singh International Cricket Stadium", "Mullanpur", "India", "IPL",
        avg_first_innings=193, avg_low=178, avg_high=208,
        pitch_type="Variable", dew_factor="HIGH", swing_risk="LOW",
        chase_win_pct=0.75,
        notes="PBKS primary home (New Chandigarh, 26,000 cap). Batting-friendly dual-soil pitch "
              "(creates variation across square). Long boundaries (sq 72-75m, str 78-80m) but quick outfield. "
              "Avg 185+. Pace gets early swing/seam. Spinners variable (dual soil — some turn, some straight). "
              "HEAVY DEW — strongest dew effect in tournament. Toss critical. "
              "Hosting Eliminator (May 27) and Q2 (May 29) playoffs. 2026: 75% chase wins.",
    ),
    "himachal": Venue(
        "himachal", "HPCA Stadium (Dharamsala)", "Dharamsala", "India", "IPL",
        avg_first_innings=197, avg_low=182, avg_high=212,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        altitude_m=1457, chase_win_pct=0.52,
        notes="PBKS secondary home. World's highest cricket stadium (1457m, Himalayas). "
              "Avg 190-205 — both IPL 2026 matches crossed 200. Balanced, lively surface. "
              "True pace, consistent bounce. High altitude: ball travels further, extra carry/bounce/swing. "
              "Spinners gain grip as match progresses. Leg-spin effective in 2nd innings. "
              "Boundaries sq 68-70m, str 74-76m. Hosting Q1 playoff (May 26). "
              "DAY GAME VENUE (3:30 PM IST = 10:00 GMT): no dew, traditional conditions. "
              "Day games favour bat-first (5W/1L historically). 2026 chase wins were both NIGHT games. "
              "TOSS: chasing preferred overall but day games reverse this — bat first in day games.",
    ),
    "barsapara": Venue(
        "barsapara", "Barsapara Cricket Stadium", "Guwahati", "India", "IPL",
        avg_first_innings=150, avg_low=135, avg_high=165,
        pitch_type="Bounce", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.50,
        notes="RR secondary home 2026 (hosts first 3 RR home fixtures, matches 3/13/16). "
              "Low-scoring — IPL 2026 avg ~150. True pace and bounce, unpredictable surface "
              "(still building IPL identity). Pace bowlers get early movement and carry. "
              "Humid climate, moderate dew in evening games. No clear toss pattern yet. "
              "Match 3: RR beat CSK by 8 wkts (CSK 127, RR 128/2). Match 13: RR beat MI by 27 runs.",
    ),
    "raipur": Venue(
        "raipur", "Shaheed Veer Narayan Singh International Stadium", "Raipur", "India", "IPL",
        avg_first_innings=192, avg_low=177, avg_high=207,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="NONE",
        chase_win_pct=0.60,
        notes="RCB secondary home (2/7 home games — matches 54, 57). Large stadium (65,000 cap). "
              "Batting-friendly, true bounce and even carry — stroke-makers thrive. "
              "Avg 190-195+. Pace gets early bounce/swing but settles after 4-5 overs. "
              "Heavy dew — major factor, strongly favours chasing in evening games. "
              "RCB won both matches here in IPL 2026 (beat MI last ball Match 54, beat KKR Match 57).",
    ),
    "rajiv_gandhi": Venue(
        "rajiv_gandhi", "Rajiv Gandhi International Stadium", "Hyderabad", "India", "IPL",
        avg_first_innings=183, avg_low=168, avg_high=198,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.33,
        notes="SRH home (55,000 cap). Batting-friendly with pace assistance. Avg 175-195. "
              "Black-cotton soil — good pace and bounce, fast outfield. "
              "New ball gets movement but surface quickly becomes batter-friendly. "
              "SRH scored 287/3 here in 2024 (IPL all-time record). "
              "Dew significant in evening matches. Teams prefer bowling first. "
              "2026: strong BAT-FIRST venue (67% bat-first wins — chase_win_pct only 33%). "
              "SRH have made this a fortress when batting first.",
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
        avg_first_innings=176, avg_low=156, avg_high=196,
        pitch_type="Spin", dew_factor="MEDIUM", swing_risk="LOW",
        chase_win_pct=0.59,
        notes="cricsheet n=62 (2022-2026): avg 177, chase 53%. 2026 season (22 matches): avg 176, 59% chase.",
    ),
    "gaddafi": Venue(
        "gaddafi", "Gaddafi Stadium", "Lahore", "Pakistan", "PSL",
        avg_first_innings=181, avg_low=161, avg_high=201,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.68,
        notes="cricsheet n=71 (2022-2026): avg 180, chase trend accelerating. 2026 (21 matches): 71% chase wins.",
    ),
    "rawalpindi": Venue(
        "rawalpindi", "Rawalpindi Cricket Stadium", "Rawalpindi", "Pakistan", "PSL",
        avg_first_innings=212, avg_low=197, avg_high=227,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.22,
        notes="cricsheet n=36: bat-first fortress. 2025 (11 innings): avg 212, 82% bat-first wins. Fastest PSL surface.",
    ),
    "multan": Venue(
        "multan", "Multan Cricket Stadium", "Multan", "Pakistan", "PSL",
        avg_first_innings=170, avg_low=155, avg_high=185,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="LOW",
        chase_win_pct=0.38,
        notes="cricsheet n=16: bat-first dominant (62.5% bat-first wins). Avg ~170 consistent across seasons.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# T20 Blast — England & Wales  (averages from 3-year cricsheet backtest)
# These averages are also used (×0.833) for The Hundred at same venues.
# ─────────────────────────────────────────────────────────────────────────────
BLAST_VENUES = {
    "edgbaston": Venue(
        "edgbaston", "Edgbaston", "Birmingham", "England", "T20_BLAST",
        avg_first_innings=157, avg_low=142, avg_high=172,
        pitch_type="Swing", dew_factor="NONE", swing_risk="HIGH",
        chase_win_pct=0.43,  # T20+IT20 n=199: 43.2% — bat-first favoured
        notes="T20+IT20 n=199: avg 157, bat-first favoured (43% chase). Swing conditions help first innings.",
    ),
    "old_trafford": Venue(
        "old_trafford", "Emirates Old Trafford", "Manchester", "England", "T20_BLAST",
        avg_first_innings=152, avg_low=137, avg_high=167,
        pitch_type="Variable", dew_factor="NONE", swing_risk="MEDIUM",
        chase_win_pct=0.52,  # T20+IT20 n=136: 51.5% — near neutral
        notes="T20+IT20 n=136: avg 152, near-neutral (52% chase). Previous 190 was heavily biased outlier.",
    ),
    "kia_oval": Venue(
        "kia_oval", "Kennington Oval", "London", "England", "T20_BLAST",
        avg_first_innings=157, avg_low=142, avg_high=172,
        pitch_type="Flat", dew_factor="LOW", swing_risk="MEDIUM",
        chase_win_pct=0.54,  # T20+IT20 n=162: 54.3% — slightly chase-friendly
        notes="T20+IT20 n=162: avg 157, slightly chase-friendly (54%). Good batting surface.",
    ),
    "lords": Venue(
        "lords", "Lord's Cricket Ground", "London", "England", "T20_BLAST",
        avg_first_innings=152, avg_low=137, avg_high=167,
        pitch_type="Variable", dew_factor="NONE", swing_risk="MEDIUM",
        chase_win_pct=0.46,  # T20+IT20 n=105: 45.7% — near-neutral, slight bat-first edge
        notes="T20+IT20 n=105: avg 152, near-neutral (46% chase). Slope affects batting. Previous 27% was tiny sample.",
    ),
    "headingley": Venue(
        "headingley", "Headingley", "Leeds", "England", "T20_BLAST",
        avg_first_innings=166, avg_low=151, avg_high=181,
        pitch_type="Flat", dew_factor="NONE", swing_risk="MEDIUM",
        chase_win_pct=0.36,  # T20+IT20 n=130: 36.2% — strong bat-first venue
        notes="T20+IT20 n=130: avg 166, strong bat-first venue (36% chase). Previous 211 was outlier.",
    ),
    "trent_bridge": Venue(
        "trent_bridge", "Trent Bridge", "Nottingham", "England", "T20_BLAST",
        avg_first_innings=159, avg_low=144, avg_high=174,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.47,  # T20+IT20 n=144: 46.5% — near neutral, slight bat-first edge
        notes="T20+IT20 n=144: avg 159, near-neutral (47% chase). Good batting surface.",
    ),
    "taunton": Venue(
        "taunton", "Cooper Associates County Ground", "Taunton", "England", "T20_BLAST",
        avg_first_innings=166, avg_low=151, avg_high=181,
        pitch_type="Flat", dew_factor="LOW", swing_risk="MEDIUM",
        chase_win_pct=0.49,  # T20+IT20 n=61: 49.2% — near neutral
        notes="T20+IT20 n=61: avg 166, near-neutral (49% chase). Good Somerset batting venue.",
    ),
    "sophia_gardens": Venue(
        "sophia_gardens", "Sophia Gardens", "Cardiff", "Wales", "T20_BLAST",
        avg_first_innings=148, avg_low=133, avg_high=163,
        pitch_type="Variable", dew_factor="NONE", swing_risk="MEDIUM",
        chase_win_pct=0.52,  # T20+IT20 n=122: 51.6% — near neutral
        notes="T20+IT20 n=122: avg 148, near-neutral (52% chase). Lower-scoring Welsh venue.",
    ),
    "rose_bowl": Venue(
        "rose_bowl", "Utilita Bowl", "Southampton", "England", "T20_BLAST",
        avg_first_innings=154, avg_low=139, avg_high=169,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        chase_win_pct=0.45,  # T20+IT20 n=155: 45.2% — slight bat-first edge
        notes="T20+IT20 n=155: avg 154, slight bat-first edge (45% chase). Swing suppresses chasing.",
    ),
    "hove": Venue(
        "hove", "County Ground", "Hove", "England", "T20_BLAST",
        avg_first_innings=164, avg_low=149, avg_high=179,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.55,  # T20+IT20 n=55: 54.5% — slightly chase-friendly
        notes="T20+IT20 n=55: avg 164, slightly chase-friendly (55%). Flat coastal ground.",
    ),
    "chelmsford": Venue(
        "chelmsford", "County Ground", "Chelmsford", "England", "T20_BLAST",
        avg_first_innings=167, avg_low=152, avg_high=182,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.55,  # T20+IT20 n=55: 54.5% — slightly chase-friendly
        notes="T20+IT20 n=55: avg 167, slightly chase-friendly (55%). Flat Essex ground.",
    ),
    "spitfire_ground": Venue(
        "spitfire_ground", "St Lawrence Ground", "Canterbury", "England", "T20_BLAST",
        avg_first_innings=171, avg_low=156, avg_high=186,
        pitch_type="Variable", dew_factor="NONE", swing_risk="MEDIUM",
        chase_win_pct=0.46,  # T20+IT20 n=78: 46.2% — slight bat-first edge
        notes="T20+IT20 n=78: avg 171, slight bat-first edge (46% chase). Kent's Canterbury ground.",
    ),
    "worcester": Venue(
        "worcester", "County Ground New Road", "Worcester", "England", "T20_BLAST",
        avg_first_innings=165, avg_low=150, avg_high=180,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        chase_win_pct=0.59,  # T20+IT20 n=39: 59.0% — chase-friendly
        notes="T20+IT20 n=39: avg 165, chase-friendly (59%). Riverside ground with variable conditions.",
    ),
    "northampton": Venue(
        "northampton", "County Ground", "Northampton", "England", "T20_BLAST",
        avg_first_innings=172, avg_low=157, avg_high=187,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.40,  # T20+IT20 n=40: 40.0% — bat-first favoured
        notes="T20+IT20 n=40: avg 172, bat-first favoured (40% chase). Northants home fortress.",
    ),
    "riverside": Venue(
        "riverside", "Riverside Ground", "Chester-le-Street", "England", "T20_BLAST",
        avg_first_innings=156, avg_low=141, avg_high=171,
        pitch_type="Variable", dew_factor="NONE", swing_risk="MEDIUM",
        chase_win_pct=0.51,  # T20+IT20 n=99: 50.5% — near neutral
        notes="T20+IT20 n=99: avg 156, near-neutral (51% chase). Durham northern ground.",
    ),
    "grace_road": Venue(
        "grace_road", "Grace Road", "Leicester", "England", "T20_BLAST",
        avg_first_innings=164, avg_low=149, avg_high=179,
        pitch_type="Variable", dew_factor="NONE", swing_risk="MEDIUM",
        chase_win_pct=0.60,  # T20+IT20 n=75: 60.0% — chase-friendly
        notes="T20+IT20 n=75: avg 164, chase-friendly (60%). Leicestershire home ground.",
    ),
    "county_bristol": Venue(
        "county_bristol", "County Ground", "Bristol", "England", "T20_BLAST",
        avg_first_innings=163, avg_low=148, avg_high=178,
        pitch_type="Swing", dew_factor="NONE", swing_risk="HIGH",
        chase_win_pct=0.58,  # T20+IT20 n=40: 57.5% — slightly chase-friendly
        notes="T20+IT20 n=40: avg 163, slightly chase-friendly (58%). Western swing conditions.",
    ),
    "county_derby": Venue(
        "county_derby", "County Ground", "Derby", "England", "T20_BLAST",
        avg_first_innings=168, avg_low=153, avg_high=183,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.60,  # T20+IT20 n=35: 60.0% — chase-friendly (previous 29% was tiny sample)
        notes="T20+IT20 n=35: avg 168, chase-friendly (60%). Previous 29% was incorrect tiny sample.",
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
        avg_first_innings=145, avg_low=130, avg_high=160,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="NONE",
        chase_win_pct=0.60,  # T20+IT20 n=67 (both variants): 59.7% chase
        notes="T20+IT20 n=67: avg 145, chase-friendly (60%). Lower-scoring than expected.",
    ),
    "kensington_oval": Venue(
        "kensington_oval", "Kensington Oval", "Bridgetown", "Barbados", "CPL",
        avg_first_innings=157, avg_low=142, avg_high=172,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="LOW",
        chase_win_pct=0.43,  # T20+IT20 n=79 (both variants): 43% — bat-first edge
        notes="T20+IT20 n=79: avg 157, bat-first edge (43% chase). Sea breeze suppresses chasing.",
    ),
    "providence": Venue(
        "providence", "Providence Stadium", "Georgetown", "Guyana", "CPL",
        avg_first_innings=151, avg_low=136, avg_high=166,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="NONE",
        chase_win_pct=0.51,  # T20+IT20 n=103 (both variants): 50.5% — near neutral
        notes="T20+IT20 n=103: avg 151, near-neutral (51% chase).",
    ),
    "sabina_park": Venue(
        "sabina_park", "Sabina Park", "Kingston", "Jamaica", "CPL",
        avg_first_innings=158, avg_low=143, avg_high=173,
        pitch_type="Bounce", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.48,  # T20+IT20 n=29: 48.3% — near neutral
        notes="T20+IT20 n=29: avg 158, near-neutral (48% chase).",
    ),
    "warner_park": Venue(
        "warner_park", "Warner Park", "Basseterre", "St Kitts", "CPL",
        avg_first_innings=165, avg_low=150, avg_high=180,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.57,  # T20+IT20 n=103 (both variants): 57.3% — chase-friendly
        notes="T20+IT20 n=103: avg 165, chase-friendly (57% chase).",
    ),
    "darren_sammy": Venue(
        "darren_sammy", "Daren Sammy National Cricket Stadium", "Gros Islet", "St Lucia", "CPL",
        avg_first_innings=158, avg_low=143, avg_high=173,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.59,  # T20+IT20 n=66 (both variants): 59.1% — chase-friendly
        notes="T20+IT20 n=66: avg 158, chase-friendly (59% chase).",
    ),
    "sir_vivian_richards": Venue(
        "sir_vivian_richards", "Sir Vivian Richards Stadium", "North Sound", "Antigua", "CPL",
        avg_first_innings=138, avg_low=123, avg_high=153,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="LOW",
        chase_win_pct=0.63,  # T20+IT20 n=32: 62.5% — chase-dominant
        notes="T20+IT20 n=32: avg 138 (was wrongly 154), chase-dominant (63%). Lower scoring than expected.",
    ),
    "queens_park_oval": Venue(
        "queens_park_oval", "Queen's Park Oval", "Port of Spain", "Trinidad", "CPL",
        avg_first_innings=150, avg_low=135, avg_high=165,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.55,  # T20+IT20 n=62 (both variants): 54.8% — slight chase edge
        notes="T20+IT20 n=62: avg 150, slight chase edge (55%).",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# ILT20 — UAE  (averages from 3-year cricsheet backtest, Apr 2026)
# ─────────────────────────────────────────────────────────────────────────────
ILT20_VENUES = {
    "dubai_international": Venue(
        "dubai_international", "Dubai International Cricket Stadium", "Dubai", "UAE", "ILT20",
        avg_first_innings=151, avg_low=136, avg_high=166,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="NONE",
        chase_win_pct=0.56,  # T20+IT20 n=291: 55.7% — chase-friendly (night dew)
        notes="T20+IT20 n=291: avg 151, chase-friendly (56%). Night dew aids chasers.",
    ),
    "sharjah": Venue(
        "sharjah", "Sharjah Cricket Stadium", "Sharjah", "UAE", "ILT20",
        avg_first_innings=151, avg_low=136, avg_high=166,
        pitch_type="Spin", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.60,  # T20+IT20 n=146: 59.6% — chase-friendly (was wrongly at 73%)
        notes="T20+IT20 n=146: avg 151, chase-friendly (60%). Previous 73% was from tiny sample.",
    ),
    "zayed_abu_dhabi": Venue(
        "zayed_abu_dhabi", "Zayed Cricket Stadium", "Abu Dhabi", "UAE", "ILT20",
        avg_first_innings=150, avg_low=135, avg_high=165,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="NONE",
        chase_win_pct=0.55,  # T20+IT20 n=196 (all variants): 55.1% — chase-friendly
        notes="T20+IT20 n=196: avg 150, chase-friendly (55%). Primary ILT20 venue.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# SA20 — South Africa  (averages from 3-year cricsheet backtest, Apr 2026)
# ─────────────────────────────────────────────────────────────────────────────
SA20_VENUES = {
    "newlands": Venue(
        "newlands", "Newlands", "Cape Town", "South Africa", "SA20",
        avg_first_innings=154, avg_low=139, avg_high=169,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        chase_win_pct=0.53,  # T20+IT20 n=98 (both variants): 53.1% — near neutral
        notes="T20+IT20 n=98: avg 154, near-neutral (53% chase). Cape Doctor wind suppresses scores.",
    ),
    "wanderers": Venue(
        "wanderers", "Wanderers Stadium", "Johannesburg", "South Africa", "SA20",
        avg_first_innings=169, avg_low=154, avg_high=184,
        pitch_type="Flat", dew_factor="LOW", swing_risk="NONE",
        altitude_m=1700,
        chase_win_pct=0.49,  # T20+IT20 n=102 (all variants): 49% — near neutral
        notes="T20+IT20 n=102: avg 169, near-neutral (49% chase). High altitude, big ground.",
    ),
    "kingsmead": Venue(
        "kingsmead", "Kingsmead", "Durban", "South Africa", "SA20",
        avg_first_innings=154, avg_low=139, avg_high=169,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="LOW",
        chase_win_pct=0.45,  # T20+IT20 n=109 (both variants): 45% — slight bat-first edge
        notes="T20+IT20 n=109: avg 154, slight bat-first edge (45% chase).",
    ),
    "st_georges": Venue(
        "st_georges", "St George's Park", "Gqeberha", "South Africa", "SA20",
        avg_first_innings=150, avg_low=135, avg_high=165,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        chase_win_pct=0.52,  # T20+IT20 n=88 (both variants): 52.3% — near neutral
        notes="T20+IT20 n=88: avg 150, near-neutral (52% chase).",
    ),
    "supersport_centurion": Venue(
        "supersport_centurion", "SuperSport Park", "Centurion", "South Africa", "SA20",
        avg_first_innings=168, avg_low=153, avg_high=183,
        pitch_type="Flat", dew_factor="LOW", swing_risk="NONE",
        chase_win_pct=0.56,  # T20+IT20 n=88 (both variants): 55.7% — chase-friendly
        notes="T20+IT20 n=88: avg 168, chase-friendly (56% chase). High-scoring SA venue.",
    ),
    "boland_park": Venue(
        "boland_park", "Boland Park", "Paarl", "South Africa", "SA20",
        avg_first_innings=158, avg_low=143, avg_high=173,
        pitch_type="Variable", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.47,  # T20+IT20 n=55: 47.3% — slight bat-first edge
        notes="T20+IT20 n=55: avg 158, slight bat-first edge (47% chase).",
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
        avg_first_innings=151, avg_low=136, avg_high=166,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="NONE",
        ground_size="LARGE",
        chase_win_pct=0.61,  # T20+IT20 n=110: 60.9% chase
        notes="T20+IT20 n=110: avg 151, chase-friendly (61%). Large ground keeps scores moderate.",
    ),
    "scg": Venue(
        "scg", "Sydney Cricket Ground", "Sydney", "Australia", "BBL",
        avg_first_innings=160, avg_low=145, avg_high=175,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.49,  # T20+IT20 n=94: 48.9% chase — near neutral
        notes="T20+IT20 n=94: avg 160, near-neutral (49% chase).",
    ),
    "gabba": Venue(
        "gabba", "The Gabba", "Brisbane", "Australia", "BBL",
        avg_first_innings=166, avg_low=151, avg_high=181,
        pitch_type="Flat", dew_factor="LOW", swing_risk="NONE",
        chase_win_pct=0.51,  # T20+IT20 n=76 (both name variants): 51.3% chase — neutral
        notes="T20+IT20 n=76: avg 166, near-neutral (51% chase).",
    ),
    "optus_perth": Venue(
        "optus_perth", "Optus Stadium", "Perth", "Australia", "BBL",
        avg_first_innings=159, avg_low=144, avg_high=174,
        pitch_type="Flat", dew_factor="LOW", swing_risk="NONE",
        chase_win_pct=0.53,  # T20+IT20 n=58: 53.4% chase — slight chase edge
        notes="T20+IT20 n=58: avg 159, slight chase edge (53%).",
    ),
    "adelaide_oval": Venue(
        "adelaide_oval", "Adelaide Oval", "Adelaide", "Australia", "BBL",
        avg_first_innings=159, avg_low=144, avg_high=174,
        pitch_type="Variable", dew_factor="LOW", swing_risk="NONE",
        chase_win_pct=0.48,  # T20+IT20 n=124: 47.6% — near neutral, slight bat-first edge
        notes="T20+IT20 n=124: avg 159, near-neutral (48% chase). Slight bat-first edge.",
    ),
    "manuka_oval": Venue(
        "manuka_oval", "Manuka Oval", "Canberra", "Australia", "BBL",
        avg_first_innings=158, avg_low=143, avg_high=173,
        pitch_type="Variable", dew_factor="LOW", swing_risk="NONE",
        chase_win_pct=0.58,  # T20+IT20 n=50 (both variants): 58% chase
        altitude_m=570,
        notes="T20+IT20 n=50: avg 158, slightly chase-friendly (58%).",
    ),
    "docklands": Venue(
        "docklands", "Marvel Stadium", "Melbourne", "Australia", "BBL",
        avg_first_innings=159, avg_low=144, avg_high=174,
        pitch_type="Flat", dew_factor="NONE", swing_risk="NONE",
        chase_win_pct=0.59,  # T20+IT20 n=75 (both name variants): 58.7% chase
        notes="T20+IT20 n=75: avg 159, chase-friendly (59%). Roof = consistent conditions.",
    ),
    "heritage_bank": Venue(
        "heritage_bank", "Heritage Bank Stadium", "Gold Coast", "Australia", "BBL",
        avg_first_innings=154, avg_low=139, avg_high=169,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.48,  # T20+IT20 n=23: 47.8% — near neutral
        notes="T20+IT20 n=23: avg 154, near-neutral (48% chase).",
    ),
    "bellerive": Venue(
        "bellerive", "Bellerive Oval", "Hobart", "Australia", "BBL",
        avg_first_innings=158, avg_low=143, avg_high=173,
        pitch_type="Variable", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.51,  # T20+IT20 n=127 (both name variants): 51.2% chase — near neutral
        notes="T20+IT20 n=127: avg 158, near-neutral (51% chase).",
    ),
    "sydney_showground": Venue(
        "sydney_showground", "Sydney Showground Stadium", "Sydney", "Australia", "BBL",
        avg_first_innings=148, avg_low=133, avg_high=163,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.50,  # T20+IT20 n=58: exactly 50% chase — neutral
        notes="T20+IT20 n=58: avg 148, neutral (50% chase). Lowest-scoring BBL venue.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# MLC — USA  (averages from 3-year cricsheet backtest, Apr 2026)
# ─────────────────────────────────────────────────────────────────────────────
MLC_VENUES = {
    "grand_prairie": Venue(
        "grand_prairie", "Grand Prairie Stadium", "Grand Prairie TX", "USA", "MLC",
        avg_first_innings=171, avg_low=156, avg_high=186,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.51,  # T20+IT20 n=51 (both variants): 51% — near neutral
        notes="T20+IT20 n=51: avg 171, near-neutral (51% chase). High-scoring MLC venue.",
    ),
    "church_street_park": Venue(
        "church_street_park", "Church Street Park", "Morrisville NC", "USA", "MLC",
        avg_first_innings=150, avg_low=135, avg_high=165,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.85,  # T20+IT20 n=13: extremely chase-dominant (84.6% chase wins!)
        notes="T20+IT20 n=13: avg 150, extremely chase-dominant (85% chase). Lowest-scoring MLC venue.",
    ),
    "central_broward": Venue(
        "central_broward", "Central Broward Regional Park", "Fort Lauderdale FL", "USA", "MLC",
        avg_first_innings=158, avg_low=143, avg_high=173,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.35,  # T20+IT20 n=43 (both variants): 34.9% — bat-first dominant
        notes="T20+IT20 n=43: avg 158, bat-first dominant (35% chase). Florida heat suppresses chasing.",
    ),
    "oakland_coliseum": Venue(
        "oakland_coliseum", "Oakland Coliseum", "Oakland CA", "USA", "MLC",
        avg_first_innings=194, avg_low=179, avg_high=209,
        pitch_type="Flat", dew_factor="LOW", swing_risk="NONE",
        chase_win_pct=0.33,  # T20+IT20 n=9: bat-first dominant (only 33% chase wins) — small sample
        notes="T20+IT20 n=9 (small sample): avg 194, bat-first dominant (33% chase). Highest-scoring MLC venue.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# LPL — Sri Lanka  (cricsheet n=114 matches across 5 seasons 2020-2024)
# ─────────────────────────────────────────────────────────────────────────────
LPL_VENUES = {
    "premadasa": Venue(
        "premadasa", "R Premadasa Stadium", "Colombo", "Sri Lanka", "LPL",
        avg_first_innings=147, avg_low=132, avg_high=162,
        pitch_type="Spin", dew_factor="HIGH", swing_risk="NONE",
        chase_win_pct=0.54,  # T20+IT20 n=114: 54.4% chase — slightly chase-friendly
        notes="T20+IT20 n=114: avg 147, slightly chase-friendly (54%). Night dew helps chasers.",
    ),
    "hambantota": Venue(
        "hambantota", "Mahinda Rajapaksa International Stadium", "Hambantota", "Sri Lanka", "LPL",
        avg_first_innings=157, avg_low=142, avg_high=172,
        pitch_type="Flat", dew_factor="LOW", swing_risk="NONE",
        chase_win_pct=0.48,  # T20+IT20 n=40: 47.5% chase — near neutral, slight bat-first edge
        notes="T20+IT20 n=40: avg 157, near-neutral (48% chase). Lower-scoring south coast venue.",
    ),
    "pallekele": Venue(
        "pallekele", "Pallekele International Cricket Stadium", "Pallekele", "Sri Lanka", "LPL",
        avg_first_innings=170, avg_low=155, avg_high=185,
        pitch_type="Variable", dew_factor="LOW", swing_risk="NONE",
        chase_win_pct=0.48,  # T20+IT20 n=54: 48.1% chase — near neutral, slight bat-first edge
        notes="T20+IT20 n=54: avg 170, near-neutral (48% chase). Higher-scoring hill ground.",
    ),
    "dambulla": Venue(
        "dambulla", "Rangiri Dambulla International Stadium", "Dambulla", "Sri Lanka", "LPL",
        avg_first_innings=153, avg_low=138, avg_high=168,
        pitch_type="Flat", dew_factor="LOW", swing_risk="NONE",
        chase_win_pct=0.63,  # T20+IT20 n=35: 62.9% chase — chase-dominant
        notes="T20+IT20 n=35: avg 153 (was 191 from 9-match outlier), chase-dominant (63%).",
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
    **LPL_VENUES,
    **STATE_VENUES,
    # ── Legacy / alternate key aliases ──────────────────────────────────────
    # These ensure lookup works regardless of which key the caller generates.
    "shaheed_veer_narayan_singh_international_stadium": IPL_VENUES["raipur"],
    "shaheed_veer_narayan":    IPL_VENUES["raipur"],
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
    # LPL aliases
    "r_premadasa":             LPL_VENUES["premadasa"],
    "mahinda_rajapaksa":       LPL_VENUES["hambantota"],
    "rangiri_dambulla":        LPL_VENUES["dambulla"],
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
