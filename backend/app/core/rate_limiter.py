"""Bounded in-memory sliding-window upload rate limiter for single-worker MVP.

Limitations:
- State lives in process memory only; multi-worker deployments do not share counters.
- Client IP buckets are shared by users behind the same NAT/campus/office IP.
- Arbitrary forwarded IP headers (e.g. X-Forwarded-For) are intentionally ignored.
"""

import math
import threading
import time
from collections import OrderedDict, deque


class UploadRateLimiter:
    """Thread-safe, bounded sliding-window rate limiter keyed by session and IP."""

    def __init__(
        self,
        *,
        max_requests: int = 5,
        window_seconds: int = 60,
        max_keys: int = 10_000,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._lock = threading.Lock()
        self._buckets: OrderedDict[str, deque[float]] = OrderedDict()

    def _prune_bucket(self, bucket: deque[float], cutoff: float) -> None:
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

    def _evict_if_needed(self, cutoff: float) -> None:
        if len(self._buckets) < self.max_keys:
            return
        empty_keys = [
            key
            for key, bucket in self._buckets.items()
            if not bucket or bucket[-1] <= cutoff
        ]
        for key in empty_keys:
            del self._buckets[key]
        while len(self._buckets) >= self.max_keys:
            self._buckets.popitem(last=False)

    def check_and_record(
        self,
        *,
        session_key: str,
        client_ip: str,
        now: float | None = None,
    ) -> tuple[bool, int]:
        """Check both session and client IP limits.

        Returns `(True, 0)` if allowed, or `(False, retry_after_seconds)` if limited.
        """
        current = time.monotonic() if now is None else now
        cutoff = current - self.window_seconds
        keys = (f"session:{session_key}", f"ip:{client_ip}")

        with self._lock:
            retry_after = 0
            for key in keys:
                bucket = self._buckets.get(key)
                if bucket is not None:
                    self._prune_bucket(bucket, cutoff)
                    if not bucket:
                        del self._buckets[key]
                        continue
                    if len(bucket) >= self.max_requests:
                        wait_seconds = math.ceil((bucket[0] + self.window_seconds) - current)
                        retry_after = max(retry_after, max(1, wait_seconds))

            if retry_after > 0:
                return False, retry_after

            for key in keys:
                if key not in self._buckets:
                    self._evict_if_needed(cutoff)
                    self._buckets[key] = deque()
                self._buckets[key].append(current)
                self._buckets.move_to_end(key)

            return True, 0

    def tracked_key_count(self) -> int:
        """Return the number of currently tracked rate-limiter keys."""
        with self._lock:
            return len(self._buckets)
