from dataclasses import dataclass, field
from typing import Optional


# Maps the legacy categorical dew_factor to a 0.0–1.0 continuous score.
# Used by effective_dew_score() so new venues can use a numeric dew_score directly
# without breaking the many existing venues that still use the string label.
_DEW_FACTOR_TO_SCORE: dict[str, float] = {
    "HIGH":   0.9,   # ≈ 3% chase boost at BASE_DEW_BOOST=0.033
    "MEDIUM": 0.5,   # ≈ 1.5% chase boost
    "LOW":    0.0,   # kept at 0.0 to preserve existing behavior; set explicit dew_score for in-between
    "NONE":   0.0,
}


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
    dew_factor: str              # HIGH | MEDIUM | LOW | NONE (legacy; prefer dew_score)
    swing_risk: str              # HIGH | MEDIUM | LOW | NONE
    altitude_m: int = 0
    ground_size: str = "STANDARD"  # LARGE | STANDARD | SMALL
    notes: str = ""
    chase_win_pct: float = 0.50    # historical % of chasing teams winning at this venue
    dew_score: float = -1.0        # 0.0–1.0 continuous; -1.0 = derive from dew_factor string
    # auto-updated by drift tracker
    adjusted_avg: Optional[int] = None

    def effective_avg(self) -> int:
        return self.adjusted_avg if self.adjusted_avg is not None else self.avg_first_innings

    def effective_dew_score(self) -> float:
        """Returns 0.0–1.0 dew intensity. Uses dew_score if set explicitly (≥ 0),
        otherwise falls back to the categorical dew_factor label."""
        if self.dew_score >= 0.0:
            return self.dew_score
        return _DEW_FACTOR_TO_SCORE.get(self.dew_factor, 0.0)

    def score_half_range(self) -> int:
        """Half-width of the venue's documented normal scoring range.
        Used to contextualise whether a projected base is inside or outside
        the venue's typical distribution."""
        return (self.avg_high - self.avg_low) // 2


# ─────────────────────────────────────────────────────────────────────────────
# IPL — India  (averages from 3-year cricsheet backtest, Apr 2026)
# ─────────────────────────────────────────────────────────────────────────────
IPL_VENUES = {
    "chinnaswamy": Venue(
        "chinnaswamy", "M. Chinnaswamy Stadium", "Bangalore", "India", "IPL",
        # Recalibrated May 2026 (n=7, actual avg 199.3): backtest bias was +15.9 at avg=210.
        # Actuals: [146, 175, 201, 205, 205, 213, 250] — median 205, avg 199. avg=200 splits cleanly.
        avg_first_innings=200, avg_low=184, avg_high=218,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="NONE",
        altitude_m=920, chase_win_pct=0.62,
        notes="Batter's paradise — most batting-dominant IPL venue. Flat red soil, short square "
              "boundaries (~65m), 920m altitude (ball travels further). Teams post 200-220 regularly. "
              "Pacers with yorkers most effective; spinners ineffective (25% influence). "
              "HIGH DEW aids chasers. Toss: bowl first. "
              "RCB home (5/7 games here, 2 at Raipur). RCB scored 250/3 vs CSK here in IPL 2026.",
    ),
    "feroz_shah_kotla": Venue(
        "feroz_shah_kotla", "Arun Jaitley Stadium", "Delhi", "India", "IPL",
        avg_first_innings=177, avg_low=162, avg_high=192,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.55,
        notes="IPL 2026: balanced pitch, avg 170-185. Low and slow red soil — pace gets movement "
              "early (40% influence), spin increasingly dominant on used surface (55% influence). "
              "Short leg-side boundary (~65m square) suits six-hitters. Straight 68m. "
              "MODERATE dew — bowl first trend. 200+ is below par target here. "
              "DC home (55,000 cap). Batting dominance: medium (60%).",
    ),
    "wankhede": Venue(
        "wankhede", "Wankhede Stadium", "Mumbai", "India", "IPL",
        # Recalibrated May 2026 (n=9, actual avg 209.2): backtest bias was −30.3 at avg=184.
        # Actuals: [155, 180, 195, 207, 215, 220, 228, 240, 243] — clear upward trend 2025-26.
        # avg=200 reflects modern scoring reality (short square, flat pitch, elite batting).
        avg_first_innings=213, avg_low=182, avg_high=220,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="MEDIUM",
        chase_win_pct=0.54,
        notes="Flat pitch, good bounce and true carry. Short square boundaries (65-67m). "
              "Avg 200-220 in 2025-26 (up from 184 — scoring has accelerated significantly). "
              "chase_win_pct=0.54: 61/113 (Sportskeeda) to 64/118 (multiple sources) — consistently ~54%. "
              "Note in file previously read 67/123=54.5% but chase_win_pct was incorrectly set to 0.62. "
              "swing_risk=MEDIUM: early new-ball swing from sea breeze documented; not a heavy swing ground. "
              "DEW significant in evening matches (coastal humidity); less prevalent Apr-May peak summer. "
              "Spinners struggle in 2nd innings (slippery ball). Teams prefer bowling first. "
              "Recalibrated May 2026: avg 184→200 (backtest bias −30.3, n=9).",
    ),
    "eden_gardens": Venue(
        "eden_gardens", "Eden Gardens", "Kolkata", "India", "IPL",
        # Recalibrated May 2026 (n=8, actual avg 192.8): backtest bias was +16.4 at avg=210.
        # Actuals: [147, 155, 179, 181, 201, 206, 226, 247] — KKR 247 was an outlier.
        # True par score is 193 — wide variance (some spin-friendly collapses mix in).
        avg_first_innings=193, avg_low=176, avg_high=212,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="LOW",
        chase_win_pct=0.62,
        notes="IPL 2026 recalibrated: avg 193 (true par, prev 210 over-projected by 16 runs). "
              "High variance venue — KKR posted 247 (record) but also collapses to 147. "
              "Boundaries 66-68m square, 76-78m straight. Fast outfield. "
              "Mystery spinners very effective (Narine). Medium pace influence (45%), spin medium-high (50%). "
              "MODERATE dew — bowl first trend, chasing advantage in 2nd innings. "
              "KKR record: 55W/42L in 99 IPL matches here.",
    ),
    "ekana": Venue(
        "ekana", "Bharat Ratna Shri Atal Bihari Vajpayee Ekana Stadium", "Lucknow", "India", "IPL",
        avg_first_innings=177, avg_low=162, avg_high=192,
        pitch_type="Variable", dew_factor="HIGH", swing_risk="NONE",
        chase_win_pct=0.57,  # Updated n=28: 16/28 chases won (57.1%). Was 0.55 (small-sample).
        notes="IPL 2026: balanced pitch, avg 170-185. Surface has pace and bounce early, "
              "settles into a true batting track. Spinners grip in later overs. "
              "Short square boundaries (~66m). LSG home (50,000 cap). "
              "HEAVY DEW in evening matches — strongly aids chasers. Teams prefer bowling first. "
              "2026 season: 4/7 chases successful including 152152 (CSK 187 chased).",
    ),
    "sawai_mansingh": Venue(
        "sawai_mansingh", "Sawai Mansingh Stadium", "Jaipur", "India", "IPL",
        avg_first_innings=220, avg_low=202, avg_high=238,
        pitch_type="Variable", dew_factor="HIGH", swing_risk="NONE",
        chase_win_pct=0.60,
        notes="IPL 2026 recalibrated (May 2026, n=4): avg 225 (220/225/229/228). "
              "Trend: 2023 avg=172, 2024 avg=187, 2025 avg=198, 2026 avg=225 — "
              "surface now plays extremely flat. Large outfield (72m sq / 75m str) but pace stays high. "
              "220+ is now a par score. Chase advantage: 60% (12/21 all-time, 60% in 2025-26). "
              "HIGH DEW at night — bowl-first still correct. RR home fortress.",
    ),
    "narendra_modi": Venue(
        "narendra_modi", "Narendra Modi Stadium", "Ahmedabad", "India", "IPL",
        avg_first_innings=182, avg_low=180, avg_high=210,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="NONE",
        ground_size="LARGE",
        chase_win_pct=0.55,
        notes="World's largest cricket stadium (1,32,000 cap). IPL 2026 Final venue (May 31). "
              "Blend of red+black soil — batting paradise that evolves as game progresses. Avg 185-205. "
              "Large boundaries (sq 70-72m, str 78-82m) offset some batting advantage. "
              "HEAVY DEW — decisive factor. Temp drops from 35-40°C day to 24-26°C night. "
              "Teams strongly prefer bowling first. Rashid Khan very effective here for GT. "
              "GT record: 14W/11L in 25 matches. Also hosted 2023 WC Final and 2026 T20 WC Final.",
    ),
    "chepauk": Venue(
        "chepauk", "MA Chidambaram Stadium", "Chennai", "India", "IPL",
        # Recalibrated May 2026 (n=9, actual avg 184.1): backtest bias was −32.8 at avg=157.
        # Actuals: [154, 158, 159, 180, 190, 192, 203, 209, 212] — clear upward trend 2024-26.
        # Historical 154-159 remain valid but recent 2026 scores are 180-212. avg=178 blends both.
        avg_first_innings=183, avg_low=160, avg_high=198,
        pitch_type="Spin", dew_factor="LOW", swing_risk="NONE",
        chase_win_pct=0.40,
        notes="Recalibrated May 2026: avg 157→178 (backtest bias −32.8, n=9). "
              "Black soil (clay) still spins but surface has evolved — higher scoring in 2025-26. "
              "Slow outfield. Boundaries large (sq 68-70m, str 75-77m). "
              "TOSS: teams strongly prefer BATTING FIRST (2nd innings turns sharply — 60% bat-first wins). "
              "Minimal dew (Chennai dry heat). Right-arm bowlers dominant. "
              "2026 scores trending 190-212; historical floor ~155.",
    ),
    "mullanpur": Venue(
        "mullanpur", "Maharaja Yadavindra Singh International Cricket Stadium", "Mullanpur", "India", "IPL",
        avg_first_innings=205, avg_low=170, avg_high=198,
        pitch_type="Variable", dew_factor="HIGH", swing_risk="LOW",
        chase_win_pct=0.60,
        notes="PBKS primary home (New Chandigarh, 26,000 cap). Batting-friendly dual-soil pitch "
              "(creates variation). Long boundaries but quick outfield. Avg 180-190. "
              "Pace gets early swing/seam (45%). Spinners low-medium (30%). "
              "HIGH DEW — significant in evening matches. Toss: bowl first. "
              "Historical: 6 bat-first wins vs 5 chase wins, but dew gives chase edge in recent games. "
              "Hosting Eliminator (May 27) and Q2 (May 29) playoffs.",
    ),
    "himachal": Venue(
        "himachal", "HPCA Stadium (Dharamsala)", "Dharamsala", "India", "IPL",
        avg_first_innings=188, avg_low=173, avg_high=203,
        pitch_type="Variable", dew_factor="LOW", swing_risk="LOW",
        altitude_m=1457, chase_win_pct=0.52,
        notes="PBKS secondary home. Highest IPL/international cricket venue in India (1457m, Himalayas). " 
              "(Highest Test-playing cricket stadium in the world; some associate grounds in Nairobi/Quetta sit higher.) "
              "IPL 2026 avg 176-200 — balanced pace-assisting surface with good carry. "
              "High altitude: ball travels further, extra bounce/swing. "
              "Spinners grip as match progresses. Leg-spin effective in 2nd innings. "
              "Boundaries sq 68-70m, str 74-76m. Hosting Q1 playoff (May 26). "
              "DAY GAME VENUE (3:30 PM IST): no dew, traditional conditions. "
              "Day games favour bat-first. TOSS: bat first — dew_factor=LOW means NO dew advantage for chasers "
              "even in night games. DO NOT bowl first at night here. RCB 254/5 in Q1 May 26 night game proved this — "
              "GT bowled first, conceded 254, collapsed 92/8. Bat first regardless of time of day.",
    ),
    "barsapara": Venue(
        "barsapara", "Barsapara Cricket Stadium", "Guwahati", "India", "IPL",
        avg_first_innings=175, avg_low=160, avg_high=188,
        pitch_type="Bounce", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.45,
        notes="RR secondary home 2026. Pace and bounce venue — pacers dominant (65%), "
              "spinners come into play in middle overs (40%). Big straight boundaries (~76m) "
              "make clearing the ropes hard. Avg 170-180. Batters need time to settle. "
              "MODERATE dew. Toss: bat first historically (55% bat-first wins). "
              "Medium-low batting dominance (45%). Still building IPL identity.",
    ),
    "raipur": Venue(
        "raipur", "Shaheed Veer Narayan Singh International Stadium", "Raipur", "India", "IPL",
        avg_first_innings=195, avg_low=180, avg_high=210,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.55,
        notes="RCB secondary home (2/7 home games — matches 54, 57). Large stadium (65,000 cap). "
              "Flat batting surface, true bounce and even carry. Avg 195+. "
              "Pace gets early bounce/swing but surface settles after 4-5 overs. "
              "MODERATE dew — inland Chhattisgarh climate, less severe than coastal venues. "
              "RCB won both matches here in IPL 2026 (beat MI Match 54, beat KKR Match 57).",
    ),
    "rajiv_gandhi": Venue(
        "rajiv_gandhi", "Rajiv Gandhi International Stadium", "Hyderabad", "India", "IPL",
        avg_first_innings=193, avg_low=162, avg_high=192,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="NONE",
        chase_win_pct=0.60,
        notes="SRH home (55,000 cap). Pace-friendly with good bounce. IPL 2026 avg 170-185. "
              "Black-cotton soil — pace and carry, surface becomes batter-friendly after 5 overs. "
              "Fast outfield, boundaries sq 68-70m. "
              "HEAVY DEW in evening matches — significant chasing advantage. "
              "Teams prefer bowling first. Chase-friendly in 2026 season (60% chase wins). "
              "SRH posted 277/3 vs MI here in 2024 (home record at this venue). " 
              "Note: SRH's all-time IPL record 287/3 was scored at Chinnaswamy (away), not here.",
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
        avg_first_innings=170, avg_low=150, avg_high=190,
        pitch_type="Swing", dew_factor="NONE", swing_risk="HIGH",
        chase_win_pct=0.41,  # Updated n=56: 41.1% chase — more bat-first than previous 0.46 (5pp correction)
        notes="Backtest n=55: actual_avg=169, bias=-2 (avg correct). Band widened ±20: swing risk creates high variance (100-220+ range).",
    ),
    "old_trafford": Venue(
        "old_trafford", "Emirates Old Trafford", "Manchester", "England", "T20_BLAST",
        avg_first_innings=176, avg_low=163, avg_high=188,
        pitch_type="Variable", dew_factor="NONE", swing_risk="MEDIUM",
        chase_win_pct=0.48,  # Cricsheet 2022-25 n=25: avg 170.8, 48% chase — neutral
        notes="Recalibrated May 2026 (n=23, actual avg 178.1): backtest bias was −5.4. avg corrected 171→176. Near-neutral (48% chase).",
    ),
    "kia_oval": Venue(
        "kia_oval", "Kennington Oval", "London", "England", "T20_BLAST",
        avg_first_innings=178, avg_low=158, avg_high=203,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.60,  # Updated n=35: 60.0% chase — chase-friendly
        notes="Recalibrated May 2026 (n=28, actual avg 177.6): backtest bias was −5.1. avg corrected 173→178. Band maintained asymmetric (extreme high-scoring ground, 103-252 seen).",
    ),
    "lords": Venue(
        "lords", "Lord's Cricket Ground", "London", "England", "T20_BLAST",
        avg_first_innings=177, avg_low=162, avg_high=192,
        pitch_type="Variable", dew_factor="NONE", swing_risk="MEDIUM",
        chase_win_pct=0.26,  # Cricsheet 2022-25 n=19: 26% chase — strongly bat-first (SMALL SAMPLE — use with caution)
        notes="Cricsheet 2022-25 n=19: strongly bat-first (26% chase). Slope favours first innings. Small sample — treat as indicative only.",
    ),
    "headingley": Venue(
        "headingley", "Headingley", "Leeds", "England", "T20_BLAST",
        avg_first_innings=196, avg_low=181, avg_high=211,
        pitch_type="Flat", dew_factor="NONE", swing_risk="MEDIUM",
        chase_win_pct=0.33,  # Cricsheet 2022-25 n=27: 33% chase — strongly bat-first
        notes="Recalibrated May 2026 (n=24, actual avg 194.4): backtest bias was −9.8. avg corrected 186→196. Highest-scoring T20 Blast venue. Strongly bat-first (33% chase).",
    ),
    "trent_bridge": Venue(
        "trent_bridge", "Trent Bridge", "Nottingham", "England", "T20_BLAST",
        avg_first_innings=178, avg_low=156, avg_high=203,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.45,  # Revised: 31 Blast matches, 18 bat-first wins (60% bat-first)
        notes="Recalibrated May 2026 (n=25, actual avg 180.7): backtest bias was −5.9. avg corrected 172→178. Band widened: extreme variance (60-261 seen). Bat-first favoured.",
    ),
    "taunton": Venue(
        "taunton", "Cooper Associates County Ground", "Taunton", "England", "T20_BLAST",
        avg_first_innings=190, avg_low=175, avg_high=205,
        pitch_type="Flat", dew_factor="LOW", swing_risk="MEDIUM",
        chase_win_pct=0.45,  # Cricsheet 2022-25 n=31: 45% chase — slight bat-first edge
        notes="Recalibrated May 2026 (n=28, actual avg 192.6): backtest bias was −6.5. avg corrected 183→190. Somerset's fortress — high-scoring flat pitch.",
    ),
    "sophia_gardens": Venue(
        "sophia_gardens", "Sophia Gardens", "Cardiff", "Wales", "T20_BLAST",
        avg_first_innings=174, avg_low=159, avg_high=189,
        pitch_type="Variable", dew_factor="NONE", swing_risk="MEDIUM",
        chase_win_pct=0.35,  # Updated n=34: 35.3% chase — bat-first favoured
        notes="Recalibrated May 2026 (n=25, actual avg 174.3): backtest bias was −5.8. avg corrected 168→174. Bat-first favoured (35% chase). Women L2 Finals (12 Jul).",
    ),
    "rose_bowl": Venue(
        "rose_bowl", "Utilita Bowl", "Southampton", "England", "T20_BLAST",
        avg_first_innings=171, avg_low=156, avg_high=186,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        chase_win_pct=0.53,  # Corrected May 2026: larger n=34 sample → 52.9% chase (≈neutral, slight bat-first).
                             # Previous 0.56 was from n=27 Cricsheet subset — config.py (n=34) overrides.
                             # Swing conditions at Utilita Bowl reduce run chases. VENUE_CHASE_PROFILE=-0.03.
        notes="Recalibrated May 2026 (n=34, actual avg 171): backtest bias was −8.2. avg corrected 163→171. Near-neutral chase (53%). Hampshire home ground.",
    ),
    "hove": Venue(
        "hove", "County Ground", "Hove", "England", "T20_BLAST",
        avg_first_innings=181, avg_low=163, avg_high=196,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.39,  # Recalibrated May 2026: n=33 matches → 20 bat-first wins (61%). Previous 0.525 was wrong (12-match sample). Bat-first favoured.
        notes="Backtest n=33: actual_avg=178, proj_avg=170 → +8 adj. High-scoring ground with explosive upper tail (258 seen). Avg corrected 173→181. Chase_win_pct corrected 0.525→0.39 (61% bat-first from n=33).",
    ),
    "chelmsford": Venue(
        "chelmsford", "County Ground", "Chelmsford", "England", "T20_BLAST",
        avg_first_innings=168, avg_low=148, avg_high=192,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        chase_win_pct=0.68,  # 2026 recalibration: 4/4 chases won (100%) in 2026 vs 54% historical.
                             # Blend 60% 2026 (1.0) + 40% historical (0.54) → 0.82, capped at 0.68 (small sample).
                             # avg: 2026 actual 153.0 vs historical 187.6 — 60/40 blend → 168.
                             # Pitch playing very different in 2026: seam-friendly, lower-scoring, strongly chase-dominant.
        notes="2026 recalibrated (n=4): avg 153.0, 4/4 chases won. Big drop from 2022-25 avg 187.6. "
              "avg corrected 190→168, chase_win 0.54→0.68. Pitch much more seam-friendly in 2026. "
              "Essex home (Chelmsford). Low band dropped to 148 reflecting 2026 conditions.",
    ),
    "spitfire_ground": Venue(
        "spitfire_ground", "St Lawrence Ground", "Canterbury", "England", "T20_BLAST",
        avg_first_innings=175, avg_low=158, avg_high=205,
        pitch_type="Variable", dew_factor="NONE", swing_risk="MEDIUM",
        chase_win_pct=0.59,  # Recalibrated May 2026 n=37: 51.4% all-time, 64.3% in 2024+2025 (9/14).
                             # Weighted 60/40 recent/all-time → 0.59. Previously 0.50 (neutral) was too low.
                             # avg nudged 174→175 (actual 175.4). Trending chase-friendly.
        notes="n=37 all-time: avg 175.4, p25=158, p75=193. "
              "2024: 4/7 chase (57.1%). 2025: 5/7 chase (71.4%). Trending more chase-friendly. "
              "High band kept at 205 (2026 opening day 208 confirms outlier potential). "
              "Kent home (Canterbury). Previously set to 0.50 neutral — chase trend now clear.",
    ),
    "worcester": Venue(
        "worcester", "County Ground New Road", "Worcester", "England", "T20_BLAST",
        avg_first_innings=174, avg_low=159, avg_high=189,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        chase_win_pct=0.54,  # Cricsheet 2022-25 n=26: avg 172.3, 54% chase — slightly chase-friendly
        notes="Recalibrated May 2026 (n=27, actual avg 173.9): backtest bias was +4.2. avg corrected 178→174. Chase-friendly (54%).",
    ),
    "northampton": Venue(
        "northampton", "County Ground", "Northampton", "England", "T20_BLAST",
        avg_first_innings=180, avg_low=163, avg_high=197,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.38,  # Updated n=34: 38.2% chase — slightly more bat-first than previous 0.41 (3pp correction)
        notes="Backtest n=34: actual_avg=181, proj_avg=173 → +8 adj. Flat pitch, Northants score big at home. Avg corrected 172→180.",
    ),
    "riverside": Venue(
        "riverside", "Seat Unique Riverside", "Chester-le-Street", "England", "T20_BLAST",
        avg_first_innings=160, avg_low=143, avg_high=180,
        pitch_type="Variable", dew_factor="NONE", swing_risk="MEDIUM",
        chase_win_pct=0.35,  # 2026 recalibration: 1/4 chases won (25%) in 2026, confirming strongly bat-first.
                             # 60/40 blend: 0.6×0.25 + 0.4×0.38 → 0.30, rounded up to 0.35 (Durham home advantage).
                             # avg: 2026 actual 154.2, 60/40 blend → 160.
        notes="2026 recalibrated (n=4): avg 154.2, 1/4 chases won (25%). "
              "avg corrected 165→160, chase_win 0.38→0.35. Strongly bat-first trend confirmed. "
              "2024: 2/7 chase, 2025: 2/7 chase, 2026: 1/4 chase — consistent bat-first ground. "
              "Durham home (Chester-le-Street). Low band dropped 150→143 reflecting 2026 data.",
    ),
    "grace_road": Venue(
        "grace_road", "Grace Road", "Leicester", "England", "T20_BLAST",
        avg_first_innings=172, avg_low=156, avg_high=188,
        pitch_type="Variable", dew_factor="NONE", swing_risk="MEDIUM",
        chase_win_pct=0.65,  # Recalibrated May 2026 n=37: 56.8% all-time, 78.6% in 2024+2025 (11/14).
                             # Weighted 60/40 recent/all-time → 0.70, conservative at 0.65.
                             # avg corrected 167→172 (actual 171.8). STRONG chase venue recently.
        notes="n=37 all-time: avg 171.8, p25=156, p75=188. "
              "2024: 5/7 chase (71.4%). 2025: 6/7 chase (85.7%). Strong recent chase trend. "
              "avg corrected 167→172. Leicester home (Leicestershire Foxes). "
              "Strongly chase-favoured in modern era — dew likely factor.",
    ),
    "county_bristol": Venue(
        "county_bristol", "County Ground", "Bristol", "England", "T20_BLAST",
        avg_first_innings=165, avg_low=145, avg_high=192,
        pitch_type="Swing", dew_factor="NONE", swing_risk="HIGH",
        chase_win_pct=0.64,  # Cricsheet 2022-25 n=22: avg 161.5, 64% chase — chase-friendly
        notes="Backtest n=26: actual_avg=164, proj_avg=168 → -5 adj. Band widened: HIGH swing risk creates extreme variance (101-231 seen).",
    ),
    "county_derby": Venue(
        "county_derby", "County Ground", "Derby", "England", "T20_BLAST",
        avg_first_innings=187, avg_low=172, avg_high=202,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.50,  # Cricsheet 2022-25 n=20: avg 186.6, 50% chase — neutral
        notes="Cricsheet 2022-25 n=20: avg 186.6, neutral (50% chase). High-scoring flat Derby track.",
    ),
    "queens_park_chesterfield": Venue(
        "queens_park_chesterfield", "Queen's Park, Chesterfield", "Chesterfield", "England", "T20_BLAST",
        avg_first_innings=215, avg_low=180, avg_high=250,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.50,  # n=1 tie (215/9 vs 215/8) — genuinely neutral single sample
        notes="Derbyshire out-ground. n=1 (215, Jul 2026 — tied match, ESPNcricinfo-sourced). Wide band, small sample.",
    ),
    "merchant_northwood": Venue(
        "merchant_northwood", "Merchant Taylors' School Ground", "Northwood", "England", "T20_BLAST",
        avg_first_innings=184, avg_low=169, avg_high=199,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.40,  # n=5 ONLY — effectively uncalibrated, treat as neutral
        notes="Alternative Middlesex venue. n=5 — SMALL SAMPLE, chase_win_pct unreliable. Use venue signal with low confidence.",
    ),
    "county_cheltenham": Venue(
        "county_cheltenham", "Cheltenham College Ground", "Cheltenham", "England", "T20_BLAST",
        avg_first_innings=178, avg_low=163, avg_high=193,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.33,  # n=6 ONLY — effectively uncalibrated, directionally bat-first but small sample
        notes="Gloucestershire festival ground. n=6 — SMALL SAMPLE, chase_win_pct unreliable. Directionally bat-first but treat with caution.",
    ),
    # MISTAG FIX (Jul 2026): this entry's own notes say "women's T20 Blast" but
    # it was registered under BLAST_VENUES (men's dict, league=T20_BLAST) —
    # moved to WTB_VENUES below where a WTB league-priority lookup can find it.
    # Left as a comment marker so a future venue audit doesn't reintroduce it here.
    # MISTAG FIX (Jul 2026): same class of bug as kibworth above — notes say
    # "women's T20 cricket" but was registered in the men's dict. Moved to
    # WTB_VENUES.
    "old_deer_park": Venue(
        "old_deer_park", "Old Deer Park, Richmond", "Richmond", "England", "T20_BLAST",
        avg_first_innings=153, avg_low=120, avg_high=190,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        chase_win_pct=0.50,
        notes="Middlesex out-ground (alternative to Lord's/Radlett). n=1 (153, Jul 2026 backfill) — wide band until more data.",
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
        avg_first_innings=158, avg_low=143, avg_high=173,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="NONE",
        chase_win_pct=0.57,  # T20+IT20 n=103 (both variants): 57.3% — chase-friendly
        notes="T20+IT20 n=103: avg 158, chase-friendly (57% chase). "
              "Corrected May 2026: avg 165→158 (backtest bias −6.9, n=54).",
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
        avg_first_innings=160, avg_low=145, avg_high=175,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="NONE",
        chase_win_pct=0.55,  # T20+IT20 n=196 (all variants): 55.1% — chase-friendly
        notes="T20+IT20 n=196: avg 160, chase-friendly (55%). Primary ILT20 venue. "
              "Corrected May 2026: avg 150→160 (backtest bias +9.4, n=72).",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# SA20 — South Africa  (averages from 3-year cricsheet backtest, Apr 2026)
# ─────────────────────────────────────────────────────────────────────────────
SA20_VENUES = {
    "newlands": Venue(
        "newlands", "Newlands", "Cape Town", "South Africa", "SA20",
        avg_first_innings=156, avg_low=141, avg_high=171,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        chase_win_pct=0.53,  # T20+IT20 n=98: 53% chase — near neutral
        notes="SA20 backtest n=23: actual_avg=159, proj_avg=156 → +2 adj. Cape Doctor wind suppresses scores.",
    ),
    "wanderers": Venue(
        "wanderers", "Wanderers Stadium", "Johannesburg", "South Africa", "SA20",
        avg_first_innings=163, avg_low=138, avg_high=168,
        pitch_type="Flat", dew_factor="LOW", swing_risk="NONE",
        altitude_m=1640,  # corrected Jun 2026: actual 1,640m (was 1700 — used city avg; Wanderers sits lower)
        chase_win_pct=0.49,  # T20+IT20 n=102: 49% chase — near neutral
        notes="SA20 backtest n=25: actual_avg=164 proj_avg=181 → -16 adj. High variance (78-243). JSK collapses inflate gap.",
    ),
    "kingsmead": Venue(
        "kingsmead", "Kingsmead", "Durban", "South Africa", "SA20",
        avg_first_innings=160, avg_low=145, avg_high=175,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="LOW",
        chase_win_pct=0.45,  # T20+IT20 n=109: 45% chase — slight bat-first
        notes="SA20 backtest n=18: actual_avg=164 proj_avg=157 → +6 adj. Bat-first edge (45% chase).",
    ),
    "st_georges": Venue(
        "st_georges", "St George's Park", "Gqeberha", "South Africa", "SA20",
        avg_first_innings=165, avg_low=150, avg_high=180,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        chase_win_pct=0.52,  # T20+IT20 n=88: 52% chase — near neutral
        notes="SA20 backtest n=19: actual_avg=166 proj_avg=151 → +15 adj. Significantly under-projected historically.",
    ),
    "supersport_centurion": Venue(
        "supersport_centurion", "SuperSport Park", "Centurion", "South Africa", "SA20",
        avg_first_innings=181, avg_low=163, avg_high=199,
        pitch_type="Flat", dew_factor="LOW", swing_risk="NONE",
        chase_win_pct=0.56,  # T20+IT20 n=88: 56% chase — chase-friendly
        notes="SA20 backtest n=21: actual_avg=183 proj_avg=170 → +13 adj. High-scoring flat pitch. Chase-friendly (56%).",
    ),
    "boland_park": Venue(
        "boland_park", "Boland Park", "Paarl", "South Africa", "SA20",
        avg_first_innings=155, avg_low=140, avg_high=170,
        pitch_type="Variable", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.47,  # T20+IT20 n=55: 47% chase — slight bat-first
        notes="SA20 backtest n=20: actual_avg=158 proj_avg=161 → -3 adj. Best-calibrated SA20 venue (MAE=20).",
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
        avg_first_innings=149, avg_low=144, avg_high=174,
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
    # ── BBL outstation grounds (Jul 2026) — were missing entirely, so their
    # matches silently projected on the 175 global default (way too high for
    # these grounds). Seeded from the few recorded matches + ground character;
    # wide ranges until more data accumulates.
    "kardinia_park": Venue(
        "kardinia_park", "GMHBA Stadium (Kardinia Park)", "Geelong", "Australia", "BBL",
        avg_first_innings=150, avg_low=120, avg_high=180,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        ground_size="LARGE",
        chase_win_pct=0.55,  # n=3 (145, 212, 74): tiny sample, drop-in pitch varies wildly
        notes="Renegades outstation. Drop-in pitch, AFL ground. n=3 scores 74-212 — very high variance.",
    ),
    "carrara_oval": Venue(
        "carrara_oval", "Heritage Bank Stadium (Carrara)", "Gold Coast", "Australia", "BBL",
        avg_first_innings=170, avg_low=145, avg_high=195,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="LOW",
        ground_size="LARGE",
        chase_win_pct=0.40,  # n=2 (214, 152): both defended
        notes="Heat outstation on Gold Coast. n=2 avg 183 but small sample — seeded 170.",
    ),
    "coffs_harbour": Venue(
        "coffs_harbour", "C.ex Coffs International Stadium", "Coffs Harbour", "Australia", "BBL",
        avg_first_innings=140, avg_low=115, avg_high=165,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="MEDIUM",
        chase_win_pct=0.50,  # n=2 (114, 141): low-scoring regional ground
        notes="Sixers outstation, regional NSW. n=2 avg 128 — low-scoring, seeded 140.",
    ),
    "launceston": Venue(
        "launceston", "UTAS Stadium", "Launceston", "Australia", "BBL",
        avg_first_innings=155, avg_low=130, avg_high=180,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        ground_size="LARGE",
        chase_win_pct=0.55,  # n=1: Hurricanes outstation, similar character to Bellerive
        notes="Hurricanes outstation. n=1 (135). Seeded near Bellerive's 158 minus regional discount.",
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
        # BUG 14: n=13 is a small sample — 95% CI is ~[54%, 98%]. Chase tilt is real
        # but the exact 0.85 figure carries high uncertainty. Treat chase edge as strong
        # directional signal but not near-certainty. Capped at 0.78 until n >= 25.
        chase_win_pct=0.78,
        notes="T20+IT20 n=13: avg 150, strongly chase-dominant (~85% raw, capped at 0.78 for n<25). Lowest-scoring MLC venue.",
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
    # New MLC 2026 venue (LAKR home ground) — was entirely missing, so its
    # matches had no venue_key at all and were silently dropped by the
    # recorder. Seeded from the 5 matches recovered in the Jul 2026 backfill
    # (exact scorecard data, not an estimate): first-innings 108,132,165,173,175.
    "knight_riders_cricket_field": Venue(
        "knight_riders_cricket_field", "Knight Riders Cricket Field", "Pomona CA", "USA", "MLC",
        avg_first_innings=141, avg_low=105, avg_high=178,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        chase_win_pct=0.60,  # n=5: 3/5 chases won — small sample, wide band
        notes="MLC 2026 — LAKR home ground. n=5 (Jul 2026 backfill): avg 141, scores 108-175. New venue, wide band.",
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
    "sinhalese_sports_club": Venue(
        "sinhalese_sports_club", "Sinhalese Sports Club Ground", "Colombo", "Sri Lanka", "LPL",
        avg_first_innings=157, avg_low=142, avg_high=172,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="NONE",
        chase_win_pct=0.50,
        notes="SSC is a first-year venue for LPL — its 2026 debut per the tournament's "
              "own schedule (city-leg rotation: SSC opening leg, then Dambulla, then "
              "Pallekele, then back to Colombo/Premadasa for playoffs). No prior LPL "
              "history exists to go find; this isn't a data-collection gap on an "
              "established ground. Using the average of the other 4 LPL venues "
              "(147/157/170/153) as an honest placeholder rather than a fabricated "
              "per-venue figure — a more defensible stand-in for a genuinely untested "
              "venue than for one where data merely wasn't collected. Revisit once "
              "real 2026 matches accumulate here. dew_factor set to HIGH (not copied "
              "from the LOW majority among hambantota/pallekele/dambulla) because SSC "
              "shares a city with premadasa, the only other Colombo venue in this table "
              "and the one with real data — and premadasa is specifically noted as "
              "HIGH dew. Same city, same coastal/night-dew conditions; no reason to "
              "expect SSC to behave like the inland/south-coast grounds instead.",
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
    # mca_wankhede retained as STATE key for legacy lookups / non-T20_MUMBAI MCA matches.
    # T20_MUMBAI league matches use T20_MUMBAI_VENUES["wankhede_t20m"] below.
    "mca_wankhede": Venue(
        "mca_wankhede", "Wankhede Stadium (MCA)", "Mumbai", "India", "STATE",
        avg_first_innings=176, avg_low=168, avg_high=185,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="NONE",
        notes="MCA legacy key. Zero institutional money.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# T20 Mumbai — MCA domestic T20 league
# All matches played at Wankhede. Registered under T20_MUMBAI league so that
# league-conditional logic (phase avgs, edge thresholds, stake multiplier) fires
# correctly instead of falling through to IPL rules.
# Avg/dew/chase mirror IPL Wankhede — same ground, same conditions.
# ─────────────────────────────────────────────────────────────────────────────
T20_MUMBAI_VENUES = {
    "wankhede_t20m": Venue(
        "wankhede_t20m", "Wankhede Stadium (T20 Mumbai)", "Mumbai", "India", "T20_MUMBAI",
        # Same physical ground as IPL Wankhede. Avg calibrated to IPL baseline (200)
        # pending MCA-specific backtest. Wide band (±33) already set in config.py.
        avg_first_innings=200, avg_low=167, avg_high=233,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="MEDIUM",
        chase_win_pct=0.54,
        notes="MCA T20 Mumbai. Same ground as IPL Wankhede — flat pitch, short square "
              "boundaries (~65-67m), coastal sea-breeze swing early (new ball), dew in 2nd innings. "
              "chase_win_pct=0.54: 61/113 IPL matches won batting second (Sportskeeda/multiple sources). "
              "swing_risk=MEDIUM: early new-ball swing documented, not a heavy swing ground. "
              "Avg 200 mirrors IPL calibration (n=12 MCA matches — widen band until n≥30). "
              "Zero institutional market. Edge threshold 0.25.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# WTB — Women's T20 Blast 2026 (England) — verified from 82 matches
# Venues calibrated from actual scorecard data (Jun-Jul 2026)
# ─────────────────────────────────────────────────────────────────────────────
WTB_VENUES = {
    "edgbaston": Venue(
        "edgbaston", "Edgbaston, Birmingham", "Birmingham", "England", "WTB",
        avg_first_innings=166, avg_low=139, avg_high=193,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="MEDIUM",
        chase_win_pct=0.56,  # WTB n=9: 56% chase — slightly chase-friendly
        notes="WTB n=9 (Jun-Jul 2026): avg 166, slightly chase-friendly (56%). Historic ground.",
    ),
    "kennington_oval": Venue(
        "kennington_oval", "Kennington Oval, London", "London", "England", "WTB",
        avg_first_innings=164, avg_low=102, avg_high=213,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.54,  # WTB n=13: 54% chase — slightly chase-friendly
        notes="WTB n=13 (Jun-Jul 2026): avg 164, slight chase edge (54%). Variable scoring range.",
    ),
    "the_rose_bowl": Venue(
        "the_rose_bowl", "The Rose Bowl, Southampton", "Southampton", "England", "WTB",
        avg_first_innings=162, avg_low=121, avg_high=215,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="LOW",
        chase_win_pct=0.50,  # WTB n=7: 50% chase — near neutral
        notes="WTB n=7 (Jun-Jul 2026): avg 162, near-neutral (50%). High-scoring potential.",
    ),
    "the_cooper_associates_county_ground": Venue(
        "the_cooper_associates_county_ground", "The Cooper Associates County Ground, Taunton", "Taunton", "England", "WTB",
        avg_first_innings=147, avg_low=123, avg_high=177,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="MEDIUM",
        chase_win_pct=0.48,  # WTB n=10: 48% chase — slight bat-first edge
        notes="WTB n=10 (Jun-Jul 2026): avg 147, slight bat-first edge (48%). Lower-scoring.",
    ),
    "county_ground_chelmsford": Venue(
        "county_ground_chelmsford", "County Ground, Chelmsford", "Chelmsford", "England", "WTB",
        avg_first_innings=150, avg_low=107, avg_high=195,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.50,  # WTB n=10: 50% chase — near neutral
        notes="WTB n=10 (Jun-Jul 2026): avg 150, near-neutral (50%). Essex home ground.",
    ),
    "trent_bridge": Venue(
        "trent_bridge", "Trent Bridge, Nottingham", "Nottingham", "England", "WTB",
        # avg_low was 16 — the 16-all-out anomaly leaked into the "typical range";
        # a venue's normal band must not include a collapse outlier
        avg_first_innings=132, avg_low=100, avg_high=179,
        pitch_type="Swing", dew_factor="LOW", swing_risk="HIGH",
        chase_win_pct=0.57,  # WTB n=7: 57% chase — chase-friendly (note: one match had scoring anomaly)
        notes="WTB n=7 (Jun-Jul 2026): avg 132, chase-friendly (57%). One match had anomaly (16 all-out). Traditional swing venue.",
    ),
    "riverside_ground": Venue(
        "riverside_ground", "Riverside Ground, Chester-le-Street", "Durham", "England", "WTB",
        avg_first_innings=146, avg_low=101, avg_high=188,
        pitch_type="Swing", dew_factor="MEDIUM", swing_risk="MEDIUM",
        chase_win_pct=0.50,  # WTB n=8: 50% chase — near neutral
        notes="WTB n=8 (Jun-Jul 2026): avg 146, near-neutral (50%). Northern ground.",
    ),
    "headingley": Venue(
        "headingley", "Headingley, Leeds", "Leeds", "England", "WTB",
        avg_first_innings=145, avg_low=133, avg_high=155,
        pitch_type="Swing", dew_factor="MEDIUM", swing_risk="MEDIUM",
        chase_win_pct=0.45,  # WTB n=3: 45% chase — slight bat-first edge (small sample)
        notes="WTB n=3 (Jun-Jul 2026): avg 145, consistent scoring. Yorkshire home ground. Small sample.",
    ),
    "old_trafford": Venue(
        "old_trafford", "Old Trafford, Manchester", "Manchester", "England", "WTB",
        avg_first_innings=124, avg_low=95, avg_high=169,
        pitch_type="Swing", dew_factor="MEDIUM", swing_risk="HIGH",
        chase_win_pct=0.62,  # WTB n=8: 62% chase — strongly chase-friendly
        notes="WTB n=8 (Jun-Jul 2026): avg 124, strongly chase-friendly (62%). Swing-prone, lower-scoring.",
    ),
    # Grounds with only 1 recorded WTB match — seeded near the WTB league
    # average (150) with wide bands; previously fell back to MEN'S venue
    # objects (Grace Road 172, County Derby 187) inflating women's projections.
    "grace_road": Venue(
        "grace_road", "Grace Road, Leicester", "Leicester", "England", "WTB",
        avg_first_innings=150, avg_low=118, avg_high=180,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="MEDIUM",
        chase_win_pct=0.50,  # n=1 — league-neutral until more data
        notes="WTB n=1 (150). Seeded at league avg — update via drift calibration as data accrues.",
    ),
    "county_derby": Venue(
        "county_derby", "County Ground, Derby", "Derby", "England", "WTB",
        avg_first_innings=142, avg_low=105, avg_high=175,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="MEDIUM",
        chase_win_pct=0.50,  # n=1 (104 all out) — shrunk hard toward league avg 150
        notes="WTB n=1 (104). Shrunk toward league avg 150 → 142. Wide band until more data.",
    ),
    # Moved here from BLAST_VENUES (Jul 2026 mistag fix) — Leicestershire
    # Women's home ground; was previously unreachable by any WTB league-
    # priority lookup because it was registered under the men's dict.
    "kibworth": Venue(
        "kibworth", "Kibworth Cricket Club New Ground", "Kibworth", "England", "WTB",
        avg_first_innings=169, avg_low=150, avg_high=190,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        chase_win_pct=0.55,
        notes="Leicestershire Women home ground. n=1 (161, Jul 2026 backfill) — previous avg=172 was an "
              "unmeasured estimate; shrunk slightly toward the one real data point. Wide band, small sample.",
    ),
    # New WTB out-grounds recovered in the Jul 2026 backfill — all n=1, wide
    # bands, seeded directly from the one real match at each (not a guess).
    "horsham": Venue(
        "horsham", "Horsham Cricket and Sports Club", "West Sussex", "England", "WTB",
        avg_first_innings=90, avg_low=65, avg_high=130,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        chase_win_pct=1.00,  # n=1 chase win — meaningless at this sample size, will correct with data
        notes="Sussex Women out-ground. n=1 (89, Jul 2026 backfill) — very low-scoring single sample, wide band until more data.",
    ),
    "st_godwalds_park": Venue(
        "st_godwalds_park", "St Godwalds Park, Bromsgrove", "Bromsgrove", "England", "WTB",
        avg_first_innings=112, avg_low=85, avg_high=145,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        chase_win_pct=0.50,
        notes="Worcestershire Women home ground. n=1 (110, Jul 2026 backfill) — wide band until more data.",
    ),
    "denton_road": Venue(
        "denton_road", "Denton Road, Horton", "Horton", "England", "WTB",
        avg_first_innings=78, avg_low=60, avg_high=105,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        chase_win_pct=0.50,
        notes="Northamptonshire/Derbyshire Women fixture ground. n=1 (77, Jul 2026 backfill) — low-scoring "
              "single sample, wide band until more data.",
    ),
    # Moved here from BLAST_VENUES (Jul 2026 mistag fix, see radlett comment there).
    "radlett": Venue(
        "radlett", "Radlett Cricket Club", "Radlett", "England", "WTB",
        avg_first_innings=168, avg_low=152, avg_high=184,
        pitch_type="Variable", dew_factor="LOW", swing_risk="MEDIUM",
        chase_win_pct=0.50,
        notes="Hertfordshire venue used for women's T20 cricket. Estimated avg 168 based on county women's ground benchmarks — no real match data yet.",
    ),
}

# Alias keys matching the venue_keys the scrapers actually emit — the primary
# keys above never matched incoming data ("kia_oval" arrived, "kennington_oval"
# was stored), so WTB lookups silently fell through to men's venue objects
# (e.g. Taunton men's 190 vs women's 147 — a 40+ run inflation).
WTB_VENUES["kia_oval"]   = WTB_VENUES["kennington_oval"]
WTB_VENUES["taunton"]    = WTB_VENUES["the_cooper_associates_county_ground"]
WTB_VENUES["chelmsford"] = WTB_VENUES["county_ground_chelmsford"]
WTB_VENUES["rose_bowl"]  = WTB_VENUES["the_rose_bowl"]
WTB_VENUES["riverside"]  = WTB_VENUES["riverside_ground"]

# ─────────────────────────────────────────────────────────────────────────────
# WT20WC — Women's T20 World Cup 2026 (England) — International venues
# Tournament: 12 Jun – 5 Jul 2026 · 7 venues · 17 matches
# ─────────────────────────────────────────────────────────────────────────────
WT20WC_VENUES = {
    "lords": Venue(
        "lords", "Lord's Cricket Ground", "London", "England", "WT20WC",
        avg_first_innings=152, avg_low=135, avg_high=169,
        pitch_type="Swing", dew_factor="MEDIUM", swing_risk="MEDIUM",
        chase_win_pct=0.46,  # 1st innings advantage 0.54
        notes="WT20WC 2026 Final (5 Jul). Double-header group stage (28 Jun). Iconic venue, slope affects movement.",
    ),
    "the_oval": Venue(
        "the_oval", "The Oval (Kia Oval)", "London", "England", "WT20WC",
        avg_first_innings=158, avg_low=145, avg_high=171,
        pitch_type="Flat", dew_factor="LOW", swing_risk="LOW",
        chase_win_pct=0.49,  # 1st innings advantage 0.51
        notes="WT20WC 2026 Semi-finals (30 Jun + 2 Jul). Flatter, truer surface. High-scoring ground.",
    ),
    "edgbaston": Venue(
        "edgbaston", "Edgbaston Cricket Ground", "Birmingham", "England", "WT20WC",
        avg_first_innings=149, avg_low=138, avg_high=160,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="HIGH",
        chase_win_pct=0.44,  # 1st innings advantage 0.56
        notes="WT20WC 2026 Opener (12 Jun: ENG vs SRI). Also IND vs PAK (14 Jun), NED vs BAN (14 Jun). Seam-friendly.",
    ),
    "old_trafford": Venue(
        "old_trafford", "Emirates Old Trafford", "Manchester", "England", "WT20WC",
        avg_first_innings=147, avg_low=135, avg_high=159,
        pitch_type="Swing", dew_factor="LOW", swing_risk="HIGH",
        chase_win_pct=0.43,  # 1st innings advantage 0.57
        notes="WT20WC 2026 Group stage (AUS vs SA, IND vs SA). High rain risk, seam paradise.",
    ),
    "headingley": Venue(
        "headingley", "Headingley Cricket Ground", "Leeds", "England", "WT20WC",
        avg_first_innings=150, avg_low=140, avg_high=160,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="MEDIUM",
        chase_win_pct=0.45,  # 1st innings advantage 0.55
        notes="WT20WC 2026 Group-stage host. Fast outfield, partisan crowd. Yorkshire weather.",
    ),
    "county_ground_bristol": Venue(
        "county_ground_bristol", "County Ground Bristol", "Bristol", "England", "WT20WC",
        avg_first_innings=155, avg_low=148, avg_high=162,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="LOW",
        chase_win_pct=0.48,  # 1st innings advantage 0.52
        notes="WT20WC 2026 Group matches (SA vs NED, WI vs SRI, WI vs IRE). High-scoring county ground.",
    ),
    "rose_bowl_southampton": Venue(
        "rose_bowl_southampton", "The Ageas Bowl", "Southampton", "England", "WT20WC",
        avg_first_innings=155, avg_low=147, avg_high=163,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="LOW",
        chase_win_pct=0.51,  # Dew flattens 1st innings advantage (0.49)
        notes="WT20WC 2026 Group-stage host. Highest dew risk (0.45). South Coast location. On-site hotel.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# THE_HUNDRED — England (same venues as T20_BLAST, just different tournament)
# ─────────────────────────────────────────────────────────────────────────────
THE_HUNDRED_VENUES = {k: Venue(**{**vars(v), "league": "THE_HUNDRED"}) for k, v in BLAST_VENUES.items()}

# ─────────────────────────────────────────────────────────────────────────────
# MPL — Madhya Pradesh Premier League (Indian domestic T20)
# IMPORTANT: MPL 2026 venues are Holkar & Daly College (Indore only).
# Gwalior (2024–2025 venue) is included for historical context and backtesting only.
# ─────────────────────────────────────────────────────────────────────────────
MPPL_VENUES = {
    "holkar_indore_mpl": Venue(
        "holkar_indore_mpl", "Holkar Cricket Stadium", "Indore", "India", "MPPL",
        avg_first_innings=160, avg_low=140, avg_high=190,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="LOW",
        chase_win_pct=0.80,  # 8/9 T20 domestic wins batting 2nd (reference; no MPL history)
        notes="⭐ MPL 2026 MAIN VENUE (Indore). No MPL match history yet — projections based on T20 domestic/T20I data. "
              "Batsman's paradise: flat, short square boundaries (~56m), fast outfield. T20 domestic avg 160, 8/9 chase wins. "
              "T20I avg 200 (high-scoring). CAUTION: Project with wider bands until 2026 MPL matches start. Capacity 30,000.",
    ),
    "daly_college_indore_mpl": Venue(
        "daly_college_indore_mpl", "Daly College Ground", "Indore", "India", "MPPL",
        avg_first_innings=165, avg_low=145, avg_high=185,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="MEDIUM",
        chase_win_pct=0.50,  # No data — neutral assumption
        notes="⭐ MPL 2026 SECONDARY VENUE (Indore). Zero structured pitch/scoring data. Historic school ground (est. 1910). "
              "Matches here have restricted public ticket sales, limiting available information. "
              "CAUTION: Entirely data-starved — treat projections as placeholder until 2026 MPL matches provide feedback.",
    ),
    "gwalior_scindia_historical": Venue(
        "gwalior_scindia_historical", "Shrimant Madhavrao Scindia Stadium", "Gwalior", "India", "MPPL",
        avg_first_innings=171, avg_low=155, avg_high=195,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="LOW",
        chase_win_pct=0.57,  # 8 wins batting second vs fewer batting first (MPL 2024)
        notes="🏛️ HISTORICAL REFERENCE ONLY — not used in MPL 2026 (venue moved to Indore). "
              "Hosted MPL 2024–2025. Flat, batting-friendly (avg 171). Fast outfield. Multiple 200+ totals. "
              "Chase advantage (57%) — useful for understanding league-level tendencies. Capacity 30–50k. "
              "Use for backtest calibration, not live 2026 predictions.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# KPL / Maharaja Trophy — Karnataka Premier League (Indian domestic T20)
# Calibrated from T20 domestic records (202, 91, 63 matches respectively)
# ─────────────────────────────────────────────────────────────────────────────
KPL_VENUES = {
    "chinnaswamy_bengaluru": Venue(
        "chinnaswamy_bengaluru", "M. Chinnaswamy Stadium", "Bangalore", "India", "KPL",
        avg_first_innings=168, avg_low=150, avg_high=190,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="LOW",
        altitude_m=920, chase_win_pct=0.56,  # 113/202 matches (55.9%)
        notes="KPL/Maharaja Trophy primary venue. Flat, batting-friendly (avg 168). Short boundaries. "
              "Chase-dominant (56% chase wins). Record: 287/3 high, 82/10 low. Spinners struggle on flat surface.",
    ),
    "mysuru_wadeyar": Venue(
        "mysuru_wadeyar", "Srikantadatta Narasimha Raja Wadeyar Ground", "Mysuru", "India", "KPL",
        avg_first_innings=158, avg_low=140, avg_high=180,
        pitch_type="Flat", dew_factor="MEDIUM", swing_risk="LOW",
        chase_win_pct=0.55,  # 50/91 matches (54.9%)
        notes="KPL/Maharaja Trophy second venue. High-scoring, balanced surface (avg 158). Record: 240/2 high, 62/6 low. "
              "Helps both bat and ball; batters dominate middle overs. Slight chase advantage (55%).",
    ),
    "hubballi_ksca": Venue(
        "hubballi_ksca", "KSCA Stadium (Rajnagar)", "Hubballi", "India", "KPL",
        avg_first_innings=151, avg_low=135, avg_high=175,
        pitch_type="Variable", dew_factor="MEDIUM", swing_risk="MEDIUM",
        chase_win_pct=0.57,  # 36/63 matches (57.1%)
        notes="KPL/Maharaja Trophy third venue. Most bowler-friendly (avg 151, fewest 190+ scores). "
              "Balanced surface but lower-scoring overall. Record: 245/6 high, 48/6 low. "
              "Clear chasing advantage (57%) — strongest chase edge of the three venues.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# T20WC — Men's T20 World Cup (International venues)
# STATUS: REMOVED UNTIL VERIFIED DATA AVAILABLE
# Reason: No actual T20WC match scorecards available for calibration.
# Current estimates would be unreliable for international-format predictions.
# TODO: Gather T20WC 2024/2022 match data (first-innings scores, toss outcomes) and recalibrate.
# ─────────────────────────────────────────────────────────────────────────────
T20WC_VENUES = {}

# ─────────────────────────────────────────────────────────────────────────────
# TG20 — Telangana T20 League 2026 (single venue: Rajiv Gandhi, Uppal, Hyderabad)
# Calibrated from 8 completed matches (21-25 Jun 2026).
# Scores range 130-258 (avg ~190); 7/8 won batting second — strong chase bias.
# Separate key from IPL's "rajiv_gandhi" to preserve IPL venue stats.
# ─────────────────────────────────────────────────────────────────────────────
# TG20 plays its entire season at this one venue. Several call sites outside
# get_venue() need this exact key string (to store/display/compare directly,
# not just to fetch a Venue object) — they import this constant instead of
# each hardcoding the literal string, so there's one place to change it.
TG20_VENUE_KEY = "rajiv_gandhi_uppal_tg20"

TG20_VENUES = {
    "rajiv_gandhi_uppal_tg20": Venue(
        "rajiv_gandhi_uppal_tg20", "Rajiv Gandhi International Cricket Stadium, Uppal", "Hyderabad", "India", "TG20",
        avg_first_innings=190, avg_low=130, avg_high=258,
        pitch_type="Flat", dew_factor="HIGH", swing_risk="LOW",
        chase_win_pct=0.65,  # observed 87.5% (7/8) shrunk toward 50% prior — n=8 only
        notes="TG20 2026 sole venue. n=8 clean matches (excluding DLS-affected M7). "
              "Observed chase wins: 7/8 (87.5%) — very high but n=8 thin; model uses 0.65 (shrunk toward prior). "
              "Score range 130-258 (avg ~190); volatile — use wide projection bands. "
              "Night fixtures under lights with Hyderabad dew probable contributor to chase dominance. "
              "Monsoon-window tournament (21 Jun - 11 Jul) — rain interruptions possible. "
              "Surface expected to slow/turn in back half of season as pitch wears. Recalibrate at n≥15.",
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
    **T20_MUMBAI_VENUES,
    **THE_HUNDRED_VENUES,
    **MPPL_VENUES,
    **KPL_VENUES,
    **TG20_VENUES,
    **T20WC_VENUES,
    **WTB_VENUES,
    **WT20WC_VENUES,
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
    "spitfire_ground":         BLAST_VENUES["spitfire_ground"],   # keep for backward compat
    "st_lawrence":             BLAST_VENUES["spitfire_ground"],   # BUG 15: official name alias was missing
    "st_lawrence_ground":      BLAST_VENUES["spitfire_ground"],   # also map full official name
    "college_ground_cheltenham": BLAST_VENUES["county_cheltenham"],  # Women's T20 Blast venue
    "college_ground":          BLAST_VENUES["county_cheltenham"],  # Generic college ground reference
    "cheltenham_college":      BLAST_VENUES["county_cheltenham"],  # Alternative name
    "cheltenham_college_ground": BLAST_VENUES["county_cheltenham"],  # Full name variant
    "supersport_park":         SA20_VENUES["supersport_centurion"],
    "national_cricket_centre": CPL_VENUES["brian_lara"],
    # LPL aliases
    "r_premadasa":             LPL_VENUES["premadasa"],
    "mahinda_rajapaksa":       LPL_VENUES["hambantota"],
    "rangiri_dambulla":        LPL_VENUES["dambulla"],
    # T20 Mumbai aliases — map common keys to the T20_MUMBAI-registered venue object
    "wankhede_mca":            T20_MUMBAI_VENUES["wankhede_t20m"],
    "mumbai_t20_wankhede":     T20_MUMBAI_VENUES["wankhede_t20m"],
    # KPL aliases (Maharaja Trophy KSCA T20)
    "mysore":                  KPL_VENUES["mysuru_wadeyar"],
    "mysore_warriors":         KPL_VENUES["mysuru_wadeyar"],
    "wadeyar":                 KPL_VENUES["mysuru_wadeyar"],
    "srikantadatta":           KPL_VENUES["mysuru_wadeyar"],
    "srikantadatta_narasimha": KPL_VENUES["mysuru_wadeyar"],
    "mysuru":                  KPL_VENUES["mysuru_wadeyar"],
    "bengaluru":               KPL_VENUES["chinnaswamy_bengaluru"],
    "chinnaswamy":             KPL_VENUES["chinnaswamy_bengaluru"],
    "hubballi":                KPL_VENUES["hubballi_ksca"],
    "hubli":                   KPL_VENUES["hubballi_ksca"],
}


# Per-league venue maps for league-priority resolution in get_venue().
# Order/merging of VENUE_DATABASE is unchanged — this only adds a more
# specific lookup path when the caller knows the league.
_LEAGUE_VENUE_MAPS: dict[str, dict] = {
    "IPL": IPL_VENUES, "PSL": PSL_VENUES, "T20_BLAST": BLAST_VENUES,
    "CPL": CPL_VENUES, "ILT20": ILT20_VENUES, "SA20": SA20_VENUES,
    "BBL": BBL_VENUES, "MLC": MLC_VENUES, "LPL": LPL_VENUES,
    "T20_MUMBAI": T20_MUMBAI_VENUES, "THE_HUNDRED": THE_HUNDRED_VENUES,
    "MPPL": MPPL_VENUES, "KPL": KPL_VENUES, "TG20": TG20_VENUES,
    "WTB": WTB_VENUES, "WT20WC": WT20WC_VENUES,
    # Same 8 physical grounds as THE_HUNDRED (men's) — real-world fact, not
    # an assumption: both competitions are hosted at identical stadiums.
    # Reusing the dict rather than duplicating it or leaving it unmapped.
    "THE_HUNDRED_WOMEN": THE_HUNDRED_VENUES,
}


def get_venue(venue_key: str, league: str = "") -> Venue | None:
    """Case-insensitive lookup with partial-match fallback.

    Pass `league` when known so that shared physical grounds (e.g. Wankhede,
    Trent Bridge) return the correct league-registered Venue object instead of
    whichever league's entry happened to win the VENUE_DATABASE merge.
    """
    key = venue_key.lower().replace(" ", "_").replace("-", "_")

    # ── TG20: all matches at Rajiv Gandhi, Uppal, Hyderabad ──
    if league == "TG20":
        return TG20_VENUES[TG20_VENUE_KEY]

    # ── T20_MUMBAI: all matches at Wankhede → return T20_MUMBAI-registered object ──
    if league == "T20_MUMBAI":
        return T20_MUMBAI_VENUES["wankhede_t20m"]

    # ── WT20WC: league-specific overrides (before generic database lookup) ──
    if league == "WT20WC":
        if "ageas" in key:
            return WT20WC_VENUES.get("rose_bowl_southampton")
        if key == "the_oval":
            return WT20WC_VENUES.get("the_oval")
        if key in WT20WC_VENUES:
            return WT20WC_VENUES[key]

    # ── League-priority lookup (Jul 2026 fix) ────────────────────────────────
    # The merged VENUE_DATABASE lets later league sections overwrite earlier
    # ones for shared physical grounds: WTB_VENUES (merged last) clobbered the
    # men's entries for edgbaston, old_trafford, lords, headingley and
    # trent_bridge — men's Blast projections at those grounds silently anchored
    # on women's averages (e.g. Trent Bridge 132 vs the real ~175). When the
    # caller knows the league, resolve inside that league's own venue map first.
    _lg_map = _LEAGUE_VENUE_MAPS.get(league)
    if _lg_map:
        if key in _lg_map:
            return _lg_map[key]
        for k, v in _lg_map.items():
            if key in k or k in key:
                return v

    if key in VENUE_DATABASE:
        return VENUE_DATABASE[key]

    for k, v in VENUE_DATABASE.items():
        if key in k or k in key:
            return v
    return None