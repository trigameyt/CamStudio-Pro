"""A monotonic, non-bursting frame deadline clock for the 60 FPS output."""
from __future__ import annotations

import math


class FrameClock:
    def __init__(self, fps: float):
        if fps <= 0:
            raise ValueError("FPS must be positive")
        self.period = 1.0 / fps
        self.next_at = None

    def reset(self):
        self.next_at = None

    def due(self, now: float) -> bool:
        """One delivery at most. If blocked, skip expired ticks rather than burst."""
        if self.next_at is None:
            self.next_at = now
        if now + 1e-9 < self.next_at:
            return False
        steps = max(1, math.floor((now + 1e-9 - self.next_at) / self.period) + 1)
        self.next_at += steps * self.period
        return True
