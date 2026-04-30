"""
Direct Cricbuzz scraper — replaces the Node.js cricbuzz-live server for score data.
Cricbuzz now uses Next.js, embedding all data in self.__next_f.push() script tags.
We parse those to get live scores, batsmen, bowlers, and ball-by-ball commentary.
"""
import json
import re
import ssl
import time
import urllib.request
from typing import Optional

HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}
BASE = "https://www.cricbuzz.com"
TIMEOUT = 8

_ssl_ctx = ssl.create_default_context()
_ssl_ctx.check_hostname = False
_ssl_ctx.verify_mode = ssl.CERT_NONE

# Score cache: match_id → {"data": dict, "ts": float}
_score_cache: dict = {}
_SCORE_TTL_LIVE = 8     # 8s during live play — catches each delivery
_SCORE_TTL_IDLE = 60    # 60s for preview/completed matches

# Ball accumulator: persists ALL balls seen across fetches per match
# match_id → {"balls": {over_key: ball_dict}, "pp_runs": int, "mid_runs": int,
#              "pp_wkts": int, "mid_wkts": int, "last_ball": str}
_ball_acc: dict = {}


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


def get_live_score(match_id: str, slug: str = "") -> dict:
    """
    Scrape live score for a match from Cricbuzz.
    Returns dict with: liveScore, runRate, update, result,
    batter1/2 (name/runs/balls/sr), bowler1/2 (name/overs/runs/wkts/eco),
    innings (list of {team, score, wickets, overs}), ballByBall (list),
    phase stats: pp_runs, pp_wickets, mid_runs, mid_wickets, new_ball_flag.
    """
    now = time.time()
    cached = _score_cache.get(match_id)
    # Use tight TTL for live matches, relaxed for idle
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
    }

    try:
        if not slug:
            slug = f"match-{match_id}"
        url = f"{BASE}/live-cricket-scores/{match_id}/{slug}"
        html = _fetch_html(url)

        # ── Meta description: fastest way to get current score ─────────────
        desc_m = re.search(r'<meta name="description" content="([^"]{0,600})"', html)
        if desc_m:
            desc = desc_m.group(1)
            # Format: "Follow IPL | SRH 249/4 (18.4) vs MI 243/5 (Batter1 R(B) Batter2 R(B))"
            score_m = re.search(
                r'\|\s*([^|]+?)\s*(\d+/\d+)\s*\((\d+\.?\d*)\)\s*vs\s*([^|]+?)\s*(\d+/\d+)',
                desc
            )
            if score_m:
                t1 = score_m.group(1).strip()
                s1 = score_m.group(2)
                ov1 = score_m.group(3)
                t2 = score_m.group(4).strip()
                s2 = score_m.group(5)
                result["innings"] = [
                    {"team": t1, "score": s1, "overs": ov1},
                    {"team": t2, "score": s2, "overs": ""},
                ]
                result["liveScore"] = f"{t1}: {s1} ({ov1} ov)  |  {t2}: {s2}"

            # Parse current batters from desc "(Name R(B) Name R(B))"
            batters_m = re.findall(r'([A-Z][a-z]+(?: [A-Z][a-z]+)+)\s+(\d+)\((\d+)\)', desc)
            if len(batters_m) >= 1:
                result["batter1"] = {"name": batters_m[0][0], "runs": batters_m[0][1], "balls": batters_m[0][2]}
            if len(batters_m) >= 2:
                result["batter2"] = {"name": batters_m[1][0], "runs": batters_m[1][1], "balls": batters_m[1][2]}

        # ── Result / status ─────────────────────────────────────────────────
        result_m = re.search(r'won by [^<"]{3,60}', html, re.I)
        if result_m:
            result["result"] = result_m.group(0).strip()
            result["update"] = result["result"]

        # ── Toss + result from embedded Next.js JSON ────────────────────────
        # Cricbuzz embeds: "tossWinnerId":62,"tossWinnerName":"Mumbai Indians","decision":"Batting"
        toss_m = re.search(r'"tossWinnerName"\s*:\s*"([^"]+)"[^}]*"decision"\s*:\s*"([^"]+)"', html)
        if toss_m:
            result["tossWinner"] = toss_m.group(1)
            result["tossChoice"] = "bat" if "bat" in toss_m.group(2).lower() else "bowl"

        # Also try alternate toss pattern (text)
        if not result["tossWinner"]:
            toss2 = re.search(r'"tossWinnerName"\s*:\s*"([^"]+)"', html)
            if toss2:
                result["tossWinner"] = toss2.group(1)
            choice2 = re.search(r'"decision"\s*:\s*"(Batting|Bowling)"', html)
            if choice2:
                result["tossChoice"] = "bat" if "batting" in choice2.group(1).lower() else "bowl"

        # Winning team
        win_team = re.search(r'"winningTeam"\s*:\s*"([^"]+)"', html)
        if win_team:
            result["winner"] = win_team.group(1)

        # ── CRR from page ───────────────────────────────────────────────────
        crr_m = re.search(r'CRR[:\s]*(\d+\.\d+)', html)
        if crr_m:
            result["runRate"] = crr_m.group(1)

        # ── Ball-by-ball from Next.js payload ───────────────────────────────
        # During live matches commType="ball"; post-match it becomes "commentary"
        payloads = _extract_next_data(html)
        for payload in payloads:
            if "matchCommentary" not in payload:
                continue
            # Find all ball-type commentary entries
            ball_entries = re.findall(
                r'"commType"\s*:\s*"ball"\s*,\s*"commText"\s*:\s*"([^"]{0,300})"'
                r'.*?"overNum"\s*:\s*(\d+).*?"ballNum"\s*:\s*(\d+)'
                r'.*?"batRuns"\s*:\s*(\d+)',
                payload, re.DOTALL
            )
            if not ball_entries:
                # Try alternate field order
                ball_entries_alt = re.findall(
                    r'"overNum"\s*:\s*(\d+)[^}]*"ballNum"\s*:\s*(\d+)[^}]*"batRuns"\s*:\s*(\d+)[^}]*"commType"\s*:\s*"ball"',
                    payload
                )
                if ball_entries_alt:
                    balls = []
                    for ov, bl, runs in reversed(ball_entries_alt[-24:]):
                        balls.append({"over": f"{ov}.{bl}", "runs": int(runs), "wicket": False, "commentary": "", "batter": "", "bowler": ""})
                    result["ballByBall"] = balls
                continue

            balls = []
            for comm_text, over_num, ball_num, bat_runs in reversed(ball_entries[-24:]):
                clean = re.sub(r'<[^>]+>', '', comm_text)
                is_wicket = "wicket" in clean.lower() or "out" in clean.lower()
                balls.append({
                    "over": f"{over_num}.{ball_num}",
                    "runs": int(bat_runs),
                    "wicket": is_wicket,
                    "commentary": clean[:100],
                    "batter": "",
                    "bowler": "",
                })
            if balls:
                result["ballByBall"] = balls
                break

        # ── Live scorecard (batters/bowlers) from scorecard payload ─────────
        for payload in payloads:
            if "batTeamScore" not in payload and "batsmanList" not in payload:
                continue
            # Try to find batsman/bowler arrays
            bat_list = re.findall(
                r'"name"\s*:\s*"([^"]+)"[^}]*"runs"\s*:\s*(\d+)[^}]*"balls"\s*:\s*(\d+)[^}]*"strikeRate"\s*:\s*"([^"]+)"',
                payload
            )
            bowl_list = re.findall(
                r'"name"\s*:\s*"([^"]+)"[^}]*"overs"\s*:\s*"([^"]+)"[^}]*"runs"\s*:\s*(\d+)[^}]*"wickets"\s*:\s*(\d+)[^}]*"economy"\s*:\s*"([^"]+)"',
                payload
            )
            if bat_list and len(bat_list) >= 1:
                result["batter1"] = {"name": bat_list[0][0], "runs": bat_list[0][1], "balls": bat_list[0][2], "sr": bat_list[0][3]}
            if bat_list and len(bat_list) >= 2:
                result["batter2"] = {"name": bat_list[1][0], "runs": bat_list[1][1], "balls": bat_list[1][2], "sr": bat_list[1][3]}
            if bowl_list and len(bowl_list) >= 1:
                result["bowler1"] = {"name": bowl_list[0][0], "overs": bowl_list[0][1], "runs": bowl_list[0][2], "wkts": bowl_list[0][3], "eco": bowl_list[0][4]}
            if bowl_list and len(bowl_list) >= 2:
                result["bowler2"] = {"name": bowl_list[1][0], "overs": bowl_list[1][1], "runs": bowl_list[1][2], "wkts": bowl_list[1][3], "eco": bowl_list[1][4]}
            if bat_list or bowl_list:
                break

    except Exception:
        pass

    # ── Ball accumulator — merge new balls into persistent store ──────────
    new_balls = result.get("ballByBall", [])
    if new_balls:
        acc = _ball_acc.setdefault(match_id, {
            "balls": {}, "pp_runs": 0, "pp_wkts": 0,
            "mid_runs": 0, "mid_wkts": 0, "last_ball": "",
        })
        prev_last = acc["last_ball"]
        for b in new_balls:
            key = b.get("over", "")        # e.g. "6.3"
            if key and key not in acc["balls"]:
                acc["balls"][key] = b
        # Recompute phase totals from all accumulated balls
        pp_r = pp_w = mid_r = mid_w = 0
        for key, b in acc["balls"].items():
            try:
                ov = float(key.split(".")[0])  # over number (0-indexed)
            except ValueError:
                continue
            r = b.get("runs", 0)
            w = 1 if b.get("wicket") else 0
            if ov < 6:          # overs 0-5 = powerplay
                pp_r += r; pp_w += w
            elif ov < 15:       # overs 6-14 = middle
                mid_r += r; mid_w += w
        acc["pp_runs"] = pp_r;  acc["pp_wkts"] = pp_w
        acc["mid_runs"] = mid_r; acc["mid_wkts"] = mid_w
        # Detect new ball since last fetch
        latest_key = max(acc["balls"].keys(), key=lambda k: tuple(int(x) for x in k.split(".")), default="")
        acc["last_ball"] = latest_key
        result["new_ball"] = (latest_key != prev_last and latest_key != "")
        result["pp_runs"]    = acc["pp_runs"]
        result["pp_wickets"] = acc["pp_wkts"]
        result["mid_runs"]   = acc["mid_runs"]
        result["mid_wickets"]= acc["mid_wkts"]
        result["total_balls_seen"] = len(acc["balls"])
    else:
        result["new_ball"] = False
        result["pp_runs"] = result["pp_wickets"] = 0
        result["mid_runs"] = result["mid_wickets"] = 0
        result["total_balls_seen"] = 0

    _score_cache[match_id] = {"data": result, "ts": time.time()}
    return result


def get_match_slugs(html_list_page: str) -> dict:
    """Parse match list page and return {match_id: slug} mapping."""
    slugs = {}
    pattern = r'href="/live-cricket-scores/(\d+)/([^"]+)"'
    for mid, slug in re.findall(pattern, html_list_page):
        if mid not in slugs:
            slugs[mid] = slug
    return slugs


# ── Slug cache (one fetch of the list page, valid 5 min) ──────────────────
_slug_cache: dict = {}  # match_id → slug
_slug_cache_ts: float = 0


def refresh_slug_cache():
    global _slug_cache_ts
    try:
        html = _fetch_html(f"{BASE}/cricket-match/live-scores")
        _slug_cache.update(get_match_slugs(html))
        _slug_cache_ts = time.time()
    except Exception:
        pass


def get_slug(match_id: str) -> str:
    if time.time() - _slug_cache_ts > 300:  # refresh every 5 min
        refresh_slug_cache()
    return _slug_cache.get(str(match_id), "")
