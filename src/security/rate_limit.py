"""Thread-safe in-memory sliding-window rate limiter for FastAPI endpoints."""

import threading
import time
from collections import OrderedDict, deque


class SlidingWindowRateLimiter:
    """Per-client sliding-window rate limiter with bounded key capacity."""

    def __init__(self, max_requests_per_minute: int = 300, max_clients: int = 10000):
        self.max_requests = max_requests_per_minute
        self.max_clients = max_clients
        self._hits: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = threading.Lock()

    def allow(self, client_key: str) -> bool:
        if self.max_requests <= 0:
            return True
        now = time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            q = self._hits.get(client_key)
            if q is None:
                if len(self._hits) >= self.max_clients:
                    self._evict_stale(cutoff)
                q = deque()
                self._hits[client_key] = q
            else:
                self._hits.move_to_end(client_key)

            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= self.max_requests:
                return False
            q.append(now)
            return True

    def _evict_stale(self, cutoff: float) -> None:
        stale_keys = [k for k, dq in self._hits.items() if not dq or dq[-1] < cutoff]
        for k in stale_keys:
            del self._hits[k]
        while len(self._hits) >= self.max_clients:
            self._hits.popitem(last=False)
