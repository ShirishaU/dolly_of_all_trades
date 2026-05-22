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
        t20_sr=190, batting_adj=20, batting_sr_trigger=180, batting_cut_no_sr=180, over_trigger=3,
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
        t20_sr=175, batting_adj=25, batting_sr_trigger=160, batting_cut_no_sr=160, over_trigger=2,
        bowling_adj=0, absence_batting_adj=-18, absence_bowling_adj=0, absence_prob_adj=-0.14,
        teams=["SRH", "Australia"], flags=[],
        notes="Former World #1. Explosive powerplay. Projection jumps 25 runs if SR 160+ after over 2.",
    ),
    "phil_salt": Player(
        "phil_salt", "Phil Salt", "England", "OPENER", "T1_EXPLOSIVE",
        t20_sr=165, batting_adj=15, batting_sr_trigger=155, batting_cut_no_sr=155, over_trigger=3,
        bowling_adj=0, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["KKR", "England"], flags=[],
        notes="World Top 5. SR 165 in T20Is. Add +15 runs to projection ceiling when set.",
    ),
    "jos_buttler": Player(
        "jos_buttler", "Jos Buttler", "England", "OPENER", "T1_EXPLOSIVE",
        t20_sr=163, batting_adj=15, batting_sr_trigger=155, batting_cut_no_sr=155, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-20, absence_bowling_adj=0, absence_prob_adj=-0.15,
        teams=["GT", "England"], flags=[],
        notes="Elite finisher + opener. SR 163 IPL 2025. Market underprices Buttler absence.",
    ),
    "fakhar_zaman": Player(
        "fakhar_zaman", "Fakhar Zaman", "Pakistan", "OPENER", "T1_EXPLOSIVE",
        t20_sr=143, batting_adj=15, batting_sr_trigger=150, batting_cut_no_sr=150, over_trigger=10,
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
    "ishan_kishan": Player(
        "ishan_kishan", "Ishan Kishan", "India", "OPENER", "T1_EXPLOSIVE",
        t20_sr=155, batting_adj=12, batting_sr_trigger=145, batting_cut_no_sr=150, over_trigger=2,
        bowling_adj=0, absence_batting_adj=-15, absence_bowling_adj=0, absence_prob_adj=-0.12,
        teams=["MI", "India"], flags=[],
        notes="World Top 3 T20I batter. Aggressive left-hander.",
    ),
    "tim_seifert": Player(
        "tim_seifert", "Tim Seifert", "New Zealand", "OPENER", "T1_EXPLOSIVE",
        t20_sr=148, batting_adj=12, batting_sr_trigger=145, batting_cut_no_sr=148, over_trigger=3,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["KKR", "BBL", "CPL"], flags=[],
        notes="125* in franchise cricket 2025. BBL and CPL. Explosive opener.",
    ),
    "nicholas_pooran": Player(
        "nicholas_pooran", "Nicholas Pooran", "West Indies", "TOP_ORDER", "T1_EXPLOSIVE",
        t20_sr=196, batting_adj=20, batting_sr_trigger=160, batting_cut_no_sr=160, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-18, absence_bowling_adj=0, absence_prob_adj=-0.14,
        teams=["LSG", "CPL", "ILT20"], flags=[],
        notes="Most runs in T20s 2025 — 1888 runs SR 163. Left-hand destroyer. Bats anywhere.",
    ),
    "quinton_de_kock": Player(
        "quinton_de_kock", "Quinton de Kock", "South Africa", "OPENER", "T1_EXPLOSIVE",
        t20_sr=148, batting_adj=12, batting_sr_trigger=145, batting_cut_no_sr=148, over_trigger=3,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["LSG", "SA20"], flags=[],
        notes="SA20 and IPL. Consistent 40s and 50s. Loss = projection drops 10 runs.",
    ),
    "rahmanullah_gurbaz": Player(
        "rahmanullah_gurbaz", "Rahmanullah Gurbaz", "Afghanistan", "OPENER", "T1_EXPLOSIVE",
        t20_sr=158, batting_adj=12, batting_sr_trigger=150, batting_cut_no_sr=155, over_trigger=2,
        bowling_adj=0, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["KKR", "ILT20", "CPL"], flags=[],
        notes="ILT20 and CPL. Explosive Afghanistan opener. Dangerous vs pace.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# TIER 1 — WORLD-CLASS MIDDLE ORDER POWER HITTERS
# ─────────────────────────────────────────────────────────────────────────────
TIER1_MIDDLE = {
    "suryakumar_yadav": Player(
        "suryakumar_yadav", "Suryakumar Yadav", "India", "MIDDLE_ORDER", "T1_POWER",
        t20_sr=168, batting_adj=20, batting_sr_trigger=180, batting_cut_no_sr=180, over_trigger=14,
        bowling_adj=0, absence_batting_adj=-15, absence_bowling_adj=0, absence_prob_adj=-0.12,
        teams=["MI", "India"], flags=["360_DEGREE"],
        notes="World's most innovative batter. SR 168 career. Set at over 14 + SR 180+: +20 runs.",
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
        t20_sr=158, batting_adj=15, batting_sr_trigger=155, batting_cut_no_sr=155, over_trigger=13,
        bowling_adj=0, absence_batting_adj=-15, absence_bowling_adj=0, absence_prob_adj=-0.12,
        teams=["SRH", "SA20"], flags=["ORANGE_CAP_2026"],
        notes="SRH key batter. Orange Cap 2026. 320 runs this IPL. Death hitter confirmed.",
    ),
    "tim_david": Player(
        "tim_david", "Tim David", "Australia", "FINISHER", "T1_POWER",
        t20_sr=190, batting_adj=25, batting_sr_trigger=180, batting_cut_no_sr=170, over_trigger=15,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["RCB", "Australia"], flags=["DEATH_SPECIALIST"],
        notes="World #1 T20I middle order by impact. SR 190. Any time over 15+: Cut ALL NO. +25 runs.",
    ),
    "glenn_maxwell": Player(
        "glenn_maxwell", "Glenn Maxwell", "Australia", "MIDDLE_ORDER", "T1_POWER",
        t20_sr=162, batting_adj=15, batting_sr_trigger=160, batting_cut_no_sr=160, over_trigger=10,
        bowling_adj=-8, absence_batting_adj=-15, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["RCB", "HYD_PSL", "Australia"], flags=["MAXWELL_ABSENT_KEY_FLAG"],
        notes="HYD PSL 2026. 70 off 37. Maxwell absent = key absence flag.",
    ),
    "rinku_singh": Player(
        "rinku_singh", "Rinku Singh", "India", "FINISHER", "T1_POWER",
        t20_sr=155, batting_adj=15, batting_sr_trigger=150, batting_cut_no_sr=155, over_trigger=17,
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
        teams=["KKR", "CPL"], flags=["DUAL_THREAT", "DEATH_SPECIALIST"],
        notes="CPL legend. Death destroyer. Any time batting over 15: +20 runs.",
    ),
    "liam_livingstone": Player(
        "liam_livingstone", "Liam Livingstone", "England", "MIDDLE_ORDER", "T1_POWER",
        t20_sr=158, batting_adj=15, batting_sr_trigger=150, batting_cut_no_sr=155, over_trigger=10,
        bowling_adj=-8, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["PBKS", "England"], flags=["BLAST_SPECIALIST"],
        notes="T20 Blast star. English conditions expert. Big sixes vs spin.",
    ),
    "tristan_stubbs": Player(
        "tristan_stubbs", "Tristan Stubbs", "South Africa", "MIDDLE_ORDER", "T1_POWER",
        t20_sr=137, batting_adj=10, batting_sr_trigger=135, batting_cut_no_sr=145, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["DC", "SA20"], flags=[],
        notes="SA20 star. 900+ runs in 2025 T20s. Rising rapidly.",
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
    "virat_kohli": Player(
        "virat_kohli", "Virat Kohli", "India", "TOP_ORDER", "T2",
        t20_sr=136, batting_adj=8, batting_sr_trigger=145, batting_cut_no_sr=160, over_trigger=15,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["RCB", "India"], flags=["ANCHOR"],
        notes="Anchor batter. Rarely explosive early. +8 runs late innings when set.",
    ),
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
        teams=["IU_PSL", "CSK"], flags=["ANCHOR"],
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
        t20_sr=115, batting_adj=0, batting_sr_trigger=130, batting_cut_no_sr=150, over_trigger=99,
        bowling_adj=-12, absence_batting_adj=0, absence_bowling_adj=10, absence_prob_adj=-0.10,
        teams=["IU_PSL", "Pakistan"], flags=["WICKET_CLUSTER"],
        notes="IU captain/spin. When Shadab fires = wickets in clusters = IU win signal.",
    ),
    "moeen_ali": Player(
        "moeen_ali", "Moeen Ali", "England", "ALL_ROUNDER", "T2",
        t20_sr=130, batting_adj=8, batting_sr_trigger=140, batting_cut_no_sr=155, over_trigger=12,
        bowling_adj=-10, absence_batting_adj=-5, absence_bowling_adj=8, absence_prob_adj=-0.06,
        teams=["KK_PSL", "England"], flags=["SPIN_BOTH_ENDS"],
        notes="KK PSL batter/spin. Spin both ends signal when Moeen + Abrar together.",
    ),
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
        teams=["LSG", "BBL", "Australia"], flags=["DUAL_THREAT"],
        notes="Aggressive all-rounder. Standard outlier at 155+ SR.",
    ),
    "rovman_powell": Player(
        "rovman_powell", "Rovman Powell", "West Indies", "MIDDLE_ORDER", "T2",
        t20_sr=162, batting_adj=15, batting_sr_trigger=155, batting_cut_no_sr=158, over_trigger=15,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["CPL", "West Indies"], flags=["DEATH_SPECIALIST"],
        notes="CPL death specialist. SR 162. When he enters death overs = +15 runs projection.",
    ),
    "faf_du_plessis": Player(
        "faf_du_plessis", "Faf du Plessis", "South Africa", "TOP_ORDER", "T2",
        t20_sr=135, batting_adj=0, batting_sr_trigger=145, batting_cut_no_sr=155, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["RCB", "SA20"], flags=["ANCHOR"],
        notes="SA20 anchor. Experienced T20 batter. No extreme variable.",
    ),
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
        t20_sr=145, batting_adj=10, batting_sr_trigger=148, batting_cut_no_sr=152, over_trigger=15,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["KK_PSL", "Pakistan"], flags=[],
        notes="PSL power hitter. SR 145. 236 runs this PSL.",
    ),
    "usman_khan": Player(
        "usman_khan", "Usman Khan", "Pakistan", "MIDDLE_ORDER", "T2",
        t20_sr=158, batting_adj=15, batting_sr_trigger=155, batting_cut_no_sr=158, over_trigger=15,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["HYD_PSL", "Pakistan"], flags=["DEATH_SPECIALIST"],
        notes="101 last PSL game. Death hitter. When set at death = +15 runs.",
    ),
    "sahibzada_farhan": Player(
        "sahibzada_farhan", "Sahibzada Farhan", "Pakistan", "OPENER", "T2",
        t20_sr=148, batting_adj=10, batting_sr_trigger=145, batting_cut_no_sr=152, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["MS_PSL", "Pakistan"], flags=["ANCHOR"],
        notes="MS PSL anchor. 249 runs this season. Loss = projection drops 12 runs.",
    ),
    "dewald_brevis": Player(
        "dewald_brevis", "Dewald Brevis", "South Africa", "MIDDLE_ORDER", "T2",
        t20_sr=170, batting_adj=15, batting_sr_trigger=165, batting_cut_no_sr=168, over_trigger=10,
        bowling_adj=0, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["MI", "SA20"], flags=["OUTLIER"],
        notes="Returning star. 125 off 56 vs Australia 2025. If set = outlier threshold.",
    ),
    "sanju_samson": Player(
        "sanju_samson", "Sanju Samson", "India", "WK_BATTER", "T2",
        t20_sr=148, batting_adj=10, batting_sr_trigger=145, batting_cut_no_sr=152, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["RR", "India"], flags=[],
        notes="RR captain. 192 runs this season. Loss = -12 runs projection.",
    ),
    "rishabh_pant": Player(
        "rishabh_pant", "Rishabh Pant", "India", "WK_BATTER", "T2",
        t20_sr=148, batting_adj=10, batting_sr_trigger=145, batting_cut_no_sr=152, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["DC", "LSG", "India"], flags=["CHECK_FORM"],
        notes="DC/LSG captain. Inconsistent this season. Check form before entry.",
    ),
    "rohit_sharma": Player(
        "rohit_sharma", "Rohit Sharma", "India", "OPENER", "T2",
        t20_sr=140, batting_adj=8, batting_sr_trigger=145, batting_cut_no_sr=158, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.10,
        teams=["MI", "India"], flags=["ANCHOR"],
        notes="Opening anchor. MI top order weakened when absent.",
    ),
    "aiden_markram": Player(
        "aiden_markram", "Aiden Markram", "South Africa", "TOP_ORDER", "T2",
        t20_sr=138, batting_adj=8, batting_sr_trigger=140, batting_cut_no_sr=152, over_trigger=12,
        bowling_adj=-6, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["SRH", "SA20"], flags=[],
        notes="SA20 captain. Consistent 40-60s. Set over 12 = +8 runs.",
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
        t20_sr=130, batting_adj=5, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-20, absence_batting_adj=0, absence_bowling_adj=18, absence_prob_adj=0.14,
        teams=["GT", "Afghanistan"], flags=["WORN_PITCH_DEVASTATOR"],
        notes="World's best T20 spinner. Economy under 6 guaranteed. Worn pitch: -20 runs.",
    ),
    "wanindu_hasaranga": Player(
        "wanindu_hasaranga", "Wanindu Hasaranga", "Sri Lanka", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-15, absence_batting_adj=0, absence_bowling_adj=12, absence_prob_adj=0.10,
        teams=["RCB", "Sri Lanka"], flags=["DEATH_WICKET_SPECIALIST"],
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
        teams=["PZ_PSL", "Pakistan"], flags=["KARACHI_SPECIALIST"],
        notes="PZ PSL. Most wickets PSL 2026. Muqeem bowling Karachi: -15 runs.",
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
        teams=["PBKS", "England"], flags=["DUAL_THREAT"],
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
        t20_sr=136, batting_adj=8, batting_sr_trigger=138, batting_cut_no_sr=150, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["LSG", "India"], flags=["ANCHOR"],
        notes="LSG captain-keeper. Steady opener. LSG top order significantly weaker without him.",
    ),
    "shubman_gill": Player(
        "shubman_gill", "Shubman Gill", "India", "OPENER", "T2",
        t20_sr=148, batting_adj=10, batting_sr_trigger=145, batting_cut_no_sr=155, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["GT", "India"], flags=[],
        notes="GT captain. Consistent 40-70 scorer. SR 148 in IPL. GT weakened if absent.",
    ),
    "sanju_samson": Player(
        "sanju_samson", "Sanju Samson", "India", "OPENER", "T1_EXPLOSIVE",
        t20_sr=168, batting_adj=18, batting_sr_trigger=160, batting_cut_no_sr=165, over_trigger=4,
        bowling_adj=0, absence_batting_adj=-18, absence_bowling_adj=0, absence_prob_adj=-0.13,
        teams=["RR", "India"], flags=["BIMODAL"],
        notes="RR captain-keeper. Explosive on day. Bimodal: big score or cheap dismissal.",
    ),
    "yashasvi_jaiswal": Player(
        "yashasvi_jaiswal", "Yashasvi Jaiswal", "India", "OPENER", "T1_EXPLOSIVE",
        t20_sr=163, batting_adj=18, batting_sr_trigger=155, batting_cut_no_sr=160, over_trigger=3,
        bowling_adj=0, absence_batting_adj=-20, absence_bowling_adj=0, absence_prob_adj=-0.14,
        teams=["RR", "India"], flags=["OVER_1_SIGNAL"],
        notes="RR opener. IPL 2024 record-breaker. SR 163+. PP pace signal key.",
    ),
    "faf_du_plessis": Player(
        "faf_du_plessis", "Faf du Plessis", "South Africa", "OPENER", "T2",
        t20_sr=142, batting_adj=10, batting_sr_trigger=142, batting_cut_no_sr=152, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.08,
        teams=["RCB", "SA20"], flags=[],
        notes="RCB captain. Consistent opener. RCB top order weaker without him.",
    ),
    "virat_kohli": Player(
        "virat_kohli", "Virat Kohli", "India", "TOP_ORDER", "T2",
        t20_sr=139, batting_adj=12, batting_sr_trigger=140, batting_cut_no_sr=150, over_trigger=10,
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
        t20_sr=136, batting_adj=8, batting_sr_trigger=138, batting_cut_no_sr=150, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-10, absence_bowling_adj=0, absence_prob_adj=-0.07,
        teams=["CSK", "India"], flags=[],
        notes="CSK opener-captain. Consistent 40-60 scorer. CSK weakened at top without him.",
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
        t20_sr=138, batting_adj=5, batting_sr_trigger=138, batting_cut_no_sr=150, over_trigger=14,
        bowling_adj=-7, absence_batting_adj=-4, absence_bowling_adj=6, absence_prob_adj=-0.04,
        teams=["SRH", "India"], flags=["DUAL_THREAT"],
        notes="SRH off-spin all-rounder. Powerplay restrictions specialist.",
    ),
}

# ─────────────────────────────────────────────────────────────────────────────
# T20 BLAST / COUNTY PLAYERS  (added May 2026 — Surrey vs Lancashire XI audit)
# Covers key overseas stars + England internationals active in the 2026 Blast.
# ─────────────────────────────────────────────────────────────────────────────
T20_BLAST_PLAYERS = {
    # ── Surrey ────────────────────────────────────────────────────────────────
    "sean_abbott": Player(
        "sean_abbott", "Sean Abbott", "Australia", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-9, absence_batting_adj=0, absence_bowling_adj=8, absence_prob_adj=0.06,
        teams=["Surrey", "NSW", "Australia"], flags=["SWING_BOWLER"],
        notes="Surrey overseas pace. BBL regular. Swing + seam in English conditions. -9 runs when firing.",
    ),
    "daniel_worrall": Player(
        "daniel_worrall", "Daniel Worrall", "Australia", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.05,
        teams=["Surrey", "South Australia", "Australia"], flags=[],
        notes="Surrey overseas seamer. Economy ~7.5 county T20. Quality second pace option.",
    ),
    "reece_topley": Player(
        "reece_topley", "Reece Topley", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.05,
        teams=["Surrey", "England"], flags=["SWING_BOWLER"],
        notes="Left-arm swing. England international. Powerplay specialist for Surrey.",
    ),
    "tom_curran": Player(
        "tom_curran", "Tom Curran", "England", "ALL_ROUNDER", "T2",
        t20_sr=135, batting_adj=5, batting_sr_trigger=138, batting_cut_no_sr=152, over_trigger=15,
        bowling_adj=-6, absence_batting_adj=-3, absence_bowling_adj=5, absence_prob_adj=-0.03,
        teams=["Surrey", "England"], flags=[],
        notes="Surrey pace all-rounder. Lower-order hitting + death bowling. Economy ~8.5.",
    ),
    "rory_burns": Player(
        "rory_burns", "Rory Burns", "England", "OPENER", "T2",
        t20_sr=130, batting_adj=5, batting_sr_trigger=135, batting_cut_no_sr=148, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-5, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Surrey"], flags=[],
        notes="Surrey county opener. Left-hand. Steadier than explosive — anchor role.",
    ),
    "will_jacks": Player(
        "will_jacks", "Will Jacks", "England", "TOP_ORDER", "T2",
        t20_sr=152, batting_adj=10, batting_sr_trigger=148, batting_cut_no_sr=158, over_trigger=8,
        bowling_adj=-5, absence_batting_adj=-8, absence_bowling_adj=4, absence_prob_adj=-0.06,
        teams=["Surrey", "England"], flags=["BLAST_SPECIALIST"],
        notes="Surrey #3. Off-spin part-timer + explosive middle-order bat. T20 Blast regular.",
    ),
    "dan_lawrence": Player(
        "dan_lawrence", "Dan Lawrence", "England", "TOP_ORDER", "T2",
        t20_sr=142, batting_adj=8, batting_sr_trigger=140, batting_cut_no_sr=152, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-6, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["Surrey", "England"], flags=[],
        notes="Surrey batter. England international. Consistent 30-50 scorer in county T20.",
    ),
    "ollie_pope": Player(
        "ollie_pope", "Ollie Pope", "England", "TOP_ORDER", "T2",
        t20_sr=145, batting_adj=8, batting_sr_trigger=142, batting_cut_no_sr=155, over_trigger=8,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["Surrey", "England"], flags=[],
        notes="Surrey #3-4. England test star. When available in Blast = quality middle order.",
    ),
    "matthew_hurst": Player(
        "matthew_hurst", "Matthew Hurst", "England", "WK_BATTER", "KEEPER",
        t20_sr=128, batting_adj=0, batting_sr_trigger=135, batting_cut_no_sr=150, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Surrey"], flags=[],
        notes="Surrey wicketkeeper. Lower-middle order. Limited T20 impact.",
    ),
    "jordan_clark": Player(
        "jordan_clark", "Jordan Clark", "England", "ALL_ROUNDER", "T2",
        t20_sr=140, batting_adj=6, batting_sr_trigger=140, batting_cut_no_sr=155, over_trigger=14,
        bowling_adj=-5, absence_batting_adj=-4, absence_bowling_adj=4, absence_prob_adj=-0.03,
        teams=["Surrey", "England"], flags=[],
        notes="Surrey seam all-rounder. Death bowling + lower-order hitting. Economy ~9.",
    ),
    "laurie_evans": Player(
        "laurie_evans", "Laurie Evans", "England", "MIDDLE_ORDER", "T2",
        t20_sr=140, batting_adj=6, batting_sr_trigger=140, batting_cut_no_sr=155, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-4, absence_bowling_adj=0, absence_prob_adj=-0.03,
        teams=["Surrey"], flags=[],
        notes="Surrey middle order. County T20 specialist. Reliable 25-45 scorer.",
    ),

    # ── Lancashire ────────────────────────────────────────────────────────────
    "ben_mcdermott": Player(
        "ben_mcdermott", "Ben McDermott", "Australia", "OPENER", "T1_POWER",
        t20_sr=150, batting_adj=15, batting_sr_trigger=145, batting_cut_no_sr=152, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-15, absence_bowling_adj=0, absence_prob_adj=-0.12,
        teams=["Lancashire", "Hobart Hurricanes", "Australia"], flags=["BLAST_SPECIALIST"],
        notes="Lancashire overseas opener. BBL superstar. Franchise T20 specialist. SR 150+. Key absence signal.",
    ),
    "saqib_mahmood": Player(
        "saqib_mahmood", "Saqib Mahmood", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-12, absence_batting_adj=0, absence_bowling_adj=10, absence_prob_adj=0.08,
        teams=["Lancashire", "England"], flags=["SWING_BOWLER", "POWERPLAY_SPECIALIST"],
        notes="Lancashire #1 pace. England international. Key powerplay wicket threat. -12 runs when firing.",
    ),
    "joseph_moores": Player(
        "joseph_moores", "Joseph Moores", "England", "WK_BATTER", "KEEPER",
        t20_sr=130, batting_adj=3, batting_sr_trigger=135, batting_cut_no_sr=148, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Lancashire"], flags=[],
        notes="Lancashire wicketkeeper-batter. Steady lower-middle order contribution.",
    ),
    "paul_coughlin": Player(
        "paul_coughlin", "Paul Coughlin", "England", "ALL_ROUNDER", "T2",
        t20_sr=138, batting_adj=5, batting_sr_trigger=138, batting_cut_no_sr=152, over_trigger=14,
        bowling_adj=-5, absence_batting_adj=-3, absence_bowling_adj=4, absence_prob_adj=-0.03,
        teams=["Lancashire"], flags=[],
        notes="Lancashire seam all-rounder. Death bowling + useful lower-order bat.",
    ),

    # ── Other key Blast overseas / England internationals ─────────────────────
    "jofra_archer": Player(
        "jofra_archer", "Jofra Archer", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-18, absence_batting_adj=0, absence_bowling_adj=15, absence_prob_adj=0.12,
        teams=["Sussex", "MI", "England"], flags=["SWING_BOWLER", "POWERPLAY_SPECIALIST"],
        notes="Sussex #1 overseas. England T20I #1 pace. Elite powerplay + death threat. -18 runs.",
    ),
    "yuzvendra_chahal": Player(
        "yuzvendra_chahal", "Yuzvendra Chahal", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-14, absence_batting_adj=0, absence_bowling_adj=12, absence_prob_adj=0.10,
        teams=["Northamptonshire", "RR", "India"], flags=["WORN_PITCH_DEVASTATOR"],
        notes="Northants overseas legspin. Elite on wearing English pitches. Economy sub-7. -14 runs.",
    ),
    "adam_zampa": Player(
        "adam_zampa", "Adam Zampa", "Australia", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-12, absence_batting_adj=0, absence_bowling_adj=10, absence_prob_adj=0.08,
        teams=["Hampshire", "RCB", "Australia"], flags=["WORN_PITCH_DEVASTATOR"],
        notes="Hampshire overseas legspinner. Economy ~7. Key wicket-taker on county pitches.",
    ),
    "rahul_chahar": Player(
        "rahul_chahar", "Rahul Chahar", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.05,
        teams=["MI", "India"], flags=[],
        notes="IPL legspinner. Not in any Blast 2026 squad — kept for IPL record accuracy.",
    ),
    "imad_wasim": Player(
        "imad_wasim", "Imad Wasim", "Pakistan", "ALL_ROUNDER", "T2",
        t20_sr=128, batting_adj=5, batting_sr_trigger=130, batting_cut_no_sr=145, over_trigger=14,
        bowling_adj=-7, absence_batting_adj=-3, absence_bowling_adj=6, absence_prob_adj=-0.04,
        teams=["Glamorgan", "Pakistan"], flags=["DUAL_THREAT"],
        notes="Glamorgan overseas left-arm spin all-rounder. Economy ~7. Wicket-taker on turning pitches.",
    ),
    "rehan_ahmed": Player(
        "rehan_ahmed", "Rehan Ahmed", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.05,
        teams=["Leicestershire", "England"], flags=["MYSTERY_SPIN"],
        notes="Leicestershire legspinner. England youngest T20I bowler. Mystery action.",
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
