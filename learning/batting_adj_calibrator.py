"""
Batting Adj Calibrator — auto-proposes batting_adj and batting_sr_trigger updates.

Reads player_match_log.json, computes each player's real SR distribution, and
compares against their current batting_adj / batting_sr_trigger in players.py.

Output is a ranked table of proposed changes — human approval required before
anything is applied. Nothing in players.py is modified automatically.

Usage:
    python3 -m learning.batting_adj_calibrator
    python3 -m learning.batting_adj_calibrator --min-innings 3  # lower threshold
    python3 -m learning.batting_adj_calibrator --league IPL     # filter by league
"""
import json
import statistics
from pathlib import Path
from typing import Optional

_ROOT = Path(__file__).parent.parent
_LOG_PATH = _ROOT / "database" / "player_match_log.json"

MIN_INNINGS = 5       # minimum innings to make a recommendation
SR_TRIGGER_PERCENTILE = 65  # player fires when SR is at their 65th percentile+


def _load_log() -> dict[str, list[dict]]:
    """Returns {player_name: [innings_dict, ...]}."""
    if not _LOG_PATH.exists():
        return {}
    raw = json.loads(_LOG_PATH.read_text())
    matches = raw.get("matches", {})

    per_player: dict[str, list[dict]] = {}
    for match_id, m in matches.items():
        league = m.get("league", "")
        date = m.get("date", "")
        for inning in m.get("batting", []):
            name = inning.get("player", "")
            if not name:
                continue
            per_player.setdefault(name, []).append({
                "sr":     float(inning.get("sr") or 0),
                "runs":   int(inning.get("runs") or 0),
                "balls":  int(inning.get("balls") or 0),
                "out":    bool(inning.get("out", True)),
                "league": league,
                "date":   date,
            })
    return per_player


def _percentile(data: list[float], pct: float) -> float:
    """Returns the pct-th percentile of data (0–100)."""
    if not data:
        return 0.0
    s = sorted(data)
    idx = (pct / 100) * (len(s) - 1)
    lo, hi = int(idx), min(int(idx) + 1, len(s) - 1)
    frac = idx - lo
    return s[lo] + frac * (s[hi] - s[lo])


def analyze_players(
    min_innings: int = MIN_INNINGS,
    league_filter: Optional[str] = None,
) -> list[dict]:
    """
    Returns a list of player analysis dicts, sorted by magnitude of suggested change.
    Only includes players with ≥ min_innings innings and an entry in players.py.
    """
    from data.players import get_player

    per_player = _load_log()
    results = []

    for name, innings_list in per_player.items():
        if league_filter:
            innings_list = [i for i in innings_list if i["league"] == league_filter]
        if len(innings_list) < min_innings:
            continue

        player = get_player(name)
        if not player:
            continue
        if player.batting_adj <= 0 and player.batting_sr_trigger <= 0:
            continue  # bowler / non-batter, skip

        srs = [i["sr"] for i in innings_list if i["balls"] >= 6]  # ignore tiny cameos
        runs = [i["runs"] for i in innings_list]
        if not srs:
            continue

        mean_sr = statistics.mean(srs)
        median_sr = statistics.median(srs)
        mean_runs = statistics.mean(runs)
        suggested_trigger = round(_percentile(srs, SR_TRIGGER_PERCENTILE))

        # Fire rate: fraction of innings where player hit sr_trigger
        current_trigger = player.batting_sr_trigger or 130
        fire_rate = sum(1 for s in srs if s >= current_trigger) / len(srs)

        # Suggested batting_adj:
        # When a player fires (SR ≥ trigger), average their runs contribution.
        fired_runs = [inn["runs"] for inn, sr in zip(innings_list, [i["sr"] for i in innings_list])
                      if sr >= current_trigger and inn["balls"] >= 6]
        # batting_adj represents the "bonus" over expected baseline (~20 runs for a T1).
        # Estimate baseline as non-fired innings average, bonus = fired_avg - non_fired_avg.
        non_fired_runs = [inn["runs"] for inn, sr in zip(innings_list, [i["sr"] for i in innings_list])
                          if sr < current_trigger and inn["balls"] >= 6]
        # batting_adj is team-level bonus runs, not raw individual score.
        # Best we can approximate: difference between fired and non-fired innings,
        # scaled down to plausible batting_adj range (typically 4–25 in players.py).
        _adj_confidence = "low"
        if fired_runs and non_fired_runs and len(fired_runs) >= 3:
            fired_avg = statistics.mean(fired_runs)
            non_fired_avg = statistics.mean(non_fired_runs)
            # Scale factor ~0.4: team bonus ≈ 40% of individual run delta
            bonus = (fired_avg - non_fired_avg) * 0.4
            suggested_adj = max(0, min(25, round(bonus)))
            _adj_confidence = "medium" if len(fired_runs) >= 5 else "low"
        elif fired_runs and len(fired_runs) >= 5:
            # All fired — adj proportional to mean runs above baseline
            baseline = 15 if player.tier in ("T1_EXPLOSIVE", "T1_POWER") else 12
            suggested_adj = max(0, min(25, round((statistics.mean(fired_runs) - baseline) * 0.4)))
            _adj_confidence = "low"
        else:
            suggested_adj = player.batting_adj  # insufficient data

        # Delta from current values
        trigger_delta = suggested_trigger - current_trigger
        adj_delta = suggested_adj - player.batting_adj

        results.append({
            "name":               name,
            "tier":               player.tier,
            "innings":            len(innings_list),
            "mean_sr":            round(mean_sr, 1),
            "median_sr":          round(median_sr, 1),
            "mean_runs":          round(mean_runs, 1),
            "fire_rate":          round(fire_rate, 2),
            "current_trigger":    current_trigger,
            "suggested_trigger":  suggested_trigger,
            "trigger_delta":      trigger_delta,
            "current_adj":        player.batting_adj,
            "suggested_adj":      suggested_adj,
            "adj_delta":          suggested_adj - player.batting_adj,
            "adj_confidence":     _adj_confidence,
            "leagues":            sorted(set(i["league"] for i in innings_list)),
        })

    # Sort by largest absolute change needed
    results.sort(key=lambda x: abs(x["trigger_delta"]) + abs(x["adj_delta"]) * 2, reverse=True)
    return results


def print_report(results: list[dict], top_n: int = 40):
    from datetime import datetime
    print("\n" + "=" * 75)
    print(f"  BATTING ADJ CALIBRATION REPORT — {datetime.now().strftime('%Y-%m-%d')}")
    print(f"  Based on {sum(r['innings'] for r in results)} innings across {len(results)} players")
    print("=" * 75)
    print(f"  {'Player':<24} {'Tier':<14} {'Inn':>4} {'MeanSR':>7} {'FireRt':>7}  "
          f"{'sr_trigger':>18}  {'batting_adj':>20}")
    print("  " + "-" * 80)

    shown = 0
    for r in results:
        if shown >= top_n:
            break
        trigger_str = f"{r['current_trigger']} → {r['suggested_trigger']} ({r['trigger_delta']:+d})"
        adj_str = (f"{r['current_adj']} → {r['suggested_adj']} ({r['adj_delta']:+d})"
                   f" [{r['adj_confidence']}]")

        has_change = abs(r["trigger_delta"]) >= 5 or abs(r["adj_delta"]) >= 3
        if not has_change:
            continue  # skip well-calibrated players

        warn = " ⚠" if abs(r["trigger_delta"]) >= 20 or abs(r["adj_delta"]) >= 6 else ""

        print(f"  {r['name']:<24} {r['tier']:<14} {r['innings']:>4} "
              f"{r['mean_sr']:>7.1f} {r['fire_rate']:>6.0%}  "
              f"{trigger_str:>24}  {adj_str:>26}{warn}")
        shown += 1

    print("=" * 75)
    print("  Notes:")
    print("   • sr_trigger: derived from player's actual 65th-percentile SR — high confidence.")
    print("   • batting_adj: team-level bonus estimate, confidence = medium/low. Treat as indicative.")
    print("   • Apply sr_trigger changes first; validate batting_adj against backtest before committing.")
    print("  To apply: update batting_sr_trigger / batting_adj in data/players.py")
    print("=" * 75)


if __name__ == "__main__":
    import sys

    min_innings = MIN_INNINGS
    league_filter = None
    args = sys.argv[1:]
    if "--min-innings" in args:
        idx = args.index("--min-innings")
        min_innings = int(args[idx + 1])
    if "--league" in args:
        idx = args.index("--league")
        league_filter = args[idx + 1]

    results = analyze_players(min_innings=min_innings, league_filter=league_filter)
    if not results:
        print("No players with sufficient data found.")
    else:
        print_report(results)
