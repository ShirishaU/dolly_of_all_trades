"""
Core projection engine.
Implements the algorithm from Section 9.2 of the Ballers Global Cricket Model.
"""
from dataclasses import dataclass, field
from typing import List, Optional
import math

from config import (
    BSS_ADJUSTMENT, FORMAT_MULTIPLIER, BASE_DEW_BOOST,
    HOME_ADVANTAGE, HIGH_CONFIDENCE_THRESHOLD, MED_CONFIDENCE_THRESHOLD,
    LEAGUE_PHASE_AVERAGES, CURRENT_SEASON_PHASE_AVGS, PROJ_HALF_WIDTH, HIGH_VAR_TEAMS,
)
from data.venues import get_venue, Venue
from data.players import get_player
from data.weather_client import get_weather_for_match, WEATHER_SENSITIVE_LEAGUES
from data.team_stats import get_team_score_adj, get_team_win_adj

# Role-based batting contribution weights: openers face 20 overs, tail ~3 balls.
# Used by the XI batting quality differential in calculate_projection().
_ROLE_BAT_WEIGHT: dict[str, float] = {
    "OPENER":       1.00,
    "TOP_ORDER":    0.85,
    "WK_BATTER":    0.75,
    "MIDDLE_ORDER": 0.65,
    "ALL_ROUNDER":  0.65,
    "FINISHER":     0.50,
    "BOWLER":       0.20,
}


def _weighted_bat_total(xi: list, team: str = None) -> float:
    """Role-weighted sum of batting_adj for an XI. Used for pre-match quality diff."""
    total = 0.0
    for _n in xi:
        _p = get_player(_n, team=team)
        if _p:
            total += _p.batting_adj * _ROLE_BAT_WEIGHT.get(_p.role, 0.60)
    return total


@dataclass
class MatchData:
    """All inputs required by the projection engine for one innings."""
    league: str  # IPL | PSL | T20_BLAST | etc.
    venue_key: str  # venue lookup key
    batting_team: str
    bowling_team: str
    batting_xi: List[str]  # player names
    bowling_xi: List[str]  # player names
    absent_players: List[str]  # confirmed absent from either team
    is_night_game: bool = True
    is_playoff: bool = False
    is_dead_rubber_batting: bool = False  # batting team has nothing to play for
    is_dead_rubber_bowling: bool = False  # bowling/defending team has nothing to play for
    weather_cloud_cover: float = 0.0  # 0.0–1.0 for English/SA/BBL conditions
    weather_wind_kmh: float = 0.0  # wind speed (relevant for Cape Town)
    batting_team_bss: str = "AVERAGE"  # ELITE | STRONG | AVERAGE | WEAK | DEPLETED
    # Live match state (blank for pre-match prediction)
    current_score: int = 0
    current_wickets: int = 0
    current_over: float = 0.0  # e.g. 6.3 = end of 6th over, 3 balls into 7th
    current_batter_sr: float = 0.0  # SR of batter currently at crease
    current_bowler_economy: float = 0.0
    match_number_in_venue: int = 1  # for PSL worn-pitch calculation
    # Phase-level ball-by-ball data (populated from live or historical feed)
    powerplay_runs: int = 0  # actual runs scored in overs 1-6 (0 if not yet done)
    powerplay_wickets: int = 0  # wickets in powerplay
    middle_runs: int = 0  # actual overs 7-15 runs (0 if not yet done)
    middle_wickets: int = 0
    innings_complete: bool = False  # True when 1st innings is fully done (all out / 20 ovs)
    # Impact substitute (IPL rule: one player per team can be swapped mid-match)
    # The impact sub adds to effective batting depth — their adj is applied ON TOP of the XI.
    batting_impact_sub: str = ""  # name of the batting team's impact sub (blank if none)
    bowling_impact_sub: str = ""  # name of the bowling team's impact sub
    # Enrichment fields (auto-populated, not required by callers)
    match_id: str = ""  # Cricbuzz match ID for live API lookups
    pitch_condition: str = "unknown"  # "batting_friendly" | "bowling_friendly" | "neutral" | "unknown"
    toss_winner: str = ""  # team name that won the toss (blank if unknown/pre-toss)
    # Absence gate: must be True when any absent player has CONFIRM_BEFORE_MATCH flag.
    # Forces the caller to explicitly acknowledge absence before a signal can fire.
    xi_absences_acknowledged: bool = False
    # Squad freshness — set to number of new overseas/star signings vs H2H period.
    # When batting or bowling team has ≥3 new signings, H2H weight is halved.
    batting_new_signings: int = 0
    bowling_new_signings: int = 0
    # Special match context (e.g., tied matches, super overs, etc.)
    context: dict = field(default_factory=dict)


@dataclass
class LiveAdjustment:
    low_adj: int = 0
    high_adj: int = 0
    certainty: float = 0.5
    notes: List[str] = field(default_factory=list)


@dataclass
class ProjectionRange:
    low: int
    high: int
    midpoint: int
    confidence: float  # 0.0–1.0
    league: str
    venue: str
    adjustments: List[str]  # human-readable breakdown
    batting_team_win_prob: float = 0.50
    context: dict = field(default_factory=dict)  # structured analysis data for UI

    def __str__(self):
        conf_label = (
            "HIGH" if self.confidence >= HIGH_CONFIDENCE_THRESHOLD
            else "MEDIUM" if self.confidence >= MED_CONFIDENCE_THRESHOLD
            else "LOW"
        )
        return (
            f"Projection: {self.low}–{self.high} (mid {self.midpoint}) | "
            f"Confidence: {conf_label} ({self.confidence:.0%}) | "
            f"Win prob (batting team): {self.batting_team_win_prob:.0%}"
        )


# ─────────────────────────────────────────────────────────────────────────────
# Weather adjustment — English / SA / BBL conditions
# ─────────────────────────────────────────────────────────────────────────────
def get_weather_adjustment(match: MatchData) -> tuple[int, str]:
    league = match.league
    cloud = match.weather_cloud_cover  # 0.0–1.0
    wind = match.weather_wind_kmh

    if league in ("T20_BLAST", "THE_HUNDRED"):
        # Recalibrated May 2026: -25 was too aggressive (Derbyshire scored 12 RPO under 100%
        # cloud at Grace Road, Leicester — BUG-FIX: comment previously said Derby, which is wrong;
        # the match was at Grace Road not County Ground Derby).
        # New scale: 90%+ cloud -> -18, 70%+ -> -12, 40%+ -> -6.
        if cloud >= 0.90:
            return -18, f"Heavy overcast ({cloud:.0%} cloud cover) — significant swing/seam: -18 runs"
        if cloud >= 0.70:
            return -12, f"Overcast ({cloud:.0%} cloud cover) — moderate swing/seam: -12 runs"
        if cloud >= 0.40:
            return -6, f"Partial cloud ({cloud:.0%}) — some movement: -6 runs"
        return 0, ""

    if league == "SA20":
        adj = 0
        notes = []
        if wind >= 30:  # Cape Doctor threshold
            adj -= 8
            notes.append(f"Cape Doctor wind ({wind:.0f} km/h): -8 runs")
        if match.venue_key == "wanderers":
            adj += 10
            notes.append("Wanderers altitude 1700m: +10 runs")
        return adj, " | ".join(notes) if notes else "Standard SA conditions"

    if league == "BBL":
        venue = get_venue(match.venue_key, league)
        if venue and venue.ground_size == "LARGE":
            return -8, f"Large ground ({venue.name}): -8 runs"
        return 0, ""

    if league == "ILT20":
        # Desert conditions (UAE/Oman): heat affects pitch behavior
        # No actual temperature data available, so use conservative estimates
        # based on typical desert venue characteristics
        adj = 0
        notes = []
        # ILT20 venues (Sharjah, Abu Dhabi, Dubai) typically 35-40°C in May-June
        # Drier pitch → less swing, faster outfield, but hot means shorter boundaries
        # Conservative estimate: +2 to +5 runs for open stadium effect
        # But: dry pitch means less help for spinners, more pace
        # Net effect: typically NEUTRAL to slightly SLOWER scoring
        if match.is_night_game:
            adj += 3
            notes.append("Night game in desert: better batting conditions: +3 runs")
        else:
            adj -= 4
            notes.append("Day game in desert heat: tougher batting, drier pitch: -4 runs")

        # Wind in deserts can be significant
        if wind >= 25:
            adj -= 6
            notes.append(f"Strong desert wind ({wind:.0f} km/h): shorter boundaries, difficult batting: -6 runs")
        elif wind >= 15:
            adj -= 2
            notes.append(f"Moderate wind ({wind:.0f} km/h): -2 runs")

        return adj, " | ".join(notes) if notes else "Standard ILT20 desert conditions"

    if league == "MLC":
        adj = 0
        notes = []
        # US venues (Texas, NC, Florida, California) see meaningful weather variation:
        # thunderstorms, high humidity, coastal wind. Cloud cover aids seam movement
        # on these pitches (tend to have more grass than Asian strips).
        if cloud >= 0.70:
            adj -= 6
            notes.append(f"Overcast ({cloud:.0%}) — humidity/movement: -6 runs")
        elif cloud >= 0.40:
            adj -= 3
            notes.append(f"Partial cloud ({cloud:.0%}) — slight movement: -3 runs")
        if wind >= 25:
            adj -= 5
            notes.append(f"Strong wind ({wind:.0f} km/h): -5 runs")
        elif wind >= 15:
            adj -= 2
            notes.append(f"Moderate wind ({wind:.0f} km/h): -2 runs")
        return adj, " | ".join(notes) if notes else ""

    if league == "LPL":
        # No calibrated cloud/wind-to-runs coefficient for Sri Lankan grounds
        # yet (unlike T20_BLAST's Grace Road-derived scale or SA20/ILT20's
        # wind thresholds) — deliberately not inventing one by analogy to
        # unrelated grounds. Returning a non-empty note here (not the bare
        # `return 0, ""` below) matters: match.weather_cloud_cover was already
        # set to the live reading by the caller before this runs, and the
        # caller only appends that "[LIVE WEATHER]" note to the UI when this
        # function's own note is non-empty too — without an explicit branch,
        # LPL fell through to `return 0, ""` silently, so the dashboard showed
        # a live cloud/wind reading implying it affected the projection when
        # it never did (confirmed real, 2026-07-19). Dew factor for chase
        # conditions is handled separately, per-venue, in Step 6 below.
        return 0, "Live weather observed — no calibrated LPL run adjustment yet (dew factor handled separately by venue)"

    return 0, ""


# ─────────────────────────────────────────────────────────────────────────────
# Player flag scanner — scans both XIs for batting + bowling adjustments
# ─────────────────────────────────────────────────────────────────────────────
def scan_player_flags(match: MatchData) -> tuple[int, float, List[str]]:
    """Returns (total_runs_adjustment, probability_adjustment, notes)."""
    total_runs = 0
    total_prob = 0.0
    notes = []

    # ── Auto-detect WT20WC absent players for WBlast matches (Jun 12–Jul 5) ──
    # During the Women's T20 World Cup, county players playing in WBlast are automatically
    # marked absent if they're part of the tournament squad. No manual entry needed.
    auto_absent = []
    if match.league in ("WBlast", "WBLAST_2026", "T20_BLAST_WOMEN"):
        try:
            from data.config import is_wt20wc_window, get_absent_players
            match_date = match.context.get("match_date") if match.context else None
            if match_date and is_wt20wc_window(match_date):
                # Determine county code from either team (both same county)
                # For WBlast, try to extract county from team name
                for team in [match.batting_team, match.bowling_team]:
                    county_code = None
                    if "_W" in team or "Women" in team:
                        # Try to map team name to county code (e.g., "Surrey Women" → "SUR_W")
                        team_lower = team.lower().replace(" women", "").replace("women ", "")
                        _COUNTY_MAP = {
                            "surrey": "SUR_W", "lancashire": "LAN_W", "northamptonshire": "NTH_W",
                            "yorkshire": "YOR_W", "midlands": "MID_W", "essex": "ESS_W",
                            "vat": "VAT_W", "somerset": "SOM_W", "durham": "DUR_W",
                            "blazers": "BLZ_W", "northwest": "NWL_W", "oxford": "OXF_W",
                            "devon": "DEV_W", "cheshire": "CHE_W", "east": "EKB_W",
                            "gloucestershire": "GLO_W", "hampshire": "HAM_W", "kent": "KEN_W",
                        }
                        for keyword, code in _COUNTY_MAP.items():
                            if keyword in team_lower:
                                county_code = code
                                break

                    if county_code:
                        absent_list = get_absent_players(county_code)
                        auto_absent.extend(absent_list)
                        if absent_list:
                            notes.append(f"AUTO-ABSENT (WT20WC Jun 12-Jul 5): {', '.join(absent_list)}")
                        break
        except ImportError:
            pass  # config.py not available, skip auto-detection

    # Combine auto-detected + manually-provided absences
    all_absent = list(set(match.absent_players + auto_absent))

    # Absence adjustments — team-aware (Jul 2026 fix).
    # absent_players covers BOTH sides, but the stored absence_* values are
    # written from the player's own team's perspective. Previously the sign
    # gates (adj<0 / adj>0) applied a missing batter's runs penalty to whichever
    # team happened to be batting — wrong direction whenever the absent player
    # was on the bowling side. Resolve the player's side via p.teams first.
    from config import team_matches as _abs_tm
    _bat_team_lo  = (match.batting_team or "").lower()
    _bowl_team_lo = (match.bowling_team or "").lower()

    def _absent_side(p) -> str:
        """'bat' | 'bowl' | '' — which side of THIS match the player is on.

        A player's `teams` list spans their whole history (multi-group
        tournaments, loans/transfers), so it can legitimately contain BOTH
        this match's teams (confirmed real: players listed under e.g.
        ["WAR_W", ..., "YRK_W", ...]). Checking batting first and returning
        immediately always resolved those players to "bat" regardless of
        which side they're actually absent from. If both sides match,
        that's genuinely ambiguous from this data alone — return "" and let
        the caller's existing sign-gated fallback handle it, rather than
        silently guessing.
        """
        is_bat  = any(_bat_team_lo  and _abs_tm(t, _bat_team_lo)  for t in (p.teams or []))
        is_bowl = any(_bowl_team_lo and _abs_tm(t, _bowl_team_lo) for t in (p.teams or []))
        if is_bat and is_bowl:
            return ""
        if is_bat:
            return "bat"
        if is_bowl:
            return "bowl"
        return ""

    for absent in all_absent:
        p = get_player(absent)
        if not p:
            continue
        side = _absent_side(p)
        if side == "bat":
            # Batting side missing a player: score drops, their win prob drops
            if p.absence_batting_adj:
                total_runs += p.absence_batting_adj
                notes.append(f"ABSENT {p.name} (batting side): {p.absence_batting_adj:+d} runs")
            if p.absence_prob_adj:
                total_prob -= abs(p.absence_prob_adj)
                notes.append(f"ABSENT {p.name}: {-abs(p.absence_prob_adj):+.0%} batting team")
        elif side == "bowl":
            # Bowling side missing a player: batting team faces a weaker XI
            if p.absence_bowling_adj:
                total_runs += p.absence_bowling_adj
                notes.append(f"ABSENT {p.name} (bowling side): {p.absence_bowling_adj:+d} runs (batting team gains)")
            if p.absence_prob_adj:
                total_prob += abs(p.absence_prob_adj)
                notes.append(f"ABSENT {p.name}: {abs(p.absence_prob_adj):+.0%} batting team (opponent weakened)")
        else:
            # Team unresolvable — legacy sign-gated behaviour
            if p.absence_batting_adj < 0:
                total_runs += p.absence_batting_adj
                notes.append(f"ABSENT {p.name}: batting adj {p.absence_batting_adj:+d} runs")
            if p.absence_bowling_adj > 0:
                total_runs += p.absence_bowling_adj
                notes.append(f"ABSENT {p.name}: bowling adj {p.absence_bowling_adj:+d} runs (batting team gains)")
            total_prob += p.absence_prob_adj
            if p.absence_prob_adj != 0:
                notes.append(f"ABSENT {p.name}: prob adj {p.absence_prob_adj:+.0%}")

    # Impact sub — batting team's sub adds batting depth (+ve batting_adj, +ve batting_sr_trigger potential)
    # Applied additive: the sub comes in for a non-batting player so the XI effectively gets stronger.
    if match.batting_impact_sub:
        p = get_player(match.batting_impact_sub, team=match.batting_team)
        if p:
            adj = p.batting_adj if p.batting_adj else 0
            # BSS recalc hint in notes only; BSS itself is fixed at build time
            notes.append(f"Impact sub {p.name} (bat): {adj:+d} runs")
            total_runs += adj
    if match.bowling_impact_sub:
        p = get_player(match.bowling_impact_sub, team=match.bowling_team)
        if p and p.bowling_adj != 0:
            adj = round(p.bowling_adj * 0.5)  # same pre-match fraction as regular bowlers
            total_runs += adj
            notes.append(f"Impact sub {p.name} (bowl): {adj:+d} runs")

    # Bowler quality in bowling XI
    for bowler_name in match.bowling_xi:
        p = get_player(bowler_name, team=match.bowling_team)
        if p and p.bowling_adj != 0:
            # Only apply a fractional bowling adjustment pre-match (full adj used in live mode)
            adj = round(p.bowling_adj * 0.5)
            total_runs += adj
            if adj != 0:
                notes.append(f"{p.name} bowling: {adj:+d} runs (pre-match)")

    # Debutant penalty — batting-side player with "DEBUTANT" in flags.
    # (Previously grepped the NAME string for "debutant", which never matches a
    # real player name — the check was dead code.)
    for n in match.batting_xi:
        _dp = get_player(n, team=match.batting_team)
        if _dp and any("DEBUTANT" in f.upper() for f in (_dp.flags or [])):
            total_runs -= 15
            notes.append(f"Debutant in XI ({_dp.name}): -15 runs")

    # SR trigger (live only): fire for the single highest-impact T1 batter
    # when team is past over_trigger AND batting at or above player's sr threshold.
    # Uses team SR as proxy — only fires for top candidate to avoid stacking.
    if match.current_over >= 1.0 and match.current_score > 0:
        team_sr = (match.current_score * 100.0) / (match.current_over * 6.0)
        best_candidate = None
        for bat_name in match.batting_xi:
            p = get_player(bat_name, team=match.batting_team)
            if not p or p.batting_sr_trigger <= 0 or p.batting_adj <= 0:
                continue
            if p.tier not in ("T1_EXPLOSIVE", "T1_POWER"):
                continue
            if match.current_over < p.over_trigger:
                continue
            if team_sr >= p.batting_sr_trigger:
                if best_candidate is None or p.batting_adj > best_candidate.batting_adj:
                    best_candidate = p
        if best_candidate:
            total_runs += best_candidate.batting_adj
            notes.append(
                f"SR trigger {best_candidate.name} (team SR {team_sr:.0f} ≥ "
                f"{best_candidate.batting_sr_trigger:.0f}, ov {match.current_over:.1f}): "
                f"+{best_candidate.batting_adj} runs"
            )

    return total_runs, total_prob, notes


# ─────────────────────────────────────────────────────────────────────────────
# PP wickets-in-hand multiplier
# ─────────────────────────────────────────────────────────────────────────────
def _pp_0wkt_multiplier(match: MatchData, pp_runs: int) -> tuple[float, str]:
    """
    Tier-aware powerplay wickets-in-hand multiplier.
    Captures the structural advantage of two set openers carrying momentum
    into the middle overs. Applied to middle-overs projection ONLY.

    Returns (multiplier, note_string). multiplier=1.0 means no boost.
    """
    from data.players import get_player

    if match.powerplay_wickets > 1:
        return 1.0, ""

    # Base multiplier from PP run rate (runs per 6 overs)
    pp_rr = pp_runs / 6.0
    if pp_rr >= 12.0:  # 72+ runs: dominant PP
        base = 1.08
    elif pp_rr >= 10.0:  # 60–71 runs: strong PP
        base = 1.05
    elif pp_rr >= 8.5:  # 51–59 runs: solid PP
        base = 1.02
    else:
        return 1.0, ""  # below 51 runs — no boost warranted

    # Wickets modifier: 0 wkts = full boost, 1 wkt = scaled by opener tier quality.
    # When T1_EXPLOSIVE openers are in the XI, losing 1 in PP is a bigger setback
    # than losing a T2 opener — so the boost is more heavily penalised.
    # Range: 0.40 (all-T1 XI) → 0.60 (all lower-tier XI).
    if match.powerplay_wickets == 0:
        wicket_mult = 1.0
    else:
        # Re-derive opener tier score (already computed below but repeated here for clarity)
        _wkt_tier = 0.0
        _wkt_checked = 0
        for _wn in (match.batting_xi or []):
            if _wkt_checked >= 2:
                break
            _wp = get_player(_wn, team=match.batting_team)
            if _wp is None:
                _wkt_tier += 0.5
            elif _wp.tier == "T1_EXPLOSIVE":
                _wkt_tier += 1.0
            elif _wp.tier == "T1_POWER":
                _wkt_tier += 0.8
            elif _wp.tier == "T2":
                _wkt_tier += 0.5
            else:
                _wkt_tier += 0.2
            _wkt_checked += 1
        if _wkt_checked == 0:
            _wkt_tier = 1.0
        # High-tier XI → lower multiplier (losing a quality opener hurts more)
        # _wkt_tier range: 0.4–2.0 for 2 openers; normalise to 0–1 → mult 0.60→0.40
        _tier_norm = min(_wkt_tier / 2.0, 1.0)
        wicket_mult = 0.60 - 0.20 * _tier_norm

    # Tier modifier: boost scales with quality of the two openers
    tier_score = 0.0
    checked = 0
    for name in (match.batting_xi or []):
        if checked >= 2:
            break
        p = get_player(name, team=match.batting_team)
        if p is None:
            tier_score += 0.5  # assume T2 when unknown
        elif p.tier == "T1_EXPLOSIVE":
            tier_score += 1.0
        elif p.tier == "T1_POWER":
            tier_score += 0.8
        elif p.tier == "T2":
            tier_score += 0.5
        else:
            tier_score += 0.2  # BOWLER/KEEPER as opener — minimal boost
        checked += 1
    if checked == 0:
        tier_score = 1.0  # fallback: two T2 batters

    tier_mult = 0.7 + (tier_score * 0.15)  # range ~0.84–1.00
    multiplier = 1.0 + ((base - 1.0) * wicket_mult * tier_mult)
    multiplier = min(multiplier, 1.12)  # hard cap

    wkt_label = f"{match.powerplay_wickets}-wkt"
    note = (
        f"PP {wkt_label} boost ({pp_runs} runs, rr={pp_rr:.1f}): "
        f"base×{base} × wkt×{wicket_mult} × tier×{tier_mult:.2f} → ×{multiplier:.3f} on middle overs"
    )
    return multiplier, note


# ─────────────────────────────────────────────────────────────────────────────
# Phase-aware live projection
# ─────────────────────────────────────────────────────────────────────────────
def calculate_live_projection(match: MatchData) -> LiveAdjustment:
    if match.current_over < 0.5:
        return LiveAdjustment(certainty=0.3)

    # Use current-season phase averages for predictions; fall back to multi-year aggregate
    phases = (CURRENT_SEASON_PHASE_AVGS.get(match.league)
              or LEAGUE_PHASE_AVERAGES.get(match.league)
              or LEAGUE_PHASE_AVERAGES["UNKNOWN"])
    pp_avg = phases["pp"]  # expected powerplay (6 ov)
    mid_avg = phases["middle"]  # expected middle (9 ov)
    death_avg = phases["death"]  # expected death (5 ov)
    full_avg = pp_avg + mid_avg + death_avg

    current_over = match.current_over
    overs_done = current_over
    notes = []

    # Determine current phase
    in_pp = current_over <= 6.0
    in_middle = 6.0 < current_over <= 15.0
    in_death = current_over > 15.0

    # ── Phase-by-phase projection ─────────────────────────────────────────
    if in_pp:
        # Powerplay not yet complete: project rest of pp using current rr, then phases
        current_rr = match.current_score / current_over if current_over > 0 else 9.0
        pp_rr_avg = pp_avg / 6.0
        # Blend current rr 50% with phase average to avoid over-fitting to early overs
        blend = min(1.0, current_over / 6.0)
        projected_pp_rr = current_rr * blend * 0.6 + pp_rr_avg * (1 - blend * 0.6)
        remaining_pp = 6.0 - current_over
        projected_pp_remaining = projected_pp_rr * remaining_pp
        projected_total = (match.current_score + projected_pp_remaining
                           + mid_avg + death_avg)
        notes.append(f"Powerplay (ov {current_over:.1f}): pace "
                     f"{current_rr:.1f} rpo → proj full score ~{projected_total:.0f}")

    elif in_middle:
        # Know actual powerplay; project remaining middle + death
        actual_pp = match.powerplay_runs if match.powerplay_runs > 0 else pp_avg
        pp_diff = actual_pp - pp_avg  # positive = fast start
        runs_in_middle_so_far = match.current_score - actual_pp
        overs_into_middle = current_over - 6.0
        if overs_into_middle > 0:
            middle_rr_so_far = runs_in_middle_so_far / overs_into_middle
            mid_rr_avg = mid_avg / 9.0
            remaining_middle = 15.0 - current_over
            # Heavier regression to mean in middle overs — graded by how many
            # overs we've actually seen, not a flat 50/50. Confirmed real bug
            # (2026-07-18): right at the PP/middle boundary (e.g. over 6.1),
            # overs_into_middle is a near-zero denominator, so middle_rr_so_far
            # can be wildly unstable (20 runs / 0.1 overs = 200 rpo) — a flat
            # 50% weight on that still produced a projected total over 1000 for
            # a 20-over innings. sample_weight ramps 0→1 over the first 3 overs
            # of the middle phase (mirrors the powerplay branch's own
            # current_over/6.0 ramp above); at weight=0 this collapses to pure
            # mid_rr_avg, at weight=1 it's identical to the original 50/50.
            sample_weight = min(1.0, overs_into_middle / 3.0)
            projected_mid_rr = (middle_rr_so_far * sample_weight * 0.5
                                 + mid_rr_avg * (1 - sample_weight * 0.5))
            projected_remaining_mid = projected_mid_rr * remaining_middle
        else:
            projected_remaining_mid = mid_avg
        # Death projection: adjust upward if fast start, downward if many wickets
        wicket_factor = max(0.6, 1.0 - match.current_wickets * 0.04)
        # BUG D-2: guard against division by zero if venue config has pp_avg=0
        pp_factor = max(0.85, min(1.15, 1.0 + (pp_diff / pp_avg) * 0.3)) if pp_avg > 0 else 1.0
        projected_death = death_avg * wicket_factor * pp_factor
        projected_total = match.current_score + projected_remaining_mid + projected_death

        # ── PP wickets-in-hand boost: set openers accelerate through middle overs ──
        # Applied ONLY to projected_remaining_mid, not death overs — by over 16
        # team composition changes regardless of who opened.
        mult, mult_note = _pp_0wkt_multiplier(match, actual_pp)
        if mult > 1.0:
            old_mid = projected_remaining_mid
            projected_remaining_mid *= mult
            mid_boost = projected_remaining_mid - old_mid
            projected_total = match.current_score + projected_remaining_mid + projected_death
            notes.append(f"{mult_note} (+{mid_boost:.0f} runs to middle overs)")

        notes.append(f"Middle overs (PP was {actual_pp}, {match.current_wickets}w): "
                     f"proj total ~{projected_total:.0f}")

    else:
        # In death overs — project from current pace
        actual_pp = match.powerplay_runs if match.powerplay_runs > 0 else pp_avg
        actual_mid = match.middle_runs if match.middle_runs > 0 else mid_avg
        overs_into_death = current_over - 15.0
        runs_in_death_so_far = match.current_score - actual_pp - actual_mid
        remaining_death = 20.0 - current_over
        if overs_into_death > 0:
            death_rr_so_far = max(0, runs_in_death_so_far) / overs_into_death
            death_rr_avg = death_avg / 5.0
            # Bowling quality adjustment for remaining death overs.
            # bowling_adj on a player is in runs over the full innings; scale to per-over impact.
            # Use the bowling XI to estimate which quality bowlers still have overs remaining.
            _death_bowl_adj_rr = 0.0
            if match.bowling_xi:
                _bowl_adjs = []
                for _bn in match.bowling_xi:
                    _bp = get_player(_bn, team=match.bowling_team)
                    if _bp and _bp.bowling_adj < 0:  # negative = suppresses runs (good)
                        _bowl_adjs.append(_bp.bowling_adj)
                if _bowl_adjs:
                    # Top 2 death bowlers (lowest adj = best) likely bowl overs 17-20
                    _top2 = sorted(_bowl_adjs)[:2]
                    # bowling_adj is in runs over full innings (~20 ov); scale to per-over
                    # Remaining overs weight: use min(remaining_death / 2.0, 1.0)
                    _death_scale = min(remaining_death / 2.0, 1.0) * 0.4
                    _death_bowl_adj_rr = (sum(_top2) / len(_top2)) / 20.0 * _death_scale
                    if abs(_death_bowl_adj_rr) >= 0.1:
                        notes.append(
                            f"Death bowling quality adj: {_death_bowl_adj_rr:+.1f} RR "
                            f"({', '.join([b for b in match.bowling_xi if (p2:=get_player(b, team=match.bowling_team)) and p2.bowling_adj in _top2][:2])})"
                        )
            # In death, weight current pace much more heavily
            projected_death_rr = death_rr_so_far * 0.75 + (death_rr_avg + _death_bowl_adj_rr) * 0.25
            projected_total = match.current_score + projected_death_rr * remaining_death
        else:
            projected_total = match.current_score + death_avg

        # ── Hard cap: wickets remaining severely limits scoring ───────────
        # With N wickets left in R overs, max realistic addition ≈
        # wickets_left × avg_runs_per_wicket_in_death (≈8) + tailender_rr × overs
        wickets_left = max(0, 10 - match.current_wickets)
        if wickets_left <= 3 and remaining_death > 0:
            tail_rr = 5.5 if wickets_left == 1 else 6.5 if wickets_left == 2 else 7.5
            max_addition = tail_rr * remaining_death
            capped = match.current_score + max_addition
            if capped < projected_total:
                projected_total = capped
                notes.append(f"Wickets cap ({wickets_left}w left, {remaining_death:.1f} ov): "
                             f"max ~{capped:.0f}")

        notes.append(f"Death (ov {current_over:.1f}): {match.current_wickets}w down, "
                     f"proj total ~{projected_total:.0f}")

    # ── State outcome lookup: blend physics with historical precedent ─────
    # Looks up (league, over, wickets, RPO) in the pre-built Cricsheet table
    # and nudges projected_total toward the empirical mean for this state.
    # Weight: 25% state (10-49 samples) or 35% (50+ samples); physics dominant.
    try:
        from models.state_outcome_lookup import get_state_outcome as _gso
        _state = _gso(match.league, current_over, match.current_wickets,
                      match.current_score)
        if _state:
            _blend_w = 0.35 if _state["n"] >= 50 else 0.25
            _blended = projected_total * (1 - _blend_w) + _state["mean"] * _blend_w
            _rpo = match.current_score / current_over if current_over > 0 else 0
            notes.append(
                f"State lookup (ov {int(current_over)}, {match.current_wickets}w, "
                f"RPO {_rpo:.1f}): hist mean {_state['mean']} "
                f"[p25 {_state['p25']}–p75 {_state['p75']}, n={_state['n']}] "
                f"→ blend {_blended:.0f} ({_blend_w:.0%} hist / "
                f"{1-_blend_w:.0%} physics)"
            )
            projected_total = _blended
    except Exception:
        pass

    # ── Build adjustment relative to static venue base ────────────────────
    adj_mid = projected_total - full_avg  # deviation from league average
    # Range narrows as more overs are bowled (certainty increases)
    certainty = min(0.95, 0.30 + (overs_done / 20.0) * 0.65)
    # high-SR batter at crease widens ceiling
    sr_boost = 0
    if match.current_batter_sr > 180:
        sr_boost = 18
        notes.append(f"High SR batter ({match.current_batter_sr:.0f}): ceiling +{sr_boost}")
    elif match.current_batter_sr > 160:
        sr_boost = 10
        notes.append(f"Elevated SR batter ({match.current_batter_sr:.0f}): ceiling +{sr_boost}")

    # Economy-based floor/ceiling tweak
    eco_adj = 0
    if match.current_bowler_economy > 0:
        if match.current_bowler_economy < 6.0:
            eco_adj = -8
            notes.append(f"Tight bowler (eco {match.current_bowler_economy:.1f}): floor {eco_adj}")
        elif match.current_bowler_economy > 11.0:
            eco_adj = +8
            notes.append(f"Expensive bowler (eco {match.current_bowler_economy:.1f}): ceiling +{eco_adj}")

    # Wicket penalty on top (5 runs per wicket above expected for this phase)
    expected_wickets = _expected_wickets_at_over(current_over)
    excess_wickets = max(0, match.current_wickets - expected_wickets)
    wkt_floor_adj = -int(excess_wickets * 5)
    if wkt_floor_adj < 0:
        notes.append(f"Wickets {match.current_wickets} (expected ~{expected_wickets}): "
                     f"floor adj {wkt_floor_adj}")

    return LiveAdjustment(
        low_adj=int(adj_mid + eco_adj + wkt_floor_adj - 5),
        high_adj=int(adj_mid + eco_adj + sr_boost + 5),
        certainty=certainty,
        notes=notes,
    )


def _expected_score_fraction(over: float, league: str) -> float:
    """Fraction of a typical innings scored by `over`, derived from the league's
    phase averages (pp = ov 1-6, middle = 7-15, death = 16-20).

    Replaces the old LINEAR over/20 assumption in the live win signals: T20
    scoring is front-loaded in the powerplay and back-loaded at the death, so
    a linear par overstated the expected score in overs 7-15 and made every
    mid-innings batting side look slightly behind.
    """
    phases = (CURRENT_SEASON_PHASE_AVGS.get(league)
              or LEAGUE_PHASE_AVERAGES.get(league)
              or LEAGUE_PHASE_AVERAGES["UNKNOWN"])
    total = phases["pp"] + phases["middle"] + phases["death"]
    if total <= 0:
        return min(1.0, over / 20.0)
    pp_f    = phases["pp"] / total
    mid_f   = phases["middle"] / total
    death_f = phases["death"] / total
    if over <= 6.0:
        return pp_f * (over / 6.0)
    if over <= 15.0:
        return pp_f + mid_f * ((over - 6.0) / 9.0)
    return pp_f + mid_f + death_f * ((min(over, 20.0) - 15.0) / 5.0)


def _expected_wickets_at_over(over: float) -> int:
    """Typical wickets down at a given over based on T20 empirical data."""
    if over <= 6:  return 1
    if over <= 10: return 2
    if over <= 15: return 3
    if over <= 18: return 5
    return 6


# ─────────────────────────────────────────────────────────────────────────────
# PSL pitch wear — Karachi worn pitch variable
# ─────────────────────────────────────────────────────────────────────────────
def get_pitch_wear_adjustment(match: MatchData) -> tuple[int, str]:
    if match.league == "PSL" and match.venue_key == "national_stadium_karachi":
        if match.match_number_in_venue >= 15:
            return -20, f"Karachi worn pitch (match #{match.match_number_in_venue} at venue): -20 runs"
        if match.match_number_in_venue >= 8:
            return -10, f"Karachi wearing pitch (match #{match.match_number_in_venue}): -10 runs"
    return 0, ""


# ─────────────────────────────────────────────────────────────────────────────
# Motivation adjustment
# ─────────────────────────────────────────────────────────────────────────────
def get_motivation_adjustment(match: MatchData) -> tuple[float, str]:
    if match.is_dead_rubber_batting and not match.is_dead_rubber_bowling:
        return -0.10, "Dead rubber: batting team qualified — motivation minimum (-10%)"
    if match.is_dead_rubber_bowling and not match.is_dead_rubber_batting:
        return +0.10, "Dead rubber: bowling team qualified — desperate batting team (+10%)"
    if match.is_playoff:
        return +0.05, "Playoff match: peak motivation for both sides"
    return 0.0, ""


# ─────────────────────────────────────────────────────────────────────────────
# Main projection function
# ─────────────────────────────────────────────────────────────────────────────
def calculate_projection(match: MatchData) -> ProjectionRange:
    adjustments = []

    # ── Tied match detection: if context indicates regulation tie, return 50-50 ──
    if match.context and match.context.get("is_tied_match"):
        return ProjectionRange(
            low=match.context.get("batting_team_1i_low", 150),
            high=match.context.get("batting_team_1i_high", 200),
            midpoint=match.context.get("batting_team_1i_mid", 175),
            confidence=0.40,  # Low confidence — super over dynamics override form
            league=match.league,
            venue=match.venue_key,
            adjustments=["Regulation tie detected — super over outcome unpredictable"],
            batting_team_win_prob=0.50,  # Equal chance for either team in super over
        )

    # ── 1st innings complete: lock projection to actual score, compute chase win prob ──
    innings_done = (
            match.innings_complete
            or match.current_wickets >= 10
            or match.current_over >= 20.0
    )
    if innings_done and match.current_score > 0:
        venue: Venue | None = get_venue(match.venue_key, match.league)
        venue_avg_raw = venue.effective_avg() if venue else 175
        # Apply format multiplier so THE_HUNDRED (100-ball) scores compare to the right baseline
        _fmt_mult = FORMAT_MULTIPLIER.get(match.league, 1.0)
        # Era adjustment so "par" reflects current-era scoring, not the stale venue
        # book — without it a WTB (era −10) team posting a par 150 looked well
        # below the men-biased county venue average and got a badly skewed
        # chase-win probability. Same convention as the pre-match base:
        # par = venue_avg × fmt + era.
        from config import ERA_ADJUSTMENT as _ERA_TBL
        _era = _ERA_TBL.get(match.league, _ERA_TBL.get("UNKNOWN", 0))
        venue_avg = venue_avg_raw * _fmt_mult + _era
        actual = match.current_score
        target = actual + 1
        # Chase win prob: sigmoid centred on format-adjusted venue avg.
        # blend=0.75/shrink=0.12 fitted to 2,134-match dataset — improves both
        # direction accuracy (+0.12pp) and RMSE (-0.90pp) vs old (0.60, 0.20)
        # which undershot by 10-14pp at ratio>1.2 (high targets like 180+).
        ratio = target / venue_avg if venue_avg > 0 else 1.0
        chase_win_p = 1.0 / (1.0 + math.exp(-8.0 * (1.0 - ratio)))
        venue_base = venue.chase_win_pct if venue else 0.50
        chase_win_blended = 0.75 * chase_win_p + 0.25 * venue_base
        batting_team_win = max(0.05, min(0.95, 1.0 - chase_win_blended))

        # Reduced shrinkage (0.12 vs old 0.20): actual score is a stronger
        # signal than a pre-match estimate — less regression toward 50% needed.
        batting_team_win = 0.88 * batting_team_win + 0.12 * 0.50
        batting_team_win = max(0.05, min(0.95, batting_team_win))

        # First-innings wickets modifier: teams that scored cheaply (many wkts)
        # face a tougher defence than the raw score implies; teams with wickets
        # in hand put up a total their tail will never lower. Fitted from data:
        # 2 wkts → +78% bat wins, 7 wkts → 48%, 10 wkts → 17%.
        # Adjust ±3pp per wicket above/below the neutral band (6-7 wkts).
        innings_wkts = match.current_wickets  # wickets fallen in 1st innings
        if innings_wkts <= 3:
            wkt_prob_adj = +0.06  # deep lineup, posted with comfort
        elif innings_wkts <= 5:
            wkt_prob_adj = +0.03  # still 5+ wickets in hand
        elif innings_wkts >= 9:
            wkt_prob_adj = -0.08  # all out cheaply, score flatters
        elif innings_wkts >= 8:
            wkt_prob_adj = -0.05
        elif innings_wkts >= 7:
            wkt_prob_adj = -0.02
        else:
            wkt_prob_adj = 0.0
        batting_team_win = max(0.05, min(0.95, batting_team_win + wkt_prob_adj))

        adj_note = (
            f"1st innings complete: {actual} ({innings_wkts}w). "
            f"Chase of {target} vs venue avg {venue_avg:.0f} → "
            f"chase win {chase_win_blended:.0%} + wkt adj {wkt_prob_adj:+.0%} → "
            f"batting team {batting_team_win:.0%}"
        )
        venue_name = venue.name if venue else match.venue_key
        return ProjectionRange(
            low=actual, high=actual, midpoint=actual,
            confidence=0.99,
            league=match.league,
            venue=venue_name,
            adjustments=[adj_note],
            batting_team_win_prob=batting_team_win,
        )

    # Step 1 — venue base (league-aware: shared grounds resolve to this league's entry)
    venue: Venue | None = get_venue(match.venue_key, match.league)
    if venue is None:
        venue_avg = 175
        adjustments.append(f"Venue '{match.venue_key}' not found — using default 175")
    else:
        venue_avg = venue.effective_avg()
        adjustments.append(f"Venue avg: {venue_avg} ({venue.name})")

    # Step 2 — format multiplier (The Hundred is 100 balls)
    fmt_mult = FORMAT_MULTIPLIER.get(match.league, 1.0)
    if fmt_mult != 1.0:
        adjustments.append(f"Format multiplier {fmt_mult}× (100-ball format)")

    # Step 3 — BSS (manual override)
    bss_adj = BSS_ADJUSTMENT.get(match.batting_team_bss, 0)
    if bss_adj:
        adjustments.append(f"Team BSS ({match.batting_team_bss}): {bss_adj:+d} runs")

    # Step 3a — FIX #2: Recent form adjustment (pre-match only)
    # get_team_xi_form_adj() already called at line 754 for win prob — this is a
    # separate call for runs projection with before_date to avoid look-ahead bias.
    form_runs_adj = 0
    if match.current_over == 0.0 and len(match.batting_xi) >= 4:
        try:
            from data.player_form import get_team_xi_form_adj
            # Extract player names (could be Player objects or strings depending on code path)
            xi_names = [p.name if hasattr(p, 'name') else p for p in match.batting_xi]
            _form_adj, _form_notes = get_team_xi_form_adj(
                xi_players=xi_names,
                batting_team=True,
                league=match.league,
                before_date=str(match.date) if hasattr(match, "date") else None,
            )
            form_runs_adj = round(_form_adj * 50)  # ±0.12 → ±6 runs max; tune after backtesting
            if abs(form_runs_adj) >= 1:
                adjustments.append(f"Form: {form_runs_adj:+d} runs")
        except Exception as e:
            pass  # Form adjustment failed silently, continue with form_runs_adj=0

    # Step 3b — team batting strength vs league average (data-driven)
    team_score_raw, team_score_note = get_team_score_adj(match.batting_team, match.league)
    team_score_adj = int(round(team_score_raw))
    if team_score_note:
        adjustments.append(team_score_note)

    # Step 3c — team recent form / momentum (last 5 completed matches, zero extra API calls)
    # XI confidence scaling (May 2026): when a confirmed XI is provided (≥8 players),
    # individual player quality is already captured in player_adj (Step 4).
    # Form is a TEAM signal; it over-penalizes when we know who's playing — reduce the
    # probability component by 40% when XI is confirmed to avoid double-counting.
    # Score component (runs) keeps full weight: batting conditions may genuinely differ
    # even when quality players are present (e.g. poor form = misjudging lengths).
    _xi_confirmed = len(match.batting_xi) >= 8
    _prob_scale = 0.60 if _xi_confirmed else 1.0  # 40% reduction in form prob adj when XI known

    momentum_score_adj = 0
    momentum_prob_adj = 0.0
    try:
        from data.team_form import get_team_recent_form
        form = get_team_recent_form(match.batting_team, league=match.league)
        if form["matches"] >= 3:
            m_str = f"{form['wins']}/{form['matches']}"
            if form["momentum"] == "hot":
                momentum_score_adj = 6
                momentum_prob_adj = 0.06 * _prob_scale
                adjustments.append(f"Team form ({match.batting_team}): hot — {m_str} recent wins +6 runs")
            elif form["momentum"] == "warm":
                momentum_score_adj = 3
                momentum_prob_adj = 0.04 * _prob_scale
                adjustments.append(f"Team form ({match.batting_team}): good momentum — {m_str} recent wins +3 runs")
            elif form["momentum"] == "cold":
                momentum_score_adj = -6
                momentum_prob_adj = -0.06 * _prob_scale
                adjustments.append(f"Team form ({match.batting_team}): poor form — {m_str} recent wins -6 runs"
                                   + (" [XI confirmed: prob adj scaled 60%]" if _xi_confirmed else ""))
            elif form["momentum"] == "neutral" and form["wins"] <= 1:
                momentum_score_adj = -3
                momentum_prob_adj = -0.03 * _prob_scale
                adjustments.append(f"Team form ({match.batting_team}): struggling — {m_str} recent wins -3 runs")
    except Exception:
        pass

    # Step 3d — bowling team form (cold opponent = slightly easier attack for batting team)
    # Winless bonus (May 2026): a team with 0 wins in last N games is strictly worse
    # than "cold" (1/5 or 1/4). Add an extra +2 runs and +2% prob for 0/N winless.
    try:
        bowl_form = get_team_recent_form(match.bowling_team, league=match.league)
        if bowl_form["matches"] >= 3:
            bm_str = f"{bowl_form['wins']}/{bowl_form['matches']}"
            if bowl_form["momentum"] == "cold":
                _winless_extra_runs = 2 if bowl_form["wins"] == 0 else 0
                _winless_extra_prob = 0.02 * _prob_scale if bowl_form["wins"] == 0 else 0.0
                momentum_score_adj += 4 + _winless_extra_runs
                momentum_prob_adj += (0.04 + _winless_extra_prob) * _prob_scale
                _winless_tag = f" [winless: +{_winless_extra_runs} runs +{_winless_extra_prob:.0%} extra]" if _winless_extra_runs else ""
                adjustments.append(
                    f"Opp form ({match.bowling_team}): cold — {bm_str} wins, demoralised attack +{4 + _winless_extra_runs} runs{_winless_tag}")
            elif bowl_form["momentum"] == "neutral" and bowl_form["wins"] <= 1:
                momentum_score_adj += 2
                momentum_prob_adj += 0.02 * _prob_scale
                adjustments.append(f"Opp form ({match.bowling_team}): struggling — {bm_str} wins +2 runs")
            elif bowl_form["momentum"] == "hot":
                momentum_score_adj -= 3
                momentum_prob_adj -= 0.03 * _prob_scale
                adjustments.append(f"Opp form ({match.bowling_team}): hot — {bm_str} wins, sharp attack -3 runs")
    except Exception:
        pass

    # Step 4 — player flags
    player_adj, player_prob_adj, player_notes = scan_player_flags(match)
    for n in player_notes:
        adjustments.append(n)

    # Step 4b — XI quality differential (pre-match, both XIs confirmed)
    # Batting: role-weighted sum via module-level _weighted_bat_total.
    # Bowling: separate bowling quality differential (batting team as defenders,
    # bowling/chasing team as attackers in 1st innings).
    # Applied pre-match only (current_over == 0) to avoid double-counting live signals.
    xi_bat_prob_adj = 0.0
    xi_bowl_prob_adj = 0.0

    def _xi_quality_adjs(bat_xi: list, bowl_xi: list, coverage: float) -> None:
        """Compute batting + bowling XI quality differentials, scaled by coverage.

        coverage = min(len(bat_xi), len(bowl_xi)) / 11.  At 1.0 (full XI) the
        thresholds and effects are at their calibrated maximums.  At 0.5 (partial)
        both thresholds and effects are halved, ensuring partial info can't
        dominate but still contributes a proportional signal.
        """
        nonlocal xi_bat_prob_adj, xi_bowl_prob_adj

        _bat_total      = _weighted_bat_total(bat_xi, team=match.batting_team)
        _bowl_bat_total = _weighted_bat_total(bowl_xi, team=match.bowling_team)
        _bat_diff = _bat_total - _bowl_bat_total
        _thr_hi, _thr_md, _thr_lo = 14 * coverage, 8 * coverage, 4 * coverage
        if abs(_bat_diff) >= _thr_hi:
            xi_bat_prob_adj = (0.05 * coverage) if _bat_diff > 0 else -(0.05 * coverage)
        elif abs(_bat_diff) >= _thr_md:
            xi_bat_prob_adj = (0.03 * coverage) if _bat_diff > 0 else -(0.03 * coverage)
        elif abs(_bat_diff) >= _thr_lo:
            xi_bat_prob_adj = (0.015 * coverage) if _bat_diff > 0 else -(0.015 * coverage)
        partial_tag = f" partial ({len(bat_xi)}/{len(bowl_xi)})" if coverage < 0.73 else ""
        if abs(xi_bat_prob_adj) >= 0.005:
            adjustments.append(
                f"XI batting quality{partial_tag} ({match.batting_team} {_bat_total:+.0f} vs "
                f"{match.bowling_team} {_bowl_bat_total:+.0f}, diff {_bat_diff:+.0f}): "
                f"{xi_bat_prob_adj:+.1%} for batting team"
            )

        # Bowling quality: negate bowling_adj (negative = good bowler) to get
        # positive quality score.  batting team's bowlers defend in 2nd innings;
        # bowling team's bowlers attack in 1st innings.
        _bat_bowl_qual  = sum(-_p.bowling_adj for _n in bat_xi  if (_p := get_player(_n, team=match.batting_team)))
        _bowl_bowl_qual = sum(-_p.bowling_adj for _n in bowl_xi if (_p := get_player(_n, team=match.bowling_team)))
        _bowl_diff = _bat_bowl_qual - _bowl_bowl_qual
        _bthr_hi, _bthr_md, _bthr_lo = 16 * coverage, 8 * coverage, 4 * coverage
        if abs(_bowl_diff) >= _bthr_hi:
            xi_bowl_prob_adj = (0.04 * coverage) if _bowl_diff > 0 else -(0.04 * coverage)
        elif abs(_bowl_diff) >= _bthr_md:
            xi_bowl_prob_adj = (0.025 * coverage) if _bowl_diff > 0 else -(0.025 * coverage)
        elif abs(_bowl_diff) >= _bthr_lo:
            xi_bowl_prob_adj = (0.012 * coverage) if _bowl_diff > 0 else -(0.012 * coverage)
        if abs(xi_bowl_prob_adj) >= 0.005:
            adjustments.append(
                f"XI bowling quality{partial_tag} ({match.batting_team} {_bat_bowl_qual:+.0f} vs "
                f"{match.bowling_team} {_bowl_bowl_qual:+.0f}, diff {_bowl_diff:+.0f}): "
                f"{xi_bowl_prob_adj:+.1%} for batting team"
            )

    if match.current_over == 0.0:
        n_bat  = len(match.batting_xi)
        n_bowl = len(match.bowling_xi)
        if n_bat >= 8 and n_bowl >= 8:
            # Full XI — coverage = 1.0 gives uncapped thresholds and effects
            _xi_quality_adjs(match.batting_xi, match.bowling_xi, 1.0)
        elif n_bat >= 5 and n_bowl >= 5:
            # Partial XI — scale signal by how complete the smaller side is
            _coverage = min(n_bat, n_bowl) / 11.0
            _xi_quality_adjs(match.batting_xi, match.bowling_xi, _coverage)

    # Step 4c — individual player recent form (last-N match performance)
    # Uses player_match_log.json (populated from cricsheet + Cricbuzz post-match).
    # Applied when at least one XI is known. Cap: ±0.08 per team, ±0.12 combined.
    player_form_prob_adj = 0.0
    if len(match.batting_xi) >= 4 or len(match.bowling_xi) >= 4:
        try:
            from data.player_form import get_team_xi_form_adj
            # Batting team's batters in form → positive adj
            if len(match.batting_xi) >= 4:
                bat_form_adj, bat_form_notes = get_team_xi_form_adj(
                    match.batting_xi, batting_team=True, league=match.league
                )
                if abs(bat_form_adj) >= 0.01:
                    player_form_prob_adj += bat_form_adj
                    for note in bat_form_notes[:2]:  # cap at 2 notable notes
                        adjustments.append(f"[PLAYER FORM] {note}")
            # Bowling team's bowlers in form → negative adj (harder to bat)
            if len(match.bowling_xi) >= 4:
                bowl_form_adj, bowl_form_notes = get_team_xi_form_adj(
                    match.bowling_xi, batting_team=False, league=match.league
                )
                if abs(bowl_form_adj) >= 0.01:
                    player_form_prob_adj += bowl_form_adj
                    for note in bowl_form_notes[:2]:
                        adjustments.append(f"[PLAYER FORM] {note}")
            # Cap combined player form signal (each team already capped at ±0.08)
            player_form_prob_adj = max(-0.12, min(0.12, player_form_prob_adj))

            # ── Venue-signal dampener ──────────────────────────────────────
            # When venue history strongly favours one outcome (e.g. Edgbaston
            # 67% chasers), 3-5 matches of player form should not override it
            # by 20pp. Root cause: Warwickshire vs Somerset (May 2026) — model
            # without XI said 43% correctly, XI form flipped it to 63% because
            # 3 Warwickshire batters showed warm form.
            #
            # Rule (BUG-FIX Jun 2026): dampen form adj ONLY when it OPPOSES the
            # venue's known tendency. A bat-first venue (chase<40%) + positive
            # batting-team form adj are ALIGNED — no dampening needed. Only dampen
            # when form conflicts with the structural venue signal.
            # Previously dampened all form at strong venues regardless of direction,
            # causing Headingley (33% chase) to discount batting-team form boosts
            # that reinforced the bat-first signal.
            try:
                _v_chase = getattr(venue, "chase_win_pct", 0.50)
                _signal_strength = abs(_v_chase - 0.50)  # 0 at neutral, 0.20 at 70%
                if _signal_strength > 0.08:  # start dampening above 58%
                    _venue_favours_chasing = _v_chase > 0.50
                    _adj_favours_batting = player_form_prob_adj > 0
                    # Conflict: form pushes batting higher at chase-friendly venue,
                    # or pushes batting lower at bat-first venue
                    _conflict = (_venue_favours_chasing and not _adj_favours_batting) or \
                                (not _venue_favours_chasing and _adj_favours_batting)
                    if _conflict:
                        # At signal_strength=0.08: scale=1.0; at 0.20: scale=0.40
                        _scale = max(0.40, 1.0 - (_signal_strength - 0.08) / 0.12)
                        _old = player_form_prob_adj
                        player_form_prob_adj = round(player_form_prob_adj * _scale, 4)
                        if abs(_old - player_form_prob_adj) >= 0.01:
                            adjustments.append(
                                f"Venue-signal dampener (chase {_v_chase:.0%}, form opposes venue): "
                                f"form adj {_old:+.1%} -> {player_form_prob_adj:+.1%} "
                                f"(scale {_scale:.0%})"
                            )
                    # else: form aligned with venue tendency — apply in full
            except Exception:
                pass
        except Exception:
            pass

    # Step 4d — XI matchup adjustment (batter vs bowling-type history)
    # Pre-match only: uses player_matchups.json (built offline from Cricsheet).
    # No-op when the file is absent, fewer than 2 bowlers have known styles,
    # or no batter has sufficient typed matchup data — the try/except below
    # guarantees any failure is silent and produces exactly zero adjustment.
    matchup_score_adj = 0
    if match.current_over == 0.0 and len(match.batting_xi) >= 4 and len(match.bowling_xi) >= 4:
        try:
            from models.player_interaction import get_matchup_adjustment
            matchup_score_adj, _m_notes = get_matchup_adjustment(
                match.batting_xi, match.bowling_xi
            )
            for n in _m_notes:
                adjustments.append(n)
        except Exception:
            matchup_score_adj = 0

    # Step 5 — weather (mandatory for England + SA + BBL)
    # Auto-fetch live weather if league is weather-sensitive and no manual value provided
    if match.league in WEATHER_SENSITIVE_LEAGUES and match.weather_cloud_cover == 0.0:
        live_cloud, live_wind = get_weather_for_match(match.venue_key, match.league)
        if live_cloud > 0:
            match.weather_cloud_cover = live_cloud
            adjustments.append(f"[LIVE WEATHER] Cloud cover: {live_cloud:.0%} | Wind: {live_wind:.0f} km/h")
        if live_wind > 0:
            match.weather_wind_kmh = live_wind
    weather_adj, weather_note = get_weather_adjustment(match)
    if weather_note:
        adjustments.append(weather_note)

    # Step 6 — venue chase win % + dew factor (night games)
    # Use venue's historical chase_win_pct as the base win probability signal.
    # Dew factor adjusts on top for night games.
    #
    # TEAM-QUALITY GATE (May 2026): venue chase % is a structural tendency, not a
    # guarantee. It only materialises when the chasing team is capable of chasing.
    # A winless/cold team at a chase-friendly venue is still a bad chasing team.
    # Scale down the venue chase adj based on the chasing team's recent form:
    #   cold (≤30% wins) → reduce venue_chase_adj by 35%
    #   winless (0/N)    → reduce venue_chase_adj by 55%
    #   hot (≥70% wins)  → keep full weight (or mild 5% boost)
    # Same logic applies to dew factor — dew helps good chasers, not bad ones.
    # Pattern identified across 3 consecutive wrong calls (GT Q1, SRH Q2, Leics T20B):
    # all three backed the chasing team on venue/dew signal; all three were in poor form.
    dew_adj = 0
    dew_prob_adj = 0.0
    venue_chase_adj = 0.0
    _venue_chase_quality_scale = 1.0  # default: full venue signal
    _chase_quality_note = ""
    if venue:
        # Assess chasing team quality to gate the venue signal
        try:
            from data.team_form import get_team_recent_form as _gtrf
            # league passed so a T20_BLAST gate on "Somerset" can't blend in
            # WTB (women's) results stored under the same county name
            _chase_form = _gtrf(match.bowling_team, league=match.league)
            if _chase_form["matches"] >= 3:
                if _chase_form["wins"] == 0:
                    _venue_chase_quality_scale = 0.45  # winless — venue stat barely applies
                    _chase_quality_note = f"winless {_chase_form['wins']}/{_chase_form['matches']}: venue chase adj scaled 45%"
                elif _chase_form["momentum"] == "cold":
                    _venue_chase_quality_scale = 0.65  # cold — partial dampening
                    _chase_quality_note = f"cold form {_chase_form['wins']}/{_chase_form['matches']}: venue chase adj scaled 65%"
                elif _chase_form["momentum"] == "hot":
                    _venue_chase_quality_scale = 1.00  # hot chaser — full weight
        except Exception:
            pass

        # Shift from neutral 50% based on actual historical chase record at this venue.
        # Hard-capped at ±0.03 (May 2026 recalibration):
        # A venue's historical chase % is an aggregate over many different lineups —
        # it doesn't tell you anything about today's players. Good batters chase on
        # any ground. Player form and consistency are the primary signal; venue chase
        # rate is a weak secondary tilt, capped at 3% so it can't override player data.
        _raw_chase_adj = venue.chase_win_pct - 0.50
        _abs_signal = abs(_raw_chase_adj)
        _damping = min(1.00, 0.80 + _abs_signal)  # kept for logging continuity
        _uncapped = _raw_chase_adj * _damping * _venue_chase_quality_scale
        venue_chase_adj = max(-0.03, min(0.03, _uncapped))
        if venue_chase_adj != 0:
            _quality_tag = f" [{_chase_quality_note}]" if _chase_quality_note else ""
            adjustments.append(
                f"Venue chase record ({venue.name}): chaser wins {venue.chase_win_pct:.0%} historically → {-venue_chase_adj:+.0%} adj{_quality_tag}"
            )
        if match.is_night_game:
            # Dew helps good chasers — scale same as venue_chase_adj for consistency.
            # Uses venue.effective_dew_score() (0.0–1.0) × BASE_DEW_BOOST for continuous
            # sensitivity instead of the legacy categorical HIGH/MEDIUM/LOW/NONE lookup.
            _dew_score = venue.effective_dew_score()
            _raw_dew = _dew_score * BASE_DEW_BOOST
            dew_prob_adj = _raw_dew * _venue_chase_quality_scale
            if dew_prob_adj >= 0.005:  # skip <0.5% — would display as "+0%" noise
                _dew_label = (
                    venue.dew_factor if venue.dew_score < 0.0
                    else f"{_dew_score:.2f}"
                )
                adjustments.append(f"Night dew ({_dew_label}, score {_dew_score:.2f}): +{dew_prob_adj:.0%} chasing team"
                                   + (f" [scaled {_venue_chase_quality_scale:.0%} for chaser form]"
                                      if _venue_chase_quality_scale < 1.0 and _raw_dew > 0 else ""))

    # Step 7 — pitch wear
    wear_adj, wear_note = get_pitch_wear_adjustment(match)
    if wear_note:
        adjustments.append(wear_note)

    # Step 3e — bowling team quality (opposition attack strength)
    # Weak bowling attack → batting team scores more; strong attack → scores less.
    # Uses the bowling team's historical avg conceded (proxy for attack quality).
    bowl_quality_adj = 0
    bowl_quality_prob = 0.0
    try:
        from data.team_stats import get_team_score_adj as _get_bowl_adj
        bowl_raw, _ = _get_bowl_adj(match.bowling_team, match.league)
        # bowl_raw > 0 means bowling team is a strong batting side — likely also strong fielding unit
        # Stronger batting team ≈ stronger franchise overall → better bowling attack → suppress scoring
        # Cap influence at ±8 runs (bowling quality is noisier signal than batting quality)
        bowl_quality_adj = int(round(max(-8, min(8, -bowl_raw * 0.5))))
        bowl_quality_prob = round(max(-0.04, min(0.04, bowl_raw * 0.002)), 4)
        if abs(bowl_quality_adj) >= 3:
            direction = "strong attack" if bowl_quality_adj < 0 else "weak attack"
            adjustments.append(
                f"Bowling team ({match.bowling_team}): {direction} {bowl_quality_adj:+d} runs"
            )
    except Exception:
        pass

    # Step 3f — squad bowling strength (pre-match only, when XI is unknown)
    # When bowling_xi is empty (conviction / pre-toss), player-level bowling_adj gives zero.
    # Use a squad-level lookup so elite attacks (Rashid + Rabada, Bumrah, Shaheen) are
    # never invisible. Skipped once an actual XI is provided (live path handles it).
    #
    # CONFIRM_BEFORE_MATCH guard: if the team's primary bowler (bowling_adj ≤ -10) carries
    # this flag it means they are an injury-risk / unconfirmed overseas player (e.g. Archer).
    # In that case halve the squad adjustment — we can't assume they play.
    squad_bowl_score_adj = 0
    squad_bowl_prob_adj = 0.0
    if not match.bowling_xi:
        from config import TEAM_BOWLING_STRENGTH, TEAM_BOWLING_WIN_ADJ
        from data.players import PLAYER_DATABASE
        from config import team_matches as _tm
        bowl_key = (match.bowling_team or "").lower()
        for team_kw, runs_adj in TEAM_BOWLING_STRENGTH.items():
            if _tm(team_kw, bowl_key):
                squad_bowl_score_adj = runs_adj
                squad_bowl_prob_adj = TEAM_BOWLING_WIN_ADJ.get(team_kw, 0.0)

                # Check for unconfirmed elite bowler — halve adj if found
                _unconfirmed = any(
                    "CONFIRM_BEFORE_MATCH" in p.flags
                    and p.bowling_adj <= -10
                    and any(team_kw in t.lower() for t in p.teams)
                    for p in PLAYER_DATABASE.values()
                )
                if _unconfirmed:
                    squad_bowl_score_adj = int(squad_bowl_score_adj * 0.5)
                    squad_bowl_prob_adj = round(squad_bowl_prob_adj * 0.5, 4)
                    adjustments.append(
                        f"Squad bowling ({match.bowling_team}): {squad_bowl_score_adj:+d} runs, "
                        f"{squad_bowl_prob_adj:+.0%} prob [halved — elite bowler unconfirmed]"
                    )
                elif runs_adj != 0:
                    adjustments.append(
                        f"Squad bowling ({match.bowling_team}): {runs_adj:+d} runs, "
                        f"{squad_bowl_prob_adj:+.0%} prob [pre-match estimate]"
                    )
                break

    # Step 7b — pitch condition (from live match info or pre-populated)
    pitch_score_adj = 0
    pitch_prob_adj = 0.0
    cond = match.pitch_condition
    # pitch_condition can be set on MatchData directly; no live API fetch
    if cond == "batting_friendly":
        pitch_score_adj = 8
        pitch_prob_adj = -0.03  # batting-friendly → chaser also benefits → bat-first slightly lower win
        adjustments.append("Pitch report: batting-friendly surface +8 runs")
    elif cond == "bowling_friendly":
        pitch_score_adj = -8
        pitch_prob_adj = 0.03  # bowling-friendly → bat-first win% slightly higher (lower target)
        adjustments.append("Pitch report: bowling-friendly surface -8 runs")

    # Step 7c — static pitch character (venue pitch_type: Spin/Bounce/Variable/Flat)
    # Distinct from the live pitch_condition above: this captures the known surface
    # tendency at each ground, e.g. Eden Gardens is always Spin, Wankhede is Flat.
    pitch_type_prob_adj = 0.0
    _pitch_type_is_variable = False
    if venue and venue.pitch_type:
        try:
            from data.team_stats import get_pitch_type_adj
            pitch_type_prob_adj, _pt_note = get_pitch_type_adj(
                match.batting_team, match.bowling_team, venue.pitch_type
            )
            if _pt_note == "variable":
                _pitch_type_is_variable = True
            elif _pt_note:
                adjustments.append(f"Venue pitch ({venue.pitch_type}): {_pt_note}")
        except Exception:
            pass

    # Step 8 — motivation
    motiv_prob, motiv_note = get_motivation_adjustment(match)
    if motiv_note:
        adjustments.append(motiv_note)

    # Step 9 — live adjustment
    live = calculate_live_projection(match)
    for n in live.notes:
        adjustments.append(n)

    # Step 10 — compute final range
    from config import ERA_ADJUSTMENT
    era_adj = ERA_ADJUSTMENT.get(match.league, ERA_ADJUSTMENT.get("UNKNOWN", 0))
    base = (
                       venue_avg + bss_adj + form_runs_adj + team_score_adj + bowl_quality_adj + squad_bowl_score_adj + player_adj + weather_adj + wear_adj + momentum_score_adj + pitch_score_adj + matchup_score_adj) * fmt_mult + era_adj
    adjustments.append(f"Era adjustment ({match.league}): {era_adj:+d} runs")

    # Venue normal-range check: flag when the projected base sits outside the
    # venue's documented typical scoring range (avg_low–avg_high). This doesn't
    # change the projection math — it's a diagnostic signal for the user.
    if match.current_over == 0.0 and venue and venue.avg_high > venue.avg_low:
        if base > venue.avg_high:
            adjustments.append(
                f"Above venue normal range [{venue.avg_low}–{venue.avg_high}]: "
                f"projected base {base:.0f} — outlier factors driving high score"
            )
        elif base < venue.avg_low:
            adjustments.append(
                f"Below venue normal range [{venue.avg_low}–{venue.avg_high}]: "
                f"projected base {base:.0f} — outlier factors driving low score"
            )

    half_w = PROJ_HALF_WIDTH.get(match.league, 25)
    # Widen further for known high-variance teams (erratic batting sides)
    from config import team_matches as _tm
    bat_lower = (match.batting_team or "").lower()
    for team_kw, bonus in HIGH_VAR_TEAMS.items():
        if _tm(team_kw, bat_lower):
            half_w += bonus
            break
    # Live data narrows the range: at 0 overs full width, at 20 overs width = 6
    if match.current_over > 0:
        live_narrow = 1.0 - min(0.7, live.certainty * 0.75)
        half_w = max(6, int(half_w * live_narrow))

    # Batting depth ceiling expansion (pre-match only, Step 10a)
    # When a confirmed XI has 3+ genuine batters (batting_adj ≥ 8, tier T1/T2) the
    # "everyone fires" tail is underweighted by a symmetric half-width band.
    # Expand the HIGH end only by +6 runs — midpoint/floor unchanged, so no double-count
    # with team_score_adj. Capped at pre-match only (current_over == 0).
    # Derived from May 25 Lancashire miss: three batters (Jennings 51, Hurst 57,
    # McDermott 63*) all fired; ceiling of 192 was 16 runs below actual 208.
    depth_ceiling_bonus = 0
    if match.current_over == 0.0 and len(match.batting_xi) >= 5:
        _depth_count = sum(
            1 for n in match.batting_xi
            if (p := get_player(n, team=match.batting_team))
            and p.batting_adj >= 7  # ≥7 catches solid T2 anchor batters (e.g. Jennings 7)
            and p.tier in ("T1_EXPLOSIVE", "T1_POWER", "T2")
        )
        if _depth_count >= 4:
            depth_ceiling_bonus = 10
            adjustments.append(
                f"Batting depth ({_depth_count} capable batters in XI): ceiling +10 runs"
            )
        elif _depth_count >= 3:
            depth_ceiling_bonus = 6
            adjustments.append(
                f"Batting depth ({_depth_count} capable batters in XI): ceiling +6 runs"
            )

    # BUG D-1: clamp to physically possible T20 range — stacked negative adjustments
    # can drive projection_low negative; stacked positive ones can exceed any real score.
    projection_low = max(30, int(base - half_w + live.low_adj))
    projection_high = min(350, int(base + half_w + live.high_adj + depth_ceiling_bonus))
    # Ensure low <= high after clamping
    if projection_low > projection_high:
        projection_low, projection_high = projection_high, projection_low
    projection_mid = int((projection_low + projection_high) / 2)

    confidence = _calculate_confidence(match, live)

    # Win probability — start from venue's actual chase record, not neutral 50%
    batting_win_prob = 0.50
    batting_win_prob += player_prob_adj + motiv_prob
    # Venue chase history: reduces batting-first team's win prob if chasing team historically wins more
    batting_win_prob -= venue_chase_adj
    # Dew on top of venue base
    batting_win_prob -= dew_prob_adj
    # Team momentum: bat-first team in form → higher win prob
    batting_win_prob += momentum_prob_adj
    # Pitch condition: batting-friendly → chaser also benefits, so net effect is small
    batting_win_prob += pitch_prob_adj
    # Static venue pitch character (Spin/Bounce/Variable)
    batting_win_prob += pitch_type_prob_adj
    # Bowling quality: strong bowling attack → lower target → bat-first team more likely to win
    batting_win_prob -= bowl_quality_prob
    # Squad bowling strength (pre-match only): elite attacks suppress batting team win prob
    batting_win_prob += squad_bowl_prob_adj

    # ── XI quality differential (batting + bowling) ───────────────────────────
    batting_win_prob += xi_bat_prob_adj
    batting_win_prob += xi_bowl_prob_adj

    # ── Individual player recent form (last-N match performance) ───────────────
    batting_win_prob += player_form_prob_adj

    # ── Team-specific chase batting quality ────────────────────────────────────
    # Strong chasers (e.g. Somerset 74%) are underweighted when they're bowling;
    # poor chasers (e.g. Middlesex 27%) give bat-first teams a structural edge.
    # Applied on the BOWLING/CHASING side so it interacts correctly with home advantage.
    # xi_weight = 0.60 when XI is known (pitch conditions may partly override form);
    # 1.0 when XI is unknown (pre-match conviction, structural signal only).
    # Form quality scale also applied: a cold/winless chaser isn't an "elite chaser"
    # regardless of their historical label.
    try:
        from config import TEAM_CHASE_WIN_ADJ, team_matches as _tm
        bowl_key_lower = (match.bowling_team or "").lower()
        for team_kw, adj in TEAM_CHASE_WIN_ADJ.items():
            if _tm(team_kw, bowl_key_lower):
                xi_weight = 0.60 if match.bowling_xi else 1.0
                # Dampen the chase quality signal when the chasing team is in poor form
                chase_batting_adj = adj * xi_weight * _venue_chase_quality_scale
                if abs(chase_batting_adj) >= 0.015:
                    lbl = "elite chasers" if adj < 0 else "poor chasers"
                    adjustments.append(
                        f"Chase quality ({match.bowling_team}): {lbl} {chase_batting_adj:+.0%} for bat-first team"
                    )
                batting_win_prob += chase_batting_adj
                break
    except Exception:
        pass

    # Home advantage — team-specific where data available, league fallback otherwise
    # H2H dominance dampening: when the batting team wins 70%+ of H2H matchups,
    # those wins already include many home games for the bowling team — so the
    # home advantage is largely captured in H2H and should not be double-applied.
    # Compute H2H dominance for dampening before the home advantage block.
    _h2h_dominance = 0.0  # batting team's H2H win rate (0 = unknown/insufficient)
    try:
        from models.h2h import get_h2h_adj as _h2h_fn, _H2H as _h2h_store, normalize_league as _h2h_norm
        _bat_lo = (match.batting_team or "").lower()
        _bowl_lo = (match.bowling_team or "").lower()
        # Shared with h2h._load()/get_h2h_adj() so the key always matches —
        # was a separately re-implemented copy of the same expression before.
        _h2h_lg  = _h2h_norm(match.league)
        _h2h_key = (_bat_lo, _bowl_lo, _h2h_lg) if _bat_lo <= _bowl_lo else (_bowl_lo, _bat_lo, _h2h_lg)
        _bat_is_a = _bat_lo <= _bowl_lo
        _h2h_rec = _h2h_store.get(_h2h_key)
        if _h2h_rec and _h2h_rec["n_games"] >= 5:
            _ta_rate = (_h2h_rec["team_a_wins_w"] / _h2h_rec["total_w"]
                        if _h2h_rec["total_w"] > 0 else 0.5)
            _h2h_dominance = _ta_rate if _bat_is_a else (1.0 - _ta_rate)
    except Exception:
        pass

    from config import HOME_ADVANTAGE, VENUE_HOME_TEAM, TEAM_HOME_EDGE, team_matches as _tm
    home_team_kw = VENUE_HOME_TEAM.get(match.venue_key, "")
    bowl_lower = (match.bowling_team or "").lower()
    # Use team_matches() so canonical keys and all aliases resolve correctly
    batting_is_home = bool(home_team_kw and _tm(home_team_kw, bat_lower))
    bowling_is_home = bool(home_team_kw and _tm(home_team_kw, bowl_lower))

    # Find team edge entry — use team_matches() so franchise aliases hit correctly
    def _team_edge(kw):
        if not kw: return None
        for team_key, edge in TEAM_HOME_EDGE.items():
            if _tm(team_key, kw):
                return edge
        return None

    if batting_is_home:
        edge = _team_edge(home_team_kw)
        adj = edge["bat"] if edge else HOME_ADVANTAGE.get(match.league, 0.0)
        # H2H dominance: if batting team dominates H2H even as a visitor, home adv is already captured
        if _h2h_dominance >= 0.70:
            adj *= 0.50
        batting_win_prob += adj
        label = match.batting_team or home_team_kw.title()
        if adj > 0:
            adjustments.append(f"Home team batting first ({label}): +{adj:.0%} (backtest data)")
        elif adj < 0:
            adjustments.append(f"Home team batting first ({label}): {adj:.0%} (historically poor bat-first at home)")
    elif bowling_is_home:
        edge = _team_edge(home_team_kw)
        adj = edge["chase"] if edge else HOME_ADVANTAGE.get(match.league, 0.0)
        # At strongly bat-first venues the home team chasing wins far less than
        # the league average suggests — halve the home-chase boost so the venue
        # signal isn't swamped by crowd / familiarity effects.
        _chase_pct = venue.chase_win_pct if venue else 0.50
        if _chase_pct <= 0.38:
            adj *= 0.40  # e.g. Headingley (33%): 0.04 → 0.016
        elif _chase_pct <= 0.44:
            adj *= 0.65  # e.g. Sophia Gardens (42%): 0.04 → 0.026
        # H2H dominance: batting team dominates H2H despite chasing team being at home
        # → home advantage is already reflected in H2H record, halve the double-counting
        if _h2h_dominance >= 0.70:
            adj *= 0.50
            if adj > 0.005:
                adjustments.append(
                    f"Home advantage halved: batting team wins {_h2h_dominance:.0%} H2H (home adv captured in H2H)")
        batting_win_prob -= adj  # positive adj = good home chaser → reduces batting-first team's prob
        label = match.bowling_team or home_team_kw.title()
        if adj > 0 and not (_h2h_dominance >= 0.70):  # suppress note when halved (separate note above)
            adjustments.append(f"Home team chasing ({label}): -{adj:.0%} for bat-first (strong home chasers)")
        elif adj < 0:
            adjustments.append(f"Home team chasing ({label}): +{-adj:.0%} for bat-first ({label} chase poorly at home)")
    else:
        home_adv = HOME_ADVANTAGE.get(match.league, 0.0)
        if home_adv:
            batting_win_prob += home_adv
            adjustments.append(f"League home advantage ({match.league}): +{home_adv:.0%}")

    # ── Team-venue interaction: team-specific win rate at this exact venue ───
    # Applied BEFORE the league-wide team strength signal, with Bayesian shrinkage
    # toward the venue base rate (prevents small-sample over-fitting).
    from config import TEAM_VENUE_WIN_RATE
    tv_entry = TEAM_VENUE_WIN_RATE.get(match.venue_key, {})
    if tv_entry:
        from config import team_matches as _tm
        bat_lower_tv = (match.batting_team or "").lower()
        bowl_lower_tv = (match.bowling_team or "").lower()
        for team_kw, rates in tv_entry.items():
            # Check if batting team matches
            if _tm(team_kw, bat_lower_tv):
                raw_bat = rates.get("bat")
                if raw_bat is not None:
                    # Venue base rate (batting first)
                    venue_bat_base = 1.0 - (venue.chase_win_pct if venue else 0.50)
                    # Bayesian shrink toward venue base (prior weight ~15 games)
                    n_prior = 15
                    # raw_bat is based on ~10-14 games; use a simple blended estimate
                    tv_adj = (raw_bat - venue_bat_base) * 0.50  # 50% weight on specific data
                    tv_adj = max(-0.12, min(0.12, tv_adj))  # hard cap ±12%
                    if abs(tv_adj) >= 0.02:
                        batting_win_prob += tv_adj
                        direction = "above" if tv_adj > 0 else "below"
                        adjustments.append(
                            f"Team-venue ({match.batting_team} bat @ {match.venue_key}): "
                            f"{raw_bat:.0%} win rate, {tv_adj:+.0%} vs venue base"
                        )
            # Check if bowling (chasing) team matches
            if _tm(team_kw, bowl_lower_tv):
                raw_chs = rates.get("chs")
                if raw_chs is not None:
                    venue_chs_base = venue.chase_win_pct if venue else 0.50
                    tv_chs_adj = (raw_chs - venue_chs_base) * 0.50
                    tv_chs_adj = max(-0.12, min(0.12, tv_chs_adj))
                    if abs(tv_chs_adj) >= 0.02:
                        batting_win_prob -= tv_chs_adj  # good chaser → batting team worse off
                        direction = "above" if tv_chs_adj > 0 else "below"
                        adjustments.append(
                            f"Team-venue ({match.bowling_team} chase @ {match.venue_key}): "
                            f"{raw_chs:.0%} chase rate, {-tv_chs_adj:+.0%} for bat-first team"
                        )

    # Team strength — bat-first and chase win rates, weighted by venue tendency
    _venue_chs_pct = venue.chase_win_pct if venue else 0.50
    team_win_raw, team_win_note = get_team_win_adj(
        match.batting_team, match.bowling_team, match.league, _venue_chs_pct
    )
    batting_win_prob += team_win_raw
    if team_win_note:
        adjustments.append(team_win_note)

    # ── H2H historical win rate ────────────────────────────────────────────
    # Blended at 20% weight, capped at ±8% so H2H never dominates over
    # venue/form signals. Requires ≥3 historical matchups to activate.
    try:
        from models.h2h import get_h2h_adj
        h2h_adj, h2h_note = get_h2h_adj(
            match.batting_team, match.bowling_team, match.league,
            batting_new_signings=match.batting_new_signings,
            bowling_new_signings=match.bowling_new_signings,
        )
        batting_win_prob = max(0.05, min(0.95, batting_win_prob + h2h_adj))
        if h2h_note:
            adjustments.append(h2h_note)
    except Exception:
        pass

    # ── Historical form (exponential decay, last 7 games) ─────────────────
    # Supplements the momentum signal from team_form.py. Both use historical_matches.json
    # so they're correlated — weight halved to 0.06 (was 0.12) to reduce double-count.
    # ML model (40% weight) now carries more of the form signal.
    try:
        from models.recent_form import get_form_adj
        form_adj, form_note = get_form_adj(
            match.batting_team, match.bowling_team, match.league,
            weight=0.06, max_adj=0.04,
        )
        batting_win_prob = max(0.05, min(0.95, batting_win_prob + form_adj))
        if form_note and abs(form_adj) >= 0.01:
            adjustments.append(form_note)
    except Exception:
        pass

    # ── Toss advantage at venue ────────────────────────────────────────────
    # At venues where the toss winner wins materially more often (>50%), apply
    # a small boost (capped at +4%) to whichever team won the toss.
    # Only fires when toss_winner is known and the venue has ≥5 historical matches.
    _toss_corr: dict = {}
    try:
        from data.match_context import get_toss_correlation
        _toss_corr = get_toss_correlation(match.venue_key)
        _toss_boost = _toss_corr.get("toss_boost", 0.0)
        if _toss_boost > 0 and match.toss_winner:
            _bat_lo = match.batting_team.lower()
            _bowl_lo_t = (match.bowling_team or "").lower()
            _toss_lo = match.toss_winner.lower()
            # Alias-aware match first (word-overlap alone breaks same-city
            # derbies: every T20_MUMBAI team contains "mumbai"). Only fall back
            # to word overlap when neither side resolves canonically, and then
            # require the overlap to be UNIQUE to the batting side.
            from config import team_matches as _toss_tm
            _tm_bat  = _toss_tm(_toss_lo, _bat_lo)
            _tm_bowl = _toss_tm(_toss_lo, _bowl_lo_t)
            if _tm_bat and not _tm_bowl:
                _batting_won_toss = True
            elif _tm_bowl and not _tm_bat:
                _batting_won_toss = False
            else:
                _bat_overlap = (any(w in _bat_lo for w in _toss_lo.split()) or
                                any(w in _toss_lo for w in _bat_lo.split()))
                _bowl_overlap = (any(w in _bowl_lo_t for w in _toss_lo.split()) or
                                 any(w in _toss_lo for w in _bowl_lo_t.split()))
                # None = ambiguous (both/neither overlap) — apply nothing
                _batting_won_toss = (True if _bat_overlap and not _bowl_overlap
                                     else False if _bowl_overlap and not _bat_overlap
                                     else None)
            _twp_pct = round(_toss_corr["toss_win_pct"] * 100)
            _samp = _toss_corr["sample"]
            _boost_pct = round(_toss_boost * 100)
            if _batting_won_toss is True:
                batting_win_prob = max(0.05, min(0.95, batting_win_prob + _toss_boost))
                if _boost_pct >= 1:  # only note meaningful boosts
                    adjustments.append(
                        f"Toss advantage ({match.toss_winner} won toss): "
                        f"toss-winner wins {_twp_pct}% at this venue "
                        f"({_samp} matches): +{_boost_pct}%"
                    )
            elif _batting_won_toss is False:
                batting_win_prob = max(0.05, min(0.95, batting_win_prob - _toss_boost))
                if _boost_pct >= 1:
                    adjustments.append(
                        f"Toss disadvantage ({match.toss_winner} won toss, not batting team): "
                        f"toss-winner wins {_twp_pct}% here ({_samp} matches): -{_boost_pct}%"
                    )
            # None → toss winner couldn't be matched to either side: no adjustment
    except Exception:
        pass

    # ── Post-powerplay live win probability signal ─────────────────────────
    # After 6 overs are complete we have the strongest single predictor of
    # final score: PP pace vs venue-expected PP runs.
    # Sigmoid centred at 1.0 (pace = exactly expected) maps to win probability.
    # Blended with the static prior using a weight that grows with overs bowled.
    if match.powerplay_runs > 0 and venue:
        # PP share from the league's actual phase distribution (was hardcoded
        # 29.5%) on an era-adjusted venue par — consistent with the base calc.
        # MID-PP FIX (Jul 2026): pp_runs is PARTIAL until over 6 — compare it
        # against the expectation for the overs actually bowled, not the full
        # six. The old formula scored 24/1 after 3.4 overs as pace 0.44 of a
        # full powerplay, wrongly hammering every batting side mid-PP.
        _pp_ov = min(match.current_over, 6.0) if match.current_over > 0 else 6.0
        pp_expected = (venue_avg * fmt_mult + era_adj) * _expected_score_fraction(_pp_ov, match.league)
        if pp_expected > 0:
            pp_pace = match.powerplay_runs / pp_expected
            # Sigmoid: k=3 gives a steep-ish but not cliff-like curve
            pp_win_signal = 1.0 / (1.0 + math.exp(-3.0 * (pp_pace - 1.0)))
            # Wickets correction centred at 2 wkts (neutral).
            # Data (2,134 matches): PP 0w→67%, 1w→56%, 2w→43%, 3w→36%, 4w→22%.
            # +7pp per wicket below 2 (openers still set); -7pp per above 2.
            # Old formula only penalised >2 wkts at 4% — far too conservative.
            pp_wkt_adj = (2 - match.powerplay_wickets) * 0.07
            pp_wkt_adj = max(-0.25, min(0.15, pp_wkt_adj))
            pp_win_signal = max(0.05, min(0.95, pp_win_signal + pp_wkt_adj))
            # Weight grows from 0 at over 0 → 0.55 at over 6, stays at 0.55 through mid-overs
            pp_weight = min(0.55, (min(match.current_over, 6.0) / 6.0) * 0.55)
            if match.current_over > 6.0:
                # Past PP: keep a sustained 50% weight — PP pace is still predictive
                pp_weight = 0.50
            batting_win_prob = pp_weight * pp_win_signal + (1.0 - pp_weight) * batting_win_prob
            adjustments.append(
                f"PP pace {pp_pace:.2f}× expected ({match.powerplay_runs}/{match.powerplay_wickets}w): "
                f"win signal {pp_win_signal:.0%} (blended {pp_weight:.0%})"
            )

    # ── Mid-innings live score signal (overs 6–20, 1st innings) ──────────
    # Compare actual score vs expected score at this point of the innings.
    # A team scoring below par gets a lower signal; above par gets higher.
    # Using current vs expected (not forward projection) gives a more
    # responsive and accurate mid-innings read.
    if match.current_over > 6.0 and match.current_score > 0 and venue:
        # Era-adjusted, format-adjusted venue par so THE_HUNDRED (100-ball)
        # scores compare correctly and par reflects current-era scoring
        venue_avg_fmt = venue_avg * fmt_mult + era_adj
        # Expected score at this over from the league's phase-average pacing
        # curve (pp/middle/death) — replaces the linear over/20 assumption
        expected_now = venue_avg_fmt * _expected_score_fraction(match.current_over, match.league)
        score_ratio = match.current_score / expected_now if expected_now > 0 else 1.0
        # Wicket penalty: each wicket above 2 at this stage reduces batting signal
        wkt_adj = max(0, match.current_wickets - 2) * 0.035
        # Sigmoid centred at 1.0 — k=5 gives meaningful swing without cliff
        live_signal = max(0.05, min(0.95,
                                    1.0 / (1.0 + math.exp(-5.0 * (score_ratio - 1.0))) - wkt_adj
                                    ))
        # Weight grows from 0 at over 6 → 0.75 at over 16, capped at 0.75
        live_weight = min(0.75, ((match.current_over - 6.0) / 10.0) * 0.75)
        batting_win_prob = live_weight * live_signal + (1.0 - live_weight) * batting_win_prob
        adjustments.append(
            f"Live pace (ov {match.current_over:.1f}, {match.current_score}/{match.current_wickets}w): "
            f"actual {match.current_score} vs expected {expected_now:.0f} → "
            f"signal {live_signal:.0%} (wt {live_weight:.0%})"
        )

    batting_win_prob = max(0.05, min(0.95, batting_win_prob))

    # ── IPL team-level calibration correction (backtest-derived) ─────────────
    try:
        from data.team_stats import get_ipl_team_bias
        _bias, _bias_note = get_ipl_team_bias(
            match.batting_team, match.bowling_team, match.league
        )
        if _bias:
            batting_win_prob = max(0.05, min(0.95, batting_win_prob + _bias))
            if _bias_note:
                adjustments.append(_bias_note)
    except Exception:
        pass

    # ── Calibration shrinkage — correct overconfidence at extremes ───────────
    # Calibration: blend raw probability toward 50% baseline.
    # Pre-match: reduced from 0.20 to 0.12 (May 2026 audit of 1,314 outcomes).
    #   Actual accuracy exceeds stated confidence at every bucket (model is
    #   systematically underconfident). Calibration factor capped at 1.20
    #   was insufficient to compensate for 20% shrinkage. Reduced to 0.12 so
    #   the self-learning calibrator can do its job without fighting the shrinkage.
    #   Effect: raw 0.72 → was 0.676 (shrink 20%), now 0.694 (shrink 12%).
    # Live match (past PP): 0.08 (was 0.10) — less regression so live signal lands.
    # Variable pitches add extra uncertainty — shrink further toward 50%.
    is_live = match.current_over > 6.0 and match.current_score > 0
    # Stricter "genuinely live" check for safety caps specifically (prematch cap,
    # no-XI cap, sparse-data cap) — is_live alone (over > 6) isn't proof the number
    # is actually live-driven; little has usually happened by over 6-7, so a stale
    # pre-match-quality prior can ride a cap meant only for ball-by-ball signal.
    # Defined here (not inside a try block below) so it's always available to
    # every consumer regardless of what else in this function raises.
    _live_for_cap = is_live and match.current_over >= 10.0
    shrink = 0.08 if is_live else 0.12  # reduced from 0.10/0.20 — model is underconfident
    if _pitch_type_is_variable and not is_live:
        shrink += 0.05  # Variable surface: harder to call pre-match
        adjustments.append("Venue pitch (Variable): +5% shrinkage toward 50% (unpredictable surface)")
    batting_win_prob = (1 - shrink) * batting_win_prob + shrink * 0.50
    batting_win_prob = max(0.05, min(0.95, batting_win_prob))

    # ── ML match winner blend ─────────────────────────────────────────────
    # Blend the rule-based probability with the trained GradientBoosting
    # classifier (2139 historical matches, AUC 0.74).
    # Pre-match: 40% ML / 60% rules.  Live (post-PP): 60% ML / 40% rules.
    try:
        from learning.ml_winner import ml_winner_predict, blend_with_rules
        is_live_pp = match.current_over >= 6.0 and match.current_score > 0
        # Live: pass PP data; also pass first_innings_wickets + death_rr when available
        _live_fi_wkts = match.current_wickets if is_live_pp else 0
        _live_death_rr = 0.0
        if is_live_pp and match.current_over > 15.0:
            _overs_into_death = match.current_over - 15.0
            # Death runs = total score minus PP and middle overs runs.
            # Previously only subtracted PP runs, making death_rr wildly inflated
            # (e.g. score=180, pp_runs=50, middle_runs=80 → should be 50, was 130).
            _pp   = match.powerplay_runs or 0
            _mid  = match.middle_runs or 0
            _runs_in_death = max(0, match.current_score - _pp - _mid)
            _live_death_rr = _runs_in_death / _overs_into_death if _overs_into_death > 0 else 0.0
        ml_prob = ml_winner_predict(
            league=match.league,
            venue_key=match.venue_key,
            projected_score=projection_mid,
            pp_runs=match.powerplay_runs if is_live_pp else 0,
            pp_wickets=match.powerplay_wickets if is_live_pp else 0,
            is_night_game=match.is_night_game,
            first_innings_wickets=_live_fi_wkts,
            death_run_rate=_live_death_rr,
            batting_team=match.batting_team,
            bowling_team=match.bowling_team,
        )
        if ml_prob is not None:
            _rules_prob_before = batting_win_prob
            batting_win_prob = blend_with_rules(batting_win_prob, ml_prob, is_live=is_live_pp)
            adjustments.append(
                f"ML winner blend ({'live 60/40 ML/rules' if is_live_pp else 'pre-match 40/60 ML/rules'}): "
                f"rules {_rules_prob_before:.0%} → ML {ml_prob:.0%} → blended {batting_win_prob:.0%}"
            )
    except Exception:
        pass  # ML blend is additive — never block the core projection

    # ── Self-learning calibration correction ─────────────────────────────
    # Applies the historically-learned calibration factor from confidence_calibrator.
    # Factor > 1.0 means we've been underconfident (win rate > stated probability) —
    # so we expand the edge above 50%.  Factor < 1.0 = overconfident, we shrink.
    # This updates automatically every time outcomes are logged.
    try:
        from learning.confidence_calibrator import apply_calibration
        batting_win_prob = apply_calibration(batting_win_prob, league=match.league)

        # ── Team-strength multiplier (WT20WC, T20_BLAST, MLC) ─────────────────────────
        # For these leagues, when pre-toss probability is near 50% (both XI unknown),
        # apply team-strength calibration to reflect team quality differences.
        # E.g. NZ (1.14x) vs SL (0.78x) → 59.4% vs 40.6% instead of 50-50.
        # Expanded window to 0.40–0.60 to catch matches that are close but not exactly 50-50.
        try:
            league_file_map = {
                "WT20WC": "team_strength_wt20wc_2026.json",
                "T20_BLAST": "team_strength_t20_blast_2026.json",
                "MLC": "team_strength_mlc_2026.json",
            }
            # Pre-match only: this override replaces the whole probability with a
            # static squad-strength ratio — mid-innings it was clobbering live
            # ball-by-ball signal whenever the number sat in the 40-60% window.
            if (match.league in league_file_map and 0.40 < batting_win_prob < 0.60
                    and match.current_over < 1.0):
                import json
                from pathlib import Path
                strength_file = Path(__file__).parent.parent / "data" / league_file_map[match.league]
                if strength_file.exists():
                    strength_data = json.loads(strength_file.read_text()).get(match.league, {})
                    bat_mult = strength_data.get(match.batting_team, 1.0)
                    bowl_mult = strength_data.get(match.bowling_team, 1.0)
                    if bat_mult != 1.0 or bowl_mult != 1.0:
                        strength_prob = bat_mult / (bat_mult + bowl_mult)
                        adjustments.append(f"Team strength: {match.batting_team} {bat_mult:.2f}x vs {match.bowling_team} {bowl_mult:.2f}x")
                        batting_win_prob = strength_prob
        except Exception:
            pass  # Fail silently — team strength is additive, not core

        # Hard pre-match cap at 85% — T20 cricket does not have genuine 90%+
        # pre-match situations. Two 94% calls (KKR vs GT, SRH vs RCB) were both
        # wrong. The calibrator 1.20× expansion is correct for 50-70% but
        # catastrophic above 82% (actual win rate in 90%+ bucket: 50%).
        # Live match (mid-innings) can go higher — ball-by-ball state is real signal.
        # Glamorgan vs Somerset (2026-05-30, match 158385) locked at 91.9% on pure
        # H2H/venue reasoning despite is_live=True — uses _live_for_cap (over >= 10),
        # not bare is_live, since little has usually happened by over 6-7.
        _prematch_cap = 0.95 if _live_for_cap else 0.85
        batting_win_prob = max(0.05, min(_prematch_cap, batting_win_prob))

        # ── No-XI confidence cap ───────────────────────────────────────────────
        # Without a confirmed playing XI, player quality and form signals are based
        # on squad averages — significantly noisier than actual XI data.
        # IPL playoff case (155376): GT 68.4% without XI → production with XI → RCB 56%.
        # A 25pp swing between no-XI and with-XI means no-XI calls must be capped lower
        # to avoid committing to a high-confidence wrong direction.
        #   Playoff / knockout: cap at 62% without XI  (stakes are highest, variance highest)
        #   Regular T20:       cap at 65% without XI
        _has_xi = len(match.batting_xi) >= 6 or len(match.bowling_xi) >= 4
        if not _live_for_cap and not _has_xi:
            _no_xi_cap = 0.62 if match.is_playoff else 0.65
            if batting_win_prob > _no_xi_cap:
                adjustments.append(
                    f"No-XI cap: {batting_win_prob:.1%} → {_no_xi_cap:.1%} "
                    f"({'playoff' if match.is_playoff else 'regular'}) — "
                    f"squad-average signals only, XI unknown"
                )
                batting_win_prob = _no_xi_cap
            elif batting_win_prob < (1 - _no_xi_cap):
                adjustments.append(
                    f"No-XI cap: {batting_win_prob:.1%} → {1 - _no_xi_cap:.1%} "
                    f"({'playoff' if match.is_playoff else 'regular'}) — "
                    f"squad-average signals only, XI unknown"
                )
                batting_win_prob = 1 - _no_xi_cap
    except Exception:
        pass  # Fail silently — calibration is additive, not core to projection

    # ── Early-season sparse data cap ──────────────────────────────────────────
    # Root cause of 3 T20B Round-1 wrong calls (145795, 145827, 145838):
    # At the start of each season, the player match log has no current-season
    # data for the league. The model runs on 2025 squad baselines which may be
    # stale (squad changes, form reversals, new signings).  When fewer than
    # _MIN_SEASON_MATCHES have been played in this league this season, the form
    # and player-adj signals are inherently unreliable — cap confidence at 60%.
    #
    # BUG-FIX (Jun 2026): match log may store T20 Blast entries under variant
    # league strings ("T20_BLAST", "Vitality Blast", "T20 Blast", etc.).
    # Build a set of acceptable league aliases so the count never silently returns
    # 0 due to a string-case mismatch, causing a permanent spurious early-season cap.
    try:
        if not _live_for_cap and match.league:
            from data.player_form import _load_log, _LOG
            import datetime as _dt
            _load_log()
            _season_year = str(_dt.date.today().year)
            # Build league alias set: exact + common variant spellings
            _league_aliases: set = {match.league, match.league.upper(),
                                    match.league.lower(),
                                    match.league.replace("_", " "),
                                    match.league.replace("_", " ").title()}
            if "BLAST" in match.league.upper():
                _league_aliases.update({"T20_BLAST", "T20 BLAST", "Vitality Blast",
                                        "t20_blast", "vitality blast", "T20 Blast"})
            _league_matches_this_season = sum(
                1 for _m in _LOG.get("matches", {}).values()
                if _m.get("league") in _league_aliases
                and (_m.get("date", "") or "").startswith(_season_year)
            )
            _MIN_SEASON_MATCHES = 4  # need at least 4 matches of current-season data
            if _league_matches_this_season < _MIN_SEASON_MATCHES:
                _early_cap = 0.60
                _old_bwp = batting_win_prob
                batting_win_prob = max(1 - _early_cap, min(_early_cap, batting_win_prob))
                if abs(_old_bwp - batting_win_prob) >= 0.01:
                    adjustments.append(
                        f"Early-season cap ({match.league}: {_league_matches_this_season} matches "
                        f"this season < {_MIN_SEASON_MATCHES} threshold): "
                        f"{_old_bwp:.1%} → {batting_win_prob:.1%} — form signals unreliable"
                    )
    except Exception:
        pass  # Non-critical guard

    # ── Build structured context for UI analysis panel ────────────────────
    from config import TEAM_HOME_RECORD
    phase_avgs = LEAGUE_PHASE_AVERAGES.get(match.league, {})

    # Resolve team home record for display
    def _home_record(kw):
        if not kw: return None
        for team_key, rec in TEAM_HOME_RECORD.items():
            if team_key in kw or kw in team_key:
                return rec
        return None

    home_rec = _home_record(home_team_kw) if home_team_kw else None
    old_league_adv = 0.07 if match.league == "IPL" else HOME_ADVANTAGE.get(match.league, 0.0)

    context = {
        # Venue profile
        "venue_avg": venue.avg_first_innings if venue else 0,
        "venue_avg_low": venue.avg_low if venue else 0,
        "venue_avg_high": venue.avg_high if venue else 0,
        "venue_chase_pct": round(venue.chase_win_pct * 100) if venue else 50,
        "pitch_type": venue.pitch_type if venue else "",
        "dew_factor": venue.dew_factor if venue else "",
        "dew_score": round(venue.effective_dew_score(), 3) if venue else 0.0,
        "ground_size": venue.ground_size if venue else "",
        "venue_notes": venue.notes if venue else "",
        # Era / league
        "era_adj": ERA_ADJUSTMENT.get(match.league, 0),
        "proj_half_width": PROJ_HALF_WIDTH.get(match.league, 25),
        "league_matches": {"IPL": 215, "PSL": 106, "BBL": 124, "CPL": 96, "ILT20": 102,
                           "SA20": 94, "T20_BLAST": 386, "THE_HUNDRED": 98, "MLC": 75,
                           "T20_MUMBAI": 12,
                           }.get(match.league, 0),
        # Phase averages
        "phase_pp": phase_avgs.get("pp", 0),
        "phase_middle": phase_avgs.get("middle", 0),
        "phase_death": phase_avgs.get("death", 0),
        # Home advantage
        "home_team": home_team_kw.title() if home_team_kw else "",
        "batting_is_home": batting_is_home,
        "bowling_is_home": bowling_is_home,
        "old_home_adv_pct": round(old_league_adv * 100),
        # Team home record (raw stats for display)
        "home_bat_w": home_rec["bat_w"] if home_rec else None,
        "home_bat_g": home_rec["bat_g"] if home_rec else None,
        "home_bat_pct": round(100 * home_rec["bat_w"] / home_rec["bat_g"]) if home_rec and home_rec["bat_g"] else None,
        "home_chase_w": home_rec["chase_w"] if home_rec else None,
        "home_chase_g": home_rec["chase_g"] if home_rec else None,
        "home_chase_pct": round(100 * home_rec["chase_w"] / home_rec["chase_g"]) if home_rec and home_rec.get(
            "chase_g") else None,
        "home_overall_pct": home_rec["home_pct"] if home_rec else None,
        "away_overall_pct": home_rec["away_pct"] if home_rec else None,
        # Live phase state (if in progress)
        "live_pp_runs": match.powerplay_runs,
        "live_pp_wkts": match.powerplay_wickets,
        "live_mid_runs": match.middle_runs,
        "live_mid_wkts": match.middle_wickets,
        # Toss correlation at this venue
        "toss_win_pct": round(_toss_corr["toss_win_pct"] * 100) if _toss_corr.get("toss_win_pct") else None,
        "toss_sample": _toss_corr.get("sample", 0),
        "toss_winner": match.toss_winner,
    }

    return ProjectionRange(
        low=projection_low,
        high=projection_high,
        midpoint=projection_mid,
        confidence=confidence,
        league=match.league,
        venue=venue.name if venue else match.venue_key,
        adjustments=adjustments,
        batting_team_win_prob=batting_win_prob,
        context=context,
    )


def _calculate_confidence(match: MatchData, live: LiveAdjustment) -> float:
    base_conf = {
        "IPL": 0.72, "PSL": 0.65, "T20_BLAST": 0.60, "THE_HUNDRED": 0.58,
        "CPL": 0.62, "ILT20": 0.60, "SA20": 0.62, "BBL": 0.65,
        "MLC": 0.50, "TNPL": 0.55, "STATE": 0.52,
    }.get(match.league, 0.60)

    # Reduce confidence for new/unknown venues
    if match.venue_key in ("mullanpur", "grand_prairie", "church_street_park"):
        base_conf -= 0.05

    # Increase confidence as more overs are bowled
    if match.current_over > 0:
        live_boost = (match.current_over / 20) * 0.20
        base_conf = min(0.95, base_conf + live_boost * live.certainty)

    return round(base_conf, 3)