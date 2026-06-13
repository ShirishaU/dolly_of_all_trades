"""
Signal generator — decides when to enter a 20-over YES/NO or match-winner BACK/LAY.
Implements all trigger rules from the Ballers Global Cricket Model.
"""
from dataclasses import dataclass, field
from typing import List, Optional

from config import EDGE_THRESHOLDS, HIGH_CONFIDENCE_THRESHOLD, MED_CONFIDENCE_THRESHOLD, WEAK_CONFIDENCE_CUTOFF
from data.players import get_player
from models.projection_engine import MatchData, ProjectionRange, calculate_projection


@dataclass
class Signal:
    signal_type: str              # 20_OVER_YES | 20_OVER_NO | MATCH_WINNER_BACK | MATCH_WINNER_LAY
    direction: str                # YES / NO / BACK / LAY
    market: str                   # 20_OVER_INNINGS_TOTAL | MATCH_WINNER
    edge_pct: float               # calculated edge
    confidence: float
    projection: ProjectionRange
    trigger_variables: List[str]  # which rules fired
    line: Optional[float] = None  # the line to trade (runs total or odds)
    recommended_action: str = ""

    def __str__(self):
        return (
            f"SIGNAL: {self.signal_type} | Direction: {self.direction} | "
            f"Edge: {self.edge_pct:.1%} | Confidence: {self.confidence:.0%}\n"
            f"  Triggers: {', '.join(self.trigger_variables)}\n"
            f"  Action: {self.recommended_action}"
        )


# ─────────────────────────────────────────────────────────────────────────────
# Active batter checks (used during live in-play trading)
# ─────────────────────────────────────────────────────────────────────────────
def _check_active_batter(batters_at_crease: List[str], current_over: float) -> tuple[bool, List[str]]:
    """Returns (cut_no_immediately, notes)."""
    cut_no = False
    notes = []
    for batter_name in batters_at_crease:
        p = get_player(batter_name)
        if p is None:
            continue
        if p.tier in ("T1_EXPLOSIVE", "T1_POWER"):
            if current_over >= p.over_trigger:
                cut_no = True
                notes.append(
                    f"CUT NO: {p.name} set (over {current_over:.0f} >= trigger {p.over_trigger}), "
                    f"tier {p.tier}"
                )
    return cut_no, notes


def _check_active_bowler(bowlers_bowling: List[str]) -> tuple[int, List[str]]:
    """Returns (bowling_adj, notes) for currently bowling tier-1 bowlers."""
    adj = 0
    notes = []
    for bowler_name in bowlers_bowling:
        p = get_player(bowler_name)
        if p and p.bowling_adj < -8:
            adj += p.bowling_adj
            notes.append(f"{p.name} bowling: {p.bowling_adj:+d} runs (elite bowler active)")
    return adj, notes


# ─────────────────────────────────────────────────────────────────────────────
# 20-over innings total signal
# ─────────────────────────────────────────────────────────────────────────────
def generate_20over_signal(
    match: MatchData,
    market_line: float,
    market_yes_price: float,
    market_no_price: float,
    batters_at_crease: Optional[List[str]] = None,
    bowlers_bowling: Optional[List[str]] = None,
) -> Optional[Signal]:
    """
    Evaluates whether to enter a YES or NO on the 20-over innings total.
    market_line: Betfair line (e.g. 175.5 runs)
    market_yes_price / market_no_price: Betfair decimal odds
    """
    projection = calculate_projection(match)
    edge_threshold = EDGE_THRESHOLDS.get(match.league, 0.10)
    triggers = []
    signals_found: List[Signal] = []

    # ── CONFIRM_BEFORE_MATCH hard gate ────────────────────────────────────────
    # If any absent player on the BATTING team carries the CONFIRM_BEFORE_MATCH
    # flag and the caller hasn't set xi_absences_acknowledged=True, block all
    # signals.  Prevents locking a 75%+ call when a team's star is unconfirmed.
    if match.absent_players and not match.xi_absences_acknowledged:
        _bat_kw = match.batting_team.lower().split()
        _cbm_blocked = [
            name for name in match.absent_players
            if (p := get_player(name))
            and "CONFIRM_BEFORE_MATCH" in (p.flags or [])
            and any(any(kw in t.lower() for kw in _bat_kw) for t in (p.teams or []))
        ]
        if _cbm_blocked:
            return None   # hard block — set xi_absences_acknowledged=True to override

    # ── Rule 1: Basic projection vs line ──────────────────────────────────────
    if market_line < projection.low:
        edge = (projection.low - market_line) / projection.low
        triggers.append(f"Projection low ({projection.low}) > market line ({market_line:.1f})")
        if edge >= edge_threshold:
            signals_found.append(Signal(
                signal_type="20_OVER_YES",
                direction="YES",
                market="20_OVER_INNINGS_TOTAL",
                edge_pct=edge,
                confidence=projection.confidence,
                projection=projection,
                trigger_variables=triggers[:],
                line=market_line,
                recommended_action=f"Back YES at {market_line:.1f}. Projection low: {projection.low}",
            ))

    if market_line > projection.high:
        edge = (market_line - projection.high) / market_line
        triggers.append(f"Market line ({market_line:.1f}) > projection high ({projection.high})")
        if edge >= edge_threshold:
            signals_found.append(Signal(
                signal_type="20_OVER_NO",
                direction="NO",
                market="20_OVER_INNINGS_TOTAL",
                edge_pct=edge,
                confidence=projection.confidence,
                projection=projection,
                trigger_variables=triggers[:],
                line=market_line,
                recommended_action=f"Back NO at {market_line:.1f}. Projection high: {projection.high}",
            ))

    # ── Rule 2: Star batter active — CUT all NO ───────────────────────────────
    if batters_at_crease:
        cut_no, cut_notes = _check_active_batter(batters_at_crease, match.current_over)
        if cut_no:
            for s in list(signals_found):
                if s.direction == "NO":
                    signals_found.remove(s)
            triggers.extend(cut_notes)
            triggers.append("NO signals removed: star batter active and set")

    # ── Rule 3: Elite bowler active — enhance NO ──────────────────────────────
    if bowlers_bowling:
        bowl_adj, bowl_notes = _check_active_bowler(bowlers_bowling)
        if bowl_adj < 0:
            triggers.extend(bowl_notes)
            for s in signals_found:
                if s.direction == "YES":
                    s.edge_pct = max(0, s.edge_pct - 0.05)

    # ── Rule 4: Debutant opener — strong NO signal ────────────────────────────
    debutant_flags = [n for n in match.batting_xi if "debutant" in n.lower()]
    elite_bowlers = [b for b in match.bowling_xi
                     if get_player(b) and "DEBUTANT_KILLER" in (get_player(b).flags or [])]
    if debutant_flags and elite_bowlers and match.current_over < 4:
        edge = 0.25
        no_trigger = [
            f"DEBUTANT OPENER vs ELITE PACE ({', '.join(elite_bowlers)}): "
            f"wicket near-certain overs 1-3. Strong NO."
        ]
        signals_found.append(Signal(
            signal_type="20_OVER_NO",
            direction="NO",
            market="20_OVER_INNINGS_TOTAL",
            edge_pct=edge,
            confidence=0.85,
            projection=projection,
            trigger_variables=no_trigger,
            line=market_line,
            recommended_action="Enter NO immediately. Debutant + elite pace = -15 to -20 run impact.",
        ))

    # ── Rule 5: T20 Blast overcast — mandatory NO check ───────────────────────
    if match.league in ("T20_BLAST", "THE_HUNDRED") and match.weather_cloud_cover >= 0.70:
        triggers.append(f"T20 Blast overcast ({match.weather_cloud_cover:.0%}): swing dominant — NO favoured")

    # ── Rule 6: ILT20 night dew — YES favoured for chasing ───────────────────
    from data.venues import get_venue
    venue = get_venue(match.venue_key)
    if match.league == "ILT20" and match.is_night_game and venue and venue.dew_factor == "HIGH":
        triggers.append("ILT20 night dew (HIGH) — chasing team advantaged, dew underpriced by market")

    # ── Rule 7: T20 Blast venue chasing profile — contextual note ────────────
    if match.league == "T20_BLAST":
        from config import VENUE_CHASE_PROFILE, VENUE_PAR_SCORE
        chase_adj = VENUE_CHASE_PROFILE.get(match.venue_key)
        par = VENUE_PAR_SCORE.get(match.venue_key)
        if chase_adj is not None:
            if chase_adj > 0.02:
                character = f"chase-favoured ({chase_adj:+.0%})"
            elif chase_adj < -0.02:
                character = f"bat-first favoured ({chase_adj:+.0%})"
            else:
                character = f"broadly neutral ({chase_adj:+.0%})"
            par_note = f", par ~{par}" if par else ""
            triggers.append(
                f"Venue: {match.venue_key.replace('_', ' ').title()} — {character}{par_note}"
            )

    # Return highest-edge signal
    if not signals_found:
        return None
    return max(signals_found, key=lambda s: s.edge_pct)


# ─────────────────────────────────────────────────────────────────────────────
# Match winner signal
# ─────────────────────────────────────────────────────────────────────────────
def generate_match_winner_signal(
    match: MatchData,
    batting_team_odds: float,
    bowling_team_odds: float,
) -> Optional[Signal]:
    """Generate BACK/LAY signal for the match winner market."""
    projection = calculate_projection(match)
    win_prob = projection.batting_team_win_prob
    edge_threshold = EDGE_THRESHOLDS.get(match.league, 0.10)
    triggers = []

    # ── WEAK CONFIDENCE FILTER ─────────────────────────────────────────────────
    # Predictions near 50% have minimal edge even when correct.
    # If win_prob = 52%, max edge = 2% → poor ROI.
    # Skip these to focus on high-conviction trades.
    if abs(win_prob - 0.5) < (1.0 - WEAK_CONFIDENCE_CUTOFF):
        return None  # weak signal — wait for higher confidence

    # ── CONFIRM_BEFORE_MATCH hard gate ────────────────────────────────────────
    if match.absent_players and not match.xi_absences_acknowledged:
        _bat_kw = match.batting_team.lower().split()
        _cbm_blocked = [
            name for name in match.absent_players
            if (p := get_player(name))
            and "CONFIRM_BEFORE_MATCH" in (p.flags or [])
            and any(any(kw in t.lower() for kw in _bat_kw) for t in (p.teams or []))
        ]
        if _cbm_blocked:
            return None   # hard block — set xi_absences_acknowledged=True to override

    # Convert decimal odds to implied probabilities
    implied_back = 1.0 / batting_team_odds if batting_team_odds > 1 else 0.5
    edge_back = win_prob - implied_back

    implied_lay = 1.0 / bowling_team_odds if bowling_team_odds > 1 else 0.5
    edge_lay = win_prob - (1.0 - implied_lay)   # edge to lay the bowling team

    # Dead rubber checks
    if match.is_dead_rubber_bowling and not match.is_dead_rubber_batting:
        triggers.append("Dead rubber: bowling team qualified. Back desperate batting team.")
        edge_back += 0.10

    if match.is_dead_rubber_batting and not match.is_dead_rubber_bowling:
        triggers.append("Dead rubber: batting team qualified. Lay batting team or back bowling team.")
        edge_back -= 0.10

    # H2H playoff factor
    if match.is_playoff:
        triggers.append("Playoff: H2H and venue record override league table.")

    # Home advantage (if applicable)
    from config import HOME_ADVANTAGE
    home_key = match.league + ("_PLAYOFF" if match.is_playoff else "")
    ha = HOME_ADVANTAGE.get(home_key, HOME_ADVANTAGE.get(match.league, 0.0))
    if ha:
        triggers.append(f"Home advantage ({match.league}): +{ha:.0%}")

    # Evaluate best signal
    best_signal = None
    if edge_back >= edge_threshold:
        triggers.append(f"Edge backing batting team: {edge_back:.1%}")
        best_signal = Signal(
            signal_type="MATCH_WINNER_BACK",
            direction="BACK",
            market="MATCH_WINNER",
            edge_pct=edge_back,
            confidence=projection.confidence,
            projection=projection,
            trigger_variables=triggers,
            line=batting_team_odds,
            recommended_action=(
                f"BACK {match.batting_team} at {batting_team_odds:.2f}. "
                f"Model win prob: {win_prob:.0%} vs implied {implied_back:.0%}"
            ),
        )
    elif edge_lay >= edge_threshold:
        triggers.append(f"Edge laying bowling team: {edge_lay:.1%}")
        best_signal = Signal(
            signal_type="MATCH_WINNER_LAY",
            direction="LAY",
            market="MATCH_WINNER",
            edge_pct=edge_lay,
            confidence=projection.confidence,
            projection=projection,
            trigger_variables=triggers,
            line=bowling_team_odds,
            recommended_action=(
                f"LAY {match.bowling_team} at {bowling_team_odds:.2f}. "
                f"Model: bowling team win prob = {1 - win_prob:.0%} vs implied {implied_lay:.0%}"
            ),
        )

    return best_signal


# ─────────────────────────────────────────────────────────────────────────────
# Full signal scan — runs all checks and returns all valid signals
# ─────────────────────────────────────────────────────────────────────────────
def scan_all_signals(
    match: MatchData,
    innings_line: Optional[float] = None,
    yes_price: float = 1.95,
    no_price: float = 1.95,
    batting_team_odds: float = 2.0,
    bowling_team_odds: float = 2.0,
    batters_at_crease: Optional[List[str]] = None,
    bowlers_bowling: Optional[List[str]] = None,
) -> List[Signal]:
    signals = []

    if innings_line is not None:
        s = generate_20over_signal(
            match, innings_line, yes_price, no_price,
            batters_at_crease, bowlers_bowling,
        )
        if s:
            signals.append(s)

    mw = generate_match_winner_signal(match, batting_team_odds, bowling_team_odds)
    if mw:
        signals.append(mw)

    return signals
