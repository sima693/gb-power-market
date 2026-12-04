"""In-process sliding window. One API process, no shared store yet."""

import time
from collections import deque
from threading import Lock


class SlidingWindowLimiter:
    def __init__(self, limit: int, window_seconds: float = 60.0, clock=time.monotonic) -> None:
        self.limit = limit
        self.window = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = Lock()

    def allow(self, key: str) -> bool:
        now = self._clock()
        with self._lock:
            # Drop keys whose hits have all aged out, or the dict grows with every visitor.
            expired = []
            for name, hits in self._hits.items():
                while hits and now - hits[0] >= self.window:
                    hits.popleft()
                if not hits:
                    expired.append(name)
            for name in expired:
                del self._hits[name]
            hits = self._hits.setdefault(key, deque())
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            return True
