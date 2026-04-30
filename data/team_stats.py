"""
Team batting & win-rate statistics derived from 1,284-match cricsheet dataset (2024–2026).
Used by the projection engine to adjust score projections and win probability per team.

Fields per team:
  avg    – average first-innings score when batting first
  bat_w  – bat-first win rate (0–1)
  chs_w  – chase win rate (0–1)
  n_bat  – number of bat-first games (confidence weight)
  n_chs  – number of chase games (confidence weight)
"""

# ---------------------------------------------------------------------------
# Raw stats lookup  {team_name_lower: dict}
# Entries with n_bat < 10 are excluded — not enough data to be reliable.
# ---------------------------------------------------------------------------
TEAM_STATS: dict[str, dict] = {
    "abu dhabi knight riders":      dict(avg=160.6, bat_w=0.400, chs_w=0.385, n_bat=20, n_chs=13),
    "adelaide strikers":            dict(avg=170.2, bat_w=0.286, chs_w=0.529, n_bat=14, n_chs=17),
    "antigua and barbuda falcons":  dict(avg=161.3, bat_w=0.273, chs_w=0.667, n_bat=11, n_chs=9),
    "barbados royals":              dict(avg=164.1, bat_w=0.222, chs_w=0.333, n_bat=9,  n_chs=21),
    "birmingham bears":             dict(avg=191.7, bat_w=0.739, chs_w=0.524, n_bat=23, n_chs=21),
    "birmingham phoenix":           dict(avg=128.0, bat_w=0.300, chs_w=0.667, n_bat=10, n_chs=12),
    "brisbane heat":                dict(avg=166.8, bat_w=0.562, chs_w=0.500, n_bat=16, n_chs=14),
    "chennai super kings":          dict(avg=181.5, bat_w=0.458, chs_w=0.389, n_bat=24, n_chs=18),
    "delhi capitals":               dict(avg=190.3, bat_w=0.500, chs_w=0.440, n_bat=16, n_chs=25),
    "derbyshire":                   dict(avg=175.3, bat_w=0.412, chs_w=0.417, n_bat=17, n_chs=24),
    "desert vipers":                dict(avg=169.5, bat_w=0.308, chs_w=0.818, n_bat=13, n_chs=22),
    "dubai capitals":               dict(avg=161.6, bat_w=0.412, chs_w=0.684, n_bat=17, n_chs=19),
    "durban's super giants":        dict(avg=173.5, bat_w=0.579, chs_w=0.222, n_bat=19, n_chs=9),
    "durban super giants":          dict(avg=173.5, bat_w=0.579, chs_w=0.222, n_bat=19, n_chs=9),
    "durham":                       dict(avg=163.7, bat_w=0.444, chs_w=0.571, n_bat=27, n_chs=14),
    "essex":                        dict(avg=182.0, bat_w=0.353, chs_w=0.519, n_bat=17, n_chs=27),
    "glamorgan":                    dict(avg=178.5, bat_w=0.571, chs_w=0.300, n_bat=21, n_chs=20),
    "gloucestershire":              dict(avg=161.0, bat_w=0.333, chs_w=0.500, n_bat=21, n_chs=24),
    "gujarat titans":               dict(avg=194.6, bat_w=0.579, chs_w=0.480, n_bat=19, n_chs=25),
    "gulf giants":                  dict(avg=157.9, bat_w=0.263, chs_w=0.615, n_bat=19, n_chs=13),
    "guyana amazon warriors":       dict(avg=178.0, bat_w=0.636, chs_w=0.733, n_bat=22, n_chs=15),
    "hampshire":                    dict(avg=168.7, bat_w=0.458, chs_w=0.600, n_bat=24, n_chs=20),
    "hobart hurricanes":            dict(avg=157.9, bat_w=0.538, chs_w=0.737, n_bat=13, n_chs=19),
    "islamabad united":             dict(avg=175.8, bat_w=0.417, chs_w=0.682, n_bat=12, n_chs=22),
    "joburg super kings":           dict(avg=148.0, bat_w=0.273, chs_w=0.389, n_bat=11, n_chs=18),
    "karachi kings":                dict(avg=176.2, bat_w=0.333, chs_w=0.579, n_bat=12, n_chs=19),
    "kent":                         dict(avg=177.5, bat_w=0.400, chs_w=0.476, n_bat=20, n_chs=21),
    "kolkata knight riders":        dict(avg=191.4, bat_w=0.476, chs_w=0.556, n_bat=21, n_chs=18),
    "lahore qalandars":             dict(avg=173.4, bat_w=0.435, chs_w=0.500, n_bat=23, n_chs=8),
    "lancashire":                   dict(avg=171.5, bat_w=0.571, chs_w=0.619, n_bat=21, n_chs=21),
    "leicestershire":               dict(avg=164.7, bat_w=0.222, chs_w=0.500, n_bat=18, n_chs=22),
    "london spirit":                dict(avg=138.1, bat_w=0.400, chs_w=0.143, n_bat=15, n_chs=7),
    "los angeles knight riders":    dict(avg=174.1, bat_w=0.200, chs_w=0.273, n_bat=10, n_chs=11),
    "lucknow super giants":         dict(avg=184.5, bat_w=0.435, chs_w=0.500, n_bat=23, n_chs=18),
    "manchester originals":         dict(avg=140.4, bat_w=0.467, chs_w=0.222, n_bat=15, n_chs=9),
    "melbourne renegades":          dict(avg=156.0, bat_w=0.133, chs_w=0.615, n_bat=15, n_chs=13),
    "melbourne stars":              dict(avg=159.6, bat_w=0.214, chs_w=0.611, n_bat=14, n_chs=18),
    "mi cape town":                 dict(avg=178.6, bat_w=0.688, chs_w=0.429, n_bat=16, n_chs=14),
    "mi emirates":                  dict(avg=173.8, bat_w=0.611, chs_w=0.556, n_bat=18, n_chs=18),
    "mi new york":                  dict(avg=168.0, bat_w=0.455, chs_w=0.529, n_bat=11, n_chs=17),
    "middlesex":                    dict(avg=166.0, bat_w=0.267, chs_w=0.261, n_bat=15, n_chs=23),
    "multan sultans":               dict(avg=185.2, bat_w=0.412, chs_w=0.533, n_bat=17, n_chs=15),
    "mumbai indians":               dict(avg=185.6, bat_w=0.550, chs_w=0.400, n_bat=20, n_chs=25),
    "northamptonshire":             dict(avg=181.9, bat_w=0.615, chs_w=0.500, n_bat=26, n_chs=18),
    "northern superchargers":       dict(avg=151.7, bat_w=0.636, chs_w=0.417, n_bat=11, n_chs=12),
    "nottinghamshire":              dict(avg=166.5, bat_w=0.467, chs_w=0.360, n_bat=15, n_chs=25),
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
    "somerset":                     dict(avg=187.9, bat_w=0.778, chs_w=0.774, n_bat=18, n_chs=31),
    "southern brave":               dict(avg=145.8, bat_w=0.417, chs_w=0.571, n_bat=12, n_chs=14),
    "st kitts and nevis patriots":  dict(avg=166.9, bat_w=0.188, chs_w=0.250, n_bat=16, n_chs=12),
    "st lucia kings":               dict(avg=171.9, bat_w=0.571, chs_w=0.588, n_bat=14, n_chs=17),
    "sunrisers eastern cape":       dict(avg=163.7, bat_w=0.619, chs_w=0.692, n_bat=21, n_chs=13),
    "sunrisers hyderabad":          dict(avg=200.8, bat_w=0.464, chs_w=0.533, n_bat=28, n_chs=15),
    "surrey":                       dict(avg=184.1, bat_w=0.719, chs_w=0.643, n_bat=32, n_chs=14),
    "sussex":                       dict(avg=179.5, bat_w=0.556, chs_w=0.412, n_bat=27, n_chs=17),
    "sydney sixers":                dict(avg=160.2, bat_w=0.571, chs_w=0.684, n_bat=14, n_chs=19),
    "sydney thunder":               dict(avg=166.6, bat_w=0.316, chs_w=0.364, n_bat=19, n_chs=11),
    "texas super kings":            dict(avg=172.2, bat_w=0.667, chs_w=0.375, n_bat=18, n_chs=8),
    "trent rockets":                dict(avg=150.6, bat_w=0.600, chs_w=0.467, n_bat=10, n_chs=15),
    "trinbago knight riders":       dict(avg=175.2, bat_w=0.611, chs_w=0.765, n_bat=18, n_chs=17),
    "washington freedom":           dict(avg=174.6, bat_w=0.700, chs_w=0.625, n_bat=10, n_chs=16),
    "welsh fire":                   dict(avg=129.9, bat_w=0.400, chs_w=0.385, n_bat=10, n_chs=13),
    "worcestershire":               dict(avg=172.7, bat_w=0.522, chs_w=0.400, n_bat=23, n_chs=20),
    "yorkshire":                    dict(avg=178.7, bat_w=0.556, chs_w=0.333, n_bat=18, n_chs=21),
}

# League average first-innings scores (same 1,284-match dataset)
LEAGUE_BATTING_AVG: dict[str, float] = {
    "IPL":         189.4,
    "PSL":         180.6,
    "T20_BLAST":   175.5,
    "CPL":         171.1,
    "MLC":         171.1,
    "SA20":        167.5,
    "BBL":         165.1,
    "ILT20":       160.9,
    "THE_HUNDRED": 144.1,
}

# Minimum games threshold for a stat to be trusted
_MIN_GAMES = 10
# Maximum probability impact from team-strength (cap swing at ±22%)
_MAX_WIN_ADJ = 0.22
# Score blending weight: fraction of (team_avg - league_avg) applied to projection
_SCORE_BLEND = 0.40
# Weight applied to bat-first and chase win rate edges (raised from 0.50→0.65 for stronger signal)
_WIN_WEIGHT = 0.65


def _fuzzy_lookup(name: str) -> dict | None:
    """Case-insensitive substring lookup for team name variants."""
    key = name.lower().strip()
    if key in TEAM_STATS:
        return TEAM_STATS[key]
    # Try keyword match
    for k, v in TEAM_STATS.items():
        words = [w for w in k.split() if len(w) > 3]
        if any(w in key for w in words):
            return v
    return None


def get_team_score_adj(batting_team: str, league: str) -> tuple[float, str]:
    """
    Returns (runs_adjustment, note).
    Positive → batting team historically scores above league avg, lift the projection.
    Blended at 40% weight and confidence-scaled by sample size.
    """
    s = _fuzzy_lookup(batting_team)
    if not s or s["n_bat"] < _MIN_GAMES:
        return 0.0, ""
    lg_avg = LEAGUE_BATTING_AVG.get(league, 170.0)
    raw_diff = s["avg"] - lg_avg
    if abs(raw_diff) < 3:
        return 0.0, ""
    conf = min(1.0, s["n_bat"] / 20.0)
    adj = raw_diff * _SCORE_BLEND * conf
    direction = "above" if raw_diff > 0 else "below"
    note = (f"Team batting strength ({batting_team}): "
            f"avg {s['avg']:.0f} vs league {lg_avg:.0f} "
            f"({direction} avg by {abs(raw_diff):.0f}r): {adj:+.0f} runs")
    return adj, note


def get_team_win_adj(batting_team: str, bowling_team: str, league: str) -> tuple[float, str]:
    """
    Returns (probability_adjustment, note).
    Positive → batting-first team more likely to win.
    Caps at ±MAX_WIN_ADJ.
    """
    bat_s  = _fuzzy_lookup(batting_team)
    bowl_s = _fuzzy_lookup(bowling_team)

    adj = 0.0
    parts = []

    bat_edge   = 0.0
    chase_edge = 0.0

    if bat_s and bat_s["n_bat"] >= _MIN_GAMES:
        # Batting team's historical bat-first win rate vs 50% baseline
        raw_edge = (bat_s["bat_w"] - 0.50) * _WIN_WEIGHT
        conf = min(1.0, bat_s["n_bat"] / 25.0)   # full confidence at 25+ games
        bat_edge = raw_edge * conf
        adj += bat_edge
        if abs(bat_edge) >= 0.02:
            parts.append(f"{batting_team} bat-first: {bat_s['bat_w']:.0%}")

    if bowl_s and bowl_s["n_chs"] >= _MIN_GAMES:
        # Bowling team's historical chase win rate vs 50%
        raw_edge = (bowl_s["chs_w"] - 0.50) * _WIN_WEIGHT
        conf = min(1.0, bowl_s["n_chs"] / 25.0)
        chase_edge = raw_edge * conf
        adj -= chase_edge  # good chasers hurt batting-first team's probability
        if abs(chase_edge) >= 0.02:
            parts.append(f"{bowling_team} chase: {bowl_s['chs_w']:.0%}")

    adj = max(-_MAX_WIN_ADJ, min(_MAX_WIN_ADJ, adj))

    # Always emit a signal if we have data — even a small edge is real
    if not parts:
        return 0.0, ""

    direction = "favours batting-first" if adj > 0 else "favours chase"
    note = f"Team strength ({', '.join(parts)}): {adj:+.0%} ({direction})"
    return adj, note
