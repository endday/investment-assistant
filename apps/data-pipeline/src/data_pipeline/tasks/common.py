from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from random import uniform
from typing import Callable, TypeVar

import pandas as pd

T = TypeVar("T")


@dataclass(slots=True)
class FetchResult:
    frame: pd.DataFrame
    failures: pd.DataFrame


class RateLimiter:
    """Thread-safe limiter for enforcing global request interval."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._next_allowed_at = 0.0

    @staticmethod
    def _next_interval(base_interval: float, jitter: float) -> float:
        safe_base = max(0.0, base_interval)
        safe_jitter = max(0.0, jitter)
        # Keep strict lower bound >= base_interval while still applying jitter.
        randomized = safe_base + uniform(-safe_jitter, safe_jitter)
        return max(safe_base, randomized)

    def acquire(self, base_interval: float = 0.8, jitter: float = 0.3) -> None:
        while True:
            with self._lock:
                now = time.monotonic()
                if now >= self._next_allowed_at:
                    interval = self._next_interval(base_interval, jitter)
                    self._next_allowed_at = now + interval
                    return
                sleep_for = self._next_allowed_at - now
            time.sleep(sleep_for)


def safe_call(
    func: Callable[[], T],
    retries: int = 3,
    delay: float = 1.5,
) -> tuple[T | None, str | None]:
    last_error: str | None = None
    for i in range(retries):
        try:
            return func(), None
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            time.sleep(delay * (i + 1))
    return None, last_error


def throttle_sleep(
    base_interval: float = 0.8,
    jitter: float = 0.3,
    rate_limiter: RateLimiter | None = None,
) -> None:
    if rate_limiter is not None:
        rate_limiter.acquire(base_interval=base_interval, jitter=jitter)
        return
    duration = max(0.0, base_interval + uniform(-jitter, jitter))
    if duration > 0:
        time.sleep(duration)
