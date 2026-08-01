"""
Team batting & win-rate statistics.

Two tables:
  CURRENT_SEASON_STATS  – current edition only (IPL 2026, PSL 2026, etc.)
                          Fallback only — dynamic stats from cricsheet DB take priority.
  TEAM_STATS            – multi-year aggregate (2024–2026, 1,284 matches)
                          Used as fallback prior and for ML/backtester training.

Fields per team:
  avg    – average first-innings score when batting first
  bat_w  – bat-first win rate (0–1)
  chs_w  – chase win rate (0–1)
  n_bat  – number of bat-first games (confidence weight)
  n_chs  – number of chase games (confidence weight)
"""
import json
import time
from pathlib import Path

# ---------------------------------------------------------------------------
# CURRENT SEASON stats — updated at the start of each new league season.
# These are the ONLY stats used in live match predictions when n_bat >= 5.
# Historical TEAM_STATS below is the fallback prior and is used for ML training.
#
# Update procedure each new season:
#   1. Run the backtester filtered to the new season year.
#   2. Copy team averages and win rates here with the new n_bat/n_chs counts.
#   3. Bump _CURRENT_SEASON_LABEL to the new season string.
# ---------------------------------------------------------------------------
from datetime import datetime as _dt_label
_CURRENT_SEASON_LABEL = str(_dt_label.now().year)  # was hardcoded "2026"

# IPL 2026 — verified from cricsheet ball-by-ball data (74 matches, full season May 2026)
# Actual results, no blending — full season sample is reliable.
# Previous entry was based on ~50 matches; updated to full 74-match season.
CURRENT_SEASON_STATS: dict[str, dict] = {
    # CSK: bat_w 0.500→0.375 (3/8 bat-first), chs_w 0.500→0.429 (3/7 chases)
    "chennai super kings":         dict(avg=184.0, bat_w=0.375, chs_w=0.429, n_bat=8,  n_chs=7),
    # DC: avg 163→168, bat_w 0.000→0.200 (was n=3 extreme), chs_w 0.571→0.667
    "delhi capitals":              dict(avg=168.0, bat_w=0.200, chs_w=0.667, n_bat=5,  n_chs=9),
    # GT: bat_w 0.333→0.714 (5/7) — was massively wrong (n=3 extreme). avg 198→205.
    "gujarat titans":              dict(avg=205.0, bat_w=0.714, chs_w=0.500, n_bat=7,  n_chs=10),
    # KKR: avg 186→196, bat_w 0.000→0.167 (was n=3 extreme), chs_w 0.500→0.625
    "kolkata knight riders":       dict(avg=196.0, bat_w=0.167, chs_w=0.625, n_bat=6,  n_chs=8),
    # LSG: avg 179→188, bat_w 0.200→0.125 (1/8 bat-first wins — struggling)
    "lucknow super giants":        dict(avg=188.0, bat_w=0.125, chs_w=0.500, n_bat=8,  n_chs=6),
    # MI: avg 191→177 (was overestimated), bat_w 0.200→0.125 (1/8 bat-first)
    "mumbai indians":              dict(avg=177.0, bat_w=0.125, chs_w=0.429, n_bat=8,  n_chs=7),
    # PBKS: avg 210 unchanged, bat_w 0.333→0.200 (1/5), chs_w 0.833→0.750 (6/8)
    "punjab kings":                dict(avg=210.0, bat_w=0.200, chs_w=0.750, n_bat=5,  n_chs=8),
    # RR: bat_w 0.500→0.556, chs_w 0.375→0.667 (4/6) — was wrong (old BUG 13 normalisation)
    "rajasthan royals":            dict(avg=196.0, bat_w=0.556, chs_w=0.667, n_bat=9,  n_chs=6),
    # RCB: avg 212→219, bat_w 0.400→0.625 (5/8), chs_w 0.800→0.750 (6/8)
    "royal challengers bengaluru": dict(avg=219.0, bat_w=0.625, chs_w=0.750, n_bat=8,  n_chs=8),
    "royal challengers bangalore": dict(avg=219.0, bat_w=0.625, chs_w=0.750, n_bat=8,  n_chs=8),
    # SRH: chs_w 1.000→0.600 — was based on n=2 (extreme/unreliable). Now n=5: 3/5.
    "sunrisers hyderabad":         dict(avg=211.0, bat_w=0.600, chs_w=0.600, n_bat=10, n_chs=5),
    # ── PSL 2025+2026 combined ────────────────────────────────────────────────
    # Using 2025+2026 where 2026-alone n_bat < 5 (too small for reliable bat_w).
    # Islamabad: 2026 bat_w=0.000 from n=3 — too thin. 2025+2026: 3/8 bat, 9/15 chase.
    "islamabad united":            dict(avg=182.0, bat_w=0.375, chs_w=0.600, n_bat=8,  n_chs=15),
    # Karachi: 2026 bat_w=0.250 n=4 — borderline. 2025+2026: 4/9 bat, 7/12 chase.
    "karachi kings":               dict(avg=182.0, bat_w=0.444, chs_w=0.583, n_bat=9,  n_chs=12),
    # Lahore: 2026 chs_w=0.500 n=2 — too thin. 2025+2026: 10/17 bat, 4/6 chase.
    "lahore qalandars":            dict(avg=169.0, bat_w=0.588, chs_w=0.667, n_bat=17, n_chs=6),
    # Multan: 2025+2026 unchanged (2/11 bat-first is consistent across both seasons)
    "multan sultans":              dict(avg=179.0, bat_w=0.182, chs_w=0.500, n_bat=11, n_chs=10),
    # Peshawar: 2026 chs_w=1.000 n=5 — extreme. 2025+2026: 6/8 bat, 8/13 chase.
    "peshawar zalmi":              dict(avg=208.0, bat_w=0.750, chs_w=0.615, n_bat=8,  n_chs=13),
    # Quetta: 2026 chs_w=0.250 n=4 — too thin. 2025+2026: 7/12 bat, 4/10 chase.
    "quetta gladiators":           dict(avg=189.0, bat_w=0.583, chs_w=0.400, n_bat=12, n_chs=10),
    # Hyderabad Kingsmen: 2026 data only (same as 2025-26). Unchanged.
    "hyderabad kingsmen":          dict(avg=168.0, bat_w=0.333, chs_w=0.714, n_bat=6,  n_chs=7),
    # Rawalpindiz: 2026 data only (same as 2025-26). Unchanged.
    "rawalpindiz":                 dict(avg=173.0, bat_w=0.050, chs_w=0.250, n_bat=6,  n_chs=4),
    # ── ILT20 2025 season (65 matches, Jan–Feb 2025) ─────────────────────────
    # First time ILT20 teams appear in CURRENT_SEASON_STATS — previously fell back
    # to TEAM_STATS (all-time avg) which gave stale signals. 2025 is the most recent
    # completed ILT20 season; 2026 season not yet played (ILT20 runs Jan–Feb annually).
    # Abu Dhabi: bat_w 0.400→0.462 (6/13 bat), chs_w 0.385→0.143 (1/7 chase) — very poor chasers in 2025
    "abu dhabi knight riders":     dict(avg=168.0, bat_w=0.462, chs_w=0.143, n_bat=13, n_chs=7),
    # Desert Vipers: bat_w 0.308→0.375 (3/8), chs_w 0.818→0.812 (13/16) — elite chasers confirmed
    "desert vipers":               dict(avg=170.0, bat_w=0.375, chs_w=0.812, n_bat=8,  n_chs=16),
    # Dubai Capitals: bat_w 0.412→0.417 (5/12), chs_w 0.684→0.800 (8/10) — strong chasers
    "dubai capitals":              dict(avg=167.0, bat_w=0.417, chs_w=0.800, n_bat=12, n_chs=10),
    # Gulf Giants: bat_w 0.263→0.000 (0/10) — never won batting first in 2025. chs_w 0.615→0.700
    "gulf giants":                 dict(avg=155.0, bat_w=0.000, chs_w=0.700, n_bat=10, n_chs=10),
    # MI Emirates: bat_w 0.611→0.545 (6/11), chs_w 0.556→0.545 (6/11) — consistent
    "mi emirates":                 dict(avg=173.0, bat_w=0.545, chs_w=0.545, n_bat=11, n_chs=11),
    # Sharjah Warriorz: unchanged from TEAM_STATS (2025 is only season under this name)
    "sharjah warriorz":            dict(avg=147.0, bat_w=0.182, chs_w=0.636, n_bat=11, n_chs=11),
    # ── T20 Blast 2026 (Rounds 1-4, through 31 May 2026) ────────────────────
    # BUG-FIX (Jun 2026): no T20B current-season entries existed — all county
    # projections fell back to stale 2022-25 TEAM_STATS averages.
    # Stats derived from 28 confirmed scorecards (May 22 – May 31 2026).
    # Blending logic in get_team_score_adj correctly weights current vs historical
    # given low n values. Update after each round as DB accumulates 2026 data.
    # NOTE: chs_w = 0.5 when team has not yet chased (n_chs=0), and vice-versa
    # for bat_w, so the model treats no-data sides as neutral rather than extreme.
    # ── VERIFIED ACTUALS (28 scorecards) ─────────────────────────────────────
    # Derbyshire: 5 bat (197,230,234,173,151 — avg 197.0), 3 wins; 0 chase
    #   +May 29 vs Northants: batted 151/6, Northants chased 152/4, lost
    "derbyshire":                   dict(avg=197.0, bat_w=0.600, chs_w=0.500, n_bat=5, n_chs=0),
    # Durham: 1 bat (156 May 31 vs Notts), 0 wins; 3 chases (won May 26 vs Northants, lost May 22 vs Gloucs, lost May 29 vs Yorkshire)
    "durham":                       dict(avg=156.0, bat_w=0.000, chs_w=0.333, n_bat=1, n_chs=3),
    # Essex: 1 bat (191), 0 wins; 3 chases, 2 wins
    "essex":                        dict(avg=191.0, bat_w=0.000, chs_w=0.667, n_bat=1, n_chs=3),
    # Glamorgan: 3 wins coming into Jun 4. Beaten Somerset (beat them May 29), strong form.
    # Crane 3/42 + McAndrew 4/15 vs Somerset last time. Updating from stale 0-win entry.
    # Approx: 2 bat, 1 win; 2 chases, 2 wins — 3W total (placeholder pending full scorecard audit)
    "glamorgan":                    dict(avg=165.0, bat_w=0.500, chs_w=1.000, n_bat=2, n_chs=2),
    # Gloucestershire: 3 bat (163,165,217 — avg 181.7), 2 wins; 1 chase, 1 win
    "gloucestershire":              dict(avg=181.7, bat_w=0.667, chs_w=1.000, n_bat=3, n_chs=1),
    # Hampshire: 2 bat (158,200 — avg 179), 1 win; 2 chases, 2 wins
    "hampshire":                    dict(avg=179.0, bat_w=0.500, chs_w=1.000, n_bat=2, n_chs=2),
    # Kent: 1 bat (129), 0 wins; 1 chase, 1 win
    "kent":                         dict(avg=129.0, bat_w=0.000, chs_w=1.000, n_bat=1, n_chs=1),
    # Lancashire: 0 bat; 1 chase, 0 wins (lost to Surrey 213 on May 22)
    "lancashire":                   dict(avg=169.0, bat_w=0.500, chs_w=0.000, n_bat=0, n_chs=1),
    # Leicestershire: 0 bat; 1 chase, 0 wins (lost to Derbyshire 230 on May 27)
    "leicestershire":               dict(avg=158.0, bat_w=0.500, chs_w=0.000, n_bat=0, n_chs=1),
    # Middlesex: 3 bat (186,213,126 — avg 175), 1 win; 0 chases
    "middlesex":                    dict(avg=175.0, bat_w=0.333, chs_w=0.500, n_bat=3, n_chs=0),
    # Northamptonshire: 3 bat (174 win, 181 loss May 24, 137 loss May 26 — avg 164.0); 3 chases, all wins (May 22, May 29 vs Derby, +cross-pool)
    "northamptonshire":             dict(avg=164.0, bat_w=0.333, chs_w=1.000, n_bat=3, n_chs=3),
    # Nottinghamshire: 1 bat (167), 0 wins; 3 chases, 2 wins (lost May 22, won May 27+31)
    "nottinghamshire":              dict(avg=167.0, bat_w=0.000, chs_w=0.667, n_bat=1, n_chs=3),
    "notts outlaws":                dict(avg=167.0, bat_w=0.000, chs_w=0.667, n_bat=1, n_chs=3),
    # Somerset: 2W 1L coming into Jun 4. Lost to Glamorgan on May 29.
    # 0 bat; 3 chases, 2 wins (chased Hampshire 158, Warwickshire 189 — lost to Glamorgan)
    "somerset":                     dict(avg=174.0, bat_w=0.500, chs_w=0.667, n_bat=0, n_chs=3),
    # Surrey: 4 bat (213,174,146,116 — avg 162.2), 1 win (vs Lancashire); lost 3
    "surrey":                       dict(avg=162.2, bat_w=0.250, chs_w=0.500, n_bat=4, n_chs=0),
    # Sussex: 0 bat; 3 chases, 2 wins (won May 22, May 29; lost May 30)
    "sussex":                       dict(avg=175.0, bat_w=0.500, chs_w=0.667, n_bat=0, n_chs=3),
    # Warwickshire: 3 bat (189,226,208 — avg 207.7), 0 wins; 1 chase, 0 wins — 0W/4L, dire start
    "warwickshire":                 dict(avg=207.7, bat_w=0.000, chs_w=0.000, n_bat=3, n_chs=1),
    "birmingham bears":             dict(avg=207.7, bat_w=0.000, chs_w=0.000, n_bat=3, n_chs=1),
    # Worcestershire: 0 bat; 1 confirmed chase win (vs Northants May 24 — chased 181, scored 196/9, won 15 runs)
    "worcestershire":               dict(avg=168.0, bat_w=0.500, chs_w=1.000, n_bat=0, n_chs=1),
    # Yorkshire: VERIFIED from screenshots + scorecards (4 matches, 3W/1L)
    #   Chased: vs Notts May 22 (169/3, won 7wkts), vs Derby May 24 (195/8, won 2wkts) → chs_w=1.000
    #   Batted: vs Durham May 29 (151/9, won 58 runs), vs Gloucs May 31 (161, lost 56 runs)
    #   bat avg = (151+161)/2 = 156.0
    "yorkshire":                    dict(avg=156.0, bat_w=0.500, chs_w=1.000, n_bat=2, n_chs=2),
    # ── T20 Mumbai 2026 — live season (started June 1 2026, 5 matches completed) ──
    # Source: cricketworld.com/crictracker match reports, June 1–3 2026.
    # n values are very small — all win rates defaulted to 0.5 when no data yet.
    # Update after each match day. DO NOT use bat_w/chs_w for trading until n >= 4.
    # Scores confirmed: Match1 BB 189 ETS 194, Match2 MSC 165 ATM 165(SO), Match3 NMP 209 TK 188,
    #                   Match4 SS 126 AA 127, Match5 NMP 228 BB 228(SO)
    #
    # North Mumbai Panthers: bat 209,228 (avg 218.5), 0 bat-first wins (both supers);
    #   chase: n/a so far
    "north mumbai panthers":        dict(avg=218.5, bat_w=0.000, chs_w=0.500, n_bat=2, n_chs=0),
    # MSC Maratha Royals (defending champions): bat 165 (won superover) — 1 game
    "msc maratha royals":           dict(avg=165.0, bat_w=0.500, chs_w=0.500, n_bat=1, n_chs=0),
    "maratha royals":               dict(avg=165.0, bat_w=0.500, chs_w=0.500, n_bat=1, n_chs=0),
    # Eagle Thane Strikers: chased 189 comfortably (194/1) — dominant chase win
    "eagle thane strikers":         dict(avg=175.0, bat_w=0.500, chs_w=1.000, n_bat=0, n_chs=1),
    # Aakash Tigers MWS: chased 165 in superover — 1 chase, defaulted win
    "aakash tigers mws":            dict(avg=175.0, bat_w=0.500, chs_w=0.500, n_bat=0, n_chs=1),
    "aakash tigers":                dict(avg=175.0, bat_w=0.500, chs_w=0.500, n_bat=0, n_chs=1),
    # Triumph Knights MNE: bat 188, lost — 1 bat game, 0 wins
    "triumph knights mne":          dict(avg=188.0, bat_w=0.000, chs_w=0.500, n_bat=1, n_chs=0),
    "triumph knights":              dict(avg=188.0, bat_w=0.000, chs_w=0.500, n_bat=1, n_chs=0),
    # ARCS Andheri: chased 126 — 1 chase win
    "arcs andheri":                 dict(avg=175.0, bat_w=0.500, chs_w=1.000, n_bat=0, n_chs=1),
    # Bandra Blasters: bat 189 (lost), bat 228 (superover loss) — 2 bat, 0 wins
    "bandra blasters":              dict(avg=208.5, bat_w=0.000, chs_w=0.500, n_bat=2, n_chs=0),
    "namo bandra blasters":         dict(avg=208.5, bat_w=0.000, chs_w=0.500, n_bat=2, n_chs=0),
    # SoBo Mumbai Falcons: bat 126 (lost) — 1 bat game, 0 wins
    "sobo mumbai falcons":          dict(avg=126.0, bat_w=0.000, chs_w=0.500, n_bat=1, n_chs=0),
    "sobo falcons":                 dict(avg=126.0, bat_w=0.000, chs_w=0.500, n_bat=1, n_chs=0),
}

# ---------------------------------------------------------------------------
# HISTORICAL stats — multi-year aggregate (2024–2026, 1,284 matches).
# NOT used directly in predictions — predictions use CURRENT_SEASON_STATS above.
# Used as fallback prior when current season data is sparse, and for ML training.
# ---------------------------------------------------------------------------
TEAM_STATS: dict[str, dict] = {
    "abu dhabi knight riders":      dict(avg=160.6, bat_w=0.400, chs_w=0.385, n_bat=20, n_chs=13),
    "adelaide strikers":            dict(avg=170.2, bat_w=0.286, chs_w=0.529, n_bat=14, n_chs=17),
    "antigua and barbuda falcons":  dict(avg=161.3, bat_w=0.273, chs_w=0.667, n_bat=11, n_chs=9),
    "barbados royals":              dict(avg=164.1, bat_w=0.222, chs_w=0.333, n_bat=9,  n_chs=21),
    "birmingham phoenix":           dict(avg=128.0, bat_w=0.300, chs_w=0.667, n_bat=10, n_chs=12),
    "brisbane heat":                dict(avg=166.8, bat_w=0.562, chs_w=0.500, n_bat=16, n_chs=14),
    "chennai super kings":          dict(avg=181.5, bat_w=0.458, chs_w=0.389, n_bat=24, n_chs=18),
    "delhi capitals":               dict(avg=190.3, bat_w=0.500, chs_w=0.440, n_bat=16, n_chs=25),
    "derbyshire":                   dict(avg=165.5, bat_w=0.355, chs_w=0.422, n_bat=62, n_chs=90),
    "desert vipers":                dict(avg=169.5, bat_w=0.308, chs_w=0.818, n_bat=13, n_chs=22),
    "dubai capitals":               dict(avg=161.6, bat_w=0.412, chs_w=0.684, n_bat=17, n_chs=19),
    "durban's super giants":        dict(avg=173.5, bat_w=0.579, chs_w=0.222, n_bat=19, n_chs=9),
    "durban super giants":          dict(avg=173.5, bat_w=0.579, chs_w=0.222, n_bat=19, n_chs=9),
    "durham":                       dict(avg=162.3, bat_w=0.478, chs_w=0.371, n_bat=90, n_chs=62),
    "essex":                        dict(avg=176.9, bat_w=0.418, chs_w=0.540, n_bat=67, n_chs=87),
    "glamorgan":                    dict(avg=168.6, bat_w=0.493, chs_w=0.417, n_bat=73, n_chs=72),
    "gloucestershire":              dict(avg=165.8, bat_w=0.493, chs_w=0.575, n_bat=71, n_chs=80),
    "gujarat titans":               dict(avg=194.6, bat_w=0.579, chs_w=0.480, n_bat=19, n_chs=25),
    "gulf giants":                  dict(avg=157.9, bat_w=0.263, chs_w=0.615, n_bat=19, n_chs=13),
    "guyana amazon warriors":       dict(avg=178.0, bat_w=0.636, chs_w=0.733, n_bat=22, n_chs=15),
    "hampshire":                    dict(avg=164.5, bat_w=0.538, chs_w=0.457, n_bat=93, n_chs=70),
    "hobart hurricanes":            dict(avg=157.9, bat_w=0.538, chs_w=0.737, n_bat=13, n_chs=19),
    "islamabad united":             dict(avg=175.8, bat_w=0.417, chs_w=0.682, n_bat=12, n_chs=22),
    "joburg super kings":           dict(avg=148.0, bat_w=0.273, chs_w=0.389, n_bat=11, n_chs=18),
    "karachi kings":                dict(avg=176.2, bat_w=0.333, chs_w=0.579, n_bat=12, n_chs=19),
    "kent":                         dict(avg=172.5, bat_w=0.558, chs_w=0.431, n_bat=86, n_chs=72),
    "kolkata knight riders":        dict(avg=191.4, bat_w=0.476, chs_w=0.556, n_bat=21, n_chs=18),
    "lahore qalandars":             dict(avg=173.4, bat_w=0.435, chs_w=0.500, n_bat=23, n_chs=8),
    "lancashire":                   dict(avg=168.8, bat_w=0.632, chs_w=0.589, n_bat=87, n_chs=73),
    "leicestershire":               dict(avg=158.8, bat_w=0.385, chs_w=0.449, n_bat=78, n_chs=69),
    "london spirit":                dict(avg=138.1, bat_w=0.400, chs_w=0.143, n_bat=15, n_chs=7),
    "los angeles knight riders":    dict(avg=174.1, bat_w=0.200, chs_w=0.273, n_bat=10, n_chs=11),
    "lucknow super giants":         dict(avg=184.5, bat_w=0.435, chs_w=0.500, n_bat=23, n_chs=18),
    "manchester originals":         dict(avg=140.4, bat_w=0.467, chs_w=0.222, n_bat=15, n_chs=9),
    "melbourne renegades":          dict(avg=156.0, bat_w=0.133, chs_w=0.615, n_bat=15, n_chs=13),
    "melbourne stars":              dict(avg=159.6, bat_w=0.214, chs_w=0.611, n_bat=14, n_chs=18),
    "mi cape town":                 dict(avg=178.6, bat_w=0.688, chs_w=0.429, n_bat=16, n_chs=14),
    "mi emirates":                  dict(avg=173.8, bat_w=0.611, chs_w=0.556, n_bat=18, n_chs=18),
    "mi new york":                  dict(avg=168.0, bat_w=0.455, chs_w=0.529, n_bat=11, n_chs=17),
    "middlesex":                    dict(avg=163.4, bat_w=0.329, chs_w=0.284, n_bat=85, n_chs=67),
    # Blended 2024-2026 (old 17+11=28): 2025-26 actual bat_w=0.182 drags down historical 0.412
    "multan sultans":               dict(avg=183.0, bat_w=0.320, chs_w=0.520, n_bat=28, n_chs=25),
    "hyderabad kingsmen":           dict(avg=168.0, bat_w=0.333, chs_w=0.714, n_bat=6,  n_chs=7),
    "rawalpindiz":                  dict(avg=173.0, bat_w=0.050, chs_w=0.250, n_bat=6,  n_chs=4),
    "mumbai indians":               dict(avg=185.6, bat_w=0.550, chs_w=0.400, n_bat=20, n_chs=25),
    "northamptonshire":             dict(avg=169.7, bat_w=0.457, chs_w=0.500, n_bat=70, n_chs=82),
    "northern superchargers":       dict(avg=151.7, bat_w=0.636, chs_w=0.417, n_bat=11, n_chs=12),
    "nottinghamshire":              dict(avg=171.9, bat_w=0.672, chs_w=0.554, n_bat=64, n_chs=92),
    "notts outlaws":                dict(avg=171.9, bat_w=0.672, chs_w=0.554, n_bat=64, n_chs=92),
    "oval invincibles":             dict(avg=165.8, bat_w=0.846, chs_w=0.786, n_bat=13, n_chs=14),
    "paarl royals":                 dict(avg=164.2, bat_w=0.500, chs_w=0.545, n_bat=12, n_chs=22),
    "perth scorchers":              dict(avg=178.1, bat_w=0.526, chs_w=0.692, n_bat=19, n_chs=13),
    "peshawar zalmi":               dict(avg=193.4, bat_w=0.706, chs_w=0.500, n_bat=17, n_chs=14),
    "pretoria capitals":            dict(avg=171.3, bat_w=0.583, chs_w=0.267, n_bat=12, n_chs=15),
    "punjab kings":                 dict(avg=192.0, bat_w=0.400, chs_w=0.652, n_bat=20, n_chs=23),
    "quetta gladiators":            dict(avg=184.8, bat_w=0.571, chs_w=0.471, n_bat=14, n_chs=17),
    "rajasthan royals":             dict(avg=175.2, bat_w=0.438, chs_w=0.556, n_bat=16, n_chs=27),
    "royal challengers bengaluru":  dict(avg=194.1, bat_w=0.524, chs_w=0.765, n_bat=21, n_chs=17),
    "royal challengers bangalore":  dict(avg=194.1, bat_w=0.524, chs_w=0.765, n_bat=21, n_chs=17),
    "san francisco unicorns":       dict(avg=182.7, bat_w=0.667, chs_w=0.500, n_bat=15, n_chs=10),
    "seattle orcas":                dict(avg=150.9, bat_w=0.091, chs_w=0.615, n_bat=11, n_chs=13),
    "sharjah warriorz":             dict(avg=147.3, bat_w=0.182, chs_w=0.636, n_bat=11, n_chs=11),
    "somerset":                     dict(avg=176.2, bat_w=0.603, chs_w=0.579, n_bat=73, n_chs=95),
    "southern brave":               dict(avg=145.8, bat_w=0.417, chs_w=0.571, n_bat=12, n_chs=14),
    "st kitts and nevis patriots":  dict(avg=166.9, bat_w=0.188, chs_w=0.250, n_bat=16, n_chs=12),
    "st lucia kings":               dict(avg=171.9, bat_w=0.571, chs_w=0.588, n_bat=14, n_chs=17),
    "sunrisers eastern cape":       dict(avg=163.7, bat_w=0.619, chs_w=0.692, n_bat=21, n_chs=13),
    "sunrisers hyderabad":          dict(avg=200.8, bat_w=0.464, chs_w=0.533, n_bat=28, n_chs=15),
    "surrey":                       dict(avg=173.8, bat_w=0.602, chs_w=0.614, n_bat=88, n_chs=70),
    "sussex":                       dict(avg=175.2, bat_w=0.531, chs_w=0.506, n_bat=64, n_chs=85),
    "sydney sixers":                dict(avg=160.2, bat_w=0.571, chs_w=0.684, n_bat=14, n_chs=19),
    "sydney thunder":               dict(avg=166.6, bat_w=0.316, chs_w=0.364, n_bat=19, n_chs=11),
    "texas super kings":            dict(avg=172.2, bat_w=0.667, chs_w=0.375, n_bat=18, n_chs=8),
    "trent rockets":                dict(avg=150.6, bat_w=0.600, chs_w=0.467, n_bat=10, n_chs=15),
    "trinbago knight riders":       dict(avg=175.2, bat_w=0.611, chs_w=0.765, n_bat=18, n_chs=17),
    "washington freedom":           dict(avg=174.6, bat_w=0.700, chs_w=0.625, n_bat=10, n_chs=16),
    "welsh fire":                   dict(avg=129.9, bat_w=0.400, chs_w=0.385, n_bat=10, n_chs=13),
    "warwickshire":                 dict(avg=176.1, bat_w=0.649, chs_w=0.506, n_bat=77, n_chs=87),
    "birmingham bears":             dict(avg=176.1, bat_w=0.649, chs_w=0.506, n_bat=77, n_chs=87),
    "worcestershire":               dict(avg=168.2, bat_w=0.487, chs_w=0.450, n_bat=78, n_chs=80),
    "yorkshire":                    dict(avg=177.8, bat_w=0.563, chs_w=0.367, n_bat=87, n_chs=60),
    # ── T20 Mumbai — 2025 season (n=23 matches across all teams) ────────────────
    # Seeded from 2025 match scorecards (cricketworld.com, crictracker).
    # 2026 season data also incorporated where available (n small, low weight).
    # NOTE: sample sizes are small (n=4–8 per team across both seasons).
    # bat_w/chs_w carry high uncertainty — treat as directional signal only.
    # All venues: Wankhede + DY Patil (2025), Wankhede only (2026).
    # Update after each season as DB accumulates T20_MUMBAI match data.
    #
    # MSC Maratha Royals — 2025 champions. Strong bat-first team.
    # 2025: bat 174(W), 182(W), 165(W superover), and final 134(W). Avg ~164 when defending lower totals.
    "msc maratha royals":           dict(avg=173.0, bat_w=0.700, chs_w=0.500, n_bat=5, n_chs=3),
    "maratha royals":               dict(avg=173.0, bat_w=0.700, chs_w=0.500, n_bat=5, n_chs=3),
    # North Mumbai Panthers — strong bat-first (Prithvi Shaw/Yashasvi Jaiswal).
    # 2025: 136(W), 190(W), 207(W). 2026: 209, 228 (both superover wins).
    "north mumbai panthers":        dict(avg=194.0, bat_w=0.600, chs_w=0.500, n_bat=5, n_chs=3),
    # Eagle Thane Strikers — good chasers. 2025: lost final vs MSC.
    # 2025: bat 170(L), 184(L). 2026: chased 189 comfortably (194/1).
    "eagle thane strikers":         dict(avg=175.0, bat_w=0.200, chs_w=0.700, n_bat=3, n_chs=4),
    # SoBo Mumbai Falcons — inconsistent. 2025: won 1 chase, lost multiple.
    # 2025: bat 147(W), 115(L). 2026: bat 126(L).
    "sobo mumbai falcons":          dict(avg=135.0, bat_w=0.333, chs_w=0.500, n_bat=3, n_chs=3),
    "sobo falcons":                 dict(avg=135.0, bat_w=0.333, chs_w=0.500, n_bat=3, n_chs=3),
    # Triumph Knights MNE — inconsistent. SKY's team. 2025: bat 145(L), 169(L). 2026: bat 188(L).
    "triumph knights mne":          dict(avg=167.0, bat_w=0.000, chs_w=0.500, n_bat=3, n_chs=3),
    "triumph knights":              dict(avg=167.0, bat_w=0.000, chs_w=0.500, n_bat=3, n_chs=3),
    # ARCS Andheri — decent chasers. 2025: chased 136(W), lost to NMP 134(L). 2026: chased 126(W).
    "arcs andheri":                 dict(avg=170.0, bat_w=0.400, chs_w=0.600, n_bat=3, n_chs=4),
    # Bandra Blasters — Ajinkya Rahane. 2025: bat 176(L). 2026: bat 189(L), 228(SO L).
    "bandra blasters":              dict(avg=197.0, bat_w=0.000, chs_w=0.500, n_bat=3, n_chs=2),
    "namo bandra blasters":         dict(avg=197.0, bat_w=0.000, chs_w=0.500, n_bat=3, n_chs=2),
    # Aakash Tigers MWS — Sarfaraz Khan. 2025: beat NMP in D/L, beat SOBO via chase. 2026: chased 165(SO).
    "aakash tigers mws":            dict(avg=165.0, bat_w=0.500, chs_w=0.667, n_bat=2, n_chs=4),
    "aakash tigers":                dict(avg=165.0, bat_w=0.500, chs_w=0.667, n_bat=2, n_chs=4),
}

# League average first-innings scores (same 1,284-match dataset)
LEAGUE_BATTING_AVG: dict[str, float] = {
    "IPL":         189.4,
    "PSL":         180.6,
    "T20_BLAST":   172.0,  # Cricsheet 2022-25: 1444 matches, mean first-innings 172
    "CPL":         171.1,
    "MLC":         171.1,
    "SA20":        167.5,
    "BBL":         165.1,
    "ILT20":       160.9,
    "THE_HUNDRED": 144.1,
    "WTB":         150.0,  # Women's Blast 2026 (n=26 first innings) — default 170 badly over-anchored women's teams
    # THE_HUNDRED_WOMEN had this SAME gap as WTB above — every team's batting
    # strength was compared against the generic 170 default instead of the
    # real 100-ball women's baseline, so every team looked artificially weak
    # by 20-30+ runs regardless of actual form. Derived from
    # LEAGUE_PHASE_AVERAGES (pp 36 + middle 56 + death 35 = 127; real
    # cricsheet 2021-25 data, n=153) — same phase-sum method that gives
    # THE_HUNDRED's own 144.1 above (phase sum 146, off by <2).
    "THE_HUNDRED_WOMEN": 127.0,
    # MPPL / TG20: same phase-sum derivation, real per-league data already
    # in LEAGUE_PHASE_AVERAGES — were also missing here and silently
    # defaulting to 170.
    "MPPL":        178.0,  # pp 52 + middle 76 + death 50
    "TG20":        190.0,  # pp 55 + middle 80 + death 55
    # T20 Mumbai: derived from 2025+2026 confirmed first-innings scores (n=12 bat-first innings).
    # Scores: 189,165,174,182,170,136,176,145,115,207,165,188 → mean ~168.
    # Conservative vs IPL (MCA squad quality below IPL, mix of Wankhede/DY Patil in 2025).
    # 2026 is Wankhede-only (higher scoring expected). Revisit after full 2026 season.
    "T20_MUMBAI":  168.0,
}

# Minimum games threshold for a stat to be trusted (historical multi-year)
_MIN_GAMES = 10
# Minimum games for current-season stat to be used (lower bar — fresh data)
_MIN_CURRENT_GAMES = 5
# Maximum probability impact from team-strength (cap swing at ±25%)
_MAX_WIN_ADJ = 0.25
# Score blending weight: fraction of (team_avg - league_avg) applied to projection
_SCORE_BLEND = 0.45
# Weight applied to bat-first and chase win rate edges
# Raised from 0.65→0.80 — current season bat/chase records are the strongest signal
_WIN_WEIGHT = 0.80
# How heavily current-season data dominates when merged with historical prior
# At 0.85: if n_bat>=8 we use 85% current-season, 15% historical
# Current data is far more predictive than multi-year averages mid-season
_CURRENT_SEASON_WEIGHT = 0.85


_DB_PATH = Path(__file__).parent.parent / "database" / "historical_matches.json"

# In-memory cache: {league_year: (computed_stats_dict, ts)}
_season_cache: dict[str, tuple[dict, float]] = {}
_SEASON_CACHE_TTL = 600  # recompute from DB every 10 minutes


def _compute_season_stats(league: str, year: int) -> dict:
    """
    Read historical_matches.json and compute per-team stats for the given
    league + season year. Returns dict in same format as CURRENT_SEASON_STATS.
    Results are cached for 10 minutes so this is safe to call on every prediction.
    """
    key = f"{league}_{year}"
    cached = _season_cache.get(key)
    if cached and time.time() - cached[1] < _SEASON_CACHE_TTL:
        return cached[0]

    try:
        from database.db import get_historical_matches
        subset = get_historical_matches(league=league, year=year)
    except Exception:
        # Fallback: read JSON directly if DB unavailable
        try:
            raw = json.loads(_DB_PATH.read_text())
            year_str = str(year)
            subset = [
                m for m in raw.get("matches", [])
                if m.get("league") == league and str(m.get("date", "")).startswith(year_str)
            ]
        except Exception:
            return {}

    if not subset:
        return {}

    from collections import defaultdict
    buckets: dict = defaultdict(lambda: {
        "bat_scores": [], "bat_wins": 0, "bat_games": 0,
        "chs_wins": 0, "chs_games": 0,
    })

    for m in subset:
        bat  = m.get("batting_team", "").lower().strip()
        bowl = m.get("bowling_team", "").lower().strip()
        f1   = m.get("first_innings", 0) or 0
        f2   = m.get("second_innings", 0) or 0
        # Both innings must be substantive — a missing/rain-stub second innings
        # (f2=0 or a 20-run washout) is NOT a bat-first win; previously such rows
        # were counted as wins and skewed bat_w/chs_w. Same ≥50 completed-match
        # filter learning/ml_winner.py trains on.
        if not bat or not bowl or f1 < 50 or f2 < 50:
            continue
        bat_won = f1 > f2

        buckets[bat]["bat_scores"].append(f1)
        buckets[bat]["bat_games"] += 1
        buckets[bat]["bat_wins"]  += 1 if bat_won else 0
        buckets[bowl]["chs_games"] += 1
        buckets[bowl]["chs_wins"]  += 1 if not bat_won else 0

    result = {}
    for team, s in buckets.items():
        if s["bat_games"] == 0 and s["chs_games"] == 0:
            continue
        avg   = sum(s["bat_scores"]) / len(s["bat_scores"]) if s["bat_scores"] else 0.0
        bat_w = s["bat_wins"]  / s["bat_games"]  if s["bat_games"]  else 0.5
        chs_w = s["chs_wins"]  / s["chs_games"]  if s["chs_games"]  else 0.5
        result[team] = dict(
            avg=round(avg, 1), bat_w=round(bat_w, 3), chs_w=round(chs_w, 3),
            n_bat=s["bat_games"], n_chs=s["chs_games"],
        )

    _season_cache[key] = (result, time.time())
    return result


def _fuzzy_lookup(table: dict, name: str) -> dict | None:
    """Case-insensitive fuzzy lookup for team name variants in a stats table."""
    key = name.lower().strip()
    if key in table:
        return table[key]
    # Pass 1: substring match — stored key contained in input or vice versa
    # Handles "sussex" → "sussex sharks", "lancashire" → "lancashire lightning", etc.
    for k, v in table.items():
        if k in key or key in k:
            return v
    # Pass 2: first-meaningful-word match — avoids mascot-word false positives
    # e.g. "falcons" in "antigua and barbuda falcons" MUST NOT match "derbyshire falcons"
    key_words = set(key.split())
    for k, v in table.items():
        primary = next((w for w in k.split() if len(w) > 3), None)
        if primary and primary in key_words:
            return v
    return None


def _resolve_stats(team_name: str, league: str = "IPL",
                   year: int | None = None) -> tuple[dict | None, bool]:
    """
    Return (stats_dict, is_current_season).
    Priority:
      1. Dynamic stats computed from cricsheet DB for this league+season (most accurate)
      2. Manual CURRENT_SEASON_STATS (fallback for leagues/teams not in DB yet)
      3. Multi-year TEAM_STATS (historical prior)

    year defaults to the CURRENT calendar year — was hardcoded 2026, which would
    have silently frozen "current season" stats forever on 2027-01-01.
    """
    if year is None:
        from datetime import datetime as _dt
        year = _dt.now().year
    # 1. Auto-computed from actual match results in the database
    db_stats = _compute_season_stats(league, year)
    db_entry = _fuzzy_lookup(db_stats, team_name)
    if db_entry and (db_entry.get("n_bat", 0) + db_entry.get("n_chs", 0)) >= 3:
        return db_entry, True

    # 2. Manual override fallback
    cur = _fuzzy_lookup(CURRENT_SEASON_STATS, team_name)
    if cur and cur.get("n_bat", 0) >= _MIN_CURRENT_GAMES:
        return cur, True

    # 3. Historical prior
    hist = _fuzzy_lookup(TEAM_STATS, team_name)
    return hist, False


def _blend_avg(cur: dict, hist: dict | None, team: str) -> float:
    """Blend current-season avg with historical prior. Returns weighted avg."""
    if hist is None:
        return cur["avg"]
    n = cur.get("n_bat", 0)
    # Weight ramps from 0.5 at n=5 to _CURRENT_SEASON_WEIGHT at n>=12
    w = 0.50 + (_CURRENT_SEASON_WEIGHT - 0.50) * min(1.0, max(0, n - 5) / 7.0)
    return cur["avg"] * w + hist["avg"] * (1.0 - w)


def get_team_score_adj(batting_team: str, league: str) -> tuple[float, str]:
    """
    Returns (runs_adjustment, note).
    Uses current-season batting average primarily; falls back to historical.
    """
    cur, is_cur = _resolve_stats(batting_team, league)
    hist = _fuzzy_lookup(TEAM_STATS, batting_team)

    if cur and is_cur and cur.get("n_bat", 0) >= 2:
        eff_avg = _blend_avg(cur, hist, batting_team)
        n_bat = cur["n_bat"]
        season_tag = f"{_CURRENT_SEASON_LABEL} season"
    elif hist and hist["n_bat"] >= _MIN_GAMES:
        eff_avg = hist["avg"]
        n_bat = hist["n_bat"]
        season_tag = "historical"
    else:
        return 0.0, ""

    # BUG FIX: the 170.0 default silently applied a 120-ball-tier baseline to
    # EVERY league missing from this dict — confirmed real for
    # THE_HUNDRED_WOMEN (100-ball format, real average ~127): every team
    # compared against 170 came out 20-43 runs "below average" regardless of
    # actual form, systematically deflating every projection in that league.
    # 9 more leagues (KPL, LPL, DPL, WT20WC, T20WC, T20I, TNPL, SUPER_SMASH,
    # STATE) have the identical gap with no real average on file yet to
    # replace it with — skip the adjustment entirely rather than guess.
    if league not in LEAGUE_BATTING_AVG:
        return 0.0, ""
    lg_avg = LEAGUE_BATTING_AVG[league]
    raw_diff = eff_avg - lg_avg
    if abs(raw_diff) < 3:
        return 0.0, ""
    conf = min(1.0, n_bat / 20.0)
    adj = raw_diff * _SCORE_BLEND * conf
    direction = "above" if raw_diff > 0 else "below"
    note = (f"Team batting strength ({batting_team}, {season_tag}): "
            f"avg {eff_avg:.0f} vs league {lg_avg:.0f} "
            f"({direction} avg by {abs(raw_diff):.0f}r): {adj:+.0f} runs")
    return adj, note


def get_team_win_adj(batting_team: str, bowling_team: str, league: str,
                     venue_chase_pct: float = 0.50) -> tuple[float, str]:
    """
    Returns (probability_adjustment, note).
    Positive → batting-first team more likely to win.
    Caps at ±MAX_WIN_ADJ.

    venue_chase_pct: historical chase win % at this venue (0–1).
    When venue strongly favors chasing (>0.55), chs_w gets amplified weight.
    When venue strongly favors batting first (<0.45), bat_w gets amplified weight.
    This ensures team-specific chasing/batting ability is properly valued in context.
    """
    bat_s,  bat_cur  = _resolve_stats(batting_team,  league)
    bowl_s, bowl_cur = _resolve_stats(bowling_team, league)

    # Venue tilt: how much does this venue lean away from neutral?
    # Scale: +0.12 (62% chase venue) → chs_w weight ×1.48, bat_w weight ×0.76
    venue_tilt = venue_chase_pct - 0.50
    bat_weight_mult = max(0.5, min(2.0, 1.0 - venue_tilt * 2.0))
    chs_weight_mult = max(0.5, min(2.0, 1.0 + venue_tilt * 2.0))

    # Use lower confidence denominator for current-season data — recent games are
    # more predictive than sample size alone suggests
    _CONF_DENOM_CUR = 15   # vs 25 for historical
    _CONF_DENOM_HIST = 25

    adj = 0.0
    parts = []

    bat_edge   = 0.0
    chase_edge = 0.0

    min_g = 3 if bat_cur else _MIN_GAMES
    if bat_s and bat_s["n_bat"] >= min_g:
        bat_w = bat_s["bat_w"]
        if bat_cur:
            hist = _fuzzy_lookup(TEAM_STATS, batting_team)
            if hist and hist["n_bat"] >= _MIN_GAMES:
                n = bat_s["n_bat"]
                w = 0.50 + (_CURRENT_SEASON_WEIGHT - 0.50) * min(1.0, max(0, n - 5) / 7.0)
                # Decisive-signal boost: when current-season bat_w is extreme (≤0.20 or
                # ≥0.80) with n≥4 games, the historical prior should yield more ground.
                # Standard formula at n=10 gives w=0.75 — historical still drags e.g.
                # Gulf Giants (0/10) up to 0.066 bat_w. A team that never wins batting first
                # over 10 games is sending a clear signal; raise w to 0.92 (cap).
                if abs(bat_s["bat_w"] - 0.50) >= 0.30 and n >= 4:
                    w = min(0.92, w + 0.15)
                bat_w = bat_w * w + hist["bat_w"] * (1.0 - w)
        raw_edge = (bat_w - 0.50) * _WIN_WEIGHT * bat_weight_mult
        denom = _CONF_DENOM_CUR if bat_cur else _CONF_DENOM_HIST
        conf = min(1.0, bat_s["n_bat"] / denom)
        bat_edge = raw_edge * conf
        adj += bat_edge
        if abs(bat_edge) >= 0.02:
            parts.append(f"{batting_team} bat-first: {bat_w:.0%}")

    # For chasing stats: use DB if >=2 games, else fall back to historical
    bowl_hist = _fuzzy_lookup(TEAM_STATS, bowling_team)
    if bowl_s and bowl_cur and bowl_s["n_chs"] >= 2:
        chs_w = bowl_s["chs_w"]
        if bowl_hist and bowl_hist["n_chs"] >= _MIN_GAMES:
            n = bowl_s["n_chs"]
            w = 0.50 + (_CURRENT_SEASON_WEIGHT - 0.50) * min(1.0, max(0, n - 5) / 7.0)
            # Same decisive-signal boost for chase side.
            if abs(bowl_s["chs_w"] - 0.50) >= 0.30 and n >= 4:
                w = min(0.92, w + 0.15)
            chs_w = chs_w * w + bowl_hist["chs_w"] * (1.0 - w)
        denom = _CONF_DENOM_CUR
        conf = min(1.0, bowl_s["n_chs"] / denom)
        raw_edge = (chs_w - 0.50) * _WIN_WEIGHT * chs_weight_mult
        chase_edge = raw_edge * conf
        adj -= chase_edge
        if abs(chase_edge) >= 0.02:
            parts.append(f"{bowling_team} chase: {chs_w:.0%}")
    elif bowl_hist and bowl_hist["n_chs"] >= _MIN_GAMES:
        chs_w = bowl_hist["chs_w"]
        raw_edge = (chs_w - 0.50) * _WIN_WEIGHT * chs_weight_mult
        conf = min(1.0, bowl_hist["n_chs"] / _CONF_DENOM_HIST)
        chase_edge = raw_edge * conf
        adj -= chase_edge
        if abs(chase_edge) >= 0.02:
            parts.append(f"{bowling_team} chase: {chs_w:.0%} (hist)")

    adj = max(-_MAX_WIN_ADJ, min(_MAX_WIN_ADJ, adj))

    if not parts:
        return 0.0, ""

    direction = "favours batting-first" if adj > 0 else "favours chase"
    note = f"Team strength ({', '.join(parts)}): {adj:+.0%} ({direction})"
    return adj, note


# ---------------------------------------------------------------------------
# IPL 2026 win-probability calibration corrections.
# Source: backtest over 46+ outcomes per team — model avg prob vs actual win rate.
# Applied conservatively at ~50% of the observed gap to avoid overfitting.
# Positive = team wins more than base model expects (underrated).
# Negative = team wins less (overrated).
# ---------------------------------------------------------------------------
_IPL_PROB_BIAS: dict[str, float] = {
    "mumbai indians":               -0.05,   # actual 50.0% vs model 60.7%
    "sunrisers hyderabad":          -0.04,   # actual 47.8% vs model 56.7%
    "lucknow super giants":         +0.04,   # actual 47.8% vs model 40.6%
    "kolkata knight riders":        +0.04,   # actual 53.7% vs model 45.9%
    "punjab kings":                 +0.03,   # actual 48.9% vs model 43.0%
    "royal challengers bengaluru":  +0.02,   # actual 60.0% vs model 55.8%
    "royal challengers bangalore":  +0.02,
}


def get_ipl_team_bias(batting_team: str, bowling_team: str, league: str) -> tuple[float, str]:
    """
    Returns (prob_adjustment, note) — IPL 2026 recalibration based on outcomes backtest.
    Positive = batting-first team probability should rise; negative = lower.
    Only active for IPL matches.
    """
    if league != "IPL":
        return 0.0, ""

    bat_bias  = _IPL_PROB_BIAS.get(batting_team.lower().strip(),  0.0)
    bowl_bias = _IPL_PROB_BIAS.get(bowling_team.lower().strip(), 0.0)

    adj   = 0.0
    parts = []

    if abs(bat_bias) >= 0.02:
        adj += bat_bias
        parts.append(f"{batting_team} {'under' if bat_bias > 0 else 'over'}rated ({bat_bias:+.0%})")

    if abs(bowl_bias) >= 0.02:
        adj -= bowl_bias   # underrated bowling team → batting team less likely to win
        parts.append(f"{bowling_team} {'under' if bowl_bias > 0 else 'over'}rated ({bowl_bias:+.0%})")

    if not parts:
        return 0.0, ""

    adj = max(-0.12, min(0.12, adj))
    return adj, f"IPL calibration ({', '.join(parts)}): {adj:+.0%}"


# ---------------------------------------------------------------------------
# Pitch-type bowling-attack strengths.
# "spin"  — how much the bowling team benefits from a spin-friendly surface.
# "pace"  — how much the bowling team benefits from a pace/bounce surface.
# Values are win-prob deltas applied when the pitch type matches.
# Positive means strong attack on that surface type (bowling team advantage).
# Source: qualitative assessment of 2026-season squad compositions.
# ---------------------------------------------------------------------------
_PITCH_BOWL_STRENGTH: dict[str, dict[str, float]] = {
    # IPL
    "kolkata knight riders":    {"spin": +0.04, "pace": +0.01},  # Varun/Narine
    "chennai super kings":      {"spin": +0.03, "pace": +0.01},  # Jadeja/Ravindra
    "rajasthan royals":         {"spin": +0.03, "pace": +0.01},  # Chahal/Zampa
    "royal challengers bengaluru": {"spin": +0.02, "pace": +0.02},
    "royal challengers bangalore": {"spin": +0.02, "pace": +0.02},
    "delhi capitals":           {"spin": +0.02, "pace": +0.02},  # Kuldeep
    "lucknow super giants":     {"spin": +0.01, "pace": +0.02},
    "gujarat titans":           {"spin": +0.01, "pace": +0.02},
    "mumbai indians":           {"spin": +0.00, "pace": +0.04},  # Bumrah/Hardik
    "sunrisers hyderabad":      {"spin": +0.00, "pace": +0.04},  # Cummins/Shaheen
    "punjab kings":             {"spin": +0.00, "pace": +0.03},  # Arshdeep
    # PSL
    "islamabad united":         {"spin": +0.04, "pace": +0.01},  # Shadab/spin-heavy
    "lahore qalandars":         {"spin": +0.02, "pace": +0.03},
    "karachi kings":            {"spin": +0.02, "pace": +0.02},
    "peshawar zalmi":           {"spin": +0.01, "pace": +0.03},
    "quetta gladiators":        {"spin": +0.01, "pace": +0.03},
    "multan sultans":           {"spin": +0.03, "pace": +0.01},
}

_PITCH_TYPE_EFFECT = {
    "Spin":     "spin",
    "Bounce":   "pace",
    "Variable": None,    # handled specially — shrinkage only
    "Flat":     None,
    "Swing":    None,
}


def get_pitch_type_adj(
    batting_team: str,
    bowling_team: str,
    pitch_type: str,
) -> tuple[float, str]:
    """
    Returns (prob_adj, note) based on venue pitch_type and team bowling compositions.
    Negative adj = batting-first team less likely to win (bowling team has surface advantage).
    Positive adj = batting-first team benefits (bowling team poor on this surface).

    Variable pitches return (0.0, "variable") as a signal for extra shrinkage.
    """
    if not pitch_type or pitch_type in ("Flat", "Swing"):
        return 0.0, ""

    if pitch_type == "Variable":
        return 0.0, "variable"   # caller applies extra shrinkage

    attack_key = _PITCH_TYPE_EFFECT.get(pitch_type)
    if not attack_key:
        return 0.0, ""

    bowl_key = (bowling_team or "").lower().strip()
    bat_key  = (batting_team or "").lower().strip()

    bowl_strength = 0.0
    bat_strength  = 0.0
    for team_kw, strengths in _PITCH_BOWL_STRENGTH.items():
        if team_kw in bowl_key or bowl_key.startswith(team_kw[:8]):
            bowl_strength = strengths.get(attack_key, 0.0)
        if team_kw in bat_key or bat_key.startswith(team_kw[:8]):
            bat_strength = strengths.get(attack_key, 0.0)

    # Bowling-team surface strength reduces batting-first team's win prob.
    # Batting-team strength on that surface (when chasing) has a smaller opposing effect.
    adj = -(bowl_strength - bat_strength * 0.5)
    adj = max(-0.06, min(0.06, adj))

    if abs(adj) < 0.01:
        return 0.0, ""

    direction = "advantage" if adj < 0 else "disadvantage"
    return adj, (
        f"{pitch_type} pitch: {bowling_team} bowling {direction} "
        f"({adj:+.0%} for batting-first team)"
    )