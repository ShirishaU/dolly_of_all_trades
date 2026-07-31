"""
Live weather fetcher using OpenWeatherMap API.
Provides cloud cover, humidity, wind speed for any venue city.
Used by the projection engine for T20 Blast, BBL, and SA20 conditions.
"""
import os
import time
from typing import Optional
from dataclasses import dataclass

from config import LEAGUE_REGISTRY

try:
    import requests
except ImportError:
    requests = None  # type: ignore

API_KEY = os.environ.get("OWM_API_KEY", "e51cd969f2bfc5fa4fa69eaaae759af2")
BASE_URL = "https://api.openweathermap.org/data/2.5/weather"

# Cache: avoid hammering the API — weather doesn't change ball-by-ball
_cache: dict = {}
CACHE_TTL_SECONDS = 600  # refresh every 10 minutes


@dataclass
class WeatherReading:
    city: str
    cloud_cover: float          # 0.0–1.0 (fraction)
    humidity_pct: float         # 0–100
    wind_kmh: float             # km/h
    temp_c: float
    description: str
    fetched_at: float           # unix timestamp

    def is_overcast(self) -> bool:
        return self.cloud_cover >= 0.70

    def is_partially_cloudy(self) -> bool:
        return 0.40 <= self.cloud_cover < 0.70

    def swing_adjustment(self) -> int:
        """T20 Blast / Hundred: runs to subtract based on cloud cover.
        Recalibrated May 2026: original -25 was too aggressive.
        Calibration event: Derbyshire scored 36/0 in 3 overs (12 RPO) under 100% cloud
        at Grace Road, LEICESTER (BUG-FIX: previous comment incorrectly said 'Derby').
        The match was Derbyshire vs Leicestershire at Grace Road on 22 May 2026 —
        Grace Road (grace_road key) in Leicester, not the County Ground Derby.
        -25 was fitted for extreme Manchester/October conditions; May average is milder.
        New scale applied uniformly to all English grounds: 90%+ cloud → -18, 70%+ → -12, 40%+ → -6.
        Note: Grace Road already has a high chase_win_pct (0.65) that partly captures
        conditions there; the weather adj is additive on top for overcast days.
        """
        if self.cloud_cover >= 0.90:
            return -18
        if self.cloud_cover >= 0.70:
            return -12
        if self.cloud_cover >= 0.40:
            return -6
        return 0

    def cape_doctor_active(self) -> bool:
        """Wind above 30 km/h at Cape Town = Cape Doctor."""
        return self.wind_kmh >= 30

    def __str__(self):
        return (
            f"{self.city}: {self.description} | "
            f"Cloud: {self.cloud_cover:.0%} | "
            f"Humidity: {self.humidity_pct:.0f}% | "
            f"Wind: {self.wind_kmh:.0f} km/h | "
            f"Temp: {self.temp_c:.1f}°C"
        )


# ── Venue key → city name for OWM API ────────────────────────────────────────
VENUE_CITY_MAP: dict[str, str] = {
    # T20 Blast
    "edgbaston":            "Birmingham,GB",
    "old_trafford":         "Manchester,GB",
    "the_oval":             "London,GB",
    "lords":                "London,GB",
    "headingley":           "Leeds,GB",
    "trent_bridge":         "Nottingham,GB",
    "county_ground_somerset": "Taunton,GB",
    "sophia_gardens":       "Cardiff,GB",
    "utilita_bowl":         "Southampton,GB",
    "spitfire_ground":      "Canterbury,GB",
    "grace_road":           "Leicester,GB",
    # The Hundred
    "lords_hundred":        "London,GB",
    "edgbaston_hundred":    "Birmingham,GB",
    "headingley_hundred":   "Leeds,GB",
    "trent_bridge_hundred": "Nottingham,GB",
    "the_oval_hundred":     "London,GB",
    "county_ground_hundred":"Bristol,GB",
    "old_trafford_hundred": "Manchester,GB",
    "utilita_bowl_hundred": "Southampton,GB",
    # SA20
    "newlands":             "Cape Town,ZA",
    "wanderers":            "Johannesburg,ZA",
    "kingsmead":            "Durban,ZA",
    "st_georges":           "Port Elizabeth,ZA",
    "supersport_park":      "Centurion,ZA",
    "diamond_oval":         "Kimberley,ZA",
    # BBL
    "mcg":                  "Melbourne,AU",
    "scg":                  "Sydney,AU",
    "gabba":                "Brisbane,AU",
    "perth_stadium":        "Perth,AU",
    "adelaide_oval":        "Adelaide,AU",
    "manuka_oval":          "Canberra,AU",
    "marvel_stadium":       "Melbourne,AU",
    "metricon_stadium":     "Gold Coast,AU",
    # IPL (informational — not used for projection adjustment)
    "chinnaswamy":          "Bangalore,IN",
    "arun_jaitley":         "Delhi,IN",
    "wankhede":             "Mumbai,IN",
    "eden_gardens":         "Kolkata,IN",
    "ekana":                "Lucknow,IN",
    "sawai_mansingh":       "Jaipur,IN",
    "narendra_modi":        "Ahmedabad,IN",
    "ma_chidambaram":       "Chennai,IN",
    "mullanpur":            "Mohali,IN",
    "himachal":             "Dharamsala,IN",
    "barsapara":            "Guwahati,IN",
    "rajiv_gandhi":         "Hyderabad,IN",
    # PSL
    "national_stadium_karachi": "Karachi,PK",
    "gaddafi_lahore":       "Lahore,PK",
    "rawalpindi":           "Rawalpindi,PK",
    "multan_stadium":       "Multan,PK",
    # ILT20
    "dubai_international":  "Dubai,AE",
    "sharjah":              "Sharjah,AE",
    "zayed_abu_dhabi":      "Abu Dhabi,AE",
    # CPL
    "brian_lara":           "San Fernando,TT",
    "kensington_oval":      "Bridgetown,BB",
    "providence":           "Georgetown,GY",
    "sabina_park":          "Kingston,JM",
    "darren_sammy":         "Gros Islet,LC",
    # MLC
    "grand_prairie":        "Grand Prairie,US",
    "church_street_park":   "Morrisville,US",
    "central_broward":      "Fort Lauderdale,US",
    # LPL — SW monsoon (May-Aug) hits the west coast/Colombo hardest; Hambantota
    # (south coast, dry zone) is a distinctly different profile — confirmed live,
    # 2026-07-19: Colombo/Dambulla/Pallekele all 100% overcast same-day, Hambantota
    # 5% cloud / clear. Kept separate rather than one blanket "Sri Lanka" entry.
    "premadasa":             "Colombo,LK",
    "sinhalese_sports_club": "Colombo,LK",
    "hambantota":            "Hambantota,LK",
    "dambulla":              "Dambulla,LK",
    "pallekele":             "Pallekele,LK",
}

# Leagues where weather meaningfully affects projection — derived from
# config.LEAGUE_REGISTRY (was a separately hand-maintained set here).
WEATHER_SENSITIVE_LEAGUES = {lg for lg, cfg in LEAGUE_REGISTRY.items() if cfg["weather_sensitive"]}


def fetch_weather(venue_key: str) -> Optional[WeatherReading]:
    """
    Fetch live weather for a venue. Returns cached result if fresh.
    Returns None if venue not mapped or API call fails.
    """
    if requests is None:
        print("  [weather] requests library not installed — run: pip install requests")
        return None

    city = VENUE_CITY_MAP.get(venue_key)
    if not city:
        return None

    # Return cached reading if still fresh
    cached = _cache.get(city)
    if cached and (time.time() - cached.fetched_at) < CACHE_TTL_SECONDS:
        return cached

    try:
        resp = requests.get(
            BASE_URL,
            params={"q": city, "appid": API_KEY, "units": "metric"},
            timeout=5,
        )
        resp.raise_for_status()
        data = resp.json()

        reading = WeatherReading(
            city=city,
            cloud_cover=data["clouds"]["all"] / 100.0,
            humidity_pct=data["main"]["humidity"],
            wind_kmh=data["wind"]["speed"] * 3.6,   # m/s → km/h
            temp_c=data["main"]["temp"],
            description=data["weather"][0]["description"].capitalize(),
            fetched_at=time.time(),
        )
        _cache[city] = reading
        return reading

    except Exception as e:
        print(f"  [weather] Failed to fetch weather for {city}: {e}")
        return None


def get_weather_for_match(venue_key: str, league: str) -> tuple[float, float]:
    """
    Returns (cloud_cover_fraction, wind_kmh) for plugging directly into MatchData.
    Returns (0.0, 0.0) if weather not relevant or unavailable.
    """
    if league not in WEATHER_SENSITIVE_LEAGUES:
        return 0.0, 0.0

    reading = fetch_weather(venue_key)
    if reading is None:
        return 0.0, 0.0

    return reading.cloud_cover, reading.wind_kmh


def print_venue_weather(venue_key: str):
    """Pretty-print current weather for a venue."""
    city = VENUE_CITY_MAP.get(venue_key, "Unknown")
    reading = fetch_weather(venue_key)
    if reading:
        print(f"  🌤  {reading}")
        if reading.is_overcast():
            print(f"      ⚠️  OVERCAST — swing/seam: -12 to -18 runs (T20 Blast adjustment)")
        elif reading.is_partially_cloudy():
            print(f"      ⚠️  PARTIAL CLOUD — some movement: -12 runs")
        if reading.cape_doctor_active():
            print(f"      💨 CAPE DOCTOR active ({reading.wind_kmh:.0f} km/h) — -8 runs at Newlands")
    else:
        print(f"  [weather] No data for venue '{venue_key}' (city: {city})")
