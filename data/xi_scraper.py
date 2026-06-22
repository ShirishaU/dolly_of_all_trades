"""
Scrape Playing XI from Cricbuzz match pages.
XI is embedded in JSON within the page HTML, not available via API.
"""

import requests
import re
from typing import Dict, List


def scrape_xi_from_cricbuzz(match_id: int) -> Dict:
    """
    Scrape playing XI from Cricbuzz match page.

    Returns:
        {
            "team_a": "Team Name",
            "xi_a": ["Player1", "Player2", ...],
            "team_b": "Team Name",
            "xi_b": ["Player1", "Player2", ...],
            "success": True/False
        }
    """

    # Build URL - match_id is enough
    url = f"https://www.cricbuzz.com/live-cricket-scores/{match_id}/"

    try:
        # Fetch page
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()

        html = response.text

        # Extract team1 data from embedded JSON
        team1_match = re.search(
            r'"team1":\{"id":(\d+),"name":"([^"]+)"[^}]*"playerDetails":\[(.*?)\]',
            html,
            re.DOTALL
        )

        team2_match = re.search(
            r'"team2":\{"id":(\d+),"name":"([^"]+)"[^}]*"playerDetails":\[(.*?)\]',
            html,
            re.DOTALL
        )

        if not (team1_match and team2_match):
            return {"success": False, "error": "Could not find team data in page"}

        # Extract player names from JSON
        def extract_players(json_str: str) -> List[str]:
            """Extract player names from playerDetails JSON."""
            players = re.findall(r'"name":"([^"]+)"', json_str)

            # Filter out non-player entries and duplicates
            players = [p.strip() for p in players if p.strip()]

            # Remove roles like "(c)", "(w)", etc. if present
            players = [re.sub(r'\s*\([^)]*\)', '', p) for p in players]

            # Take first 11 (playing XI)
            return players[:11]

        team1_name = team1_match.group(2)
        team1_xi = extract_players(team1_match.group(3))

        team2_name = team2_match.group(2)
        team2_xi = extract_players(team2_match.group(3))

        # Verify we got valid XI (11 players each)
        if len(team1_xi) < 11 or len(team2_xi) < 11:
            return {
                "success": False,
                "error": f"Incomplete XI: {team1_name}={len(team1_xi)}, {team2_name}={len(team2_xi)}"
            }

        return {
            "success": True,
            "team_a": team1_name,
            "xi_a": team1_xi,
            "team_b": team2_name,
            "xi_b": team2_xi,
        }

    except Exception as e:
        return {"success": False, "error": str(e)}


def save_scraped_xi_to_outcomes(match_id: int, xi_data: Dict) -> bool:
    """
    Update outcomes.json with scraped XI data.

    Returns: True if successful, False otherwise
    """
    import json
    from pathlib import Path

    if not xi_data.get("success"):
        return False

    try:
        outcomes_file = Path(__file__).parent.parent / "database" / "outcomes.json"

        # Load outcomes
        with open(outcomes_file) as f:
            outcomes = json.load(f)

        # Find and update match
        for match in outcomes:
            if int(match.get("match_id", 0)) == match_id:
                match["team1_xi"] = xi_data["xi_a"]
                match["team1_xi_count"] = len(xi_data["xi_a"])
                match["team2_xi"] = xi_data["xi_b"]
                match["team2_xi_count"] = len(xi_data["xi_b"])

                # Save
                with open(outcomes_file, "w") as f:
                    json.dump(outcomes, f, indent=2)

                return True

        return False

    except Exception:
        return False
