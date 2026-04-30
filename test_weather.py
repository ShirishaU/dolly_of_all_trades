"""Quick test: fetch live weather for key venues and show projection impact."""
from data.weather_client import fetch_weather, print_venue_weather, VENUE_CITY_MAP
from models.projection_engine import MatchData, calculate_projection

TEST_VENUES = [
    ("edgbaston",    "T20_BLAST"),
    ("headingley",   "T20_BLAST"),
    ("newlands",     "SA20"),
    ("wanderers",    "SA20"),
    ("mcg",          "BBL"),
    ("perth_stadium","BBL"),
]

def test_live_weather():
    print("\n" + "=" * 65)
    print("  LIVE WEATHER CHECK — OpenWeatherMap API")
    print("=" * 65)

    for venue_key, league in TEST_VENUES:
        print(f"\n  [{league}] {venue_key.upper()}")
        reading = fetch_weather(venue_key)
        if reading:
            print(f"    {reading}")
            swing_adj = reading.swing_adjustment()
            if swing_adj:
                print(f"    → Projection adjustment: {swing_adj:+d} runs")
            if reading.cape_doctor_active():
                print(f"    → Cape Doctor active! Wind: {reading.wind_kmh:.0f} km/h → -8 runs")
        else:
            print("    ✗ No data returned")

def test_projection_with_live_weather():
    print("\n" + "=" * 65)
    print("  PROJECTION ENGINE — auto-fetch live weather (Edgbaston)")
    print("=" * 65)

    match = MatchData(
        league="T20_BLAST",
        venue_key="edgbaston",
        batting_team="Warwickshire",
        bowling_team="Lancashire",
        batting_xi=["Player"] * 11,
        bowling_xi=["Player"] * 5,
        absent_players=[],
        batting_team_bss="AVERAGE",
        # weather_cloud_cover left at 0.0 → engine will auto-fetch live
    )

    from models.projection_engine import calculate_projection
    projection = calculate_projection(match)
    print(f"\n  {projection}")
    print("\n  Adjustments (including live weather):")
    for adj in projection.adjustments:
        print(f"    • {adj}")

if __name__ == "__main__":
    test_live_weather()
    test_projection_with_live_weather()
