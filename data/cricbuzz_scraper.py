"""
Direct Cricbuzz scraper.
Primary data source: Cricbuzz's over-by-over JSON API
  GET /api/mcenter/over-by-over/{matchId}/{inningsId}
  Returns structured per-over data with ovrSummary, cumulative score, batter/bowler info.
  Clean JSON — no HTML parsing needed for phase stats or ball-by-ball.

Fallback: parse Next.js-embedded JSON from the live-scores HTML page for current
batter/bowler stats and live scorecard when the over-by-over API hasn't updated yet.
"""
import json
import re
import ssl
import time
import urllib.request
from typing import Optional

from config import LEAGUE_REGISTRY

HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}
BASE = "https://www.cricbuzz.com"
TIMEOUT = 8

_ssl_ctx = ssl.create_default_context()
_ssl_ctx.check_hostname = False
_ssl_ctx.verify_mode = ssl.CERT_NONE

# Score cache: match_id → {"data": dict, "ts": float}, plus 3 companion
# keys per match_id (mini_ts_, pp_runs_confirmed_, pp_wkts_confirmed_) that
# don't carry their own timestamp — see _sweep_stale_score_cache.
_score_cache: dict = {}
_SCORE_TTL_LIVE = 4     # 4s during live play — near per-ball
_SCORE_TTL_IDLE = 30    # 30s for preview/completed matches

_SWEEP_INTERVAL = 300    # only scan the whole dict every 5 min, not every call
_STALE_AFTER    = 3600   # 1h with no poll = the scraper has moved on from this match
_last_sweep: dict = {"ts": 0.0}


def _sweep_stale_score_cache() -> None:
    """_score_cache is a plain module-level dict with no eviction — every
    match_id this process has ever polled leaves 4 keys behind forever
    (mini_, mini_ts_, pp_runs_confirmed_, pp_wkts_confirmed_), a slow leak
    over a long-running background worker. Piggyback eviction on the main
    "mini_{id}" entry's own "ts" (set on every call) since the 3 companion
    keys don't have a timestamp of their own to check.
    """
    now = time.time()
    if now - _last_sweep["ts"] < _SWEEP_INTERVAL:
        return
    _last_sweep["ts"] = now
    # get_miniscore runs behind a 10-worker ThreadPoolExecutor (see
    # dashboard/app.py's per-match polling) with Flask itself threaded=True,
    # so another thread can insert a brand-new match_id key into
    # _score_cache while this one is scanning it. .copy() is a single
    # GIL-held C-level bulk-table copy with no Python-level iterator
    # protocol involved at all (unlike list(d.items()), which still calls
    # the dict view's __next__ once per item and was found, on closer
    # review, to not actually guarantee what its own comment claimed) — so
    # every scan below reads an independent snapshot, immune by
    # construction to concurrent mutation of the live _score_cache.
    # The TOCTOU on _last_sweep above (two threads can both pass the
    # interval check before either writes it) can still let two sweeps run
    # concurrently — harmless as long as every deletion below is
    # idempotent (.pop(key, None), never bare `del`), so a second sweep
    # re-deleting an already-gone key is a silent no-op, not a KeyError.
    _snapshot = _score_cache.copy()
    stale_ids = [
        key[len("mini_"):] for key, val in _snapshot.items()
        if key.startswith("mini_") and not key.startswith("mini_ts_")
        and isinstance(val, dict) and now - val.get("ts", now) > _STALE_AFTER
    ]
    for mid in stale_ids:
        _score_cache.pop(f"mini_{mid}", None)
        _score_cache.pop(f"mini_ts_{mid}", None)
        # pp_*_confirmed_ keys carry a trailing _{innings_id} this function
        # doesn't know here, so match by prefix — but require the char right
        # after mid to be "_" (or nothing), not a bare startswith: match_id
        # "123" is a startswith-prefix of a DIFFERENT match's "1234_1" key,
        # which would silently evict a still-live match's cache.
        for prefix in ("pp_runs_confirmed_", "pp_wkts_confirmed_"):
            base = f"{prefix}{mid}"
            for key in [k for k in _snapshot
                        if k == base or k.startswith(base + "_")]:
                _score_cache.pop(key, None)

# Manual one-off corrections for matches where Cricbuzz's own ppData snapshot
# was confirmed wrong and the live powerplay window has already passed, so
# the normal self-correcting cache (see get_miniscore) never got a chance to
# capture the real number. Edit database/pp_manual_overrides.json directly —
# no restart needed beyond the next call (re-read each time, file is tiny).
_PP_OVERRIDES_PATH = __import__("pathlib").Path(__file__).parent.parent / "database" / "pp_manual_overrides.json"


def _load_pp_overrides() -> dict:
    try:
        return json.loads(_PP_OVERRIDES_PATH.read_text())
    except Exception:
        return {}

# Over-by-over cache: (match_id, innings_id) → {"data": list, "ts": float}
_obо_cache: dict = {}
_OBO_TTL = 8    # refresh every 8s during live play

# Ball accumulator: persists ALL balls seen across fetches per match
# match_id → {"balls": {over_key: ball_dict}, "pp_runs": int, "mid_runs": int,
#              "pp_wkts": int, "mid_wkts": int, "last_ball": str}
_ball_acc: dict = {}


# ── Over-by-over API ──────────────────────────────────────────────────────────

def _parse_ovr_summary(ovrSummary: str, over_num: int) -> list[dict]:
    """
    Parse Cricbuzz ovrSummary string into a list of ball dicts.
    Format: "1 4 1 1 1 1 " — space-separated. Special tokens:
      W  = wicket, L1/L2 = leg bye, b1 = bye, wd = wide, nb = no ball
    Returns balls in delivery order (ball 1 first).
    """
    balls = []
    tokens = [t for t in ovrSummary.strip().split(" ") if t]
    for i, tok in enumerate(tokens):
        tok_lo = tok.lower()
        is_wicket = tok_lo == "w"
        is_wide   = tok_lo in ("wd", "wide")
        is_noball = tok_lo.startswith("nb")
        # Extract run value: numeric prefix or suffix
        run_match = re.search(r'\d+', tok)
        runs = int(run_match.group()) if run_match else 0
        balls.append({
            "over":      f"{over_num}.{i + 1}",
            "runs":      runs,
            "wicket":    is_wicket,
            "wide":      is_wide,
            "no_ball":   is_noball,
            "token":     tok,
            "commentary": "",
        })
    return balls


def get_over_by_over(match_id: str, innings_id: int) -> dict:
    """
    Fetch all completed overs for an innings from Cricbuzz's over-by-over API.
    Returns:
      {
        "overs":       list of over dicts (index 0 = most recent),
        "balls":       flat list of ball dicts, oldest first,
        "pp_runs":     int,  "pp_wickets":  int,
        "mid_runs":    int,  "mid_wickets": int,
        "death_runs":  int,  "death_wickets": int,
        "total_runs":  int,  "total_wickets": int,
        "current_over": float,   # e.g. 14.3
        "batters":     [{"name": str, "runs": int, "balls": int}],
        "bowler":      {"name": str, "overs": int, "runs": int, "wickets": int},
        "bat_team":    str,
      }
    """
    cache_key = f"{match_id}_{innings_id}"
    now = time.time()
    cached = _obо_cache.get(cache_key)
    if cached and now - cached["ts"] < _OBO_TTL:
        return cached["data"]

    empty = {
        "overs": [], "balls": [],
        "pp_runs": 0, "pp_wickets": 0,
        "mid_runs": 0, "mid_wickets": 0,
        "death_runs": 0, "death_wickets": 0,
        "total_runs": 0, "total_wickets": 0,
        "current_over": 0.0,
        "batters": [], "bowler": {}, "bat_team": "",
    }

    try:
        # Each page covers ~10 overs newest-first; a single page silently omits
        # the powerplay (and earlier middle overs) for anything past over ~10,
        # so pp_runs/pp_wickets came back as 0 for every innings that went the
        # distance. Follow nextPaginationURL until we reach over 1 or it runs out.
        url = f"{BASE}/api/mcenter/over-by-over/{match_id}/{innings_id}"
        overs_raw: list = []
        # 3 pages = 30 overs — this system is T20-only (no ODI league is
        # ever registered/tradeable, confirmed repo-wide), so a 20-over
        # innings needs at most 2 pages; the loop already breaks early once
        # it reaches over<=1. 5 pages was sized for a 50-over ODI innings
        # this scraper never actually sees, tripling the worst-case request
        # burst on this _OBO_TTL=8s cache for no real benefit.
        for _ in range(3):
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=TIMEOUT, context=_ssl_ctx) as r:
                data = json.loads(r.read())
            page = data.get("paginatedData", [])
            if not page:
                break
            overs_raw.extend(page)
            if min(ov.get("overs", 1) for ov in page) <= 1:
                break
            next_url = data.get("nextPaginationURL", "")
            if not next_url:
                break
            url = next_url if next_url.startswith("http") else f"{BASE}{next_url}"
        else:
            # Exhausted all 3 pages without reaching over<=1 or running out
            # of pages — the "each page covers ~10 overs" assumption this
            # cap relies on didn't hold for this innings. Surface it rather
            # than silently using incomplete overs_raw (which would quietly
            # reintroduce the exact pp_runs/pp_wickets=0 bug this pagination
            # was added to fix, just for a smaller under-count than before).
            print(f"  [cricbuzz_scraper] over-by-over pagination for {match_id}/{innings_id} "
                  f"exhausted 3 pages without reaching over 1 — data may be incomplete")

        if not overs_raw:
            return empty

        # overs_raw is newest-first; reverse to get oldest-first for accumulation
        overs_asc = list(reversed(overs_raw))

        all_balls: list[dict] = []
        pp_r = pp_w = mid_r = mid_w = dth_r = dth_w = 0

        for ov in overs_asc:
            ov_num   = ov.get("overs", 0)   # 1-indexed over number just completed
            ovr_sum  = ov.get("ovrSummary", "")
            balls    = _parse_ovr_summary(ovr_sum, ov_num)
            all_balls.extend(balls)
            ov_runs  = ov.get("runs", 0)
            # Determine phase from 1-indexed over number
            if ov_num <= 6:
                pp_r  += ov_runs
                pp_w  += sum(1 for b in balls if b["wicket"])
            elif ov_num <= 15:
                mid_r += ov_runs
                mid_w += sum(1 for b in balls if b["wicket"])
            else:
                dth_r += ov_runs
                dth_w += sum(1 for b in balls if b["wicket"])

        # Most recent over entry for current state
        latest = overs_raw[0]
        latest_ov_num = latest.get("overs", 0)
        # BUG-FIX (Jun 2026): count LEGAL deliveries only — wides and no-balls
        # don't increment the over count in cricket.  Counting all tokens caused
        # current_over to be overstated during overs with extras, which fed a
        # wrong current_over into MatchData and corrupted live projections.
        _all_tokens  = [t for t in latest.get("ovrSummary", "").strip().split(" ") if t]
        _legal_balls = sum(
            1 for t in _all_tokens
            if t.lower() not in ("wd", "wide") and not t.lower().startswith("nb")
        )
        latest_balls = _legal_balls
        # current_over: e.g. after over 14 completes -> 14.0;
        # during over 15 with 3 legal balls bowled -> 14.3 (standard cricket notation)
        if latest.get("event") == "over-break":
            current_over = float(latest_ov_num)
        else:
            # Bug fix: when latest_ov_num=0 (first over hasn't completed),
            # `latest_ov_num - 1` = -1 → current_over goes negative.
            # Clamp to 0 as the floor — first over in progress = 0.N.
            current_over = max(0.0, float(latest_ov_num - 1)) + latest_balls / 10.0

        # Batter info from most recent over entry
        batters = []
        for name, runs, balls_faced in zip(
            latest.get("batStrikerNames", []),
            [latest.get("batStrikerRuns", 0)],
            [latest.get("batStrikerBalls", 0)],
        ):
            batters.append({"name": name, "runs": runs, "balls": balls_faced})
        if latest.get("batNonStrikerNames"):
            for name in latest["batNonStrikerNames"]:
                batters.append({
                    "name": name,
                    "runs": latest.get("batNonStrikerRuns", 0),
                    "balls": latest.get("batNonStrikerBalls", 0),
                })

        # Bowler info
        bowler = {}
        bowl_names = latest.get("bowlNames", [])
        if bowl_names:
            bowler = {
                "name":    bowl_names[0],
                "overs":   latest.get("bowlOvers", 0),
                "runs":    latest.get("bowlRuns", 0),
                "wickets": latest.get("bowlWickets", 0),
                "maidens": latest.get("bowlMaidens", 0),
            }

        result = {
            "overs":          overs_raw,
            "balls":          all_balls,
            "pp_runs":        pp_r,
            "pp_wickets":     pp_w,
            "mid_runs":       mid_r,
            "mid_wickets":    mid_w,
            "death_runs":     dth_r,
            "death_wickets":  dth_w,
            "total_runs":     latest.get("score", 0),
            "total_wickets":  latest.get("wickets", 0),
            "current_over":   current_over,
            "batters":        batters,
            "bowler":         bowler,
            "bat_team":       latest.get("batTeamName", ""),
        }

        _obо_cache[cache_key] = {"data": result, "ts": now}
        return result

    except Exception:
        return empty


def _fetch_html(url: str) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=_ssl_ctx) as r:
        return r.read().decode("utf-8", errors="ignore")


def _extract_next_data(html: str) -> list[dict]:
    """
    Extract all self.__next_f.push([1, "..."]) payloads and decode them.
    Returns list of decoded JSON objects / strings.
    """
    results = []
    # Match push payloads
    pushes = re.findall(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', html)
    for raw in pushes:
        # Unescape the JS string encoding
        try:
            decoded = raw.encode("utf-8").decode("unicode_escape")
        except Exception:
            decoded = raw
        results.append(decoded)
    return results


def _find_json_with_key(payloads: list, key: str) -> Optional[dict]:
    """Search all payloads for one containing a specific JSON key."""
    for payload in payloads:
        if key not in payload:
            continue
        # Strip React component prefix (e.g. "1d:" or "15:")
        stripped = re.sub(r'^[0-9a-f]+:', '', payload.strip())
        try:
            return json.loads(stripped)
        except Exception:
            # Try finding JSON object after the prefix
            m = re.search(r'\{.*\}', stripped, re.DOTALL)
            if m:
                try:
                    return json.loads(m.group(0))
                except Exception:
                    pass
    return None


def get_live_score(match_id: str, slug: str = "", innings_id: int = 0) -> dict:
    """
    Returns live match state for the projection engine.
    Primary source: /api/mcenter/over-by-over/{matchId}/{inningsId} — structured JSON,
    precise phase stats, full ball-by-ball.
    Fallback/supplement: live-scores HTML page for liveScore string, toss, result.
    """
    now = time.time()
    cached = _score_cache.get(match_id)
    prev_was_live = cached and bool(cached["data"].get("ballByBall"))
    ttl = _SCORE_TTL_LIVE if prev_was_live else _SCORE_TTL_IDLE
    if cached and now - cached["ts"] < ttl:
        return cached["data"]

    result = {
        "liveScore": "", "runRate": "", "update": "",
        "result": "", "tossWinner": "", "tossChoice": "",
        "innings": [],
        "batter1": {}, "batter2": {},
        "bowler1": {}, "bowler2": {},
        "ballByBall": [],
        "pp_runs": 0, "pp_wickets": 0,
        "mid_runs": 0, "mid_wickets": 0,
        "total_balls_seen": 0,
        "new_ball": False,
        # Direct from over-by-over — the reliable "who's batting RIGHT NOW"
        # signal, correct across both innings (unlike toss-derived
        # batting_team elsewhere, which reflects who batted FIRST and is
        # wrong for the chasing team during the 2nd innings). Also a more
        # trustworthy cumulative score/wickets/over than reconstructing from
        # batter1+batter2 runs, which silently assumes zero wickets fallen
        # to any batter before the two currently at the crease.
        "bat_team": "", "total_runs": 0, "total_wickets": 0, "obo_current_over": 0.0,
    }

    # ── 1. Over-by-over API (primary for phase stats + ball-by-ball) ─────────
    # Determine current innings: try innings_id arg, else guess from cached data,
    # else probe innings 1 then 2.
    def _try_obo(inn_id: int) -> dict:
        return get_over_by_over(match_id, inn_id)

    obo: dict = {}
    if innings_id:
        obo = _try_obo(innings_id)
    else:
        # Try innings 2 first (most likely to be live/recent), fall back to 1.
        # Bug fix: previously picked innings 2 if it had ANY balls, which could
        # use stale cached innings 2 data during innings 1. Now pick innings with
        # MORE balls — correctly selects the active innings in both phases.
        obo2 = _try_obo(2)
        obo1 = _try_obo(1)
        balls1 = len(obo1.get("balls", []))
        balls2 = len(obo2.get("balls", []))
        if balls2 > 0 and balls2 >= balls1:
            obo = obo2
        elif balls1 > 0:
            obo = obo1
        else:
            obo = obo2  # both empty, default to innings 2

    if obo.get("balls"):
        last_ball_key = obo["balls"][-1]["over"] if obo["balls"] else ""
        prev_last = ""
        if cached:
            prev_ball = cached["data"].get("_last_obo_ball", "")
            prev_last = prev_ball

        balls_for_display = obo["balls"][-12:]   # last 12 deliveries for strip
        result["ballByBall"]     = balls_for_display
        result["pp_runs"]        = obo["pp_runs"]
        result["pp_wickets"]     = obo["pp_wickets"]
        result["mid_runs"]       = obo["mid_runs"]
        result["mid_wickets"]    = obo["mid_wickets"]
        result["total_balls_seen"] = len(obo["balls"])
        result["new_ball"]       = (last_ball_key != prev_last and last_ball_key != "")
        result["_last_obo_ball"] = last_ball_key
        result["bat_team"]        = obo.get("bat_team", "")
        result["total_runs"]      = obo.get("total_runs", 0)
        result["total_wickets"]   = obo.get("total_wickets", 0)
        result["obo_current_over"] = obo.get("current_over", 0.0)

        # Batter/bowler from OBO data
        batters = obo.get("batters", [])
        if len(batters) >= 1:
            b = batters[0]
            sr = round(b["runs"] / b["balls"] * 100, 1) if b.get("balls") else 0.0
            result["batter1"] = {"name": b["name"], "runs": b["runs"], "balls": b["balls"], "sr": str(sr)}
        if len(batters) >= 2:
            b = batters[1]
            sr = round(b["runs"] / b["balls"] * 100, 1) if b.get("balls") else 0.0
            result["batter2"] = {"name": b["name"], "runs": b["runs"], "balls": b["balls"], "sr": str(sr)}
        bwl = obo.get("bowler", {})
        if bwl:
            eco = round(bwl["runs"] / bwl["overs"], 2) if bwl.get("overs") else 0.0
            result["bowler1"] = {
                "name": bwl["name"], "overs": str(bwl["overs"]),
                "runs": str(bwl["runs"]), "wkts": str(bwl["wickets"]), "eco": str(eco),
            }

    # ── 2. HTML scrape — liveScore string, toss, result, CRR ─────────────────
    try:
        if not slug:
            slug = f"match-{match_id}"
        url = f"{BASE}/live-cricket-scores/{match_id}/{slug}"
        html = _fetch_html(url)

        desc_m = re.search(r'<meta name="description" content="([^"]{0,600})"', html)
        if desc_m:
            desc = desc_m.group(1)
            score_m = re.search(
                r'\|\s*([^|]+?)\s*(\d+/\d+)\s*\((\d+\.?\d*)\)\s*vs\s*([^|]+?)\s*(\d+/\d+)',
                desc
            )
            if score_m:
                t1, s1, ov1 = score_m.group(1).strip(), score_m.group(2), score_m.group(3)
                t2, s2 = score_m.group(4).strip(), score_m.group(5)
                result["innings"] = [
                    {"team": t1, "score": s1, "overs": ov1},
                    {"team": t2, "score": s2, "overs": ""},
                ]
                result["liveScore"] = f"{t1}: {s1} ({ov1} ov)  |  {t2}: {s2}"
            # Batters from desc (only if OBO didn't already fill them)
            if not result["batter1"]:
                batters_m = re.findall(r'([A-Z][a-z]+(?: [A-Z][a-z]+)+)\s+(\d+)\((\d+)\)', desc)
                if len(batters_m) >= 1:
                    result["batter1"] = {"name": batters_m[0][0], "runs": batters_m[0][1], "balls": batters_m[0][2]}
                if len(batters_m) >= 2:
                    result["batter2"] = {"name": batters_m[1][0], "runs": batters_m[1][1], "balls": batters_m[1][2]}

        result_m = re.search(r'won by [^<"]{3,60}', html, re.I)
        if result_m:
            result["result"] = result_m.group(0).strip()
            result["update"] = result["result"]

        toss_m = re.search(r'"tossWinnerName"\s*:\s*"([^"]+)"[^}]*"decision"\s*:\s*"([^"]+)"', html)
        if toss_m:
            result["tossWinner"] = toss_m.group(1)
            result["tossChoice"] = "bat" if "bat" in toss_m.group(2).lower() else "bowl"
        if not result["tossWinner"]:
            toss2 = re.search(r'"tossWinnerName"\s*:\s*"([^"]+)"', html)
            if toss2:
                result["tossWinner"] = toss2.group(1)
            choice2 = re.search(r'"decision"\s*:\s*"(Batting|Bowling)"', html)
            if choice2:
                result["tossChoice"] = "bat" if "batting" in choice2.group(1).lower() else "bowl"

        win_team = re.search(r'"winningTeam"\s*:\s*"([^"]+)"', html)
        if win_team:
            result["winner"] = win_team.group(1)

        crr_m = re.search(r'CRR[:\s]*(\d+\.\d+)', html)
        if crr_m:
            result["runRate"] = crr_m.group(1)

        # HTML ball-by-ball fallback — only used when OBO returned nothing
        if not result["ballByBall"]:
            payloads = _extract_next_data(html)
            for payload in payloads:
                if "matchCommentary" not in payload:
                    continue
                ball_entries = re.findall(
                    r'"commType"\s*:\s*"ball"\s*,\s*"commText"\s*:\s*"([^"]{0,300})"'
                    r'.*?"overNum"\s*:\s*(\d+).*?"ballNum"\s*:\s*(\d+)'
                    r'.*?"batRuns"\s*:\s*(\d+)',
                    payload, re.DOTALL
                )
                if ball_entries:
                    balls = []
                    for comm_text, over_num, ball_num, bat_runs in reversed(ball_entries[-24:]):
                        clean = re.sub(r'<[^>]+>', '', comm_text)
                        is_wicket = "wicket" in clean.lower() or "out" in clean.lower()
                        balls.append({
                            "over": f"{over_num}.{ball_num}", "runs": int(bat_runs),
                            "wicket": is_wicket, "commentary": clean[:100],
                        })
                    if balls:
                        result["ballByBall"] = balls
                        break

    except Exception:
        pass

    _score_cache[match_id] = {"data": result, "ts": time.time()}
    return result


def get_miniscore(match_id: str) -> dict:
    """
    Fast live-score from Cricbuzz's own miniscore JSON API:
      GET /api/mcenter/livescore/{matchId}
    Per-ball updates: uses Cricbuzz's responseLastUpdated timestamp to
    invalidate cache the moment a new ball is registered, regardless of TTL.
    Falls back to 8s TTL for non-live / error states.
    """
    _sweep_stale_score_cache()
    cache_key   = f"mini_{match_id}"
    ts_key      = f"mini_ts_{match_id}"   # stores last responseLastUpdated seen
    cached      = _score_cache.get(cache_key)
    last_cb_ts  = _score_cache.get(ts_key, 0)
    now         = time.time()

    # Do a lightweight HEAD-equivalent: fetch just enough to read responseLastUpdated.
    # We always fetch if cache is older than 4s (safety net) OR if within TTL we do
    # a quick check every 2s to see if Cricbuzz has a newer timestamp.
    should_check = (cached is None) or (now - cached["ts"] >= 4)
    if not should_check:
        return cached["data"]

    result: dict = {
        "liveScore": "", "runRate": "", "update": "",
        "result": "", "tossWinner": "", "tossChoice": "",
        "batter1": {}, "batter2": {},
        "bowler1": {}, "bowler2": {},
        "ballByBall": [],
        "pp_runs": 0, "pp_wickets": 0,
        "mid_runs": 0, "mid_wickets": 0,
        "new_ball": False,
    }
    try:
        url = f"{BASE}/api/mcenter/livescore/{match_id}"
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=_ssl_ctx) as r:
            data = json.loads(r.read())

        # ── Per-ball cache invalidation ───────────────────────────────────
        # Cricbuzz updates responseLastUpdated on every ball.
        # If the timestamp hasn't changed, return cached data immediately.
        ms = data.get("miniscore", {})
        cb_ts = ms.get("responseLastUpdated", 0) or ms.get("timestamp", 0)
        if cached and cb_ts and cb_ts == last_cb_ts:
            # No new ball — extend cache and return existing data
            _score_cache[cache_key]["ts"] = now
            return cached["data"]
        # New ball detected — store new timestamp and rebuild result
        _score_cache[ts_key] = cb_ts

        if not ms:
            return result

        bat = ms.get("batTeam", {})
        score   = bat.get("teamScore", 0)
        wickets = bat.get("teamWkts", 0)
        overs   = ms.get("overs", 0.0)
        rr      = ms.get("currentRunRate", 0.0)

        # Score details from inningsScoreList
        msd = ms.get("matchScoreDetails", {})
        inn_list = msd.get("inningsScoreList", [])
        bat_team_name = ""
        _current_innings_id = 0
        if inn_list:
            latest_inn = max(inn_list, key=lambda x: x.get("inningsId", 0))
            bat_team_name = latest_inn.get("batTeamName", "")
            score   = latest_inn.get("score", score)
            wickets = latest_inn.get("wickets", wickets)
            overs   = latest_inn.get("overs", overs)
            _current_innings_id = latest_inn.get("inningsId", 0)

        ov_str = f"{overs:.1f}" if overs else "0.0"
        # Also try to get team name from batTeam directly (county/Blast API omits batTeamName
        # from inningsScoreList, leaving bat_team_name empty and liveScore blank).
        if not bat_team_name:
            bat_team_name = (bat.get("teamName", "") or bat.get("teamShortName", "")
                             or bat.get("batTeamName", ""))
        if score > 0 or overs > 0:
            _prefix = f"{bat_team_name}: " if bat_team_name else ""
            result["liveScore"] = f"{_prefix}{score}/{wickets} ({ov_str} ov)"

        result["runRate"] = str(rr)
        result["update"]  = ms.get("status", "") or msd.get("customStatus", "")

        # Match start time (epoch ms) — used by dashboard for date/time display
        epoch_ms = (msd.get("matchStartTimestamp") or msd.get("startDate")
                    or ms.get("matchStartTimestamp") or 0)
        if epoch_ms:
            try:
                from datetime import datetime, timezone as _tz
                _dt = datetime.fromtimestamp(int(epoch_ms) / 1000, tz=_tz.utc)
                # "Z" suffix is required — without it, a frontend `new Date(str)`
                # parses this as the BROWSER's local time instead of UTC, silently
                # shifting every displayed match time by the viewer's UTC offset.
                result["startTimeISO"] = _dt.strftime("%Y-%m-%dT%H:%M:%SZ")
            except Exception:
                pass

        # Toss
        toss = msd.get("tossResults", {})
        result["tossWinner"] = toss.get("tossWinnerName", "")
        decision = toss.get("decision", "").lower()
        result["tossChoice"] = "bat" if "bat" in decision else "bowl" if "bowl" in decision else ""

        # Current batters
        def _bat(b: dict) -> dict:
            return {
                "name":  b.get("batName", ""),
                "runs":  b.get("batRuns", 0),
                "balls": b.get("batBalls", 0),
                "sr":    str(round(b.get("batStrikeRate", 0.0), 1)),
            }
        result["batter1"] = _bat(ms.get("batsmanStriker", {}))
        result["batter2"] = _bat(ms.get("batsmanNonStriker", {}))

        # Current bowlers
        def _bowl(b: dict) -> dict:
            return {
                "name":  b.get("bowlName", ""),
                "overs": str(b.get("bowlOvs", "")),
                "runs":  str(b.get("bowlRuns", 0)),
                "wkts":  str(b.get("bowlWkts", 0)),
                "eco":   str(b.get("bowlEcon", 0)),
            }
        result["bowler1"] = _bowl(ms.get("bowlerStriker", {}))
        result["bowler2"] = _bowl(ms.get("bowlerNonStriker", {}))

        # Powerplay
        # Cricbuzz's own ppData.pp_1 fields are unreliable for some leagues
        # (confirmed: KPL match showing pp_wickets=0 while bowler figures + the
        # live score string itself showed 3 wickets down at over 5.6). While
        # still inside the powerplay, total match score/wickets MUST equal
        # powerplay score/wickets — nothing outside the PP has happened yet —
        # so the reliably-parsed `score`/`wickets` values are trustworthy
        # there. Cache the latest such confirmed numbers per match so they're
        # still available to correct ppData once overs > 6 and this identity
        # no longer holds — otherwise a wrong snapshot frozen at PP-end would
        # silently distort win-probability for the rest of the innings.
        # Keyed by (match_id, innings_id), not match_id alone: a match_id-only
        # key means innings 2 re-entering its own overs<=6 window overwrites
        # innings 1's confirmed PP in the same slot, with nothing to stop
        # innings-1 data serving as innings-2's "confirmed" correction across
        # any transient overs/ppData inconsistency right at the innings break
        # — the same bare-key collision class already found (and fixed)
        # repeatedly elsewhere in this codebase for team/venue names.
        pp1 = ms.get("ppData", {}).get("pp_1", {})
        _pp_runs_field  = pp1.get("runsScored", 0) or 0
        _pp_wkts_field  = pp1.get("wickets", 0) or 0
        _confirmed_runs_key = f"pp_runs_confirmed_{match_id}_{_current_innings_id}"
        _confirmed_wkts_key = f"pp_wkts_confirmed_{match_id}_{_current_innings_id}"
        if overs <= 6.0:
            if score > _pp_runs_field:
                _pp_runs_field = score
            if wickets > _pp_wkts_field:
                _pp_wkts_field = wickets
            _score_cache[_confirmed_runs_key] = _pp_runs_field
            _score_cache[_confirmed_wkts_key] = _pp_wkts_field
        else:
            _confirmed_runs = _score_cache.get(_confirmed_runs_key, 0)
            _confirmed_wkts = _score_cache.get(_confirmed_wkts_key, 0)
            if _confirmed_runs > _pp_runs_field:
                _pp_runs_field = _confirmed_runs
            if _confirmed_wkts > _pp_wkts_field:
                _pp_wkts_field = _confirmed_wkts
            # Manual override for matches where the live PP window already
            # passed (before this self-correcting cache existed) with a
            # confirmed-wrong ppData snapshot — see _PP_OVERRIDES_PATH.
            _override = _load_pp_overrides().get(str(match_id))
            if _override:
                _pp_runs_field = _override.get("pp_runs", _pp_runs_field)
                _pp_wkts_field = _override.get("pp_wickets", _pp_wkts_field)
        result["pp_runs"]    = _pp_runs_field
        result["pp_wickets"] = _pp_wkts_field

        # Recent balls from recentOvsStats e.g. "0 6 0 6 1 W"
        recent = ms.get("recentOvsStats", "")
        if recent:
            balls = []
            for token in recent.strip().split():
                t = token.upper()
                if t == "W":
                    balls.append({"type": "W", "label": "W", "runs": 0})
                elif t in ("WD", "NB"):
                    balls.append({"type": t, "label": t, "runs": 1})
                else:
                    try:
                        r_int = int(t)
                        btype = "6" if r_int == 6 else "4" if r_int == 4 else "normal"
                        balls.append({"type": btype, "label": str(r_int), "runs": r_int})
                    except ValueError:
                        balls.append({"type": "normal", "label": t, "runs": 0})
            result["ballByBall"] = balls
            result["new_ball"] = bool(balls and balls[-1]["type"] == "W")

        # Middle overs estimate
        # BUG-FIX (Jun 2026): overs can be a string (e.g. "14.3") from some
        # Cricbuzz API responses — int() on a string raises ValueError.
        # Always cast through float() first.
        try:
            _overs_f = float(overs)
        except (TypeError, ValueError):
            _overs_f = 0.0
        total_balls = int(_overs_f) * 6 + round((_overs_f % 1) * 10)
        if total_balls > 36:   # past powerplay
            # Bug fix: previously subtracted only PP runs, causing mid_runs to
            # grow through death overs (overs 16+) as death runs accumulated.
            # Correct formula: mid_runs = total - PP - death. During overs 7-15
            # death_runs = 0 so formula still works. After over 15, death runs
            # are estimated from total - PP - mid (capped at over 15 boundary).
            _mid_balls = min(total_balls, 90) - 36   # balls in overs 7-15 only
            _mid_overs = _mid_balls / 6.0
            # Estimate death contribution as RR * death_overs_elapsed
            _death_balls = max(0, total_balls - 90)
            _death_rr = (score - result["pp_runs"]) / max(1, total_balls - 36) * 6
            _death_est = round(_death_rr * _death_balls / 6)
            result["mid_runs"]    = max(0, score - result["pp_runs"] - _death_est)
            result["mid_wickets"] = max(0, wickets - result["pp_wickets"])

    except Exception:
        pass

    _score_cache[cache_key] = {"data": result, "ts": now}
    return result


# ── Home API — full match list with inline state ─────────────────────────
# GET /api/home  — returns ALL current matches (live + upcoming + recent)
# with state, teams, venue, series, inline scores — no HTML scraping needed.
# "state" values: "Preview", "Toss", "In Progress", "Innings Break", "Complete"

_home_cache: dict = {"data": [], "ts": 0.0, "last_updated": 0, "has_live": False}
_HOME_TTL_LIVE = 15    # s when any match is live
_HOME_TTL_IDLE = 60    # s when all matches are preview/complete

# Derived from config.LEAGUE_REGISTRY — was two separately hand-maintained
# structures here (plus a third, drifted copy in dashboard/app.py that has
# since been deleted) that all needed the same per-league keyword list kept
# in sync by hand. Length-sorted, not registry insertion order: a short
# keyword like "t20 blast" is a substring of "women's t20 blast", so without
# sorting longest-first a WTB series name would match T20_BLAST first and
# get the wrong league's calibration. Same fix already proven in
# data/cricket_client.py's _detect_league() — see that docstring for the
# original confirmed-real bug this avoids.
_LEAGUE_KW_PAIRS_BY_LEN = sorted(
    ((kw, league) for league, cfg in LEAGUE_REGISTRY.items() for kw in cfg["series_keywords"]),
    key=lambda pair: len(pair[0]), reverse=True,
)
_MAJOR_SERIES_KW = tuple(kw for kw, _ in _LEAGUE_KW_PAIRS_BY_LEN)


def _is_major_series(series_name: str) -> bool:
    sn = series_name.lower()
    return any(kw in sn for kw in _MAJOR_SERIES_KW)


def _detect_league_from_series(series_name: str) -> str:
    sn = series_name.lower()
    for kw, league in _LEAGUE_KW_PAIRS_BY_LEN:
        if kw in sn:
            return league
    return "UNKNOWN"


def get_home_matches() -> list:
    """
    Fetch all current matches from Cricbuzz /api/home.
    Filters to T20 format + major series only.
    Uses responseLastUpdated for smart cache invalidation — no wasted fetches.
    Returns pre-normalized dicts with state, teams, league, venue, inline scores.
    """
    now = time.time()
    ttl = _HOME_TTL_LIVE if _home_cache["has_live"] else _HOME_TTL_IDLE
    if _home_cache["data"] and (now - _home_cache["ts"]) < ttl:
        return _home_cache["data"]

    try:
        url = f"{BASE}/api/home"
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=_ssl_ctx) as r:
            data = json.loads(r.read())

        resp_ts = data.get("responseLastUpdated", 0)
        # If Cricbuzz hasn't pushed new data since our last fetch, just reset TTL
        # Always reprocess if there are live matches (they may have status changes)
        # Otherwise return cached data if response hasn't changed
        if (_home_cache["data"] and _home_cache["last_updated"] == resp_ts and resp_ts):
            # Check if any cached matches are live - if so, reprocess for status updates
            has_live_cached = any(m.get("matchStarted") or "in progress" in (m.get("status") or "").lower()
                                  for m in _home_cache.get("data", []))
            if not has_live_cached:
                _home_cache["ts"] = now
                return _home_cache["data"]

        raw_matches = data.get("matches", [])
        result: list = []
        has_live = False

        for entry in raw_matches:
            mi   = ((entry.get("match") or {}).get("matchInfo")  or {})
            msco = ((entry.get("match") or {}).get("matchScore") or {})
            if not mi:
                continue

            # T20 format only — "HUN" is Cricbuzz's own format code for The
            # Hundred (100 balls, not 120): confirmed real, 2026-07-21, both
            # "The Hundred Men's Competition 2026" and "...Women's..." report
            # matchFormat="HUN", not "T20"/"T20I". Without this, every single
            # Hundred match (either competition) was silently excluded from
            # the primary /api/home discovery path — not a timing/staleness
            # issue as originally assumed, a hardcoded format-code miss.
            fmt = mi.get("matchFormat", "").upper()
            if fmt not in ("T20", "T20I", "HUN"):
                continue

            series_name = mi.get("seriesName", "")
            if not _is_major_series(series_name):
                continue

            state    = mi.get("state",  "")
            status   = mi.get("status", "")
            state_lo = state.lower()

            t1      = mi.get("team1", {}) or {}
            t2      = mi.get("team2", {}) or {}
            t1_name = t1.get("teamName",  "")
            t2_name = t2.get("teamName",  "")
            t1_sn   = t1.get("teamSName", "")
            t2_sn   = t2.get("teamSName", "")

            match_id = str(mi.get("matchId", ""))
            venue    = mi.get("venueInfo", {}) or {}

            # Prefer full names for title so league/team detection works in _attach_projection
            title = (f"{t1_name} vs {t2_name}" if t1_name and t2_name
                     else f"{t1_sn} vs {t2_sn}")

            # Start time ISO
            epoch_ms = mi.get("startDate", 0)
            date_gmt = ""
            if epoch_ms:
                from datetime import datetime, timezone as _tz, timedelta as _td
                now_utc = datetime.now(_tz.utc)
                dt = datetime.fromtimestamp(int(epoch_ms) / 1000, tz=_tz.utc)

                # Validate timestamp: if status says "Today" but timestamp is >24h in future, it's likely wrong
                # (Cricbuzz sometimes returns wrong dates)
                # Also correct if match is in progress but timestamp is in future
                should_correct = ("today" in status.lower() and dt > now_utc + _td(hours=24)) or (state_lo == "in progress" and dt > now_utc)
                if should_correct:
                    # Status says today but timestamp is way in future - likely a Cricbuzz data error
                    # Try to extract time from status string, fallback to current day at match time
                    import re
                    time_match = re.search(r'(\d{1,2}):(\d{2})\s*(AM|PM|am|pm)?', status)
                    if time_match:
                        hour = int(time_match.group(1))
                        minute = int(time_match.group(2))
                        period = time_match.group(3) or ""
                        # Convert to 24h format
                        if period.upper() == "PM" and hour != 12:
                            hour += 12
                        elif period.upper() == "AM" and hour == 12:
                            hour = 0
                        # Create a datetime for today at this time (assume IST/local, convert to UTC)
                        # Assume Indian time zone for most domestic leagues
                        from datetime import timezone as _tz_offset
                        ist = _tz_offset(_td(hours=5, minutes=30))
                        today_ist = now_utc.astimezone(ist).replace(hour=hour, minute=minute, second=0, microsecond=0)
                        epoch_ms = int(today_ist.timestamp() * 1000)
                        dt = today_ist.astimezone(_tz.utc)

                # "Z" suffix required — see startTimeISO comment above for why.
                date_gmt = dt.strftime("%Y-%m-%dT%H:%M:%SZ")

            is_live     = state_lo in _LIVE_STATES   # toss / in progress / innings break
            is_complete = state_lo == "complete"

            # Fallback: if Cricbuzz API hasn't updated state yet, check if match time has passed
            if not is_live and not is_complete and epoch_ms:
                from datetime import datetime, timezone as _tz
                now_utc = datetime.now(_tz.utc).timestamp() * 1000
                match_start_ms = int(epoch_ms)
                # If current time >= match scheduled time, assume it should have started
                if now_utc >= match_start_ms:
                    is_live = True
                    has_live = True
            elif is_live:
                has_live = True

            ms = "live" if is_live else ("result" if is_complete else "preview")

            # Parse toss from status string
            # e.g. "Sunrisers Hyderabad opt to bat"
            batting_first = ""
            toss_winner   = ""
            toss_choice   = ""
            status_lo = status.lower()

            def _tn_in_status(tn: str) -> bool:
                if not tn:
                    return False
                tn_lo = tn.lower()
                if tn_lo in status_lo:
                    return True
                # Partial match: any significant word (≥3 chars) from the team name
                return any(w in status_lo for w in tn_lo.split() if len(w) >= 3)

            if any(p in status_lo for p in ("opt to bat", "opted to bat",
                                             "elected to bat", "chose to bat")):
                for tn in (t1_name, t2_name, t1_sn, t2_sn):
                    if _tn_in_status(tn):
                        batting_first = tn; toss_winner = tn; toss_choice = "bat"
                        break
            elif any(p in status_lo for p in ("opt to bowl", "opted to bowl",
                                               "opted to field",
                                               "elected to field",
                                               "elected to bowl", "chose to bowl")):
                for tn in (t1_name, t2_name, t1_sn, t2_sn):
                    if _tn_in_status(tn):
                        toss_winner = tn; toss_choice = "bowl"
                        batting_first = t2_name if tn in (t1_name, t1_sn) else t1_name
                        break

            # Inline scores (populated for In Progress / Complete)
            t1sc = msco.get("team1Score", {}) or {}
            t2sc = msco.get("team2Score", {}) or {}
            t1i1 = (t1sc.get("inngs1") or {})
            t2i1 = (t2sc.get("inngs1") or {})
            scorecard_inline: dict = {}
            if t1i1 or t2i1:
                scorecard_inline = {
                    "team1": t1_sn, "team2": t2_sn,
                    "t1_runs": t1i1.get("runs", 0),
                    "t1_wkts": t1i1.get("wickets", 0),
                    "t1_overs": t1i1.get("overs", 0),
                    "t2_runs": t2i1.get("runs", 0),
                    "t2_wkts": t2i1.get("wickets", 0),
                    "t2_overs": t2i1.get("overs", 0),
                }
                # Build liveScore-style string for completed matches
                if is_complete and t1i1 and t2i1:
                    scorecard_inline["summary"] = (
                        f"{t1_sn}: {t1i1.get('runs',0)}/{t1i1.get('wickets',0)}"
                        f" ({t1i1.get('overs',0)} ov)  |  "
                        f"{t2_sn}: {t2i1.get('runs',0)}/{t2i1.get('wickets',0)}"
                        f" ({t2i1.get('overs',0)} ov)"
                    )

            league = _detect_league_from_series(series_name)
            slug   = _slug_cache.get(match_id, "")

            batting = batting_first or t1_name
            bowling = (t2_name if batting in (t1_name, t1_sn) else t1_name) or t2_name

            # Build liveScore string for frontend (format: "Team1: 123/4 (15.2) | Team2: 45/2 (8.0)")
            live_score_str = ""

            # For LIVE matches, fetch from miniscore API (has real-time score)
            if is_live and match_id:
                try:
                    ms = get_miniscore(match_id)
                    if ms and ms.get("liveScore"):
                        live_score_str = ms["liveScore"]
                except Exception:
                    pass  # Fallback to scorecard_inline if miniscore fails

            # Fallback: Build from scorecard_inline if no miniscore
            if not live_score_str and scorecard_inline and (t1i1 or t2i1):
                parts = []
                if t1i1:
                    parts.append(f"{t1_sn}: {t1i1.get('runs',0)}/{t1i1.get('wickets',0)} ({t1i1.get('overs',0)})")
                if t2i1:
                    parts.append(f"{t2_sn}: {t2i1.get('runs',0)}/{t2i1.get('wickets',0)} ({t2i1.get('overs',0)})")
                live_score_str = " | ".join(parts)

            result.append({
                "matchId":          match_id,
                "id":               match_id,
                "title":            title,
                "slug":             slug,
                "ms":               ms,
                "matchType":        "t20",
                "matchFormat":      fmt,
                "matchDesc":        mi.get("matchDesc", ""),
                "seriesName":       series_name,
                "state":            state,
                "comm_state":       state,       # used by _is_live_match / _classifyMatch
                "status":           status,
                "shortStatus":      mi.get("shortStatus", ""),
                "matchStarted":     is_live,
                "matchEnded":       is_complete,
                "dateTimeGMT":      date_gmt,
                "team1":            {"teamName": t1_name, "teamSName": t1_sn},
                "team2":            {"teamName": t2_name, "teamSName": t2_sn},
                "venue":            f"{venue.get('ground','')} {venue.get('city','')}".strip(),
                "venueGround":      venue.get("ground", ""),
                "venueCity":        venue.get("city",   ""),
                "tossWinner":       toss_winner,
                "tossChoice":       toss_choice,
                "battingFirst":     batting_first,
                "batting_team":     batting,
                "bowling_team":     bowling,
                "scorecard_inline": scorecard_inline,
                "liveScore":        live_score_str,  # Frontend expects this field name
                "league_detected":  league,
                "is_women":         "women" in series_name.lower() or "women" in title.lower(),
                "_source":          "cricbuzz_home",
            })

        _home_cache.update({"data": result, "ts": now,
                            "last_updated": resp_ts, "has_live": has_live})
        return result

    except Exception:
        return _home_cache.get("data") or []


_schedule_cache: dict = {"data": [], "ts": 0.0}
_SCHEDULE_TTL = 300  # 5 minutes cache TTL

def get_schedule_upcoming() -> list:
    """
    Fetch upcoming matches from Cricbuzz schedule API using league IDs.
    Cached for 5 minutes. Filters to 2-day window (next 2 days).
    Returns matches from multiple leagues (MLC, KPL, MPPL, WTB, WT20WC, etc.)
    """
    from datetime import datetime as _dt, timedelta as _td

    now = _dt.utcnow()
    now_ts = time.time()

    # Check cache first
    if _schedule_cache["data"] and (now_ts - _schedule_cache["ts"]) < _SCHEDULE_TTL:
        return _schedule_cache["data"]

    # Cricbuzz league IDs for upcoming matches — derived from config.LEAGUE_REGISTRY.
    # KPL and MPPL have no known-good schedule-API ID (their old 2025 IDs returned
    # stale data for the 2026 season) — registry leaves cricbuzz_schedule_league_id
    # as None for them, so they're correctly excluded here too; they're sourced
    # via _supplement_blast_from_slugs (slug cache) instead.
    LEAGUE_IDS = {
        lg: cfg["cricbuzz_schedule_league_id"]
        for lg, cfg in LEAGUE_REGISTRY.items()
        if cfg["cricbuzz_schedule_league_id"]
    }

    result = []
    _seen_ids: set = set()
    CRICBUZZ_SCHEDULE_API = f"{BASE}/api/cricket-schedule/upcoming-series/league"
    two_days_later = now + _td(days=2)

    try:
        for league_name, league_id in LEAGUE_IDS.items():
            try:
                url = f"{CRICBUZZ_SCHEDULE_API}/{league_id}"
                req = urllib.request.Request(url, headers=HEADERS)
                with urllib.request.urlopen(req, timeout=TIMEOUT, context=_ssl_ctx) as r:
                    data = json.loads(r.read())

                if not isinstance(data, list):
                    continue

                # Parse schedule wrappers (date-grouped matches)
                for wrapper in data:
                    schedule = wrapper.get("scheduleAdWrapper", {})
                    match_list = schedule.get("matchScheduleList", [])

                    for series_group in match_list:
                        series_name = series_group.get("seriesName", "") or ""

                        # Skip series that aren't major leagues (allow empty for schedule API)
                        if series_name and not _is_major_series(series_name):
                            continue

                        # Parse each match in this series
                        for match in series_group.get("matchInfo", []):
                            try:
                                team1 = match.get("team1", {})
                                team2 = match.get("team2", {})
                                t1_name = team1.get("teamName", "")
                                t2_name = team2.get("teamName", "")

                                if not t1_name or not t2_name:
                                    continue

                                # Filter to 2-day window
                                start_date_raw = match.get("startDate", "")
                                if start_date_raw:
                                    try:
                                        # Handle Unix timestamp in milliseconds (as string or number)
                                        ts_num = float(start_date_raw)
                                        # Convert milliseconds to seconds
                                        if ts_num > 100000000000:  # Likely milliseconds (> year 1973 in seconds)
                                            ts_num = ts_num / 1000
                                        match_dt = _dt.utcfromtimestamp(ts_num)

                                        # Only include if within 2 days
                                        if match_dt > two_days_later:
                                            continue
                                    except Exception:
                                        pass  # Include if can't parse date

                                match_id = str(match.get("matchId", ""))
                                # Don't trust league_name (the league_id we queried) — Cricbuzz's
                                # schedule API returns the same match list for multiple league_ids,
                                # so naively tagging by query param mislabels matches (e.g. a KPL
                                # match showing up tagged both "MLC" and "WTB"). Detect from the
                                # actual series name instead, same as the live /api/home path.
                                _detected = _detect_league_from_series(series_name)
                                if match_id in _seen_ids:
                                    continue
                                _seen_ids.add(match_id)
                                match_obj = {
                                    "matchId": match_id,
                                    "id": match_id,
                                    "title": f"{t1_name} vs {t2_name}",
                                    "team1": {
                                        "teamName": t1_name,
                                        "teamSName": team1.get("teamSName", t1_name[:3]),
                                    },
                                    "team2": {
                                        "teamName": t2_name,
                                        "teamSName": team2.get("teamSName", t2_name[:3]),
                                    },
                                    "seriesName": series_name,
                                    "state": "Preview",
                                    "status": "Upcoming",
                                    "shortStatus": "Upcoming",
                                    "matchStarted": False,
                                    "matchEnded": False,
                                    "dateTimeGMT": start_date_raw,
                                    "league_detected": _detected if _detected != "UNKNOWN" else league_name,
                                    "is_women": "women" in series_name.lower(),
                                    "venue": match.get("venueInfo", {}).get("ground", ""),
                                    "_source": "cricbuzz_api",
                                }
                                result.append(match_obj)
                            except Exception:
                                continue

            except Exception:
                # Skip this league if fetch fails
                continue

        # Cache the results
        _schedule_cache.update({"data": result, "ts": now_ts})
        return result

    except Exception:
        return _schedule_cache.get("data", [])


# ── Match commentary/state API ────────────────────────────────────────────
# GET /api/mcenter/comm/{matchId}  — returns state, status, winProbability.odds, commentary
# "state" values observed: "Preview", "Toss", "In Progress", "Innings Break", "Complete"
# All states except "Preview" and "Complete" indicate a live/active match.

_LIVE_STATES = {"toss", "in progress", "innings break"}
_comm_cache: dict = {}   # match_id → {"data": dict, "ts": float}
_COMM_TTL_LIVE = 15     # 15s when match is active
_COMM_TTL_IDLE = 60     # 60s for preview/complete


def get_comm_state(match_id: str) -> dict:
    """
    Fetch match state from Cricbuzz's commentary API.
    Returns:
      {
        "state":       str,   # "Preview" | "Toss" | "In Progress" | "Innings Break" | "Complete"
        "status":      str,   # e.g. "Sunrisers Hyderabad opt to bat"
        "is_live":     bool,  # True for Toss/In Progress/Innings Break
        "is_complete": bool,
        "win_prob_odds": {"team1_point": float, "team2_point": float},
      }
    Returns empty dict on error.
    """
    match_id = str(match_id)
    now = time.time()
    cached = _comm_cache.get(match_id)
    if cached:
        prev_state = cached["data"].get("state", "").lower()
        ttl = _COMM_TTL_LIVE if prev_state in _LIVE_STATES else _COMM_TTL_IDLE
        if now - cached["ts"] < ttl:
            return cached["data"]

    result: dict = {}
    try:
        url = f"{BASE}/api/mcenter/comm/{match_id}"
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=_ssl_ctx) as r:
            data = json.loads(r.read())

        # API nests state/status under matchHeader (not top-level)
        mh     = data.get("matchHeader", {}) or {}
        state  = mh.get("state", "") or data.get("state", "")
        status = mh.get("status", "") or data.get("status", "")
        state_lo = state.lower()

        # winProbability.odds — free Cricbuzz market odds
        wp = data.get("winProbability", {}) or mh.get("winProbability", {}) or {}
        odds_raw = wp.get("odds", {}) or {}
        win_prob_odds = {}
        if odds_raw.get("team1_point") or odds_raw.get("team2_point"):
            win_prob_odds = {
                "team1_point": float(odds_raw.get("team1_point", 0)),
                "team2_point": float(odds_raw.get("team2_point", 0)),
            }

        # XI from matchCommentary dict (keyed by timestamp)
        mc_dict = data.get("matchCommentary", {}) or {}
        comm_texts = [v.get("commText", "") for v in mc_dict.values()
                      if isinstance(v, dict) and v.get("commText")]

        # tossResults in matchHeader — populated as soon as state == "Toss"
        toss_raw    = mh.get("tossResults", {}) or {}
        toss_winner = toss_raw.get("tossWinnerName", "")
        toss_decision = toss_raw.get("decision", "")          # "Batting" | "Bowling"
        toss_choice = ("bat" if toss_decision.lower().startswith("bat") else "bowl") if toss_decision else ""

        # matchStartTimestamp — reliable UTC epoch ms (matchinfo API is 404 for T20 Mumbai)
        start_ts_ms = (mh.get("matchStartTimestamp") or mh.get("startDate") or 0)
        start_iso_comm = ""
        if start_ts_ms:
            try:
                from datetime import datetime as _dtt, timezone as _tz
                # "Z" suffix required — see startTimeISO comment earlier in this file.
                start_iso_comm = _dtt.fromtimestamp(
                    int(start_ts_ms) / 1000, tz=_tz.utc
                ).strftime("%Y-%m-%dT%H:%M:%SZ")
            except Exception:
                pass

        result = {
            "state":          state,
            "status":         status,
            "is_live":        state_lo in _LIVE_STATES,
            "is_complete":    state_lo == "complete",
            "win_prob_odds":  win_prob_odds,
            "comm_texts":     comm_texts,
            "toss_winner":    toss_winner,
            "toss_choice":    toss_choice,
            "start_iso":      start_iso_comm,   # UTC ISO — use to override HTML-scraped time
        }

    except Exception:
        pass

    if result:
        _comm_cache[match_id] = {"data": result, "ts": now}
    return result


def _fetch_commentary_endpoint(match_id: str, path: str) -> list:
    """Fetch commText strings from one /api/mcenter/{path}/{matchId} endpoint.

    matchCommentary can be EITHER:
      - a dict keyed by timestamp: {"1716400001": {"commText": "..."}, ...}
      - a list of objects:         [{"commText": "..."}, ...]
    Both are handled. Returns flat list of commText strings.
    BUG-FIX (Jun 2026): original code assumed dict only; when Cricbuzz returns
    a list, mc_dict.values() raises AttributeError → caught silently → empty
    list → get_xi_from_commentary and get_toss_from_commentary both return {}.
    """
    try:
        url = f"{BASE}/api/mcenter/{path}/{match_id}"
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=_ssl_ctx) as r:
            data = json.loads(r.read())
        mc = data.get("matchCommentary", {}) or {}
        items = mc if isinstance(mc, list) else mc.values()
        return [v.get("commText", "") for v in items
                if isinstance(v, dict) and v.get("commText")]
    except Exception:
        return []


def _fetch_commentary_pages(match_id: str, max_pages: int = 8) -> list:
    """
    Fetch commentary commText strings for a match, combining Cricbuzz's two
    independent commentary endpoints: /api/mcenter/comm/{id} and
    /api/mcenter/hcomm/{id}.

    BUG-FIX (Jul 2026): this used to call ONLY /comm/. Confirmed live that
    which of the two endpoints actually has real content is per-match and
    unpredictable — a DPL match had 20 real items on /comm/ and a single
    near-empty item on /hcomm/; a Hundred match the SAME day had the exact
    opposite (1 degraded "Please Update the app to follow match updates"
    stub on /comm/, 9 real items — including BOTH teams' full Playing XI
    announcements — on /hcomm/). Querying only one endpoint means roughly
    half the time you get the stub and silently miss an XI/toss that Cricbuzz
    had already published. Fetch both and concatenate (deduped by content) —
    downstream regex scans (get_xi_from_commentary, get_toss_from_commentary)
    just search across every text for a pattern, so extra/duplicate lines
    from the two endpoints overlapping cost nothing.
    """
    seen: set = set()
    combined: list = []
    for path in ("comm", "hcomm"):
        for text in _fetch_commentary_endpoint(match_id, path):
            if text not in seen:
                seen.add(text)
                combined.append(text)
    return combined


def get_xi_from_commentary(match_id: str) -> dict:
    """
    Parse playing XI from Cricbuzz commentary-pagination API.
    Available before first ball — Cricbuzz posts XI as a commentary entry.

    Handles all observed Cricbuzz XI announcement formats:
      '<b>TeamName</b> (Playing XI): Player1, Player2, ...'    ← with bold tag
      '<b>TeamName</b> (Playing 11): Player1, Player2, ...'    ← "11" variant
      'TeamName (Playing XI): Player1, Player2, ...'           ← no bold tag
    Also handles:
      - re.search instead of re.match so prefix text doesn't block detection
      - All role suffixes stripped: (c), (w), (wk), (c/w), (vc), etc.
      - Dagger/star wicketkeeper symbols: † *

    Returns {"team_a": str, "xi_a": [...], "team_b": str, "xi_b": [...]}
    or empty dict if not found yet.

    BUG-FIX (Jun 2026):
      - re.match required <b> at position 0 — any prefix text broke detection
      - "Playing 11" variant not recognised (Cricbuzz uses both)
      - Only the LAST role suffix was stripped: "Bairstow(c)(w)" → "Bairstow(c)"
      - Dagger symbol † was left in player names, breaking PLAYER_DATABASE lookup
    """
    import re as _re

    # Pattern 1: bold-tag format (most common)
    _XI_B  = _re.compile(r"<b>([^<]+)</b>\s*\(Playing (?:XI|11)\):\s*(.+)", _re.IGNORECASE)
    # Pattern 2: plain text format (no bold tags)
    _XI_NB = _re.compile(r"^([A-Z][A-Za-z\s&\'\-]{2,40}?)\s*\(Playing (?:XI|11)\):\s*(.+)", _re.IGNORECASE)

    def _clean(raw: str) -> str:
        """Strip all role markers and symbols from a player name."""
        p = raw.strip()
        p = _re.sub(r'\s*\([^)]{0,10}\)', '', p)   # remove all (x) / (x/y) suffixes
        p = _re.sub(r'[†*]', '', p)                   # remove wicketkeeper dagger/star
        return p.strip()

    texts = _fetch_commentary_pages(match_id, max_pages=8)
    teams = {}
    for text in texts:
        m = _XI_B.search(text) or _XI_NB.match(text)
        if m:
            team_name = m.group(1).strip()
            players = [_clean(p) for p in m.group(2).split(",") if p.strip()]
            players = [p for p in players if len(p) > 2]   # drop empty/junk
            if players:
                teams[team_name] = players
        if len(teams) == 2:
            break

    if len(teams) < 2:
        return {}

    names = list(teams.keys())
    return {
        "team_a": names[0], "xi_a": teams[names[0]],
        "team_b": names[1], "xi_b": teams[names[1]],
    }


def get_toss_from_commentary(match_id: str) -> dict:
    """
    Parse toss result from commentary pagination.
    Cricbuzz posts a commentary entry like:
      'Surrey won the toss and elected to bat'
    Returns {"toss_winner": str, "toss_choice": "bat"|"bowl"} or {}
    """
    import re as _re
    texts = _fetch_commentary_pages(match_id, max_pages=8)
    for text in texts:
        clean = _re.sub(r"<[^>]+>", "", text).strip()   # strip HTML tags
        m = _re.search(
            r'^(.+?)\s+(?:have\s+)?won\s+the\s+toss\s+and\s+(?:have\s+)?(?:elected|opt(?:ed)?|chose)\s+to\s+(bat|bowl|field)',
            clean, _re.IGNORECASE
        )
        if not m:
            m = _re.search(
                r'^(.+?)\s+(?:opt(?:ed)?|elected|chose)\s+to\s+(bat|bowl|field)',
                clean, _re.IGNORECASE
            )
        if m:
            winner = m.group(1).strip()
            choice = "bat" if "bat" in m.group(2).lower() else "bowl"
            return {"toss_winner": winner, "toss_choice": choice}
    return {}


def get_match_slugs(html_list_page: str) -> dict:
    """Parse match list page and return {match_id: slug} mapping.
    When multiple slugs exist for same match ID, prefer the longer one (more keywords)."""
    slugs = {}
    # Match both live (/live-cricket-scores/) and upcoming (/cricket-scores/)
    pattern = r'href="/(?:live-cricket-scores|cricket-scores)/(\d+)/([^"]+)"'
    for mid, slug in re.findall(pattern, html_list_page):
        # Keep the longer slug (has more keywords like "maharaja-trophy")
        if mid not in slugs or len(slug) > len(slugs[mid]):
            slugs[mid] = slug
    return slugs


# ── Slug cache (one fetch of the list page, valid 5 min) ──────────────────
_slug_cache: dict = {}  # match_id → slug
_slug_cache_ts: float = 0


def refresh_slug_cache():
    global _slug_cache_ts
    # Fetch both live-scores (active matches) and upcoming-cricket-matches
    # so T20 Mumbai / Blast matches appear before they go live
    for path in ("/cricket-match/live-scores", "/cricket-match/upcoming-cricket-matches"):
        try:
            html = _fetch_html(f"{BASE}{path}")
            _slug_cache.update(get_match_slugs(html))
        except Exception:
            pass
    _slug_cache_ts = time.time()


def get_slug(match_id: str) -> str:
    if time.time() - _slug_cache_ts > 120:  # refresh every 2 min
        refresh_slug_cache()
    return _slug_cache.get(str(match_id), "")


# Full team names cache: match_id → {"title": str, "ts": float}. Long TTL —
# team names for a given match never change once the page exists.
_full_title_cache: dict = {}
_FULL_TITLE_TTL = 3600 * 6


def get_full_match_title(match_id: str, slug: str = "") -> str:
    """Returns the full-name match title (e.g. "Somerset Women vs Surrey
    Women") from Cricbuzz's og:title meta tag.

    Needed for leagues like WTB/KPL where the API's own team1/team2 fields
    are short codes (e.g. "STW", "SRW") rather than full names. Critically,
    those short codes are NOT globally unique — confirmed "WSW" means
    Warwickshire in WTB League One but Worcestershire in League Two, since
    both leagues independently assign similar abbreviations. A static
    code-to-name table would therefore be wrong for at least one league;
    this fetches the real name per-match instead, which is always correct
    for that specific match regardless of which sub-league it's in.
    """
    mid = str(match_id)
    cached = _full_title_cache.get(mid)
    now = time.time()
    if cached and (now - cached["ts"]) < _FULL_TITLE_TTL:
        return cached["title"]
    if not slug:
        slug = get_slug(mid)
    if not slug:
        return ""
    try:
        html = _fetch_html(f"{BASE}/live-cricket-scores/{mid}/{slug}")
        m = re.search(r'property="og:title"\s+content="(.*?)"', html or "")
        if not m:
            return ""
        # og:title format: "Team A vs Team B, Nth Match, <series>, ..." — keep
        # only the "Team A vs Team B" portion.
        full_title = m.group(1).split(",")[0].strip()
        _full_title_cache[mid] = {"title": full_title, "ts": now}
        return full_title
    except Exception:
        return ""


_resolvable_cache: dict = {}
_RESOLVABLE_TTL = 600  # 10 min — cheap enough to re-check periodically, not on every poll


def is_match_id_resolvable(match_id: str) -> bool:
    """Confirms a match_id actually resolves to a real Cricbuzz match page.

    Cricbuzz's schedule API (/api/cricket-schedule/upcoming-series/league/...)
    has been observed returning matchId values from a different ID namespace
    than the live-scores API (e.g. 1512912 instead of the usual 150000-163000
    range) — these never correspond to a real match and silently waste a
    conviction computation that can never be locked or resolved, since no
    result will ever arrive for them. Real match pages title themselves
    "Cricket commentary | ..."; placeholder/invalid IDs fall through to
    Cricbuzz's generic homepage title instead.
    """
    mid = str(match_id)
    cached = _resolvable_cache.get(mid)
    now = time.time()
    if cached and (now - cached["ts"]) < _RESOLVABLE_TTL:
        return cached["ok"]
    try:
        html = _fetch_html(f"{BASE}/live-cricket-scores/{mid}")
        ok = "Cricket commentary |" in (html or "")[:2000]
    except Exception:
        ok = False
    _resolvable_cache[mid] = {"ok": ok, "ts": now}
    return ok


# ── Live matches list ─────────────────────────────────────────────────────

_TRADEABLE = {"ipl", "psl", "t20 blast", "the hundred", "cpl", "ilt20", "sa20", "bbl", "mlc",
              "t20i", "t20", "t20 mumbai", "mumbai t20", "mca t20"}

_T20_KEYWORDS = ("t20", "ipl", "indian-premier", "psl", "pakistan-super", "bbl", "big-bash",
                  "ilt20", "international-league", "sa20", "cpl", "caribbean-premier",
                  "blast", "vitality", "hundred", "mlc", "major-league",
                  "mumbai", "mca")

_match_info_cache: dict = {}  # match_id → {"startTimeEpoch": int, "ts": float}
_MATCH_INFO_TTL = 3600  # 1 hour — start times don't change


def get_match_start_time(match_id: str, slug: str = "") -> Optional[str]:
    """
    Returns ISO UTC datetime string for match start, or None.
    Primary: Cricbuzz matchinfo API.
    Fallback: scrape the match page HTML (works for county/T20 Blast matches
              where the API returns nothing).
    Results cached 1 hour.
    """
    match_id = str(match_id)
    cached = _match_info_cache.get(match_id)
    if cached and (time.time() - cached["ts"]) < _MATCH_INFO_TTL:
        return cached.get("startTimeISO")

    iso: Optional[str] = None

    # ── Primary: matchinfo API ────────────────────────────────────────────
    try:
        url = f"{BASE}/api/mcenter/matchinfo/{match_id}"
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=_ssl_ctx) as r:
            data = json.loads(r.read())
        mi = data.get("matchInfo", {}) or data.get("matchHeader", {}) or {}
        epoch_ms = (mi.get("startDate") or mi.get("matchStartTimestamp")
                    or mi.get("startTimestamp") or 0)
        if epoch_ms:
            from datetime import datetime, timezone
            dt = datetime.fromtimestamp(int(epoch_ms) / 1000, tz=timezone.utc)
            # "Z" suffix required — see startTimeISO comment earlier in this file.
            iso = dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    except Exception:
        pass

    # ── Fallback: scrape match page HTML (T20 Blast / county matches) ────
    if not iso and slug:
        try:
            import re as _re
            page_url = f"{BASE}/live-cricket-scores/{match_id}/{slug}"
            req = urllib.request.Request(page_url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=TIMEOUT, context=_ssl_ctx) as r:
                html = r.read().decode("utf-8", errors="replace")
            # Cricbuzz embeds ISO start time as "startDate":"2026-05-22T17:15:00.000Z"
            m = _re.search(r'"startDate"\s*:\s*"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})', html)
            if m:
                iso = m.group(1)
        except Exception:
            pass

    _match_info_cache[match_id] = {"startTimeISO": iso, "ts": time.time()}
    return iso


def get_live_matches_list() -> list:
    """
    Returns list of live/upcoming T20 matches scraped from Cricbuzz.
    Each entry: {matchId, title, slug, ms, matchType}
    """
    try:
        if time.time() - _slug_cache_ts > 120:
            refresh_slug_cache()

        matches = []
        seen = set()

        for mid, slug in _slug_cache.items():
            if mid in seen:
                continue
            seen.add(mid)
            slug_lower = slug.lower()
            if not any(k in slug_lower for k in _T20_KEYWORDS):
                continue
            # Build human-readable title from slug
            # slug: "mi-vs-csk-44th-match-indian-premier-league-2026"
            # title: "Mi Vs Csk 44Th Match Indian Premier League 2026"
            title = slug.replace("-", " ").title()
            matches.append({
                "matchId":   mid,
                "id":        mid,
                "title":     title,
                "slug":      slug,
                "ms":        "live",
                "matchType": "t20",
            })

        return matches
    except Exception:
        return []