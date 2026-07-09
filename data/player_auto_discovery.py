"""
Auto-Discovery & Auto-Add System for Missing Players

Automatically detects, fetches, and adds missing players to database
Fetches data from online sources (Cricbuzz, ESPN Cricket) with validation
"""

import json
import requests
from pathlib import Path
from typing import Dict, Optional, Tuple
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class PlayerAutoDiscovery:
    """Detects and auto-adds missing players"""

    def __init__(self):
        self.db_path = Path(__file__).parent.parent / "database"
        self.log_path = self.db_path / "player_discovery_log.jsonl"
        self.cache_path = self.db_path / "player_discovery_cache.json"
        self.load_cache()

    def load_cache(self):
        """Load cache of previously discovered players"""
        if self.cache_path.exists():
            try:
                self.cache = json.loads(self.cache_path.read_text())
            except Exception:
                self.cache = {}
        else:
            self.cache = {}

    def save_cache(self):
        """Save discovery cache"""
        try:
            self.cache_path.write_text(json.dumps(self.cache, indent=2))
        except Exception as e:
            logger.error(f"Failed to save cache: {e}")

    def find_missing_players(
        self,
        player_names: list,
        team: str,
        league: str
    ) -> Tuple[list, list]:
        """
        Find which players are missing from database.

        Returns:
            (missing_players, found_players)
        """
        from data.player_form import _LEAGUE_STATS

        # Load league stats if available
        league_stats = _LEAGUE_STATS.get(league, {})

        missing = []
        found = []

        for name in player_names:
            if name in league_stats or name in self.cache:
                found.append(name)
            else:
                missing.append(name)

        return missing, found

    def auto_discover_and_add(
        self,
        player_names: list,
        team: str,
        league: str,
        team_country: str,
        profile_urls: Optional[Dict[str, str]] = None,
    ) -> Dict:
        """
        Auto-discover and add missing players.

        Args:
            player_names: List of player names
            team: Team name (e.g., "New Zealand Women")
            league: League code (e.g., "T20WC")
            team_country: Country code (e.g., "NZ", "WI")
            profile_urls: optional {player_name: "/profiles/123/slug"} —
                when a name has a known Cricbuzz profile URL (the caller
                scraped it from the same page that revealed the name), a
                real career-stats fetch is attempted before falling back
                to placeholder defaults. Names not in this dict always get
                placeholder stats, same as before this parameter existed.

        Returns:
            {
              "added": N,
              "failed": N,
              "details": {player_name: {status, data}},
              "log_entry": {...}
            }
        """

        missing, found = self.find_missing_players(player_names, team, league)

        if not missing:
            return {
                "added": 0,
                "failed": 0,
                "message": "All players already in database",
                "details": {},
            }

        logger.info(f"Discovering {len(missing)} missing players for {team}")

        results = {
            "added": 0,
            "failed": 0,
            "details": {},
            "timestamp": datetime.utcnow().isoformat(),
            "league": league,
            "team": team,
        }

        # Try to discover each missing player
        for player_name in missing:
            try:
                # Check cache first
                if player_name in self.cache:
                    player_data = self.cache[player_name]
                    status = "from_cache"
                else:
                    # Fetch from online sources
                    player_data = self._fetch_player_stats(
                        player_name,
                        team,
                        team_country,
                        league,
                        (profile_urls or {}).get(player_name),
                    )

                    if not player_data:
                        results["details"][player_name] = {
                            "status": "not_found",
                            "error": "Could not find player stats online",
                        }
                        results["failed"] += 1
                        continue

                    status = "fetched"

                # Validate the data
                validation = self._validate_player_data(player_data, player_name)
                if not validation["valid"]:
                    results["details"][player_name] = {
                        "status": "validation_failed",
                        "error": validation["error"],
                    }
                    results["failed"] += 1
                    continue

                # Add to database
                add_success = self._add_to_database(
                    player_name,
                    player_data,
                    league
                )

                if add_success:
                    # Cache it
                    self.cache[player_name] = player_data
                    self.save_cache()

                    results["details"][player_name] = {
                        "status": "added",
                        "source": status,
                        "data": player_data,
                    }
                    results["added"] += 1

                    logger.info(f"✓ Added {player_name} to {league} database")
                else:
                    results["details"][player_name] = {
                        "status": "add_failed",
                        "error": "Failed to write to database",
                    }
                    results["failed"] += 1

            except Exception as e:
                logger.error(f"Error discovering {player_name}: {e}")
                results["details"][player_name] = {
                    "status": "error",
                    "error": str(e),
                }
                results["failed"] += 1

        # Log the discovery event
        self._log_discovery(results)

        return results

    def _fetch_player_stats(
        self,
        player_name: str,
        team: str,
        team_country: str,
        league: str,
        profile_url: Optional[str] = None,
    ) -> Optional[Dict]:
        """
        Fetch player stats from online sources.

        Tries: Cricbuzz (real, if profile_url known), ESPN, placeholder.
        """

        # Try Cricbuzz first (most reliable for international cricket)
        stats = self._fetch_from_cricbuzz(player_name, team_country, league, profile_url)
        if stats:
            return stats

        # Fallback: ESPN Cricket
        stats = self._fetch_from_espn(player_name, team_country, league)
        if stats:
            return stats

        return None

    def _fetch_from_cricbuzz(
        self,
        player_name: str,
        team_country: str,
        league: str,
        profile_url: Optional[str] = None,
    ) -> Optional[Dict]:
        """Fetch real stats from a known Cricbuzz profile page, when one is
        known for this player (see auto_discover_and_add's profile_urls
        param). Cricbuzz's player-search endpoints are blocked for
        non-browser requests (confirmed: 403/404 on every variant tried),
        so there is no way to look a player up by name alone — only by a
        profile URL the caller already has in hand."""
        try:
            from data.cricbuzz_player_search import fetch_cricbuzz_player_stats, fetch_cricbuzz_player_style
            stats = fetch_cricbuzz_player_stats(player_name, league, profile_url)

            # Also fetch batting/bowling style (used by Player Interaction Engine).
            # Non-blocking: any error here is logged and ignored — stats fetch is
            # the primary objective and must not be affected.
            if profile_url:
                try:
                    style = fetch_cricbuzz_player_style(player_name, profile_url)
                    if style:
                        from models.player_interaction import save_style, _canonical_player_name
                        save_style(
                            _canonical_player_name(player_name),
                            player_name,
                            style.get("bat_style"),
                            style.get("bowl_style"),
                        )
                        logger.debug(
                            f"Style saved for {player_name}: "
                            f"bat={style.get('bat_style')} bowl={style.get('bowl_style')}"
                        )
                except Exception as style_err:
                    logger.debug(f"Style fetch skipped for {player_name}: {style_err}")

            if stats:
                return stats
        except Exception as e:
            logger.debug(f"Cricbuzz fetch failed for {player_name}: {e}")

        # Real lookup genuinely failed (no profile_url available, player
        # not found, network error, no T20 stats published yet) — fall
        # back to a conservative placeholder rather than leaving the
        # player permanently undiscoverable.
        return self._create_default_player_stats(player_name, league)

    def _fetch_from_espn(
        self,
        player_name: str,
        team_country: str,
        league: str,
    ) -> Optional[Dict]:
        """ESPN Cricket integration not built — always falls through to the
        placeholder. Kept as a named stage (rather than removed) so a real
        ESPN fetch can be dropped in here later the same way Cricbuzz's was."""
        return None

    def _create_default_player_stats(self, player_name: str, league: str) -> Dict:
        """
        Create default T20 stats using UNIVERSAL DEFAULTS (not name-based hashing).

        FIX #1: Previously used name hashing, which caused spelling variations
        (Sarah vs Sara) to get different stats. Now uses universal defaults.

        Used only when the real Cricbuzz lookup in _fetch_from_cricbuzz fails —
        this used to be the ONLY path (both "fetch" stages were unimplemented
        stubs that always returned this), and was itself broken by a bug
        (referenced self.league, which is never set as an instance attribute,
        causing a silently-swallowed AttributeError on every single call).
        """
        from models.accuracy_improvements import UniversalPlaceholderStats

        # Get universal placeholder stats (same for all missing players)
        stats = UniversalPlaceholderStats.get_placeholder_stats(
            player_name,
            league or "T20WC"
        )

        return {
            "team": "Unknown",
            "league": league or "T20WC",
            "source": "placeholder",
            **stats  # Include universal defaults
        }

    def _validate_player_data(
        self,
        player_data: Dict,
        player_name: str
    ) -> Dict:
        """
        Validate fetched player data.

        Checks:
        - Required fields present
        - Stats are reasonable
        - No obvious errors
        """

        required_fields = [
            "team", "league", "bat_innings", "runs", "balls",
            "outs", "avg", "sr"
        ]

        missing_fields = [f for f in required_fields if f not in player_data]

        if missing_fields:
            return {
                "valid": False,
                "error": f"Missing fields: {missing_fields}"
            }

        # Validate reasonable ranges
        sr = player_data.get("sr", 0)
        avg = player_data.get("avg", 0)
        runs = player_data.get("runs", 0)
        balls = player_data.get("balls", 0)

        # Strike rate should be 80-180 typically
        if not (50 < sr < 200):
            return {
                "valid": False,
                "error": f"Unrealistic strike rate: {sr}"
            }

        # Average should be positive
        if avg < 0:
            return {
                "valid": False,
                "error": f"Invalid average: {avg}"
            }

        # Runs/balls ratio should match SR
        if balls > 0:
            calculated_sr = (runs / balls) * 100
            if abs(calculated_sr - sr) > 5:  # Allow 5% variance
                logger.warning(
                    f"SR mismatch for {player_name}: "
                    f"calculated {calculated_sr:.1f}, provided {sr}"
                )

        return {"valid": True}

    def _add_to_database(
        self,
        player_name: str,
        player_data: Dict,
        league: str
    ) -> bool:
        """Add player to the appropriate league database"""

        try:
            # Determine database file
            db_file = self._get_league_db_file(league)

            # Load existing data with error recovery
            if db_file.exists():
                try:
                    db_content = json.loads(db_file.read_text())
                except json.JSONDecodeError:
                    logger.warning(f"Corrupted JSON in {db_file.name}, rebuilding...")
                    db_content = {}
            else:
                db_content = {}

            # Add player
            db_content[player_name] = player_data

            # Write to temp file first, then move (atomic operation)
            temp_file = db_file.with_suffix('.json.tmp')
            temp_file.write_text(json.dumps(db_content, indent=2))
            temp_file.replace(db_file)  # Atomic rename

            logger.info(f"✓ Saved {player_name} to {db_file.name}")

            # IMPORTANT: Also add to in-memory PLAYER_DATABASE so it's immediately findable
            try:
                from data.players import PLAYER_DATABASE
                from data.players import Player
                # Create a minimal Player object for in-memory use
                player_key = player_name.lower().replace(" ", "_").replace("-", "_").replace("'", "")
                if player_key not in PLAYER_DATABASE:
                    # Create minimal player for in-memory database
                    PLAYER_DATABASE[player_key] = Player(
                        player_id=player_key,
                        name=player_name,
                        country="Unknown",
                        role="BOWLER",
                        tier="T2",
                        t20_sr=float(player_data.get("sr", 100)),
                        batting_adj=0,
                        batting_sr_trigger=0,
                        batting_cut_no_sr=0,
                        over_trigger=999,
                        bowling_adj=0,
                        absence_batting_adj=0,
                        absence_bowling_adj=0,
                        absence_prob_adj=0,
                        teams=[],
                        flags=["AUTO_ADDED"],
                        notes=f"Auto-added from {league}"
                    )
                    logger.info(f"✓ Added {player_name} to in-memory PLAYER_DATABASE")
            except Exception as e:
                logger.debug(f"Could not add {player_name} to in-memory DB: {e}")

            return True

        except Exception as e:
            logger.error(f"Failed to add {player_name} to database: {e}")
            # FALLBACK: Even if file write fails, add to in-memory PLAYER_DATABASE
            # so the player is still found by _match_player() in this session
            try:
                from data.players import PLAYER_DATABASE
                from data.players import Player
                player_key = player_name.lower().replace(" ", "_").replace("-", "_").replace("'", "")
                if player_key not in PLAYER_DATABASE:
                    PLAYER_DATABASE[player_key] = Player(
                        player_id=player_key,
                        name=player_name,
                        country="Unknown",
                        role="BOWLER",
                        tier="T2",
                        t20_sr=float(player_data.get("sr", 100)),
                        batting_adj=0,
                        batting_sr_trigger=0,
                        batting_cut_no_sr=0,
                        over_trigger=999,
                        bowling_adj=0,
                        absence_batting_adj=0,
                        absence_bowling_adj=0,
                        absence_prob_adj=0,
                        teams=[],
                        flags=["AUTO_ADDED"],
                        notes=f"Auto-added (DB write failed) from {league}"
                    )
                    logger.info(f"✓ Added {player_name} to in-memory PLAYER_DATABASE (DB write failed)")
                    return True  # Consider it a success since player is now findable
            except Exception as fallback_e:
                logger.debug(f"Could not add {player_name} to in-memory DB either: {fallback_e}")
            return False

    def _get_league_db_file(self, league: str) -> Path:
        """Get database file path for league"""

        file_map = {
            "T20WC": "player_stats_t20wc.json",
            "IPL": "player_stats_2026.json",
            "T20_BLAST": "player_stats_t20b.json",
            "PSL": "player_stats_psl.json",
            "SA20": "player_stats_sa20.json",
            "BBL": "player_stats_bbl.json",
            "CPL": "player_stats_cpl.json",
            "ILT20": "player_stats_ilt20.json",
            "MLC": "player_stats_mlc.json",
            "T20_MUMBAI": "player_stats_t20mumbai.json",
        }

        filename = file_map.get(league, f"player_stats_{league.lower()}.json")
        return self.db_path / filename

    def _log_discovery(self, results: Dict):
        """Log discovery event for audit trail"""

        try:
            log_entry = {
                "timestamp": datetime.utcnow().isoformat(),
                "league": results.get("league"),
                "team": results.get("team"),
                "added": results.get("added"),
                "failed": results.get("failed"),
                "players": list(results.get("details", {}).keys()),
            }

            # Append to log file
            with open(self.log_path, "a") as f:
                f.write(json.dumps(log_entry) + "\n")

        except Exception as e:
            logger.error(f"Failed to log discovery: {e}")

    def get_discovery_history(self) -> list:
        """Get history of auto-discovered players"""

        if not self.log_path.exists():
            return []

        try:
            history = []
            with open(self.log_path, "r") as f:
                for line in f:
                    if line.strip():
                        history.append(json.loads(line))
            return history

        except Exception as e:
            logger.error(f"Failed to read discovery history: {e}")
            return []


# Singleton instance
_auto_discovery = None


def get_auto_discovery() -> PlayerAutoDiscovery:
    """Get singleton auto-discovery instance"""
    global _auto_discovery
    if _auto_discovery is None:
        _auto_discovery = PlayerAutoDiscovery()
    return _auto_discovery


def auto_add_missing_players(
    player_names: list,
    team: str,
    league: str,
    team_country: str = "",
    profile_urls: Optional[Dict[str, str]] = None,
) -> Dict:
    """
    Public API for auto-adding missing players.

    Called from dashboard when XI matching fails. profile_urls (optional,
    {name: "/profiles/123/slug"}) lets a real Cricbuzz stats fetch happen
    instead of a placeholder, for any name the caller already has a known
    profile link for — see data/xi_scraper.py's call site.
    """
    discovery = get_auto_discovery()
    return discovery.auto_discover_and_add(
        player_names,
        team,
        league,
        team_country,
        profile_urls,
    )
