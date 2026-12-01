"""Fixed-window rate limits held in process memory (single API instance per deployment)."""

from __future__ import annotations

import threading
import time

from .errors import ApiError

_lock = threading.Lock()
_windows: dict[str, tuple[float, int]] = {}


def limit(key: str, max_events: int, window_seconds: int) -> None:
    current = time.monotonic()
    with _lock:
        start, count = _windows.get(key, (current, 0))
        if current - start >= window_seconds:
            start, count = current, 0
        if count >= max_events:
            retry = int(window_seconds - (current - start)) + 1
            raise ApiError(429, "rate_limited", "Run limit reached", f"Run limit reached. Try again after {retry} "
                           "seconds.", headers={"Retry-After": str(retry)})
        _windows[key] = (start, count + 1)


def reset() -> None:
    with _lock:
        _windows.clear()
