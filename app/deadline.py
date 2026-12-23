"""A run's time limit (GROWTH_PLAN.md §13.1 #5).

The automation tick runs inside a GitHub Actions job with a hard timeout. A Deadline,
set when the tick starts (TICK_DEADLINE_MIN), lets optional steps (insights, trend scans,
backfills, library growth, comment replies) skip themselves when the run is long, and
lets container polling stop before the job is killed. Publishing a due reel never
waits on it.
"""

from __future__ import annotations

import time
from typing import Callable


class Deadline:
    """A limit measured on a monotonic clock. ``minutes`` of 0 or less (or None) means none."""

    def __init__(self, minutes: float | None, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        try:
            value = float(minutes or 0)
        except (TypeError, ValueError):
            value = 0.0
        self.minutes = value if value > 0 else 0.0
        self.ends: float | None = clock() + self.minutes * 60 if self.minutes else None

    @property
    def limited(self) -> bool:
        return self.ends is not None

    def left(self) -> float:
        """Seconds left (never negative); infinity without a limit."""

        if self.ends is None:
            return float("inf")
        return max(0.0, self.ends - self._clock())

    def passed(self, margin: float = 0.0) -> bool:
        """True once no more than ``margin`` seconds are left."""

        return self.ends is not None and self.left() <= margin

    def budget(self, seconds: float | None, margin: float = 0.0) -> float | None:
        """``seconds`` capped to the time left less ``margin`` (never negative).

        ``seconds`` None means no budget of its own: then the cap alone, or None
        without a limit."""

        if self.ends is None:
            return seconds
        room = max(0.0, self.left() - margin)
        return room if seconds is None else min(float(seconds), room)


NO_DEADLINE = Deadline(None)
