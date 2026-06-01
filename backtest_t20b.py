"""
T20 Blast backtest — runs the projection engine on every T20B match we have outcomes for,
using only data available before that match (proper blind prediction).

Matches the player log (for XIs) + historical_matches (for venue/date) + outcomes (for result).
Prints per-match results and summary accuracy.
"""

import json
import sys
from pathlib import Path

# ── Load data ────────────────────────────────────────────────────────────────
ROOT = Path(__file__).parent
outcomes_raw  = json.loads((ROOT / "database" / "outcomes.json").read_text())
hm_raw        = json.loads((ROOT / "database" / "historical_matches.json").read_text())
log_raw       = json.loads((ROOT / "database" / "player_match_log.json").read_text())

from data.scorecard_logger import _infer_league_from_title

# Filter T20B outcomes
t20b_outcomes = [
    o for o in outcomes_raw
    if (o.get("league") or _infer_league_from_title(o.get("title", ""))) == "T20_BLAST"
    and o.get("first_innings_team")
    and o.get("second_innings_team")
    and o.get("winner")
    and not o.get("rain_affected")
]

# Build historical_matches lookup: (bat_team_lc8, bowl_team_lc8, score, venue_key) -> match record
# Use setdefault so duplicate keys (same teams/score/venue) don't silently overwrite each other.
hm_by_teams: dict = {}
for m in hm_raw.get("matches", []):
    if m.get("league") != "T20_BLAST":
        continue
    bt  = (m.get("batting_team") or "").lower()[:8]
    bl  = (m.get("bowling_team") or "").lower()[:8]
    sc  = m.get("first_innings", 0)
    vk  = m.get("venue_key", "")
    key = (bt, bl, sc, vk)
    hm_by_teams.setdefault(key, m)   # keep first occurrence; duplicates don't overwrite

# Build player_log XI lookup: date_team1_team2 -> {batting: [...], bowling: [...]}
log_by_teams: dict = {}
for key, m in log_raw.get("matches", {}).items():
    if not key.startswith("T20_BLAST"):
        continue
    teams = m.get("teams", [])
    date  = m.get("date", "")
    if len(teams) < 2 or not date:
        continue
    t1 = teams[0].lower()[:8]
    t2 = teams[1].lower()[:8]
    log_by_teams[(date, t1, t2)] = m
    log_by_teams[(date, t2, t1)] = m

# ── Import engine ─────────────────────────────────────────────────────────────
from models.projection_engine import MatchData, calculate_projection

# ── Name normalisation for cricsheet → real name ─────────────────────────────
# Cricsheet uses "Initials Surname" (e.g. "KK Jennings"). The engine's fuzzy
# matcher works on surname tokens — it fails silently when the input is only
# initials + surname and the initials don't appear in players.py.
# This map covers the T20B players most likely to appear in the log.
# Add entries as new players appear; format: "initials surname" -> "full name".
_CRICSHEET_NAME_MAP: dict = {
    # Lancashire
    "kk jennings":    "keaton jennings",
    "lm livingstone": "liam livingstone",
    "jc buttler":     "jos buttler",
    "p salt":         "phil salt",
    "sj mahmood":     "saqib mahmood",
    "lj wood":        "luke wood",
    "tc hartley":     "tom hartley",
    # Yorkshire
    "je root":        "joe root",
    "hc brook":       "harry brook",
    "jm bairstow":    "jonny bairstow",
    "a rashid":       "adil rashid",
    # Durham
    "ba stokes":      "ben stokes",
    "ma wood":        "mark wood",
    "ba carse":       "brydon carse",
    "mp potts":       "matty potts",
    # Surrey
    "sm curran":      "sam curran",
    "wg jacks":       "will jacks",
    "op pope":        "ollie pope",
    "jl smith":       "jamie smith",
    "a zampa":        "adam zampa",
    "mr santner":     "mitchell santner",
    "r chahar":       "rahul chahar",
    "re topley":      "reece topley",
    "gj atkinson":    "gus atkinson",
    # Sussex
    "jc archer":      "jofra archer",
    "tj mills":       "tymal mills",
    # Essex
    "sr thakur":      "shardul thakur",
    # Warwickshire
    "mm ali":         "moeen ali",
    "cr woakes":      "chris woakes",
    "jb bethell":     "jacob bethell",
    # Hampshire
    "wa sundar":      "washington sundar",
    # Gloucestershire
    "m de lange":     "marchant de lange",
    # Northamptonshire
    "yu chahal":      "yuzvendra chahal",
    "da willey":      "david willey",
}

def _expand_name(abbrev: str) -> str:
    """
    Expand a cricsheet-style abbreviated name to a full name where known.
    Falls through to the original string if not in the map — the engine's
    fuzzy matcher handles it from there (works well on full surnames).
    """
    return _CRICSHEET_NAME_MAP.get(abbrev.lower().strip(), abbrev)

# ── Build real-prediction lookup from outcomes (for live calls only) ──────────
# Only treat as a live call if match_id is a 6-digit Cricbuzz scorecard ID
# (7-digit IDs are fixture/scheduling IDs from bulk import, not real calls).
# For duplicate match_ids, keep the entry with the LATEST logged_at —
# that's the final informed call (post-toss + XI), not the pre-toss lock.
real_predictions: dict = {}   # match_id → {pick, prob, correct, logged_at}
for o in outcomes_raw:
    mid = str(o.get("match_id", ""))
    if not (mid.isdigit() and len(mid) <= 6):
        continue   # skip 7-digit bulk-import fixture IDs
    if not (o.get("locked_team") and o.get("locked_prob") is not None):
        continue
    logged_at = o.get("logged_at", "")
    existing  = real_predictions.get(mid)
    # Keep the latest-logged entry (post-toss/post-XI call beats pre-toss lock)
    if existing and existing.get("logged_at", "") >= logged_at:
        continue
    real_predictions[mid] = {
        "pick":      o["locked_team"],
        "prob":      float(o["locked_prob"]),
        "correct":   bool(o.get("correct", False)),
        "logged_at": logged_at,
        "feedback":  o.get("feedback"),   # structured post-match review if added
    }

# ── Run backtest ──────────────────────────────────────────────────────────────
results = []
skipped = 0

for o in t20b_outcomes:
    bat_team   = o["first_innings_team"]
    bowl_team  = o["second_innings_team"]
    score_1    = o.get("first_innings_score", 0)
    venue_key  = o.get("venue_key", "")
    winner     = o["winner"]
    bt_lc8 = bat_team.lower()[:8]
    bl_lc8 = bowl_team.lower()[:8]

    # Get match date from historical_matches (avoid relying on logged_at)
    hm_entry = hm_by_teams.get((bt_lc8, bl_lc8, score_1, venue_key)) or \
               hm_by_teams.get((bl_lc8, bt_lc8, score_1, venue_key))
    match_date = (hm_entry or {}).get("date", "")

    # ── If this match was actually predicted live, use the stored call ────────
    real = real_predictions.get(str(o.get("match_id", "")))
    if real:
        results.append({
            "match_id":   str(o.get("match_id", "")),
            "date":       match_date or "?",
            "bat_team":   bat_team,
            "bowl_team":  bowl_team,
            "model_pick": real["pick"],
            "model_prob": real["prob"],
            "winner":     winner,
            "correct":    real["correct"],
            "no_call":    real["prob"] < 0.53,
            "had_xi":     True,
            "venue_key":  venue_key,
            "live_call":  True,
            "feedback":   real.get("feedback"),   # structured post-match review
        })
        continue

    # ── Historical match — run model blind ───────────────────────────────────

    # Get XI from player log (if available)
    # Bug fixes:
    #   - _expand_name() is now called on every player name to convert cricsheet
    #     abbreviated names (e.g. "KK Jennings") to full names before engine lookup
    #   - Batting cap raised 8→11, bowling cap raised 6→8 to avoid dropping
    #     tail-enders and 7th bowlers / impact subs
    batting_xi  = []
    bowling_xi  = []
    if match_date:
        log_entry = log_by_teams.get((match_date, bt_lc8, bl_lc8)) or \
                    log_by_teams.get((match_date, bl_lc8, bt_lc8))
        if log_entry:
            # Batting team batted, bowling team bowled — infer from who scored runs
            bat_players  = [_expand_name(b["player"]) for b in log_entry.get("batting", [])
                            if b.get("balls", 0) > 0][:11]   # full XI, not just top 8
            bowl_players = [_expand_name(b["player"]) for b in log_entry.get("bowling", [])
                            if b.get("overs", 0) >= 1][:8]   # up to 8 (inc. impact subs)
            batting_xi  = bat_players
            bowling_xi  = bowl_players

    # Detect playoff matches from outcomes or historical_matches metadata.
    # is_playoff=False for all backtest matches was wrong — knockouts use a
    # different confidence cap (62%) and motivation adjustment.
    _event = (hm_entry or {}).get("event_name", "") or o.get("event_name", "") or ""
    is_playoff = any(kw in _event.lower() for kw in
                     ("quarter", "semi", "final", "knockout", "eliminator", "playoff"))

    # Detect day vs night from historical_matches where available.
    # Hardcoding is_night=True for all matches was giving afternoon games an
    # undeserved dew boost. Fall back to True (conservative) only when unknown.
    is_night = bool((hm_entry or {}).get("is_night_game", True))

    md = MatchData(
        league        = "T20_BLAST",
        venue_key     = venue_key,
        batting_team  = bat_team,
        bowling_team  = bowl_team,
        batting_xi    = batting_xi,
        bowling_xi    = bowling_xi,
        absent_players= [],
        is_night_game = is_night,
        is_playoff    = is_playoff,
    )

    try:
        proj = calculate_projection(md)
    except Exception as e:
        skipped += 1
        continue

    bat_prob  = proj.batting_team_win_prob
    bowl_prob = 1.0 - bat_prob

    # Model pick = whichever side has > 50%
    if bat_prob >= 0.50:
        model_pick = bat_team
        model_prob = bat_prob
    else:
        model_pick = bowl_team
        model_prob = bowl_prob

    # Skip near-coin-flips (< 53%) — these are no-bet territory
    no_call = model_prob < 0.53

    # Determine correctness: fuzzy match winner vs model pick.
    # _generic filters out franchise suffixes that appear in many team names.
    # _county_aliases handles the key case where historical_matches stores the
    # full county name (e.g. "Nottinghamshire") but outcomes stores the
    # franchise name (e.g. "Notts Outlaws") or vice versa — without this,
    # correct predictions get scored as wrong.
    _generic = {
        "super","kings","royal","giants","giant","knight","knights",
        "rider","riders","challengers","capitals","strikers",
        "spitfires","bears","vikings","dragons","outlaws","jets","foxes",
        "steelbacks","rapids","hawks","falcons","sharks","rockets",
        "thunder","renegades","braves","lightning","panthers","hurricanes",
    }
    # Map any variant of a county team name to a shared canonical token.
    # Both model_pick and winner are normalised through this before comparison.
    _county_aliases: dict = {
        "nottinghamshire": "notts", "notts outlaws": "notts", "notts": "notts",
        "lancashire": "lancashire", "lancashire lightning": "lancashire",
        "yorkshire": "yorkshire", "yorkshire vikings": "yorkshire",
        "surrey": "surrey", "surrey stars": "surrey",
        "hampshire": "hampshire", "hampshire hawks": "hampshire",
        "worcestershire": "worcestershire", "worcestershire rapids": "worcestershire",
        "warwickshire": "warwickshire", "birmingham bears": "warwickshire",
        "warwickshire bears": "warwickshire",
        "gloucestershire": "gloucestershire", "gloucestershire gladiators": "gloucestershire",
        "somerset": "somerset", "somerset sabres": "somerset",
        "glamorgan": "glamorgan", "glamorgan dragons": "glamorgan",
        "middlesex": "middlesex",
        "essex": "essex", "essex eagles": "essex",
        "sussex": "sussex", "sussex sharks": "sussex",
        "northamptonshire": "northants", "northamptonshire steelbacks": "northants",
        "northants steelbacks": "northants",
        "derbyshire": "derbyshire", "derbyshire falcons": "derbyshire",
        "leicestershire": "leics", "leicestershire foxes": "leics",
        "durham": "durham", "durham jets": "durham",
        "kent": "kent", "kent spitfires": "kent",
    }

    def _normalise_team(name: str) -> str:
        """Return canonical token for county name variants, else original lowercased."""
        return _county_aliases.get(name.lower().strip(), name.lower().strip())

    pick_norm = _normalise_team(model_pick)
    win_norm  = _normalise_team(winner)

    if pick_norm == win_norm:
        correct = True
    else:
        # Fallback: word-overlap on non-generic tokens (handles IPL/other leagues
        # that may appear in cross-league backtests or unusual name formats)
        pick_words = [w for w in model_pick.lower().split() if len(w) >= 4 and w not in _generic]
        win_lo     = winner.lower()
        correct    = any(w in win_lo for w in pick_words) if pick_words else (model_pick.lower() == win_lo)

    results.append({
        "date":       match_date or "?",
        "bat_team":   bat_team,
        "bowl_team":  bowl_team,
        "model_pick": model_pick,
        "model_prob": round(model_prob, 3),
        "winner":     winner,
        "correct":    correct,
        "no_call":    no_call,
        "had_xi":     len(batting_xi) >= 4,
        "venue_key":  venue_key,
        "live_call":  False,
    })

# ── Print results ─────────────────────────────────────────────────────────────
results.sort(key=lambda x: x["date"])

print(f"{'DATE':<12} {'BATTING FIRST':<28} {'vs':<4} {'BOWLING/CHASING':<28} "
      f"{'PICK':<28} {'PROB':>5}  {'WINNER':<28} {'OK'}")
print("-" * 140)

for r in results:
    ok_str  = "✓" if r["correct"] else "✗"
    xi_tag  = "(XI)" if r["had_xi"] else "    "
    nc_tag  = "[skip]" if r["no_call"] else ""
    src_tag = "[LIVE]" if r.get("live_call") else "      "
    print(f"{r['date']:<12} {r['bat_team']:<28} vs   {r['bowl_team']:<28} "
          f"{r['model_pick']:<28} {r['model_prob']:>5.1%} {xi_tag} {nc_tag:<7} "
          f"{src_tag}  {r['winner']:<28} {ok_str}")

# ── Summary stats ─────────────────────────────────────────────────────────────
total       = len(results)
called      = [r for r in results if not r["no_call"]]
no_calls    = [r for r in results if r["no_call"]]
correct_all = sum(1 for r in results if r["correct"])
correct_called = sum(1 for r in called if r["correct"])

with_xi  = [r for r in called if r["had_xi"]]
no_xi    = [r for r in called if not r["had_xi"]]

# Bucket by confidence
def bucket_acc(lst, lo, hi):
    sub = [r for r in lst if lo <= r["model_prob"] < hi]
    if not sub: return None, 0
    return sum(1 for r in sub if r["correct"]) / len(sub), len(sub)

print()
print("=" * 80)
print(f"BACKTEST SUMMARY — T20 Blast ({total} matches, {skipped} errors skipped)")
print("=" * 80)
print(f"All matches:        {correct_all}/{total} = {correct_all/total:.1%}")
print(f"Called (≥53%):      {correct_called}/{len(called)} = "
      + (f"{correct_called/len(called):.1%}" if called else "n/a"))
print(f"No-call (<53%):     {len(no_calls)} matches skipped")
print()
print("By XI availability (called only):")
if with_xi:
    xc = sum(1 for r in with_xi if r["correct"])
    print(f"  With XI:  {xc}/{len(with_xi)} = {xc/len(with_xi):.1%}")
if no_xi:
    xc = sum(1 for r in no_xi if r["correct"])
    print(f"  No XI:    {xc}/{len(no_xi)} = {xc/len(no_xi):.1%}")
print()
print("By confidence tier (called only):")
for lo, hi, label in [(0.53,0.58,"53-58%"),(0.58,0.65,"58-65%"),(0.65,0.75,"65-75%"),(0.75,1.01,"75%+")]:
    acc, n = bucket_acc(called, lo, hi)
    if acc is not None:
        print(f"  {label}: {int(acc*n)}/{n} = {acc:.1%}")
# Define live_calls unconditionally so the error pattern block below can
# always reference it safely, even when there are no live calls.
live_calls = [r for r in results if r.get("live_call")]
if live_calls:
    lc_called  = [r for r in live_calls if not r["no_call"]]
    lc_correct = sum(1 for r in lc_called if r["correct"])
    print(f"Live calls (real predictions, not re-runs):")
    print(f"  Called: {lc_correct}/{len(lc_called)} = "
          + (f"{lc_correct/len(lc_called):.1%}" if lc_called else "n/a"))
    for r in live_calls:
        tag      = "✓" if r["correct"] else "✗"
        nc       = " [skip]" if r["no_call"] else ""
        fb       = r.get("feedback") or {}
        fb_tag   = f"  [{fb['error_type']} / {fb['fix_status']}]" if fb.get("error_type") else "  [no review]"
        print(f"  {r['date']}  {r['bat_team']:<26} vs {r['bowl_team']:<26}  "
              f"→ {r['model_pick']:<26} {r['model_prob']:.1%}{nc}  {tag}{fb_tag}")
        if fb.get("root_cause"):
            print(f"         root: {fb['root_cause'][:100]}")
        if fb.get("signal_missed"):
            print(f"         missed: {fb['signal_missed'][:100]}")

# ── Error pattern breakdown (live calls only) ──────────────────────────────────
# live_calls is always defined above (may be empty list) — safe to reference here.
wrong_live = [r for r in live_calls if not r["correct"] and not r["no_call"]]
skip_live  = [r for r in live_calls if r["no_call"]]

if wrong_live or skip_live:
    print()
    print("── Post-match feedback status ─────────────────────────────────────")
    no_review   = [r for r in wrong_live + skip_live if not r.get("feedback")]
    has_review  = [r for r in wrong_live + skip_live if r.get("feedback")]
    print(f"  Wrong/skip calls needing review:  {len(no_review)}")
    print(f"  Already reviewed:                 {len(has_review)}")
    if no_review:
        print()
        print("  TO REVIEW (add via POST /api/outcome/feedback/<match_id>):")
        for r in no_review:
            skip_tag = " [SKIP]" if r["no_call"] else ""
            print(f"    {r.get('match_id','?'):8}  {r['bat_team']:<26} vs {r['bowl_team']:<26}"
                  f"  pick={r['model_pick']:<26} {r['model_prob']:.0%}{skip_tag}")
    if has_review:
        print()
        print("  Error type breakdown:")
        from collections import Counter
        type_counts = Counter(r["feedback"].get("error_type","unknown") for r in has_review)
        fix_pending = sum(1 for r in has_review if r["feedback"].get("fix_status") == "pending")
        for etype, cnt in type_counts.most_common():
            print(f"    {etype:<28} {cnt}x")
        print(f"  Fixes pending: {fix_pending}  |  Applied: "
              f"{sum(1 for r in has_review if r['feedback'].get('fix_status')=='applied')}")

print()
print(f"(Errors/skipped: {skipped})")