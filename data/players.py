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
        teams=["Surrey", "England", "GT"], flags=["POWERPLAY_SPECIALIST", "BLAST_SPECIALIST"],
        notes="Surrey #1 opener. England franchise superstar. SR 158+, 40-ball 70s a specialty.",
    ),
    "sam_curran": Player(
        "sam_curran", "Sam Curran", "England", "ALL_ROUNDER", "T1_POWER",
        t20_sr=140, batting_adj=10, batting_sr_trigger=138, batting_cut_no_sr=152, over_trigger=14,
        bowling_adj=-10, absence_batting_adj=-10, absence_bowling_adj=8, absence_prob_adj=-0.08,
        teams=["Surrey", "England", "PBKS"], flags=["DUAL_THREAT", "SWING_BOWLER"],
        notes="Surrey IPL megastar pace all-rounder. Left-arm swing + explosive lower-order bat. SR 140.",
    ),
    "mitch_santner": Player(
        "mitch_santner", "Mitch Santner", "New Zealand", "ALL_ROUNDER", "T2",
        t20_sr=125, batting_adj=5, batting_sr_trigger=128, batting_cut_no_sr=142, over_trigger=15,
        bowling_adj=-10, absence_batting_adj=-5, absence_bowling_adj=8, absence_prob_adj=0.06,
        teams=["Surrey", "New Zealand", "CSK"], flags=["DUAL_THREAT"],
        notes="Surrey NZ overseas. Left-arm spin all-rounder. Economy ~7.5, key powerplay/death option.",
    ),
    "adam_zampa": Player(
        "adam_zampa", "Adam Zampa", "Australia", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-12, absence_batting_adj=0, absence_bowling_adj=10, absence_prob_adj=0.08,
        teams=["Surrey", "RCB", "Australia"], flags=["WORN_PITCH_DEVASTATOR"],
        notes="Surrey overseas legspinner. Economy ~7. Key wicket-taker on county pitches. -12 runs.",
    ),
    "rahul_chahar": Player(
        "rahul_chahar", "Rahul Chahar", "India", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-9, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.06,
        teams=["Surrey", "MI", "India"], flags=["MYSTERY_SPIN"],
        notes="Surrey India overseas legspinner. Mystery action, googly threat. County debut 2026.",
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
        teams=["Surrey", "England", "RCB"], flags=["DEATH_SPECIALIST"],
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
        teams=["Surrey", "England"], flags=["BLAST_SPECIALIST"],
        notes="Surrey #3. Off-spin part-timer + explosive middle-order bat. T20 Blast regular.",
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
        t20_sr=135, batting_adj=5, batting_sr_trigger=138, batting_cut_no_sr=152, over_trigger=15,
        bowling_adj=-6, absence_batting_adj=-3, absence_bowling_adj=5, absence_prob_adj=-0.03,
        teams=["Surrey", "England"], flags=[],
        notes="Surrey pace all-rounder. Lower-order hitting + death bowling. Economy ~8.5.",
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

    # ══════════════════════════════════════════════════════════════════════════
    # LANCASHIRE  (overseas: Jos Buttler, Liam Livingstone, Ashton Turner)
    # ══════════════════════════════════════════════════════════════════════════
    "jos_buttler": Player(
        "jos_buttler", "Jos Buttler", "England", "OPENER", "T1_EXPLOSIVE",
        t20_sr=150, batting_adj=20, batting_sr_trigger=145, batting_cut_no_sr=158, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-20, absence_bowling_adj=0, absence_prob_adj=-0.16,
        teams=["Lancashire", "England", "RR"], flags=["POWERPLAY_SPECIALIST", "BLAST_SPECIALIST"],
        notes="Lancashire #1. World's best T20 batter and WK. Any big total starts with Buttler.",
    ),
    "liam_livingstone": Player(
        "liam_livingstone", "Liam Livingstone", "England", "MIDDLE_ORDER", "T1_POWER",
        t20_sr=162, batting_adj=18, batting_sr_trigger=152, batting_cut_no_sr=165, over_trigger=10,
        bowling_adj=-8, absence_batting_adj=-15, absence_bowling_adj=6, absence_prob_adj=-0.12,
        teams=["Lancashire", "England", "PBKS"], flags=["DUAL_THREAT", "BLAST_SPECIALIST"],
        notes="Lancashire #3-4. Elite T20 power hitter + legspin/off-spin. SR 162+. Missing = -12% prob.",
    ),
    "phil_salt": Player(
        "phil_salt", "Phil Salt", "England", "OPENER", "T1_EXPLOSIVE",
        t20_sr=155, batting_adj=16, batting_sr_trigger=148, batting_cut_no_sr=158, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-14, absence_bowling_adj=0, absence_prob_adj=-0.11,
        teams=["Lancashire", "England", "DC"], flags=["POWERPLAY_SPECIALIST"],
        notes="Lancashire WK opener. England T20I regular. Franchise powerplay destroyer. SR 155+.",
    ),
    "ashton_turner": Player(
        "ashton_turner", "Ashton Turner", "Australia", "MIDDLE_ORDER", "T2",
        t20_sr=142, batting_adj=10, batting_sr_trigger=140, batting_cut_no_sr=155, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-8, absence_bowling_adj=0, absence_prob_adj=-0.06,
        teams=["Lancashire", "Australia"], flags=["BLAST_SPECIALIST"],
        notes="Lancashire Australia overseas finisher. T20 specialist batter. Death overs expert.",
    ),
    "saqib_mahmood": Player(
        "saqib_mahmood", "Saqib Mahmood", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-12, absence_batting_adj=0, absence_bowling_adj=10, absence_prob_adj=0.08,
        teams=["Lancashire", "England"], flags=["SWING_BOWLER", "POWERPLAY_SPECIALIST"],
        notes="Lancashire #1 pace. England international. Key powerplay wicket threat. -12 runs.",
    ),
    "joseph_moores": Player(
        "joseph_moores", "Joseph Moores", "England", "WK_BATTER", "KEEPER",
        t20_sr=130, batting_adj=3, batting_sr_trigger=135, batting_cut_no_sr=148, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Lancashire"], flags=[],
        notes="Lancashire reserve WK-batter. Steady lower-middle order contribution.",
    ),
    "matthew_hurst": Player(
        "matthew_hurst", "Matty Hurst", "England", "WK_BATTER", "KEEPER",
        t20_sr=128, batting_adj=0, batting_sr_trigger=135, batting_cut_no_sr=150, over_trigger=12,
        bowling_adj=0, absence_batting_adj=-3, absence_bowling_adj=0, absence_prob_adj=-0.02,
        teams=["Lancashire"], flags=[],
        notes="Lancashire wicketkeeper. Lower-middle order. Limited T20 impact.",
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
        "jonny_bairstow", "Jonny Bairstow", "England", "OPENER", "T1_POWER",
        t20_sr=145, batting_adj=14, batting_sr_trigger=140, batting_cut_no_sr=155, over_trigger=6,
        bowling_adj=0, absence_batting_adj=-12, absence_bowling_adj=0, absence_prob_adj=-0.09,
        teams=["Yorkshire", "England", "SRH"], flags=["POWERPLAY_SPECIALIST"],
        notes="Yorkshire WK opener. Franchise superstar. Powerplay destroyer SR 145+.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # DURHAM  (overseas: Bas de Leede, Jimmy Neesham)
    # ══════════════════════════════════════════════════════════════════════════
    "ben_stokes": Player(
        "ben_stokes", "Ben Stokes", "England", "ALL_ROUNDER", "T1_POWER",
        t20_sr=145, batting_adj=12, batting_sr_trigger=142, batting_cut_no_sr=158, over_trigger=12,
        bowling_adj=-8, absence_batting_adj=-10, absence_bowling_adj=6, absence_prob_adj=-0.08,
        teams=["Durham", "England", "RR"], flags=["DUAL_THREAT"],
        notes="Durham England captain. Aggressive finisher + seam bowling. Test-focused so availability varies.",
    ),
    "mark_wood": Player(
        "mark_wood", "Mark Wood", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-14, absence_batting_adj=0, absence_bowling_adj=12, absence_prob_adj=0.10,
        teams=["Durham", "England", "LSG"], flags=["POWERPLAY_SPECIALIST"],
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
        teams=["Durham"], flags=[],
        notes="Durham seam all-rounder. Death bowling + useful lower-order bat.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # NOTTS OUTLAWS  (overseas: Ishan Kishan, Moises Henriques, Ben Duckett)
    # ══════════════════════════════════════════════════════════════════════════
    "ishan_kishan": Player(
        "ishan_kishan", "Ishan Kishan", "India", "OPENER", "T1_POWER",
        t20_sr=148, batting_adj=16, batting_sr_trigger=145, batting_cut_no_sr=155, over_trigger=5,
        bowling_adj=0, absence_batting_adj=-14, absence_bowling_adj=0, absence_prob_adj=-0.11,
        teams=["Notts", "India", "MI"], flags=["POWERPLAY_SPECIALIST"],
        notes="Notts India WK opener. Elite franchise batter. Powerplay destroyer, SR 148+.",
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
        teams=["Warwickshire", "England", "CSK"], flags=["DUAL_THREAT"],
        notes="Warwickshire England star. Off-spin + explosive bat. SR 148, franchise legend.",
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
        teams=["Hampshire", "India", "MI"], flags=["BLAST_SPECIALIST"],
        notes="Hampshire India overseas #4. MI and India T20I star. SR 152+, consistent big scorer.",
    ),
    "dewald_brevis": Player(
        "dewald_brevis", "Dewald Brevis", "South Africa", "TOP_ORDER", "T1_EXPLOSIVE",
        t20_sr=172, batting_adj=18, batting_sr_trigger=162, batting_cut_no_sr=172, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-16, absence_bowling_adj=0, absence_prob_adj=-0.13,
        teams=["Hampshire", "South Africa", "MI"], flags=["POWERPLAY_SPECIALIST"],
        notes="Hampshire SA overseas. Baby AB de Villiers. SR 172+. One of world's best T20 hitters.",
    ),
    "washington_sundar": Player(
        "washington_sundar", "Washington Sundar", "India", "ALL_ROUNDER", "T2",
        t20_sr=132, batting_adj=8, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=14,
        bowling_adj=-9, absence_batting_adj=-6, absence_bowling_adj=7, absence_prob_adj=-0.05,
        teams=["Hampshire", "India", "SRH"], flags=["DUAL_THREAT"],
        notes="Hampshire India overseas off-spin all-rounder. Economy ~7, lower-order hitting SR 132.",
    ),
    "james_vince": Player(
        "james_vince", "James Vince", "England", "OPENER", "T2",
        t20_sr=138, batting_adj=8, batting_sr_trigger=135, batting_cut_no_sr=150, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-7, absence_bowling_adj=0, absence_prob_adj=-0.05,
        teams=["Hampshire", "England"], flags=["BLAST_SPECIALIST"],
        notes="Hampshire captain. Elegant opener, big Blast presence. SR 138, consistent 40-60 scorer.",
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
        teams=["Essex", "India", "DC"], flags=["DUAL_THREAT"],
        notes="Essex India overseas. Lord Shardul — wickets anywhere in innings. Economy ~9.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # GLOUCESTERSHIRE  (overseas: Cameron Green, Dawid Malan)
    # ══════════════════════════════════════════════════════════════════════════
    "cameron_green": Player(
        "cameron_green", "Cameron Green", "Australia", "ALL_ROUNDER", "T1_POWER",
        t20_sr=158, batting_adj=16, batting_sr_trigger=150, batting_cut_no_sr=162, over_trigger=10,
        bowling_adj=-8, absence_batting_adj=-14, absence_bowling_adj=6, absence_prob_adj=-0.11,
        teams=["Gloucestershire", "Australia", "MI"], flags=["DUAL_THREAT", "BLAST_SPECIALIST"],
        notes="Gloucestershire Australia overseas. MI record buy. SR 158+ big hitter + seam. Major signal.",
    ),
    "dawid_malan": Player(
        "dawid_malan", "Dawid Malan", "South Africa", "OPENER", "T2",
        t20_sr=132, batting_adj=7, batting_sr_trigger=130, batting_cut_no_sr=148, over_trigger=7,
        bowling_adj=0, absence_batting_adj=-6, absence_bowling_adj=0, absence_prob_adj=-0.04,
        teams=["Yorkshire", "South Africa", "England"], flags=[],  # All Squads tab: Yorkshire (not Gloucestershire)
        notes="Gloucestershire SA opener. Former world #1 T20I batter. SR 132, methodical.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # GLAMORGAN  (overseas: Marnus Labuschagne, Imad Wasim)
    # ══════════════════════════════════════════════════════════════════════════
    "marnus_labuschagne": Player(
        "marnus_labuschagne", "Marnus Labuschagne", "Australia", "TOP_ORDER", "T2",
        t20_sr=128, batting_adj=6, batting_sr_trigger=130, batting_cut_no_sr=145, over_trigger=9,
        bowling_adj=-4, absence_batting_adj=-6, absence_bowling_adj=3, absence_prob_adj=-0.04,
        teams=["Glamorgan", "Australia"], flags=[],
        notes="Glamorgan Australia overseas. World #1 test batter. T20 steady rather than explosive.",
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
        teams=["Northamptonshire", "RR", "India"], flags=["WORN_PITCH_DEVASTATOR"],
        notes="Northants India overseas legspin. Elite on wearing English pitches. Economy sub-7.",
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
        teams=["Middlesex", "New Zealand", "GT"], flags=[],
        notes="Middlesex NZ overseas. World-class #3-4. Technically superb, SR 128 but consistent.",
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
        t20_sr=126, batting_adj=6, batting_sr_trigger=128, batting_cut_no_sr=142, over_trigger=7,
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
    "rehan_ahmed": Player(
        "rehan_ahmed", "Rehan Ahmed", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-8, absence_batting_adj=0, absence_bowling_adj=7, absence_prob_adj=0.05,
        teams=["Leicestershire", "England"], flags=["MYSTERY_SPIN"],
        notes="Leicestershire legspinner. England youngest T20I bowler. Mystery action.",
    ),

    # ══════════════════════════════════════════════════════════════════════════
    # SUSSEX SHARKS  (overseas: Jofra Archer)
    # ══════════════════════════════════════════════════════════════════════════
    "jofra_archer": Player(
        "jofra_archer", "Jofra Archer", "England", "BOWLER", "BOWLER",
        t20_sr=0, batting_adj=0, batting_sr_trigger=0, batting_cut_no_sr=0, over_trigger=99,
        bowling_adj=-18, absence_batting_adj=0, absence_bowling_adj=15, absence_prob_adj=0.12,
        teams=["Sussex", "MI", "England"], flags=["SWING_BOWLER", "POWERPLAY_SPECIALIST"],
        notes="Sussex England T20I #1 pace. Elite powerplay + death threat. -18 runs when firing.",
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
