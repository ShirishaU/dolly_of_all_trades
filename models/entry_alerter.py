"""
Entry alerter — watches live match state + exchange odds and fires
actionable ENTER NOW alerts when specific in-play triggers are met.

Trigger categories:
  MARKET_EDGE      — model win% vs exchange implied% diverges past threshold
  PP_DEVIATION     — powerplay score far above/below expected pace
  WICKET_CLUSTER   — 2+ wickets in quick succession
  RRR_THRESHOLD    — chase required run-rate crosses critical breakpoint
  PACE_SHIFT       — run rate acceleration/deceleration after projection reset
  INNINGS_LOCK     — match nearing end, score direction confirmed
  PRE_MATCH        — clear edge visible before first ball
"""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from config import EDGE_THRESHOLDS, team_matches
from models.microstructure import MicrostructureTracker

# Module-level singleton so odds history actually persists across polls —
# models/microstructure.py was written to be used this way (see its own
# "per-session singleton" docstring) but was previously only ever
# instantiated inside live_trader.py's standalone loop, unreachable from
# this alert pipeline. A fresh instance per call would only ever see one
# snapshot and could never detect a shift.
_microstructure_tracker = MicrostructureTracker()
_seen_match_ids: set[str] = set()


def prune_stale_momentum_tracking(current_live_ids: set[str]) -> None:
    """Call once per poll with every currently-live match_id. Releases
    _microstructure_tracker history for matches no longer live — without
    this it grows by one entry per unique match ever seen for the life of
    the process (same leak class already fixed in live_trader.py's
    standalone loop this session; that fix doesn't cover this pipeline
    since it's a separate tracker instance)."""
    global _seen_match_ids
    for done_id in (_seen_match_ids - current_live_ids):
        _microstructure_tracker.clear_match(done_id)
    _seen_match_ids = set(current_live_ids)


@dataclass
class EntryAlert:
    match_title:  str
    league:       str
    market:       str        # INNINGS_TOTAL | MATCH_WINNER
    direction:    str        # OVER | UNDER | BACK | LAY
    team:         str        # team name for match-winner alerts (else "")
    entry_price:  float      # best available back/lay price right now
    edge_pct:     float      # percentage edge (0.08 = 8%)
    confidence:   float      # 0‒1
    reason:       str        # plain-English "why now"
    urgency:      str        # HIGH | MEDIUM | LOW
    trigger:      str        # trigger code — used to deduplicate
    timestamp:    str        = field(default_factory=lambda: datetime.now().isoformat())


# ── Thresholds ────────────────────────────────────────────────────────────────

_MATCH_WINNER_MIN_EDGE   = 0.07   # 7% edge minimum to alert
_INNINGS_TOTAL_MIN_EDGE  = 0.06
_PP_AVG_RUNS             = 55     # expected powerplay (T20 franchise average)
_PP_DEVIATION_TRIGGER    = 12     # alert if PP score deviates by this many runs
_FLIP_RISK_ODDS_THRESHOLD = 1.20  # odds below this = heavy favorite worth checking
_FLIP_RISK_MIN_GAP        = 0.05  # only alert when calibrated gap is >= 5pp (was 10pp — user wants this firing more often)

# RRR breakpoints → (label, chaser_win_prob)
_RRR_BANDS = [
    (6.0,  0.82, "dominant"),
    (7.0,  0.72, "comfortable"),
    (8.0,  0.60, "competitive"),
    (9.0,  0.50, "even"),
    (10.0, 0.42, "tough"),
    (11.0, 0.32, "very tough"),
    (13.0, 0.22, "nearly impossible"),
]


def _chaser_win_from_rrr(rrr: float) -> tuple[float, str]:
    for threshold, win_prob, label in _RRR_BANDS:
        if rrr <= threshold:
            return win_prob, label
    return 0.12, "impossible"


# ── Flip-risk assessment ────────────────────────────────────────────────────

def assess_flip_risk(match: dict) -> dict:
    """
    Full flip-risk picture for a match — computed for both sides whenever a
    real back price exists, regardless of whether it clears the alert bar.

    generate_alerts() only acts on entries where meets_alert_threshold is
    True; the match detail page calls this directly to show the complete
    picture (including why nothing was flagged), which a plain alert feed
    can't express since it only ever shows positive hits.

    apply_calibration_with_interval() reads the isotonic curve fit from real
    historical outcomes (same one models/projection_engine.py already trusts
    to correct live win probabilities) — the gap between the raw number and
    what history says actually happens at this confidence level is the flip
    risk. Deliberately NOT using run_calibration_report()'s bucketed curve
    here: that's debounced to 60s and reloads/reparses outcomes.json from
    disk, meant for batch/background paths, not this hot path.

    Calibrated on each side's own MARKET-IMPLIED probability, not
    model_win_prob — this has to work irrespective of which team the model
    itself currently favours. A heavy favorite is defined by its own price
    (fav_back < _FLIP_RISK_ODDS_THRESHOLD) independent of what the model
    thinks; feeding model_win_prob into the calibration lookup would silently
    score a different confidence bucket than the one just quoted in the
    reason text ("at 1.15, 87% implied...") whenever the model disagrees with
    the market — exactly the case this check most needs to get right. Any
    meaningful model/market split is still surfaced via model_prob, as
    context rather than as an input to the flip-risk number itself.

    Returns:
      {"available": False, "reason": "no_market"} — no real exchange odds
      {"available": True, "sides": [...]} — one entry per team with a real
        back price (bat side, bowl side), each with at minimum team/odds/
        implied_prob/is_heavy_favorite, plus calibrated_prob/flip_risk/
        is_calibrated/meets_alert_threshold/reason when is_heavy_favorite.
    """
    exo = match.get("exchange_odds") or {}
    if not exo or exo.get("source") == "default":
        return {"available": False, "reason": "no_market"}

    proj    = match.get("projection") or {}
    league  = match.get("league_detected", "UNKNOWN")
    bat     = match.get("batting_team", "")
    bowl    = match.get("bowling_team", "")
    model_win_prob = proj.get("win_prob")
    if model_win_prob is None:
        model_win_prob = 0.5

    ta = exo.get("team_a") or {}
    tb = exo.get("team_b") or {}
    # team_matches() (config.py) resolves both names to a canonical registry
    # key before comparing, rather than a bare substring/word-overlap check —
    # the substring version this replaced mismatched real pairs (e.g.
    # "Islamabad United" vs "United Arab Emirates" both contain "united")
    # and dropped short exchange codes like KPL's "KBB" entirely.
    ta_is_bat = team_matches(bat, ta.get("name") or "")

    bat_back  = ta.get("back", 0) if ta_is_bat else tb.get("back", 0)
    bowl_back = tb.get("back", 0) if ta_is_bat else ta.get("back", 0)

    from learning.confidence_calibrator import apply_calibration_with_interval

    sides = []
    for favorite, fav_back, model_side_prob in (
        (bat,  bat_back,  model_win_prob),
        (bowl, bowl_back, 1.0 - model_win_prob),
    ):
        if fav_back <= 1.0:
            continue  # no real price quoted for this side yet
        implied = round(1.0 / fav_back, 3)
        is_heavy_favorite = fav_back < _FLIP_RISK_ODDS_THRESHOLD
        side = {
            "team": favorite,
            "odds": fav_back,
            "implied_prob": implied,
            "is_heavy_favorite": is_heavy_favorite,
        }
        if is_heavy_favorite:
            # implied (market), not model_side_prob — see docstring. This is what
            # makes the check work irrespective of which team the model backs.
            calibrated, lower, upper, n_league = apply_calibration_with_interval(implied, league=league)
            flip_risk       = round(1.0 - calibrated, 3)
            # calibrated_prob's credible interval [lower, upper] inverts for flip_risk:
            # the BEST case for the favorite (calibrated == upper) is the LOWEST flip
            # risk, and vice versa.
            flip_risk_lower = round(1.0 - upper, 3)
            flip_risk_upper = round(1.0 - lower, 3)
            # apply_calibration_with_interval passes a probability through unchanged
            # only when there's no history anywhere (league AND cross-league pool) for
            # this confidence band — in that case flip_risk is just 1-implied
            # (bookmaker overround), not a real historical gap.
            is_calibrated = abs(calibrated - implied) > 1e-9
            # n_league >= 0 means apply_calibration_with_interval used the shrinkage
            # path (this league has too few samples in this bucket to trust alone, so
            # it's blended toward the cross-league pool rate) rather than the isotonic
            # fit (n_league == -1, well-supported, interval collapses to a point).
            is_shrunk = is_calibrated and n_league >= 0

            # Surfaced as context, never as an input to flip_risk itself — worth
            # knowing when the model itself doesn't share the market's confidence
            # in this favorite, since that's exactly the situation a market-anchored
            # check must still catch rather than quietly defer to the model on.
            model_gap = round(model_side_prob - implied, 3)
            disagreement = (
                f" (Our own model only gives {favorite} {round(model_side_prob*100)}% here — "
                f"a {round(abs(model_gap)*100)}pt gap from the market.)"
                if abs(model_gap) >= 0.10 else ""
            )

            if not is_calibrated:
                reason = (
                    f"{favorite} is a heavy favorite at {fav_back:.2f} ({implied:.0%} implied). "
                    f"Not enough {league} calibration history yet to correct this — "
                    f"showing raw market pricing, treat with caution.{disagreement}"
                )
            elif is_shrunk:
                reason = (
                    f"{favorite} is a heavy favorite at {fav_back:.2f} ({implied:.0%} implied). "
                    f"Historically, {league} favorites at this confidence level have "
                    f"actually won {round(calibrated*100)}% of the time — a "
                    f"{round(flip_risk*100)}% chance the match still flips. Based on only "
                    f"{n_league} {league} samples in this range (blended with cross-league "
                    f"data) — true flip risk could reasonably be anywhere from "
                    f"{round(flip_risk_lower*100)}% to {round(flip_risk_upper*100)}%.{disagreement}"
                )
            else:
                reason = (
                    f"{favorite} is a heavy favorite at {fav_back:.2f} ({implied:.0%} implied). "
                    f"Historically, {league} favorites at this confidence level have "
                    f"actually won {round(calibrated*100)}% of the time — a "
                    f"{round(flip_risk*100)}% chance the match still flips.{disagreement}"
                )
            side.update({
                "calibrated_prob": round(calibrated, 3),
                "flip_risk": flip_risk,
                "flip_risk_lower": flip_risk_lower,
                "flip_risk_upper": flip_risk_upper,
                "n_league_samples": n_league,
                "is_calibrated": is_calibrated,
                "is_shrunk": is_shrunk,
                "model_prob": round(model_side_prob, 3),
                # Gate on the LOWER bound of flip risk, not the point estimate — a
                # thin-data flip_risk of 35% (n=4, wide interval) must not trigger the
                # same confident alert as a well-supported flip_risk of 35% (n=200,
                # narrow interval). Only fire when even the best case for the favorite
                # still clears the bar.
                "meets_alert_threshold": flip_risk_lower >= _FLIP_RISK_MIN_GAP,
                "reason": reason,
            })
        sides.append(side)

    return {"available": True, "sides": sides}


# ── Main alert generator ──────────────────────────────────────────────────────

def generate_alerts(match: dict) -> list[EntryAlert]:
    """
    Generate entry alerts for a single match dict (as produced by _attach_projection).
    Returns a list of alerts (may be empty).
    """
    alerts: list[EntryAlert] = []
    proj    = match.get("projection") or {}
    sc      = match.get("scorecard") or {}
    exo     = match.get("exchange_odds") or {}
    title   = match.get("title", "")
    league  = match.get("league_detected", "UNKNOWN")
    bat     = match.get("batting_team", "")
    bowl    = match.get("bowling_team", "")
    over    = sc.get("over", 0.0)
    score   = sc.get("score", 0)
    wkts    = sc.get("wickets", 0)
    model_win_prob = proj.get("win_prob", 0.5)

    if match.get("matchEnded"):
        return []

    edge_thresh = EDGE_THRESHOLDS.get(league, 0.10)

    # ── 1. Market-edge alerts (exchange odds vs model) ────────────────────────
    if exo and exo.get("source") != "default":
        ta = exo.get("team_a") or {}
        tb = exo.get("team_b") or {}

        def _implied(back_price: float) -> float:
            return 1.0 / back_price if back_price > 1 else 0.5

        # Identify which runner is which
        ta_name = (ta.get("name") or "").lower()
        bat_lo  = bat.lower()
        bat_words = [w for w in bat_lo.split() if len(w) > 3]
        ta_is_bat = any(w in ta_name for w in bat_words)

        bat_back  = ta.get("back", 0) if ta_is_bat else tb.get("back", 0)
        bowl_back = tb.get("back", 0) if ta_is_bat else ta.get("back", 0)
        bat_lay   = ta.get("lay",  0) if ta_is_bat else tb.get("lay",  0)
        bowl_lay  = tb.get("lay",  0) if ta_is_bat else ta.get("lay",  0)

        # Model says bat team wins with model_win_prob
        if bat_back > 1:
            implied_bat = _implied(bat_back)
            edge_back   = model_win_prob - implied_bat
            if edge_back >= max(edge_thresh, _MATCH_WINNER_MIN_EDGE):
                urgency = "HIGH" if edge_back >= 0.15 else "MEDIUM"
                alerts.append(EntryAlert(
                    match_title=title, league=league,
                    market="MATCH_WINNER", direction="BACK", team=bat,
                    entry_price=bat_back, edge_pct=round(edge_back, 3),
                    confidence=proj.get("confidence", 0.5),
                    reason=(
                        f"Model gives {bat} {round(model_win_prob*100)}% win probability "
                        f"but market implies only {round(implied_bat*100)}%. "
                        f"BACK {bat} at {bat_back:.2f} — {round(edge_back*100)}% edge."
                    ),
                    urgency=urgency,
                    trigger=f"MW_BACK_{bat[:8].upper().replace(' ','_')}",
                ))

        if bowl_back > 1:
            implied_bowl = _implied(bowl_back)
            bowl_win_prob = 1.0 - model_win_prob
            edge_bowl = bowl_win_prob - implied_bowl
            if edge_bowl >= max(edge_thresh, _MATCH_WINNER_MIN_EDGE):
                urgency = "HIGH" if edge_bowl >= 0.15 else "MEDIUM"
                alerts.append(EntryAlert(
                    match_title=title, league=league,
                    market="MATCH_WINNER", direction="BACK", team=bowl,
                    entry_price=bowl_back, edge_pct=round(edge_bowl, 3),
                    confidence=proj.get("confidence", 0.5),
                    reason=(
                        f"Model gives {bowl} {round(bowl_win_prob*100)}% win probability "
                        f"but market implies only {round(implied_bowl*100)}%. "
                        f"BACK {bowl} at {bowl_back:.2f} — {round(edge_bowl*100)}% edge."
                    ),
                    urgency=urgency,
                    trigger=f"MW_BACK_{bowl[:8].upper().replace(' ','_')}",
                ))

        # LAY signals (market underestimates winner)
        if bat_lay > 1:
            implied_bat_lay = _implied(bat_lay)
            edge_lay = implied_bat_lay - model_win_prob
            if edge_lay >= max(edge_thresh, _MATCH_WINNER_MIN_EDGE):
                alerts.append(EntryAlert(
                    match_title=title, league=league,
                    market="MATCH_WINNER", direction="LAY", team=bat,
                    entry_price=bat_lay, edge_pct=round(edge_lay, 3),
                    confidence=proj.get("confidence", 0.5),
                    reason=(
                        f"Market over-values {bat} — lay price {bat_lay:.2f} implies "
                        f"{round(implied_bat_lay*100)}% but model gives only "
                        f"{round(model_win_prob*100)}%. LAY {bat} at {bat_lay:.2f}."
                    ),
                    urgency="MEDIUM",
                    trigger=f"MW_LAY_{bat[:8].upper().replace(' ','_')}",
                ))

        # Innings total edge
        it_line   = exo.get("innings_line", 0)
        yes_price = exo.get("yes_price", 1.95)
        no_price  = exo.get("no_price",  1.95)
        model_mid = proj.get("mid", 0)
        model_low = proj.get("low", 0)
        model_high = proj.get("high", 0)
        if it_line and model_mid and over < 19:
            if model_low > it_line:
                edge = (model_low - it_line) / model_low
                if edge >= _INNINGS_TOTAL_MIN_EDGE:
                    alerts.append(EntryAlert(
                        match_title=title, league=league,
                        market="INNINGS_TOTAL", direction="OVER", team="",
                        entry_price=yes_price,
                        edge_pct=round(edge, 3),
                        confidence=proj.get("confidence", 0.5),
                        reason=(
                            f"Exchange line {it_line} is BELOW our low projection {model_low}. "
                            f"BET OVER at {yes_price:.2f} — {round(edge*100)}% edge."
                        ),
                        urgency="HIGH" if edge >= 0.12 else "MEDIUM",
                        trigger=f"IT_OVER_{round(it_line)}",
                    ))
            elif model_high < it_line:
                edge = (it_line - model_high) / it_line
                if edge >= _INNINGS_TOTAL_MIN_EDGE:
                    alerts.append(EntryAlert(
                        match_title=title, league=league,
                        market="INNINGS_TOTAL", direction="UNDER", team="",
                        entry_price=no_price,
                        edge_pct=round(edge, 3),
                        confidence=proj.get("confidence", 0.5),
                        reason=(
                            f"Exchange line {it_line} is ABOVE our high projection {model_high}. "
                            f"BET UNDER at {no_price:.2f} — {round(edge*100)}% edge."
                        ),
                        urgency="HIGH" if edge >= 0.12 else "MEDIUM",
                        trigger=f"IT_UNDER_{round(it_line)}",
                    ))

    # ── 2. Powerplay deviation (overs 6-7: after PP complete) ────────────────
    if 5.9 <= over <= 7.5 and score > 0 and wkts <= 10:
        pp_expected = _PP_AVG_RUNS
        deviation   = score - pp_expected
        if abs(deviation) >= _PP_DEVIATION_TRIGGER:
            model_mid = proj.get("mid", 0)
            if deviation > 0 and model_mid:
                alerts.append(EntryAlert(
                    match_title=title, league=league,
                    market="INNINGS_TOTAL", direction="OVER", team="",
                    entry_price=0.0,
                    edge_pct=round(min(deviation / pp_expected, 0.25), 3),
                    confidence=0.65,
                    reason=(
                        f"Powerplay {score}/{wkts} in {over:.1f} ov — "
                        f"{deviation:+.0f} vs avg {pp_expected}. "
                        f"Strong start → final score likely OVER model mid ({model_mid}). "
                        f"Enter OVER NOW before market adjusts."
                    ),
                    urgency="HIGH",
                    trigger=f"PP_OVER_{round(over*10)}",
                ))
            elif deviation < 0 and model_mid:
                alerts.append(EntryAlert(
                    match_title=title, league=league,
                    market="INNINGS_TOTAL", direction="UNDER", team="",
                    entry_price=0.0,
                    edge_pct=round(min(abs(deviation) / pp_expected, 0.25), 3),
                    confidence=0.65,
                    reason=(
                        f"Powerplay {score}/{wkts} in {over:.1f} ov — "
                        f"{deviation:+.0f} vs avg {pp_expected}. "
                        f"Slow/wickets-heavy PP → final score likely UNDER model mid ({model_mid}). "
                        f"Enter UNDER NOW — market lag of 30–60 seconds."
                    ),
                    urgency="HIGH" if wkts >= 3 else "MEDIUM",
                    trigger=f"PP_UNDER_{round(over*10)}",
                ))

    # ── 3. Wicket-cluster alert (2+ wickets in over 7-14) ────────────────────
    last_over_text = sc.get("update", "") or ""
    if 7 <= over <= 14:
        wkts_this_over = last_over_text.lower().count("wicket")
        if wkts_this_over >= 1 and wkts >= 3:
            bowl_win_est = 0.55 + (wkts * 0.04)
            alerts.append(EntryAlert(
                match_title=title, league=league,
                market="MATCH_WINNER", direction="BACK", team=bowl,
                entry_price=0.0,
                edge_pct=round(min(bowl_win_est - 0.5, 0.25), 3),
                confidence=0.60,
                reason=(
                    f"Wicket in over {over:.0f} — {bat} now {score}/{wkts}. "
                    f"Collapse risk rising. BACK {bowl} (fielding team) NOW "
                    f"before in-play market catches up."
                ),
                urgency="HIGH",
                trigger=f"WICKET_CLUSTER_{round(over)}_{wkts}",
            ))

    # ── 4. Chase RRR threshold alerts (2nd innings) ──────────────────────────
    runs_needed = proj.get("runs_needed", 0)
    balls_left  = proj.get("balls_left",  0)
    rrr         = proj.get("chase_rrr",   0.0)
    chaser      = proj.get("chasing_team", "")

    if runs_needed > 0 and balls_left > 0 and rrr > 0 and chaser:
        chaser_win_prob, rrr_label = _chaser_win_from_rrr(rrr)
        defender = bat if chaser == bowl else bowl
        defender_win = 1.0 - chaser_win_prob

        # Compare with exchange market if available
        exo_src = exo.get("source", "default") if exo else "default"

        if rrr <= 7.0 and chaser_win_prob >= 0.72:
            # Chaser in control — back them
            chaser_price = 0.0
            if exo and exo_src != "default":
                ta = exo.get("team_a") or {}
                tb = exo.get("team_b") or {}
                chaser_lo = chaser.lower()
                ta_words  = [w for w in (ta.get("name","")).lower().split() if len(w)>3]
                ta_is_chaser = any(w in chaser_lo for w in ta_words)
                chaser_price = ta.get("back",0) if ta_is_chaser else tb.get("back",0)

            alerts.append(EntryAlert(
                match_title=title, league=league,
                market="MATCH_WINNER", direction="BACK", team=chaser,
                entry_price=chaser_price,
                edge_pct=round(chaser_win_prob - 0.50, 3),
                confidence=0.75,
                reason=(
                    f"Chase: {runs_needed} off {balls_left} balls (RRR {rrr:.1f}) — "
                    f"{rrr_label}. {chaser} win probability ~{round(chaser_win_prob*100)}%. "
                    f"BACK {chaser} NOW." +
                    (f" Exchange price: {chaser_price:.2f}" if chaser_price else "")
                ),
                urgency="HIGH",
                trigger=f"RRR_CHASER_EASY_{round(rrr*10)}_{balls_left}",
            ))

        elif rrr >= 11.0 and defender_win >= 0.68:
            # Defender in control — back them
            def_price = 0.0
            if exo and exo_src != "default":
                ta = exo.get("team_a") or {}
                tb = exo.get("team_b") or {}
                def_lo   = defender.lower()
                ta_words = [w for w in (ta.get("name","")).lower().split() if len(w)>3]
                ta_is_def = any(w in def_lo for w in ta_words)
                def_price = ta.get("back",0) if ta_is_def else tb.get("back",0)

            alerts.append(EntryAlert(
                match_title=title, league=league,
                market="MATCH_WINNER", direction="BACK", team=defender,
                entry_price=def_price,
                edge_pct=round(defender_win - 0.50, 3),
                confidence=0.70,
                reason=(
                    f"Chase: {runs_needed} off {balls_left} balls (RRR {rrr:.1f}) — "
                    f"{rrr_label}. {chaser} chase failing. "
                    f"BACK {defender} (defending team) at " +
                    (f"{def_price:.2f}" if def_price else "market price") + "."
                ),
                urgency="HIGH",
                trigger=f"RRR_DEFENDER_EASY_{round(rrr*10)}_{balls_left}",
            ))

    # ── 5. Pre-match venue/toss edge (before over 1) ─────────────────────────
    if over == 0 and not match.get("matchStarted"):
        pt = proj.get("pre_toss")
        if pt:
            # avg_chase = mean chaser-win prob across both scenarios
            # Scenario A bats: chaser (B) wins = 1 - if_a_bats_win
            # Scenario B bats: chaser (A) wins = if_b_bats_win
            avg_chase = ((1 - pt.get("if_a_bats_win", 0.5)) + pt.get("if_b_bats_win", 0.5)) / 2
            if avg_chase >= 0.62:
                alerts.append(EntryAlert(
                    match_title=title, league=league,
                    market="MATCH_WINNER", direction="BACK", team="",
                    entry_price=0.0, edge_pct=round(avg_chase - 0.50, 3),
                    confidence=0.55,
                    reason=(
                        f"Pre-match: Chase-friendly venue — chasing team wins ~{round(avg_chase*100)}% here. "
                        f"Back whichever team wins toss and fields first."
                    ),
                    urgency="LOW",
                    trigger="PRE_MATCH_CHASE_BIAS",
                ))
            elif avg_chase <= 0.38:
                alerts.append(EntryAlert(
                    match_title=title, league=league,
                    market="MATCH_WINNER", direction="BACK", team="",
                    entry_price=0.0, edge_pct=round(0.50 - avg_chase, 3),
                    confidence=0.55,
                    reason=(
                        f"Pre-match: Bat-first venue — batting team wins ~{round((1-avg_chase)*100)}% here. "
                        f"Back whichever team wins toss and bats first."
                    ),
                    urgency="LOW",
                    trigger="PRE_MATCH_BAT_BIAS",
                ))

    # ── 6. Hedge NOW — price has shortened on our backed team ────────────────
    # Fires when: we have a conviction on a team AND their current lay price
    # is lower than our model's entry price, meaning a guaranteed profit is available.
    conv = match.get("conviction") or {}
    backed_team = conv.get("team", "")
    # Use actual user entry odds if set, else fall back to model fair price
    entry_price = (proj.get("entry_odds") or 0)
    if not entry_price:
        entry_prob  = conv.get("calibrated_prob", conv.get("prob", 0.0))
        entry_price = round(1.0 / entry_prob, 2) if entry_prob > 0.1 else 0.0
    entry_stake = proj.get("entry_stake", 0)

    if backed_team and entry_price > 1 and exo and exo.get("source") != "default":
        ta = exo.get("team_a") or {}
        tb = exo.get("team_b") or {}
        bt_lo    = backed_team.lower()
        bt_words = [w for w in bt_lo.split() if len(w) > 3]
        ta_is_backed = any(w in (ta.get("name", "")).lower() for w in bt_words)
        current_lay  = ta.get("lay", 0) if ta_is_backed else tb.get("lay", 0)
        current_back = ta.get("back", 0) if ta_is_backed else tb.get("back", 0)

        if current_lay > 1 and current_lay < entry_price * 0.92:
            # Price shortened 8%+ — guaranteed profit window open
            # Hedge calc: for every ₹100 backed at entry_price, lay amount = 100 * entry_price / current_lay
            hedge_ratio  = round(entry_price / current_lay, 2)
            profit_pct   = round((1 - current_lay / entry_price) * 100, 1)
            urgency      = "HIGH" if profit_pct >= 20 else "MEDIUM"
            stake_detail = ""
            if entry_stake > 0:
                lay_stake    = round(entry_stake * entry_price / current_lay, 2)
                profit_lock  = round(entry_stake * (entry_price - current_lay) / current_lay, 2)
                stake_detail = f" Lay ₹{lay_stake} → lock ₹{profit_lock} guaranteed."
            alerts.append(EntryAlert(
                match_title=title, league=league,
                market="MATCH_WINNER", direction="LAY",
                team=backed_team,
                entry_price=current_lay,
                edge_pct=round(profit_pct / 100, 3),
                confidence=0.90,
                reason=(
                    f"HEDGE NOW — Backed {backed_team} at {entry_price:.2f}. "
                    f"Now {current_lay:.2f} lay / {current_back:.2f} back. "
                    f"Lay {hedge_ratio}x stake at {current_lay:.2f} → ~{profit_pct}% profit locked.{stake_detail}"
                ),
                urgency=urgency,
                trigger=f"HEDGE_{backed_team[:8].upper().replace(' ','_')}_{round(current_lay*10)}",
            ))
        elif current_lay > 1 and current_lay < entry_price * 0.97:
            # Price shortened slightly — worth noting but not urgent
            profit_pct = round((1 - current_lay / entry_price) * 100, 1)
            alerts.append(EntryAlert(
                match_title=title, league=league,
                market="MATCH_WINNER", direction="LAY",
                team=backed_team,
                entry_price=current_lay,
                edge_pct=round(profit_pct / 100, 3),
                confidence=0.80,
                reason=(
                    f"Partial hedge available — {backed_team} trading at {current_lay:.2f} "
                    f"(entry was ~{entry_price:.2f}). Laying some now locks a small profit. "
                    f"Wait for bigger move or act now to reduce risk."
                ),
                urgency="LOW",
                trigger=f"HEDGE_PARTIAL_{backed_team[:8].upper().replace(' ','_')}_{round(current_lay*10)}",
            ))

    # ── 7. Flip-risk alert — heavy favorite, still not locked ────────────────
    # assess_flip_risk() does the full calculation (both sides, even sub-
    # threshold ones) so the match page can show the complete picture; here
    # we only act on sides that actually clear the alert bar.
    assessment = assess_flip_risk(match)
    if assessment["available"]:
        for side in assessment["sides"]:
            if side.get("meets_alert_threshold"):
                alerts.append(EntryAlert(
                    match_title=title, league=league,
                    market="MATCH_WINNER", direction="FLIP_RISK", team=side["team"],
                    entry_price=side["odds"],
                    edge_pct=side["flip_risk"],
                    confidence=side["calibrated_prob"],
                    reason=side["reason"],
                    urgency="HIGH",
                    # Bucket by flip-risk band (5pp steps), not just team name, so a
                    # fresh browser notification fires whenever the danger level moves
                    # to a new tier — the frontend's one-notification-per-trigger guard
                    # would otherwise silence this team for the rest of the session
                    # after the first alert, even if risk climbs further later.
                    trigger=f"FLIP_RISK_{side['team'][:8].upper().replace(' ','_')}_{round(side['flip_risk']*20)}",
                ))

    # ── 8. Momentum shift — odds moving toward one side, independent of any
    # locked call or heavy-favorite threshold. Deliberately NOT gated on
    # whether we have a locked prediction for this match, or on which team
    # it favours — this fires for either side, purely on which way the
    # market is currently moving. Reuses assess_flip_risk()'s already-
    # resolved current odds (assessment["sides"]) instead of re-deriving
    # which exchange runner is which team a third time in this function.
    match_id = str(match.get("id") or match.get("matchId") or match.get("match_id") or "")
    if assessment["available"] and match_id:
        odds_by_team = {s["team"]: s["odds"] for s in assessment["sides"]}
        if bat in odds_by_team and bowl in odds_by_team:
            sig = _microstructure_tracker.update(
                match_id, odds_by_team[bat], odds_by_team[bowl], exo.get("source", "default"),
            )
            if sig.order_flow != "NEUTRAL":
                # BACK_PRESSURE = market moving toward the batting team (their
                # implied probability rising, i.e. their price shortening).
                shifting_to  = bat if sig.order_flow == "BACK_PRESSURE" else bowl
                shifting_pct = round(abs(sig.flow_delta) * 100)
                alerts.append(EntryAlert(
                    match_title=title, league=league,
                    market="MATCH_WINNER", direction="MOMENTUM", team=shifting_to,
                    entry_price=odds_by_team[shifting_to],
                    edge_pct=round(abs(sig.flow_delta), 3),
                    confidence=round(1.0 / odds_by_team[shifting_to], 3) if odds_by_team[shifting_to] > 1 else 0.0,
                    reason=(
                        f"Odds are shifting toward {shifting_to} — implied win probability "
                        f"moved {shifting_pct}pp over the last 2 polls, now {shifting_to} "
                        f"at {odds_by_team[shifting_to]:.2f}. Not a forecast of a full "
                        f"reversal, just the direction the market is currently moving."
                    ),
                    urgency="MEDIUM",
                    trigger=f"MOMENTUM_{shifting_to[:8].upper().replace(' ','_')}_{match_id}",
                ))

            # ── 9. Bad-market warning — both sides pricing implausibly (huge
            # overround), e.g. both back prices under ~1.05. Confirmed real:
            # an MLC match settled with both sides showing sub-1.01 — a
            # market can't honestly price both outcomes near-certain
            # simultaneously (implied probabilities would sum to ~200%).
            # This is what a market looks like in its last moments before
            # it suspends/settles, or a stale/glitched read — either way,
            # a human should not treat these specific prices as real entry
            # signals. sig.thin_market_warning already flags this (any
            # overround > 10%; this scenario is ~98%) — it just wasn't
            # surfaced as a visible alert until now.
            if sig.thin_market_warning:
                overround_pct = round(sig.effective_spread * 100)
                # Match-state context is the cheapest available signal for telling
                # apart the two real causes: near the end of an innings (over 18+)
                # points at a settlement/suspension transition (expected, harmless);
                # anywhere earlier points at a genuine stale/glitched read (worth
                # more suspicion). No historical odds-trajectory data exists to
                # confirm this from past instances (checked) — logging it plainly
                # here means each future occurrence is at least self-diagnosing.
                stage = "late in the innings — likely the market settling/suspending as the match ends" \
                    if over >= 18.0 else \
                    f"only over {over:.1f} — too early for settlement, more likely a stale or glitched read"
                alerts.append(EntryAlert(
                    match_title=title, league=league,
                    market="MATCH_WINNER", direction="BAD_MARKET", team="",
                    entry_price=0.0,
                    edge_pct=round(sig.effective_spread, 3),
                    confidence=0.0,
                    reason=(
                        f"Odds for this match look unreliable right now — combined implied "
                        f"probability is {100 + overround_pct}% (normal is ~102-103%). This is "
                        f"{stage}. Don't treat these prices as real entry signals until this clears."
                    ),
                    urgency="MEDIUM",
                    trigger=f"BAD_MARKET_{match_id}_{round(sig.effective_spread*10)}",
                ))

    # Deduplicate: keep highest-edge per trigger code
    seen: dict[str, EntryAlert] = {}
    for a in alerts:
        if a.trigger not in seen or a.edge_pct > seen[a.trigger].edge_pct:
            seen[a.trigger] = a

    return sorted(seen.values(), key=lambda a: -a.edge_pct)


def alerts_to_dict(alerts: list[EntryAlert]) -> list[dict]:
    return [
        {
            "match_title":  a.match_title,
            "league":       a.league,
            "market":       a.market,
            "direction":    a.direction,
            "team":         a.team,
            "entry_price":  a.entry_price,
            "edge_pct":     a.edge_pct,
            "confidence":   a.confidence,
            "reason":       a.reason,
            "urgency":      a.urgency,
            "trigger":      a.trigger,
            "timestamp":    a.timestamp,
        }
        for a in alerts
    ]
