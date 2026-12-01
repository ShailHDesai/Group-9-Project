"""Keeping request starts evenly spaced so we stay under Purdue's rate limit."""

import time


class Throttle:
    """Makes sure at least 60 / requests_per_minute seconds pass between request starts.

    Spacing calls evenly is simpler than counting a rolling window, and it also
    means a slow reply never causes a burst of catch-up calls afterwards.
    """

    def __init__(self, requests_per_minute):
        # Zero or less turns throttling off, which the dry run uses.
        self.gap = 60.0 / requests_per_minute if requests_per_minute > 0 else 0.0
        self._last_start = 0.0

    def wait(self):
        remaining = self._last_start + self.gap - time.monotonic()
        if remaining > 0:
            time.sleep(remaining)
        self._last_start = time.monotonic()
