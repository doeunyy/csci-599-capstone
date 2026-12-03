"""Sliding-window request limits."""
import time
from collections import deque


class RateLimit:
    def __init__(self, limit: int, window_s: float):
        self.limit, self.window_s, self.hits = limit, window_s, deque()

    def allow(self) -> bool:
        now = time.monotonic()
        while self.hits and self.hits[0] <= now - self.window_s:
            self.hits.popleft()
        if len(self.hits) >= self.limit:
            return False
        self.hits.append(now)
        return True
