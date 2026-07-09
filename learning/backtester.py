"""
Backtester — runs the projection engine against completed T20 matches
scraped from Cricbuzz and measures accuracy.

Usage:
    python3 -m learning.backtester          # run and print report
    python3 -m learning.backtester --save   # also save to database/backtest.json
"""
import re
import json
import time
import argparse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from datetime import datetime

import requests
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from models.projection_engine import calculate_projection, MatchData
from data.cricket_client import LEAGUE_KEYWORDS, VENUE_KEYWORD_MAP
from data.venues import get_venue

SERVER_URL  = "http://localhost:8000"
CRICBUZZ    = "https://www.cricbuzz.com"
HEADERS     = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}
DB_PATH     = Path(__file__).parent.parent / "database" / "backtest.json"
SEEN_FILE   = Path(__file__).parent.parent / "database" / "seen_matches.json"

TRADEABLE = {"IPL", "PSL", "T20_BLAST", "THE_HUNDRED", "CPL", "ILT20", "SA20", "BBL"}


# ── Helpers ────────────────────────────────────────────────────────────────

def _detect_league(slug: str, series: str) -> str:
    text = (slug + " " + series).lower()
    # Longest keyword first, not dict insertion order — otherwise a short
    # men's-league keyword shadows a longer women's-league keyword that
    # contains it (confirmed real: T20_BLAST's "t20 blast" / "vitality
    # blast" both shadow WTB's longer variants, misclassifying every WTB
    # match as the men's league).
    for kw, league in sorted(
        ((kw, lg) for lg, kws in LEAGUE_KEYWORDS.items() for kw in kws),
        key=lambda pair: len(pair[0]), reverse=True,
    ):
        if kw in text:
            return league
    return "UNKNOWN"


def _detect_venue(title: str, slug: str) -> str:
    text = (title + " " + slug).lower()
    # Longest fragment first, not dict insertion order — otherwise a short,
    # generic fragment shadows a longer, more specific one added later in
    # VENUE_KEYWORD_MAP (confirmed real for WT20WC/WTB's Bristol venue).
    for fragment in sorted(VENUE_KEYWORD_MAP, key=len, reverse=True):
        if fragment in text:
            return VENUE_KEYWORD_MAP[fragment]
    # Fallback: guess from team/series
    if "mullanpur" in text or "punjab" in text:     return "mullanpur"
    if "wankhede" in text or "mumbai" in text:      return "wankhede"
    if "eden" in text or "kolkata" in text:         return "eden_gardens"
    if "chepauk" in text or "chennai" in text:      return "chepauk"
    if "chinnaswamy" in text or "bangalore" in text: return "chinnaswamy"
    if "arun jaitley" in text or "kotla" in text or "delhi" in text: return "feroz_shah_kotla"
    if "hyderabad" in text or "uppal" in text:      return "rajiv_gandhi"
    if "sawai mansingh" in text or "jaipur" in text: return "sawai_mansingh"
    if "ekana" in text or "lucknow" in text:        return "ekana"
    if "narendra modi" in text or "ahmedabad" in text: return "narendra_modi"
    if "karachi" in text:                           return "karachi_nsc"
    if "lahore" in text:                            return "gaddafi"
    if "rawalpindi" in text:                        return "rawalpindi"
    if "multan" in text:                            return "multan"
    if "edgbaston" in text or "birmingham" in text: return "edgbaston"
    if "headingley" in text or "leeds" in text:     return "headingley"
    if "wanderers" in text or "johannesburg" in text: return "wanderers"
    if "newlands" in text or "cape town" in text:   return "newlands"
    if "kingsmead" in text or "durban" in text:     return "kingsmead"
    if "centurion" in text or "supersport" in text: return "supersport_centurion"
    return "unknown"


def _is_night_game(slug: str, series: str) -> bool:
    text = (slug + series).lower()
    return any(x in text for x in ["ipl", "psl", "ilt20", "sa20", "bbl"])


def record_match(match_id: str, slug: str, title: str, league: str):
    """Called by live_trader to register a match ID for future backtesting."""
    SEEN_FILE.parent.mkdir(exist_ok=True)
    seen = _load_seen()
    if match_id not in seen:
        seen[match_id] = {"slug": slug, "title": title, "league": league,
                          "seen_at": datetime.now().isoformat()}
        with open(SEEN_FILE, "w") as f:
            json.dump(seen, f, indent=2)


def _load_seen() -> dict:
    if SEEN_FILE.exists():
        try:
            return json.loads(SEEN_FILE.read_text())
        except Exception:
            pass
    return {}


def _fetch_recent_matches() -> list:
    """Get matches: combine local cricket server + accumulated seen_matches.json."""
    matches = []
    seen_ids = set()

    # From local server
    try:
        r = requests.get(f"{SERVER_URL}/v1/matches/recent", timeout=5)
        data = r.json()
        for m in data.get("data", {}).get("matches", []):
            mid = m.get("id", "")
            if mid and mid not in seen_ids:
                seen_ids.add(mid)
                matches.append(m)
    except Exception:
        pass

    # Also scrape the live-scores page for any extra matches in the ticker
    try:
        r = requests.get(f"{CRICBUZZ}/cricket-match/live-scores", headers=HEADERS, timeout=8)
        pattern = r'title="([^"]+)"\s[^>]*href="/live-cricket-scores/(\d+)/([^"]+)"'
        for full_title, mid, slug in re.findall(pattern, r.text):
            if mid not in seen_ids:
                seen_ids.add(mid)
                parts = full_title.split(', ')
                matches.append({
                    "id": mid, "title": parts[0], "slug": slug,
                    "matchDesc": parts[1].split(' - ')[0] if len(parts) > 1 else "",
                    "seriesName": _detect_league(slug, ""),
                    "status": full_title.split(' - ')[-1] if ' - ' in full_title else "",
                })
    except Exception:
        pass

    # From accumulated seen_matches.json
    for mid, info in _load_seen().items():
        if mid not in seen_ids:
            seen_ids.add(mid)
            matches.append({
                "id": mid,
                "title": info.get("title", ""),
                "slug": info.get("slug", ""),
                "seriesName": info.get("league", ""),
                "matchDesc": "",
                "status": "completed",
            })

    return matches


def _scrape_first_innings(match_id: str, slug: str) -> Optional[dict]:
    """
    Scrape the Cricbuzz match page and extract first + second innings scores.
    Tries title-linked team names first, falls back to raw score extraction.
    Only returns results for completed matches with at least one full innings.
    """
    try:
        url = f"{CRICBUZZ}/live-cricket-scores/{match_id}/{slug}"
        r = requests.get(url, headers=HEADERS, timeout=8)
        html = r.text

        # Skip matches that aren't finished or don't have a full first innings
        result_texts = re.findall(r'((?:won|tied)[^<]{3,80})', html)
        has_result = bool(result_texts)
        innings_break = "Innings Break" in html or "innings break" in html.lower()

        if not has_result and not innings_break:
            return None  # match not yet at end of first innings

        result = result_texts[0] if result_texts else "Innings Break"

        # Extract scores — look for patterns like "228/4" "229/6"
        # Collect all unique reasonable T20 scores (80–280 range)
        all_scores = re.findall(r'(\d{2,3})/(\d{1})\b', html)
        valid_runs = sorted(
            set(int(runs) for runs, w in all_scores if 80 <= int(runs) <= 280),
            reverse=True,
        )
        if not valid_runs:
            return None

        # Take the two highest unique scores — these are most likely the two innings
        # totals (intermediate scores like "100/3 after 12 overs" are lower than
        # the final totals in most cases).
        top2 = valid_runs[:2]

        # Determine first innings using result type + score gap heuristic:
        #
        #   "won by X runs"  → batting-first team won → first innings = HIGHER score
        #
        #   "won by X wkts" → chasing team won:
        #       • Normal chase: scores differ by ≤ 15 (e.g. 192 chased 191)
        #                       → first innings = LOWER of top 2
        #       • D/L or rain: scores differ by > 15 (e.g. Somerset 160, Hants 108)
        #                       → first innings = HIGHER of top 2 (the full innings)
        #
        # This handles both normal chases and rain-affected matches.
        result_lower = result.lower()
        by_runs = "run" in result_lower and "wicket" not in result_lower and "wkt" not in result_lower
        by_wkts = "wicket" in result_lower or "wkt" in result_lower

        if len(top2) == 2:
            gap = top2[0] - top2[1]
            if by_runs:
                first_innings = top2[0]                      # higher score always first innings
            elif by_wkts:
                if gap <= 15:
                    first_innings = top2[1]                  # normal chase: lower score defended
                else:
                    first_innings = top2[0]                  # D/L: higher score is full 1st innings
            else:
                first_innings = top2[0]                      # innings break — use higher
        else:
            first_innings = top2[0]

        # Try to extract team names from the page title area
        team_names = re.findall(r'([A-Z][a-z]+(?: [A-Z][a-z]+){0,3}) vs ([A-Z][a-z]+(?: [A-Z][a-z]+){0,3})', html)

        if team_names:
            team_a = team_names[0][0].strip()
            team_b = team_names[0][1].strip()

            # Find the winning team: look for "TeamName won by" in raw HTML.
            # We use the FIRST match — Cricbuzz renders the current match result
            # prominently at the top of the page; other match results appear later
            # in embedded JSON blobs, so the first hit is reliably the current match.
            winning_team_match = re.findall(r'([A-Z][a-z]+(?: [A-Z][a-z]+){0,3}) won by', html)
            winning_team = winning_team_match[0].strip() if winning_team_match else None

            def _names_match(a: str, b: str) -> bool:
                a, b = a.lower().strip(), b.lower().strip()
                return a == b or a in b or b in a

            if by_wkts and winning_team:
                # Winning team chased (batted SECOND) → batting-first = the other team
                if _names_match(winning_team, team_a):
                    batting_team, bowling_team = team_b, team_a
                else:
                    batting_team, bowling_team = team_a, team_b
            elif by_runs and winning_team:
                # Winning team set the target (batted FIRST)
                if _names_match(winning_team, team_a):
                    batting_team, bowling_team = team_a, team_b
                else:
                    batting_team, bowling_team = team_b, team_a
            else:
                # Innings break or unknown result — default to HTML/slug order
                batting_team, bowling_team = team_a, team_b
        else:
            batting_team = slug.split('-vs-')[0].replace('-', ' ').title()
            bowling_team = slug.split('-vs-')[1].replace('-', ' ').title() if '-vs-' in slug else "?"

        venue_match = re.findall(r'at ([A-Z][a-zA-Z ]{4,40}),', html)
        venue_hint = venue_match[0] if venue_match else ""

        return {
            "batting_team": batting_team.strip(),
            "bowling_team": bowling_team.strip(),
            "first_innings": first_innings,
            "second_innings": top2[1] if len(top2) > 1 else 0,
            "result": result,
            "venue_hint": venue_hint,
        }
    except Exception:
        return None


@dataclass
class BacktestResult:
    match_id: str
    title: str
    league: str
    venue_key: str
    batting_team: str
    actual_score: int
    proj_low: int
    proj_mid: int
    proj_high: int
    error: int          # actual - proj_mid
    abs_error: int      # |error|
    in_range: bool      # actual within [low, high]
    result: str
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


# ── Core backtest ──────────────────────────────────────────────────────────

def run_backtest(max_matches: int = 500, years: int = 3,
                 leagues: list | None = None, verbose: bool = True) -> list[BacktestResult]:
    """
    Run backtest against historical cricsheet data.
    Downloads data automatically if not cached.
    Falls back to live Cricbuzz scraping if no historical data available.
    """
    from learning.historical_loader import load_cached, download_all, OUTPUT

    if verbose:
        print("\n  ═══════════════════════════════════════════════════")
        print("  BALLERS ANALYTICS — BACKTEST ENGINE")
        print("  ═══════════════════════════════════════════════════\n")

    # Load or download historical data
    historical = load_cached()

    if not historical:
        if verbose:
            print("  No cached data — downloading from cricsheet.org...")
        historical = download_all(years=years, leagues=leagues)

    if not historical:
        if verbose:
            print("  ✗ No historical data available — falling back to live scraping")
        return _run_live_backtest(max_matches, verbose)

    # Filter by leagues if specified, and limit count
    if leagues:
        historical = [m for m in historical if m["league"] in leagues]

    candidates = historical[:max_matches]

    if verbose:
        by_league = {}
        for m in candidates:
            by_league[m["league"]] = by_league.get(m["league"], 0) + 1
        print(f"  Testing {len(candidates)} matches from cricsheet:")
        for lg, cnt in sorted(by_league.items()):
            print(f"    {lg:<15} {cnt} matches")
        print()

    results = []
    for i, m in enumerate(candidates):
        league    = m["league"]
        venue_key = m["venue_key"]
        actual    = m["first_innings"]
        date      = m["date"]

        md = MatchData(
            league=league,
            venue_key=venue_key,
            batting_team=m["batting_team"],
            bowling_team=m["bowling_team"],
            batting_xi=[], bowling_xi=[], absent_players=[],
            is_night_game=m.get("is_night_game", True),
            powerplay_runs=m.get("pp_runs", 0),
            powerplay_wickets=m.get("pp_wickets", 0),
            middle_runs=m.get("middle_runs", 0),
            middle_wickets=m.get("middle_wickets", 0),
            # Neutral weather for backtesting — do NOT fetch today's live weather for
            # historical matches (today's cloud cover would corrupt all historical projections).
            weather_cloud_cover=0.30,
        )

        try:
            proj = calculate_projection(md)
            err  = actual - proj.midpoint
            res  = BacktestResult(
                match_id=m["match_id"],
                title=f"{m['batting_team']} vs {m['bowling_team']} ({date})",
                league=league,
                venue_key=venue_key,
                batting_team=m["batting_team"],
                actual_score=actual,
                proj_low=proj.low,
                proj_mid=proj.midpoint,
                proj_high=proj.high,
                error=err,
                abs_error=abs(err),
                in_range=proj.low <= actual <= proj.high,
                result="",
            )
            results.append(res)
        except Exception:
            continue

        if verbose and (i + 1) % 50 == 0:
            done = len(results)
            in_r = sum(1 for r in results if r.in_range)
            mae  = sum(r.abs_error for r in results) / done if done else 0
            print(f"  Progress: {i+1}/{len(candidates)} | "
                  f"In-range: {in_r/done*100:.0f}% | MAE: {mae:.1f}")

    return results


def _run_live_backtest(max_matches: int, verbose: bool) -> list[BacktestResult]:
    """Fallback: scrape recent matches from Cricbuzz live server."""
    recent = _fetch_recent_matches()
    if not recent:
        if verbose:
            print("  ✗ No matches available from Cricbuzz server either.")
        return []

    candidates = []
    for m in recent:
        slug   = m.get("slug", "")
        series = m.get("seriesName", "")
        league = _detect_league(slug, series)
        is_t20 = (league in TRADEABLE or
                  any(x in slug.lower() for x in ["t20","ipl","psl","blast","hundred","bbl"]))
        if is_t20:
            m["_league"] = league if league != "UNKNOWN" else "T20"
            candidates.append(m)

    results = []
    for m in candidates[:max_matches]:
        match_id = m.get("id", "")
        slug     = m.get("slug", "")
        title    = m.get("title", "")
        league   = m.get("_league", "UNKNOWN")
        innings  = _scrape_first_innings(match_id, slug)
        if not innings or not innings.get("first_innings"):
            time.sleep(0.3)
            continue
        actual    = innings["first_innings"]
        venue_key = _detect_venue(title, slug)
        md = MatchData(league=league, venue_key=venue_key,
                       batting_team=innings.get("batting_team",""),
                       bowling_team=innings.get("bowling_team",""),
                       batting_xi=[], bowling_xi=[], absent_players=[],
                       is_night_game=_is_night_game(slug, m.get("seriesName","")),
                       weather_cloud_cover=0.30)
        try:
            proj = calculate_projection(md)
            err  = actual - proj.midpoint
            results.append(BacktestResult(
                match_id=match_id, title=title, league=league, venue_key=venue_key,
                batting_team=innings.get("batting_team","?"), actual_score=actual,
                proj_low=proj.low, proj_mid=proj.midpoint, proj_high=proj.high,
                error=err, abs_error=abs(err),
                in_range=proj.low <= actual <= proj.high, result=""))
        except Exception:
            pass
        time.sleep(0.3)
    return results


# ── Reporting ──────────────────────────────────────────────────────────────

def summarise(results: list[BacktestResult]) -> dict:
    if not results:
        return {}
    n = len(results)
    in_range   = sum(1 for r in results if r.in_range)
    mae        = sum(r.abs_error for r in results) / n
    bias       = sum(r.error for r in results) / n
    over_count = sum(1 for r in results if r.error > 0)

    # Accuracy bands
    def _band(threshold):
        return round(sum(1 for r in results if r.abs_error <= threshold) / n * 100, 1)

    by_league: dict = {}
    for r in results:
        by_league.setdefault(r.league, []).append(r)

    league_stats = {}
    for lg, lg_results in by_league.items():
        lg_n = len(lg_results)
        lg_mae = sum(r.abs_error for r in lg_results) / lg_n
        lg_bias = sum(r.error for r in lg_results) / lg_n
        lg_in_range = sum(1 for r in lg_results if r.in_range)
        league_stats[lg] = {
            "count": lg_n,
            "mae": round(lg_mae, 1),
            "bias": round(lg_bias, 1),
            "in_range_pct": round(lg_in_range / lg_n * 100, 1),
            "in_range_20_pct": round(sum(1 for r in lg_results if r.abs_error <= 20) / lg_n * 100, 1),
        }

    # Venue breakdown (top 15 by count)
    by_venue: dict = {}
    for r in results:
        by_venue.setdefault(r.venue_key, []).append(r)
    venue_stats = {}
    for v, vr in sorted(by_venue.items(), key=lambda x: -len(x[1]))[:15]:
        vn = len(vr)
        venue_stats[v] = {
            "count": vn,
            "mae": round(sum(r.abs_error for r in vr) / vn, 1),
            "bias": round(sum(r.error for r in vr) / vn, 1),
        }

    # Phase avg breakdown across all results (informational)
    phase_avgs = {}
    try:
        from learning.historical_loader import load_cached
        historical = load_cached()
        if historical:
            from collections import defaultdict
            lg_phases: dict = defaultdict(lambda: {"pp": [], "mid": [], "death": []})
            for m in historical:
                if m.get("pp_runs", 0) > 0:
                    lg_phases[m["league"]]["pp"].append(m["pp_runs"])
                    lg_phases[m["league"]]["mid"].append(m.get("middle_runs", 0))
                    lg_phases[m["league"]]["death"].append(m.get("death_runs", 0))
            for lg, d in lg_phases.items():
                if d["pp"]:
                    phase_avgs[lg] = {
                        "pp":    round(sum(d["pp"]) / len(d["pp"]), 1),
                        "mid":   round(sum(d["mid"]) / len(d["mid"]), 1),
                        "death": round(sum(d["death"]) / len(d["death"]), 1),
                        "n":     len(d["pp"]),
                    }
    except Exception:
        pass

    # Projection calibration error: for each proj_mid bucket (±20-run bands)
    # measure what fraction of actual scores fell within the band.
    # A well-calibrated engine has consistent in-range% across all buckets.
    calib_buckets = []
    bucket_width  = 20
    bucket_groups: dict = {}
    for r in results:
        lo = (r.proj_mid // bucket_width) * bucket_width
        bucket_groups.setdefault(lo, []).append(r)
    for lo, bk in sorted(bucket_groups.items()):
        bk_n = len(bk)
        bk_in = sum(1 for r in bk if r.in_range)
        calib_buckets.append({
            "range": f"{lo}–{lo + bucket_width}",
            "n": bk_n,
            "in_range_pct": round(bk_in / bk_n * 100, 1),
        })

    # Mean absolute calibration error: std dev of per-bucket in_range_pct
    # around the overall in_range_pct (how consistent is the band coverage?).
    if len(calib_buckets) > 1:
        overall_ir = round(in_range / n * 100, 1)
        calib_std  = round(
            (sum((b["in_range_pct"] - overall_ir) ** 2
                 for b in calib_buckets) / len(calib_buckets)) ** 0.5,
            1,
        )
    else:
        calib_std = 0.0

    return {
        "total": n,
        "in_range_pct": round(in_range / n * 100, 1),
        "in_range_5_pct":  _band(5),
        "in_range_10_pct": _band(10),
        "in_range_15_pct": _band(15),
        "in_range_20_pct": _band(20),
        "in_range_25_pct": _band(25),
        "in_range_30_pct": _band(30),
        "mae": round(mae, 1),
        "bias": round(bias, 1),
        "over_pct": round(over_count / n * 100, 1),
        "calibration_buckets": calib_buckets,
        "calibration_std": calib_std,
        "league_mae": {lg: v["mae"] for lg, v in league_stats.items()},
        "by_league": league_stats,
        "by_venue": venue_stats,
        "phase_avgs": phase_avgs,
    }


def print_report(results: list[BacktestResult]):
    s = summarise(results)
    if not s:
        print("\n  No results to report.\n")
        return
    print("\n  ═══════════════════════════════════════════════════")
    print("  BACKTEST SUMMARY")
    print("  ═══════════════════════════════════════════════════")
    print(f"  Matches tested : {s['total']}")
    print(f"  In range       : {s['in_range_pct']}%  (actual score within proj band)")
    print(f"  MAE            : {s['mae']} runs  (mean absolute error vs proj_mid)")
    print(f"  Bias           : {s['bias']:+.1f} runs  (+ = model underestimates)")
    print(f"  Over projection: {s['over_pct']}%  of matches")
    print()
    if s.get("league_mae"):
        print("  MAE by league:")
        for lg, mae in sorted(s["league_mae"].items(), key=lambda x: x[1]):
            print(f"    {lg:<15} {mae:.1f} runs")
    print()

    print(f"  {'Title':<45} {'League':<10} {'Actual':>6} {'Proj':>12} {'Error':>7} {'Range'}")
    print("  " + "─" * 85)
    for r in sorted(results, key=lambda x: x.abs_error):
        rang = "✓" if r.in_range else " "
        proj_str = f"{r.proj_low}–{r.proj_high}"
        print(f"  {r.title[:44]:<45} {r.league:<10} {r.actual_score:>6} "
              f"{proj_str:>12} {r.error:>+7}  {rang}")
    print()


def save_results(results: list[BacktestResult]):
    DB_PATH.parent.mkdir(exist_ok=True)
    data = {
        "generated": datetime.now().isoformat(),
        "summary": summarise(results),
        "results": [vars(r) for r in results],
    }
    with open(DB_PATH, "w") as f:
        json.dump(data, f, indent=2)
    print(f"  Saved to {DB_PATH}")


# ── Entry point ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--save", action="store_true", help="Save results to database/backtest.json")
    parser.add_argument("--max", type=int, default=30, help="Max matches to test")
    args = parser.parse_args()

    results = run_backtest(max_matches=args.max)
    print_report(results)
    if args.save:
        save_results(results)
