"""
Shared league-from-title keyword detection.

Previously duplicated: dashboard/app.py and learning/outcomes_bridge.py each
independently maintained their own team-name keyword sets and matching
algorithm for the same job ("what league does this match title belong to").
They'd drifted apart in real, substantive ways — not just formatting, e.g.
outcomes_bridge.py's TG20 set was missing 3 of the 8 real teams (Warangal
Warriors, Medak Falcons, Palamuru Strikers) that dashboard/app.py had, while
dashboard/app.py's IPL set was missing several outcomes_bridge.py already had
(csk, rcb, kkr, lsg, srh, pbks). Consolidated here as the union of both, with
the more robust of the two matching algorithms (word-boundary-safe substring
matching + longest-keyword-wins ordering, from outcomes_bridge.py) — this
also structurally eliminates the whole "add a short keyword that collides
with an unrelated longer one, and now the wrong one wins because of if-chain
order" bug class dashboard/app.py needed manual reordering to work around
(TG20/MPPL's franchise names beating T20_BLAST's bare nicknames like
"falcons"/"hawks" only worked because those checks were manually placed
before T20_BLAST's in the old if-chain; longest-match-wins gets this right
automatically, regardless of dict iteration order).
"""
import re

LEAGUE_TEAM_KEYWORDS: dict[str, set[str]] = {
    "IPL": {
        "bengaluru", "chennai", "chennai super kings", "csk", "dc vs",
        "delhi capitals", "gt vs", "gujarat titans", "ipl", "kkr",
        "kolkata knight", "lsg", "lucknow", "lucknow super giants", "mi vs",
        "mumbai indians", "pbks", "punjab kings", "rajasthan royals", "rcb",
        "royal challengers", "rr vs", "srh", "sunrisers", "sunrisers hyderabad",
        "vs gt", "vs mi",
    },
    "PSL": {
        "hyderabad kingsmen", "islamabad", "islamabad united", "karachi kings",
        "lahore qalandars", "multan", "multan sultans", "pakistan super league",
        "peshawar", "peshawar zalmi", "psl", "quetta gladiators",
    },
    "T20_BLAST": {
        "bears", "derbyshire", "durham", "essex", "falcons", "foxes",
        "glamorgan", "gloucestershire", "hampshire", "hawks", "kent",
        "kent spitfires", "lancashire", "leicestershire", "middlesex",
        "northamptonshire", "northants", "nottinghamshire", "notts", "outlaws",
        "rapids", "somerset", "spitfires", "steelbacks", "surrey", "sussex",
        "t20 blast", "vikings", "vitality blast", "warwickshire",
        "worcestershire", "yorkshire",
    },
    "BBL": {
        "adelaide strikers", "bbl", "big bash league", "brisbane heat",
        "hobart hurricanes", "melbourne renegades", "melbourne stars",
        "perth scorchers", "sydney sixers", "sydney thunder",
    },
    "SA20": {
        "cape town", "cape town blitz", "durban", "durban strikers",
        "joburg super kings", "johannesburg super kings", "mi cape town",
        "paarl royals", "pretoria capitals", "sa20", "south africa t20",
        "stellenbosch tigers", "sunrisers eastern cape",
    },
    "ILT20": {
        "abu dhabi knight riders", "desert vipers", "dubai capitals",
        "gulf giants", "ilt20", "international league t20", "mi emirates",
        "sharjah warriors", "team abu dhabi",
    },
    "CPL": {
        "antigua", "barbados", "barbados royals", "caribbean",
        "caribbean premier league", "cpl", "guyana amazon",
        "guyana amazon warriors", "jamaica tallawahs", "st kitts",
        "st lucia kings", "st lucia zouks", "trinbago knight riders",
    },
    "THE_HUNDRED": {
        "birmingham phoenix", "london spirit", "manchester originals",
        "northern superchargers", "oval invincibles", "southern brave",
        "trent rockets", "welsh fire",
        # 2026 rebrands, confirmed real via live Cricbuzz data — same city/
        # ground, new IPL-owner-style brand, exact pattern already handled
        # for SA20 ("mi cape town"/"cape town blitz") and LPL (old+new names
        # both kept). Northern Superchargers (Headingley, Leeds) -> Sunrisers
        # Leeds; Oval Invincibles (The Oval, London) -> MI London; Manchester
        # Originals -> Manchester Super Giants. Without these, "sunrisers
        # leeds" matched nothing here and fell through to IPL's real
        # "sunrisers"/"sunrisers hyderabad" keyword instead (confirmed real,
        # 2026-07-26: corrupted THE_HUNDRED calibration rows into IPL's).
        "sunrisers leeds", "mi london", "manchester super giants",
    },
    "MLC": {
        "los angeles knight riders", "major league", "major league cricket",
        "mi new york", "mlc", "san francisco unicorns", "seattle orcas",
        "texas super kings", "washington freedom",
    },
    "TNPL": {
        "chepauk super gillies", "dindigul dragons", "lyca kovai kings",
        "naga tigers", "nellai royal kings", "ruby trichy warriors",
        "siechem madurai panthers", "tamil nadu premier", "tnpl",
    },
    "KPL": {
        "bengaluru blasters", "coastal kings", "coastal kings mangaluru",
        "gulbarga mystics", "hubli tigers", "kalyani bengaluru",
        "kalyani bengaluru blasters", "ksca", "maharaja", "maharaja trophy",
        "mysore warriors", "mysuru warriors", "shivamogga lions",
        "shivamogga yodhas",
    },
    "TG20": {
        "anurag nalgonda knights", "anvita khammam aces",
        "hyderabad e champions", "hyderabad e-champions", "karimnagar diamonds",
        "khammam aces", "medak falcons", "nalgonda knights",
        "palamuru strikers", "pranava ranga reddy risers", "ranga reddy risers",
        "telangana t20", "warangal warriors",
    },
    "MPPL": {
        "bhopal leopards", "bundelkhand bulls", "chambal ghariyals",
        "gwalior cheetahs", "indore pink panthers", "jabalpur royal lions",
        "madhya pradesh", "madhya pradesh premier", "malwa stallions",
        "rewa jaguars", "royal nimar eagles", "ujjain falcons",
    },
    "T20_MUMBAI": {
        "aakash tigers", "arcs andheri", "bandra blasters", "eagle thane",
        "eagle thane strikers", "maratha royals", "north mumbai panthers",
        "sobo", "sobo falcons", "sobo mumbai", "sobo mumbai falcons",
        "t20 mumbai", "triumph knights", "triumphs knights",
    },
    "LPL": {
        # Both the 2026 (6th-edition) franchise names and the prior-season
        # names still seen live via Cricbuzz for 3 of the 5 teams — same
        # rebrand gap SA20's "cape town blitz" / "mi cape town" alias covers.
        # Full two-word phrases only (never bare "falcons"/"kings"/"royals"),
        # so longest-match-wins resolves collisions against T20_BLAST's bare
        # "falcons" and other leagues' compound "*royals"/"*kings" the same
        # way TG20/MPPL's franchise names already do.
        "colombo kaps", "colombo strikers", "dambulla sixers", "galle gallants",
        "galle marvels", "jaffna kings", "kandy falcons", "kandy royals",
        "lanka premier league", "lpl",
    },
    "DPL": {
        # Full team-name phrases only, never bare "delhi" — IPL's Delhi
        # Capitals says "Delhi" constantly in results/commentary text, and
        # every one of these 8 teams has "Delhi" in its own name too. A bare
        # "delhi" keyword would misfile IPL Delhi Capitals rows into DPL (and
        # vice versa) via the same collision class already handled for
        # LPL/T20_BLAST above.
        "central delhi kings", "purani dilli", "south delhi superstarz",
        "east delhi riders", "west delhi lions", "new delhi tigers",
        "outer delhi warriors", "north delhi strikers",
        "delhi premier league", "dpl",
    },
}

# Countries whose women's teams play WT20WC/bilateral internationals — gates
# "India Women vs Australia Women"-style titles to WT20WC instead of WTB,
# since WTB reuses the exact same English county names as men's T20_BLAST and
# has no country names at all. Associate nations included: a qualifier between
# two associates (e.g. Netherlands vs UAE) has no full-member opponent to
# anchor on otherwise. Checked via kw_hit (word-boundary-safe) below, not a
# bare substring test — short entries like "india"/"kenya"/"japan" would
# otherwise be one new team/hint name away from a false positive; this isn't
# hypothetical; it's the exact "mi" in "birMIngham" bug class kw_hit exists
# to prevent everywhere else in this module.
WOMEN_INTL_HINTS = (
    "india", "australia", "england", "west indies", "south africa",
    "new zealand", "pakistan", "sri lanka", "bangladesh", "ireland",
    "scotland", "zimbabwe", "netherlands", "united arab emirates", "uae",
    "usa", "united states", "nepal", "papua new guinea", "namibia",
    "thailand", "japan", "vanuatu", "rwanda", "uganda", "kenya", "malaysia",
    "samoa",
)


def kw_hit(kw: str, text: str) -> bool:
    """Keyword match with word boundaries on both ends.

    Plain substring matching lets short fragments fire inside unrelated
    words — "mi" matched inside "birMIngham", "kent" would match inside a
    hypothetical "vaKENTa". Boundary anchors make every keyword match whole
    tokens only.
    """
    return re.search(r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])", text) is not None


def infer_league_from_title(title: str, extra: str = "") -> str:
    """Infer league from a match title, optionally supplemented by extra text
    (e.g. a result string like "The Blaze Women won by 9 wkts" for rows that
    lost their title but kept a result).

    Returns "UNKNOWN" when nothing matches — callers translate that to
    whatever their own no-match sentinel is (dashboard/app.py uses "OTHER").

    Women's check runs FIRST: "Surrey Women" contains "surrey", so the
    county keyword table would otherwise misfile every WTB row as men's
    T20_BLAST.

    THE_HUNDRED_WOMEN check runs before the WTB catch-all for the same
    reason WT20WC's country-name check does: Hundred Women's team names
    ("Southern Brave Women", "Sunrisers Leeds Women", ...) don't overlap
    WTB's bare English county names at all, but without this branch every
    Hundred Women's row silently landed in WTB anyway (confirmed real,
    2026-07-26 — corrupted WTB's own calibration curve with rows that were
    never WTB matches). Reuses THE_HUNDRED's own keyword set rather than a
    separate list, since the exact same team names apply with "Women"
    appended.

    Longest matching keyword wins (not first-match-in-map-order): this is
    what makes e.g. "Medak Falcons" (TG20, 14 chars) correctly beat the
    unrelated 7-char "falcons" (T20_BLAST nickname, e.g. Derbyshire Falcons)
    regardless of which league happens to be checked first, and similarly
    "sunrisers eastern cape" (SA20, 22 chars) beats "vs mi" (IPL, 5 chars) on
    a page mentioning both MI Cape Town and Sunrisers Eastern Cape.
    """
    t = (title + " " + extra).lower()
    if "women" in t:
        if any(kw_hit(c, t) for c in WOMEN_INTL_HINTS):
            return "WT20WC"
        if any(kw_hit(c, t) for c in LEAGUE_TEAM_KEYWORDS["THE_HUNDRED"]):
            return "THE_HUNDRED_WOMEN"
        return "WTB"
    best_league, best_len = "UNKNOWN", 0
    for league, keywords in LEAGUE_TEAM_KEYWORDS.items():
        for kw in keywords:
            if len(kw) > best_len and kw_hit(kw, t):
                best_league, best_len = league, len(kw)
    return best_league
