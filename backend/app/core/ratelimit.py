"""Fixed-window rate limiter backed by Redis, with an in-process fallback if Redis is unreachable."""
from __future__ import annotations

import logging
import threading
import time

import redis

from app.core.config import settings
from app.core.errors import RateLimited

log = logging.getLogger("app.ratelimit")
_PERIODS = {"second": 1, "minute": 60, "hour": 3600, "day": 86400}


def parse_rate(rate: str) -> tuple[int, int]:
    count, _, period = rate.partition("/")
    return int(count), _PERIODS[period.strip()]


class RateLimiter:
    def __init__(self, url: str):
        self._redis = redis.Redis.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5)
        self._local: dict[str, tuple[int, float]] = {}
        self._lock = threading.Lock()
        self._redis_ok = True
        self._next_redis_try = 0.0

    def hit(self, key: str, rate: str) -> tuple[bool, int]:
        limit, window = parse_rate(rate)
        bucket = f"rl:{key}:{int(time.time() // window)}"
        if self._redis_ok or time.time() > self._next_redis_try:
            try:
                pipe = self._redis.pipeline()
                pipe.incr(bucket)
                pipe.expire(bucket, window + 1)
                count = int(pipe.execute()[0])
                self._redis_ok = True
                return count <= limit, max(0, limit - count)
            except redis.RedisError as exc:  # degrade gracefully, keep limiting in-process
                if self._redis_ok:
                    log.warning("redis unavailable for rate limiting, using local fallback: %s", exc)
                self._redis_ok = False
                self._next_redis_try = time.time() + 30
        with self._lock:
            count, exp = self._local.get(bucket, (0, time.time() + window))
            count += 1
            self._local[bucket] = (count, exp)
            if len(self._local) > 50_000:
                now = time.time()
                self._local = {k: v for k, v in self._local.items() if v[1] > now}
        return count <= limit, max(0, limit - count)

    def reset(self) -> None:
        self._local.clear()
        try:
            for k in self._redis.scan_iter("rl:*"):
                self._redis.delete(k)
        except redis.RedisError:
            pass


limiter = RateLimiter(settings.redis_url)


def enforce(key: str, rate: str) -> None:
    ok, _ = limiter.hit(key, rate)
    if not ok:
        raise RateLimited("Too many requests. Please wait a moment and try again.")
