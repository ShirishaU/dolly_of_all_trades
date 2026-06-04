from dataclasses import dataclass, field
from typing import List


@dataclass
class Player:
    player_id: str
    name: str
    country: str
    role: str                   # OPENER | TOP_ORDER | MIDDLE_ORDER | FINISHER | ALL_ROUNDER | BOWLER | WK_BATTER
    tier: str                   # T1_EXPLOSIVE | T1_POWER | T2 | BOWLER | KEEPER
    t20_sr: float               # career T20 strike rate
    batting_adj: int            # runs to add/subtract when this batter is ACTIVELY BATTING well
    batting_sr_trigger: float   # SR threshold that activates the batting_adj
    batting_cut_no_sr: float    # if SR >= this and set, CUT all NO positions
    over_trigger: int           # over after which batter is considered "set"
    bowling_adj: int            # runs to subtract from projection when this bowler fires
    absence_batting_adj: int    # adjustment when this batter is ABSENT (runs change)
    absence_bowling_adj: int    # adjustment when this bowler is ABSENT (runs change to batting team)
    absence_prob_adj: float     # probability shift when absent (positive = batting team benefits)
    teams: List[str]            # current franchise teams
    flags: List[str]            # BIMODAL | DEBUTANT_KILLER | DEW_SENSITIVE | etc.
    notes: str = ""


# ─────────────────────────────────────────────────────────────────────────────
# TIER 1 — WORLD-CLASS EXPLOSIVE OPENERS
# ─────────────────────────────────────────────────────────────────────────────
TIER1_OPENERS = {
    "abhishek_sharma": Player(
        "abhishek_sharma", "Abhishek Sharma", "India", "OPENER", "T1_EXPLOSIVE",
        t20_sr=190, batting_adj=16, batting_sr_trigger=231, batting_cut_no_sr=180, over_trigger=3,
        bowling_adj=0, absence_batting_adj=-20, absence_bowling_adj=0, absence_prob_adj=-0.15,
        teams=["SRH"], flags=["BIMODAL", "OVER_1_SIGNAL"],
        notes="World #1 T20I batter. SR 190+. Bimodal SRH signal — Over 1 tells everything.",
    ),
    "vaibhav_sooryavanshi": Player(
        "vaibhav_sooryavanshi", "Vaibhav Sooryavanshi", "India", "OPENER", "T1_EXPLOSIVE",
        t20_sr=220, batting_adj=25, batting_sr_trigger=200, batting_cut_no_sr=200, over_trigger=1,
        bowling_adj=0, absence_batting_adj=-25, absence_bowling_adj=0, absence_prob_adj=-0.18,
        teams=["RR"], flags=["ANY_BOUNDARY_OVER_1"],
        notes="Most dangerous RR opener. SR 220+. First 3 overs = max impact.",
    ),
    "travis_head": Player(
        "travis_head", "Travis Head", "Australia", "OPENER", "T1_EXPLOSIVE",
        t20_sr=175, batting_adj=25, batting_sr_trigger=198, batting_cut_no_sr=160, over_trigger=2,
        bowling_adj=0, absence_batting_adj=-18, absence_bowling_adj=0, absence_prob_adj=-0.14,
        teams=["SRH", "Australia"], flags=[],
        notes="Former World #1. Explosive powerplay. Projection jumps 25 runs if SR 160+ after over 2.",
    ),
    "phil_salt": Player(
        "phil_salt", "Phil Salt", "England", "OPENER", "T1_EXPLOSIVE",
        t20_sr=165, batting_adj=15, batting_sr_trigger=155, batting_cut_no_sr=155, over_trigger=3,
        bowling_adj=0, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["RCB", "England"], flags=[],
        notes="World Top 5. SR 165 in T20Is. Add +15 runs to projection ceiling when set.",
    ),
    "jos_buttler": Player(
        "jos_buttler", "Jos Buttler", "England", "OPENER", "T1_EXPLOSIVE",
        t20_sr=163, batting_adj=15, batting_sr_trigger=175, batting_cut_no_sr=155, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-20, absence_bowling_adj=0, absence_prob_adj=-0.15,
        teams=["GT", "England"], flags=[],
        notes="Elite finisher + opener. SR 163 IPL 2025. Market underprices Buttler absence.",
    ),
    "fakhar_zaman": Player(
        "fakhar_zaman", "Fakhar Zaman", "Pakistan", "OPENER", "T1_EXPLOSIVE",
        t20_sr=143, batting_adj=12, batting_sr_trigger=138, batting_cut_no_sr=150, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-15, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["PZ", "Pakistan"], flags=["SLOW_STARTER"],
        notes="PSL anchor. Slow starter but accelerates hard. Set after over 10 + SR 150+ = hold YES.",
    ),
    "kusal_mendis": Player(
        "kusal_mendis", "Kusal Mendis", "Sri Lanka", "OPENER", "T1_EXPLOSIVE",
        t20_sr=158, batting_adj=15, batting_sr_trigger=155, batting_cut_no_sr=155, over_trigger=3,
        bowling_adj=0, absence_batting_adj=-15, absence_bowling_adj=0, absence_prob_adj=-0.12,
        teams=["PZ", "Sri Lanka"], flags=[],
        notes="PZ PSL 2026. 500+ runs this season. Often outscores Babar.",
    ),
    # ishan_kishan — correct/updated entry is in IPL_2026_PLAYERS below (SR 162, T1_EXPLOSIVE, SRH+Notts+India). Removed stale duplicate here.
    "tim_seifert": Player(
        "tim_seifert", "Tim Seifert", "New Zealand", "OPENER", "T1_EXPLOSIVE",
        t20_sr=148, batting_adj=12, batting_sr_trigger=145, batting_cut_no_sr=148, over_trigger=3,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["KKR", "BBL", "CPL"], flags=[],
        notes="125* in franchise cricket 2025. BBL and CPL. Explosive opener.",
    ),
    "nicholas_pooran": Player(
        "nicholas_pooran", "Nicholas Pooran", "West Indies", "TOP_ORDER", "T1_EXPLOSIVE",
        t20_sr=196, batting_adj=20, batting_sr_trigger=187, batting_cut_no_sr=160, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-18, absence_bowling_adj=0, absence_prob_adj=-0.14,
        teams=["LSG", "CPL", "ILT20"], flags=[],
        notes="Most runs in T20s 2025 — 1888 runs SR 163. Left-hand destroyer. Bats anywhere.",
    ),
    "quinton_de_kock": Player(
        "quinton_de_kock", "Quinton de Kock", "South Africa", "OPENER", "T1_EXPLOSIVE",
        t20_sr=148, batting_adj=12, batting_sr_trigger=145, batting_cut_no_sr=148, over_trigger=3,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["MI", "SA20"], flags=[],
        notes="SA20 and IPL. Consistent 40s and 50s. Loss = projection drops 10 runs.",
    ),
    "rahmanullah_gurbaz": Player(
        "rahmanullah_gurbaz", "Rahmanullah Gurbaz", "Afghanistan", "OPENER", "T1_EXPLOSIVE",
        t20_sr=158, batting_adj=12, batting_sr_trigger=155, batting_cut_no_sr=155, over_trigger=2,
        bowling_adj=0, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["ILT20", "CPL"], flags=[],
        notes="ILT20 and CPL. Explosive Afghanistan opener. Dangerous vs pace.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# TIER 1 — WORLD-CLASS MIDDLE ORDER POWER HITTERS
# ─────────────────────────────────────────────────────────────────────────────
TIER1_MIDDLE = {
    "suryakumar_yadav": Player(
        "suryakumar_yadav", "Suryakumar Yadav", "India", "MIDDLE_ORDER", "T1_EXPLOSIVE",
        t20_sr=187, batting_adj=15, batting_sr_trigger=170, batting_cut_no_sr=170, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-18, absence_bowling_adj=0, absence_prob_adj=-0.15,
        teams=["MI", "India", "Triumph Knights"], flags=["360_DEGREE", "BIMODAL"],
        notes="World #1 T20I batter 2024-25. SR 187. 360° hitter. FORM_CONCERN: IPL 2026 only 270 runs avg 20.77 SR 147 — worst since 2017. batting_adj temporarily reduced 22→15 until form returns. T20 WC 2026 winner as captain. Home Wankhede ground for T20 Mumbai.",
    ),
    "tilak_varma": Player(
        "tilak_varma", "Tilak Varma", "India", "MIDDLE_ORDER", "T1_POWER",
        t20_sr=172, batting_adj=20, batting_sr_trigger=160, batting_cut_no_sr=160, over_trigger=15,
        bowling_adj=0, absence_batting_adj=-15, absence_bowling_adj=0, absence_prob_adj=-0.12,
        teams=["MI", "India"], flags=[],
        notes="IPL 2026 star. 101 off 45 vs GT. Death hitter. SR 172 in death overs.",
    ),
    "heinrich_klaasen": Player(
        "heinrich_klaasen", "Heinrich Klaasen", "South Africa", "MIDDLE_ORDER", "T1_POWER",
        t20_sr=158, batting_adj=15, batting_sr_trigger=173, batting_cut_no_sr=155, over_trigger=13,
        bowling_adj=0, absence_batting_adj=-15, absence_bowling_adj=0, absence_prob_adj=-0.12,
        teams=["SRH", "SA20"], flags=["ORANGE_CAP_2026"],
        notes="SRH key batter. Orange Cap 2026. 320 runs this IPL. Death hitter confirmed.",
    ),
    "tim_david": Player(
        "tim_david", "Tim David", "Australia", "FINISHER", "T1_POWER",
        t20_sr=190, batting_adj=25, batting_sr_trigger=234, batting_cut_no_sr=170, over_trigger=15,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["RCB", "Australia"], flags=["DEATH_SPECIALIST"],
        notes="World #1 T20I middle order by impact. SR 190. Any time over 15+: Cut ALL NO. +25 runs.",
    ),
    "glenn_maxwell": Player(
        "glenn_maxwell", "Glenn Maxwell", "Australia", "MIDDLE_ORDER", "T1_POWER",
        t20_sr=162, batting_adj=15, batting_sr_trigger=160, batting_cut_no_sr=160, over_trigger=10,
        bowling_adj=-8, absence_batting_adj=-15, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["HYD_PSL", "Australia"], flags=["MAXWELL_ABSENT_KEY_FLAG"],
        notes="HYD PSL 2026. 70 off 37. Maxwell absent = key absence flag.",
    ),
    "rinku_singh": Player(
        "rinku_singh", "Rinku Singh", "India", "FINISHER", "T1_POWER",
        t20_sr=155, batting_adj=15, batting_sr_trigger=189, batting_cut_no_sr=155, over_trigger=17,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["KKR", "India"], flags=["DEATH_SPECIALIST"],
        notes="KKR finisher. Death specialist. Can score 30+ in 2 overs.",
    ),
    "hardik_pandya": Player(
        "hardik_pandya", "Hardik Pandya", "India", "ALL_ROUNDER", "T1_POWER",
        t20_sr=165, batting_adj=15, batting_sr_trigger=150, batting_cut_no_sr=155, over_trigger=16,
        bowling_adj=-8, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["MI", "India"], flags=["DUAL_THREAT"],
        notes="MI captain. Death hitter + pace. Over 16+ batting: +15 runs always.",
    ),
    "andre_russell": Player(
        "andre_russell", "Andre Russell", "West Indies", "ALL_ROUNDER", "T1_POWER",
        t20_sr=170, batting_adj=20, batting_sr_trigger=160, batting_cut_no_sr=160, over_trigger=15,
        bowling_adj=-10, absence_batting_adj=-15, absence_bowling_adj=0, absence_prob_adj=-0.12,
        teams=["CPL", "West Indies"], flags=["DUAL_THREAT", "DEATH_SPECIALIST"],
        notes="CPL legend. Death destroyer. Any time batting over 15: +20 runs.",
    ),
    "liam_livingstone": Player(
        "liam_livingstone", "Liam Livingstone", "England", "MIDDLE_ORDER", "T1_POWER",
        t20_sr=158, batting_adj=15, batting_sr_trigger=150, batting_cut_no_sr=155, over_trigger=10,
        bowling_adj=-8, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["SRH", "England"], flags=["BLAST_SPECIALIST"],
        notes="T20 Blast star. English conditions expert. Big sixes vs spin.",
    ),
    "tristan_stubbs": Player(
        "tristan_stubbs", "Tristan Stubbs", "South Africa", "MIDDLE_ORDER", "T1_POWER",
        t20_sr=137, batting_adj=10, batting_sr_trigger=120, batting_cut_no_sr=145, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["SA20", "Hampshire"], flags=["BLAST_SPECIALIST"],
        notes="SA20 star. 900+ runs in 2025 T20s. Hampshire T20 Blast 2026 — 69* off debut vs Essex (May 26). Not in IPL 2026. Rising rapidly.",
    ),
    "shimron_hetmyer": Player(
        "shimron_hetmyer", "Shimron Hetmyer", "West Indies", "FINISHER", "T1_POWER",
        t20_sr=155, batting_adj=15, batting_sr_trigger=148, batting_cut_no_sr=152, over_trigger=17,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["RR", "CPL"], flags=["DEATH_SPECIALIST"],
        notes="CPL death hitter. SR 155. RR finisher. Dangerous last 3 overs.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# TIER 2 — STRONG T20 BATTERS
# ─────────────────────────────────────────────────────────────────────────────
TIER2_BATTERS = {
    # virat_kohli — correct entry is below in IPL_2026_PLAYERS (SR 139, adj 12). Removed stale duplicate here.
    "babar_azam": Player(
        "babar_azam", "Babar Azam", "Pakistan", "TOP_ORDER", "T2",
        t20_sr=138, batting_adj=8, batting_sr_trigger=140, batting_cut_no_sr=155, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["PZ", "Pakistan"], flags=["ANCHOR", "PLAYOFF_MASTER"],
        notes="PZ anchor. H2H 4-0 vs IU in playoffs. +8 runs when set over 12.",
    ),
    "devon_conway": Player(
        "devon_conway", "Devon Conway", "New Zealand", "TOP_ORDER", "T2",
        t20_sr=140, batting_adj=8, batting_sr_trigger=138, batting_cut_no_sr=155, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["IU_PSL", "New Zealand"], flags=["ANCHOR"],
        notes="IU PSL anchor. Steady accumulator. Loss = projection drops 10 runs.",
    ),
    "mark_chapman": Player(
        "mark_chapman", "Mark Chapman", "New Zealand", "MIDDLE_ORDER", "T2",
        t20_sr=148, batting_adj=12, batting_sr_trigger=145, batting_cut_no_sr=155, over_trigger=15,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["IU_PSL"], flags=["DEATH_FINISHER"],
        notes="IU PSL match winner. 69* off 33. Death finisher. Set over 15 = +12 runs.",
    ),
    "shadab_khan": Player(
        "shadab_khan", "Shadab Khan", "Pakistan", "ALL_ROUNDER", "T2",
        t20_sr=115, batting_adj=6, batting_sr_trigger=159, batting_cut_no_sr=150, over_trigger=99,
        bowling_adj=-12, absence_batting_adj=0, absence_bowling_adj=10, absence_prob_adj=-0.10,
        teams=["IU_PSL", "Pakistan"], flags=["WICKET_CLUSTER"],
        notes="IU captain/spin. When Shadab fires = wickets in clusters = IU win signal.",
    ),
    # moeen_ali entry removed here — merged into T20_BLAST_PLAYERS entry below (teams now includes KK_PSL)
    "shai_hope": Player(
        "shai_hope", "Shai Hope", "West Indies", "TOP_ORDER", "T2",
        t20_sr=128, batting_adj=8, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["CPL"], flags=["ANCHOR"],
        notes="CPL 2025 breakout. Consistent 40s and 50s. +8 runs when set.",
    ),
    "marcus_stoinis": Player(
        "marcus_stoinis", "Marcus Stoinis", "Australia", "ALL_ROUNDER", "T2",
        t20_sr=148, batting_adj=10, batting_sr_trigger=155, batting_cut_no_sr=158, over_trigger=12,
        bowling_adj=-8, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["PBKS", "BBL", "Australia"], flags=["DUAL_THREAT"],
        notes="Aggressive all-rounder. Standard outlier at 155+ SR.",
    ),
    "rovman_powell": Player(
        "rovman_powell", "Rovman Powell", "West Indies", "MIDDLE_ORDER", "T2",
        t20_sr=162, batting_adj=15, batting_sr_trigger=155, batting_cut_no_sr=158, over_trigger=15,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["KKR", "CPL", "West Indies"], flags=["DEATH_SPECIALIST"],
        notes="KKR IPL 2026. CPL death specialist. SR 162. When he enters death overs = +15 runs projection.",
    ),
    # faf_du_plessis — correct entry is below (SR 142, NOT in RCB 2026, SA20 only). Removed stale duplicate here.
    "harry_brook": Player(
        "harry_brook", "Harry Brook", "England", "TOP_ORDER", "T2",
        t20_sr=152, batting_adj=15, batting_sr_trigger=148, batting_cut_no_sr=155, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["England", "T20_BLAST"], flags=["BLAST_SPECIALIST"],
        notes="England new captain. T20 Blast star. SR 152. When set in Blast = +15 runs.",
    ),
    "jason_roy": Player(
        "jason_roy", "Jason Roy", "England", "OPENER", "T2",
        t20_sr=148, batting_adj=10, batting_sr_trigger=145, batting_cut_no_sr=152, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["KK_PSL", "England"], flags=[],
        notes="KK PSL opener. 85 last game. Explosive starter.",
    ),
    "sunil_narine": Player(
        "sunil_narine", "Sunil Narine", "West Indies", "ALL_ROUNDER", "T2",
        t20_sr=158, batting_adj=12, batting_sr_trigger=165, batting_cut_no_sr=168, over_trigger=5,
        bowling_adj=-12, absence_batting_adj=-10, absence_bowling_adj=10, absence_prob_adj=-0.08,
        teams=["KKR", "CPL"], flags=["MYSTERY_SPIN", "DUAL_THREAT"],
        notes="KKR spin legend. Top order CPL. Death batting SR 158. Both variables active.",
    ),
    "azam_khan": Player(
        "azam_khan", "Azam Khan", "Pakistan", "MIDDLE_ORDER", "T2",
        t20_sr=145, batting_adj=10, batting_sr_trigger=169, batting_cut_no_sr=152, over_trigger=15,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["KK_PSL", "Pakistan"], flags=[],
        notes="PSL power hitter. SR 145. 236 runs this PSL.",
    ),
    "usman_khan": Player(
        "usman_khan", "Usman Khan", "Pakistan", "MIDDLE_ORDER", "T2",
        t20_sr=158, batting_adj=16, batting_sr_trigger=199, batting_cut_no_sr=158, over_trigger=15,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["HYD_PSL", "Pakistan"], flags=["DEATH_SPECIALIST"],
        notes="101 last PSL game. Death hitter. When set at death = +15 runs.",
    ),
    "sahibzada_farhan": Player(
        "sahibzada_farhan", "Sahibzada Farhan", "Pakistan", "OPENER", "T2",
        t20_sr=148, batting_adj=13, batting_sr_trigger=168, batting_cut_no_sr=152, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["MS_PSL", "Pakistan"], flags=["ANCHOR"],
        notes="MS PSL anchor. 249 runs this season. Loss = projection drops 12 runs.",
    ),
    "dewald_brevis": Player(
        "dewald_brevis", "Dewald Brevis", "South Africa", "MIDDLE_ORDER", "T2",
        t20_sr=170, batting_adj=15, batting_sr_trigger=153, batting_cut_no_sr=168, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["CSK", "SA20"], flags=["OUTLIER"],
        notes="CSK IPL 2026 (moved from MI). Returning star. 125 off 56 vs Australia 2025. If set = outlier threshold.",
    ),
    # sanju_samson — correct T1_EXPLOSIVE entry (sr=168, OPENER) is in TIER1_BOWLERS below. Removed stale T2 duplicate here.
    "rishabh_pant": Player(
        "rishabh_pant", "Rishabh Pant", "India", "WK_BATTER", "T2",
        t20_sr=148, batting_adj=10, batting_sr_trigger=152, batting_cut_no_sr=152, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["LSG", "India"], flags=["CHECK_FORM"],
        notes="LSG captain IPL 2026 (moved from DC). Inconsistent this season. Check form before entry.",
    ),
    # rohit_sharma — correct entry (sr=139) is in TIER1_BOWLERS below. Removed stale TIER2 duplicate here.
    "aiden_markram": Player(
        "aiden_markram", "Aiden Markram", "South Africa", "TOP_ORDER", "T2",
        t20_sr=138, batting_adj=8, batting_sr_trigger=140, batting_cut_no_sr=152, over_trigger=12,
        bowling_adj=-6, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["LSG", "SA20"], flags=[],
        notes="LSG IPL 2026 (moved from SRH). SA20 captain. Consistent 40-60s. Set over 12 = +8 runs.",
    ),
    "pathum_nissanka": Player(
        "pathum_nissanka", "Pathum Nissanka", "Sri Lanka", "OPENER", "T2",
        t20_sr=142, batting_adj=8, batting_sr_trigger=140, batting_cut_no_sr=152, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-15, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["DC", "Sri Lanka"], flags=[],
        notes="245 runs this IPL. DC top order weakened when absent.",
    ),
    "david_warner": Player(
        "david_warner", "David Warner", "Australia", "OPENER", "T2",
        t20_sr=150, batting_adj=12, batting_sr_trigger=148, batting_cut_no_sr=155, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-20, absence_bowling_adj=0, absence_prob_adj=-0.12,
        teams=["KK_PSL", "Australia"], flags=[],
        notes="KK PSL. Team confirmed completely different without Warner this season.",
    ),
    "lendl_simmons": Player(
        "lendl_simmons", "Lendl Simmons", "West Indies", "TOP_ORDER", "T2",
        t20_sr=138, batting_adj=5, batting_sr_trigger=140, batting_cut_no_sr=155, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["CPL"], flags=[],
        notes="CPL veteran. Steady contributor. No extreme variable.",
    ),
    "daryl_mitchell": Player(
        "daryl_mitchell", "Daryl Mitchell", "New Zealand", "MIDDLE_ORDER", "T2",
        t20_sr=138, batting_adj=5, batting_sr_trigger=142, batting_cut_no_sr=155, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["BBL", "CPL"], flags=[],
        notes="NZ middle order. Reliable 30-50 scorer.",
    ),
    "romario_shepherd": Player(
        "romario_shepherd", "Romario Shepherd", "West Indies", "ALL_ROUNDER", "T2",
        t20_sr=165, batting_adj=15, batting_sr_trigger=158, batting_cut_no_sr=162, over_trigger=15,
        bowling_adj=-8, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["CPL", "West Indies"], flags=["DUAL_THREAT", "DEATH_SPECIALIST"],
        notes="Death batting + pace. CPL legend. SR 165 batting. +15 runs death.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# TIER 1 — WORLD-CLASS BOWLERS
# ─────────────────────────────────────────────────────────────────────────────
TIER1_BOWLERS = {
    "jasprit_bumrah": Player(
        "jasprit_bumrah", "Jasprit Bumrah", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-20, absence_batting_adj=0, absence_bowling_adj=20, absence_prob_adj=0.15,
        teams=["MI", "India"], flags=["BUMRAH_STREAK", "DEBUTANT_KILLER"],
        notes="BUMRAH STREAK: 2+ wickets = batting team -20%. ABSENCE: +20 runs ceiling, +15% batting team.",
    ),
    "kagiso_rabada": Player(
        "kagiso_rabada", "Kagiso Rabada", "South Africa", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-20, absence_batting_adj=0, absence_bowling_adj=18, absence_prob_adj=0.14,
        teams=["GT", "SA20", "South Africa"], flags=["DEBUTANT_KILLER", "POWERPLAY_SPECIALIST"],
        notes="Elite T20 pace. Debutant opener vs Rabada = wicket almost certain. -20 runs.",
    ),
    "arshdeep_singh": Player(
        "arshdeep_singh", "Arshdeep Singh", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-15, absence_batting_adj=0, absence_bowling_adj=12, absence_prob_adj=0.10,
        teams=["PBKS", "India"], flags=["SWING_BOWLER", "POWERPLAY_SPECIALIST"],
        notes="Best swing bowler IPL. Powerplay wickets consistent. PBKS key weapon.",
    ),
    "rashid_khan": Player(
        "rashid_khan", "Rashid Khan", "Afghanistan", "ALL_ROUNDER", "BOWLER",
        t20_sr=130, batting_adj=5, batting_sr_trigger=157, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-20, absence_batting_adj=0, absence_bowling_adj=18, absence_prob_adj=0.14,
        teams=["GT", "Afghanistan"], flags=["WORN_PITCH_DEVASTATOR"],
        notes="World's best T20 spinner. Economy under 6 guaranteed. Worn pitch: -20 runs.",
    ),
    "wanindu_hasaranga": Player(
        "wanindu_hasaranga", "Wanindu Hasaranga", "Sri Lanka", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-15, absence_batting_adj=0, absence_bowling_adj=12, absence_prob_adj=0.10,
        teams=["Sri Lanka"], flags=["DEATH_WICKET_SPECIALIST"],
        notes="Death wicket specialist. SR under 12. Hasaranga over 13-18: -15 runs ceiling.",
    ),
    "varun_chakaravarthy": Player(
        "varun_chakaravarthy", "Varun Chakaravarthy", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-15, absence_batting_adj=0, absence_bowling_adj=12, absence_prob_adj=0.10,
        teams=["KKR", "India"], flags=["MYSTERY_SPIN", "WICKET_CLUSTER"],
        notes="World #1 T20I bowler 2026. Mystery action. Takes wickets in clusters.",
    ),
    "shaheen_shah_afridi": Player(
        "shaheen_shah_afridi", "Shaheen Shah Afridi", "Pakistan", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-18, absence_batting_adj=0, absence_bowling_adj=18, absence_prob_adj=0.15,
        teams=["LQ_PSL", "Pakistan"], flags=["SWING_BOWLER"],
        notes="LQ PSL. 21 wickets PSL 2026. SR 10.33. Shaheen defending: -18 runs.",
    ),
    "hasan_ali": Player(
        "hasan_ali", "Hasan Ali", "Pakistan", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-12, absence_batting_adj=0, absence_bowling_adj=10, absence_prob_adj=0.08,
        teams=["KK_PSL", "Pakistan"], flags=["YORKER_SPECIALIST", "DEATH_SPECIALIST"],
        notes="KK PSL. 13 wickets. Yorker specialist. Hasan Ali at death: -12 runs.",
    ),
    "trent_boult": Player(
        "trent_boult", "Trent Boult", "New Zealand", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-15, absence_batting_adj=0, absence_bowling_adj=15, absence_prob_adj=0.12,
        teams=["MI", "New Zealand"], flags=["SWING_BOWLER"],
        notes="MI key bowler when available. ABSENCE = +15 runs ceiling.",
    ),
    "josh_hazlewood": Player(
        "josh_hazlewood", "Josh Hazlewood", "Australia", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-15, absence_batting_adj=0, absence_bowling_adj=15, absence_prob_adj=0.12,
        teams=["RCB", "Australia"], flags=["DEBUTANT_KILLER"],
        notes="RCB key bowler. 13 wickets this IPL. Debutant vs Hazlewood = wicket.",
    ),
    "bhuvneshwar_kumar": Player(
        "bhuvneshwar_kumar", "Bhuvneshwar Kumar", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-12, absence_batting_adj=0, absence_bowling_adj=10, absence_prob_adj=0.08,
        teams=["RCB", "India"], flags=["SWING_BOWLER"],
        notes="Swing in powerplay. RCB 2026. With Hazlewood: DC 75 all out confirmed.",
    ),
    "sufiyan_muqeem": Player(
        "sufiyan_muqeem", "Sufiyan Muqeem", "Pakistan", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-15, absence_batting_adj=0, absence_bowling_adj=12, absence_prob_adj=0.10,
        teams=["PZ_PSL", "Pakistan", "Derbyshire"], flags=["KARACHI_SPECIALIST"],
        notes="PZ PSL + Derbyshire. Most wickets PSL 2026. Muqeem bowling Karachi: -15 runs. Played Derbys May 22 XI.",
    ),
    "adil_rashid": Player(
        "adil_rashid", "Adil Rashid", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-12, absence_batting_adj=0, absence_bowling_adj=10, absence_prob_adj=0.08,
        teams=["England", "T20_BLAST"], flags=["HEADINGLEY_SPECIALIST"],
        notes="T20 Blast. English conditions expert. Headingley: -12 runs.",
    ),
    "ali_raza": Player(
        "ali_raza", "Ali Raza", "Pakistan", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-12, absence_batting_adj=0, absence_bowling_adj=10, absence_prob_adj=0.08,
        teams=["PZ_PSL", "Pakistan"], flags=["IN_FORM_PLAYOFFS"],
        notes="PZ PSL qualifier. 4 and 3 wickets last two games. Hot form in playoffs.",
    ),
    "arafat_minhas": Player(
        "arafat_minhas", "Arafat Minhas", "Pakistan", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-10, absence_batting_adj=0, absence_bowling_adj=8, absence_prob_adj=0.06,
        teams=["MS_PSL", "Pakistan"], flags=[],
        notes="MS PSL. 8 wickets. Good form. Key MS bowling weapon.",
    ),
    "sam_curran": Player(
        "sam_curran", "Sam Curran", "England", "ALL_ROUNDER", "T2",
        t20_sr=138, batting_adj=5, batting_sr_trigger=140, batting_cut_no_sr=155, over_trigger=12,
        bowling_adj=-8, absence_batting_adj=-8, absence_bowling_adj=8, absence_prob_adj=-0.06,
        teams=["England"], flags=["DUAL_THREAT"],
        notes="T20 Blast and IPL all-rounder. Left-arm pace. PBKS use heavily.",
    ),
    # ── Additional IPL / global XI players ──────────────────────────────────
    "ms_dhoni": Player(
        "ms_dhoni", "MS Dhoni", "India", "WK_BATTER", "KEEPER",
        t20_sr=136, batting_adj=10, batting_sr_trigger=150, batting_cut_no_sr=170, over_trigger=16,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.07,
        teams=["CSK", "India"], flags=["DEATH_SPECIALIST", "ANCHOR"],
        notes="CSK finisher & keeper. Death acceleration: +10 runs in overs 18-20 when set.",
    ),
    "kl_rahul": Player(
        "kl_rahul", "KL Rahul", "India", "OPENER", "T2",
        t20_sr=136, batting_adj=14, batting_sr_trigger=166, batting_cut_no_sr=150, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["DC", "India"], flags=["ANCHOR"],
        notes="DC IPL 2026 (moved from LSG). Steady opener. DC top order significantly weaker without him.",
    ),
    "shubman_gill": Player(
        "shubman_gill", "Shubman Gill", "India", "OPENER", "T2",
        t20_sr=148, batting_adj=16, batting_sr_trigger=173, batting_cut_no_sr=155, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["GT", "India"], flags=[],
        notes="GT captain. Consistent 40-70 scorer. SR 148 in IPL. GT weakened if absent.",
    ),
    "sanju_samson": Player(
        "sanju_samson", "Sanju Samson", "India", "OPENER", "T1_EXPLOSIVE",
        t20_sr=168, batting_adj=18, batting_sr_trigger=198, batting_cut_no_sr=165, over_trigger=4,
        bowling_adj=0, absence_batting_adj=-18, absence_bowling_adj=0, absence_prob_adj=-0.13,
        teams=["RR", "India"], flags=["BIMODAL"],
        notes="RR IPL 2026. Explosive on day. Bimodal: big score or cheap dismissal.",
    ),
    "yashasvi_jaiswal": Player(
        "yashasvi_jaiswal", "Yashasvi Jaiswal", "India", "OPENER", "T1_EXPLOSIVE",
        t20_sr=163, batting_adj=18, batting_sr_trigger=155, batting_cut_no_sr=160, over_trigger=3,
        bowling_adj=0, absence_batting_adj=-20, absence_bowling_adj=0, absence_prob_adj=-0.14,
        teams=["RR", "India", "Bandra Blasters"], flags=["OVER_1_SIGNAL"],
        notes="RR opener. IPL 2024 record-breaker. SR 163+. PP pace signal key. Icon: Bandra Blasters (T20 Mumbai 2026).",
    ),
    "faf_du_plessis": Player(
        "faf_du_plessis", "Faf du Plessis", "South Africa", "OPENER", "T2",
        t20_sr=142, batting_adj=10, batting_sr_trigger=142, batting_cut_no_sr=152, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["SA20"], flags=[],
        notes="NOT in RCB 2026 squad — departed after IPL 2025. SA20 only. "
              "Do NOT include as absent for RCB 2026 matches.",
    ),
    "virat_kohli": Player(
        "virat_kohli", "Virat Kohli", "India", "TOP_ORDER", "T2",
        t20_sr=139, batting_adj=21, batting_sr_trigger=171, batting_cut_no_sr=150, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-15, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["RCB", "India"], flags=["ANCHOR"],
        notes="RCB #3. Match-defining innings when set. Anchor role — absence hurts depth.",
    ),
    "rohit_sharma": Player(
        "rohit_sharma", "Rohit Sharma", "India", "OPENER", "T2",
        t20_sr=139, batting_adj=12, batting_sr_trigger=145, batting_cut_no_sr=155, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["MI", "India"], flags=["ANCHOR"],
        notes="MI captain-opener. Anchor + acceleration after over 5. MI structure altered without him.",
    ),
    "ruturaj_gaikwad": Player(
        "ruturaj_gaikwad", "Ruturaj Gaikwad", "India", "OPENER", "T2",
        t20_sr=136, batting_adj=8, batting_sr_trigger=148, batting_cut_no_sr=150, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.07,
        teams=["CSK", "India", "Yorkshire"], flags=[],
        notes="CSK opener-captain. Consistent 40-60 scorer. CSK weakened at top without him. T20 Blast 2026: Yorkshire overseas. Added Jun 2026.",
    ),
    "nitish_kumar_reddy": Player(
        "nitish_kumar_reddy", "Nitish Kumar Reddy", "India", "ALL_ROUNDER", "T2",
        t20_sr=155, batting_adj=10, batting_sr_trigger=150, batting_cut_no_sr=162, over_trigger=12,
        bowling_adj=-5, absence_batting_adj=-8, absence_bowling_adj=5, absence_prob_adj=-0.05,
        teams=["SRH", "India"], flags=["DUAL_THREAT"],
        notes="SRH all-rounder. Lower-order explosiveness. IPL 2024 breakout.",
    ),
    "axar_patel": Player(
        "axar_patel", "Axar Patel", "India", "ALL_ROUNDER", "T2",
        t20_sr=145, batting_adj=8, batting_sr_trigger=145, batting_cut_no_sr=160, over_trigger=14,
        bowling_adj=-7, absence_batting_adj=-5, absence_bowling_adj=6, absence_prob_adj=-0.04,
        teams=["DC", "India"], flags=["DUAL_THREAT"],
        notes="DC captain. Left-arm spin + hard-hitting lower order. Dual threat in all conditions.",
    ),
    "kuldeep_yadav": Player(
        "kuldeep_yadav", "Kuldeep Yadav", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-10, absence_batting_adj=0, absence_bowling_adj=8, absence_prob_adj=0.06,
        teams=["DC", "India"], flags=[],
        notes="DC chinaman. Economy 6.5 IPL. Key wicket-taker. Absence weakens bowling.",
    ),
    "washington_sundar": Player(
        "washington_sundar", "Washington Sundar", "India", "ALL_ROUNDER", "T2",
        t20_sr=138, batting_adj=10, batting_sr_trigger=172, batting_cut_no_sr=150, over_trigger=14,
        bowling_adj=-7, absence_batting_adj=-4, absence_bowling_adj=6, absence_prob_adj=-0.04,
        teams=["GT", "India"], flags=["DUAL_THREAT"],
        notes="GT off-spin all-rounder IPL 2026. Was SRH 2025. Powerplay restrictions specialist.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# IPL 2026 ADDITIONS — players missing from earlier DB audit (added May 2026)
# Covers MI, RR, KKR, DC squads for Matches 69-70 on 24 May 2026.
# Stats sourced from IPL 2025/26 season data and ESPNcricinfo.
# ─────────────────────────────────────────────────────────────────────────────
IPL_2026_ADDITIONS = {

    # ── MUMBAI INDIANS ────────────────────────────────────────────────────────
    "ryan_rickelton": Player(
        "ryan_rickelton", "Ryan Rickelton", "South Africa", "OPENER", "T2",
        t20_sr=151, batting_adj=12, batting_sr_trigger=145, batting_cut_no_sr=160, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.07,
        teams=["MI", "South Africa"], flags=[],
        notes="MI SA WK-opener. IPL 2025: 388 runs at SR 151 in 14 matches. Career IPL 818 runs. Aggressive top-order anchor.",
    ),
    "robin_minz": Player(
        "robin_minz", "Robin Minz", "India", "WK_BATTER", "T2",
        t20_sr=181, batting_adj=10, batting_sr_trigger=175, batting_cut_no_sr=190, over_trigger=2,
        bowling_adj=0, absence_batting_adj=-6, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["MI"], flags=[],
        notes="MI young WK-batter from Jharkhand. Domestic T20 SR 181. Explosive powerplay/death hitter. Limited IPL exposure.",
    ),
    "naman_dhir": Player(
        "naman_dhir", "Naman Dhir", "India", "FINISHER", "T2",
        t20_sr=181, batting_adj=12, batting_sr_trigger=162, batting_cut_no_sr=185, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["MI"], flags=[],
        notes="MI finisher. IPL career SR 180.64. IPL 2025: 252 runs at SR 182.61. Powerful lower-order hitter.",
    ),
    "keshav_maharaj": Player(
        "keshav_maharaj", "Keshav Maharaj", "South Africa", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-7, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.05,
        teams=["MI", "South Africa"], flags=[],
        notes="MI SA left-arm spinner (Santner replacement). SA20 economy 6.54, T20 career economy 7.87. T20 WC 3/24 vs India.",
    ),
    "corbin_bosch": Player(
        "corbin_bosch", "Corbin Bosch", "South Africa", "ALL_ROUNDER", "T2",
        t20_sr=145, batting_adj=6, batting_sr_trigger=140, batting_cut_no_sr=158, over_trigger=12,
        bowling_adj=-6, absence_batting_adj=-5, absence_bowling_adj=5, absence_prob_adj=-0.03,
        teams=["MI", "South Africa"], flags=["DUAL_THREAT"],
        notes="MI SA pace all-rounder. IPL 2026: SR 145 bat, economy 8.8 bowling, 10 wickets in 8 matches. Death specialist.",
    ),
    "raj_bawa": Player(
        "raj_bawa", "Raj Bawa", "India", "ALL_ROUNDER", "T2",
        t20_sr=130, batting_adj=4, batting_sr_trigger=125, batting_cut_no_sr=145, over_trigger=15,
        bowling_adj=-3, absence_batting_adj=-3, absence_bowling_adj=3, absence_prob_adj=-0.02,
        teams=["MI"], flags=[],
        notes="MI pace all-rounder. 2022 U19 WC hero (162* and 5/31 in final). Limited IPL games (7 matches). High ceiling.",
    ),

    # ── RAJASTHAN ROYALS ──────────────────────────────────────────────────────
    "shubham_dubey": Player(
        "shubham_dubey", "Shubham Dubey", "India", "FINISHER", "T2",
        t20_sr=160, batting_adj=8, batting_sr_trigger=155, batting_cut_no_sr=170, over_trigger=12,
        bowling_adj=-3, absence_batting_adj=-6, absence_bowling_adj=2, absence_prob_adj=-0.04,
        teams=["RR"], flags=[],
        notes="RR all-rounder. IPL SR ~160 career. SMAT 2024/25 SR 181. Clean slog-over hitter + part-time off-spin.",
    ),
    "lhuan_dre_pretorius": Player(
        "lhuan_dre_pretorius", "Lhuan-dre Pretorius", "South Africa", "TOP_ORDER", "T2",
        t20_sr=167, batting_adj=10, batting_sr_trigger=155, batting_cut_no_sr=172, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["RR", "South Africa"], flags=[],
        notes="RR young SA top-order. SA20 2025: 397 runs at SR 166.80, tournament leading scorer. Youngest SA Test centurion 2025.",
    ),
    "dhruv_jurel": Player(
        "dhruv_jurel", "Dhruv Jurel", "India", "WK_BATTER", "T2",
        t20_sr=150, batting_adj=2, batting_sr_trigger=172, batting_cut_no_sr=162, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["RR"], flags=[],
        notes="RR WK-batter. IPL career SR ~150 (55 matches, 1100 runs). IPL 2025: 333 runs at SR 156. Reliable middle-order anchor.",
    ),
    "riyan_parag": Player(
        "riyan_parag", "Riyan Parag", "India", "MIDDLE_ORDER", "T2",
        t20_sr=141, batting_adj=8, batting_sr_trigger=138, batting_cut_no_sr=152, over_trigger=8,
        bowling_adj=-2, absence_batting_adj=-8, absence_bowling_adj=2, absence_prob_adj=-0.06,
        teams=["RR"], flags=[],
        notes="RR captain 2026. Career IPL SR 140.98 (90 matches, 1627 runs). Struggling in 2026 (SR 122). Off-spin part-time.",
    ),
    "yudhvir_singh_charak": Player(
        "yudhvir_singh_charak", "Yudhvir Singh Charak", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["RR"], flags=[],
        notes="RR express pace bowler. IPL economy 10.84 but consistent wicket-taker. 21 wickets in 7 Ranji games 2025/26.",
    ),
    "tushar_deshpande": Player(
        "tushar_deshpande", "Tushar Deshpande", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=5, absence_prob_adj=0.04,
        teams=["RR", "Maratha Royals"], flags=[],
        notes="RR death-bowling specialist. IPL career 54 wickets in 49 matches, economy 9.96. Yorker focus. Icon: MSC Maratha Royals (T20 Mumbai 2026).",
    ),
    "sandeep_sharma": Player(
        "sandeep_sharma", "Sandeep Sharma", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-7, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.05,
        teams=["RR"], flags=["POWERPLAY_SPECIALIST"],
        notes="RR PP specialist. IPL career 139 wickets in 130 matches at economy 7.94. 2nd most PP wickets in IPL history.",
    ),

    # ── KOLKATA KNIGHT RIDERS ─────────────────────────────────────────────────
    "ajinkya_rahane": Player(
        "ajinkya_rahane", "Ajinkya Rahane", "India", "OPENER", "T2",
        t20_sr=155, batting_adj=8, batting_sr_trigger=136, batting_cut_no_sr=165, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["KKR", "NM Panthers"], flags=[],
        notes="KKR captain. IPL 2023 CSK: SR 199.05! SMAT 2024/25: 469 runs at SR 164. Reinvented T20 batter. Icon: North Mumbai Panthers (T20 Mumbai 2026).",
    ),
    "angkrish_raghuvanshi": Player(
        "angkrish_raghuvanshi", "Angkrish Raghuvanshi", "India", "TOP_ORDER", "T2",
        t20_sr=147, batting_adj=9, batting_sr_trigger=164, batting_cut_no_sr=155, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["KKR", "SoBo Falcons"], flags=["CONFIRM_BEFORE_MATCH"],
        notes="KKR SoBo Falcons. IPL 2026: 422 runs in 13 matches, avg 42.20, SR 146.52, 5 fifties HS 82*. IPL 2025: 300 runs SR 139. CONFIRM_BEFORE_MATCH — concussion + finger injury late IPL 2026, potentially 3 months out. Verify fitness before each SoBo Falcons match.",
    ),
    "manish_pandey": Player(
        "manish_pandey", "Manish Pandey", "India", "MIDDLE_ORDER", "T2",
        t20_sr=121, batting_adj=5, batting_sr_trigger=136, batting_cut_no_sr=135, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["KKR"], flags=[],
        notes="KKR veteran anchor. Career 174 IPL matches, 3942 runs at SR 121.52. Impact player / middle-order stabiliser.",
    ),
    "anukul_roy": Player(
        "anukul_roy", "Anukul Roy", "India", "ALL_ROUNDER", "T2",
        t20_sr=160, batting_adj=5, batting_sr_trigger=155, batting_cut_no_sr=170, over_trigger=12,
        bowling_adj=-5, absence_batting_adj=-3, absence_bowling_adj=5, absence_prob_adj=-0.03,
        teams=["KKR"], flags=["DUAL_THREAT"],
        notes="KKR left-arm spin all-rounder. IPL 2026: 8 wickets, economy 8.87. SMAT 2025/26: 303 runs + 18 wickets, player of tournament.",
    ),
    "ramandeep_singh": Player(
        "ramandeep_singh", "Ramandeep Singh", "India", "FINISHER", "T2",
        t20_sr=158, batting_adj=10, batting_sr_trigger=136, batting_cut_no_sr=168, over_trigger=13,
        bowling_adj=-2, absence_batting_adj=-8, absence_bowling_adj=2, absence_prob_adj=-0.05,
        teams=["KKR"], flags=[],
        notes="KKR finisher. IPL career SR 158.39. KKR 2024 title season SR 201.61. Part-time medium pace (economy 10.07).",
    ),
    "vaibhav_arora": Player(
        "vaibhav_arora", "Vaibhav Arora", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=5, absence_prob_adj=0.04,
        teams=["KKR"], flags=["SWING_BOWLER"],
        notes="KKR swing bowler. IPL career 42 wickets at economy 9.87. IPL 2024 title: 11 wickets, 2025: 17 wickets.",
    ),
    "navdeep_saini": Player(
        "navdeep_saini", "Navdeep Saini", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=5, absence_prob_adj=0.04,
        teams=["KKR"], flags=[],
        notes="KKR express pace (145+ km/h). IPL career economy 8.88, 23 wickets. 2026: KKR injury replacement for Harshit Rana.",
    ),

    # ── DELHI CAPITALS ────────────────────────────────────────────────────────
    "karun_nair": Player(
        "karun_nair", "Karun Nair", "India", "TOP_ORDER", "T2",
        t20_sr=155, batting_adj=8, batting_sr_trigger=148, batting_cut_no_sr=165, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-7, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["DC"], flags=[],
        notes="DC top-order. IPL 2025: 89 off 40 balls (SR 222). Recent domestic revival (Ranji 2025/26 standout). SR 155+ modern form.",
    ),
    "abishek_porel": Player(
        "abishek_porel", "Abishek Porel", "India", "OPENER", "T2",
        t20_sr=152, batting_adj=10, batting_sr_trigger=135, batting_cut_no_sr=162, over_trigger=4,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["DC"], flags=[],
        notes="DC left-hand WK-opener. IPL 2024: 327 runs at SR 159.51. IPL 2025: 301 runs. DC cornerstone top-order.",
    ),
    "sameer_rizvi": Player(
        "sameer_rizvi", "Sameer Rizvi", "India", "FINISHER", "T2",
        t20_sr=147, batting_adj=21, batting_sr_trigger=159, batting_cut_no_sr=158, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-7, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["DC"], flags=[],
        notes="DC finisher. IPL 2026: 252 runs at SR 147.37. IPL 2025: 58 off 25 balls maiden fifty. Clean hitter.",
    ),
    "ashutosh_sharma": Player(
        "ashutosh_sharma", "Ashutosh Sharma", "India", "FINISHER", "T2",
        t20_sr=172, batting_adj=14, batting_sr_trigger=188, batting_cut_no_sr=180, over_trigger=13,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.07,
        teams=["DC"], flags=[],
        notes="DC elite finisher. T20 career SR 184.6. IPL 2025: SR 160.63. IPL 2024: SR 167.25. Death-over destruction specialist.",
    ),
    "vipraj_nigam": Player(
        "vipraj_nigam", "Vipraj Nigam", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["DC"], flags=[],
        notes="DC young leg-spinner. SMAT economy 7.12 in 7 games. IPL debut: 39 off 15 + 1 wicket. Promising variation bowler.",
    ),
    "ajay_mandal": Player(
        "ajay_mandal", "Ajay Mandal", "India", "ALL_ROUNDER", "T2",
        t20_sr=125, batting_adj=3, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=15,
        bowling_adj=-3, absence_batting_adj=-2, absence_bowling_adj=3, absence_prob_adj=-0.02,
        teams=["DC"], flags=[],
        notes="DC all-rounder. Domestic T20 player. Part-time spin + lower-order bat. Fringe XI member.",
    ),
    "tripurana_vijay": Player(
        "tripurana_vijay", "Tripurana Vijay", "India", "MIDDLE_ORDER", "T2",
        t20_sr=125, batting_adj=4, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["DC"], flags=[],
        notes="DC domestic batter from Telangana. Limited IPL appearances. Solid but moderate T20 profile.",
    ),
    "madhav_tiwari": Player(
        "madhav_tiwari", "Madhav Tiwari", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["DC"], flags=[],
        notes="DC young pace bowler from MP. IPL 2026: 4-0-40-2 vs PBKS. Swings both ways. Raw pace with good yorker.",
    ),

    # ── KEY OVERSEAS / IMPACT PLAYERS IN DC XI (lower in squad order) ─────────
    "mitchell_starc": Player(
        "mitchell_starc", "Mitchell Starc", "Australia", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-12, absence_batting_adj=0, absence_bowling_adj=12, absence_prob_adj=0.09,
        teams=["DC", "Australia"], flags=["SWING_BOWLER", "POWERPLAY_SPECIALIST"],
        notes="DC elite left-arm swing. IPL career economy 8.65, 68 wickets. IPL 2025: 14 wickets in 11 matches + maiden 5-fer. World-class.",
    ),
    "david_miller": Player(
        "david_miller", "David Miller", "South Africa", "FINISHER", "T1_POWER",
        t20_sr=150, batting_adj=14, batting_sr_trigger=145, batting_cut_no_sr=160, over_trigger=13,
        bowling_adj=0, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.09,
        teams=["GT", "South Africa"], flags=[],
        notes="GT T1 finisher IPL 2026. 12,000+ T20 runs. Career franchise SR ~150. Elite death-over executioner. (Superseded by IPL_2026_PLAYERS entry)",
    ),
    "mukesh_kumar": Player(
        "mukesh_kumar", "Mukesh Kumar", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-6, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.04,
        teams=["DC"], flags=[],
        notes="DC seam bowler. IPL career economy 10.59, 42 wickets. IPL 2024: 17 wickets in 10 matches. IPL 2026: 6 wickets.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# T20 BLAST / COUNTY PLAYERS  (comprehensive audit vs t20_blast_2026_squads.json)
# Covers all 18 squads: overseas stars + key England internationals.
# Last updated: May 2026 — full squad reconciliation.
# ─────────────────────────────────────────────────────────────────────────────
T20_BLAST_PLAYERS = {

    # ══════════════════════════════════════════════════════════════════════════
    # SURREY  (overseas: Adam Zampa, Rahul Chahar, Mitch Santner)
    # ══════════════════════════════════════════════════════════════════════════
    "jason_roy": Player(
        "jason_roy", "Jason Roy", "England", "OPENER", "T1_EXPLOSIVE",
        t20_sr=158, batting_adj=18, batting_sr_trigger=148, batting_cut_no_sr=158, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-18, absence_bowling_adj=0, absence_prob_adj=-0.14,
        teams=["Surrey", "England"], flags=["POWERPLAY_SPECIALIST", "BLAST_SPECIALIST"],
        notes="Surrey #1 opener. England franchise superstar. SR 158+, 40-ball 70s a specialty.",
    ),
    "sam_curran": Player(
        "sam_curran", "Sam Curran", "England", "ALL_ROUNDER", "T1_POWER",
        t20_sr=140, batting_adj=10, batting_sr_trigger=138, batting_cut_no_sr=152, over_trigger=14,
        bowling_adj=-10, absence_batting_adj=-10, absence_bowling_adj=8, absence_prob_adj=-0.08,
        teams=["Surrey", "England"], flags=["DUAL_THREAT", "SWING_BOWLER"],
        notes="Surrey IPL megastar pace all-rounder. Left-arm swing + explosive lower-order bat. SR 140.",
    ),
    "mitch_santner": Player(
        "mitch_santner", "Mitch Santner", "New Zealand", "ALL_ROUNDER", "T2",
        t20_sr=125, batting_adj=5, batting_sr_trigger=128, batting_cut_no_sr=142, over_trigger=15,
        bowling_adj=-10, absence_batting_adj=-5, absence_bowling_adj=8, absence_prob_adj=0.06,
        teams=["Surrey", "New Zealand"], flags=["DUAL_THREAT"],
        notes="Surrey NZ overseas. Left-arm spin all-rounder. Economy ~7.5, key powerplay/death option.",
    ),
    "adam_zampa": Player(
        "adam_zampa", "Adam Zampa", "Australia", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-12, absence_batting_adj=0, absence_bowling_adj=10, absence_prob_adj=0.08,
        teams=["Surrey", "Australia"], flags=["WORN_PITCH_DEVASTATOR"],
        notes="Surrey overseas legspinner. Economy ~7. Key wicket-taker on county pitches. -12 runs.",
    ),
    "rahul_chahar": Player(
        "rahul_chahar", "Rahul Chahar", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-9, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.06,
        teams=["Surrey", "CSK", "India"], flags=["MYSTERY_SPIN"],
        notes="Surrey India overseas legspinner. CSK IPL 2026 (moved from MI). Mystery action, googly threat. County debut 2026.",
    ),
    "ben_foakes": Player(
        "ben_foakes", "Ben Foakes", "England", "WK_BATTER", "KEEPER",
        t20_sr=122, batting_adj=3, batting_sr_trigger=128, batting_cut_no_sr=145, over_trigger=13,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Surrey", "England"], flags=[],
        notes="Surrey England WK. World's best test keeper. T20 anchor #5-6, useful accumulator.",
    ),
    "gus_atkinson": Player(
        "gus_atkinson", "Gus Atkinson", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-9, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.06,
        teams=["Surrey", "England"], flags=["SWING_BOWLER"],
        notes="Surrey England pace. Rapid swing + seam at 88+mph. Strong powerplay/death option.",
    ),
    "kemar_roach": Player(
        "kemar_roach", "Kemar Roach", "West Indies", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-7, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.04,
        teams=["Surrey", "West Indies"], flags=[],
        notes="Surrey WI pace veteran. Experienced county operator. Economy ~8.5.",
    ),
    "chris_jordan": Player(
        "chris_jordan", "Chris Jordan", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.05,
        teams=["Surrey", "England"], flags=["DEATH_SPECIALIST"],
        notes="Surrey franchise death specialist. Yorker expert. Economy ~9 but wickets at death.",
    ),
    "daniel_worrall": Player(
        "daniel_worrall", "Daniel Worrall", "Australia", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.05,
        teams=["Surrey", "South Australia", "Australia"], flags=[],
        notes="Surrey overseas seamer. Economy ~7.5 county T20. Quality powerplay option.",
    ),
    "reece_topley": Player(
        "reece_topley", "Reece Topley", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.05,
        teams=["Surrey", "England"], flags=["SWING_BOWLER"],
        notes="Left-arm swing. England international. Powerplay specialist for Surrey.",
    ),
    "will_jacks": Player(
        "will_jacks", "Will Jacks", "England", "TOP_ORDER", "T2",
        t20_sr=152, batting_adj=10, batting_sr_trigger=148, batting_cut_no_sr=158, over_trigger=8,
        bowling_adj=-5, absence_batting_adj=-8, absence_bowling_adj=4, absence_prob_adj=-0.06,
        teams=["Surrey", "England", "MI"], flags=["BLAST_SPECIALIST"],
        notes="Surrey #3. MI IPL 2026. Off-spin part-timer + explosive middle-order bat. T20 Blast regular.",
    ),
    "ollie_pope": Player(
        "ollie_pope", "Ollie Pope", "England", "TOP_ORDER", "T2",
        t20_sr=145, batting_adj=8, batting_sr_trigger=142, batting_cut_no_sr=155, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["Surrey", "England"], flags=[],
        notes="Surrey #3-4. England test star. When available in Blast = quality middle order.",
    ),
    "dan_lawrence": Player(
        "dan_lawrence", "Dan Lawrence", "England", "TOP_ORDER", "T2",
        t20_sr=142, batting_adj=8, batting_sr_trigger=140, batting_cut_no_sr=152, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-6, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["Surrey", "England"], flags=[],
        notes="Surrey batter. England international. Consistent 30-50 scorer in county T20.",
    ),
    "rory_burns": Player(
        "rory_burns", "Rory Burns", "England", "OPENER", "T2",
        t20_sr=130, batting_adj=5, batting_sr_trigger=135, batting_cut_no_sr=148, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Surrey"], flags=[],
        notes="Surrey county opener. Left-hand. Steadier than explosive — anchor role.",
    ),
    "tom_curran": Player(
        "tom_curran", "Tom Curran", "England", "ALL_ROUNDER", "T2",
        t20_sr=135, batting_adj=12, batting_sr_trigger=138, batting_cut_no_sr=152, over_trigger=16,
        bowling_adj=-6, absence_batting_adj=-3, absence_bowling_adj=5, absence_prob_adj=-0.03,
        teams=["Surrey", "England"], flags=["DEATH_SPECIALIST"],
        notes="Surrey pace all-rounder. 49(20) SR 245 vs Lancs May 22. Death hitting + bowling. Economy ~8.5.",
    ),
    "jordan_clark": Player(
        "jordan_clark", "Jordan Clark", "England", "ALL_ROUNDER", "T2",
        t20_sr=140, batting_adj=6, batting_sr_trigger=140, batting_cut_no_sr=155, over_trigger=14,
        bowling_adj=-5, absence_batting_adj=-4, absence_bowling_adj=4, absence_prob_adj=-0.03,
        teams=["Surrey"], flags=[],
        notes="Surrey seam all-rounder. Death bowling + lower-order hitting. Economy ~9.",
    ),
    "laurie_evans": Player(
        "laurie_evans", "Laurie Evans", "England", "MIDDLE_ORDER", "T2",
        t20_sr=140, batting_adj=6, batting_sr_trigger=140, batting_cut_no_sr=155, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Surrey"], flags=[],
        notes="Surrey middle order. County T20 specialist. Reliable 25-45 scorer.",
    ),
    "jamie_smith": Player(
        "jamie_smith", "Jamie Smith", "England", "WK_BATTER", "KEEPER",
        t20_sr=135, batting_adj=5, batting_sr_trigger=135, batting_cut_no_sr=150, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Surrey", "England"], flags=[],
        notes="Surrey WK opener. Young England star. Emerging franchise talent.",
    ),
    "sean_abbott": Player(
        "sean_abbott", "Sean Abbott", "Australia", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.05,
        teams=["Surrey", "Australia"], flags=["SWING_BOWLER"],
        notes="Surrey Australia pace. BBL franchise seamer. Economy ~8.5, swing + seam. Powerplay option.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # LANCASHIRE  (overseas: Jos Buttler, Liam Livingstone, Ashton Turner)
    # ══════════════════════════════════════════════════════════════════════════
    "jos_buttler": Player(
        "jos_buttler", "Jos Buttler", "England", "OPENER", "T1_EXPLOSIVE",
        t20_sr=150, batting_adj=20, batting_sr_trigger=175, batting_cut_no_sr=158, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-20, absence_bowling_adj=0, absence_prob_adj=-0.16,
        teams=["Lancashire", "England", "GT"], flags=["POWERPLAY_SPECIALIST", "BLAST_SPECIALIST", "CONFIRM_BEFORE_MATCH"],
        notes="Lancashire #1 WK. Absent match 1. World's best T20 batter. Any big total starts with Buttler.",
    ),
    "liam_livingstone": Player(
        "liam_livingstone", "Liam Livingstone", "England", "MIDDLE_ORDER", "T1_POWER",
        t20_sr=162, batting_adj=18, batting_sr_trigger=152, batting_cut_no_sr=165, over_trigger=10,
        bowling_adj=-8, absence_batting_adj=-15, absence_bowling_adj=6, absence_prob_adj=-0.12,
        teams=["Lancashire", "England", "SRH"], flags=["DUAL_THREAT", "BLAST_SPECIALIST", "CONFIRM_BEFORE_MATCH"],
        notes="Lancashire #3-4. Absent match 1. Elite T20 power hitter + legspin/off-spin. SR 162+.",
    ),
    "phil_salt": Player(
        "phil_salt", "Phil Salt", "England", "OPENER", "T1_EXPLOSIVE",
        t20_sr=155, batting_adj=16, batting_sr_trigger=148, batting_cut_no_sr=158, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-14, absence_bowling_adj=0, absence_prob_adj=-0.11,
        teams=["Lancashire", "England", "RCB"], flags=["POWERPLAY_SPECIALIST", "CONFIRM_BEFORE_MATCH"],
        notes="Lancashire WK opener. Absent match 1. England T20I regular. Franchise powerplay destroyer. SR 155+.",
    ),
    "ashton_turner": Player(
        "ashton_turner", "Ashton Turner", "Australia", "MIDDLE_ORDER", "T2",
        t20_sr=142, batting_adj=10, batting_sr_trigger=140, batting_cut_no_sr=155, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["Lancashire", "Australia"], flags=["BLAST_SPECIALIST"],
        notes="Lancashire Lightning Australia overseas finisher. T20 specialist batter. Death overs expert. T20 Blast 2026: Lancashire (was Leicestershire in 2025 — corrected Jun 2026).",
    ),
    "saqib_mahmood": Player(
        "saqib_mahmood", "Saqib Mahmood", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-12, absence_batting_adj=0, absence_bowling_adj=10, absence_prob_adj=0.08,
        teams=["Lancashire", "England"], flags=["SWING_BOWLER", "POWERPLAY_SPECIALIST"],
        notes="Lancashire #1 pace. England international. Key powerplay wicket threat. -12 runs.",
    ),
    "joseph_moores": Player(
        "joseph_moores", "Joe Moores", "England", "WK_BATTER", "KEEPER",
        t20_sr=130, batting_adj=3, batting_sr_trigger=135, batting_cut_no_sr=148, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Lancashire"], flags=[],
        notes="Lancashire reserve WK-batter. Steady lower-middle order contribution.",
    ),
    "matthew_hurst": Player(
        "matthew_hurst", "Matty Hurst", "England", "WK_BATTER", "T2",
        t20_sr=135, batting_adj=8, batting_sr_trigger=132, batting_cut_no_sr=148, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-7, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["Lancashire"], flags=["BLAST_SPECIALIST"],
        notes="Lancashire WK-batter. Upgraded May 26 2026 after 57 vs Notts (Lancs 208/4). "
              "Promoted up order — not just tail filler. SR 135+, consistent 40-60 potential.",
    ),
    "anderson_phillip": Player(
        "anderson_phillip", "Anderson Phillip", "West Indies", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-7, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.04,
        teams=["Lancashire", "West Indies"], flags=[],
        notes="Lancashire WI pace. Right-arm express. County T20 economy ~8.5.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # YORKSHIRE  (overseas: Ruturaj Gaikwad, Mayank Agarwal, Imam-ul-Haq)
    # ══════════════════════════════════════════════════════════════════════════
    "harry_brook": Player(
        "harry_brook", "Harry Brook", "England", "TOP_ORDER", "T1_POWER",
        t20_sr=155, batting_adj=16, batting_sr_trigger=148, batting_cut_no_sr=160, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-14, absence_bowling_adj=0, absence_prob_adj=-0.11,
        teams=["Yorkshire", "England"], flags=["BLAST_SPECIALIST"],
        notes="Yorkshire England #3. Elite power batter. SR 155+, big match temperament.",
    ),
    "adil_rashid": Player(
        "adil_rashid", "Adil Rashid", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-12, absence_batting_adj=0, absence_bowling_adj=10, absence_prob_adj=0.08,
        teams=["Yorkshire", "England"], flags=["WORN_PITCH_DEVASTATOR"],
        notes="Yorkshire England legspin. Elite county T20 wicket-taker. Economy ~7.5. -12 runs.",
    ),
    "ruturaj_gaikwad": Player(
        "ruturaj_gaikwad", "Ruturaj Gaikwad", "India", "OPENER", "T2",
        t20_sr=138, batting_adj=10, batting_sr_trigger=135, batting_cut_no_sr=148, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["Yorkshire", "India", "CSK"], flags=["BLAST_SPECIALIST"],
        notes="Yorkshire India overseas opener. IPL 2021 Orange Cap. Elegant stroke-maker SR 138.",
    ),
    "mayank_agarwal": Player(
        "mayank_agarwal", "Mayank Agarwal", "India", "OPENER", "T2",
        t20_sr=145, batting_adj=10, batting_sr_trigger=140, batting_cut_no_sr=152, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["Yorkshire", "India"], flags=[],
        notes="Yorkshire India overseas opener. Power hitter, SR 145. IPL franchise regular.",
    ),
    "imam_ul_haq": Player(
        "imam_ul_haq", "Imam-ul-Haq", "Pakistan", "OPENER", "T2",
        t20_sr=128, batting_adj=6, batting_sr_trigger=130, batting_cut_no_sr=145, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Yorkshire", "Pakistan"], flags=[],
        notes="Yorkshire Pakistan overseas opener. Left-hand anchor. SR 128, steady accumulator.",
    ),
    "joe_root": Player(
        "joe_root", "Joe Root", "England", "TOP_ORDER", "T2",
        t20_sr=128, batting_adj=6, batting_sr_trigger=130, batting_cut_no_sr=145, over_trigger=9,
        bowling_adj=-4, absence_batting_adj=-6, absence_bowling_adj=3, absence_prob_adj=-0.04,
        teams=["Yorkshire", "England"], flags=[],
        notes="Yorkshire England #3. World's best batter. T20 not his format — anchor not destroyer.",
    ),
    "jonny_bairstow": Player(
        "jonny_bairstow", "Jonny Bairstow", "England", "OPENER", "T1_EXPLOSIVE",
        t20_sr=162, batting_adj=18, batting_sr_trigger=152, batting_cut_no_sr=162, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-16, absence_bowling_adj=0, absence_prob_adj=-0.13,
        teams=["Yorkshire", "England"], flags=["POWERPLAY_SPECIALIST", "BLAST_SPECIALIST"],
        notes="Yorkshire WK opener. SRH IPL legend — scored 83(47) SR 176 vs Notts May 22. "
              "Elite T20 powerplay destroyer. SR 162+, one of county Blast's most dangerous openers.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # DURHAM  (overseas: Bas de Leede, Jimmy Neesham)
    # ══════════════════════════════════════════════════════════════════════════
    "ben_stokes": Player(
        "ben_stokes", "Ben Stokes", "England", "ALL_ROUNDER", "T1_POWER",
        t20_sr=145, batting_adj=12, batting_sr_trigger=142, batting_cut_no_sr=158, over_trigger=12,
        bowling_adj=-8, absence_batting_adj=-10, absence_bowling_adj=6, absence_prob_adj=-0.08,
        teams=["Durham", "England"], flags=["DUAL_THREAT"],
        notes="Durham England captain. Aggressive finisher + seam bowling. Test-focused so availability varies.",
    ),
    "mark_wood": Player(
        "mark_wood", "Mark Wood", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-14, absence_batting_adj=0, absence_bowling_adj=12, absence_prob_adj=0.10,
        teams=["Durham", "England"], flags=["POWERPLAY_SPECIALIST"],
        notes="Durham England express pace. 95mph+ thunderbolts. Elite powerplay weapon. -14 runs.",
    ),
    "brydon_carse": Player(
        "brydon_carse", "Brydon Carse", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.05,
        teams=["Durham", "England"], flags=["SWING_BOWLER"],
        notes="Durham England pace. Right-arm seam, good economy. Rising county star.",
    ),
    "jimmy_neesham": Player(
        "jimmy_neesham", "Jimmy Neesham", "New Zealand", "ALL_ROUNDER", "T2",
        t20_sr=148, batting_adj=10, batting_sr_trigger=142, batting_cut_no_sr=158, over_trigger=13,
        bowling_adj=-7, absence_batting_adj=-8, absence_bowling_adj=5, absence_prob_adj=-0.06,
        teams=["Durham", "New Zealand"], flags=["DUAL_THREAT"],
        notes="Durham NZ overseas all-rounder. Big-hitting finisher SR 148 + medium-pace. Power hitter.",
    ),
    "bas_de_leede": Player(
        "bas_de_leede", "Bas de Leede", "Netherlands", "ALL_ROUNDER", "T2",
        t20_sr=130, batting_adj=6, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=14,
        bowling_adj=-7, absence_batting_adj=-5, absence_bowling_adj=5, absence_prob_adj=-0.04,
        teams=["Durham", "Netherlands"], flags=["DUAL_THREAT"],
        notes="Durham Netherlands overseas. Right-arm pace all-rounder. Economy ~8, aggressive bat.",
    ),
    "paul_coughlin": Player(
        "paul_coughlin", "Paul Coughlin", "England", "ALL_ROUNDER", "T2",
        t20_sr=138, batting_adj=5, batting_sr_trigger=138, batting_cut_no_sr=152, over_trigger=14,
        bowling_adj=-5, absence_batting_adj=-3, absence_bowling_adj=4, absence_prob_adj=-0.03,
        teams=["Lancashire"], flags=[],
        notes="Lancashire seam all-rounder. Death bowling + useful lower-order bat.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # NOTTS OUTLAWS  (overseas: Ishan Kishan, Moises Henriques, Ben Duckett)
    # ══════════════════════════════════════════════════════════════════════════
    "ishan_kishan": Player(
        "ishan_kishan", "Ishan Kishan", "India", "OPENER", "T1_EXPLOSIVE",
        t20_sr=162, batting_adj=18, batting_sr_trigger=172, batting_cut_no_sr=165, over_trigger=4,
        bowling_adj=0, absence_batting_adj=-16, absence_bowling_adj=0, absence_prob_adj=-0.13,
        teams=["Notts", "India", "SRH"], flags=["POWERPLAY_SPECIALIST", "CONFIRM_BEFORE_MATCH"],
        notes="Notts India WK opener. DEFAULT ABSENT for matches 1-3 (post-IPL travel), expect ~June 1. "
              "317 runs SR 193 T20 WC Feb-Mar 2026. Captained SRH first 7 IPL matches. "
              "Upgraded T1_POWER→T1_EXPLOSIVE, sr 148→162, adj 16→18 on WC form.",
    ),
    "ben_duckett": Player(
        "ben_duckett", "Ben Duckett", "England", "OPENER", "T1_POWER",
        t20_sr=152, batting_adj=16, batting_sr_trigger=148, batting_cut_no_sr=158, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-14, absence_bowling_adj=0, absence_prob_adj=-0.11,
        teams=["Notts", "England"], flags=["POWERPLAY_SPECIALIST", "BLAST_SPECIALIST"],
        notes="Notts England opener. Left-hand aggressive batter. SR 152, England T20I opener.",
    ),
    "moises_henriques": Player(
        "moises_henriques", "Moises Henriques", "Australia", "ALL_ROUNDER", "T2",
        t20_sr=135, batting_adj=8, batting_sr_trigger=135, batting_cut_no_sr=150, over_trigger=13,
        bowling_adj=-6, absence_batting_adj=-6, absence_bowling_adj=5, absence_prob_adj=-0.04,
        teams=["Notts", "Australia"], flags=["DUAL_THREAT"],
        notes="Notts Australia overseas all-rounder. Death bat + medium-pace. BBL veteran.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # WARWICKSHIRE BEARS  (overseas: Jacob Bethell)
    # ══════════════════════════════════════════════════════════════════════════
    "moeen_ali": Player(
        "moeen_ali", "Moeen Ali", "England", "ALL_ROUNDER", "T1_POWER",
        t20_sr=148, batting_adj=14, batting_sr_trigger=145, batting_cut_no_sr=158, over_trigger=10,
        bowling_adj=-10, absence_batting_adj=-12, absence_bowling_adj=8, absence_prob_adj=-0.09,
        teams=["Warwickshire", "Yorkshire", "KK_PSL", "England"], flags=["DUAL_THREAT", "SPIN_BOTH_ENDS"],
        notes="Warwickshire T20 Blast 2026 (BUG-FIX: was missing Warwickshire from teams list — "
              "absence flags now fire correctly for Warwickshire matches). "
              "Yorkshire England star (reversed retirement 2026). Off-spin + explosive bat. SR 148, franchise legend. "
              "KK PSL: spin both ends signal when Moeen + Abrar together.",
    ),
    "jacob_bethell": Player(
        "jacob_bethell", "Jacob Bethell", "England", "ALL_ROUNDER", "T1_POWER",
        t20_sr=155, batting_adj=15, batting_sr_trigger=148, batting_cut_no_sr=160, over_trigger=9,
        bowling_adj=-7, absence_batting_adj=-12, absence_bowling_adj=5, absence_prob_adj=-0.09,
        teams=["Warwickshire", "England", "RCB"], flags=["DUAL_THREAT", "BLAST_SPECIALIST"],
        notes="Warwickshire RCB star. Young England phenom. SR 155+, left-arm spin. Massive 2026 hype.",
    ),
    "chris_woakes": Player(
        "chris_woakes", "Chris Woakes", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-9, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.06,
        teams=["Warwickshire", "England"], flags=["SWING_BOWLER"],
        notes="Warwickshire England pace. Swing both ways, economy ~8. Powerplay/death option.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # HAMPSHIRE HAWKS  (overseas: Tilak Varma, Dewald Brevis, Washington Sundar)
    # ══════════════════════════════════════════════════════════════════════════
    "tilak_varma": Player(
        "tilak_varma", "Tilak Varma", "India", "MIDDLE_ORDER", "T1_POWER",
        t20_sr=152, batting_adj=15, batting_sr_trigger=148, batting_cut_no_sr=158, over_trigger=9,
        bowling_adj=0, absence_batting_adj=-13, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["Hampshire", "India", "MI"], flags=["BLAST_SPECIALIST", "CONFIRM_BEFORE_MATCH"],
        notes="Hampshire India overseas #4. Absent May 22. MI and India T20I star. SR 152+, consistent big scorer.",
    ),
    "dewald_brevis": Player(
        "dewald_brevis", "Dewald Brevis", "South Africa", "TOP_ORDER", "T1_EXPLOSIVE",
        t20_sr=172, batting_adj=18, batting_sr_trigger=153, batting_cut_no_sr=172, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-16, absence_bowling_adj=0, absence_prob_adj=-0.13,
        teams=["Hampshire", "South Africa", "CSK"], flags=["POWERPLAY_SPECIALIST", "CONFIRM_BEFORE_MATCH"],
        notes="Hampshire SA overseas. CSK IPL 2026 (moved from MI). Absent May 22. Baby AB de Villiers. SR 172+. One of world's best T20 hitters.",
    ),
    "washington_sundar": Player(
        "washington_sundar", "Washington Sundar", "India", "ALL_ROUNDER", "T2",
        t20_sr=132, batting_adj=5, batting_sr_trigger=172, batting_cut_no_sr=148, over_trigger=14,
        bowling_adj=-9, absence_batting_adj=-6, absence_bowling_adj=7, absence_prob_adj=-0.05,
        teams=["Hampshire", "India", "GT"], flags=["DUAL_THREAT", "CONFIRM_BEFORE_MATCH"],
        notes="Hampshire India overseas off-spin all-rounder. GT IPL 2026 (moved from SRH). Absent May 22. Economy ~7, lower-order hitting SR 132.",
    ),
    "james_vince": Player(
        "james_vince", "James Vince", "England", "MIDDLE_ORDER", "T2",
        t20_sr=138, batting_adj=8, batting_sr_trigger=135, batting_cut_no_sr=150, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-7, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["Hampshire", "England"], flags=["BLAST_SPECIALIST"],
        notes="Hampshire captain. Bats #5 in 2026 (confirmed May 22, dismissed 12.6). SR 138, consistent 40-60.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # ESSEX  (overseas: Mohammad Amir, Shardul Thakur)
    # ══════════════════════════════════════════════════════════════════════════
    "mohammad_amir": Player(
        "mohammad_amir", "Mohammad Amir", "Pakistan", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-14, absence_batting_adj=0, absence_bowling_adj=11, absence_prob_adj=0.09,
        teams=["Essex", "Pakistan"], flags=["SWING_BOWLER", "POWERPLAY_SPECIALIST"],
        notes="Essex Pakistan overseas. Left-arm swing legend. PP destroyer, economy ~7. -14 runs.",
    ),
    "shardul_thakur": Player(
        "shardul_thakur", "Shardul Thakur", "India", "ALL_ROUNDER", "T2",
        t20_sr=130, batting_adj=6, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=15,
        bowling_adj=-8, absence_batting_adj=-5, absence_bowling_adj=6, absence_prob_adj=-0.05,
        teams=["Essex", "India", "MI", "Eagle Thane"], flags=["DUAL_THREAT"],
        notes="Essex India overseas. MI IPL 2026 (moved from DC). Lord Shardul — wickets anywhere in innings. Economy ~9. Icon: Eagle Thane Strikers (T20 Mumbai 2026).",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # GLOUCESTERSHIRE  (overseas: Cameron Green, Dawid Malan)
    # ══════════════════════════════════════════════════════════════════════════
    "cameron_green": Player(
        "cameron_green", "Cameron Green", "Australia", "ALL_ROUNDER", "T1_POWER",
        t20_sr=158, batting_adj=16, batting_sr_trigger=133, batting_cut_no_sr=162, over_trigger=10,
        bowling_adj=-8, absence_batting_adj=-14, absence_bowling_adj=6, absence_prob_adj=-0.11,
        teams=["Gloucestershire", "Australia", "MI"], flags=["DUAL_THREAT", "BLAST_SPECIALIST"],
        notes="Gloucestershire Australia overseas. MI IPL 2026. SR 158+ big hitter + seam. Major signal.",
    ),
    "dawid_malan": Player(
        "dawid_malan", "Dawid Malan", "England", "OPENER", "T2",
        t20_sr=132, batting_adj=7, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-6, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Gloucestershire", "England"], flags=[],
        notes="Gloucestershire England opener (born Roehampton). Former world #1 T20I batter. Signed 2026+2027 Blast. SR 132.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # GLAMORGAN  (overseas: Marnus Labuschagne, Imad Wasim)
    # ══════════════════════════════════════════════════════════════════════════
    "marnus_labuschagne": Player(
        "marnus_labuschagne", "Marnus Labuschagne", "Australia", "MIDDLE_ORDER", "T2",
        t20_sr=128, batting_adj=6, batting_sr_trigger=130, batting_cut_no_sr=145, over_trigger=13,
        bowling_adj=-4, absence_batting_adj=-6, absence_bowling_adj=3, absence_prob_adj=-0.04,
        teams=["Glamorgan", "Australia"], flags=[],
        notes="Glamorgan Australia overseas. Bats #4 (confirmed May 22). World #1 test batter. Steady T20.",
    ),
    "imad_wasim": Player(
        "imad_wasim", "Imad Wasim", "Pakistan", "ALL_ROUNDER", "T2",
        t20_sr=128, batting_adj=5, batting_sr_trigger=130, batting_cut_no_sr=145, over_trigger=14,
        bowling_adj=-7, absence_batting_adj=-3, absence_bowling_adj=6, absence_prob_adj=-0.04,
        teams=["Glamorgan", "Pakistan"], flags=["DUAL_THREAT"],
        notes="Glamorgan Pakistan overseas. Left-arm spin all-rounder. Economy ~7. Wicket-taker.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # NORTHAMPTONSHIRE STEELBACKS  (overseas: Yuzvendra Chahal)
    # ══════════════════════════════════════════════════════════════════════════
    "yuzvendra_chahal": Player(
        "yuzvendra_chahal", "Yuzvendra Chahal", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-14, absence_batting_adj=0, absence_bowling_adj=12, absence_prob_adj=0.10,
        teams=["Northamptonshire", "PBKS", "India"], flags=["WORN_PITCH_DEVASTATOR"],
        notes="Northants India overseas legspin. PBKS IPL 2026 (moved from RR). Elite on wearing English pitches. Economy sub-7.",
    ),
    "david_willey": Player(
        "david_willey", "David Willey", "England", "ALL_ROUNDER", "T2",
        t20_sr=135, batting_adj=7, batting_sr_trigger=135, batting_cut_no_sr=150, over_trigger=14,
        bowling_adj=-8, absence_batting_adj=-5, absence_bowling_adj=6, absence_prob_adj=-0.05,
        teams=["Northamptonshire", "England"], flags=["SWING_BOWLER", "DUAL_THREAT"],
        notes="Northants captain. Left-arm swing + lower-order slog. County T20 stalwart.",
    ),
    "ashton_agar": Player(
        "ashton_agar", "Ashton Agar", "Australia", "ALL_ROUNDER", "T2",
        t20_sr=130, batting_adj=5, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=14,
        bowling_adj=-8, absence_batting_adj=-4, absence_bowling_adj=6, absence_prob_adj=-0.04,
        teams=["Northamptonshire", "Australia"], flags=["DUAL_THREAT"],
        notes="Northants Australia overseas. Left-arm spin + useful bat. Economy ~7.5. Key county pick.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # MIDDLESEX  (overseas: Kane Williamson)
    # ══════════════════════════════════════════════════════════════════════════
    "kane_williamson": Player(
        "kane_williamson", "Kane Williamson", "New Zealand", "TOP_ORDER", "T2",
        t20_sr=128, batting_adj=8, batting_sr_trigger=128, batting_cut_no_sr=142, over_trigger=9,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["Middlesex", "New Zealand"], flags=[],
        notes="Middlesex NZ overseas. World-class #3-4. Technically superb, SR 128 but consistent. NOT in IPL 2026.",
    ),
    "josh_little": Player(
        "josh_little", "Josh Little", "Ireland", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.05,
        teams=["Middlesex", "Ireland"], flags=["SWING_BOWLER"],
        notes="Middlesex Ireland left-arm pace. Powerplay swing threat. IPL franchise regular.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # LEICESTERSHIRE FOXES  (overseas: Shan Masood, Peter Handscomb, Rehan Ahmed)
    # ══════════════════════════════════════════════════════════════════════════
    "shan_masood": Player(
        "shan_masood", "Shan Masood", "Pakistan", "OPENER", "T2",
        t20_sr=126, batting_adj=3, batting_sr_trigger=162, batting_cut_no_sr=142, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Leicestershire", "Pakistan"], flags=[],
        notes="Leicestershire Pakistan overseas. Pakistan T20I captain. Left-hand opener SR 126.",
    ),
    "peter_handscomb": Player(
        "peter_handscomb", "Peter Handscomb", "Australia", "WK_BATTER", "KEEPER",
        t20_sr=132, batting_adj=6, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=11,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Leicestershire", "Australia"], flags=[],
        notes="Leicestershire Australia WK overseas. Useful middle-order contribution. SR 132.",
    ),
    # rehan_ahmed — correct entry with DC + Leicestershire teams is in IPL_2026_PLAYERS below (bowling_adj=-10). Removed stale T20_BLAST duplicate here.

    # ══════════════════════════════════════════════════════════════════════════
    # SUSSEX SHARKS  (overseas: Jofra Archer)
    # ══════════════════════════════════════════════════════════════════════════
    "jofra_archer": Player(
        "jofra_archer", "Jofra Archer", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-18, absence_batting_adj=0, absence_bowling_adj=15, absence_prob_adj=0.12,
        teams=["Sussex", "RR", "England"], flags=["SWING_BOWLER", "POWERPLAY_SPECIALIST", "INJURY_RISK", "CONFIRM_BEFORE_MATCH"],
        notes="Sussex England #1 pace. DEFAULT ABSENT — confirm per match. Left side strain Dec 2025 (recovered). "
              "Played T20 WC Feb-Mar 2026 fit. No England fixtures May 22-Jul 13 so no intl block. "
              "When plays: -18 runs, full signal. Absent: +15 opp ceiling, +0.12 prob shift to batting team.",
    ),
    "tymal_mills": Player(
        "tymal_mills", "Tymal Mills", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-10, absence_batting_adj=0, absence_bowling_adj=8, absence_prob_adj=0.07,
        teams=["Sussex", "England"], flags=["DEATH_SPECIALIST"],
        notes="Sussex left-arm express pace. Death specialist, toe-crushers and wide yorkers.",
    ),
    "jaydev_unadkat": Player(
        "jaydev_unadkat", "Jaydev Unadkat", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.05,
        teams=["Sussex", "India"], flags=["SWING_BOWLER"],
        notes="Sussex India overseas. Left-arm swing, experienced IPL bowler. Economy ~8.5.",
    ),
    "john_simpson": Player(
        "john_simpson", "John Simpson", "England", "WK_BATTER", "T1_POWER",
        t20_sr=148, batting_adj=14, batting_sr_trigger=145, batting_cut_no_sr=160, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.09,
        teams=["Sussex", "England"], flags=["BLAST_SPECIALIST"],
        notes="Sussex WK match-winner. 63(23) SR 273 vs Essex May 22 — 8 sixes. Death-over destroyer. "
              "Career county T20 SR ~148, explosive in the 14-20 over window.",
    ),
    "james_coles": Player(
        "james_coles", "James Coles", "England", "ALL_ROUNDER", "T2",
        t20_sr=150, batting_adj=10, batting_sr_trigger=145, batting_cut_no_sr=162, over_trigger=10,
        bowling_adj=-7, absence_batting_adj=-8, absence_bowling_adj=5, absence_prob_adj=-0.06,
        teams=["Sussex", "England"], flags=["DUAL_THREAT", "BLAST_SPECIALIST"],
        notes="Sussex England pace all-rounder. 50(29) SR 172 vs Essex May 22. Anchors chases "
              "while rotating strike. Right-arm pace, economy ~8.5. Strong future England prospect.",
    ),
    "daniel_hughes": Player(
        "daniel_hughes", "Daniel Hughes", "Australia", "OPENER", "T2",
        t20_sr=148, batting_adj=10, batting_sr_trigger=142, batting_cut_no_sr=158, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["Sussex", "Australia"], flags=["POWERPLAY_SPECIALIST"],
        notes="Sussex Australia overseas opener. 44(25) SR 176 vs Essex May 22 — 10 fours. "
              "Left-hand aggressive starts. Sets the platform for the chase.",
    ),
    "tom_clark": Player(
        "tom_clark", "Tom Clark", "England", "TOP_ORDER", "T2",
        t20_sr=145, batting_adj=7, batting_sr_trigger=142, batting_cut_no_sr=158, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Sussex"], flags=[],
        notes="Sussex top-order batter. 12(5) SR 240 cameo vs Essex May 22. Explosive intent early.",
    ),
    "tom_alsop": Player(
        "tom_alsop", "Tom Alsop", "England", "WK_BATTER", "T2",
        t20_sr=132, batting_adj=5, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Sussex", "England"], flags=[],
        notes="Sussex WK batter. 15(12) finish vs Essex May 22. Reliable finisher, steady under pressure.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # HAMPSHIRE HAWKS — additional squad members
    # ══════════════════════════════════════════════════════════════════════════
    "kyle_abbott": Player(
        "kyle_abbott", "Kyle Abbott", "South Africa", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.05,
        teams=["Hampshire", "South Africa"], flags=["SWING_BOWLER"],
        notes="Hampshire SA pace. County veteran, swing + seam. Economy ~8 in T20. Reliable option.",
    ),
    "chris_lynn": Player(
        "chris_lynn", "Chris Lynn", "Australia", "OPENER", "T1_EXPLOSIVE",
        t20_sr=165, batting_adj=16, batting_sr_trigger=158, batting_cut_no_sr=168, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-14, absence_bowling_adj=0, absence_prob_adj=-0.11,
        teams=["Hampshire", "Australia"], flags=["POWERPLAY_SPECIALIST"],
        notes="Hampshire Australia opener. One of world's biggest T20 hitters. SR 165+, 6s every 3rd ball.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # WARWICKSHIRE BEARS — additional squad members
    # ══════════════════════════════════════════════════════════════════════════
    "beau_webster": Player(
        "beau_webster", "Beau Webster", "Australia", "ALL_ROUNDER", "T2",
        t20_sr=140, batting_adj=8, batting_sr_trigger=138, batting_cut_no_sr=152, over_trigger=13,
        bowling_adj=-6, absence_batting_adj=-6, absence_bowling_adj=5, absence_prob_adj=-0.04,
        teams=["Warwickshire", "Australia"], flags=["DUAL_THREAT"],
        notes="Warwickshire Australia all-rounder. Right-arm seam + aggressive bat. Franchise circuit regular.",
    ),
    "tom_latham": Player(
        "tom_latham", "Tom Latham", "New Zealand", "WK_BATTER", "KEEPER",
        t20_sr=128, batting_adj=5, batting_sr_trigger=130, batting_cut_no_sr=145, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Warwickshire", "New Zealand"], flags=[],
        notes="Warwickshire NZ WK captain. Technically excellent. T20 steady accumulator SR 128.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # GLOUCESTERSHIRE — additional squad members
    # ══════════════════════════════════════════════════════════════════════════
    "darcy_short": Player(
        "darcy_short", "D'Arcy Short", "Australia", "OPENER", "T1_EXPLOSIVE",
        t20_sr=158, batting_adj=15, batting_sr_trigger=150, batting_cut_no_sr=162, over_trigger=5,
        bowling_adj=-5, absence_batting_adj=-13, absence_bowling_adj=4, absence_prob_adj=-0.10,
        teams=["Gloucestershire", "Australia"], flags=["POWERPLAY_SPECIALIST", "DUAL_THREAT"],
        notes="Gloucestershire Australia opener. BBL superstar. Left-arm spin + explosive bat SR 158+.",
    ),
    "todd_murphy": Player(
        "todd_murphy", "Todd Murphy", "Australia", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-7, absence_batting_adj=0, absence_bowling_adj=5, absence_prob_adj=0.04,
        teams=["Gloucestershire", "Australia"], flags=[],
        notes="Gloucestershire Australia off-spinner. Test debutant 2023. Accurate economy ~7.5.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # GLAMORGAN — additional squad members
    # ══════════════════════════════════════════════════════════════════════════
    "colin_ingram": Player(
        "colin_ingram", "Colin Ingram", "South Africa", "MIDDLE_ORDER", "T1_POWER",
        t20_sr=148, batting_adj=12, batting_sr_trigger=145, batting_cut_no_sr=158, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["Glamorgan", "South Africa"], flags=["BLAST_SPECIALIST"],
        notes="Glamorgan SA power hitter. Blast legend, 1000s of county T20 runs. SR 148+.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # LANCASHIRE — additional squad members
    # ══════════════════════════════════════════════════════════════════════════
    "chris_green": Player(
        "chris_green", "Chris Green", "Australia", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-7, absence_batting_adj=0, absence_bowling_adj=5, absence_prob_adj=0.04,
        teams=["Lancashire", "Australia"], flags=[],
        notes="Lancashire Australia off-spinner. Economy ~7.5 in T20. Wicket-taker on helpful surfaces.",
    ),
    "ben_mcdermott": Player(
        "ben_mcdermott", "Ben McDermott", "Australia", "OPENER", "T1_POWER",
        t20_sr=150, batting_adj=13, batting_sr_trigger=145, batting_cut_no_sr=158, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-11, absence_bowling_adj=0, absence_prob_adj=-0.09,
        teams=["Lancashire", "Australia"], flags=["POWERPLAY_SPECIALIST"],
        notes="Lancashire Australia WK opener. BBL franchise batter, SR 150+. Reliable powerplay scorer.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # KENT SPITFIRES
    # ══════════════════════════════════════════════════════════════════════════
    "matt_parkinson": Player(
        "matt_parkinson", "Matt Parkinson", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.05,
        teams=["Kent", "England"], flags=["WORN_PITCH_DEVASTATOR"],
        notes="Kent England legspin. Googly specialist. Economy ~8 but quality wicket-taker.",
    ),
    "zak_crawley": Player(
        "zak_crawley", "Zak Crawley", "England", "OPENER", "T2",
        t20_sr=138, batting_adj=7, batting_sr_trigger=135, batting_cut_no_sr=150, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-6, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["Kent", "England"], flags=[],
        notes="Kent England opener. Test #1 batter, elegant style. T20 useful rather than explosive.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # SOMERSET
    # ══════════════════════════════════════════════════════════════════════════
    "will_smeed": Player(
        "will_smeed", "Will Smeed", "England", "OPENER", "T1_EXPLOSIVE",
        t20_sr=160, batting_adj=16, batting_sr_trigger=152, batting_cut_no_sr=162, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-14, absence_bowling_adj=0, absence_prob_adj=-0.11,
        teams=["Somerset", "England"], flags=["POWERPLAY_SPECIALIST", "BLAST_SPECIALIST"],
        notes="Somerset explosive opener. England T20I star. SR 160+, one of Blast's best hitters.",
    ),
    "tom_banton": Player(
        "tom_banton", "Tom Banton", "England", "OPENER", "T1_POWER",
        t20_sr=148, batting_adj=14, batting_sr_trigger=145, batting_cut_no_sr=158, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-11, absence_bowling_adj=0, absence_prob_adj=-0.09,
        teams=["Somerset", "England"], flags=["POWERPLAY_SPECIALIST"],
        notes="Somerset WK opener. England T20I, IPL franchise batter. SR 148+, power and flair.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # SOMERSET — additional squad members
    # ══════════════════════════════════════════════════════════════════════════
    "daniel_sams": Player(
        "daniel_sams", "Daniel Sams", "Australia", "ALL_ROUNDER", "T2",
        t20_sr=148, batting_adj=10, batting_sr_trigger=145, batting_cut_no_sr=160, over_trigger=14,
        bowling_adj=-7, absence_batting_adj=-7, absence_bowling_adj=5, absence_prob_adj=-0.05,
        teams=["Somerset", "Australia"], flags=["DUAL_THREAT", "DEATH_SPECIALIST"],
        notes="Somerset Australia all-rounder. BBL T20 specialist. Left-arm pace + big hitting lower order.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # WORCESTERSHIRE — key overseas
    # ══════════════════════════════════════════════════════════════════════════
    "sikandar_raza": Player(
        "sikandar_raza", "Sikandar Raza", "Zimbabwe", "ALL_ROUNDER", "T1_POWER",
        t20_sr=158, batting_adj=6, batting_sr_trigger=150, batting_cut_no_sr=162, over_trigger=10,
        bowling_adj=-9, absence_batting_adj=-13, absence_bowling_adj=7, absence_prob_adj=-0.10,
        teams=["Worcestershire", "Zimbabwe"], flags=["DUAL_THREAT", "BLAST_SPECIALIST"],
        notes="Worcestershire Zimbabwe captain. Elite T20 all-rounder. SR 158+, off-spin wicket machine.",
    ),
    "usama_mir": Player(
        "usama_mir", "Usama Mir", "Pakistan", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-9, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.06,
        teams=["Worcestershire", "Pakistan"], flags=["MYSTERY_SPIN", "WORN_PITCH_DEVASTATOR"],
        notes="Worcestershire Pakistan legspinner. Mystery googly. Economy ~7.5, top wicket-taker.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # GLAMORGAN — key overseas
    # ══════════════════════════════════════════════════════════════════════════
    "fazalhaq_farooqi": Player(
        "fazalhaq_farooqi", "Fazalhaq Farooqi", "Afghanistan", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-15, absence_batting_adj=0, absence_bowling_adj=12, absence_prob_adj=0.10,
        teams=["Glamorgan", "Afghanistan"], flags=["SWING_BOWLER", "POWERPLAY_SPECIALIST"],
        notes="Glamorgan Afghanistan #1 pace. 4/34 debut May 22. Left-arm inswing 90+mph. Economy ~6.5.",
    ),
    "zafar_gohar": Player(
        "zafar_gohar", "Zafar Gohar", "Pakistan", "ALL_ROUNDER", "T2",
        t20_sr=132, batting_adj=6, batting_sr_trigger=98, batting_cut_no_sr=148, over_trigger=14,
        bowling_adj=-8, absence_batting_adj=-5, absence_bowling_adj=6, absence_prob_adj=-0.04,
        teams=["Middlesex", "Pakistan"], flags=["DUAL_THREAT"],
        notes="Middlesex Pakistan left-arm spin all-rounder. Economy ~7.5. Useful lower-order bat.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # KENT SPITFIRES — key overseas
    # ══════════════════════════════════════════════════════════════════════════
    "sam_billings": Player(
        "sam_billings", "Sam Billings", "England", "WK_BATTER", "KEEPER",
        t20_sr=145, batting_adj=10, batting_sr_trigger=142, batting_cut_no_sr=158, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-9, absence_bowling_adj=0, absence_prob_adj=-0.07,
        teams=["Kent", "England"], flags=["BLAST_SPECIALIST"],
        notes="Kent England WK. Franchise T20 batter. SR 145+, reliable 30-50 in middle/death.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # MIDDLESEX — key overseas
    # ══════════════════════════════════════════════════════════════════════════
    "leus_du_plooy": Player(
        "leus_du_plooy", "Leus du Plooy", "South Africa", "TOP_ORDER", "T2",
        t20_sr=138, batting_adj=7, batting_sr_trigger=135, batting_cut_no_sr=150, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-6, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["Middlesex", "South Africa"], flags=[],
        notes="Middlesex SA top-order batter. County T20 regular. Steady accumulator SR 138.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # GLOUCESTERSHIRE — key overseas
    # ══════════════════════════════════════════════════════════════════════════
    "duan_jansen": Player(
        "duan_jansen", "Duan Jansen", "South Africa", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.05,
        teams=["Gloucestershire", "South Africa"], flags=["SWING_BOWLER"],
        notes="Gloucestershire SA left-arm pace. IPL franchise seamer. Economy ~8, swing + angle.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # YORKSHIRE VIKINGS — key overseas
    # ══════════════════════════════════════════════════════════════════════════
    "andrew_tye": Player(
        "andrew_tye", "Andrew Tye", "Australia", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-9, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.06,
        teams=["Yorkshire", "Australia"], flags=["DEATH_SPECIALIST", "WORN_PITCH_DEVASTATOR"],
        notes="Yorkshire Australia legspinner. BBL T20I wicket-taker. Economy ~8, googly specialist.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # ESSEX — key overseas
    # ══════════════════════════════════════════════════════════════════════════
    "wiaan_mulder": Player(
        "wiaan_mulder", "Wiaan Mulder", "South Africa", "ALL_ROUNDER", "T2",
        t20_sr=135, batting_adj=7, batting_sr_trigger=132, batting_cut_no_sr=148, over_trigger=13,
        bowling_adj=-7, absence_batting_adj=-5, absence_bowling_adj=5, absence_prob_adj=-0.04,
        teams=["Essex", "South Africa"], flags=["DUAL_THREAT"],
        notes="Essex SA pace all-rounder. IPL franchise. Right-arm seam + hard-hitting lower order.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # HAMPSHIRE HAWKS — key overseas (additional)
    # ══════════════════════════════════════════════════════════════════════════
    "delano_potgieter": Player(
        "delano_potgieter", "Delano Potgieter", "South Africa", "TOP_ORDER", "T2",
        t20_sr=145, batting_adj=8, batting_sr_trigger=142, batting_cut_no_sr=158, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-6, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["Hampshire", "South Africa"], flags=[],
        notes="Hampshire SA batter. T20 power hitter SR 145+. County franchise circuit regular.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # NORTHAMPTONSHIRE — key overseas
    # ══════════════════════════════════════════════════════════════════════════
    "nathan_mcsweeney": Player(
        "nathan_mcsweeney", "Nathan McSweeney", "Australia", "TOP_ORDER", "T2",
        t20_sr=132, batting_adj=5, batting_sr_trigger=130, batting_cut_no_sr=145, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Northamptonshire", "Australia"], flags=[],
        notes="Northamptonshire Australia top-order batter. Test debutant 2024/25. Technique-first style.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # DERBYSHIRE  (2026 squad — previously 0 players)
    # ══════════════════════════════════════════════════════════════════════════
    "aneurin_donald": Player(
        "aneurin_donald", "Aneurin Donald", "England", "OPENER", "T1_POWER",
        t20_sr=148, batting_adj=13, batting_sr_trigger=145, batting_cut_no_sr=158, over_trigger=4,
        bowling_adj=0, absence_batting_adj=-18, absence_bowling_adj=0, absence_prob_adj=-0.13,
        teams=["Derbyshire"], flags=["BLAST_SPECIALIST"],
        notes="Derbyshire captain-WK. 449 runs SR 216.9 in 2025. Absence = -18 runs, -13% prob. Key signal batter.",
    ),
    "wayne_madsen": Player(
        "wayne_madsen", "Wayne Madsen", "South Africa", "TOP_ORDER", "T2",
        t20_sr=132, batting_adj=8, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-7, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["Derbyshire"], flags=["BLAST_SPECIALIST"],
        notes="Derbyshire veteran top-order. Consistent county T20 batter. Anchor role.",
    ),
    "ross_whiteley": Player(
        "ross_whiteley", "Ross Whiteley", "England", "MIDDLE_ORDER", "T1_POWER",
        t20_sr=150, batting_adj=13, batting_sr_trigger=148, batting_cut_no_sr=162, over_trigger=12,
        bowling_adj=-4, absence_batting_adj=-10, absence_bowling_adj=3, absence_prob_adj=-0.07,
        teams=["Derbyshire"], flags=["BLAST_SPECIALIST"],
        notes="Derbyshire left-hand power hitter. Death-over destroyer. County T20 specialist.",
    ),
    "caleb_jewell": Player(
        "caleb_jewell", "Caleb Jewell", "Australia", "OPENER", "T2",
        t20_sr=128, batting_adj=6, batting_sr_trigger=126, batting_cut_no_sr=142, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Derbyshire", "Australia"], flags=[],
        notes="Derbyshire Australia opener. BBL experience. Powerplay specialist.",
    ),
    "matthew_montgomery": Player(
        "matthew_montgomery", "Matthew Montgomery", "England", "TOP_ORDER", "T2",
        t20_sr=122, batting_adj=5, batting_sr_trigger=122, batting_cut_no_sr=138, over_trigger=9,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Derbyshire"], flags=[],
        notes="Derbyshire county batter. Middle order contributor.",
    ),
    "martin_andersson": Player(
        "martin_andersson", "Martin Andersson", "Sweden", "ALL_ROUNDER", "T2",
        t20_sr=122, batting_adj=5, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=12,
        bowling_adj=-4, absence_batting_adj=-4, absence_bowling_adj=3, absence_prob_adj=-0.02,
        teams=["Derbyshire"], flags=[],
        notes="Derbyshire all-rounder. Useful seam + lower-order bat.",
    ),
    "amrit_basra": Player(
        "amrit_basra", "Amrit Basra", "England", "TOP_ORDER", "T2",
        t20_sr=118, batting_adj=4, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Derbyshire"], flags=[],
        notes="Derbyshire county batter.",
    ),
    "brooke_guest": Player(
        "brooke_guest", "Brooke Guest", "England", "WK_BATTER", "KEEPER",
        t20_sr=118, batting_adj=3, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=13,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Derbyshire"], flags=[],
        notes="Derbyshire WK. Confirmed in May 22 XI vs Durham. Lower-order utility bat.",
    ),
    "akif_javed": Player(
        "akif_javed", "Akif Javed", "Pakistan", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-6, absence_batting_adj=0, absence_bowling_adj=5, absence_prob_adj=0.04,
        teams=["Derbyshire", "Pakistan"], flags=[],
        notes="Derbyshire Pakistan pace. Left-arm swing. County T20 wicket threat.",
    ),
    "ben_aitchison": Player(
        "ben_aitchison", "Ben Aitchison", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Derbyshire"], flags=[],
        notes="Derbyshire county seamer.",
    ),
    "nick_potts": Player(
        "nick_potts", "Nick Potts", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Derbyshire"], flags=[],
        notes="Derbyshire seamer.",
    ),
    "jack_morley": Player(
        "jack_morley", "Jack Morley", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Derbyshire"], flags=[],
        notes="Derbyshire left-arm spinner.",
    ),
    "matt_critchley": Player(
        "matt_critchley", "Matt Critchley", "England", "ALL_ROUNDER", "T2",
        t20_sr=136, batting_adj=9, batting_sr_trigger=134, batting_cut_no_sr=150, over_trigger=8,
        bowling_adj=-5, absence_batting_adj=-7, absence_bowling_adj=4, absence_prob_adj=-0.05,
        teams=["Essex"], flags=["BLAST_SPECIALIST", "DUAL_THREAT"],
        notes="Essex top-order + leg-spin (moved from Derbyshire 2024). Alias for matthew_critchley. SR 136. Key wicket-taker.",
    ),
    "luis_reece": Player(
        "luis_reece", "Luis Reece", "England", "OPENER", "T2",
        t20_sr=128, batting_adj=7, batting_sr_trigger=126, batting_cut_no_sr=142, over_trigger=6,
        bowling_adj=-4, absence_batting_adj=-6, absence_bowling_adj=3, absence_prob_adj=-0.04,
        teams=["Derbyshire"], flags=["BLAST_SPECIALIST"],
        notes="Derbyshire left-hand opener. Left-arm seam. Consistent county T20 opener. SR ~128.",
    ),
    "alex_thomson": Player(
        "alex_thomson", "Alex Thomson", "England", "ALL_ROUNDER", "T2",
        t20_sr=122, batting_adj=5, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=12,
        bowling_adj=-3, absence_batting_adj=-4, absence_bowling_adj=2, absence_prob_adj=-0.02,
        teams=["Derbyshire"], flags=[],
        notes="Derbyshire middle-order all-rounder. Off-spin and reliable bat.",
    ),
    "mattie_mckiernan": Player(
        "mattie_mckiernan", "Mattie McKiernan", "England", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=4, batting_sr_trigger=116, batting_cut_no_sr=132, over_trigger=13,
        bowling_adj=-4, absence_batting_adj=-3, absence_bowling_adj=3, absence_prob_adj=-0.02,
        teams=["Derbyshire"], flags=[],
        notes="Derbyshire off-spin all-rounder. Reliable middle-order bat. Economical spinner.",
    ),
    "tom_milnes": Player(
        "tom_milnes", "Tom Milnes", "England", "BOWLER", "BOWLER",
        t20_sr=90, batting_adj=1, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Derbyshire"], flags=[],
        notes="Derbyshire right-arm seam. County T20 seamer.",
    ),
    "zak_chappell": Player(
        "zak_chappell", "Zak Chappell", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-6, absence_batting_adj=0, absence_bowling_adj=5, absence_prob_adj=0.03,
        teams=["Derbyshire"], flags=[],
        notes="Derbyshire fast bowler. Pace and bounce. County T20 wicket threat.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # WORCESTERSHIRE  (domestic XI — had only Raza + Usama Mir)
    # ══════════════════════════════════════════════════════════════════════════
    "brett_d_oliveira": Player(
        "brett_d_oliveira", "Brett D'Oliveira", "England", "TOP_ORDER", "T2",
        t20_sr=132, batting_adj=8, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=9,
        bowling_adj=-4, absence_batting_adj=-6, absence_bowling_adj=3, absence_prob_adj=-0.05,
        teams=["Worcestershire"], flags=["BLAST_SPECIALIST"],
        notes="Worcestershire captain. County T20 stalwart. Part-time legspin + solid top-order bat.",
    ),
    "adam_hose": Player(
        "adam_hose", "Adam Hose", "England", "MIDDLE_ORDER", "T1_POWER",
        t20_sr=148, batting_adj=12, batting_sr_trigger=145, batting_cut_no_sr=160, over_trigger=11,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["Worcestershire"], flags=["BLAST_SPECIALIST"],
        notes="Worcestershire power hitter. Death-overs specialist. County T20 SR 148+.",
    ),
    "kashif_ali": Player(
        "kashif_ali", "Kashif Ali", "Scotland", "TOP_ORDER", "T2",
        t20_sr=130, batting_adj=9, batting_sr_trigger=154, batting_cut_no_sr=145, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Worcestershire", "Scotland"], flags=[],
        notes="Worcestershire Scotland international batter. Consistent county T20 scorer.",
    ),
    "isaac_mohammed": Player(
        "isaac_mohammed", "Isaac Mohammed", "England", "OPENER", "T2",
        t20_sr=126, batting_adj=6, batting_sr_trigger=186, batting_cut_no_sr=142, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Worcestershire"], flags=[],
        notes="Worcestershire domestic opener.",
    ),
    "ethan_brookes": Player(
        "ethan_brookes", "Ethan Brookes", "England", "ALL_ROUNDER", "T2",
        t20_sr=155, batting_adj=12, batting_sr_trigger=148, batting_cut_no_sr=162, over_trigger=10,
        bowling_adj=-4, absence_batting_adj=-9, absence_bowling_adj=3, absence_prob_adj=-0.06,
        teams=["Worcestershire"], flags=["BLAST_SPECIALIST"],
        notes="Worcestershire leading scorer 2025, SR 160+. Upgraded from T2 — genuine finisher. Batting adj from 5→12.",
    ),
    "gareth_roderick": Player(
        "gareth_roderick", "Gareth Roderick", "England", "WK_BATTER", "KEEPER",
        t20_sr=118, batting_adj=3, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=13,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Worcestershire"], flags=[],
        notes="Worcestershire WK. Steady lower-order bat.",
    ),
    "matthew_waite": Player(
        "matthew_waite", "Matthew Waite", "England", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=4, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=13,
        bowling_adj=-4, absence_batting_adj=-3, absence_bowling_adj=3, absence_prob_adj=-0.02,
        teams=["Worcestershire"], flags=[],
        notes="Worcestershire seam all-rounder.",
    ),
    "tom_taylor": Player(
        "tom_taylor", "Tom Taylor", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Worcestershire"], flags=[],
        notes="Worcestershire seamer.",
    ),
    "adam_finch": Player(
        "adam_finch", "Adam Finch", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Worcestershire"], flags=[],
        notes="Worcestershire seamer.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # MIDDLESEX  (domestic XI — had only du Plooy + Gohar + Williamson[absent])
    # ══════════════════════════════════════════════════════════════════════════
    "adam_rossington": Player(
        "adam_rossington", "Adam Rossington", "England", "OPENER", "T1_POWER",
        t20_sr=142, batting_adj=11, batting_sr_trigger=140, batting_cut_no_sr=155, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-9, absence_bowling_adj=0, absence_prob_adj=-0.07,
        teams=["Essex"], flags=["BLAST_SPECIALIST"],
        notes="Essex WK-opener. Aggressive county T20 batter. SR 142+. Key powerplay threat.",
    ),
    "max_holden": Player(
        "max_holden", "Max Holden", "England", "OPENER", "T2",
        t20_sr=148, batting_adj=11, batting_sr_trigger=144, batting_cut_no_sr=165, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-9, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["Middlesex"], flags=["BLAST_SPECIALIST"],
        notes="Middlesex opener. Left-hand. 77(41) SR 188 vs Sussex May 31 2026 — 5 sixes. Seriously underrated. SR updated 132→148.",
    ),
    "ryan_higgins": Player(
        "ryan_higgins", "Ryan Higgins", "England", "ALL_ROUNDER", "T2",
        t20_sr=128, batting_adj=6, batting_sr_trigger=126, batting_cut_no_sr=142, over_trigger=11,
        bowling_adj=-5, absence_batting_adj=-5, absence_bowling_adj=4, absence_prob_adj=-0.03,
        teams=["Middlesex"], flags=["DUAL_THREAT"],
        notes="Middlesex seam all-rounder. Useful bat + tight overs. County T20 regular.",
    ),
    "luke_hollman": Player(
        "luke_hollman", "Luke Hollman", "England", "ALL_ROUNDER", "T2",
        t20_sr=125, batting_adj=6, batting_sr_trigger=124, batting_cut_no_sr=140, over_trigger=12,
        bowling_adj=-5, absence_batting_adj=-5, absence_bowling_adj=4, absence_prob_adj=-0.03,
        teams=["Middlesex"], flags=["DUAL_THREAT"],
        notes="Middlesex leg-spin all-rounder. Wicket-taking option in middle overs.",
    ),
    "caleb_falconer": Player(
        "caleb_falconer", "Caleb Falconer", "Scotland", "TOP_ORDER", "T2",
        t20_sr=120, batting_adj=5, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Middlesex", "Scotland"], flags=[],
        notes="Middlesex Scotland international batter.",
    ),
    "sebastian_morgan": Player(
        "sebastian_morgan", "Sebastian Morgan", "England", "TOP_ORDER", "T2",
        t20_sr=118, batting_adj=4, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Middlesex"], flags=[],
        notes="Middlesex county batter.",
    ),
    "eathan_bosch": Player(
        "eathan_bosch", "Eathan Bosch", "South Africa", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Middlesex", "South Africa"], flags=[],
        notes="Middlesex SA pace bowler. County T20 wicket-taker.",
    ),
    "tom_helm": Player(
        "tom_helm", "Tom Helm", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Middlesex"], flags=[],
        notes="Middlesex seamer. Economy ~9 county T20.",
    ),
    "noah_cornwell": Player(
        "noah_cornwell", "Noah Cornwell", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Middlesex"], flags=[],
        notes="Middlesex seam bowler.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # KENT  (domestic XI — had only Crawley + Billings + Parkinson[bench])
    # ══════════════════════════════════════════════════════════════════════════
    "tawanda_muyeye": Player(
        "tawanda_muyeye", "Tawanda Muyeye", "Zimbabwe", "OPENER", "T1_POWER",
        t20_sr=148, batting_adj=13, batting_sr_trigger=145, batting_cut_no_sr=160, over_trigger=4,
        bowling_adj=0, absence_batting_adj=-11, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["Kent", "Zimbabwe"], flags=["BLAST_SPECIALIST", "CONFIRM_BEFORE_MATCH"],
        notes="Kent Zimbabwe opener. Electric starter. County T20 boundary machine. SR 148+. Concussion protocol May 2026 (head injury vs Essex May 29) — verify availability before each match.",
    ),
    "daniel_bell_drummond": Player(
        "daniel_bell_drummond", "Daniel Bell-Drummond", "England", "OPENER", "T2",
        t20_sr=132, batting_adj=8, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-6, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["Kent"], flags=["BLAST_SPECIALIST"],
        notes="Kent county opener. Experienced county T20 performer. Reliable 30-50 scorer.",
    ),
    "joe_denly": Player(
        "joe_denly", "Joe Denly", "England", "TOP_ORDER", "T2",
        t20_sr=128, batting_adj=7, batting_sr_trigger=126, batting_cut_no_sr=142, over_trigger=9,
        bowling_adj=-4, absence_batting_adj=-5, absence_bowling_adj=3, absence_prob_adj=-0.04,
        teams=["Kent"], flags=["BLAST_SPECIALIST"],
        notes="Kent veteran top-order. Leg-spin part-timer. County T20 accumulator.",
    ),
    "chris_benjamin": Player(
        "chris_benjamin", "Chris Benjamin", "England", "TOP_ORDER", "T2",
        t20_sr=125, batting_adj=5, batting_sr_trigger=124, batting_cut_no_sr=140, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Kent"], flags=[],
        notes="Kent county batter.",
    ),
    "joey_evison": Player(
        "joey_evison", "Joey Evison", "England", "ALL_ROUNDER", "T2",
        t20_sr=125, batting_adj=5, batting_sr_trigger=124, batting_cut_no_sr=140, over_trigger=12,
        bowling_adj=-4, absence_batting_adj=-4, absence_bowling_adj=3, absence_prob_adj=-0.02,
        teams=["Kent"], flags=[],
        notes="Kent seam all-rounder. Lower-order hitting + useful overs.",
    ),
    "jake_lintott": Player(
        "jake_lintott", "Jake Lintott", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.05,
        teams=["Warwickshire", "Kent"], flags=[],
        notes="Left-arm wrist-spin. Mystery action. 2-25 Kent T20B debut vs Middlesex (eco 6.25). Genuine wicket-taker. Upgraded from -6 on verified 2026 data.",
    ),
    "fred_klaassen": Player(
        "fred_klaassen", "Fred Klaassen", "Netherlands", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Kent", "Netherlands"], flags=[],
        notes="Kent Netherlands left-arm pace. County T20 regular.",
    ),
    "harry_finch": Player(
        "harry_finch", "Harry Finch", "England", "BATTER", "T2",
        t20_sr=125, batting_adj=0, batting_sr_trigger=120, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=0, absence_batting_adj=2, absence_bowling_adj=0, absence_prob_adj=0.02,
        teams=["Kent"], flags=[],
        notes="Kent top-order batter.",
    ),
    "keith_dudgeon": Player(
        "keith_dudgeon", "Keith Dudgeon", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Kent"], flags=[],
        notes="Kent medium-pace bowler.",
    ),
    # NOTE: tom_lawes is a Surrey player — defined here to avoid dict key collision
    # but teams=["Surrey"]. See Surrey section for context.
    "tom_lawes": Player(
        "tom_lawes", "Tom Lawes", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Surrey"], flags=[],
        notes="Surrey seam bowler.",
    ),
    "thomas_rogers": Player(
        "thomas_rogers", "Thomas Rogers", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Kent"], flags=[],
        notes="Kent seamer.",
    ),
    "matt_milnes": Player(
        "matt_milnes", "Matt Milnes", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Yorkshire"], flags=[],
        notes="Yorkshire seamer.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # SURREY  (additional domestic players in 2026 XI)
    # ══════════════════════════════════════════════════════════════════════════
    "adam_thomas": Player(
        "adam_thomas", "Adam Thomas", "England", "OPENER", "T2",
        t20_sr=132, batting_adj=6, batting_sr_trigger=128, batting_cut_no_sr=145, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Surrey"], flags=[],
        notes="Surrey #2 opener (confirmed May 22). County T20 batter.",
    ),
    "yousef_majid": Player(
        "yousef_majid", "Yousef Majid", "England", "TOP_ORDER", "T2",
        t20_sr=120, batting_adj=4, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Surrey"], flags=[],
        notes="Surrey county batter.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # LANCASHIRE  (domestic XI — Buttler/Livingstone/Salt NOT in Blast squad)
    # ══════════════════════════════════════════════════════════════════════════
    "keaton_jennings": Player(
        "keaton_jennings", "Keaton Jennings", "England", "OPENER", "T2",
        t20_sr=126, batting_adj=7, batting_sr_trigger=124, batting_cut_no_sr=140, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-6, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["Lancashire"], flags=["BLAST_SPECIALIST"],
        notes="Lancashire captain opener. Experienced county T20 performer. Left-hand anchor.",
    ),
    "michael_jones": Player(
        "michael_jones", "Michael Jones", "England", "OPENER", "T2",
        t20_sr=124, batting_adj=5, batting_sr_trigger=122, batting_cut_no_sr=140, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Lancashire"], flags=[],
        notes="Lancashire county opener.",
    ),
    "tom_hartley": Player(
        "tom_hartley", "Tom Hartley", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-6, absence_batting_adj=0, absence_bowling_adj=5, absence_prob_adj=0.04,
        teams=["Lancashire", "England"], flags=[],
        notes="Lancashire England left-arm spin. Economy ~8. Middle overs wicket threat.",
    ),
    "jack_blatherwick": Player(
        "jack_blatherwick", "Jack Blatherwick", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Lancashire"], flags=[],
        notes="Lancashire seamer.",
    ),
    "james_anderson": Player(
        "james_anderson", "James Anderson", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-7, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.05,
        teams=["Lancashire", "England"], flags=["SWING_BOWLER"],
        notes="Lancashire legendary England seamer. World-class swing. Economy ~8 county T20.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # SOMERSET  (additional domestic XI)
    # ══════════════════════════════════════════════════════════════════════════
    "jordan_hermann": Player(
        "jordan_hermann", "Jordan Hermann", "South Africa", "TOP_ORDER", "T1_POWER",
        t20_sr=155, batting_adj=10, batting_sr_trigger=148, batting_cut_no_sr=165, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["Somerset", "South Africa"], flags=["SA20_PLAYER"],
        notes="SA T20 international. SA20 pedigree (Sunrisers Eastern Cape). T20 century. SR 155+. "
              "High-quality addition to Somerset middle order — serious bat at 3.",
    ),
    "thomas_rew": Player(
        "thomas_rew", "Tom Rew", "England", "TOP_ORDER", "T2",
        t20_sr=132, batting_adj=8, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-6, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["Somerset"], flags=[],
        notes="Somerset young talent. Technically sound, accelerates well in death. SR 132+.",
    ),
    "tom_abell": Player(
        "tom_abell", "Tom Abell", "England", "TOP_ORDER", "T2",
        t20_sr=128, batting_adj=7, batting_sr_trigger=126, batting_cut_no_sr=142, over_trigger=9,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Somerset"], flags=["BLAST_SPECIALIST"],
        notes="Somerset county stalwart. Experienced T20 Blast performer.",
    ),
    "tom_lammonby": Player(
        "tom_lammonby", "Tom Lammonby", "England", "OPENER", "T2",
        t20_sr=130, batting_adj=7, batting_sr_trigger=128, batting_cut_no_sr=145, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Somerset"], flags=[],
        notes="Somerset left-hand opener. County T20 regular.",
    ),
    "james_rew": Player(
        "james_rew", "James Rew", "England", "TOP_ORDER", "T2",
        t20_sr=124, batting_adj=5, batting_sr_trigger=122, batting_cut_no_sr=140, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Somerset"], flags=[],
        notes="Somerset batter. Young county talent.",
    ),
    "lewis_gregory": Player(
        "lewis_gregory", "Lewis Gregory", "England", "ALL_ROUNDER", "T2",
        t20_sr=130, batting_adj=7, batting_sr_trigger=128, batting_cut_no_sr=145, over_trigger=13,
        bowling_adj=-5, absence_batting_adj=-5, absence_bowling_adj=4, absence_prob_adj=-0.04,
        teams=["Somerset"], flags=["DUAL_THREAT", "BLAST_SPECIALIST"],
        notes="Somerset experienced pace all-rounder. Lower-order hitting + useful seam. County T20 star.",
    ),
    "lewis_goldsworthy": Player(
        "lewis_goldsworthy", "Lewis Goldsworthy", "England", "ALL_ROUNDER", "T2",
        t20_sr=122, batting_adj=4, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=13,
        bowling_adj=-4, absence_batting_adj=-3, absence_bowling_adj=3, absence_prob_adj=-0.02,
        teams=["Somerset"], flags=[],
        notes="Somerset spin all-rounder.",
    ),
    "craig_overton": Player(
        "craig_overton", "Craig Overton", "England", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=4, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=14,
        bowling_adj=-5, absence_batting_adj=-3, absence_bowling_adj=4, absence_prob_adj=-0.02,
        teams=["Somerset", "England"], flags=[],
        notes="Somerset England seam all-rounder. Hard-hitting lower order + useful seam.",
    ),
    "jake_ball": Player(
        "jake_ball", "Jake Ball", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Somerset", "England"], flags=[],
        notes="Somerset England seamer. Death specialist.",
    ),
    "henry_hurle": Player(
        "henry_hurle", "Henry Hurle", "England", "TOP_ORDER", "T2",
        t20_sr=122, batting_adj=5, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Somerset"], flags=[],
        notes="Somerset young top-order batter. Academy product. Emerging county T20 talent.",
    ),
    "joshua_shaw": Player(
        "joshua_shaw", "Joshua Shaw", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Somerset"], flags=[],
        notes="Somerset right-arm seam bowler. County T20 regular. Economy ~9.5.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # HAMPSHIRE  (domestic XI — Washington Sundar + Kyle Abbott NOT in squad)
    # ══════════════════════════════════════════════════════════════════════════
    "toby_albert": Player(
        "toby_albert", "Toby Albert", "England", "OPENER", "KEEPER",
        t20_sr=122, batting_adj=4, batting_sr_trigger=122, batting_cut_no_sr=140, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Hampshire"], flags=[],
        notes="Hampshire WK #1 opener (confirmed May 22, dismissed 3.6). Solid county keeper-bat.",
    ),
    "joe_weatherley": Player(
        "joe_weatherley", "Joe Weatherley", "England", "OPENER", "T2",
        t20_sr=130, batting_adj=7, batting_sr_trigger=128, batting_cut_no_sr=145, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Hampshire"], flags=["BLAST_SPECIALIST"],
        notes="Hampshire #2 opener (confirmed May 22). County T20 regular. Solid 25-45 scorer.",
    ),
    "tom_prest": Player(
        "tom_prest", "Tom Prest", "England", "TOP_ORDER", "T2",
        t20_sr=128, batting_adj=6, batting_sr_trigger=126, batting_cut_no_sr=142, over_trigger=9,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Hampshire"], flags=[],
        notes="Hampshire young top-order talent. Rising county performer.",
    ),
    "hilton_cartwright": Player(
        "hilton_cartwright", "Hilton Cartwright", "Australia", "MIDDLE_ORDER", "T1_POWER",
        t20_sr=145, batting_adj=11, batting_sr_trigger=142, batting_cut_no_sr=158, over_trigger=11,
        bowling_adj=-3, absence_batting_adj=-9, absence_bowling_adj=2, absence_prob_adj=-0.07,
        teams=["Hampshire", "Australia"], flags=[],
        notes="Hampshire Australia power hitter. BBL experience. Death-overs destroyer. SR 145+.",
    ),
    "liam_dawson": Player(
        "liam_dawson", "Liam Dawson", "England", "ALL_ROUNDER", "T2",
        t20_sr=122, batting_adj=5, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=13,
        bowling_adj=-5, absence_batting_adj=-4, absence_bowling_adj=4, absence_prob_adj=-0.03,
        teams=["Hampshire", "England"], flags=["DUAL_THREAT", "BLAST_SPECIALIST"],
        notes="Hampshire England slow left-arm all-rounder. Key middle-overs spinner + lower-order bat.",
    ),
    "james_fuller": Player(
        "james_fuller", "James Fuller", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Hampshire"], flags=[],
        notes="Hampshire seamer. Death bowling specialist.",
    ),
    "scott_currie": Player(
        "scott_currie", "Scott Currie", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Hampshire"], flags=[],
        notes="Hampshire seamer.",
    ),
    "chris_wood": Player(
        "chris_wood", "Chris Wood", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Hampshire", "England"], flags=["SWING_BOWLER"],
        notes="Hampshire left-arm swing. Powerplay wicket threat. England international.",
    ),
    "manny_lumsden": Player(
        "manny_lumsden", "Manny Lumsden", "England", "TOP_ORDER", "T2",
        t20_sr=118, batting_adj=4, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Hampshire"], flags=[],
        notes="Hampshire county batter.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # NOTTINGHAMSHIRE  (domestic XI — Ishan Kishan + Henriques NOT in squad)
    # ══════════════════════════════════════════════════════════════════════════
    "joe_clarke": Player(
        "joe_clarke", "Joe Clarke", "England", "TOP_ORDER", "T1_POWER",
        t20_sr=148, batting_adj=13, batting_sr_trigger=145, batting_cut_no_sr=160, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-11, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["Notts"], flags=["BLAST_SPECIALIST"],
        notes="Notts captain. Explosive T20 batter. SR 148+. One of England's most dangerous county batters.",
    ),
    "george_munsey": Player(
        "george_munsey", "George Munsey", "Scotland", "OPENER", "T2",
        t20_sr=136, batting_adj=8, batting_sr_trigger=134, batting_cut_no_sr=150, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-6, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["Notts", "Scotland"], flags=[],
        notes="Notts Scotland T20I opener. Aggressive starter. County T20 SR 136.",
    ),
    "jack_haynes": Player(
        "jack_haynes", "Jack Haynes", "England", "TOP_ORDER", "T2",
        t20_sr=128, batting_adj=6, batting_sr_trigger=126, batting_cut_no_sr=142, over_trigger=9,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Notts"], flags=[],
        notes="Notts top-order batter. County T20 regular.",
    ),
    "tom_moores": Player(
        "tom_moores", "Tom Moores", "England", "WK_BATTER", "KEEPER",
        t20_sr=128, batting_adj=5, batting_sr_trigger=126, batting_cut_no_sr=142, over_trigger=11,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Notts"], flags=["BLAST_SPECIALIST"],
        notes="Notts WK-batter. Useful middle-order hitter in county T20.",
    ),
    "lyndon_james": Player(
        "lyndon_james", "Lyndon James", "England", "ALL_ROUNDER", "T2",
        t20_sr=122, batting_adj=5, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=13,
        bowling_adj=-4, absence_batting_adj=-4, absence_bowling_adj=3, absence_prob_adj=-0.02,
        teams=["Notts"], flags=[],
        notes="Notts seam all-rounder.",
    ),
    "benny_howell": Player(
        "benny_howell", "Benny Howell", "England", "ALL_ROUNDER", "T2",
        t20_sr=145, batting_adj=10, batting_sr_trigger=142, batting_cut_no_sr=158, over_trigger=10,
        bowling_adj=-4, absence_batting_adj=-7, absence_bowling_adj=3, absence_prob_adj=-0.05,
        teams=["Notts"], flags=["BLAST_SPECIALIST"],
        notes="Notts FINISHER. Debut May 22: 30(13) SR 230. Upgraded t20_sr 120→145, adj 4→10. Death-overs destroyer.",
    ),
    "joe_pocklington": Player(
        "joe_pocklington", "Joe Pocklington", "England", "TOP_ORDER", "T2",
        t20_sr=120, batting_adj=4, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Notts"], flags=[],
        notes="Notts county batter.",
    ),
    "olly_stone": Player(
        "olly_stone", "Olly Stone", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-6, absence_batting_adj=0, absence_bowling_adj=5, absence_prob_adj=0.04,
        teams=["Notts", "England"], flags=[],
        notes="Notts England express pace. 90+mph. Powerplay wicket threat when fit.",
    ),
    "dillon_pennington": Player(
        "dillon_pennington", "Dillon Pennington", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Notts"], flags=[],
        notes="Notts seamer.",
    ),
    "mohammad_ali_notts": Player(
        "mohammad_ali_notts", "Mohammad Ali", "Pakistan", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Notts", "Pakistan"], flags=[],
        notes="Notts Pakistan off-spin. Economy ~8. Middle-overs wicket option.",
    ),
    "james_hayes": Player(
        "james_hayes", "James Hayes", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Notts"], flags=[],
        notes="Notts young right-arm seam bowler. Emerging county pace. Economy ~9.5.",
    ),
    "freddie_mccann": Player(
        "freddie_mccann", "Freddie McCann", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Notts"], flags=[],
        notes="Notts young right-arm off-spin bowler. Emerging county spinner. Economy ~9.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # YORKSHIRE  (domestic XI — Rashid / Root / Gaikwad NOT in squad)
    # ══════════════════════════════════════════════════════════════════════════
    "adam_lyth": Player(
        "adam_lyth", "Adam Lyth", "England", "OPENER", "T2",
        t20_sr=138, batting_adj=9, batting_sr_trigger=136, batting_cut_no_sr=150, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-7, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["Yorkshire"], flags=["BLAST_SPECIALIST"],
        notes="Yorkshire experienced opener. Left-hand. County T20 SR 138. Reliable powerplay threat.",
    ),
    "george_hill": Player(
        "george_hill", "George Hill", "England", "ALL_ROUNDER", "T2",
        t20_sr=122, batting_adj=5, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=12,
        bowling_adj=-4, absence_batting_adj=-4, absence_bowling_adj=3, absence_prob_adj=-0.02,
        teams=["Yorkshire"], flags=[],
        notes="Yorkshire all-rounder. Left-arm spin + useful lower-order bat.",
    ),
    "dominic_bess": Player(
        "dominic_bess", "Dominic Bess", "England", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=4, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=13,
        bowling_adj=-5, absence_batting_adj=-3, absence_bowling_adj=4, absence_prob_adj=-0.02,
        teams=["Yorkshire"], flags=[],
        notes="Yorkshire off-spin all-rounder. Economy ~8.5. Lower-order bat.",
    ),
    "matthew_revis": Player(
        "matthew_revis", "Matthew Revis", "England", "TOP_ORDER", "T2",
        t20_sr=122, batting_adj=5, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Yorkshire"], flags=[],
        notes="Yorkshire county batter.",
    ),
    "william_luxton": Player(
        "william_luxton", "William Luxton", "England", "TOP_ORDER", "T2",
        t20_sr=118, batting_adj=4, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Yorkshire"], flags=[],
        notes="Yorkshire county batter.",
    ),
    "james_wharton": Player(
        "james_wharton", "James Wharton", "England", "TOP_ORDER", "T2",
        t20_sr=118, batting_adj=4, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Yorkshire"], flags=[],
        notes="Yorkshire county batter.",
    ),
    "faheem_ashraf": Player(
        "faheem_ashraf", "Faheem Ashraf", "Pakistan", "ALL_ROUNDER", "T2",
        t20_sr=142, batting_adj=7, batting_sr_trigger=171, batting_cut_no_sr=155, over_trigger=15,
        bowling_adj=-7, absence_batting_adj=-5, absence_bowling_adj=6, absence_prob_adj=-0.04,
        teams=["Yorkshire", "Pakistan"], flags=["DUAL_THREAT"],
        notes="Yorkshire Pakistan overseas. Right-arm fast-medium + hard-hitting lower-order bat. "
              "PSL franchise regular. Economy ~8.5, wicket-taking seamer. SR 142+ in death.",
    ),
    "logan_van_beek": Player(
        "logan_van_beek", "Logan van Beek", "Netherlands", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=4, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=13,
        bowling_adj=-5, absence_batting_adj=-3, absence_bowling_adj=4, absence_prob_adj=-0.02,
        teams=["Leicestershire", "Netherlands"], flags=[],
        notes="Leicestershire Netherlands pace all-rounder.",
    ),
    "jafer_chohan": Player(
        "jafer_chohan", "Jafer Chohan", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Yorkshire"], flags=[],
        notes="Yorkshire seamer.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # NORTHAMPTONSHIRE  (domestic XI — Chahal + Agar NOT in squad)
    # ══════════════════════════════════════════════════════════════════════════
    "ricardo_vasconcelos": Player(
        "ricardo_vasconcelos", "Ricardo Vasconcelos", "Netherlands", "OPENER", "T2",
        t20_sr=132, batting_adj=8, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-6, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["Northamptonshire", "Netherlands"], flags=["BLAST_SPECIALIST"],
        notes="Northants Netherlands opener. Left-hand. Key powerplay batter. County T20 SR 132.",
    ),
    "lewis_mcmanus": Player(
        "lewis_mcmanus", "Lewis McManus", "England", "WK_BATTER", "KEEPER",
        t20_sr=122, batting_adj=5, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=11,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Northamptonshire"], flags=[],
        notes="Northants WK-batter. Solid county keeper.",
    ),
    "louis_kimber": Player(
        "louis_kimber", "Louis Kimber", "England", "WK_BATTER", "T2",
        t20_sr=124, batting_adj=5, batting_sr_trigger=122, batting_cut_no_sr=140, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Leicestershire"], flags=[],
        notes="Leicestershire county WK-batter.",
    ),
    "justin_broad": Player(
        "justin_broad", "Justin Broad", "England", "TOP_ORDER", "T2",
        t20_sr=120, batting_adj=4, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Northamptonshire"], flags=[],
        notes="Northants county batter.",
    ),
    "calvin_harrison": Player(
        "calvin_harrison", "Calvin Harrison", "England", "TOP_ORDER", "T2",
        t20_sr=118, batting_adj=4, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Northamptonshire"], flags=[],
        notes="Northants county batter.",
    ),
    "james_sales": Player(
        "james_sales", "James Sales", "England", "ALL_ROUNDER", "T2",
        t20_sr=115, batting_adj=3, batting_sr_trigger=115, batting_cut_no_sr=132, over_trigger=14,
        bowling_adj=-4, absence_batting_adj=-2, absence_bowling_adj=3, absence_prob_adj=-0.01,
        teams=["Northamptonshire"], flags=[],
        notes="Northants seam all-rounder.",
    ),
    "ben_sanderson": Player(
        "ben_sanderson", "Ben Sanderson", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Northamptonshire"], flags=[],
        notes="Northants seamer. County T20 regular.",
    ),
    "george_scrimshaw": Player(
        "george_scrimshaw", "George Scrimshaw", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Northamptonshire"], flags=[],
        notes="Northants seamer.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # GLAMORGAN  (domestic XI — Labuschagne/Imad NOT in squad; Farooqi IS)
    # ══════════════════════════════════════════════════════════════════════════
    "kiran_carlson": Player(
        "kiran_carlson", "Kiran Carlson", "Wales", "OPENER", "T2",
        t20_sr=132, batting_adj=8, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=5,
        bowling_adj=-3, absence_batting_adj=-6, absence_bowling_adj=2, absence_prob_adj=-0.05,
        teams=["Glamorgan"], flags=["BLAST_SPECIALIST"],
        notes="Glamorgan captain #1 opener (confirmed May 22). County T20 stalwart. Useful leg-break.",
    ),
    "sean_dickson": Player(
        "sean_dickson", "Sean Dickson", "South Africa", "TOP_ORDER", "T2",
        t20_sr=130, batting_adj=7, batting_sr_trigger=128, batting_cut_no_sr=145, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Glamorgan", "South Africa"], flags=[],
        notes="Glamorgan SA top-order batter. County T20 regular.",
    ),
    "chris_cooke": Player(
        "chris_cooke", "Chris Cooke", "South Africa", "WK_BATTER", "T2",
        t20_sr=130, batting_adj=6, batting_sr_trigger=128, batting_cut_no_sr=145, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Glamorgan", "South Africa"], flags=["BLAST_SPECIALIST"],
        notes="Glamorgan WK. County T20 specialist. SA franchise batter. Solid middle-order.",
    ),
    "william_smale": Player(
        "william_smale", "William Smale", "England", "OPENER", "T2",
        t20_sr=124, batting_adj=5, batting_sr_trigger=122, batting_cut_no_sr=140, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Glamorgan"], flags=[],
        notes="Glamorgan county opener.",
    ),
    "ben_kellaway": Player(
        "ben_kellaway", "Ben Kellaway", "Australia", "TOP_ORDER", "T2",
        t20_sr=122, batting_adj=5, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Glamorgan", "Australia"], flags=[],
        notes="Glamorgan Australia county batter.",
    ),
    "daniel_douthwaite": Player(
        "daniel_douthwaite", "Daniel Douthwaite", "England", "ALL_ROUNDER", "T2",
        t20_sr=122, batting_adj=5, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=12,
        bowling_adj=-4, absence_batting_adj=-4, absence_bowling_adj=3, absence_prob_adj=-0.02,
        teams=["Glamorgan"], flags=[],
        notes="Glamorgan seam all-rounder.",
    ),
    "timm_van_der_gugten": Player(
        "timm_van_der_gugten", "Timm van der Gugten", "Netherlands", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Glamorgan", "Netherlands"], flags=[],
        notes="Glamorgan Netherlands pace. County T20 regular. Economy ~9.",
    ),
    "mason_crane": Player(
        "mason_crane", "Mason Crane", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Glamorgan"], flags=[],
        notes="Glamorgan leg-spin. Economy ~9. Wicket option in middle overs.",
    ),
    "ned_leonard": Player(
        "ned_leonard", "Ned Leonard", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Glamorgan"], flags=[],
        notes="Glamorgan seamer.",
    ),
    "joshua_thomas": Player(
        "joshua_thomas", "Joshua Thomas", "Wales", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Glamorgan"], flags=[],
        notes="Glamorgan Welsh left-arm pace bowler. Domestic T20 regular. Economy ~9.",
    ),
    "nathan_mcandrew": Player(
        "nathan_mcandrew", "Nathan McAndrew", "Australia", "ALL_ROUNDER", "T2",
        t20_sr=128, batting_adj=6, batting_sr_trigger=126, batting_cut_no_sr=142, over_trigger=13,
        bowling_adj=-6, absence_batting_adj=-5, absence_bowling_adj=5, absence_prob_adj=-0.03,
        teams=["Glamorgan", "Australia"], flags=["DUAL_THREAT"],
        notes="Glamorgan Australian overseas all-rounder. Right-arm seam + hard-hitting lower order. "
              "BBL franchise experience. Economy ~9, genuine wicket-taker. SR 128 in death.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # DURHAM  (domestic XI — Stokes/Wood/Carse NOT in squad)
    # ══════════════════════════════════════════════════════════════════════════
    "alex_lees": Player(
        "alex_lees", "Alex Lees", "England", "OPENER", "T2",
        t20_sr=126, batting_adj=7, batting_sr_trigger=124, batting_cut_no_sr=142, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Durham"], flags=["BLAST_SPECIALIST"],
        notes="Durham captain opener. Left-hand. County T20 regular. Reliable powerplay batter.",
    ),
    "david_bedingham": Player(
        "david_bedingham", "David Bedingham", "South Africa", "TOP_ORDER", "T2",
        t20_sr=132, batting_adj=8, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-6, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["Durham", "South Africa"], flags=[],
        notes="Durham SA top-order batter. County T20 performer. SR 132.",
    ),
    "colin_ackermann": Player(
        "colin_ackermann", "Colin Ackermann", "Netherlands", "TOP_ORDER", "T2",
        t20_sr=130, batting_adj=7, batting_sr_trigger=128, batting_cut_no_sr=145, over_trigger=9,
        bowling_adj=-4, absence_batting_adj=-5, absence_bowling_adj=3, absence_prob_adj=-0.04,
        teams=["Durham", "Netherlands"], flags=["BLAST_SPECIALIST"],
        notes="Durham Netherlands captain. Experienced county T20 all-rounder. Reliable top-order.",
    ),
    "graham_clark": Player(
        "graham_clark", "Graham Clark", "England", "OPENER", "T2",
        t20_sr=128, batting_adj=6, batting_sr_trigger=126, batting_cut_no_sr=142, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Durham"], flags=["BLAST_SPECIALIST"],
        notes="Durham county opener. County T20 performer. Powerplay batter.",
    ),
    "kasey_aldridge": Player(
        "kasey_aldridge", "Kasey Aldridge", "England", "TOP_ORDER", "T2",
        t20_sr=122, batting_adj=9, batting_sr_trigger=163, batting_cut_no_sr=138, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Durham"], flags=[],
        notes="Durham county batter.",
    ),
    "oliver_robinson_dur": Player(
        "oliver_robinson_dur", "Oliver Robinson", "England", "WK_BATTER", "KEEPER",
        t20_sr=118, batting_adj=3, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=13,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Durham"], flags=[],
        notes="Durham WK-batter.",
    ),
    "ben_raine": Player(
        "ben_raine", "Ben Raine", "England", "ALL_ROUNDER", "T2",
        t20_sr=120, batting_adj=4, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=13,
        bowling_adj=-5, absence_batting_adj=-3, absence_bowling_adj=4, absence_prob_adj=-0.02,
        teams=["Durham"], flags=[],
        notes="Durham seam all-rounder. Useful death bowler + lower-order hitter.",
    ),
    "callum_parkinson_dur": Player(
        "callum_parkinson_dur", "Callum Parkinson", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Durham"], flags=[],
        notes="Durham slow left-arm. Economy ~8.5. Middle-overs control.",
    ),
    "will_rhodes": Player(
        "will_rhodes", "Will Rhodes", "England", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=4, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=13,
        bowling_adj=-4, absence_batting_adj=-3, absence_bowling_adj=3, absence_prob_adj=-0.02,
        teams=["Durham"], flags=[],
        notes="Durham all-rounder.",
    ),
    "matthew_potts": Player(
        "matthew_potts", "Matthew Potts", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-6, absence_batting_adj=0, absence_bowling_adj=5, absence_prob_adj=0.04,
        teams=["Durham", "England"], flags=[],
        notes="Durham England pace. Seam + bounce. Economy ~8.5 county T20.",
    ),
    "nathan_sowter": Player(
        "nathan_sowter", "Nathan Sowter", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Durham"], flags=[],
        notes="Durham leg-spin. Economy ~9. Wicket option.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # ESSEX  (domestic XI — Amir + Thakur NOT in squad; Mulder IS)
    # ══════════════════════════════════════════════════════════════════════════
    "paul_walter": Player(
        "paul_walter", "Paul Walter", "England", "OPENER", "T2",
        t20_sr=130, batting_adj=8, batting_sr_trigger=128, batting_cut_no_sr=145, over_trigger=7,
        bowling_adj=-4, absence_batting_adj=-6, absence_bowling_adj=3, absence_prob_adj=-0.05,
        teams=["Essex"], flags=["BLAST_SPECIALIST"],
        notes="Essex opener. Left-arm swing part-timer + aggressive top-order bat. County T20 regular.",
    ),
    "michael_pepper": Player(
        "michael_pepper", "Michael Pepper", "England", "OPENER", "T2",
        t20_sr=132, batting_adj=7, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Essex"], flags=["BLAST_SPECIALIST"],
        notes="Essex WK-OPENER. 52 May 22 vs Sussex. Opens not #5 — role+over_trigger corrected.",
    ),
    "matthew_critchley": Player(
        "matthew_critchley", "Matthew Critchley", "England", "TOP_ORDER", "T2",
        t20_sr=136, batting_adj=9, batting_sr_trigger=134, batting_cut_no_sr=150, over_trigger=8,
        bowling_adj=-5, absence_batting_adj=-7, absence_bowling_adj=4, absence_prob_adj=-0.05,
        teams=["Essex"], flags=["DUAL_THREAT", "BLAST_SPECIALIST"],
        notes="Essex top-order + leg-spin. Consistent county T20 batter SR 136. Wicket-taking option.",
    ),
    "simon_harmer": Player(
        "simon_harmer", "Simon Harmer", "South Africa", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=4, batting_sr_trigger=115, batting_cut_no_sr=132, over_trigger=14,
        bowling_adj=-7, absence_batting_adj=-3, absence_bowling_adj=6, absence_prob_adj=-0.04,
        teams=["Essex", "South Africa"], flags=["DUAL_THREAT"],
        notes="Essex SA captain off-spin. Elite wicket-taker in county conditions. Economy ~8.",
    ),
    "luc_benkenstein": Player(
        "luc_benkenstein", "Luc Benkenstein", "England", "TOP_ORDER", "T2",
        t20_sr=126, batting_adj=5, batting_sr_trigger=124, batting_cut_no_sr=140, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Essex"], flags=[],
        notes="Essex county batter.",
    ),
    "noah_thain": Player(
        "noah_thain", "Noah Thain", "England", "TOP_ORDER", "T2",
        t20_sr=120, batting_adj=4, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Essex"], flags=[],
        notes="Essex county batter.",
    ),
    "simon_fernandes": Player(
        "simon_fernandes", "Simon Fernandes", "England", "TOP_ORDER", "T2",
        t20_sr=118, batting_adj=4, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Essex"], flags=[],
        notes="Essex county batter.",
    ),
    "shane_snater": Player(
        "shane_snater", "Shane Snater", "Netherlands", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Essex", "Netherlands"], flags=[],
        notes="Essex Netherlands pace. County T20 regular. Economy ~9.",
    ),
    "zaman_akhter": Player(
        "zaman_akhter", "Zaman Akhter", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Essex"], flags=[],
        notes="Essex seamer in T20 Blast 2026. Previously Gloucestershire — moved to Essex.",
    ),
    "charlie_bennett": Player(
        "charlie_bennett", "Charlie Bennett", "England", "ALL_ROUNDER", "T2",
        t20_sr=115, batting_adj=3, batting_sr_trigger=115, batting_cut_no_sr=132, over_trigger=14,
        bowling_adj=-4, absence_batting_adj=-2, absence_bowling_adj=3, absence_prob_adj=-0.01,
        teams=["Essex"], flags=[],
        notes="Essex county all-rounder.",
    ),
    "charlie_allison": Player(
        "charlie_allison", "Charlie Allison", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Essex"], flags=[],
        notes="Essex right-arm pace bowler. Young county seamer, T20 Blast regular. Economy ~9.5.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # SUSSEX  (additional domestic — Jofra Archer NOT in 2026 squad)
    # ══════════════════════════════════════════════════════════════════════════
    "jack_leaning": Player(
        "jack_leaning", "Jack Leaning", "England", "TOP_ORDER", "T2",
        t20_sr=130, batting_adj=7, batting_sr_trigger=128, batting_cut_no_sr=145, over_trigger=9,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Sussex"], flags=["BLAST_SPECIALIST"],
        notes="Sussex experienced top-order. County T20 performer. Useful middle-order anchor.",
    ),
    "danny_lamb": Player(
        "danny_lamb", "Danny Lamb", "England", "ALL_ROUNDER", "T2",
        t20_sr=120, batting_adj=4, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=13,
        bowling_adj=-4, absence_batting_adj=-3, absence_bowling_adj=3, absence_prob_adj=-0.02,
        teams=["Sussex"], flags=[],
        notes="Sussex seam all-rounder.",
    ),
    "danny_briggs": Player(
        "danny_briggs", "Danny Briggs", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-6, absence_batting_adj=0, absence_bowling_adj=5, absence_prob_adj=0.04,
        teams=["Sussex", "England"], flags=[],
        notes="Sussex England slow left-arm. Experienced county T20 spinner. Economy ~8.5.",
    ),
    "henry_crocombe": Player(
        "henry_crocombe", "Henry Crocombe", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Sussex"], flags=[],
        notes="Sussex seam. Economy ~9.",
    ),
    "brad_currie": Player(
        "brad_currie", "Brad Currie", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Sussex"], flags=[],
        notes="Sussex seamer.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # GLOUCESTERSHIRE  (domestic XI — Green/Murphy NOT in squad; de Lange IS)
    # ══════════════════════════════════════════════════════════════════════════
    "miles_hammond": Player(
        "miles_hammond", "Miles Hammond", "England", "OPENER", "T2",
        t20_sr=130, batting_adj=7, batting_sr_trigger=146, batting_cut_no_sr=145, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Gloucestershire"], flags=["BLAST_SPECIALIST"],
        notes="Gloucestershire left-hand opener. County T20 regular. Powerplay anchor.",
    ),
    "ben_charlesworth": Player(
        "ben_charlesworth", "Ben Charlesworth", "England", "TOP_ORDER", "T2",
        t20_sr=126, batting_adj=5, batting_sr_trigger=124, batting_cut_no_sr=140, over_trigger=9,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Gloucestershire"], flags=[],
        notes="Gloucestershire county batter.",
    ),
    "jack_taylor": Player(
        "jack_taylor", "Jack Taylor", "England", "ALL_ROUNDER", "T2",
        t20_sr=128, batting_adj=6, batting_sr_trigger=126, batting_cut_no_sr=142, over_trigger=11,
        bowling_adj=-4, absence_batting_adj=-5, absence_bowling_adj=3, absence_prob_adj=-0.03,
        teams=["Gloucestershire"], flags=["BLAST_SPECIALIST", "DUAL_THREAT"],
        notes="Gloucestershire captain all-rounder. County T20 stalwart. Useful overs + middle-order bat.",
    ),
    "james_bracey": Player(
        "james_bracey", "James Bracey", "England", "WK_BATTER", "KEEPER",
        t20_sr=122, batting_adj=5, batting_sr_trigger=151, batting_cut_no_sr=138, over_trigger=11,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Gloucestershire", "England"], flags=[],
        notes="Gloucestershire WK-batter. County T20 performer.",
    ),
    "marchant_de_lange": Player(
        "marchant_de_lange", "Marchant de Lange", "South Africa", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.05,
        teams=["Gloucestershire", "South Africa"], flags=[],
        notes="Gloucestershire SA express pace. 90+mph. Genuine wicket-taker. Economy ~8.5 county.",
    ),
    "kamran_dhariwal": Player(
        "kamran_dhariwal", "Kamran Dhariwal", "England", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=4, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=13,
        bowling_adj=-4, absence_batting_adj=-3, absence_bowling_adj=3, absence_prob_adj=-0.02,
        teams=["Gloucestershire"], flags=[],
        notes="Gloucestershire seam all-rounder.",
    ),
    "oliver_price": Player(
        "oliver_price", "Oliver Price", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Gloucestershire"], flags=[],
        notes="Gloucestershire left-arm spin.",
    ),
    "matthew_taylor_glos": Player(
        "matthew_taylor_glos", "Matthew Taylor", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Gloucestershire"], flags=[],
        notes="Gloucestershire seamer.",
    ),
    "craig_miles": Player(
        "craig_miles", "Craig Miles", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Gloucestershire"], flags=[],
        notes="Gloucestershire seamer.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # WARWICKSHIRE  (domestic XI — Bethell/Latham NOT in squad)
    # ══════════════════════════════════════════════════════════════════════════
    "alex_davies": Player(
        "alex_davies", "Alex Davies", "England", "OPENER", "T1_POWER",
        t20_sr=145, batting_adj=12, batting_sr_trigger=142, batting_cut_no_sr=158, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["Warwickshire"], flags=["BLAST_SPECIALIST"],
        notes="Warwickshire WK-opener. Aggressive county T20 batter. SR 145. Key powerplay threat.",
    ),
    "sam_hain": Player(
        "sam_hain", "Sam Hain", "England", "TOP_ORDER", "T2",
        t20_sr=135, batting_adj=9, batting_sr_trigger=132, batting_cut_no_sr=148, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-7, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["Warwickshire"], flags=["BLAST_SPECIALIST"],
        notes="Warwickshire county top-order. Consistent county T20 performer. SR 135.",
    ),
    "robert_yates": Player(
        "robert_yates", "Robert Yates", "England", "OPENER", "T2",
        t20_sr=126, batting_adj=6, batting_sr_trigger=124, batting_cut_no_sr=140, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Warwickshire"], flags=[],
        notes="Warwickshire opener. Left-hand. County T20 regular.",
    ),
    "ed_barnard": Player(
        "ed_barnard", "Ed Barnard", "England", "ALL_ROUNDER", "T2",
        t20_sr=122, batting_adj=5, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=12,
        bowling_adj=-5, absence_batting_adj=-4, absence_bowling_adj=4, absence_prob_adj=-0.03,
        teams=["Warwickshire"], flags=["DUAL_THREAT"],
        notes="Warwickshire captain seam all-rounder. Tight economy + lower-order hitting.",
    ),
    "jordan_thompson": Player(
        "jordan_thompson", "Jordan Thompson", "England", "ALL_ROUNDER", "T2",
        t20_sr=120, batting_adj=4, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=13,
        bowling_adj=-5, absence_batting_adj=-3, absence_bowling_adj=4, absence_prob_adj=-0.02,
        teams=["Yorkshire"], flags=[],
        notes="Yorkshire seam all-rounder.",
    ),
    "vaansh_jani": Player(
        "vaansh_jani", "Vaansh Jani", "England", "TOP_ORDER", "T2",
        t20_sr=118, batting_adj=4, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Warwickshire"], flags=[],
        notes="Warwickshire county batter.",
    ),
    "usman_tariq": Player(
        "usman_tariq", "Usman Tariq", "England", "TOP_ORDER", "T2",
        t20_sr=115, batting_adj=3, batting_sr_trigger=47, batting_cut_no_sr=132, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Warwickshire"], flags=[],
        notes="Warwickshire county batter.",
    ),
    "oliver_hannon_dalby": Player(
        "oliver_hannon_dalby", "Oliver Hannon-Dalby", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Warwickshire"], flags=[],
        notes="Warwickshire seamer. Death bowling option.",
    ),
    "dan_mousley": Player(
        "dan_mousley", "Dan Mousley", "England", "MIDDLE_ORDER", "T2",
        t20_sr=128, batting_adj=6, batting_sr_trigger=126, batting_cut_no_sr=142, over_trigger=13,
        bowling_adj=-4, absence_batting_adj=-5, absence_bowling_adj=3, absence_prob_adj=-0.03,
        teams=["Warwickshire", "England"], flags=["DUAL_THREAT"],
        notes="Warwickshire #6 (confirmed May 22). Left-arm spin all-rounder. England Lions. SR 128+.",
    ),
    "zen_malik": Player(
        "zen_malik", "Zen Malik", "England", "OPENER", "T2",
        t20_sr=148, batting_adj=6, batting_sr_trigger=140, batting_cut_no_sr=158, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Warwickshire"], flags=[],
        notes="Warwickshire opener. Attacking T20 batter. SR ~148 in county cricket.",
    ),
    "kai_smith": Player(
        "kai_smith", "Kai Smith", "England", "MIDDLE_ORDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=132, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Warwickshire"], flags=["KEEPER"],
        notes="Warwickshire wicket-keeper batter.",
    ),
    "tazeem_chaudry_ali": Player(
        "tazeem_chaudry_ali", "Tazeem Chaudry Ali", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.01,
        teams=["Warwickshire"], flags=[],
        notes="Warwickshire spinner.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # LEICESTERSHIRE  (domestic XI — Handscomb/Rehan NOT in squad)
    # ══════════════════════════════════════════════════════════════════════════
    "stephen_eskinazi": Player(
        "stephen_eskinazi", "Stephen Eskinazi", "Australia", "OPENER", "T2",
        t20_sr=132, batting_adj=8, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-6, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["Leicestershire", "Australia"], flags=["BLAST_SPECIALIST"],
        notes="Leicestershire Australia opener. Ex-Middlesex county T20 stalwart. SR 132.",
    ),
    "rishi_patel": Player(
        "rishi_patel", "Rishi Patel", "England", "TOP_ORDER", "T2",
        t20_sr=126, batting_adj=6, batting_sr_trigger=124, batting_cut_no_sr=140, over_trigger=9,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Leicestershire"], flags=[],
        notes="Leicestershire county batter.",
    ),
    "nick_kelly": Player(
        "nick_kelly", "Nick Kelly", "England", "OPENER", "T2",
        t20_sr=124, batting_adj=5, batting_sr_trigger=122, batting_cut_no_sr=140, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Leicestershire"], flags=[],
        notes="Leicestershire county opener.",
    ),
    "soloman_budinger": Player(
        "soloman_budinger", "Soloman Budinger", "England", "TOP_ORDER", "T2",
        t20_sr=120, batting_adj=4, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Leicestershire"], flags=[],
        notes="Leicestershire county batter.",
    ),
    "ben_cox": Player(
        "ben_cox", "Ben Cox", "England", "WK_BATTER", "KEEPER",
        t20_sr=122, batting_adj=4, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Leicestershire"], flags=[],
        notes="Leicestershire WK-batter.",
    ),
    "liam_trevaskis": Player(
        "liam_trevaskis", "Liam Trevaskis", "England", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=4, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=13,
        bowling_adj=-5, absence_batting_adj=-3, absence_bowling_adj=4, absence_prob_adj=-0.02,
        teams=["Leicestershire"], flags=[],
        notes="Leicestershire left-arm spin all-rounder.",
    ),
    "ben_green_leics": Player(
        "ben_green_leics", "Ben Green", "England", "ALL_ROUNDER", "T2",
        t20_sr=120, batting_adj=4, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=13,
        bowling_adj=-4, absence_batting_adj=-3, absence_bowling_adj=3, absence_prob_adj=-0.02,
        teams=["Leicestershire"], flags=[],
        notes="Leicestershire captain all-rounder.",
    ),
    "ian_holland": Player(
        "ian_holland", "Ian Holland", "USA", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=5, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=13,
        bowling_adj=-7, absence_batting_adj=-4, absence_bowling_adj=5, absence_prob_adj=-0.03,
        teams=["Hampshire", "USA"], flags=["DUAL_THREAT"],
        notes="Hampshire USA-born all-rounder. Right-arm medium-fast + "
              "useful lower-order bat. Economy ~8.5. T20 Blast regular.",
    ),
    "alex_green": Player(
        "alex_green", "Alex Green", "Australia", "ALL_ROUNDER", "T2",
        t20_sr=128, batting_adj=6, batting_sr_trigger=125, batting_cut_no_sr=140, over_trigger=13,
        bowling_adj=-7, absence_batting_adj=-5, absence_bowling_adj=5, absence_prob_adj=-0.03,
        teams=["Leicestershire", "Australia"], flags=["DUAL_THREAT"],
        notes="Leicestershire Australia all-rounder. Left-arm orthodox spin + aggressive middle-order bat. "
              "Queensland/Perth Scorchers BBL. Economy ~8. SR ~128.",
    ),
    "ben_mike": Player(
        "ben_mike", "Ben Mike", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Leicestershire"], flags=[],
        notes="Leicestershire pace. Economy ~9.",
    ),
    "josh_davey": Player(
        "josh_davey", "Josh Davey", "Scotland", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Somerset", "Scotland"], flags=[],
        notes="Somerset Scotland seamer. County T20 regular.",
    ),
    "josh_hull": Player(
        "josh_hull", "Josh Hull", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Leicestershire", "England"], flags=[],
        notes="Leicestershire England left-arm pace. Young prospect.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # ADDITIONAL OVERSEAS / IMPACT PLAYERS — from full Excel squad audit
    # ══════════════════════════════════════════════════════════════════════════

    # ── GLAMORGAN additional overseas ──────────────────────────────────────
    "asitha_fernando": Player(
        "asitha_fernando", "Asitha Fernando", "Sri Lanka", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.05,
        teams=["Glamorgan", "Sri Lanka"], flags=[],
        notes="Glamorgan SL express pace. 90+mph. Powerplay wicket threat.",
    ),
    "matt_kuhnemann": Player(
        "matt_kuhnemann", "Matt Kuhnemann", "Australia", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-7, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.04,
        teams=["Glamorgan", "Australia"], flags=[],
        notes="Glamorgan Australia left-arm spin. Economy ~8. Middle-overs control.",
    ),
    "sam_northeast": Player(
        "sam_northeast", "Sam Northeast", "England", "TOP_ORDER", "T2",
        t20_sr=138, batting_adj=8, batting_sr_trigger=136, batting_cut_no_sr=150, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-6, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["Glamorgan"], flags=["BLAST_SPECIALIST"],
        notes="Glamorgan top-order. Experienced county T20 batter. SR 138.",
    ),

    # ── WORCESTERSHIRE additional overseas ────────────────────────────────
    "ben_dwarshuis": Player(
        "ben_dwarshuis", "Ben Dwarshuis", "Netherlands", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.05,
        teams=["Worcestershire", "Netherlands"], flags=["SWING_BOWLER"],
        notes="Worcestershire Dutch left-arm pace. BBL franchise experience. Economy ~8.",
    ),
    "henry_nicholls": Player(
        "henry_nicholls", "Henry Nicholls", "New Zealand", "TOP_ORDER", "T2",
        t20_sr=128, batting_adj=6, batting_sr_trigger=126, batting_cut_no_sr=142, over_trigger=9,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Worcestershire", "New Zealand"], flags=[],
        notes="Worcestershire NZ batter. Experienced international. Solid county T20 performer.",
    ),
    "khurram_shahzad": Player(
        "khurram_shahzad", "Khurram Shahzad", "Pakistan", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-7, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.04,
        teams=["Worcestershire", "Pakistan"], flags=[],
        notes="Worcestershire Pakistan pace. IPL franchise experience. Economy ~8.5.",
    ),
    "jake_libby": Player(
        "jake_libby", "Jake Libby", "England", "OPENER", "T2",
        t20_sr=128, batting_adj=6, batting_sr_trigger=126, batting_cut_no_sr=142, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Worcestershire"], flags=["BLAST_SPECIALIST"],
        notes="Worcestershire opener. Ex-Notts. County T20 regular.",
    ),

    # ── NOTTINGHAMSHIRE additional overseas ───────────────────────────────
    "kyle_verreynne": Player(
        "kyle_verreynne", "Kyle Verreynne", "South Africa", "MIDDLE_ORDER", "T1_POWER",
        t20_sr=148, batting_adj=13, batting_sr_trigger=145, batting_cut_no_sr=160, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-11, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["Notts", "South Africa"], flags=[],
        notes="Notts SA WK. Batted #6 May 22 vs Yorkshire. Role corrected OPENER→MIDDLE_ORDER. SR 148+.",
    ),
    "haseeb_hameed": Player(
        "haseeb_hameed", "Haseeb Hameed", "England", "OPENER", "T2",
        t20_sr=122, batting_adj=5, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Notts", "England"], flags=[],
        notes="Notts England opener. Solid county top-order. Anchor role.",
    ),

    # ── SOMERSET additional overseas ──────────────────────────────────────
    "matt_henry": Player(
        "matt_henry", "Matt Henry", "New Zealand", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-9, absence_batting_adj=0, absence_bowling_adj=8, absence_prob_adj=0.06,
        teams=["Somerset", "New Zealand"], flags=["SWING_BOWLER", "POWERPLAY_SPECIALIST"],
        notes="Somerset NZ pace. Elite swing bowler. Economy ~8. Powerplay wicket machine.",
    ),
    "riley_meredith": Player(
        "riley_meredith", "Riley Meredith", "Australia", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.05,
        teams=["Somerset", "Australia"], flags=[],
        notes="Somerset Australia express pace. 90+mph. BBL wicket-taker.",
    ),
    "tom_kohler_cadmore": Player(
        "tom_kohler_cadmore", "Tom Kohler-Cadmore", "England", "TOP_ORDER", "T2",
        t20_sr=138, batting_adj=9, batting_sr_trigger=136, batting_cut_no_sr=150, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-7, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["Somerset"], flags=["BLAST_SPECIALIST"],
        notes="Somerset top-order. Consistent county T20 batter. SR 138. Reliable 30-50 scorer.",
    ),
    "shoaib_bashir": Player(
        "shoaib_bashir", "Shoaib Bashir", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-6, absence_batting_adj=0, absence_bowling_adj=5, absence_prob_adj=0.04,
        teams=["Somerset", "England"], flags=[],
        notes="Somerset England off-spin. Rising star. Economy ~8.5 T20.",
    ),

    # ── DURHAM additional overseas ────────────────────────────────────────
    "neil_wagner": Player(
        "neil_wagner", "Neil Wagner", "New Zealand", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-7, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.04,
        teams=["Durham", "New Zealand"], flags=[],
        notes="Durham NZ left-arm pace. Aggressive bouncer threat. Economy ~9 county T20.",
    ),
    "scott_borthwick": Player(
        "scott_borthwick", "Scott Borthwick", "England", "TOP_ORDER", "T2",
        t20_sr=128, batting_adj=6, batting_sr_trigger=126, batting_cut_no_sr=142, over_trigger=9,
        bowling_adj=-4, absence_batting_adj=-5, absence_bowling_adj=3, absence_prob_adj=-0.03,
        teams=["Durham"], flags=["BLAST_SPECIALIST"],
        notes="Durham experienced top-order. Leg-spin part-timer. County T20 stalwart.",
    ),

    # ── LANCASHIRE additional ─────────────────────────────────────────────
    "marcus_harris": Player(
        "marcus_harris", "Marcus Harris", "Australia", "OPENER", "T2",
        t20_sr=130, batting_adj=7, batting_sr_trigger=128, batting_cut_no_sr=145, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Lancashire", "Australia"], flags=[],
        notes="Lancashire Australia opener. BBL + Test experience. Left-hand solid county T20 starter.",
    ),
    "rocky_flintoff": Player(
        "rocky_flintoff", "Rocky Flintoff", "England", "TOP_ORDER", "T2",
        t20_sr=130, batting_adj=6, batting_sr_trigger=128, batting_cut_no_sr=145, over_trigger=9,
        bowling_adj=-4, absence_batting_adj=-5, absence_bowling_adj=3, absence_prob_adj=-0.03,
        teams=["Lancashire"], flags=[],
        notes="Lancashire Ben Flintoff's son. Pace all-rounder. Emerging county talent.",
    ),
    "george_balderson": Player(
        "george_balderson", "George Balderson", "England", "ALL_ROUNDER", "T2",
        t20_sr=122, batting_adj=5, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=13,
        bowling_adj=-5, absence_batting_adj=-4, absence_bowling_adj=4, absence_prob_adj=-0.03,
        teams=["Lancashire"], flags=[],
        notes="Lancashire seam all-rounder. Right-arm medium + useful lower-order hitting. County T20 regular. Economy ~8.5.",
    ),
    "harry_singh": Player(
        "harry_singh", "Harry Singh", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Lancashire"], flags=[],
        notes="Lancashire off-spin bowler. County T20 regular. Economy ~9. Middle-overs wicket option.",
    ),
    "thomas_aspinwall": Player(
        "thomas_aspinwall", "Thomas Aspinwall", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Lancashire"], flags=[],
        notes="Lancashire young right-arm seam bowler. Emerging county pace. Economy ~9.5.",
    ),

    # ── ESSEX additional overseas ─────────────────────────────────────────
    "dean_elgar": Player(
        "dean_elgar", "Dean Elgar", "South Africa", "OPENER", "T2",
        t20_sr=128, batting_adj=7, batting_sr_trigger=126, batting_cut_no_sr=142, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Essex", "South Africa"], flags=[],
        notes="Essex SA opener. Former Proteas Test captain. Gritty left-hand opener.",
    ),
    "jordan_cox": Player(
        "jordan_cox", "Jordan Cox", "England", "TOP_ORDER", "T2",
        t20_sr=135, batting_adj=8, batting_sr_trigger=132, batting_cut_no_sr=148, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-6, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["Essex"], flags=["BLAST_SPECIALIST"],
        notes="Essex WK-batter. Young explosive county performer. SR 135. Future England star.",
    ),
    "tom_westley": Player(
        "tom_westley", "Tom Westley", "England", "OPENER", "T2",
        t20_sr=126, batting_adj=6, batting_sr_trigger=124, batting_cut_no_sr=140, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Essex"], flags=["BLAST_SPECIALIST"],
        notes="Essex opener. Experienced county T20 batter.",
    ),

    # ── KENT additional ───────────────────────────────────────────────────
    "wes_agar": Player(
        "wes_agar", "Wes Agar", "Australia", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-7, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.04,
        teams=["Kent", "Australia"], flags=[],
        notes="Kent Australia pace. BBL franchise regular. Economy ~8.5, swing + yorkers.",
    ),
    "marcus_o_riordan": Player(
        "marcus_o_riordan", "Marcus O'Riordan", "Ireland", "ALL_ROUNDER", "T2",
        t20_sr=122, batting_adj=5, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=12,
        bowling_adj=-5, absence_batting_adj=-4, absence_bowling_adj=4, absence_prob_adj=-0.03,
        teams=["Kent", "Ireland"], flags=["DUAL_THREAT"],
        notes="Kent Ireland all-rounder. Off-spin + hard-hitting lower order.",
    ),
    "grant_stewart": Player(
        "grant_stewart", "Grant Stewart", "England", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=4, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=13,
        bowling_adj=-5, absence_batting_adj=-3, absence_bowling_adj=4, absence_prob_adj=-0.02,
        teams=["Kent"], flags=[],
        notes="Kent seam all-rounder. County T20 regular.",
    ),
    "dian_forrester": Player(
        "dian_forrester", "Dian Forrester", "West Indies", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.05,
        teams=["Kent", "West Indies"], flags=[],
        notes="Kent WI overseas pace. 3-25 T20B debut vs Sussex — genuine threat. Upgraded from -6 on verified 2026 data.",
    ),

    # ── NORTHANTS additional overseas ─────────────────────────────────────
    "ravi_bopara": Player(
        "ravi_bopara", "Ravi Bopara", "England", "MIDDLE_ORDER", "T2",
        t20_sr=135, batting_adj=8, batting_sr_trigger=132, batting_cut_no_sr=148, over_trigger=11,
        bowling_adj=-5, absence_batting_adj=-6, absence_bowling_adj=4, absence_prob_adj=-0.04,
        teams=["Northamptonshire"], flags=["DUAL_THREAT", "BLAST_SPECIALIST"],
        notes="Northants experienced all-rounder. County T20 legend. Death-overs specialist + legspin.",
    ),
    "matthew_breetzke": Player(
        "matthew_breetzke", "Matthew Breetzke", "South Africa", "OPENER", "T2",
        t20_sr=130, batting_adj=7, batting_sr_trigger=128, batting_cut_no_sr=145, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Northamptonshire", "South Africa"], flags=[],
        notes="Northants SA WK-opener. Franchise cricket experience. Powerplay threat.",
    ),

    # ── MIDDLESEX additional ──────────────────────────────────────────────
    "sam_robson": Player(
        "sam_robson", "Sam Robson", "England", "OPENER", "T2",
        t20_sr=128, batting_adj=6, batting_sr_trigger=126, batting_cut_no_sr=142, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Middlesex"], flags=["BLAST_SPECIALIST"],
        notes="Middlesex experienced opener. County T20 regular. Left-hand anchor.",
    ),
    "toby_roland_jones": Player(
        "toby_roland_jones", "Toby Roland-Jones", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-6, absence_batting_adj=0, absence_bowling_adj=5, absence_prob_adj=0.04,
        teams=["Middlesex", "England"], flags=["SWING_BOWLER"],
        notes="Middlesex England seamer. Death-bowling specialist. Economy ~9 county T20.",
    ),

    # ── YORKSHIRE additional overseas ─────────────────────────────────────
    "abdullah_shafique": Player(
        "abdullah_shafique", "Abdullah Shafique", "Pakistan", "OPENER", "T2",
        t20_sr=130, batting_adj=9, batting_sr_trigger=157, batting_cut_no_sr=145, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Yorkshire", "Pakistan"], flags=[],
        notes="Yorkshire Pakistan opener. T20I regular. Left-hand aggressive starter.",
    ),
    "will_sutherland": Player(
        "will_sutherland", "Will Sutherland", "Australia", "ALL_ROUNDER", "T2",
        t20_sr=122, batting_adj=5, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=12,
        bowling_adj=-6, absence_batting_adj=-4, absence_bowling_adj=5, absence_prob_adj=-0.03,
        teams=["Yorkshire", "Australia"], flags=["DUAL_THREAT"],
        notes="Yorkshire Australia pace all-rounder. BBL experience. Death bowling + useful bat.",
    ),

    # ── GLOUCESTERSHIRE additional overseas ───────────────────────────────
    "cameron_bancroft": Player(
        "cameron_bancroft", "Cameron Bancroft", "Australia", "OPENER", "T2",
        t20_sr=126, batting_adj=6, batting_sr_trigger=124, batting_cut_no_sr=140, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Gloucestershire", "Australia"], flags=[],
        notes="Gloucestershire Australia WK-opener. Test experience. Solid county T20 starter.",
    ),

    # ── NOTTS additional (confirmed signings) ─────────────────────────────
    "george_linde": Player(
        "george_linde", "George Linde", "South Africa", "ALL_ROUNDER", "T2",
        t20_sr=122, batting_adj=6, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=13,
        bowling_adj=-7, absence_batting_adj=-4, absence_bowling_adj=6, absence_prob_adj=-0.04,
        teams=["Notts", "South Africa"], flags=["DUAL_THREAT"],
        notes="Notts SA left-arm spin all-rounder. IPL franchise. Smart variation + useful lower-order bat.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# IPL 2026 — additional squad players (MI / RR / KKR / DC + wider squads)
# ─────────────────────────────────────────────────────────────────────────────
IPL_2026_PLAYERS = {
    # ── Suryakumar Yadav alias (squad JSON spells name with space) ─────────
    "surya_kumar_yadav": Player(
        "surya_kumar_yadav", "Surya Kumar Yadav", "India", "MIDDLE_ORDER", "T1_EXPLOSIVE",
        t20_sr=187, batting_adj=22, batting_sr_trigger=170, batting_cut_no_sr=170, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-22, absence_bowling_adj=0, absence_prob_adj=-0.18,
        teams=["MI", "India"], flags=["BIMODAL", "360_PLAYER"],
        notes="Alias key for suryakumar_yadav (squad JSON spells with space). Same player — MI India. SR 187. World #1 T20I batter 2024-25.",
    ),

    # ── MI — additional squad ───────────────────────────────────────────────
    "ryan_rickelton": Player(
        "ryan_rickelton", "Ryan Rickelton", "South Africa", "OPENER", "T2",
        t20_sr=142, batting_adj=10, batting_sr_trigger=140, batting_cut_no_sr=155, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["MI", "South Africa"], flags=["WK_BATTER"],
        notes="SA WK-opener. Solid IPL debut season. Anchors MI powerplay.",
    ),
    "robin_minz": Player(
        "robin_minz", "Robin Minz", "India", "MIDDLE_ORDER", "T2",
        t20_sr=128, batting_adj=4, batting_sr_trigger=130, batting_cut_no_sr=145, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["MI"], flags=["WK_BATTER"],
        notes="Young domestic WK. Impact mostly with gloves. Low projection impact.",
    ),
    "naman_dhir": Player(
        "naman_dhir", "Naman Dhir", "India", "FINISHER", "T2",
        t20_sr=138, batting_adj=6, batting_sr_trigger=135, batting_cut_no_sr=150, over_trigger=15,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["MI"], flags=[],
        notes="Useful lower-order hitter. Bats 6-7 for MI. Can accelerate in death.",
    ),
    "keshav_maharaj": Player(
        "keshav_maharaj", "Keshav Maharaj", "South Africa", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-10, absence_batting_adj=0, absence_bowling_adj=8, absence_prob_adj=0.07,
        teams=["MI", "South Africa"], flags=["SPIN_SPECIALIST"],
        notes="SA left-arm spinner. Economy ~7.8 T20I. Takes important middle-overs wickets.",
    ),
    "corbin_bosch": Player(
        "corbin_bosch", "Corbin Bosch", "South Africa", "ALL_ROUNDER", "T2",
        t20_sr=130, batting_adj=5, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=15,
        bowling_adj=-8, absence_batting_adj=-3, absence_bowling_adj=6, absence_prob_adj=-0.04,
        teams=["MI", "South Africa"], flags=["DUAL_THREAT"],
        notes="SA allrounder. Seam options + useful lower bat. Solid T20 package.",
    ),
    "raj_bawa": Player(
        "raj_bawa", "Raj Bawa", "India", "ALL_ROUNDER", "T2",
        t20_sr=125, batting_adj=4, batting_sr_trigger=128, batting_cut_no_sr=145, over_trigger=15,
        bowling_adj=-5, absence_batting_adj=-2, absence_bowling_adj=4, absence_prob_adj=-0.02,
        teams=["MI"], flags=[],
        notes="Young Indian allrounder. Seam + lower-order bat. U19 WC standout.",
    ),
    "deepak_chahar": Player(
        "deepak_chahar", "Deepak Chahar", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-12, absence_batting_adj=0, absence_bowling_adj=10, absence_prob_adj=0.08,
        teams=["MI", "India"], flags=["SWING_BOWLER", "POWERPLAY_SPECIALIST"],
        notes="Swing in heavy conditions. Economy 7.5-8.5. Powerplay wickets critical.",
    ),
    "ashwani_kumar": Player(
        "ashwani_kumar", "Ashwani Kumar", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-6, absence_batting_adj=0, absence_bowling_adj=5, absence_prob_adj=0.03,
        teams=["MI"], flags=[],
        notes="Domestic fast bowler. Raw pace, still developing IPL craft.",
    ),
    "raghu_sharma": Player(
        "raghu_sharma", "Raghu Sharma", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-6, absence_batting_adj=0, absence_bowling_adj=5, absence_prob_adj=0.03,
        teams=["MI"], flags=["SPIN_SPECIALIST"],
        notes="Domestic spinner. Economy ~8 in IPL cameos. Back-up role.",
    ),
    "allah_ghazanfar": Player(
        "allah_ghazanfar", "Allah Ghazanfar", "Afghanistan", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-13, absence_batting_adj=0, absence_bowling_adj=10, absence_prob_adj=0.09,
        teams=["MI", "Afghanistan"], flags=["MYSTERY_SPIN", "WICKET_CLUSTER"],
        notes="Afghan mystery spinner. Stump-to-stump line. Economy 7.5. Clusters wickets.",
    ),
    "mayank_markande": Player(
        "mayank_markande", "Mayank Markande", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.05,
        teams=["MI", "India"], flags=["MYSTERY_SPIN"],
        notes="Leg-spin/googly combo. Wicket-taking option in middle overs.",
    ),
    "sherfane_rutherford": Player(
        "sherfane_rutherford", "Sherfane Rutherford", "West Indies", "FINISHER", "T2",
        t20_sr=145, batting_adj=10, batting_sr_trigger=145, batting_cut_no_sr=160, over_trigger=16,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["MI", "CPL", "West Indies"], flags=["DEATH_FINISHER"],
        notes="WI finisher. SR 145+. Death specialist. MI 17-20 overs key weapon.",
    ),
    "krish_bhagat": Player(
        "krish_bhagat", "Krish Bhagat", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["MI"], flags=[],
        notes="Young domestic fast bowler. Squad depth.",
    ),
    "mohammad_izhar": Player(
        "mohammad_izhar", "Mohammad Izhar", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["MI"], flags=[],
        notes="Domestic spinner. Squad depth. Minimal projection impact.",
    ),
    "danish_malewar": Player(
        "danish_malewar", "Danish Malewar", "India", "TOP_ORDER", "T2",
        t20_sr=122, batting_adj=3, batting_sr_trigger=125, batting_cut_no_sr=140, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["MI"], flags=[],
        notes="Domestic batter. Squad depth. Unlikely to change MI projections significantly.",
    ),
    "mayank_rawat": Player(
        "mayank_rawat", "Mayank Rawat", "India", "ALL_ROUNDER", "T2",
        t20_sr=128, batting_adj=4, batting_sr_trigger=130, batting_cut_no_sr=145, over_trigger=15,
        bowling_adj=-4, absence_batting_adj=-2, absence_bowling_adj=3, absence_prob_adj=-0.02,
        teams=["MI"], flags=[],
        notes="Domestic allrounder. Squad depth.",
    ),

    # ── RR — additional squad ───────────────────────────────────────────────
    "shubham_dubey": Player(
        "shubham_dubey", "Shubham Dubey", "India", "ALL_ROUNDER", "T2",
        t20_sr=132, batting_adj=6, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=13,
        bowling_adj=-7, absence_batting_adj=-4, absence_bowling_adj=5, absence_prob_adj=-0.03,
        teams=["RR", "India"], flags=["DUAL_THREAT"],
        notes="Indian allrounder. Improved batting SR in IPL 2025. Useful spin option.",
    ),
    "lhuan_dre_pretorius": Player(
        "lhuan_dre_pretorius", "Lhuan-dre Pretorius", "South Africa", "TOP_ORDER", "T2",
        t20_sr=138, batting_adj=8, batting_sr_trigger=135, batting_cut_no_sr=152, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["RR", "South Africa"], flags=[],
        notes="SA top-order. Decent T20 hitter. Bats 3-4 for RR.",
    ),
    "dhruv_jurel": Player(
        "dhruv_jurel", "Dhruv Jurel", "India", "MIDDLE_ORDER", "T2",
        t20_sr=133, batting_adj=7, batting_sr_trigger=132, batting_cut_no_sr=150, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["RR", "India"], flags=["WK_BATTER"],
        notes="WK-batter. Strong IPL record. Plays in middle order, contributes 25-40 runs.",
    ),
    "riyan_parag": Player(
        "riyan_parag", "Riyan Parag", "India", "ALL_ROUNDER", "T2",
        t20_sr=142, batting_adj=10, batting_sr_trigger=138, batting_cut_no_sr=155, over_trigger=12,
        bowling_adj=-6, absence_batting_adj=-6, absence_bowling_adj=5, absence_prob_adj=-0.05,
        teams=["RR", "India"], flags=["DUAL_THREAT", "CAPTAIN_MATERIAL"],
        notes="RR captain 2026. Batting matured, SR 142+. Useful off-spin. Key RR asset.",
    ),
    "yudhvir_singh_charak": Player(
        "yudhvir_singh_charak", "Yudhvir Singh Charak", "India", "ALL_ROUNDER", "T2",
        t20_sr=125, batting_adj=4, batting_sr_trigger=128, batting_cut_no_sr=145, over_trigger=15,
        bowling_adj=-6, absence_batting_adj=-2, absence_bowling_adj=4, absence_prob_adj=-0.03,
        teams=["RR"], flags=[],
        notes="Young domestic allrounder. Left-arm pace. RR squad depth.",
    ),
    "tushar_deshpande": Player(
        "tushar_deshpande", "Tushar Deshpande", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.05,
        teams=["RR", "India", "Maratha Royals"], flags=["DEATH_SPECIALIST"],
        notes="RR/Maratha Royals death specialist. IPL career 54 wickets. IPL 2026 mixed form, economy 9.96. Ankle surgery Oct 2024 disrupted peak. Icon: MSC Maratha Royals (T20 Mumbai 2026). Below 2023 peak but new-ball threat at Wankhede.",
    ),
    "sandeep_sharma": Player(
        "sandeep_sharma", "Sandeep Sharma", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-10, absence_batting_adj=0, absence_bowling_adj=8, absence_prob_adj=0.06,
        teams=["RR", "India"], flags=["SWING_BOWLER", "POWERPLAY_SPECIALIST"],
        notes="Swing in powerplay. Consistent wicket-taker vs top-order. Economy ~8.",
    ),
    "kwena_maphaka": Player(
        "kwena_maphaka", "Kwena Maphaka", "South Africa", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-9, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.06,
        teams=["RR", "South Africa"], flags=["PACE_BOWLER"],
        notes="Young SA express pacer. Rapid development. Economy ~8.5 with wickets.",
    ),
    "nandre_burger": Player(
        "nandre_burger", "Nandre Burger", "South Africa", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-9, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.06,
        teams=["RR", "South Africa"], flags=["SWING_BOWLER"],
        notes="SA left-arm seamer. Swing + seam. Good powerplay record.",
    ),
    "ravindra_jadeja": Player(
        "ravindra_jadeja", "Ravindra Jadeja", "India", "ALL_ROUNDER", "T2",
        t20_sr=130, batting_adj=10, batting_sr_trigger=130, batting_cut_no_sr=150, over_trigger=14,
        bowling_adj=-12, absence_batting_adj=-5, absence_bowling_adj=10, absence_prob_adj=-0.08,
        teams=["CSK", "India"], flags=["DUAL_THREAT", "FIELD_IMPACT"],
        notes="World-class allrounder. Economy 7.5 T20I. Batting SR 130+ late. CSK IPL 2026.",
    ),
    "dasun_shanaka": Player(
        "dasun_shanaka", "Dasun Shanaka", "Sri Lanka", "ALL_ROUNDER", "T2",
        t20_sr=138, batting_adj=8, batting_sr_trigger=135, batting_cut_no_sr=155, over_trigger=14,
        bowling_adj=-7, absence_batting_adj=-4, absence_bowling_adj=5, absence_prob_adj=-0.04,
        teams=["RR", "Sri Lanka"], flags=["DUAL_THREAT"],
        notes="SL allrounder. Can score 40-60 in middle overs. Useful seam option.",
    ),
    "donovan_ferreira": Player(
        "donovan_ferreira", "Donovan Ferreira", "South Africa", "FINISHER", "T2",
        t20_sr=140, batting_adj=7, batting_sr_trigger=138, batting_cut_no_sr=155, over_trigger=15,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["RR", "South Africa"], flags=["WK_BATTER"],
        notes="SA WK-finisher. Destructive when given license. SA20 standout.",
    ),
    "ravi_bishnoi": Player(
        "ravi_bishnoi", "Ravi Bishnoi", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-12, absence_batting_adj=0, absence_bowling_adj=10, absence_prob_adj=0.09,
        teams=["RR", "India"], flags=["MYSTERY_SPIN", "WICKET_CLUSTER"],
        notes="India T20I first-choice spinner. Googly specialist. Economy 7.8-8.2. Wicket clusters.",
    ),
    "sushant_mishra": Player(
        "sushant_mishra", "Sushant Mishra", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["RR"], flags=[],
        notes="Domestic seamer. Squad depth.",
    ),
    "vignesh_puthur": Player(
        "vignesh_puthur", "Vignesh Puthur", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["RR"], flags=[],
        notes="Young domestic pacer. Squad depth.",
    ),
    "yash_raj_punja": Player(
        "yash_raj_punja", "Yash Raj Punja", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["RR"], flags=[],
        notes="Domestic spinner. Squad depth.",
    ),
    "ravi_singh": Player(
        "ravi_singh", "Ravi Singh", "India", "MIDDLE_ORDER", "T2",
        t20_sr=120, batting_adj=3, batting_sr_trigger=125, batting_cut_no_sr=140, over_trigger=99,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["RR"], flags=["WK_BATTER"],
        notes="Domestic WK. Squad depth.",
    ),
    "brijesh_sharma": Player(
        "brijesh_sharma", "Brijesh Sharma", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["RR"], flags=[],
        notes="Domestic seamer. Squad depth.",
    ),
    "aman_rao": Player(
        "aman_rao", "Aman Rao", "India", "TOP_ORDER", "T2",
        t20_sr=118, batting_adj=3, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["RR"], flags=[],
        notes="Domestic batter. Squad depth.",
    ),
    "adam_milne": Player(
        "adam_milne", "Adam Milne", "New Zealand", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-10, absence_batting_adj=0, absence_bowling_adj=8, absence_prob_adj=0.07,
        teams=["RR", "New Zealand"], flags=["PACE_BOWLER"],
        notes="Express NZ pacer. Economy 8.5 when fit. Wicket-taker in powerplay/death.",
    ),
    "kuldeep_sen": Player(
        "kuldeep_sen", "Kuldeep Sen", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.05,
        teams=["RR", "India"], flags=["PACE_BOWLER"],
        notes="Indian right-arm fast bowler. Express pace. Economy ~9 with wickets.",
    ),

    # ── KKR — additional squad ──────────────────────────────────────────────
    "ajinkya_rahane": Player(
        "ajinkya_rahane", "Ajinkya Rahane", "India", "TOP_ORDER", "T2",
        t20_sr=126, batting_adj=6, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["KKR", "India"], flags=["ANCHOR"],
        notes="Solid top-order anchor. T20 SR 126. Useful against spin on slow tracks.",
    ),
    "angkrish_raghuvanshi": Player(
        "angkrish_raghuvanshi", "Angkrish Raghuvanshi", "India", "TOP_ORDER", "T2",
        t20_sr=147, batting_adj=9, batting_sr_trigger=138, batting_cut_no_sr=155, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["KKR", "India", "SoBo Falcons"], flags=["CONFIRM_BEFORE_MATCH"],
        notes="KKR SoBo Falcons. IPL 2026: 422 runs in 13 matches, avg 42.20, SR 146.52, 5 fifties HS 82*. IPL 2025: 300 runs SR 139. CONFIRM_BEFORE_MATCH — concussion + finger injury late IPL 2026, potentially 3 months out. Verify fitness before each SoBo Falcons match.",
    ),
    "manish_pandey": Player(
        "manish_pandey", "Manish Pandey", "India", "MIDDLE_ORDER", "T2",
        t20_sr=128, batting_adj=6, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["KKR", "India"], flags=["ANCHOR"],
        notes="Experienced middle-order. Consistent accumulator. SR 128 T20.",
    ),
    "anukul_roy": Player(
        "anukul_roy", "Anukul Roy", "India", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=4, batting_sr_trigger=120, batting_cut_no_sr=140, over_trigger=99,
        bowling_adj=-7, absence_batting_adj=-2, absence_bowling_adj=5, absence_prob_adj=-0.03,
        teams=["KKR", "India"], flags=["SPIN_SPECIALIST"],
        notes="Left-arm spin allrounder. Economy ~8. Useful middle-overs.",
    ),
    "ramandeep_singh": Player(
        "ramandeep_singh", "Ramandeep Singh", "India", "FINISHER", "T2",
        t20_sr=146, batting_adj=10, batting_sr_trigger=136, batting_cut_no_sr=162, over_trigger=16,
        bowling_adj=0, absence_batting_adj=-6, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["KKR", "India"], flags=["DEATH_FINISHER"],
        notes="KKR death hitter. SR 146 in IPL. Key at 16-20 overs.",
    ),
    "vaibhav_arora": Player(
        "vaibhav_arora", "Vaibhav Arora", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.05,
        teams=["KKR", "India"], flags=["SWING_BOWLER"],
        notes="KKR right-arm seamer. Powerplay wicket-taker. Economy 8.5-9.",
    ),
    "navdeep_saini": Player(
        "navdeep_saini", "Navdeep Saini", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-9, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.06,
        teams=["KKR", "India"], flags=["PACE_BOWLER"],
        notes="Express Indian pace. 140+ kmh. Economy 9-10 but wickets. Powerplay option.",
    ),
    "umran_malik": Player(
        "umran_malik", "Umran Malik", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.05,
        teams=["KKR", "India"], flags=["PACE_BOWLER"],
        notes="Raw 150+ kmh pace. High economy but batters wary. Wicket potential.",
    ),
    "matheesha_pathirana": Player(
        "matheesha_pathirana", "Matheesha Pathirana", "Sri Lanka", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-14, absence_batting_adj=0, absence_bowling_adj=12, absence_prob_adj=0.10,
        teams=["CSK", "Sri Lanka"], flags=["DEATH_WICKET_SPECIALIST", "YORKER_SPECIALIST"],
        notes="CSK death specialist IPL 2026. Slinging action. Economy 9 but consistent wickets. Absence = +12 runs.",
    ),
    "finn_allen": Player(
        "finn_allen", "Finn Allen", "New Zealand", "OPENER", "T1_EXPLOSIVE",
        t20_sr=168, batting_adj=18, batting_sr_trigger=225, batting_cut_no_sr=165, over_trigger=3,
        bowling_adj=0, absence_batting_adj=-15, absence_bowling_adj=0, absence_prob_adj=-0.12,
        teams=["KKR", "New Zealand"], flags=["BIMODAL", "POWER_HITTER"],
        notes="NZ explosive opener. SR 168+ T20I. Bimodal — 50 in 20 balls or cheap.",
    ),
    "tejasvi_singh": Player(
        "tejasvi_singh", "Tejasvi Singh", "India", "MIDDLE_ORDER", "T2",
        t20_sr=122, batting_adj=3, batting_sr_trigger=125, batting_cut_no_sr=142, over_trigger=99,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["KKR"], flags=["WK_BATTER"],
        notes="Domestic WK. Squad depth.",
    ),
    "prashant_solanki": Player(
        "prashant_solanki", "Prashant Solanki", "India", "ALL_ROUNDER", "T2",
        t20_sr=120, batting_adj=3, batting_sr_trigger=125, batting_cut_no_sr=142, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=-2, absence_bowling_adj=4, absence_prob_adj=-0.02,
        teams=["KKR"], flags=[],
        notes="Domestic allrounder. Squad depth.",
    ),
    "kartik_tyagi": Player(
        "kartik_tyagi", "Kartik Tyagi", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-7, absence_batting_adj=0, absence_bowling_adj=5, absence_prob_adj=0.04,
        teams=["KKR", "India"], flags=[],
        notes="Indian right-arm fast-medium. Economy ~9. Squad option.",
    ),
    "rahul_tripathi": Player(
        "rahul_tripathi", "Rahul Tripathi", "India", "MIDDLE_ORDER", "T2",
        t20_sr=142, batting_adj=10, batting_sr_trigger=140, batting_cut_no_sr=158, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-7, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["KKR", "India"], flags=["DEATH_FINISHER"],
        notes="Explosive middle-order. SR 142 IPL. Can accelerate hard from over 12.",
    ),
    "sarthak_ranjan": Player(
        "sarthak_ranjan", "Sarthak Ranjan", "India", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=3, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=-2, absence_bowling_adj=3, absence_prob_adj=-0.01,
        teams=["KKR"], flags=["WK_BATTER"],
        notes="Domestic WK-allrounder. Squad depth.",
    ),
    "daksh_kamra": Player(
        "daksh_kamra", "Daksh Kamra", "India", "ALL_ROUNDER", "T2",
        t20_sr=122, batting_adj=3, batting_sr_trigger=125, batting_cut_no_sr=142, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=-2, absence_bowling_adj=4, absence_prob_adj=-0.02,
        teams=["KKR"], flags=[],
        notes="Young domestic allrounder. Squad depth.",
    ),
    "saurabh_dubey": Player(
        "saurabh_dubey", "Saurabh Dubey", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["KKR"], flags=[],
        notes="Domestic seamer. Squad depth.",
    ),
    "rachin_ravindra": Player(
        "rachin_ravindra", "Rachin Ravindra", "New Zealand", "ALL_ROUNDER", "T2",
        t20_sr=140, batting_adj=9, batting_sr_trigger=138, batting_cut_no_sr=155, over_trigger=10,
        bowling_adj=-7, absence_batting_adj=-6, absence_bowling_adj=5, absence_prob_adj=-0.05,
        teams=["CSK", "New Zealand"], flags=["DUAL_THREAT"],
        notes="CSK IPL 2026. NZ allrounder. Opener or 3. Useful left-arm spin. SR 140. T20 WC standout.",
    ),
    "blessing_muzarabani": Player(
        "blessing_muzarabani", "Blessing Muzarabani", "Zimbabwe", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-10, absence_batting_adj=0, absence_bowling_adj=8, absence_prob_adj=0.07,
        teams=["KKR", "Kent", "Zimbabwe"], flags=["PACE_BOWLER", "CONFIRM_BEFORE_MATCH"],
        notes="Zim express pacer 150+ kmh. Bounce and pace. Economy 9 but wickets. "
              "T20 Blast 2026: Kent overseas. CONFIRM_BEFORE_MATCH — concussion protocol "
              "after head injury vs Essex May 29; availability match-by-match until cleared.",
    ),

    # ── DC — additional squad ───────────────────────────────────────────────
    "karun_nair": Player(
        "karun_nair", "Karun Nair", "India", "TOP_ORDER", "T2",
        t20_sr=132, batting_adj=7, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["DC", "India"], flags=["ANCHOR"],
        notes="DC anchor. SR 132 T20. Consistent performer. Lost time to international cricket.",
    ),
    "abishek_porel": Player(
        "abishek_porel", "Abishek Porel", "India", "OPENER", "T2",
        t20_sr=138, batting_adj=7, batting_sr_trigger=136, batting_cut_no_sr=152, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["DC"], flags=["WK_BATTER"],
        notes="Young WK-opener for DC. Aggressive start. SR 138. IPL 2026 impact player.",
    ),
    "sameer_rizvi": Player(
        "sameer_rizvi", "Sameer Rizvi", "India", "TOP_ORDER", "T2",
        t20_sr=145, batting_adj=8, batting_sr_trigger=140, batting_cut_no_sr=158, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-6, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["DC"], flags=["BIMODAL"],
        notes="Young DC batter. Explosive when in form. SR 145+. Bimodal output.",
    ),
    "ashutosh_sharma": Player(
        "ashutosh_sharma", "Ashutosh Sharma", "India", "FINISHER", "T2",
        t20_sr=148, batting_adj=10, batting_sr_trigger=145, batting_cut_no_sr=165, over_trigger=15,
        bowling_adj=-4, absence_batting_adj=-6, absence_bowling_adj=3, absence_prob_adj=-0.05,
        teams=["DC", "India"], flags=["DEATH_FINISHER"],
        notes="Explosive death hitter. SR 148. Bats 6-7. Can hit 25-35 in 15 balls.",
    ),
    "vipraj_nigam": Player(
        "vipraj_nigam", "Vipraj Nigam", "India", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=3, batting_sr_trigger=122, batting_cut_no_sr=138, over_trigger=99,
        bowling_adj=-6, absence_batting_adj=-2, absence_bowling_adj=4, absence_prob_adj=-0.02,
        teams=["DC"], flags=["SPIN_SPECIALIST"],
        notes="Young off-spin allrounder. Economy ~8. Squad role.",
    ),
    "ajay_mandal": Player(
        "ajay_mandal", "Ajay Mandal", "India", "ALL_ROUNDER", "T2",
        t20_sr=115, batting_adj=3, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=-2, absence_bowling_adj=4, absence_prob_adj=-0.02,
        teams=["DC"], flags=[],
        notes="Domestic allrounder. Squad depth.",
    ),
    "tripurana_vijay": Player(
        "tripurana_vijay", "Tripurana Vijay", "India", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=3, batting_sr_trigger=122, batting_cut_no_sr=140, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=-2, absence_bowling_adj=4, absence_prob_adj=-0.02,
        teams=["DC"], flags=[],
        notes="Domestic allrounder. Squad depth.",
    ),
    "madhav_tiwari": Player(
        "madhav_tiwari", "Madhav Tiwari", "India", "ALL_ROUNDER", "T2",
        t20_sr=115, batting_adj=3, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=-2, absence_bowling_adj=4, absence_prob_adj=-0.02,
        teams=["DC"], flags=[],
        notes="Domestic allrounder. Squad depth.",
    ),
    "mitchell_starc": Player(
        "mitchell_starc", "Mitchell Starc", "Australia", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-16, absence_batting_adj=0, absence_bowling_adj=14, absence_prob_adj=0.12,
        teams=["DC", "Australia"], flags=["SWING_BOWLER", "POWERPLAY_SPECIALIST", "DEATH_SPECIALIST"],
        notes="Elite AUS left-arm. DC IPL 2026. Economy 8.5 + wickets. ABSENCE = +14 runs ceiling.",
    ),
    "t_natarajan": Player(
        "t_natarajan", "T Natarajan", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-11, absence_batting_adj=0, absence_bowling_adj=9, absence_prob_adj=0.08,
        teams=["DC", "India"], flags=["YORKER_SPECIALIST", "DEATH_SPECIALIST"],
        notes="Left-arm yorker specialist. Economy ~8. Exceptional death bowling. Over 15-20.",
    ),
    "mukesh_kumar": Player(
        "mukesh_kumar", "Mukesh Kumar", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-9, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.06,
        teams=["DC", "India"], flags=["SWING_BOWLER"],
        notes="Indian right-arm seamer. Swing + movement. Economy ~8.5. India regular.",
    ),
    "dushmantha_chameera": Player(
        "dushmantha_chameera", "Dushmantha Chameera", "Sri Lanka", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-10, absence_batting_adj=0, absence_bowling_adj=8, absence_prob_adj=0.07,
        teams=["DC", "Sri Lanka"], flags=["PACE_BOWLER"],
        notes="SL express pacer 145+ kmh. Dangerous in powerplay. Economy 9 with wickets.",
    ),
    "nitish_rana": Player(
        "nitish_rana", "Nitish Rana", "India", "MIDDLE_ORDER", "T2",
        t20_sr=134, batting_adj=8, batting_sr_trigger=132, batting_cut_no_sr=150, over_trigger=13,
        bowling_adj=-4, absence_batting_adj=-5, absence_bowling_adj=3, absence_prob_adj=-0.04,
        teams=["DC", "India"], flags=["LEFT_HANDER"],
        notes="Left-hand middle order. DC anchor. SR 134 T20. Useful against off-spin.",
    ),
    "auqib_dar": Player(
        "auqib_dar", "Auqib Dar", "India", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=3, batting_sr_trigger=122, batting_cut_no_sr=140, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=-2, absence_bowling_adj=4, absence_prob_adj=-0.02,
        teams=["DC"], flags=[],
        notes="Domestic allrounder. Squad depth.",
    ),
    "david_miller": Player(
        "david_miller", "David Miller", "South Africa", "FINISHER", "T1_POWER",
        t20_sr=147, batting_adj=15, batting_sr_trigger=145, batting_cut_no_sr=165, over_trigger=15,
        bowling_adj=0, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["GT", "South Africa"], flags=["DEATH_FINISHER", "CHASE_MASTER"],
        notes="GT elite SA finisher IPL 2026. SR 147 T20I. Match-winner in death. Set over 15 = hold YES.",
    ),
    "lungi_ngidi": Player(
        "lungi_ngidi", "Lungi Ngidi", "South Africa", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-10, absence_batting_adj=0, absence_bowling_adj=8, absence_prob_adj=0.07,
        teams=["DC", "South Africa"], flags=["PACE_BOWLER"],
        notes="SA express pacer. Inconsistent economy but elite pace. 145+ kmh.",
    ),
    "sahil_parakh": Player(
        "sahil_parakh", "Sahil Parakh", "India", "TOP_ORDER", "T2",
        t20_sr=120, batting_adj=3, batting_sr_trigger=125, batting_cut_no_sr=142, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["DC"], flags=[],
        notes="Domestic batter. Squad depth.",
    ),
    "prithvi_shaw": Player(
        "prithvi_shaw", "Prithvi Shaw", "India", "OPENER", "T1_EXPLOSIVE",
        t20_sr=162, batting_adj=18, batting_sr_trigger=155, batting_cut_no_sr=160, over_trigger=3,
        bowling_adj=0, absence_batting_adj=-15, absence_bowling_adj=0, absence_prob_adj=-0.12,
        teams=["DC", "India"], flags=["BIMODAL", "POWER_HITTER"],
        notes="Explosive DC opener. SR 162+ in T20. Bimodal — 50 in 20 balls or cheap. Powerplay supreme.",
    ),
    "kyle_jamieson": Player(
        "kyle_jamieson", "Kyle Jamieson", "New Zealand", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-10, absence_batting_adj=0, absence_bowling_adj=8, absence_prob_adj=0.07,
        teams=["DC", "New Zealand"], flags=["TALL_BOWLER"],
        notes="Tall NZ seamer 2.07m. Bounce + seam movement. Economy 8.5. Takes top-order wickets.",
    ),
    "rehan_ahmed": Player(
        "rehan_ahmed", "Rehan Ahmed", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-10, absence_batting_adj=0, absence_bowling_adj=8, absence_prob_adj=0.07,
        teams=["DC", "Leicestershire", "England"], flags=["MYSTERY_SPIN", "WICKET_CLUSTER"],
        notes="England young leg-spin sensation. Googly + flipper. Economy 8-9. Wickets in clusters. Plays DC (IPL) + Leicestershire (T20 Blast) — teams merged from duplicate entry.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# Late additions / county fringe players not in main T20 Blast block
# ─────────────────────────────────────────────────────────────────────────────
_COUNTY_FRINGE: dict[str, Player] = {
    "matthew_boyle": Player(
        "matthew_boyle", "Matthew Boyle", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.01,
        teams=["Middlesex"], flags=[],
        notes="Middlesex pace bowler, limited T20 data.",
    ),
    "joshua_de_caires": Player(
        "joshua_de_caires", "Joshua De Caires", "England", "TOP_ORDER", "T2",
        t20_sr=145, batting_adj=10, batting_sr_trigger=140, batting_cut_no_sr=160, over_trigger=8,
        bowling_adj=-4, absence_batting_adj=-8, absence_bowling_adj=3, absence_prob_adj=-0.06,
        teams=["Middlesex"], flags=["BLAST_SPECIALIST"],
        notes="Middlesex #3. 80(44) SR 182 vs Sussex May 31 2026 — Blast breakout. Also bowled 2-0-19-1. SR updated 118→145.",
    ),
    "josh_de_caires": Player(
        "joshua_de_caires", "Joshua De Caires", "England", "TOP_ORDER", "T2",
        t20_sr=145, batting_adj=10, batting_sr_trigger=140, batting_cut_no_sr=160, over_trigger=8,
        bowling_adj=-4, absence_batting_adj=-8, absence_bowling_adj=3, absence_prob_adj=-0.06,
        teams=["Middlesex"], flags=["BLAST_SPECIALIST"],
        notes="Alias for joshua_de_caires.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# IPL 2026 Playoff additions — players confirmed in RCB/GT Q1 XIs (May 26)
# Stats sourced from IPL 2025/26 and ESPNcricinfo. Added for Qualifier 1.
# ─────────────────────────────────────────────────────────────────────────────
_IPL_2026_PLAYOFF = {

    # ── RCB ──────────────────────────────────────────────────────────────────
    "venkatesh_iyer": Player(
        "venkatesh_iyer", "Venkatesh Iyer", "India", "OPENER", "T1_POWER",
        t20_sr=152, batting_adj=14, batting_sr_trigger=148, batting_cut_no_sr=162, over_trigger=6,
        bowling_adj=-5, absence_batting_adj=-12, absence_bowling_adj=4, absence_prob_adj=-0.09,
        teams=["RCB", "India"], flags=["PLAYOFF_SPECIALIST"],
        notes="RCB IPL 2026 playoffs. 50+ in each of last 4 playoff matches — elite pressure performer. "
              "T1_POWER opener/top-order. Left-arm medium-pace dual threat. SR 152+.",
    ),
    "devdutt_padikkal": Player(
        "devdutt_padikkal", "Devdutt Padikkal", "India", "TOP_ORDER", "T2",
        t20_sr=136, batting_adj=8, batting_sr_trigger=152, batting_cut_no_sr=150, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-7, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["RCB", "India"], flags=[],
        notes="RCB India top-order. Left-hander, consistent 30-50 scorer. SR 136.",
    ),
    "rajat_patidar": Player(
        "rajat_patidar", "Rajat Patidar", "India", "TOP_ORDER", "T2",
        t20_sr=142, batting_adj=24, batting_sr_trigger=176, batting_cut_no_sr=155, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-9, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["RCB", "India"], flags=["SHORT_BALL_VULNERABLE"],
        notes="RCB captain 2026. SR 142, explosive when set. Known short-ball vulnerability — "
              "GT specifically target him with bouncers through the middle.",
    ),
    "jitesh_sharma": Player(
        "jitesh_sharma", "Jitesh Sharma", "India", "WK_BATTER", "T2",
        t20_sr=145, batting_adj=8, batting_sr_trigger=150, batting_cut_no_sr=158, over_trigger=13,
        bowling_adj=0, absence_batting_adj=-6, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["RCB", "India"], flags=[],
        notes="RCB WK IPL 2026. Death finisher, SR 145. Replaced Salt behind the stumps.",
    ),
    "krunal_pandya": Player(
        "krunal_pandya", "Krunal Pandya", "India", "ALL_ROUNDER", "T2",
        t20_sr=130, batting_adj=6, batting_sr_trigger=158, batting_cut_no_sr=148, over_trigger=14,
        bowling_adj=-7, absence_batting_adj=-5, absence_bowling_adj=5, absence_prob_adj=-0.03,
        teams=["MI", "India"], flags=["DUAL_THREAT"],
        notes="MI left-arm spin all-rounder IPL 2026. Economy ~7.5 in middle overs. Lower-order hitting SR 130.",
    ),
    "rasikh_salam_dar": Player(
        "rasikh_salam_dar", "Rasikh Salam Dar", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.05,
        teams=["RCB", "India"], flags=["SWING_BOWLER"],
        notes="RCB pace. Right-arm express, swing + seam. Economy ~8.5. PP wicket-taker. "
              "Squad name: 'Rasikh Salam' (no Dar).",
    ),
    # Name alias — squad JSON uses 'Rasikh Salam' without 'Dar'
    "rasikh_salam": Player(
        "rasikh_salam", "Rasikh Salam", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.05,
        teams=["RCB", "India"], flags=["SWING_BOWLER"],
        notes="Alias for rasikh_salam_dar.",
    ),
    "suyash_sharma": Player(
        "suyash_sharma", "Suyash Sharma", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-7, absence_batting_adj=0, absence_bowling_adj=5, absence_prob_adj=0.04,
        teams=["RCB", "India"], flags=["MYSTERY_SPIN"],
        notes="RCB India legspinner. Mystery variation + googly. Economy ~8.",
    ),

    # ── GT ───────────────────────────────────────────────────────────────────
    "sai_sudharsan": Player(
        "sai_sudharsan", "Sai Sudharsan", "India", "OPENER", "T2",
        t20_sr=138, batting_adj=17, batting_sr_trigger=156, batting_cut_no_sr=150, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["GT", "India"], flags=[],
        notes="GT India opener. Consistent 40-60 scorer, SR 138. Bhuvneshwar Kumar has dismissed him multiple times.",
    ),
    "jason_holder": Player(
        "jason_holder", "Jason Holder", "West Indies", "ALL_ROUNDER", "T2",
        t20_sr=128, batting_adj=8, batting_sr_trigger=103, batting_cut_no_sr=145, over_trigger=14,
        bowling_adj=-8, absence_batting_adj=-6, absence_bowling_adj=6, absence_prob_adj=-0.04,
        teams=["GT", "West Indies"], flags=["DUAL_THREAT"],
        notes="GT WI tall pace all-rounder. Effective with new ball + bounce. Hard-hitting lower order.",
    ),
    "rahul_tewatia": Player(
        "rahul_tewatia", "Rahul Tewatia", "India", "FINISHER", "T2",
        t20_sr=140, batting_adj=10, batting_sr_trigger=114, batting_cut_no_sr=155, over_trigger=15,
        bowling_adj=-4, absence_batting_adj=-7, absence_bowling_adj=3, absence_prob_adj=-0.05,
        teams=["GT", "India"], flags=["DEATH_SPECIALIST"],
        notes="GT death finisher. Legbreak + hard-hitting #7. IPL legend for last-over sixes. SR 140+ at death.",
    ),
    "nishant_sindhu": Player(
        "nishant_sindhu", "Nishant Sindhu", "India", "ALL_ROUNDER", "T2",
        t20_sr=125, batting_adj=5, batting_sr_trigger=150, batting_cut_no_sr=142, over_trigger=14,
        bowling_adj=-5, absence_batting_adj=-3, absence_bowling_adj=3, absence_prob_adj=-0.02,
        teams=["GT", "India"], flags=[],
        notes="GT left-arm spin all-rounder. Middle-overs wicket-taker, lower-order bat.",
    ),
    "arshad_khan": Player(
        "arshad_khan", "Arshad Khan", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-7, absence_batting_adj=0, absence_bowling_adj=5, absence_prob_adj=0.04,
        teams=["GT", "India"], flags=[],
        notes="GT left-arm pace. Economy ~8. Powerplay + death option.",
    ),
    "prasidh_krishna": Player(
        "prasidh_krishna", "Prasidh Krishna", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-9, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.06,
        teams=["RR", "India"], flags=["POWERPLAY_SPECIALIST"],
        notes="RR right-arm pace IPL 2026. Good bounce, PP wicket-taker. Economy ~8.5.",
    ),
    "mohammed_siraj": Player(
        "mohammed_siraj", "Mohammed Siraj", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-12, absence_batting_adj=0, absence_bowling_adj=10, absence_prob_adj=0.08,
        teams=["GT", "India"], flags=["SWING_BOWLER", "POWERPLAY_SPECIALIST"],
        notes="GT India pace. Right-arm swing. PP destroyer alongside Rabada. Economy ~8. "
              "Was at RCB until IPL 2025 auction — now GT.",
    ),
    "kulwant_khejroliya": Player(
        "kulwant_khejroliya", "Kulwant Khejroliya", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-6, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["GT", "India"], flags=[],
        notes="GT left-arm pace. Domestic Indian bowler. Replaces Arshad Khan in Q1 XI. "
              "Economy ~9. Used as 4th seamer in GT's pace rotation.",
    ),
    "sai_kishore": Player(
        "sai_kishore", "Sai Kishore", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-7, absence_batting_adj=0, absence_bowling_adj=5, absence_prob_adj=0.04,
        teams=["GT", "India"], flags=[],
        notes="GT left-arm orthodox spinner. Full name: Ravisrinivasan Sai Kishore (Tamil Nadu). "
              "Economy ~8.5 in IPL 2025 (8 wkts in 10 games). Middle-overs wicket-taker. "
              "Squad stored as 'Sai Kishore'; Cricbuzz may list full name.",
    ),
    # Full-name alias — Cricbuzz / manual XI uses complete birth name
    "ravisrinivasan_sai_kishore": Player(
        "sai_kishore", "Sai Kishore", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-7, absence_batting_adj=0, absence_bowling_adj=5, absence_prob_adj=0.04,
        teams=["GT", "India"], flags=[],
        notes="Alias for sai_kishore — full birth name as used by Cricbuzz.",
    ),
    # Short-form alias used by some score feeds
    "r_sai_kishore": Player(
        "sai_kishore", "Sai Kishore", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-7, absence_batting_adj=0, absence_bowling_adj=5, absence_prob_adj=0.04,
        teams=["GT", "India"], flags=[],
        notes="Alias for sai_kishore — abbreviated form R. Sai Kishore.",
    ),
    "jacob_duffy": Player(
        "jacob_duffy", "Jacob Duffy", "New Zealand", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-7, absence_batting_adj=0, absence_bowling_adj=5, absence_prob_adj=0.04,
        teams=["RCB", "New Zealand"], flags=[],
        notes="RCB NZ left-arm pace. Replaces Suyash Sharma in Q1 XI. "
              "Economical new-ball option. Economy ~8. Swing with the new ball.",
    ),

    # ── SRH (Qualifier 2, 2026) ───────────────────────────────────────────────
    "pat_cummins": Player(
        "pat_cummins", "Pat Cummins", "Australia", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-16, absence_batting_adj=0, absence_bowling_adj=14, absence_prob_adj=0.12,
        teams=["SRH", "Australia"], flags=["POWERPLAY_SPECIALIST", "DEATH_SPECIALIST"],
        notes="SRH captain IPL 2026. World-class Australian pace. Economy ~8.0 in T20s. "
              "PP + death specialist — equally lethal in overs 1-6 and 17-20. "
              "Arguably top-5 T20 bowler globally. His absence is a massive projection uplift.",
    ),
    "smaran_ravichandran": Player(
        "smaran_ravichandran", "Smaran Ravichandran", "India", "MIDDLE_ORDER", "T2",
        t20_sr=128, batting_adj=4, batting_sr_trigger=60, batting_cut_no_sr=140, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["SRH", "India"], flags=[],
        notes="SRH young Indian middle-order bat. Domestic player breaking into IPL. SR ~128.",
    ),
    "shivang_kumar": Player(
        "shivang_kumar", "Shivang Kumar", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.03,
        teams=["SRH", "India"], flags=[],
        notes="SRH domestic Indian pace bowler. Economy ~9. Used as 4th/5th seamer.",
    ),
    "eshan_malinga": Player(
        "eshan_malinga", "Eshan Malinga", "Sri Lanka", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-6, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["SRH", "Sri Lanka"], flags=[],
        notes="SRH Sri Lankan pace bowler. Right-arm medium-fast. Economy ~9. "
              "Overseas pace option in SRH's bowling attack.",
    ),
    "sakib_hussain": Player(
        "sakib_hussain", "Sakib Hussain", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["SRH", "India"], flags=[],
        notes="SRH domestic Indian bowler. Lower-impact squad member.",
    ),
    "praful_hinge": Player(
        "praful_hinge", "Praful Hinge", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.03,
        teams=["SRH", "India"], flags=[],
        notes="SRH domestic Indian pace bowler. Economy ~9-10. Death/middle overs option.",
    ),
    "salil_arora": Player(
        "salil_arora", "Salil Arora", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.03,
        teams=["SRH", "India"], flags=[],
        notes="SRH domestic Indian pace bowler. Impact sub option. Economy ~9.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# T20 MUMBAI 2026 — Season 4 (Jun 1–13 2026, Wankhede Stadium, 8 franchises)
# No impact player rule. Standard 11-player T20, 4-over bowling cap.
# Icon players already in DB (SKY, Jaiswal, Rahane, Shardul, Tushar, Angkrish)
# — their team tags updated above. New profiles below for remaining 135 players.
# Domestic SR baseline at Wankhede: ~125 (batting-friendly, dew factor evenings).
# ─────────────────────────────────────────────────────────────────────────────
T20_MUMBAI_2026_PLAYERS = {

    # ── TRIUMPH KNIGHTS MUMBAI NORTH EAST (Icon: SKY — already in DB) ────────
    "ayush_mhatre": Player(
        "ayush_mhatre", "Ayush Mhatre", "India", "OPENER", "T2",
        t20_sr=178, batting_adj=15, batting_sr_trigger=160, batting_cut_no_sr=170, over_trigger=3,
        bowling_adj=0, absence_batting_adj=-13, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["CSK", "Triumph Knights"], flags=["CONFIRM_BEFORE_MATCH"],
        notes="Triumph Knights opener. IPL 2026 (CSK): 201 runs in 6 matches, avg 33.50, SR 177.87, 2 fifties before hamstring injury. Career IPL SR 183+. SMAT title-winner 2024-25. CONFIRM_BEFORE_MATCH — ruled out rest of IPL 2026 with left hamstring tear (Apr 18). Rehab 6-12 weeks. In T20 Mumbai 2026 squad but fitness unconfirmed — verify before each Triumph Knights match.",
    ),
    "suryansh_shedge": Player(
        "suryansh_shedge", "Suryansh Shedge", "India", "FINISHER", "T2",
        t20_sr=185, batting_adj=10, batting_sr_trigger=197, batting_cut_no_sr=185, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["PBKS", "Triumph Knights"], flags=["BIMODAL"],
        notes="Triumph Knights death finisher. IPL 2026 (PBKS): 57 off 29 (SR 196) vs GT. SMAT 2024-25: SR 251.92 incl 36* off 15 in Mumbai title-win final. Low floor, very high ceiling when connects. Pure death-over option — over_trigger 14.",
    ),
    "akhil_herwadkar": Player(
        "akhil_herwadkar", "Akhil Herwadkar", "India", "OPENER", "T2",
        t20_sr=138, batting_adj=6, batting_sr_trigger=132, batting_cut_no_sr=150, over_trigger=4,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Triumph Knights"], flags=[],
        notes="Triumph Knights opener. Mumbai domestic senior batter. SMAT regular.",
    ),
    "sagar_mishra": Player(
        "sagar_mishra", "Sagar Mishra", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Triumph Knights"], flags=[],
        notes="Triumph Knights spinner. Mumbai domestic off-spin bowler.",
    ),
    "sylvester_dsouza": Player(
        "sylvester_dsouza", "Sylvester Dsouza", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Triumph Knights"], flags=[],
        notes="Triumph Knights pace bowler. Mumbai domestic.",
    ),
    "vedant_gurav": Player(
        "vedant_gurav", "Vedant Gurav", "India", "MIDDLE_ORDER", "T2",
        t20_sr=120, batting_adj=2, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Triumph Knights"], flags=[],
        notes="Triumph Knights middle order. Mumbai domestic.",
    ),
    "nutan_goel": Player(
        "nutan_goel", "Nutan Goel", "India", "MIDDLE_ORDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Triumph Knights"], flags=[],
        notes="Triumph Knights middle order. Mumbai domestic.",
    ),
    "parikshit_valsangkar": Player(
        "parikshit_valsangkar", "Parikshit Valsangkar", "India", "ALL_ROUNDER", "T2",
        t20_sr=115, batting_adj=2, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=12,
        bowling_adj=-2, absence_batting_adj=-2, absence_bowling_adj=2, absence_prob_adj=-0.01,
        teams=["Triumph Knights"], flags=[],
        notes="Triumph Knights all-rounder. Mumbai domestic.",
    ),
    "vedant_murkar": Player(
        "vedant_murkar", "Vedant Murkar", "India", "MIDDLE_ORDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Triumph Knights"], flags=[],
        notes="Triumph Knights middle order. Mumbai domestic.",
    ),
    "prasann_shukla": Player(
        "prasann_shukla", "Prasann Shukla", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Triumph Knights"], flags=[],
        notes="Triumph Knights bowler. Mumbai domestic.",
    ),
    "aishwary_surve": Player(
        "aishwary_surve", "Aishwary Surve", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=2, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Triumph Knights"], flags=[],
        notes="Triumph Knights domestic. T20 Mumbai 2026.",
    ),
    "asif_shaikh": Player(
        "asif_shaikh", "Asif Shaikh", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Triumph Knights"], flags=[],
        notes="Triumph Knights bowler. Mumbai domestic.",
    ),
    "bharat_patil": Player(
        "bharat_patil", "Bharat Patil", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Triumph Knights"], flags=[],
        notes="Triumph Knights domestic batter. T20 Mumbai 2026.",
    ),
    "hitesh_kadam": Player(
        "hitesh_kadam", "Hitesh Kadam", "India", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=12,
        bowling_adj=-2, absence_batting_adj=-2, absence_bowling_adj=2, absence_prob_adj=-0.01,
        teams=["Triumph Knights"], flags=[],
        notes="Triumph Knights all-rounder. Mumbai domestic.",
    ),
    "jigar_rana": Player(
        "jigar_rana", "Jigar Rana", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Triumph Knights"], flags=[],
        notes="Triumph Knights bowler. Mumbai domestic.",
    ),
    "makarand_patil": Player(
        "makarand_patil", "Makarand Patil", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Triumph Knights"], flags=[],
        notes="Triumph Knights bowler. Mumbai domestic.",
    ),
    "utkarsh_raut": Player(
        "utkarsh_raut", "Utkarsh Raut", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Triumph Knights"], flags=[],
        notes="Triumph Knights domestic. T20 Mumbai 2026.",
    ),
    "shikhar_thakur": Player(
        "shikhar_thakur", "Shikhar Thakur", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Triumph Knights"], flags=[],
        notes="Triumph Knights bowler. Mumbai domestic.",
    ),
    "minadd_manjrekar": Player(
        "minadd_manjrekar", "Minadd Manjrekar", "India", "MIDDLE_ORDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=12,
        bowling_adj=-4, absence_batting_adj=-1, absence_bowling_adj=3, absence_prob_adj=-0.01,
        teams=["Triumph Knights"], flags=[],
        notes="Triumph Knights all-rounder. T20 Mumbai League 2025: best bowler for Knights, 8 wickets in tournament. Economy ~8. Upgraded from bowling_adj=0 — his bowling contribution was invisible to the engine.",
    ),

    # ── SOBO MUMBAI FALCONS (Icon: Shreyas Iyer; Angkrish Raghuvanshi — in DB) ─
    "shreyas_iyer": Player(
        "shreyas_iyer", "Shreyas Iyer", "India", "TOP_ORDER", "T2",
        t20_sr=160, batting_adj=13, batting_sr_trigger=138, batting_cut_no_sr=165, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-14, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["PBKS", "India", "SoBo Falcons"], flags=["BIMODAL"],
        notes="Icon: SoBo Mumbai Falcons. IPL 2026 (PBKS): 498 runs in 13 matches, avg 38.31, SR 168.81, 1 century (101* vs LSG), 5 fifties. IPL 2025: 604 runs, avg 50.33. Peaks of 101/71/69 mixed with single-digit ducks — BIMODAL. Class batter in form.",
    ),
    "harsh_aghav": Player(
        "harsh_aghav", "Harsh Aghav", "India", "OPENER", "T2",
        t20_sr=132, batting_adj=5, batting_sr_trigger=128, batting_cut_no_sr=145, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["SoBo Falcons"], flags=[],
        notes="SoBo Falcons opener. Mumbai domestic batter.",
    ),
    "akash_parkar": Player(
        "akash_parkar", "Akash Parkar", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-7, absence_batting_adj=0, absence_bowling_adj=6, absence_prob_adj=0.04,
        teams=["SoBo Falcons"], flags=[],
        notes="SoBo Falcons — most expensive T20 Mumbai 2026 auction buy (₹12 lakh). Right-arm death-bowling seamer. T20 Mumbai League 2025: 4/24 vs Aakash Tigers. Death specialist. NOTE: earlier profiled as batter in error — corrected Jun 2026.",
    ),
    "ishan_mulchandani": Player(
        "ishan_mulchandani", "Ishan Mulchandani", "India", "WK_BATTER", "T2",
        t20_sr=125, batting_adj=3, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["SoBo Falcons"], flags=[],
        notes="SoBo Falcons wicket-keeper batter. Mumbai domestic.",
    ),
    "siddharth_raut": Player(
        "siddharth_raut", "Siddharth Raut", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.03,
        teams=["SoBo Falcons"], flags=[],
        notes="SoBo Falcons pace bowler. Mumbai domestic. Economy ~8-9.",
    ),
    "aditya_tare": Player(
        "aditya_tare", "Aditya Tare", "India", "WK_BATTER", "T2",
        t20_sr=122, batting_adj=4, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["SoBo Falcons"], flags=[],
        notes="SoBo Falcons veteran WK-batter. Mumbai regular — T20 Mumbai League stalwart. SR ~120-125 domestic.",
    ),
    "nikhil_giri": Player(
        "nikhil_giri", "Nikhil Giri", "India", "MIDDLE_ORDER", "T2",
        t20_sr=120, batting_adj=2, batting_sr_trigger=118, batting_cut_no_sr=132, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["SoBo Falcons"], flags=[],
        notes="SoBo Falcons middle order. Mumbai domestic.",
    ),
    "yash_dicholkar": Player(
        "yash_dicholkar", "Yash Dicholkar", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["SoBo Falcons"], flags=[],
        notes="SoBo Falcons bowler. Mumbai domestic.",
    ),
    "prathamesh_dake": Player(
        "prathamesh_dake", "Prathamesh Dake", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["SoBo Falcons"], flags=[],
        notes="SoBo Falcons bowler. Mumbai domestic.",
    ),
    "mayuresh_tandel": Player(
        "mayuresh_tandel", "Mayuresh Tandel", "India", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=12,
        bowling_adj=-3, absence_batting_adj=-2, absence_bowling_adj=2, absence_prob_adj=-0.01,
        teams=["SoBo Falcons"], flags=[],
        notes="SoBo Falcons all-rounder. Mumbai domestic left-arm spin.",
    ),
    "yash_ramchandani": Player(
        "yash_ramchandani", "Yash Ramchandani", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["SoBo Falcons"], flags=[],
        notes="SoBo Falcons bowler. Mumbai domestic.",
    ),
    "vedant_gore": Player(
        "vedant_gore", "Vedant Gore", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["SoBo Falcons"], flags=[],
        notes="SoBo Falcons domestic batter. T20 Mumbai 2026.",
    ),
    "muhammad_taha": Player(
        "muhammad_taha", "Muhammad Taha", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["SoBo Falcons"], flags=[],
        notes="SoBo Falcons bowler. Mumbai domestic.",
    ),
    "awais_khan": Player(
        "awais_khan", "Khan Awais Naushad", "India", "TOP_ORDER", "T2",
        t20_sr=130, batting_adj=4, batting_sr_trigger=125, batting_cut_no_sr=140, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["SoBo Falcons"], flags=[],
        notes="SoBo Falcons batter. T20 Mumbai 2026. Full name Khan Awais Naushad. Mumbai domestic opener.",
    ),
    "gautam_waghela": Player(
        "gautam_waghela", "Gautam Waghela", "India", "MIDDLE_ORDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["SoBo Falcons"], flags=[],
        notes="SoBo Falcons batter. T20 Mumbai 2026. Mumbai domestic.",
    ),
    "arhan_maker": Player(
        "arhan_maker", "Arhan Maker", "India", "MIDDLE_ORDER", "T2",
        t20_sr=125, batting_adj=3, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=11,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["SoBo Falcons"], flags=[],
        notes="SoBo Falcons batter. T20 Mumbai 2026. Mumbai domestic.",
    ),
    "kavya_gori": Player(
        "kavya_gori", "Kavya Gori", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["SoBo Falcons"], flags=[],
        notes="SoBo Falcons bowler. T20 Mumbai 2026. Mumbai domestic.",
    ),

    # ── NORTH MUMBAI PANTHERS (Icon: Rahane — in DB) ──────────────────────────
    "tanush_kotian": Player(
        "tanush_kotian", "Tanush Kotian", "India", "ALL_ROUNDER", "T2",
        t20_sr=125, batting_adj=5, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=12,
        bowling_adj=-6, absence_batting_adj=-3, absence_bowling_adj=5, absence_prob_adj=-0.04,
        teams=["NM Panthers", "India"], flags=["DUAL_THREAT"],
        notes="NM Panthers. Career T20: 33 wickets from 33 games, economy 6.07. SMAT 2025-26: 9 wickets, best 3/21, economy ~7. Duleep Trophy: 53 + 4 wickets same match for India A. India Test squad (Ashwin replacement, BGT 2024-25). 101 FC wickets. Unsold IPL 2026 but top domestic form.",
    ),
    "abhigyan_kundu": Player(
        "abhigyan_kundu", "Abhigyan Kundu", "India", "WK_BATTER", "T2",
        t20_sr=128, batting_adj=4, batting_sr_trigger=124, batting_cut_no_sr=140, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["NM Panthers"], flags=[],
        notes="NM Panthers WK-batter. Mumbai domestic. Consistent middle-order keeper.",
    ),
    "vaibhav_mali": Player(
        "vaibhav_mali", "Vaibhav Mali", "India", "OPENER", "T2",
        t20_sr=130, batting_adj=4, batting_sr_trigger=126, batting_cut_no_sr=142, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["NM Panthers"], flags=[],
        notes="NM Panthers opener. Mumbai domestic batter.",
    ),
    "ayush_vartak": Player(
        "ayush_vartak", "Ayush Vartak", "India", "MIDDLE_ORDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["NM Panthers"], flags=[],
        notes="NM Panthers domestic batter.",
    ),
    "hardik_tamore": Player(
        "hardik_tamore", "Hardik Tamore", "India", "WK_BATTER", "T2",
        t20_sr=120, batting_adj=3, batting_sr_trigger=118, batting_cut_no_sr=132, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["NM Panthers"], flags=[],
        notes="NM Panthers WK-batter option. Mumbai domestic.",
    ),
    "mohit_avasthi": Player(
        "mohit_avasthi", "Mohit Avasthi", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.03,
        teams=["NM Panthers"], flags=[],
        notes="NM Panthers left-arm pace. Mumbai domestic. Death specialist.",
    ),
    "harsh_tanna": Player(
        "harsh_tanna", "Harsh Tanna", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["NM Panthers"], flags=[],
        notes="NM Panthers spinner. Mumbai domestic.",
    ),
    "aayush_zimare": Player(
        "aayush_zimare", "Aayush Zimare", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["NM Panthers"], flags=[],
        notes="NM Panthers domestic. T20 Mumbai 2026.",
    ),
    "pratik_mishra": Player(
        "pratik_mishra", "Pratik Mishra", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["NM Panthers"], flags=[],
        notes="NM Panthers bowler (FULL NAME: Pratik Mishra, NM Panthers). Distinguish from Pratik Shukla (Maratha Royals bowler). Mumbai domestic.",
    ),
    "aaryaraj_nikam": Player(
        "aaryaraj_nikam", "Aaryaraj Nikam", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["NM Panthers"], flags=[],
        notes="NM Panthers domestic. T20 Mumbai 2026.",
    ),
    "anish_chaudhery": Player(
        "anish_chaudhery", "Anish Chaudhery", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["NM Panthers"], flags=[],
        notes="NM Panthers bowler. Mumbai domestic.",
    ),
    "kevin_dalmeida": Player(
        "kevin_dalmeida", "Kevin D'Almeida", "India", "MIDDLE_ORDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["NM Panthers"], flags=[],
        notes="NM Panthers domestic batter. T20 Mumbai 2026.",
    ),
    "pravesh_pal": Player(
        "pravesh_pal", "Pravesh Pal", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["NM Panthers"], flags=[],
        notes="NM Panthers bowler. Mumbai domestic.",
    ),
    "rahul_sawant": Player(
        "rahul_sawant", "Rahul Sawant", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["NM Panthers"], flags=[],
        notes="NM Panthers bowler. Mumbai domestic.",
    ),
    "rohit_pol": Player(
        "rohit_pol", "Rohit Pol", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["NM Panthers"], flags=[],
        notes="NM Panthers domestic. T20 Mumbai 2026.",
    ),
    "yashovardhan_singh": Player(
        "yashovardhan_singh", "Yashovardhan Singh", "India", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=13,
        bowling_adj=-3, absence_batting_adj=-2, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["NM Panthers"], flags=[],
        notes="NM Panthers all-rounder. T20 Mumbai 2026. Mumbai domestic.",
    ),
    "siddharth_akre": Player(
        "siddharth_akre", "Siddharth Akre", "India", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=13,
        bowling_adj=-3, absence_batting_adj=-2, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["NM Panthers"], flags=[],
        notes="NM Panthers all-rounder. T20 Mumbai 2026. Also in Aakash Tigers 2025 squad. Mumbai domestic.",
    ),
    "aaditya_singh_nm": Player(
        "aaditya_singh_nm", "Aaditya Singh", "India", "ALL_ROUNDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=-3, absence_batting_adj=-1, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["NM Panthers"], flags=[],
        notes="NM Panthers all-rounder. T20 Mumbai 2026. Key suffix _nm to avoid collision with "
              "aditya_singh entries in other sections.",
    ),

    # ── ARCS ANDHERI (Icon: Shivam Dube) ────────────────────────────────────
    "shivam_dube": Player(
        "shivam_dube", "Shivam Dube", "India", "FINISHER", "T2",
        t20_sr=158, batting_adj=12, batting_sr_trigger=148, batting_cut_no_sr=165, over_trigger=10,
        bowling_adj=-3, absence_batting_adj=-12, absence_bowling_adj=3, absence_prob_adj=-0.08,
        teams=["CSK", "India", "Arcs Andheri"], flags=["DUAL_THREAT"],
        notes="Icon: Arcs Andheri. CSK big-hitter. IPL SR ~158, T20I SR 155+. Left-arm medium. Death-over slogger.",
    ),
    "musheer_khan": Player(
        "musheer_khan", "Musheer Khan", "India", "TOP_ORDER", "T2",
        t20_sr=138, batting_adj=7, batting_sr_trigger=132, batting_cut_no_sr=150, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-6, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["Arcs Andheri"], flags=[],
        notes="Arcs Andheri. Young Mumbai top-order batter. Ranji 2024/25 breakout (50+ average). High ceiling. Left-hand.",
    ),
    "arjun_tendulkar": Player(
        "arjun_tendulkar", "Arjun Tendulkar", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Arcs Andheri"], flags=[],
        notes="Arcs Andheri left-arm pace. Mumbai domestic. Economy ~8-9. Sachin's son.",
    ),
    "pragnesh_kanpillewar": Player(
        "pragnesh_kanpillewar", "Pragnesh Kanpillewar", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Arcs Andheri"], flags=[],
        notes="Arcs Andheri pace bowler. Mumbai domestic. Wicket-taking option.",
    ),
    "deepak_shetty": Player(
        "deepak_shetty", "Deepak Shetty", "India", "MIDDLE_ORDER", "T2",
        t20_sr=122, batting_adj=3, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Arcs Andheri"], flags=[],
        notes="Arcs Andheri domestic batter. Mumbai T20 League regular.",
    ),
    "prasad_pawar": Player(
        "prasad_pawar", "Prasad Pawar", "India", "WK_BATTER", "T2",
        t20_sr=122, batting_adj=3, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Arcs Andheri"], flags=[],
        notes="Arcs Andheri keeper-batter. Season 4 auction ₹11.5L. T20 Mumbai League 2025: 57 vs Aakash Tigers. Corrected from bowler — WK_BATTER.",
    ),
    "divyaansh_saksena": Player(
        "divyaansh_saksena", "Divyaansh Saksena", "India", "OPENER", "T2",
        t20_sr=128, batting_adj=4, batting_sr_trigger=124, batting_cut_no_sr=140, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Arcs Andheri"], flags=[],
        notes="Arcs Andheri opener. Domestic batter.",
    ),
    "gaurav_jathar": Player(
        "gaurav_jathar", "Gaurav Jathar", "India", "MIDDLE_ORDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Arcs Andheri"], flags=[],
        notes="Arcs Andheri domestic middle order.",
    ),
    "hrishikesh_gore": Player(
        "hrishikesh_gore", "Hrishikesh Gore", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Arcs Andheri"], flags=[],
        notes="Arcs Andheri bowler. Mumbai domestic.",
    ),
    "himanshu_singh": Player(
        "himanshu_singh", "Himanshu Singh", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Arcs Andheri"], flags=[],
        notes="Arcs Andheri domestic. T20 Mumbai 2026.",
    ),
    "karthik_shaji_kumar": Player(
        "karthik_shaji_kumar", "Karthik Shaji Kumar", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Arcs Andheri"], flags=[],
        notes="Arcs Andheri bowler. Mumbai domestic.",
    ),
    "ayush_jethwa": Player(
        "ayush_jethwa", "Ayush Jethwa", "India", "MIDDLE_ORDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Arcs Andheri"], flags=[],
        notes="Arcs Andheri domestic batter.",
    ),
    "kiaan_parekh": Player(
        "kiaan_parekh", "Kiaan Parekh", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Arcs Andheri"], flags=[],
        notes="Arcs Andheri domestic. T20 Mumbai 2026.",
    ),
    "ashutosh_ghagre": Player(
        "ashutosh_ghagre", "Ashutosh Ghagre", "India", "ALL_ROUNDER", "T2",
        t20_sr=120, batting_adj=2, batting_sr_trigger=118, batting_cut_no_sr=132, over_trigger=12,
        bowling_adj=-2, absence_batting_adj=-2, absence_bowling_adj=2, absence_prob_adj=-0.01,
        teams=["Arcs Andheri"], flags=[],
        notes="Arcs Andheri all-rounder. Mumbai domestic.",
    ),
    "ajay_mishra": Player(
        "ajay_mishra", "Ajay Mishra", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Arcs Andheri"], flags=[],
        notes="Arcs Andheri bowler. Mumbai domestic.",
    ),
    "prasoon_singh": Player(
        "prasoon_singh", "Prasoon Singh", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Arcs Andheri"], flags=[],
        notes="Arcs Andheri bowler. Mumbai domestic.",
    ),
    "moin_ahmed": Player(
        "moin_ahmed", "Moin Ahmed", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Arcs Andheri"], flags=[],
        notes="Arcs Andheri bowler. Mumbai domestic.",
    ),
    "rishi_shah": Player(
        "rishi_shah", "Rishi Shah", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Arcs Andheri"], flags=[],
        notes="Arcs Andheri domestic. T20 Mumbai 2026.",
    ),
    "siddid_tiwari": Player(
        "siddid_tiwari", "Siddid Tiwari", "India", "TOP_ORDER", "T2",
        t20_sr=122, batting_adj=3, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Arcs Andheri"], flags=[],
        notes="Arcs Andheri batter. T20 Mumbai 2026 (also 2025, ₹3 lakh). Mumbai domestic top-order.",
    ),
    "amol_tanpure": Player(
        "amol_tanpure", "Amol Tanpure", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Arcs Andheri"], flags=[],
        notes="Arcs Andheri bowler. T20 Mumbai 2026. Previously SoBo Falcons 2025 (listed as Amol Tarpure). "
              "Navi Mumbai Premier League T20: 5 wickets in 7 matches, economy ~8.",
    ),

    # ── BANDRA BLASTERS (Icon: Yashasvi Jaiswal — in DB) ─────────────────────
    "suved_parkar": Player(
        "suved_parkar", "Suved Parkar", "India", "TOP_ORDER", "T2",
        t20_sr=132, batting_adj=5, batting_sr_trigger=128, batting_cut_no_sr=145, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Bandra Blasters"], flags=[],
        notes="Bandra Blasters top-order. Mumbai domestic batter. Consistent Ranji performer.",
    ),
    "dhrumil_matkar": Player(
        "dhrumil_matkar", "Dhrumil Matkar", "India", "ALL_ROUNDER", "T2",
        t20_sr=110, batting_adj=2, batting_sr_trigger=108, batting_cut_no_sr=125, over_trigger=16,
        bowling_adj=-5, absence_batting_adj=-1, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Bandra Blasters"], flags=[],
        notes="Bandra Blasters off-spin all-rounder. T20 Mumbai League 2025: 4/26 vs Maratha Royals — key wicket-taker. Lower-order bat. NOTE: earlier profiled as batter in error — corrected Jun 2026.",
    ),
    "royston_dias": Player(
        "royston_dias", "Royston Dias", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.03,
        teams=["Bandra Blasters"], flags=[],
        notes="Bandra Blasters pace bowler. Mumbai domestic. T20 Mumbai League regular.",
    ),
    "jay_jain": Player(
        "jay_jain", "Jay Jain", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Bandra Blasters"], flags=[],
        notes="Bandra Blasters bowler. Mumbai domestic.",
    ),
    "karsh_kothari": Player(
        "karsh_kothari", "Karsh Kothari", "India", "ALL_ROUNDER", "T2",
        t20_sr=120, batting_adj=2, batting_sr_trigger=118, batting_cut_no_sr=132, over_trigger=12,
        bowling_adj=-2, absence_batting_adj=-2, absence_bowling_adj=2, absence_prob_adj=-0.01,
        teams=["Bandra Blasters"], flags=[],
        notes="Bandra Blasters all-rounder. Mumbai domestic.",
    ),
    "sagarr_chhabriaa": Player(
        "sagarr_chhabriaa", "Sagarr Chhabriaa", "India", "MIDDLE_ORDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Bandra Blasters"], flags=[],
        notes="Bandra Blasters domestic batter.",
    ),
    "dhanit_raut": Player(
        "dhanit_raut", "Dhanit Raut", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Bandra Blasters"], flags=[],
        notes="Bandra Blasters bowler. Mumbai domestic.",
    ),
    "prateekkumar_yadav": Player(
        "prateekkumar_yadav", "Prateekkumar Yadav", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Bandra Blasters"], flags=[],
        notes="Bandra Blasters domestic. T20 Mumbai 2026.",
    ),
    "om_keshkamat": Player(
        "om_keshkamat", "Om Keshkamat", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Bandra Blasters"], flags=[],
        notes="Bandra Blasters bowler. Mumbai domestic.",
    ),
    "parag_khanapurkar": Player(
        "parag_khanapurkar", "Parag Khanapurkar", "India", "MIDDLE_ORDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Bandra Blasters"], flags=[],
        notes="Bandra Blasters domestic batter.",
    ),
    "tatsat_singh": Player(
        "tatsat_singh", "Tatsat Singh", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Bandra Blasters"], flags=[],
        notes="Bandra Blasters domestic. T20 Mumbai 2026.",
    ),
    "aadit_bahutule": Player(
        "aadit_bahutule", "Aadit Bahutule", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Bandra Blasters"], flags=[],
        notes="Bandra Blasters spinner. Mumbai domestic. Son of former Mumbai spinner Rahul Bahutule.",
    ),
    "atif_attarwala": Player(
        "atif_attarwala", "Atif Attarwala", "India", "MIDDLE_ORDER", "T2",
        t20_sr=128, batting_adj=4, batting_sr_trigger=124, batting_cut_no_sr=140, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Bandra Blasters"], flags=[],
        notes="Bandra Blasters aggressive middle-order bat. Player of the Final in T20 Mumbai League Season 2 (2019) for batting. MCA circuit veteran since 2019. Corrected from BOWLER — he bats, does not bowl.",
    ),
    "aashray_sajnani": Player(
        "aashray_sajnani", "Aashray Sajnani", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Bandra Blasters"], flags=[],
        notes="Bandra Blasters domestic. T20 Mumbai 2026.",
    ),
    "virendra_yadav": Player(
        "virendra_yadav", "Virendra Yadav", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Bandra Blasters"], flags=[],
        notes="Bandra Blasters bowler. Mumbai domestic.",
    ),
    "sohum_sabnis": Player(
        "sohum_sabnis", "Sohum Sabnis", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Bandra Blasters"], flags=[],
        notes="Bandra Blasters domestic. T20 Mumbai 2026.",
    ),
    "sairaj_nair": Player(
        "sairaj_nair", "Sairaj Nair", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Bandra Blasters"], flags=[],
        notes="Bandra Blasters bowler. Mumbai domestic.",
    ),
    "hersh_tank": Player(
        "hersh_tank", "Hersh Tank", "India", "MIDDLE_ORDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Bandra Blasters"], flags=[],
        notes="Bandra Blasters domestic batter.",
    ),
    "aditya_anand": Player(
        "aditya_anand", "Aditya Anand", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Bandra Blasters"], flags=[],
        notes="Bandra Blasters domestic. T20 Mumbai 2026.",
    ),

    # ── EAGLE THANE STRIKERS (Icon: Shardul Thakur — in DB) ───────────────────
    "atharva_ankolekar": Player(
        "atharva_ankolekar", "Atharva Ankolekar", "India", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=3, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=14,
        bowling_adj=-5, absence_batting_adj=-2, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["MI", "Eagle Thane", "India"], flags=["DUAL_THREAT"],
        notes="Eagle Thane left-arm orthodox. IPL 2026 (MI): signed ₹30L — MI specifically acquired for slow left-arm bowling. SMAT 2025-26: title-winning Mumbai squad. U19 Asia Cup 2019 final: 5/28. Economy 7-7.5.",
    ),
    "sairaaj_patil": Player(
        "sairaaj_patil", "Sairaaj Patil", "India", "MIDDLE_ORDER", "T2",
        t20_sr=148, batting_adj=10, batting_sr_trigger=138, batting_cut_no_sr=158, over_trigger=7,
        bowling_adj=-2, absence_batting_adj=-9, absence_bowling_adj=2, absence_prob_adj=-0.07,
        teams=["Eagle Thane"], flags=[],
        notes="Eagle Thane. T20 Mumbai League 2025 MAN OF THE TOURNAMENT. Explosive middle-order bat + part-time seam. Key match-winner — significantly upgraded from placeholder.",
    ),
    "onkar_tarmale": Player(
        "onkar_tarmale", "Onkar Tarmale", "India", "MIDDLE_ORDER", "T2",
        t20_sr=120, batting_adj=2, batting_sr_trigger=118, batting_cut_no_sr=132, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Eagle Thane"], flags=[],
        notes="Eagle Thane domestic batter.",
    ),
    "sumeir_zaveri": Player(
        "sumeir_zaveri", "Sumeir Zaveri", "India", "MIDDLE_ORDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Eagle Thane"], flags=[],
        notes="Eagle Thane domestic batter.",
    ),
    "amartya_raje": Player(
        "amartya_raje", "Amartya Raje", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Eagle Thane"], flags=[],
        notes="Eagle Thane bowler. Mumbai domestic.",
    ),
    "rohan_ghag": Player(
        "rohan_ghag", "Rohan Ghag", "India", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=12,
        bowling_adj=-2, absence_batting_adj=-2, absence_bowling_adj=2, absence_prob_adj=-0.01,
        teams=["Eagle Thane"], flags=[],
        notes="Eagle Thane all-rounder. Mumbai domestic.",
    ),
    "shashwat_jagtap": Player(
        "shashwat_jagtap", "Shashwat Jagtap", "India", "MIDDLE_ORDER", "T2",
        t20_sr=120, batting_adj=2, batting_sr_trigger=118, batting_cut_no_sr=132, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Eagle Thane"], flags=[],
        notes="Eagle Thane domestic batter.",
    ),
    "vinay_kunwar": Player(
        "vinay_kunwar", "Vinay Kunwar", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Eagle Thane"], flags=[],
        notes="Eagle Thane bowler. Mumbai domestic.",
    ),
    "manan_bhatt": Player(
        "manan_bhatt", "Manan Bhatt", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Eagle Thane"], flags=[],
        notes="Eagle Thane bowler. Mumbai domestic.",
    ),
    "siddhant_singh": Player(
        "siddhant_singh", "Siddhant Singh", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Eagle Thane"], flags=[],
        notes="Eagle Thane domestic. T20 Mumbai 2026.",
    ),
    "aditya_giri": Player(
        "aditya_giri", "Aditya Giri", "India", "MIDDLE_ORDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Eagle Thane"], flags=[],
        notes="Eagle Thane domestic batter.",
    ),
    "anuj_giri": Player(
        "anuj_giri", "Anuj Giri", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Eagle Thane"], flags=[],
        notes="Eagle Thane bowler. Mumbai domestic.",
    ),
    "ayaan_jain": Player(
        "ayaan_jain", "Ayaan Jain", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Eagle Thane"], flags=[],
        notes="Eagle Thane domestic. T20 Mumbai 2026.",
    ),
    "dhanay_parekh": Player(
        "dhanay_parekh", "Dhanay Parekh", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Eagle Thane"], flags=[],
        notes="Eagle Thane bowler. Mumbai domestic.",
    ),
    "eknath_kerkar": Player(
        "eknath_kerkar", "Eknath Kerkar", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Eagle Thane"], flags=[],
        notes="Eagle Thane domestic. T20 Mumbai 2026.",
    ),
    "kartik_mishra": Player(
        "kartik_mishra", "Kartik Mishra", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Eagle Thane"], flags=[],
        notes="Eagle Thane bowler. Mumbai domestic.",
    ),
    "shashikant_kadam": Player(
        "shashikant_kadam", "Shashikant Kadam", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Eagle Thane"], flags=[],
        notes="Eagle Thane bowler. Mumbai domestic.",
    ),
    "shaun_rodrigues": Player(
        "shaun_rodrigues", "Shaun Rodrigues", "India", "ALL_ROUNDER", "T2",
        t20_sr=120, batting_adj=2, batting_sr_trigger=118, batting_cut_no_sr=132, over_trigger=12,
        bowling_adj=-2, absence_batting_adj=-2, absence_bowling_adj=2, absence_prob_adj=-0.01,
        teams=["Eagle Thane"], flags=[],
        notes="Eagle Thane all-rounder. Mumbai domestic.",
    ),
    "shivansh_singh": Player(
        "shivansh_singh", "Shivansh Singh", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Eagle Thane"], flags=[],
        notes="Eagle Thane domestic. T20 Mumbai 2026.",
    ),

    # ── AAKASH TIGERS MWS (Icon: Sarfaraz Khan) ──────────────────────────────
    "sarfaraz_khan": Player(
        "sarfaraz_khan", "Sarfaraz Khan", "India", "TOP_ORDER", "T2",
        t20_sr=162, batting_adj=14, batting_sr_trigger=150, batting_cut_no_sr=168, over_trigger=4,
        bowling_adj=0, absence_batting_adj=-14, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["MI", "India", "Aakash Tigers"], flags=[],
        notes="Icon: Aakash Tigers MWS. SMAT 2025-26: 329 runs incl maiden T20 century (100* off 47 vs Assam). 88-run stand with Jaiswal off 37 balls vs Haryana. VHT Jan 2026: fastest List A 50 by Indian (15 balls). Ranji 227 off 219 vs Hyd. Extremely hot domestic form. IPL role limited (CSK impact sub) but that's franchise, not form.",
    ),
    "shams_mulani": Player(
        "shams_mulani", "Shams Mulani", "India", "ALL_ROUNDER", "T2",
        t20_sr=115, batting_adj=3, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=16,
        bowling_adj=-7, absence_batting_adj=-2, absence_bowling_adj=6, absence_prob_adj=0.05,
        teams=["Aakash Tigers", "India"], flags=["DUAL_THREAT"],
        notes="Aakash Tigers. Mumbai's best domestic T20 spinner. Left-arm orthodox. Duleep 2024-25: 88* + 4 wickets POTM for India A. Career peak: 45 Ranji wickets + 321 runs in 2021-22 (Lala Amarnath Award). Economy 7-7.5 in domestic T20. Highly reliable at Wankhede.",
    ),
    "jay_bista": Player(
        "jay_bista", "Jay Bista", "India", "OPENER", "T2",
        t20_sr=140, batting_adj=7, batting_sr_trigger=133, batting_cut_no_sr=150, over_trigger=4,
        bowling_adj=0, absence_batting_adj=-6, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["MI", "Aakash Tigers"], flags=[],
        notes="Aakash Tigers opener. MI IPL 2026 squad. T20 Mumbai League 2025: 69 runs. Mumbai domestic regular with consistent 130+ SR. T20 Mumbai League veteran.",
    ),
    "vinayak_bhoir": Player(
        "vinayak_bhoir", "Vinayak Bhoir", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-4, absence_batting_adj=0, absence_bowling_adj=3, absence_prob_adj=0.02,
        teams=["Aakash Tigers"], flags=[],
        notes="Aakash Tigers pace bowler. Mumbai domestic.",
    ),
    "akash_anand": Player(
        "akash_anand", "Akash Anand", "India", "MIDDLE_ORDER", "T2",
        t20_sr=122, batting_adj=3, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Aakash Tigers"], flags=[],
        notes="Aakash Tigers domestic batter.",
    ),
    "sourabh_singh": Player(
        "sourabh_singh", "Sourabh Singh", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Aakash Tigers"], flags=[],
        notes="Aakash Tigers bowler. Mumbai domestic.",
    ),
    "naman_pushpak": Player(
        "naman_pushpak", "Naman Pushpak", "India", "MIDDLE_ORDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Aakash Tigers"], flags=[],
        notes="Aakash Tigers domestic batter.",
    ),
    "ajit_yadav": Player(
        "ajit_yadav", "Ajit Yadav", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Aakash Tigers"], flags=[],
        notes="Aakash Tigers domestic. T20 Mumbai 2026.",
    ),
    "akshat_jain": Player(
        "akshat_jain", "Akshat Jain", "India", "MIDDLE_ORDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Aakash Tigers"], flags=[],
        notes="Aakash Tigers domestic batter.",
    ),
    "shashank_attarde": Player(
        "shashank_attarde", "Shashank Attarde", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-5, absence_batting_adj=0, absence_bowling_adj=4, absence_prob_adj=0.03,
        teams=["Aakash Tigers"], flags=[],
        notes="Aakash Tigers bowler. T20 Mumbai League 2025: 3/19 — key bowling performance. Mumbai domestic wicket-taker. Upgraded from placeholder.",
    ),
    "prince_badiani": Player(
        "prince_badiani", "Prince Badiani", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Aakash Tigers"], flags=[],
        notes="Aakash Tigers domestic. T20 Mumbai 2026.",
    ),
    "saksham_parashar": Player(
        "saksham_parashar", "Saksham Parashar", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Aakash Tigers"], flags=[],
        notes="Aakash Tigers bowler. Mumbai domestic.",
    ),
    "ankur_singh": Player(
        "ankur_singh", "Ankur Singh", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Aakash Tigers"], flags=[],
        notes="Aakash Tigers bowler. Mumbai domestic.",
    ),
    "sagar_patil": Player(
        "sagar_patil", "Sagar Patil", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Aakash Tigers"], flags=[],
        notes="Aakash Tigers domestic. T20 Mumbai 2026.",
    ),
    "kruthik_hanagavadi": Player(
        "kruthik_hanagavadi", "Kruthik Hanagavadi", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Aakash Tigers"], flags=[],
        notes="Aakash Tigers bowler. Mumbai domestic.",
    ),
    "varun_lavande": Player(
        "varun_lavande", "Varun Lavande", "India", "MIDDLE_ORDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Aakash Tigers"], flags=[],
        notes="Aakash Tigers domestic batter.",
    ),
    "jay_dhatrak": Player(
        "jay_dhatrak", "Jay Dhatrak", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Aakash Tigers"], flags=[],
        notes="Aakash Tigers bowler. Mumbai domestic.",
    ),
    "harsh_rane": Player(
        "harsh_rane", "Harsh Rane", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Aakash Tigers"], flags=[],
        notes="Aakash Tigers bowler. Mumbai domestic.",
    ),
    "arnav_dhole": Player(
        "arnav_dhole", "Arnav Dhole", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Aakash Tigers"], flags=[],
        notes="Aakash Tigers domestic. T20 Mumbai 2026.",
    ),
    "jamshed_alam": Player(
        "jamshed_alam", "MD Jamshed Alam", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Aakash Tigers"], flags=[],
        notes="Aakash Tigers bowler. T20 Mumbai 2026 auction buy ₹2 lakh. Mumbai domestic pace.",
    ),
    "monil_soni": Player(
        "monil_soni", "Monil Soni", "India", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=13,
        bowling_adj=-3, absence_batting_adj=-2, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Aakash Tigers"], flags=[],
        notes="Aakash Tigers all-rounder. T20 Mumbai 2026 — moved from Arcs Andheri (2025). "
              "Mumbai domestic. T20 Mumbai 2025: ₹2.20 lakh auction buy.",
    ),

    # ── MSC MARATHA ROYALS (Icon: Tushar Deshpande — in DB) ──────────────────
    "siddhesh_lad": Player(
        "siddhesh_lad", "Siddhesh Lad", "India", "ALL_ROUNDER", "T2",
        t20_sr=122, batting_adj=5, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=8,
        bowling_adj=-5, absence_batting_adj=-5, absence_bowling_adj=4, absence_prob_adj=-0.04,
        teams=["Maratha Royals"], flags=[],
        notes="Maratha Royals all-rounder. Career T20: 60 matches, 939 runs avg 22.90 SR 118.86, 4 fifties HS 82. ALSO 23 T20 wickets at economy 6.94 — dual threat corrected from batter-only. Previous Maratha Royals icon/captain.",
    ),
    "rohan_raje": Player(
        "rohan_raje", "Rohan Raje", "India", "OPENER", "T2",
        t20_sr=128, batting_adj=4, batting_sr_trigger=124, batting_cut_no_sr=140, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Maratha Royals"], flags=[],
        notes="Maratha Royals opener. T20 Mumbai League 2025 regular for Maratha Royals. MCA veteran.",
    ),
    "chinmay_sutar": Player(
        "chinmay_sutar", "Chinmay Sutar", "India", "ALL_ROUNDER", "T2",
        t20_sr=125, batting_adj=5, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=10,
        bowling_adj=-3, absence_batting_adj=-4, absence_bowling_adj=3, absence_prob_adj=-0.02,
        teams=["Maratha Royals"], flags=[],
        notes="Maratha Royals all-rounder. Season 4 auction ₹9.5L. T20 Mumbai League 2025: half-century for Maratha Royals. Corrected from pure bowler — bat + ball contribution.",
    ),
    "irfan_umair": Player(
        "irfan_umair", "Irfan Umair", "India", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=12,
        bowling_adj=-3, absence_batting_adj=-2, absence_bowling_adj=2, absence_prob_adj=-0.01,
        teams=["Maratha Royals"], flags=[],
        notes="Maratha Royals all-rounder. Mumbai domestic.",
    ),
    "aditya_dhumal": Player(
        "aditya_dhumal", "Aditya Dhumal", "India", "MIDDLE_ORDER", "T2",
        t20_sr=120, batting_adj=2, batting_sr_trigger=118, batting_cut_no_sr=132, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Maratha Royals"], flags=[],
        notes="Maratha Royals domestic batter.",
    ),
    "maxwell_swaminathan": Player(
        "maxwell_swaminathan", "Maxwell Swaminathan", "India", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=12,
        bowling_adj=-3, absence_batting_adj=-2, absence_bowling_adj=2, absence_prob_adj=-0.01,
        teams=["Maratha Royals"], flags=[],
        notes="Maratha Royals all-rounder. Mumbai domestic.",
    ),
    "ayaz_ahmed": Player(
        "ayaz_ahmed", "Ayaz Ahmed", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Maratha Royals"], flags=[],
        notes="Maratha Royals bowler. Mumbai domestic.",
    ),
    "sahil_jadhav": Player(
        "sahil_jadhav", "Sahil Jadhav", "India", "MIDDLE_ORDER", "T2",
        t20_sr=125, batting_adj=4, batting_sr_trigger=120, batting_cut_no_sr=138, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Maratha Royals"], flags=[],
        notes="Maratha Royals domestic batter. T20 Mumbai League 2025: fifty for Maratha Royals — upgraded from placeholder.",
    ),
    "aryan_patni": Player(
        "aryan_patni", "Aryan Patni", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Maratha Royals"], flags=[],
        notes="Maratha Royals bowler. Mumbai domestic.",
    ),
    "pratik_shukla": Player(
        "pratik_shukla", "Pratik Shukla", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Maratha Royals"], flags=[],
        notes="Maratha Royals bowler. Mumbai domestic.",
    ),
    "arjun_dani": Player(
        "arjun_dani", "Arjun Dani", "India", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=12,
        bowling_adj=-2, absence_batting_adj=-2, absence_bowling_adj=2, absence_prob_adj=-0.01,
        teams=["Maratha Royals"], flags=[],
        notes="Maratha Royals all-rounder. Mumbai domestic.",
    ),
    "atharva_bhosale": Player(
        "atharva_bhosale", "Atharva Bhosale", "India", "MIDDLE_ORDER", "T2",
        t20_sr=115, batting_adj=1, batting_sr_trigger=112, batting_cut_no_sr=128, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Maratha Royals"], flags=[],
        notes="Maratha Royals domestic. T20 Mumbai 2026.",
    ),
    "sachin_madhuker_yadav": Player(
        "sachin_madhuker_yadav", "Sachin Madhuker Yadav", "India", "MIDDLE_ORDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Maratha Royals"], flags=[],
        notes="Maratha Royals domestic batter. NOT Suryakumar Yadav — different player.",
    ),
    "sachin_yadav": Player(
        "sachin_yadav", "Sachin Yadav", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Maratha Royals"], flags=[],
        notes="Maratha Royals bowler. Mumbai domestic.",
    ),
    "swaraj_parulkar": Player(
        "swaraj_parulkar", "Swaraj Parulkar", "India", "TOP_ORDER", "T2",
        t20_sr=120, batting_adj=2, batting_sr_trigger=118, batting_cut_no_sr=132, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Maratha Royals"], flags=[],
        notes="Maratha Royals batter. T20 Mumbai 2026. Mumbai domestic top-order.",
    ),
    "shreyans_rai": Player(
        "shreyans_rai", "Shreyanssh Rai", "India", "TOP_ORDER", "T2",
        t20_sr=122, batting_adj=2, batting_sr_trigger=118, batting_cut_no_sr=135, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-2, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Maratha Royals"], flags=[],
        notes="Maratha Royals batter. T20 Mumbai 2026. Also in SoBo Falcons 2025 squad. "
              "Mumbai domestic. Name variant: Shreyans Shrai.",
    ),
    "om_bangar": Player(
        "om_bangar", "Om Bangar", "India", "TOP_ORDER", "T2",
        t20_sr=118, batting_adj=1, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=9,
        bowling_adj=0, absence_batting_adj=-1, absence_bowling_adj=0, absence_prob_adj=-0.01,
        teams=["Maratha Royals"], flags=[],
        notes="Maratha Royals batter. T20 Mumbai 2026. Mumbai domestic.",
    ),
    "shreyas_gurav": Player(
        "shreyas_gurav", "Shreyas Gurav", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Maratha Royals"], flags=[],
        notes="Maratha Royals bowler. T20 Mumbai 2026. Mumbai domestic pace.",
    ),
    "jitendra_paliwal": Player(
        "jitendra_paliwal", "Jitendra Paliwal", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-3, absence_batting_adj=0, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Maratha Royals"], flags=[],
        notes="Maratha Royals bowler. T20 Mumbai 2026. Mumbai domestic.",
    ),
    "yash_gadia": Player(
        "yash_gadia", "Yash Gadia", "India", "ALL_ROUNDER", "T2",
        t20_sr=118, batting_adj=2, batting_sr_trigger=115, batting_cut_no_sr=130, over_trigger=13,
        bowling_adj=-3, absence_batting_adj=-2, absence_bowling_adj=2, absence_prob_adj=0.02,
        teams=["Maratha Royals"], flags=[],
        notes="Maratha Royals all-rounder. T20 Mumbai 2026. Mumbai domestic. "
              "Name variant in roster: Yasha Gadia.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# Master player lookup
# ─────────────────────────────────────────────────────────────────────────────
PLAYER_DATABASE: dict[str, Player] = {
    **TIER1_OPENERS,
    **TIER1_MIDDLE,
    **TIER2_BATTERS,
    **TIER1_BOWLERS,
    **T20_BLAST_PLAYERS,
    **IPL_2026_PLAYERS,    # base IPL 2026 section
    **IPL_2026_ADDITIONS,  # patch dict with more accurate 2026 stats — MUST come after to win
    **_COUNTY_FRINGE,
    **_IPL_2026_PLAYOFF,
    **T20_MUMBAI_2026_PLAYERS,
}


def get_player(name: str) -> Player | None:
    key = name.lower().replace(" ", "_").replace("-", "_").replace("'", "")
    if key in PLAYER_DATABASE:
        return PLAYER_DATABASE[key]
    for k, v in PLAYER_DATABASE.items():
        if v.name.lower() == name.lower():
            return v
    return None


def get_absence_flags(player_name: str) -> dict:
    """Return high-impact absence adjustments for a given player."""
    p = get_player(player_name)
    if not p:
        return {}
    return {
        "batting_adj": p.absence_batting_adj,
        "bowling_adj": p.absence_bowling_adj,
        "prob_adj": p.absence_prob_adj,
    }
