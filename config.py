from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

# ── Unified league registry ───────────────────────────────────────────────────
# Single source of truth for per-league configuration. Before this existed, the
# same per-league facts (series-name keywords, schedule-API league IDs, weather
# sensitivity, edge thresholds, era adjustment, etc.) were hand-duplicated across
# 15+ separate dicts in config.py, data/cricbuzz_scraper.py, data/cricket_client.py,
# data/weather_client.py, and live_trader.py — confirmed to have already drifted
# in at least one case (dashboard/app.py's now-deleted _is_tradeable_match() had a
# stale copy of the major-series keyword list missing several leagues).
#
# Every other per-league dict below (ERA_ADJUSTMENT, HOME_ADVANTAGE, EDGE_THRESHOLDS,
# MARKET_EFFICIENCY, FORMAT_MULTIPLIER, LEAGUES) is now a computed view of this
# registry, so existing importers (models/projection_engine.py, models/signal_generator.py,
# models/risk_engine.py, etc.) keep working unchanged. data/cricbuzz_scraper.py,
# data/cricket_client.py, data/weather_client.py, and live_trader.py were
# additionally repointed at this registry directly (see those files).
#
# Values below were copied 1:1 from what was already hardcoded in each of those
# locations — this is a consolidation, not a re-tuning. Where a league was present
# in some dicts but not others, the field uses that dict's own .get() default
# (documented per field) so behavior is unchanged for leagues that previously fell
# through to a default.
#
# Fields:
#   display_name              - human-readable name for UI
#   series_keywords            - lowercase substrings matched against Cricbuzz
#                                 seriesName to detect this league (union of the
#                                 previously-separate _SERIES_LEAGUE_MAP,
#                                 _MAJOR_SERIES_KW, and cricket_client.LEAGUE_KEYWORDS)
#   is_women                   - women's competition
#   needs_slug_fallback        - True if Cricbuzz's /api/home omits this league,
#                                 requiring the slug-cache supplement path
#                                 (_supplement_blast_from_slugs)
#   cricbuzz_schedule_league_id - Cricbuzz's numeric ID for the
#                                 /api/cricket-schedule/upcoming-series/league/{id}
#                                 endpoint, or None if not sourced that way
#   weather_sensitive          - feed live weather into the projection (was
#                                 WEATHER_SENSITIVE_LEAGUES)
#   has_cricsheet_history      - True if data/cricsheet/ has a local ball-by-ball
#                                 archive for this league right now (IPL, PSL,
#                                 T20_BLAST via ntb_json, WTB) — not whether
#                                 cricsheet.org has the data, but whether *this
#                                 codebase* has downloaded it
#   era_adjustment              - was ERA_ADJUSTMENT[league], default 0 (ERA_ADJUSTMENT["UNKNOWN"])
#   home_advantage              - was HOME_ADVANTAGE[league], default 0.0
#   edge_threshold               - was EDGE_THRESHOLDS[league], default 0.10
#   market_efficiency           - was MARKET_EFFICIENCY[league], default "UNKNOWN"
#                                 (this field has zero programmatic consumers
#                                 today — kept as a documented signal for the
#                                 League Reliability Engine)
#   format_multiplier           - was FORMAT_MULTIPLIER[league], default 1.0
#   stake_multiplier             - was risk_engine.get_league_multiplier(league), default 0.5
#   tradeable                   - was live_trader.TRADEABLE_LEAGUES membership;
#                                 preserved exactly as-is (no league's tradeability
#                                 changes as a result of this refactor)
LEAGUE_REGISTRY: Dict[str, Dict[str, Any]] = {
    "IPL": {
        "display_name": "Indian Premier League",
        "series_keywords": ["indian premier league", "ipl"],
        "is_women": False, "needs_slug_fallback": False,
        "cricbuzz_schedule_league_id": None, "weather_sensitive": False,
        "has_cricsheet_history": True,
        "era_adjustment": 4, "home_advantage": 0.02, "edge_threshold": 0.06,  # era: tuned to zero full-pipeline backtest bias (Jul 2026, n=215)
        "market_efficiency": "HIGH", "format_multiplier": 1.0,
        "stake_multiplier": 1.0, "tradeable": True,
    },
    "PSL": {
        "display_name": "Pakistan Super League",
        "series_keywords": ["pakistan super league", "psl"],
        "is_women": False, "needs_slug_fallback": False,
        "cricbuzz_schedule_league_id": None, "weather_sensitive": False,
        "has_cricsheet_history": True,
        "era_adjustment": 0, "home_advantage": 0.00, "edge_threshold": 0.12,  # era: measured +0 (n=43, 2026) — was +5, overshooting PSL
        "market_efficiency": "LOW", "format_multiplier": 1.0,
        "stake_multiplier": 0.7, "tradeable": True,
    },
    "T20_BLAST": {
        "display_name": "Vitality Blast",
        "series_keywords": ["t20 blast", "vitality blast", "vitality t20", "vitality"],
        "is_women": False, "needs_slug_fallback": True,  # /api/home omits county cricket
        "cricbuzz_schedule_league_id": None, "weather_sensitive": True,
        "has_cricsheet_history": True,  # via data/cricsheet/ntb_json (NatWest T20 Blast, old sponsor name)
        "era_adjustment": 3, "home_advantage": 0.04, "edge_threshold": 0.15,  # era: tuned to zero full-pipeline backtest bias (Jul 2026, n=354)
        "market_efficiency": "LOW_MEDIUM", "format_multiplier": 1.0,
        "stake_multiplier": 0.7, "tradeable": True,
    },
    "THE_HUNDRED": {
        "display_name": "The Hundred",
        "series_keywords": ["the hundred"],
        "is_women": False, "needs_slug_fallback": False,
        "cricbuzz_schedule_league_id": None, "weather_sensitive": True,
        "has_cricsheet_history": True,  # local hnd_json cricsheet archive (2021-25,
                                          # 164 matches) ingested into
                                          # historical_matches.json 2026-07-20
        "era_adjustment": -4, "home_advantage": 0.03, "edge_threshold": 0.12,
        "market_efficiency": "LOW", "format_multiplier": 0.833,  # 100 balls / 120 balls
        "stake_multiplier": 0.6, "tradeable": True,
        # RESOLVED (2026-07-20): the 34 THE_HUNDRED matches already logged in
        # player_match_log.json were checked individually against the real
        # cricsheet archive (matched by date + team pair + actual player
        # names, since men's/women's Hundred share both team names AND
        # fixture dates — the naive (date, teams) key alone was ambiguous for
        # 32 of the 34). All 34 confirmed genuinely men's — no contamination
        # occurred in practice, though the mechanism to cause it was real.
    },
    "THE_HUNDRED_WOMEN": {
        "display_name": "The Hundred Women's Competition",
        # Longer than THE_HUNDRED's bare "the hundred" on purpose — see
        # _detect_league()'s docstring in data/cricket_client.py:
        # longest-keyword-first means this wins over the shorter men's
        # keyword for any title containing both, exactly mirroring how WTB's
        # "women's t20 blast" already takes priority over T20_BLAST's
        # "t20 blast". Confirmed against the real 2026 Cricbuzz series names:
        # "The Hundred Men's Competition 2026" / "The Hundred Women's
        # Competition 2026" (seriesId 11493 / 11504).
        "series_keywords": ["the hundred women", "hundred women's competition",
                             "the-hundred-women"],
        # Confirmed real, 2026-07-25: /api/home's current response (6 matches)
        # omitted an imminent, real, scheduled match (Sunrisers Leeds Women vs
        # Southern Brave Women, 5th Match, Headingley) entirely — same gap
        # T20_BLAST/WTB/KPL/MPPL/TG20 already have this flag for. The slug
        # cache (/cricket-match/live-scores + /upcoming-cricket-matches) DID
        # have it (145066, "sulw-vs-souw-5th-match-the-hundred-womens-
        # competition-2026") — see _supplement_blast_from_slugs in
        # dashboard/app.py, extended the same day to recognise this slug
        # pattern.
        "is_women": True, "needs_slug_fallback": True,
        "cricbuzz_schedule_league_id": None, "weather_sensitive": False,
        "has_cricsheet_history": True,  # same local hnd_json archive (2021-25,
                                          # 155 matches, gender field genuinely
                                          # present per-match) ingested 2026-07-20
        # era_adjustment derived, not independently measured: computing
        # mean(first_innings - venue.effective_avg()) directly the way
        # data/build_phase_averages.py does gave -32 (men's) / -51 (women's)
        # — both way off THE_HUNDRED's existing, trusted -4, because
        # THE_HUNDRED_VENUES is copied wholesale from T20_BLAST_VENUES
        # (120-ball baselines) with no format_multiplier correction, so ANY
        # raw gap against these venues is inflated by the same format-size
        # bias for both genders. That bias cancels in the men's/women's
        # DIFFERENCE though (-51 - -32 = -19), which independently matches
        # the real phase-average gap below (146 - 127 = 19 runs/innings) —
        # so -23 = THE_HUNDRED's own -4 + that clean -19 relative offset.
        # weather_sensitive follows WTB's precedent (off), not THE_HUNDRED's
        # (on) — same physical grounds, but no verified basis to assume the
        # men's cloud-cover swing coefficient transfers unchanged.
        "era_adjustment": -23, "home_advantage": 0.00, "edge_threshold": 0.15,
        "market_efficiency": "UNKNOWN", "format_multiplier": 0.833,  # 100 balls / 120 balls
        "stake_multiplier": 0.5, "tradeable": False,
    },
    "CPL": {
        "display_name": "Caribbean Premier League",
        "series_keywords": ["caribbean premier", "cpl"],
        "is_women": False, "needs_slug_fallback": False,
        "cricbuzz_schedule_league_id": None, "weather_sensitive": False,
        "has_cricsheet_history": False,
        "era_adjustment": 17, "home_advantage": 0.06, "edge_threshold": 0.15,
        "market_efficiency": "VERY_LOW", "format_multiplier": 1.0,
        "stake_multiplier": 0.5, "tradeable": True,
    },
    "ILT20": {
        "display_name": "International League T20",
        "series_keywords": ["international league t20", "international league", "ilt20"],
        "is_women": False, "needs_slug_fallback": False,
        "cricbuzz_schedule_league_id": None, "weather_sensitive": False,
        "has_cricsheet_history": False,
        "era_adjustment": 11, "home_advantage": 0.02, "edge_threshold": 0.15,
        "market_efficiency": "VERY_LOW", "format_multiplier": 1.0,
        "stake_multiplier": 0.5, "tradeable": True,
    },
    "SA20": {
        "display_name": "SA20",
        "series_keywords": ["sa20"],
        "is_women": False, "needs_slug_fallback": False,
        "cricbuzz_schedule_league_id": None, "weather_sensitive": True,
        "has_cricsheet_history": False,
        "era_adjustment": 1, "home_advantage": 0.04, "edge_threshold": 0.12,  # era: measured +1 (n=22, 2026) — was +9, overshooting SA20 by ~8 runs
        "market_efficiency": "LOW", "format_multiplier": 1.0,
        "stake_multiplier": 0.6, "tradeable": True,
    },
    "BBL": {
        "display_name": "Big Bash League",
        "series_keywords": ["big bash league", "big bash", "bbl"],
        "is_women": False, "needs_slug_fallback": False,
        "cricbuzz_schedule_league_id": None, "weather_sensitive": True,
        "has_cricsheet_history": False,
        "era_adjustment": 8, "home_advantage": 0.07, "edge_threshold": 0.10,  # era: measured +8 (n=25, 2025-26 season)
        "market_efficiency": "MEDIUM", "format_multiplier": 1.0,
        "stake_multiplier": 0.7, "tradeable": True,
    },
    "MLC": {
        "display_name": "Major League Cricket",
        "series_keywords": ["major league cricket", "mlc"],
        "is_women": False, "needs_slug_fallback": False,
        "cricbuzz_schedule_league_id": "1781901000000", "weather_sensitive": True,
        "has_cricsheet_history": False,
        "era_adjustment": 5, "home_advantage": 0.01, "edge_threshold": 0.20,
        "market_efficiency": "ZERO", "format_multiplier": 1.0,
        "stake_multiplier": 0.3, "tradeable": False,
    },
    "WTB": {
        "display_name": "Women's T20 Blast",
        "series_keywords": ["women's t20 blast", "vitality blast women", "wtb", "womens-t20-blast"],
        "is_women": True, "needs_slug_fallback": True,
        "cricbuzz_schedule_league_id": "1781900000000", "weather_sensitive": False,
        "has_cricsheet_history": True,  # data/cricsheet/wtb_json
        "era_adjustment": 5, "home_advantage": 0.00, "edge_threshold": 0.10,  # era: re-tuned after WTB venue-alias fix corrected the par anchors (Jul 2026, n=78)
        "market_efficiency": "UNKNOWN", "format_multiplier": 1.0,
        "stake_multiplier": 0.5, "tradeable": False,
    },
    "WT20WC": {
        "display_name": "Women's T20 World Cup",
        "series_keywords": ["women's t20 world cup", "icc women's t20 world cup",
                             "icc women's t20", "wt20wc", "womens-t20-world-cup",
                             "icc-womens-t20-world-cup"],
        "is_women": True, "needs_slug_fallback": False,
        "cricbuzz_schedule_league_id": "1781902000000", "weather_sensitive": False,
        "has_cricsheet_history": False,
        "era_adjustment": 0, "home_advantage": 0.00, "edge_threshold": 0.10,
        "market_efficiency": "UNKNOWN", "format_multiplier": 1.0,
        "stake_multiplier": 0.5, "tradeable": False,
    },
    "KPL": {
        "display_name": "Karnataka Premier League (Maharaja Trophy)",
        "series_keywords": ["maharaja trophy", "maharaja", "ksca", "karnataka premier", "kpl"],
        "is_women": False, "needs_slug_fallback": True,
        "cricbuzz_schedule_league_id": None, "weather_sensitive": False,
        "has_cricsheet_history": False,
        "era_adjustment": 0, "home_advantage": 0.00, "edge_threshold": 0.10,
        "market_efficiency": "UNKNOWN", "format_multiplier": 1.0,
        "stake_multiplier": 0.5, "tradeable": False,
    },
    "MPPL": {
        "display_name": "Madhya Pradesh Premier League",
        "series_keywords": ["madhya pradesh premier", "madhya pradesh", "mppl"],
        "is_women": False, "needs_slug_fallback": True,
        "cricbuzz_schedule_league_id": None, "weather_sensitive": False,
        "has_cricsheet_history": False,
        "era_adjustment": 0, "home_advantage": 0.00, "edge_threshold": 0.25,
        "market_efficiency": "ZERO", "format_multiplier": 1.0,
        "stake_multiplier": 0.5, "tradeable": False,
    },
    "TG20": {
        "display_name": "Telangana T20",
        "series_keywords": ["tg20", "telangana t20"],
        "is_women": False, "needs_slug_fallback": True,
        "cricbuzz_schedule_league_id": None, "weather_sensitive": False,
        "has_cricsheet_history": False,
        "era_adjustment": 0, "home_advantage": 0.00, "edge_threshold": 0.25,
        "market_efficiency": "ZERO", "format_multiplier": 1.0,
        "stake_multiplier": 0.5, "tradeable": False,
    },
    "T20_MUMBAI": {
        "display_name": "T20 Mumbai League",
        "series_keywords": ["t20 mumbai", "mumbai t20", "mca t20"],
        "is_women": False, "needs_slug_fallback": False,
        "cricbuzz_schedule_league_id": None, "weather_sensitive": False,
        "has_cricsheet_history": False,
        "era_adjustment": 7, "home_advantage": 0.03, "edge_threshold": 0.10,
        "market_efficiency": "UNKNOWN", "format_multiplier": 1.0,
        "stake_multiplier": 0.5, "tradeable": False,
    },
    "TNPL": {
        "display_name": "Tamil Nadu Premier League",
        "series_keywords": ["tnpl", "tamil nadu premier league"],
        "is_women": False, "needs_slug_fallback": False,
        "cricbuzz_schedule_league_id": None, "weather_sensitive": False,
        "has_cricsheet_history": False,
        "era_adjustment": 0, "home_advantage": 0.00, "edge_threshold": 0.25,
        "market_efficiency": "ZERO", "format_multiplier": 1.0,
        "stake_multiplier": 0.3, "tradeable": False,
    },
    "LPL": {
        "display_name": "Lanka Premier League",
        "series_keywords": ["lanka premier league", "lpl"],
        "is_women": False, "needs_slug_fallback": False,
        "cricbuzz_schedule_league_id": None,
        # True 2026-07-19: LPL runs Jul 17-Aug 8, inside Sri Lanka's SW monsoon.
        # Colombo (SSC/Premadasa) sees rain ~15-18 days/month in July; organizers
        # built a reserve day (Aug 9) into the final specifically for this.
        # Confirmed live via VENUE_CITY_MAP entries below — Colombo/Dambulla/
        # Pallekele all 100% overcast same-day, Hambantota (dry zone, not in
        # 2026 rotation) 5% cloud — real, meaningfully different signal, not a
        # copy-paste default.
        "weather_sensitive": True,
        "has_cricsheet_history": False,
        "era_adjustment": 0, "home_advantage": 0.00, "edge_threshold": 0.15,
        "market_efficiency": "UNKNOWN", "format_multiplier": 1.0,
        "stake_multiplier": 0.5,
        # tradeable: False — deliberately, not a "not done yet". Gates to flip:
        #   1. player_stats_lpl.json fully populated from real match logs, zero
        #      placeholder rows remaining (was 46/105 fabricated as of 2026-07-19,
        #      now honest zeros pending real data — auto_build() fills these in
        #      as matches get logged, self-tracking via that same file).
        #   2. Confirmed live odds coverage for LPL specifically, from at least
        #      one real source (Betfair / Odds API) — not yet checked, same
        #      category of gap found for T20_BLAST.
        #   3. Enough real outcomes logged to either fit an LPL-specific
        #      calibration bucket, or a DELIBERATE decision to run on pooled/
        #      global calibration instead — not defaulting to pooled because
        #      nobody decided. No isotonic calibration curve exists for LPL yet.
        # Revisit only once all three are actually true, not on a vibe check.
        "tradeable": False,
    },
    "DPL": {
        "display_name": "Delhi Premier League",
        # Full team-name phrases only, never bare "delhi" — every one of the
        # 8 teams has "Delhi" in its name, and IPL's Delhi Capitals plays
        # "Delhi" constantly in results/commentary text. A bare "delhi"
        # keyword would misfile every IPL Delhi Capitals match into DPL (and
        # vice versa) via the exact keyword-collision pattern already seen
        # for LPL/T20_BLAST — same fix, applied up front this time.
        "series_keywords": [
            "delhi premier league", "dpl",
            "central delhi kings", "purani dilli", "south delhi superstarz",
            "east delhi riders", "west delhi lions", "new delhi tigers",
            "outer delhi warriors", "north delhi strikers",
        ],
        "is_women": False,
        # All 44 matches (40 league + 2 qualifiers + 1 eliminator + final) at
        # one venue this season — no separate per-team home venues to detect,
        # same structural shape as TG20/MPPL. Season 3, 2026-07-31 to
        # 2026-08-30 (per the official teams/venue guide, compiled 2026-07-31).
        "needs_slug_fallback": True,  # brand-new domestic league — same gap
        # /api/home had for LPL/KPL/MPPL/TG20/Hundred Women's at launch; set
        # True from day one instead of discovering it live like those did.
        "cricbuzz_schedule_league_id": None, "weather_sensitive": False,
        "has_cricsheet_history": False,
        # Arun Jaitley Stadium already exists in data/venues.py as
        # "feroz_shah_kotla" (aliased "arun_jaitley") from IPL — DPL reuses
        # that same real venue object directly, so it gets genuine historical
        # scoring data from day one rather than a fabricated placeholder.
        # No home_advantage: every team plays every match at the same
        # ground, so there's no home team to favour.
        "era_adjustment": 0, "home_advantage": 0.00, "edge_threshold": 0.25,
        "market_efficiency": "ZERO", "format_multiplier": 1.0,
        "stake_multiplier": 0.3,
        # tradeable: False — deliberately, same 3-gate shape as LPL's own
        # entry above. Gates to flip:
        #   1. player_stats_dpl.json fully populated from real match logs —
        #      starts at zero for a league that hasn't played a ball yet;
        #      these are largely uncapped domestic players with no existing
        #      stat history in this codebase either.
        #   2. Confirmed live odds coverage for DPL specifically, from at
        #      least one real source (Betfair / Odds API) — not checked.
        #   3. Enough real outcomes logged to fit a DPL-specific calibration
        #      bucket, or a deliberate decision to run on pooled/global
        #      calibration instead.
        # Revisit only once all three are actually true, not on a vibe check.
        "tradeable": False,
    },
    "STATE": {
        "display_name": "State / generic domestic T20",
        "series_keywords": [],  # catch-all bucket, no detection wired anywhere today
        "is_women": False, "needs_slug_fallback": False,
        "cricbuzz_schedule_league_id": None, "weather_sensitive": False,
        "has_cricsheet_history": False,
        "era_adjustment": 0, "home_advantage": 0.00, "edge_threshold": 0.30,
        "market_efficiency": "ZERO", "format_multiplier": 1.0,
        "stake_multiplier": 0.2, "tradeable": False,
    },
    "SUPER_SMASH": {
        "display_name": "Super Smash",
        "series_keywords": ["super smash"],
        "is_women": False, "needs_slug_fallback": False,
        "cricbuzz_schedule_league_id": None, "weather_sensitive": False,
        "has_cricsheet_history": False,
        "era_adjustment": 0, "home_advantage": 0.00, "edge_threshold": 0.10,
        "market_efficiency": "UNKNOWN", "format_multiplier": 1.0,
        "stake_multiplier": 0.5, "tradeable": False,
    },
    "T20WC": {
        "display_name": "Men's T20 World Cup",
        "series_keywords": ["t20 world cup", "icc men's t20"],
        "is_women": False, "needs_slug_fallback": False,
        "cricbuzz_schedule_league_id": None, "weather_sensitive": False,
        "has_cricsheet_history": False,
        "era_adjustment": 0, "home_advantage": 0.00, "edge_threshold": 0.10,
        "market_efficiency": "UNKNOWN", "format_multiplier": 1.0,
        "stake_multiplier": 0.5, "tradeable": False,
    },
    "T20I": {
        "display_name": "T20 International (bilateral)",
        "series_keywords": ["t20i", "t20 international"],
        "is_women": False, "needs_slug_fallback": False,
        "cricbuzz_schedule_league_id": None, "weather_sensitive": False,
        "has_cricsheet_history": False,
        "era_adjustment": 0, "home_advantage": 0.00, "edge_threshold": 0.10,
        "market_efficiency": "UNKNOWN", "format_multiplier": 1.0,
        "stake_multiplier": 0.5, "tradeable": False,
    },
}

# ── Computed backward-compatible views ────────────────────────────────────────
# These preserve the exact names, shapes, and values every existing importer
# already depends on — only the source of truth moved, not the values or the
# default-fallback behavior for leagues missing from a given dict.
ERA_ADJUSTMENT: Dict[str, int] = {lg: c["era_adjustment"] for lg, c in LEAGUE_REGISTRY.items()}
ERA_ADJUSTMENT["UNKNOWN"] = 0  # explicit fallback target used by projection_engine.py:1076

HOME_ADVANTAGE: Dict[str, float] = {lg: c["home_advantage"] for lg, c in LEAGUE_REGISTRY.items()}
HOME_ADVANTAGE["PSL_PLAYOFF"] = 0.03  # legacy key, currently unused anywhere — preserved as-is

EDGE_THRESHOLDS: Dict[str, float] = {lg: c["edge_threshold"] for lg, c in LEAGUE_REGISTRY.items()}

MARKET_EFFICIENCY: Dict[str, str] = {lg: c["market_efficiency"] for lg, c in LEAGUE_REGISTRY.items()}

FORMAT_MULTIPLIER: Dict[str, float] = {
    lg: c["format_multiplier"] for lg, c in LEAGUE_REGISTRY.items() if c["format_multiplier"] != 1.0
}

# ── Team canonical name mapping ───────────────────────────────────────────────
# Maps each canonical team key (lowercase) → all known name variants (lowercase).
# Used by team_matches() for reliable matching across short names, franchise names,
# historical names, and alternate spellings.
# ADD NEW VARIANTS HERE — do not rely on substring hacks in matching code.
TEAM_CANONICAL_NAMES: Dict[str, List[str]] = {
    # ── T20 Blast (county + franchise names) ──────────────────────────────────
    "nottinghamshire": [
        "nottinghamshire",
        "nottinghamshire outlaws",
        "notts outlaws",
        "notts",                     # shorthand — NOT a substring of "nottinghamshire"
    ],
    "kent": [
        "kent",
        "kent spitfires",
    ],
    "lancashire": [
        "lancashire",
        "lancashire lightning",
    ],
    "yorkshire": [
        "yorkshire",
        "yorkshire vikings",
    ],
    "surrey": [
        "surrey",
        "surrey stars",
    ],
    "hampshire": [
        "hampshire",
        "hampshire hawks",
    ],
    "worcestershire": [
        "worcestershire",
        "worcestershire rapids",
    ],
    "warwickshire": [
        "warwickshire",
        "birmingham bears",
        "warwickshire bears",
    ],
    "gloucestershire": [
        "gloucestershire",
        "gloucestershire gladiators",
    ],
    "somerset": [
        "somerset",
        "somerset sabres",
    ],
    "glamorgan": [
        "glamorgan",
        "glamorgan dragons",
    ],
    "middlesex": [
        "middlesex",
    ],
    "essex": [
        "essex",
        "essex eagles",
    ],
    "sussex": [
        "sussex",
        "sussex sharks",
    ],
    "northamptonshire": [
        "northamptonshire",
        "northamptonshire steelbacks",
    ],
    "derbyshire": [
        "derbyshire",
        "derbyshire falcons",
    ],
    "leicestershire": [
        "leicestershire",
        "leicestershire foxes",
    ],
    "durham": [
        "durham",
        "durham jets",
    ],
    # ── IPL ───────────────────────────────────────────────────────────────────
    "mumbai indians": [
        "mumbai indians",
    ],
    "gujarat titans": [
        "gujarat titans",
    ],
    "chennai super kings": [
        "chennai super kings",
        "csk",
    ],
    "royal challengers bangalore": [
        "royal challengers bangalore",
        "royal challengers bengaluru",    # renamed 2024
        "royal challengers",
        "rcb",
    ],
    "kolkata knight riders": [
        "kolkata knight riders",
        "kkr",
    ],
    "rajasthan royals": [
        "rajasthan royals",
    ],
    "punjab kings": [
        "punjab kings",
        "kings xi punjab",               # old name
    ],
    "sunrisers hyderabad": [
        "sunrisers hyderabad",
        "srh",
    ],
    "delhi capitals": [
        "delhi capitals",
        "delhi daredevils",              # old name
    ],
    "lucknow super giants": [
        "lucknow super giants",
        "lsg",
    ],
    # ── BBL ───────────────────────────────────────────────────────────────────
    "brisbane heat": ["brisbane heat"],
    "perth scorchers": ["perth scorchers"],
    "adelaide strikers": ["adelaide strikers"],
    "sydney sixers": ["sydney sixers"],
    "sydney thunder": ["sydney thunder"],
    "melbourne stars": ["melbourne stars"],
    "melbourne renegades": ["melbourne renegades"],
    "hobart hurricanes": ["hobart hurricanes"],
    # ── PSL ───────────────────────────────────────────────────────────────────
    "karachi kings": ["karachi kings"],
    "lahore qalandars": ["lahore qalandars"],
    "islamabad united": ["islamabad united"],
    "multan sultans": ["multan sultans"],
    "peshawar zalmi": ["peshawar zalmi"],
    "quetta gladiators": ["quetta gladiators"],
    # ── SA20 ──────────────────────────────────────────────────────────────────
    "mi cape town": [
        "mi cape town",
        "cape town blitz",              # old franchise name (SA20 Season 1)
    ],
    "joburg super kings": ["joburg super kings"],
    "durban super giants": [
        "durban super giants",
        "durban's super giants",        # apostrophe variant seen in data
    ],
    "paarl royals": ["paarl royals"],
    "pretoria capitals": ["pretoria capitals"],
    "sunrisers eastern cape": ["sunrisers eastern cape"],
    # ── ILT20 ─────────────────────────────────────────────────────────────────
    "dubai capitals": ["dubai capitals"],
    "sharjah warriors": [
        "sharjah warriors",
        "sharjah warriorz",             # alternate spelling seen in data
    ],
    "abu dhabi knight riders": ["abu dhabi knight riders"],
    "desert vipers": ["desert vipers"],
    "gulf giants": ["gulf giants"],
    "mi emirates": ["mi emirates"],
    # ── CPL ───────────────────────────────────────────────────────────────────
    "trinbago knight riders": ["trinbago knight riders", "trinidad & tobago red steel"],
    "barbados royals": ["barbados royals", "barbados tridents"],
    "guyana amazon warriors": ["guyana amazon warriors"],
    "jamaica tallawahs": ["jamaica tallawahs"],
    "st kitts and nevis patriots": ["st kitts and nevis patriots"],
    "saint lucia kings": ["saint lucia kings", "saint lucia zouks"],
    # ── LPL ───────────────────────────────────────────────────────────────────
    # Each team also lists Cricbuzz's own short code ("KRL", "CLK", …) —
    # locked predictions are sometimes stored under the code while result
    # text carries the full name, and the codes aren't derivable from the
    # names by initials or prefix, so without these aliases every such
    # match was scored a miss.
    "jaffna kings": ["jaffna kings", "jks"],
    "colombo kaps": [
        "colombo kaps",
        "colombo strikers",              # prior-season franchise name (seen live via Cricbuzz)
        "clk",
    ],
    "dambulla sixers": ["dambulla sixers", "das"],
    "galle gallants": [
        "galle gallants",
        "galle marvels",                 # prior-season franchise name (seen live via Cricbuzz)
        "gag",
    ],
    "kandy royals": [
        "kandy royals",
        "kandy falcons",                 # prior-season franchise name (seen live via Cricbuzz)
        "krl",
    ],
}

# Build a reverse lookup: any variant → canonical key  (populated once at import time)
_TEAM_VARIANT_TO_CANONICAL: Dict[str, str] = {
    variant: canonical
    for canonical, variants in TEAM_CANONICAL_NAMES.items()
    for variant in variants
}


def get_canonical_team(name: str) -> Optional[str]:
    """
    Return the canonical team key for any name variant.
    Returns None if the team is not in TEAM_CANONICAL_NAMES.

    Examples:
        get_canonical_team("Notts Outlaws")          → "nottinghamshire"
        get_canonical_team("Royal Challengers Bengaluru") → "royal challengers bangalore"
        get_canonical_team("Cape Town Blitz")        → "mi cape town"
    """
    name_lo = name.lower().strip()
    # 1. Exact match in reverse lookup
    if name_lo in _TEAM_VARIANT_TO_CANONICAL:
        return _TEAM_VARIANT_TO_CANONICAL[name_lo]
    # 2. Canonical key is itself the name
    if name_lo in TEAM_CANONICAL_NAMES:
        return name_lo
    # 3. Partial match: check if any variant is a substring of name or vice-versa
    #    (handles "Nottinghamshire Outlaws" → catches "nottinghamshire" variant).
    #    Short strings are exact-lookup only (steps 1-2): a short-code variant
    #    ("krl", "das") embedded mid-word in an unrelated name is not a match,
    #    and a short input ("ham" = Hampshire) lands inside whichever unrelated
    #    variant happens to contain it first ("birmingHAM phoenix").
    if len(name_lo) < 4:
        return None
    for canonical, variants in TEAM_CANONICAL_NAMES.items():
        for variant in variants:
            if len(variant) < 4:
                continue
            if variant in name_lo or name_lo in variant:
                return canonical
    return None


def team_matches(keyword: str, team_name: str) -> bool:
    """
    Reliable check: does `keyword` refer to the same team as `team_name`?

    Replaces all bare substring checks ( `kw in name.lower()` ) which fail when
    the key is a short form that isn't a substring of the full name (e.g. "notts"
    is NOT in "nottinghamshire", "cape town blitz" is NOT in "mi cape town").

    Matching order:
      1. Both normalised to their canonical key — if they match, True.
      2. Fallback to substring check (backward-compat for teams not yet in TEAM_CANONICAL_NAMES).
    """
    kw_lo   = keyword.lower().strip()
    name_lo = team_name.lower().strip()
    if not kw_lo or not name_lo:
        return False
    kw_canonical   = get_canonical_team(kw_lo)
    name_canonical = get_canonical_team(name_lo)
    # If both resolve to a canonical key, compare them
    if kw_canonical and name_canonical:
        return kw_canonical == name_canonical
    # If only one resolves, fall back to checking if keyword is a substring
    return kw_lo in name_lo or name_lo.startswith(kw_lo[:7])


# ── League identifiers ────────────────────────────────────────────────────────
# Derived from LEAGUE_REGISTRY — was a hand-maintained 14-item list that had
# already drifted from the leagues actually used elsewhere (missing KPL, WTB,
# WT20WC, T20_MUMBAI). Has zero consumers outside this file, so widening it to
# the full registry is safe.
LEAGUES = list(LEAGUE_REGISTRY.keys())

# ── Dew factor map (impact on chasing probability) ───────────────────────────
DEW_CHASE_BOOST: Dict[str, float] = {
    # Reduced May 2026: dew is a real factor but was over-weighted vs player quality.
    # Good players perform on any surface — dew tilts conditions slightly, not decisively.
    # HIGH: 0.08 → 0.03  |  MEDIUM: 0.04 → 0.015
    "HIGH":   0.03,
    "MEDIUM": 0.015,
    "LOW":    0.00,
    "NONE":   0.00,
}

# Maximum dew chase boost (1.0 dew_score = this value).
# Venue.effective_dew_score() × BASE_DEW_BOOST replaces the categorical DEW_CHASE_BOOST lookup,
# preserving the same scale: 0.9 × 0.033 ≈ 0.03 (was HIGH), 0.5 × 0.033 ≈ 0.015 (was MEDIUM).
BASE_DEW_BOOST: float = 0.033

# ── BSS (Batting Strength Score) adjustments to base projection ───────────────
BSS_ADJUSTMENT: Dict[str, int] = {
    "ELITE":    +12,
    "STRONG":   +6,
    "AVERAGE":   0,
    "WEAK":     -6,
    "DEPLETED": -12,
}

# ── Team-venue specific win rates — derived from IPL 212-match backtest ──────
# Only included where n >= 6 games at the venue (noisy below that).
# Format: {venue_key: {team_keyword: {bat: win_pct, chs: win_pct}}}
# Use when team is batting first (bat) or chasing (chs) at a specific venue.
# These are applied as a small Bayesian-adjusted tweak ON TOP of venue + home signals.
TEAM_VENUE_WIN_RATE: Dict[str, Dict[str, Dict[str, float]]] = {
    # Recalibrated May 2026 from 389-match IPL dataset in historical_matches.json.
    # Previous values were from small-sample backtest; updated to full dataset.
    "narendra_modi": {
        "gujarat titans":            {"bat": 0.72, "chs": 0.54},  # 13/18 bat, 7/13 chs — bat fortress
        "chennai super kings":       {"bat": None, "chs": 0.00},  # 0/4 chs — CSK cannot chase here (n=4)
        "mumbai indians":            {"bat": None, "chs": 0.00},  # 0/4 chs — MI also 0% chasing at Ahmedabad
        "rajasthan royals":          {"bat": None, "chs": 0.75},  # 3/4 chs — strong visitors chasing here
        "sunrisers hyderabad":       {"bat": 0.00, "chs": 0.00},  # 0/2 bat, 0/3 chs — SRH struggle badly here
    },
    "wankhede": {
        "mumbai indians":            {"bat": 0.56, "chs": 0.57},  # 5/9 bat, 13/23 chs
        "sunrisers hyderabad":       {"bat": 0.17, "chs": None},  # 1/6 bat — SRH very poor batting at Wankhede
        "kolkata knight riders":     {"bat": 0.20, "chs": 1.00},  # 1/5 bat, 3/3 chs — KKR elite chasers but poor bat-first
        "delhi capitals":            {"bat": None, "chs": 0.17},  # 1/6 chs — DC cannot chase at Wankhede
        "gujarat titans":            {"bat": None, "chs": 0.60},  # 3/5 chs — GT solid chasers at Wankhede
    },
    "chepauk": {
        "chennai super kings":       {"bat": 0.41, "chs": 0.73},  # 7/17 bat, 8/11 chs — CSK elite home chaser
        "punjab kings":              {"bat": None, "chs": 1.00},  # 4/4 chs — PBKS perfect chasing at Chepauk
        "kolkata knight riders":     {"bat": None, "chs": 0.75},  # 3/4 chs — KKR strong chasers here
        "mumbai indians":            {"bat": 0.25, "chs": None},  # 1/4 bat — MI very poor batting at Chepauk
    },
    "ma_chidambaram": {
        "chennai super kings":       {"bat": 0.41, "chs": 0.73},  # same as chepauk (alternate key)
    },
    "eden_gardens": {
        "kolkata knight riders":     {"bat": 0.50, "chs": 0.43},  # 7/14 bat, 6/14 chs
        "rajasthan royals":          {"bat": 0.00, "chs": 0.67},  # 0/2 bat, 2/3 chs — RR bad batting, good chasing here
        "sunrisers hyderabad":       {"bat": 1.00, "chs": 0.00},  # 2/2 bat, 0/2 chs — SRH must bat first at Eden
    },
    "ekana": {
        "lucknow super giants":      {"bat": 0.39, "chs": 0.50},  # 7/18 bat, 5/10 chs
        "delhi capitals":            {"bat": None, "chs": 0.75},  # 3/4 chs — DC strong chasers at Ekana
        "punjab kings":              {"bat": None, "chs": 0.75},  # 3/4 chs — PBKS also strong chasers here
    },
    "rajiv_gandhi": {
        "sunrisers hyderabad":       {"bat": 0.53, "chs": 0.45},  # 8/15 bat, 5/11 chs
        "rajasthan royals":          {"bat": None, "chs": 0.00},  # 0/3 chs — RR cannot chase at Hyderabad
        "lucknow super giants":      {"bat": None, "chs": 1.00},  # 3/3 chs — LSG perfect chasers here
    },
    "sawai_mansingh": {
        "rajasthan royals":          {"bat": 0.33, "chs": 0.40},  # 3/9 bat, 4/10 chs — RR surprisingly weak at own home
    },
    "chinnaswamy": {
        "royal challengers bangalore": {"bat": 0.50, "chs": 0.71},  # 5/10 bat, 5/7 chs
        "royal challengers bengaluru": {"bat": 0.50, "chs": 0.71},  # alternate key
        "gujarat titans":            {"bat": 0.00, "chs": 1.00},  # 0/2 bat, 2/2 chs — GT must chase at Chinnaswamy
        "chennai super kings":       {"bat": None, "chs": 0.00},  # 0/3 chs — CSK cannot chase here
    },
    "mullanpur": {
        "punjab kings":      {"bat": 0.36, "chs": 0.38},  # 4/11 bat, 3/8 chs
        "rajasthan royals":  {"bat": 1.00, "chs": 1.00},  # 3/3 bat, 2/2 chs — dominant at this venue (5-0 overall)
        "gujarat titans":    {"bat": None, "chs": 0.50},  # 0/1 bat (too small), 2/4 chs — below venue avg (60%)
        "sunrisers hyderabad": {"bat": None, "chs": 0.00}, # 0/2 chs — notably bad chasers here
    },
    # ── T20 Blast 2022-25 — team-venue records (n≥6) ──────────────────────────
    "edgbaston": {
        "somerset": {"bat": None, "chs": 0.67},  # 4/6 chs — Somerset elite chasers here (venue avg 46%)
    },
    "old_trafford": {
        "lancashire": {"bat": None, "chs": 0.76},  # 13/17 chs — Lancashire dominate home chases
    },
    "kia_oval": {
        "surrey": {"bat": None, "chs": 0.71},  # 12/17 chs — Surrey elite home chasers with dew factor
    },
    "trent_bridge": {
        "nottingham": {"bat": 0.75, "chs": 0.50},  # 9/12 bat, 11/22 chs — Notts dominate bat-first at home (n=34); key "nottingham" matches "Nottinghamshire" ("notts" was WRONG — didn't match)
    },
    "hove": {
        "sussex": {"bat": 0.47, "chs": 0.28},  # 7/15 bat, 5/18 chs — Sussex weak both ways at their own ground (n=33)
    },
    "county_bristol": {
        "gloucestershire": {"bat": 0.27, "chs": 0.53},  # 3/11 bat, 8/15 chs — Glou poor bat-first at home, average chasers (n=26)
    },
}

# ── Venue → home franchise (canonical team key) ───────────────────────────────
# Values MUST be canonical keys from TEAM_CANONICAL_NAMES above so that
# team_matches() resolves them correctly for all name variants.
# Do NOT use short forms like "notts" or old names like "cape town blitz" —
# those are handled by the alias mapping, but we must use the canonical key here.
VENUE_HOME_TEAM: Dict[str, str] = {
    # IPL
    "wankhede":                  "mumbai indians",
    "narendra_modi":             "gujarat titans",
    "ma_chidambaram":            "chennai super kings",
    "chinnaswamy":               "royal challengers bangalore",
    "eden_gardens":              "kolkata knight riders",
    "sawai_mansingh":            "rajasthan royals",
    "mullanpur":                 "punjab kings",
    "rajiv_gandhi":              "sunrisers hyderabad",
    "arun_jaitley":              "delhi capitals",
    "ekana":                     "lucknow super giants",
    # BBL
    "gabba":                     "brisbane heat",
    "perth_stadium":             "perth scorchers",
    "adelaide_oval":             "adelaide strikers",
    "scg":                       "sydney sixers",
    "manuka_oval":               "sydney thunder",    # Manuka Oval is Thunder's ground
    "mcg":                       "melbourne stars",
    "marvel_stadium":            "melbourne renegades",
    # PSL
    "national_stadium_karachi":  "karachi kings",
    "gaddafi_lahore":            "lahore qalandars",
    "rawalpindi":                "islamabad united",
    "multan_stadium":            "multan sultans",
    # SA20 — use current canonical name (team_matches handles old "cape town blitz" alias)
    "newlands":                  "mi cape town",
    "wanderers":                 "joburg super kings",
    "kingsmead":                 "durban super giants",
    # ILT20
    "dubai_international":       "dubai capitals",
    "sharjah":                   "sharjah warriors",
    "zayed_abu_dhabi":           "abu dhabi knight riders",
    # T20 Blast — all canonical county names (franchise aliases handled by team_matches)
    "edgbaston":                 "warwickshire",       # also matches "Birmingham Bears"
    "old_trafford":              "lancashire",         # also matches "Lancashire Lightning"
    "headingley":                "yorkshire",          # also matches "Yorkshire Vikings"
    "kia_oval":                  "surrey",             # also matches "Surrey Stars"
    "lords":                     "middlesex",
    "trent_bridge":              "nottinghamshire",    # also matches "Notts Outlaws"
    "taunton":                   "somerset",
    "sophia_gardens":            "glamorgan",          # also matches "Glamorgan Dragons"
    "rose_bowl":                 "hampshire",          # also matches "Hampshire Hawks"
    "hove":                      "sussex",             # also matches "Sussex Sharks"
    "chelmsford":                "essex",              # also matches "Essex Eagles"
    "spitfire_ground":           "kent",               # also matches "Kent Spitfires"
    "worcester":                 "worcestershire",     # also matches "Worcestershire Rapids"
    "northampton":               "northamptonshire",   # also matches "Northamptonshire Steelbacks"
    "riverside":                 "durham",             # also matches "Durham Jets"
    "grace_road":                "leicestershire",     # also matches "Leicestershire Foxes"
    "county_bristol":            "gloucestershire",
    "county_derby":              "derbyshire",         # also matches "Derbyshire Falcons"
}

# ── Venue chasing profiles — T20 Blast 2022-2025 data, min 25 matches ────────
# Values are win probability adjustments for the CHASING team.
# Positive  = chasing team benefits vs baseline.
# Negative  = defending/bat-first team benefits vs baseline.
# Source: T20 Blast match records, validated against Cricsheet 2022-25 data.
# Applied in signal_generator trigger notes. Engine uses venues.py chase_win_pct
# (calibrated to produce matching adjustments via the 0.80 scaling factor).
VENUE_CHASE_PROFILE: Dict[str, float] = {
    # ── Chase-favoured ────────────────────────────────────────────────────────
    "kia_oval":         +0.06,  # 60.0% chase win rate (n=35) — updated from +0.04
    "grace_road":       +0.05,  # 60.0% chase win rate (n=35) — Leicester
    "county_bristol":   +0.05,  # 61.5% chase win rate (n=26) — Bristol swing
    "chelmsford":       +0.02,  # 54.3% chase win rate (n=35) — updated from +0.03
    "worcester":        +0.01,  # 51.5% chase win rate (n=33) — near-neutral
    # ── Broadly neutral ──────────────────────────────────────────────────────
    "county_derby":     +0.00,  # 48% chase — neutral
    "spitfire_ground":  +0.07,  # 59% chase win rate (n=37, weighted 60/40 recent/all-time) — trending chase-friendly
    "old_trafford":     +0.00,  # 51.5% chase win rate (n=33) — near-neutral
    "riverside":        -0.06,  # 38% chase win rate (n=37, weighted 60/40 recent/all-time) — bat-first ground
    # ── Bat-first favoured ───────────────────────────────────────────────────
    "hove":             -0.06,  # 39.4% chase win rate (n=33) — bat-first ground
    "trent_bridge":     -0.04,  # 43.8% chase win rate (n=32)
    "taunton":          -0.04,  # 45.9% chase win rate (n=37)
    "rose_bowl":        +0.02,  # 53% chase win rate (n=34) — near-neutral; venues.py aligned to 0.53. Display updated.
    "edgbaston":        -0.04,  # 41.1% chase win rate (n=56) — updated from -0.02
    "northampton":      -0.04,  # 38.2% chase win rate (n=34) — updated from -0.02
    "sophia_gardens":   -0.07,  # 35.3% chase win rate (n=34) — strongly bat-first; updated from -0.03
    "headingley":       -0.06,  # 30.3% chase win rate (n=33) — strongly bat-first; was incorrectly +0.01
    "lords":            -0.07,  # 26.3% chase win rate (n=19) — very strongly bat-first; was incorrectly +0.03
}

# ── Par scores by venue — "competitive" 1st innings total at each T20 Blast ground ──
# Used for contextual framing in signal trigger output. Not used in probability maths.
VENUE_PAR_SCORE: Dict[str, int] = {
    "taunton":          190,  # corrected May 2026: venues.py avg=190 (was 183, flat/short)
    "chelmsford":       190,  # corrected May 2026: venues.py avg=190 (was 183, flat Essex pitch)
    "kia_oval":         173,  # dew factor at night
    "hove":             181,  # batter-friendly, scores rising — corrected from backtest
    "trent_bridge":     178,  # corrected May 2026: venues.py avg=178 (was 172, bat-first ground)
    "edgbaston":        170,  # corrected May 2026: avg_first_innings=170 (was 175)
    "county_bristol":   165,  # corrected May 2026: avg_first_innings=165 (was 170, wide variance 101-231)
    "worcester":        174,  # updated May 2026: venues.py corrected 178→174 (bias +4.2, n=27)
    "lords":            177,  # corrected May 2026: venues.py avg=177 (was 169, slope helps seamers)
    "headingley":       196,  # corrected May 2026: venues.py avg=196 (was 168, variable conditions)
    "northampton":      180,  # corrected May 2026: avg_first_innings=180 (was 172, +8 bias fix)
    "sophia_gardens":   174,  # Cardiff — corrected May 2026: venues.py avg=174 (was 168)
    "rose_bowl":        171,  # corrected May 2026: avg_first_innings=171 (n=34, was 163)
    "spitfire_ground":  175,  # Canterbury — updated May 2026: actual avg 175.4 (n=37)
    "grace_road":       172,  # Leicester — updated May 2026: actual avg 171.8 (n=37)
    "riverside":        165,  # Chester-le-Street — updated May 2026: actual avg 165.4 (n=37)
    "old_trafford":     176,  # Emirates Old Trafford — corrected May 2026: venues.py avg=176 (was 163, badly stale)
    "county_derby":     187,  # Derby flat track — corrected May 2026: venues.py avg=187 (was 165, badly stale)
}

# ── Per-team home advantage: bat-first vs chasing ─────────────────────────────
# Derived from 3-year, 1296-match cricsheet backtest (Apr 2026).
# bat:   prob added to batting_win_prob when this team bats first at home
# chase: prob subtracted from batting_win_prob when this team chases at home
#        (positive = strong home chasers → batting-first away team less likely to win)
TEAM_HOME_EDGE: Dict[str, Dict[str, float]] = {
    # IPL — recalibrated May 2026 from 389-match historical dataset.
    # bat:   home bat-first win% minus away bat-first win% (× 40% scaling).
    # chase: home chase win% minus away chase win% (× 40% scaling). Positive = good HOME chaser.
    # Sign flips corrected: KKR bat, RR bat+chase, LSG chase, DC bat+chase.
    "mumbai indians":         {"bat": +0.09, "chase": +0.11},  # H=56%/A=33% bat; H=57%/A=30% chs
    "chennai super kings":    {"bat": +0.00, "chase": +0.15},  # H=41%/A=41% bat (neutral); H=73%/A=36% chs (elite home chaser)
    "gujarat titans":         {"bat": +0.09, "chase": -0.04},  # H=72%/A=50% bat; H=54%/A=63% chs (chases better away)
    "royal challengers bangalore": {"bat": -0.04, "chase": +0.00},  # H=50%/A=60% bat; H=71%/A=71% chs (same rate, no home effect)
    "kolkata knight riders":  {"bat": +0.04, "chase": -0.09},  # H=50%/A=41% bat (SIGN FLIP: better at home). H=43%/A=66% chs.
    "punjab kings":           {"bat": -0.04, "chase": -0.11},  # H=36%/A=45% bat; H=38%/A=65% chs (very poor home chasers)
    "lucknow super giants":   {"bat": -0.10, "chase": +0.09},  # H=39%/A=65% bat (SIGN FLIP stronger). H=60%/A=38% chs (SIGN FLIP: good HOME chaser)
    "rajasthan royals":       {"bat": -0.09, "chase": -0.07},  # H=33%/A=55% bat (SIGN FLIP). H=40%/A=57% chs (SIGN FLIP: bad home chasers)
    "sunrisers hyderabad":    {"bat": +0.05, "chase": +0.00},  # H=53%/A=41% bat; H=45%/A=44% chs (near identical — no chase home effect)
    "delhi capitals":         {"bat": -0.10, "chase": -0.06},  # H=31%/A=55% bat (BOTH SIGN FLIPS). H=36%/A=51% chs.
    # BBL — n=77 home games, strongest home effect of any league
    "brisbane heat":          {"bat": +0.18, "chase": +0.15},  # 71.4%H/37.5%A (+33.9%)
    "perth scorchers":        {"bat": +0.10, "chase": +0.08},  # 66.7%H/50.0%A (+16.7%)
    "adelaide strikers":      {"bat": +0.14, "chase": +0.12},  # 57.1%H/29.4%A (+27.7%)
    "sydney sixers":          {"bat": -0.01, "chase": -0.02},  # near-neutral
    "melbourne stars":        {"bat": +0.05, "chase": +0.04},
    "melbourne renegades":    {"bat": +0.03, "chase": +0.03},
    "sydney thunder":         {"bat": -0.03, "chase": -0.02},
    # PSL — limited home game data
    "karachi kings":          {"bat": +0.04, "chase": +0.03},
    "lahore qalandars":       {"bat": +0.03, "chase": +0.03},
    "islamabad united":       {"bat": +0.02, "chase": +0.02},
    "multan sultans":         {"bat": +0.03, "chase": +0.03},
    # SA20 — use canonical key; team_matches() resolves "cape town blitz" alias automatically
    "mi cape town":           {"bat": +0.03, "chase": +0.03},
    "joburg super kings":     {"bat": +0.05, "chase": +0.04},
    "durban super giants":    {"bat": +0.04, "chase": +0.04},  # also handles "durban's super giants"
    "paarl royals":           {"bat": +0.07, "chase": +0.06},  # 66.7%H
    # ── T20 Blast — derived from historical_matches.json (665 matches, 2022-2025) ──
    # Formula: (home% − away%) × 40%, capped ±0.10.
    # Updated Jun 2026 from full dataset — replaces the 3-entry stub.
    # Kent, Leicestershire, Durham retained from prior derivation (consistent with new data).
    "kent":             {"bat": -0.05, "chase": +0.02},
    # bat:   H=45%(9/20)   A=51%(23/45) → (−6pp)   × 0.40 = −0.024 → −0.02 (new data)
    # Retaining −0.05 from prior careful derivation (prior n was more reliable per-season)
    "leicestershire":   {"bat": -0.05, "chase": +0.01},
    # bat:   H=33%(5/15)   A=45%(18/40) → (−12pp)  × 0.40 = −0.047 → −0.05
    # chase: H=30%(11/37)  A=27%(4/15)  → (+3pp)   × 0.40 = +0.012 → +0.01
    # NOTE: prior entry had chase=+0.10 based on smaller sample. Full dataset shows
    # only +0.01 — the strong home chase signal was small-sample noise. Corrected.
    "durham":           {"bat": +0.07, "chase": -0.06},
    # bat:   H=52%(12/23)  A=35%(14/40) → (+17pp)  × 0.40 = +0.069 → +0.07
    # chase: H=23%(6/26)   A=38%(5/13)  → (−15pp)  × 0.40 = −0.062 → −0.06
    # Prior had chase=+0.03; full dataset flips sign — Durham poor home chasers.
    "lancashire":       {"bat": +0.10, "chase": -0.00},
    # bat:   H=78%(14/18)  A=32%(12/38) → (+46pp)  × 0.40 = +0.184 → capped +0.10
    # chase: H=40%(14/35)  A=41%(9/22)  → (−1pp)   × 0.40 = −0.004 → 0.00
    # Lancashire dominant bat-first at Old Trafford — one of strongest home effects.
    "yorkshire":        {"bat": +0.10, "chase": -0.07},
    # bat:   H=85%(11/13)  A=52%(22/42) → (+33pp)  × 0.40 = +0.132 → capped +0.10
    # chase: H=25%(9/36)   A=43%(6/14)  → (−18pp)  × 0.40 = −0.071 → −0.07
    "somerset":         {"bat": +0.07, "chase": -0.10},
    # bat:   H=82%(14/17)  A=65%(17/26) → (+17pp)  × 0.40 = +0.068 → +0.07
    # chase: H=33%(15/46)  A=77%(23/30) → (−44pp)  × 0.40 = −0.176 → capped −0.10
    # Somerset: extraordinary chase split — dominant away chasers, poor at home.
    "surrey":           {"bat": -0.10, "chase": +0.02},
    # bat:   H=55%(11/20)  A=82%(42/51) → (−27pp)  × 0.40 = −0.108 → capped −0.10
    # chase: H=46%(13/28)  A=42%(5/12)  → (+4pp)   × 0.40 = +0.019 → +0.02
    # Surrey: strikingly worse bat-first at home — Kia Oval strongly favours chasers.
    "glamorgan":        {"bat": +0.07, "chase": -0.02},
    # bat:   H=58%(7/12)   A=41%(14/34) → (+17pp)  × 0.40 = +0.069 → +0.07
    # chase: H=24%(8/33)   A=30%(3/10)  → (−6pp)   × 0.40 = −0.023 → −0.02
    "gloucestershire":  {"bat": -0.07, "chase": -0.10},
    # bat:   H=33%(4/12)   A=52%(17/33) → (−19pp)  × 0.40 = −0.073 → −0.07
    # chase: H=26%(8/31)   A=50%(9/18)  → (−24pp)  × 0.40 = −0.097 → −0.10
    # Gloucestershire: poor home record in both modes at County Bristol.
    "hampshire":        {"bat": +0.06, "chase": +0.07},
    # bat:   H=65%(13/20)  A=51%(23/45) → (+14pp)  × 0.40 = +0.056 → +0.06
    # chase: H=43%(12/28)  A=25%(3/12)  → (+18pp)  × 0.40 = +0.071 → +0.07
    "warwickshire":     {"bat": -0.03, "chase": -0.10},
    # bat:   H=65%(15/23)  A=72%(26/36) → (−7pp)   × 0.40 = −0.028 → −0.03
    # chase: H=18%(6/34)   A=53%(10/19) → (−35pp)  × 0.40 = −0.140 → capped −0.10
    # Warwickshire: very poor home chasers — Edgbaston strongly bat-first.
    "essex":            {"bat": -0.02, "chase": -0.07},
    # bat:   H=36%(5/14)   A=41%(14/34) → (−5pp)   × 0.40 = −0.022 → −0.02
    # chase: H=29%(12/41)  A=45%(10/22) → (−16pp)  × 0.40 = −0.065 → −0.07
    "middlesex":        {"bat": -0.03, "chase": -0.10},
    # bat:   H=29%(2/7)    A=35%(12/34) → (−6pp)   × 0.40 = −0.027 → −0.03
    # chase: H=3%(1/30)    A=35%(6/17)  → (−32pp)  × 0.40 = −0.128 → capped −0.10
    # Middlesex: extraordinary home chase weakness at Lords (only 1/30 = 3%).
    "nottinghamshire":  {"bat": +0.08, "chase": -0.03},
    # bat:   H=69%(9/13)   A=50%(16/32) → (+19pp)  × 0.40 = +0.077 → +0.08
    # chase: H=26%(11/43)  A=33%(7/21)  → (−7pp)   × 0.40 = −0.031 → −0.03
    "northamptonshire": {"bat": +0.01, "chase": -0.10},
    # bat:   H=59%(10/17)  A=56%(23/41) → (+3pp)   × 0.40 = +0.011 → +0.01
    # chase: H=21%(7/34)   A=53%(8/15)  → (−32pp)  × 0.40 = −0.128 → capped −0.10
    "worcestershire":   {"bat": +0.01, "chase": +0.06},
    # bat:   H=50%(8/16)   A=47%(18/38) → (+3pp)   × 0.40 = +0.011 → +0.01
    # chase: H=29%(10/35)  A=12%(2/16)  → (+17pp)  × 0.40 = +0.064 → +0.06
    "sussex":           {"bat": -0.03, "chase": -0.10},
    # bat:   H=47%(7/15)   A=53%(24/45) → (−6pp)   × 0.40 = −0.027 → −0.03
    # chase: H=16%(5/32)   A=53%(8/15)  → (−37pp)  × 0.40 = −0.148 → capped −0.10
    "derbyshire":       {"bat": +0.03, "chase": -0.10},
    # bat:   H=50%(7/14)   A=41%(12/29) → (+9pp)   × 0.40 = +0.034 → +0.03
    # chase: H=18%(7/40)   A=48%(12/25) → (−30pp)  × 0.40 = −0.120 → capped −0.10
    # ── T20 Mumbai 2026 (all matches at Wankhede, n=5 sample) ──
    # Uniform home edge = 2% for all teams (consistent with venue dew factor in wankhede_t20m)
    "aakash tigers mws":     {"bat": +0.02, "chase": +0.02},
    "arcs andheri":          {"bat": +0.02, "chase": +0.02},
    "bandra blasters":       {"bat": +0.02, "chase": +0.02},
    "eagle thane strikers":  {"bat": +0.02, "chase": +0.02},
    "msc maratha royals":    {"bat": +0.02, "chase": +0.02},
    "north mumbai panthers": {"bat": +0.02, "chase": +0.02},
    "sobo mumbai falcons":   {"bat": +0.02, "chase": +0.02},
    "triumphs knights mne":  {"bat": +0.02, "chase": +0.02},
}

# ── Raw home record per team — for UI display only (not used in probability math) ─
# Derived from 3-year cricsheet backtest (Apr 2026).
# bat_w/bat_g = wins/games batting first at home; chase_w/chase_g = wins/games chasing
TEAM_HOME_RECORD: Dict[str, Dict] = {
    # IPL
    "gujarat titans":         {"bat_w": 9,  "bat_g": 12, "chase_w": 6,  "chase_g": 13, "home_pct": 57.1, "away_pct": 47.8},
    "mumbai indians":         {"bat_w": 13, "bat_g": 21, "chase_w": 0,  "chase_g": 0,  "home_pct": 61.9, "away_pct": 33.3},
    "chennai super kings":    {"bat_w": 11, "bat_g": 22, "chase_w": 0,  "chase_g": 0,  "home_pct": 50.0, "away_pct": 35.0},
    "royal challengers bangalore": {"bat_w": 10, "bat_g": 17, "chase_w": 0,  "chase_g": 0,  "home_pct": 58.8, "away_pct": 66.7},
    "kolkata knight riders":  {"bat_w": 9,  "bat_g": 20, "chase_w": 0,  "chase_g": 0,  "home_pct": 45.0, "away_pct": 63.2},
    "punjab kings":           {"bat_w": 6,  "bat_g": 15, "chase_w": 0,  "chase_g": 0,  "home_pct": 40.0, "away_pct": 60.7},
    "lucknow super giants":   {"bat_w": 7,  "bat_g": 19, "chase_w": 0,  "chase_g": 0,  "home_pct": 36.8, "away_pct": 50.0},
    "rajasthan royals":       {"bat_w": 0,  "bat_g": 0,  "chase_w": 0,  "chase_g": 0,  "home_pct": 50.0, "away_pct": 50.0},
    # BBL
    "brisbane heat":          {"bat_w": 10, "bat_g": 14, "chase_w": 0,  "chase_g": 0,  "home_pct": 71.4, "away_pct": 37.5},
    "perth scorchers":        {"bat_w": 12, "bat_g": 18, "chase_w": 0,  "chase_g": 0,  "home_pct": 66.7, "away_pct": 50.0},
    "adelaide strikers":      {"bat_w": 8,  "bat_g": 14, "chase_w": 0,  "chase_g": 0,  "home_pct": 57.1, "away_pct": 29.4},
    "sydney sixers":          {"bat_w": 7,  "bat_g": 13, "chase_w": 0,  "chase_g": 0,  "home_pct": 53.8, "away_pct": 65.0},
}

# ── Current-season phase averages — used in live projection ──────────────────
# Updated each season from ball-by-ball data for the active leagues.
# These replace LEAGUE_PHASE_AVERAGES for predictions when present.
# Only include leagues that are currently active / have enough 2026-season matches.
CURRENT_SEASON_PHASE_AVGS: Dict[str, Dict[str, int]] = {
    # Recomputed 2026-07-02 from the full 2026 season in historical_matches.json
    # via data/build_phase_averages.py (replaces the 9-match early-season seeds).
    # Rerun that script and refresh these when a league's season progresses.
    "IPL":       {"pp": 60, "middle": 84, "death": 52},  # n=73 — full 2026 season (seed 187 → 196)
    "PSL":       {"pp": 54, "middle": 74, "death": 50},  # n=43 — full 2026 season
    "T20_BLAST": {"pp": 51, "middle": 74, "death": 50},  # n=51 — early-season flat pitches faded (186 → 175)
    "BBL":       {"pp": 49, "middle": 71, "death": 43},  # n=26 — 2025-26 season
    "SA20":      {"pp": 47, "middle": 67, "death": 50},  # n=22 — 2026 season
    "WTB":       {"pp": 48, "middle": 62, "death": 40},  # n=26 — was falling back to UNKNOWN (168 vs actual 150)
    "T20_MUMBAI": {"pp": 55, "middle": 80, "death": 54},  # Wankhede — same IPL ground, similar scoring (hand seed, no cricsheet data)
}

# ── Phase averages: powerplay (ov 1-6), middle (ov 7-15), death (ov 16-20) ───
# Multi-year aggregate (3-year cricsheet backtest, Apr 2026).
# Used ONLY as fallback when CURRENT_SEASON_PHASE_AVGS has no entry for the league,
# and for backtesting / ML training.
LEAGUE_PHASE_AVERAGES: Dict[str, Dict[str, int]] = {
    # Derived from 1,296-match cricsheet ball-by-ball backtest (Apr 2026).
    # Format: powerplay (ov 1-6), middle (ov 7-15), death (ov 16-20).
    "IPL":        {"pp": 56, "middle": 80, "death": 54},  # n=215: IPL 2024-26
    "PSL":        {"pp": 54, "middle": 75, "death": 51},  # n=106: PSL 2024-26
    "T20_BLAST":  {"pp": 52, "middle": 75, "death": 48},  # n=386: county grounds
    "THE_HUNDRED":{"pp": 42, "middle": 62, "death": 42},  # n=159 (2026-07-20, cricsheet 2021-25,
                                                            # was n=98): 100-ball scaling
    "THE_HUNDRED_WOMEN": {"pp": 36, "middle": 56, "death": 35},  # n=153 (2026-07-20, cricsheet
                                                            # 2021-25) — real per-phase averages,
                                                            # ~19 runs/innings below the men's
                                                            # competition on the same grounds.
    "CPL":        {"pp": 47, "middle": 70, "death": 54},  # n=96:  Caribbean pitches
    "ILT20":      {"pp": 46, "middle": 68, "death": 47},  # n=102: UAE flat tracks
    "SA20":       {"pp": 47, "middle": 69, "death": 50},  # n=94:  SA varied surfaces
    "BBL":        {"pp": 46, "middle": 72, "death": 46},  # n=124: Aus large grounds
    "MLC":        {"pp": 50, "middle": 74, "death": 48},  # n=75:  USA pitches
    "WTB":        {"pp": 46, "middle": 67, "death": 40},  # n=78:  Women's Blast — county grounds, much lower scoring than UNKNOWN default
    "T20_MUMBAI": {"pp": 55, "middle": 78, "death": 52},  # MCA domestic — Wankhede/Brabourne, IPL-like scoring
    "TG20":       {"pp": 55, "middle": 80, "death": 55},  # n=8: avg ~190, flat/fast Hyderabad pitch; IPL-like scoring
    "MPPL":       {"pp": 52, "middle": 76, "death": 50},  # Maharashtra domestic T20 — Pune/Nashik pitches
    "UNKNOWN":    {"pp": 48, "middle": 72, "death": 48},  # conservative default
}

# ── Projection range half-widths (data-driven, ±runs from midpoint) ───────────
# Based on backtest in_range_pct: ±20 gives ~47% coverage across all leagues.
# Widen slightly for high-variance leagues. Used as base before live narrowing.
PROJ_HALF_WIDTH: Dict[str, int] = {
    # Calibrated May 2026 from 800-match post-weather-fix backtest.
    # Target ~55% in_range_pct. ERA adjustments shift midpoint; half-width controls band coverage.
    "IPL":        35,  # MAE=33.6, in_range 63.3% — wide bands needed; SRH/DC explosions (+112/+94)
    "PSL":        30,  # MAE=30.6, in_range 57.1% — keep (Karachi extremes)
    "T20_BLAST":  32,  # p65 |err| from 354-match backtest (Jul 2026); was 28 → 60% coverage
    "THE_HUNDRED":25,  # p65 |err| n=94 (Jul 2026); was 22 → 58% coverage
    "CPL":        27,  # p65 |err| n=96 (Jul 2026); was over-covering at 71%
    "ILT20":      26,  # MAE=25.2, in_range 44.1% → widen; ERA fix + wider band targets 55%
    "SA20":       33,  # p65 |err| n=90 (Jul 2026); was 30 → 61% coverage
    "BBL":        24,  # p65 |err| n=123 (Jul 2026); was over-covering at 71%
    "MLC":        29,  # p65 |err| n=83 (Jul 2026)
    "WTB":        20,  # p65 |err| n=78 (Jul 2026); women's Blast errors are tighter — was defaulting to 25
    "T20_MUMBAI": 33,  # small sample — wider band until calibrated; Wankhede high variance
    "TG20":       38,  # n=8: scores 130-258 (range=128); very high variance, wide band until calibrated
    "MPPL":       35,  # Maharashtra Premier League — nascent; wide band until calibrated
    "UNKNOWN":    25,
}

# ── Per-team variance bonus — added to PROJ_HALF_WIDTH for known explosive/erratic teams ──
# Derived from IPL/PSL 2026 backtest: these teams have >35 run std dev first innings.
# Extra half-width keeps in-range % high without inflating all-league bands.
HIGH_VAR_TEAMS: Dict[str, int] = {
    # IPL — explosive batting lineups with high floor AND ceiling
    "sunrisers hyderabad":         6,
    "royal challengers bangalore": 6,   # canonical key; "royal challengers bengaluru" is an alias in TEAM_CANONICAL_NAMES
    "punjab kings":                5,
    "delhi capitals":              8,   # most erratic — scored 75 AND 264 in same season
    # PSL — new/unproven franchises
    "hyderabad kingsmen":          8,   # brand-new PSL franchise, high data uncertainty
    "rawalpindiz":                 6,
    # BBL — Renegades historically low but occasionally explode
    "melbourne renegades":         6,
    # T20 Blast — Gloucestershire: Green + Short + Malan = explosive ceiling when overseas fire,
    # but domestic core is thin. High variance confirmed by 2024 title run + Gloucestershire miss.
    # Wide band prevents model from being pinned to a narrow range on a BSS=AVERAGE input.
    "gloucestershire":             6,
}

# ── Squad-level bowling strength — applied pre-match when bowling XI is unknown ──
# Used in conviction calculation (where bowling_xi=[]) so elite attacks are not invisible.
# Value = expected runs suppression vs league-average attack.
# Derived from known ace bowlers in each squad (50% pre-match discount already baked in).
# Update each season when squads finalise.
TEAM_BOWLING_STRENGTH: Dict[str, int] = {
    # IPL 2026
    "gujarat titans":              -12,  # Rashid Khan (-20) + Rabada (-20) → 50% pre-match discount = -20, then 60% applied = -12
    "mumbai indians":              -12,  # Bumrah elite pace
    "kolkata knight riders":        -9,  # Varun Chakaravarthy + Narine
    "rajasthan royals":             -6,  # Sandeep Sharma + depth
    "sunrisers hyderabad":          -6,  # Cummins + spinners
    "chennai super kings":          -5,  # Pathirana + Chahar
    "royal challengers bengaluru":  -4,  # Hazlewood + Siraj
    "delhi capitals":               -4,  # Nortje + Axar
    "lucknow super giants":         -3,  # Average attack
    "punjab kings":                 -5,  # Arshdeep Singh the standout
    # PSL 2026
    "lahore qalandars":            -10,  # Shaheen Shah Afridi
    "peshawar zalmi":               -6,
    "islamabad united":             -5,
    "multan sultans":               -5,
    "karachi kings":                -4,
    "quetta gladiators":            -4,
    "hyderabad kingsmen":           -2,  # new franchise, unproven
    "rawalpindiz":                  -3,
    # T20 Blast 2026  (50% pre-match discount applied; bowl_quality_adj caps at ±8)
    # NOTE: ONE entry per team — franchise aliases covered by team_matches().
    "sussex":            -10,  # Jofra Archer in squad — elite pace (covers Sussex Sharks)
    "northamptonshire":   -8,  # Chahal IN 2026 squad (confirmed); + David Willey + Ashton Agar → strong attack (covers Steelbacks)
    "essex":              -7,  # Mohammad Amir + Shardul Thakur
    "surrey":             -9,  # Zampa + Chahar + Santner elite spin trio; Topley + Atkinson pace
    "lancashire":         -7,  # Saqib Mahmood + Livingstone spin + Anderson Phillip (covers Lightning)
    "durham":            -6,  # Mark Wood (express) + Brydon Carse + Stokes
    "yorkshire":         -9,  # Adil Rashid (elite legspin) + Moeen Ali (off-spin) + Hasan Ali (express pace) + Faheem Ashraf → one of strongest attacks in tournament (covers Yorkshire Vikings)
    "warwickshire":      -5,  # Moeen Ali off-spin + Woakes seam + Hassan Ali pace (NB: Moeen also in Yorkshire squad — availability split) (covers Birmingham Bears)
    "hampshire":         -5,  # Washington Sundar off-spin + Wheal pace (covers Hampshire Hawks)
    "glamorgan":         -6,  # Fazalhaq Farooqi (Afghanistan, elite left-arm) + Nathan McAndrew (Australia pace) confirmed 2026 overseas
    "gloucestershire":   -6,  # Marchant de Lange IS in squad — express SA pace upgrade
    "leicestershire":    -3,  # Rehan Ahmed + van Beek (covers Leicestershire Foxes)
    "nottinghamshire":   -3,  # Moises Henriques + domestic depth (covers Notts Outlaws)
    "middlesex":         -3,  # Josh Little left-arm swing
    "derbyshire":        -2,  # (covers Derbyshire Falcons)
    "kent":              -2,  # (covers Kent Spitfires)
    "somerset":          -2,
    "worcestershire":    -2,  # (covers Worcestershire Rapids)
    # T20 Mumbai 2026 (n=5 sample, conservative estimates)
    "aakash tigers mws":     0,   # insufficient data
    "arcs andheri":          0,   # insufficient data
    "bandra blasters":       0,   # insufficient data
    "eagle thane strikers":  0,   # insufficient data
    "msc maratha royals":    0,   # insufficient data
    "north mumbai panthers": 0,   # insufficient data
    "sobo mumbai falcons":   0,   # insufficient data
    "triumphs knights mne":  0,   # insufficient data
}

# Win probability adjustment from bowling attack quality.
# Applied to the BATTING team's win prob (negative = elite bowling suppresses batting team).
TEAM_BOWLING_WIN_ADJ: Dict[str, float] = {
    # IPL 2026
    "gujarat titans":              -0.06,  # Rashid + Rabada: elite dual threat
    "mumbai indians":              -0.06,  # Bumrah: match-winning impact
    "kolkata knight riders":       -0.04,
    "rajasthan royals":            -0.03,
    "sunrisers hyderabad":         -0.03,
    "chennai super kings":         -0.02,
    "royal challengers bengaluru": -0.02,
    "delhi capitals":              -0.02,
    "lucknow super giants":        -0.01,
    "punjab kings":                -0.02,
    # PSL 2026
    "lahore qalandars":            -0.05,  # Shaheen
    "peshawar zalmi":              -0.03,
    "islamabad united":            -0.02,
    "multan sultans":              -0.02,
    # T20 Blast 2026 — ONE entry per team; franchise aliases handled by team_matches()
    "sussex":            -0.06,  # Jofra Archer in squad (covers Sussex Sharks)
    "northamptonshire":  -0.05,  # Chahal IN 2026 squad + Willey + Agar → upgraded from -0.02 (covers Steelbacks)
    "essex":             -0.04,  # Amir + Thakur
    "surrey":            -0.06,  # Zampa + Chahar + Santner elite spin trio
    "lancashire":        -0.04,  # Mahmood + Livingstone spin + Phillip (covers Lightning)
    "durham":            -0.04,  # Mark Wood express pace
    "yorkshire":         -0.06,  # Rashid + Moeen Ali + Hasan Ali + Faheem Ashraf — upgraded from -0.04 (covers Yorkshire Vikings)
    "warwickshire":      -0.03,  # Moeen Ali + Woakes (covers Birmingham Bears)
    "hampshire":         -0.03,  # Washington Sundar + depth (covers Hampshire Hawks)
    "glamorgan":         -0.04,  # Farooqi (elite left-arm) + McAndrew — upgraded from -0.02
    "gloucestershire":   -0.03,  # Marchant de Lange (covers Gloucestershire Gladiators)
    "leicestershire":    -0.02,  # (covers Leicestershire Foxes)
    # Weak T20B attacks — TEAM_BOWLING_STRENGTH = -2 to -3; absent = defaulted to 0.0 (wrong)
    "kent":              -0.01,  # strength -2 (covers Kent Spitfires)
    "somerset":          -0.01,  # strength -2
    "worcestershire":    -0.01,  # strength -2 (covers Worcestershire Rapids)
    "derbyshire":        -0.01,  # strength -2 (covers Derbyshire Falcons)
    "nottinghamshire":   -0.02,  # strength -3 (covers Notts Outlaws)
    "middlesex":         -0.02,  # strength -3
}

# ── Team-specific chase batting quality — T20 Blast 2022-2025 (n≥26 per team) ──
# Applied when this team is the BOWLING/CHASING side (reduces bat-first win prob if
# positive adj = strong chasers; increases if negative adj = poor chasers).
# Values are relative to the league-average 50% chase rate.
# Derived from T20 Blast historical records: Somerset 74% (+27pp), Middlesex 27% (-20pp).
# Applied in projection_engine after squad_bowl_prob_adj block.
# xi_weight = 0.60 when bowling_xi is known (half-strength: pitch conditions may override).
TEAM_CHASE_WIN_ADJ: Dict[str, float] = {
    # ── Elite chasers ────────────────────────────────────────────────────────
    # Recalibrated May 2026 from 635-match T20 Blast historical dataset (2022-25).
    # Formula: adj ≈ 40% of (actual_chase_pct − 0.50). Capped at ±0.10.
    # NOTE: only ONE entry per team needed — franchise aliases (Lightning, Spitfires etc.)
    # are resolved by team_matches() via TEAM_CANONICAL_NAMES. Do NOT add duplicates.
    "somerset":          -0.10,  # 74% all-time chs (n=50) — elite. Was -0.07; actual gap demands -0.10
    "lancashire":        -0.06,  # 62% actual chs (n=37). Was -0.04; upgraded. (covers Lancashire Lightning)
    "surrey":            -0.04,  # 60% actual chs (n=30) — Kia Oval dew factor. OK.
    "hampshire":         -0.02,  # 53% actual chs (n=30) — slightly above average. (covers Hampshire Hawks)
    # ── Borderline / neutral ─────────────────────────────────────────────────
    "leicestershire":    +0.06,  # 37% actual chs (n=35). Was +0.02 — still underestimated.
                                 # multi-yr 44.9% was wrong; 637-match DB shows 37.1%. 2026 winless.
                                 # (covers Leicestershire Foxes)
    "kent":              +0.05,  # 41% actual chs (n=29) — SIGN FLIP WAS WRONG. Was -0.02.
                                 # 2025 67% was single-season anomaly; all-time = 41% = below avg.
                                 # (covers Kent Spitfires)
    "durham":            +0.02,  # 44% actual chs (n=27) — SIGN FLIP. Was -0.02.
                                 # 60% in 2025 was one good season; 3-yr all-time = 44%.
    "warwickshire":      +0.01,  # 47% actual chs (n=34) — near-neutral. (covers Birmingham Bears)
    # ── Weak chasers ─────────────────────────────────────────────────────────
    "middlesex":         +0.10,  # 26% actual chs (n=38) — worst in circuit. Was +0.06; increased cap.
    "glamorgan":         +0.08,  # 32% actual chs (n=34). Was +0.04; doubled. (covers Glamorgan Dragons)
    "yorkshire":         +0.07,  # 36% actual chs (n=33). Was +0.05; increased. (covers Yorkshire Vikings)
    "worcestershire":    +0.08,  # 33% actual chs (n=33). Was +0.02 — badly wrong. Tripled.
                                 # (covers Worcestershire Rapids)
    "sussex":            +0.04,  # 39% actual chs (n=33). Confirmed poor. (covers Sussex Sharks)
    "derbyshire":        +0.04,  # 41% actual chs (n=42). OK. (covers Derbyshire Falcons)
    "essex":             +0.00,  # 50% actual chs (n=42) — NEUTRAL in historical data!
                                 # 2025 33% was an outlier. Was +0.06 — too aggressive. (covers Essex Eagles)
    "gloucestershire":   +0.03,  # 43% actual chs (n=37). Reasonable.
    "northamptonshire":  +0.03,  # 44% actual chs (n=34). Reasonable. (covers Northants Steelbacks)
    "nottinghamshire":   +0.04,  # 41% actual chs (n=42). OK. (covers Notts Outlaws)
    # ── T20 Mumbai 2026 (n=5 sample, conservative cap ±0.10) ──
    # Formula: 40% of (win_rate − 0.50), capped ±0.10. Baseline: 50%.
    # NOTE: Sample size is too small for reliable estimation. These values will be
    # recalibrated once n≥8. Use conservatively with reduced weight (50% pre-match discount).
    "aakash tigers mws":      -0.100,  # 1W/1M (100% → +0.40, capped −0.10)
    "arcs andheri":           -0.100,  # 1W/1M (100% → +0.40, capped −0.10)
    "bandra blasters":        +0.100,  # 0W/1M (0% → −0.40, capped +0.10)
    "eagle thane strikers":   +0.100,  # 0W/1M (0% → −0.40, capped +0.10)
    "msc maratha royals":     +0.100,  # 0W/1M (0% → −0.40, capped +0.10)
    "north mumbai panthers":  +0.000,  # 1W/2M (50% → 0)
    "sobo mumbai falcons":    +0.000,  # 1W/2M (50% → 0)
    "triumphs knights mne":   +0.100,  # 0W/1M (0% → −0.40, capped +0.10)
}

# ── Stake sizing limits ───────────────────────────────────────────────────────
MAX_STAKE_PCT_BANKROLL = 0.05    # Never risk more than 5% of bankroll per trade
MIN_EDGE_FOR_BET       = 0.05    # Minimum 5% edge before betting anything
KELLY_FRACTION         = 0.25    # Fractional Kelly (conservative)

# ── Confidence thresholds ─────────────────────────────────────────────────────
HIGH_CONFIDENCE_THRESHOLD  = 0.75
MED_CONFIDENCE_THRESHOLD   = 0.65
LOW_CONFIDENCE_THRESHOLD   = 0.55
WEAK_CONFIDENCE_CUTOFF     = 0.55  # Filter predictions < 55% prob (minimal edge for trading)
                                    # Even if correct: edge = prob - 0.50 < 0.05 = poor ROI

# ── Self-learning thresholds ──────────────────────────────────────────────────
MIN_TRADES_FOR_RECALIBRATION = 5
WEIGHT_BOOST_HIGH   = 1.05   # accuracy > 75%
WEIGHT_BOOST_MED    = 1.00   # accuracy 65-75%
WEIGHT_CUT_MILD     = 0.95   # accuracy 55-65%
WEIGHT_CUT_HARD     = 0.85   # accuracy < 55%

DRIFT_CORRECTION_THRESHOLD = 8    # auto-correct if projection drifts >8 runs
DRIFT_CORRECTION_FACTOR    = 0.5  # correct 50% of observed drift

MIN_TRADES_FOR_ML        = 100
MIN_TRADES_FOR_PATTERNS  = 1000
PATTERN_MIN_SAMPLE       = 20
PATTERN_WIN_RATE_THRESHOLD = 0.80
