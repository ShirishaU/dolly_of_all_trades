"""
Dashboard Integration — toss-polling scheduler for live matches.
"""


class TossPollingManager:
    """
    Manages toss polling with retry logic.

    Polls every 5 minutes within 30 mins of match start
    until toss is detected.
    """

    def __init__(self):
        self.poll_intervals = {}  # match_id -> last_poll_time
        self.toss_detected = {}  # match_id -> bool
        self.poll_interval = 300  # 5 minutes

    def should_poll_toss(self, match_id: str, start_time_iso: str) -> bool:
        """
        Check if we should poll for toss.

        Returns True if:
        1. Within 30 mins of match start
        2. Toss not yet detected
        3. Last poll was >5 mins ago
        """

        # If toss already detected, don't poll again
        if self.toss_detected.get(match_id):
            return False

        # Check if within 30 min window
        try:
            from datetime import datetime as dt, timezone
            start = dt.fromisoformat(start_time_iso.replace("Z", "+00:00"))
            if start.tzinfo is None:
                start = start.replace(tzinfo=timezone.utc)
            now = dt.now(timezone.utc)
            secs_until_start = (start - now).total_seconds()

            # Within 30 mins of start
            in_window = -300 <= secs_until_start <= 1800

            if not in_window:
                return False

        except Exception:
            return False

        # Check polling interval
        last_poll = self.poll_intervals.get(match_id, 0)
        import time
        now = time.time()

        if (now - last_poll) < self.poll_interval:
            return False  # Too soon, already polled recently

        return True

    def record_poll(self, match_id: str):
        """Record that we polled for this match"""

        import time
        self.poll_intervals[match_id] = time.time()

    def record_toss_detected(self, match_id: str):
        """Record that toss was detected — stop polling"""

        self.toss_detected[match_id] = True


# Global instance
_toss_manager = None


def get_toss_manager() -> TossPollingManager:
    """Get singleton toss polling manager"""

    global _toss_manager
    if _toss_manager is None:
        _toss_manager = TossPollingManager()
    return _toss_manager
