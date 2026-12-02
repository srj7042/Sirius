import time
from collections import OrderedDict, deque
from typing import Deque

from fastapi import HTTPException, Request, status

from app.core.config import get_settings


class RateLimiter:
    """Sliding-window rate limiter using Redis when available with bounded LRU in-memory fallback."""

    def __init__(self, max_requests: int = 120, window_seconds: int = 60, max_buckets: int = 5000) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_buckets = max_buckets
        self._local_buckets: OrderedDict[str, tuple[Deque[float], float]] = OrderedDict()
        self._redis = None
        self._redis_checked = False

    def _get_redis(self):
        if self._redis_checked:
            return self._redis
        self._redis_checked = True
        try:
            import redis

            settings = get_settings()
            client = redis.from_url(settings.REDIS_URL, socket_connect_timeout=0.5, socket_timeout=0.5)
            client.ping()
            self._redis = client
        except Exception:
            self._redis = None
        return self._redis

    def _prune_local(self, now: float) -> None:
        # Remove expired buckets from the oldest end first
        expired = [k for k, (_, exp) in self._local_buckets.items() if exp <= now]
        for k in expired:
            self._local_buckets.pop(k, None)
        while len(self._local_buckets) >= self.max_buckets:
            self._local_buckets.popitem(last=False)

    def check(self, key: str, max_requests: int | None = None, window_seconds: int | None = None) -> None:
        limit = max_requests or self.max_requests
        window = window_seconds or self.window_seconds
        now = time.time()

        r = self._get_redis()
        if r is not None:
            try:
                pipe = r.pipeline()
                bucket_key = f"sirius:rl:{key}"
                pipe.zremrangebyscore(bucket_key, 0, now - window)
                pipe.zadd(bucket_key, {f"{now}:{id(pipe)}": now})
                pipe.zcard(bucket_key)
                pipe.expire(bucket_key, window + 1)
                _, _, count, _ = pipe.execute()
                if count > limit:
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail="Rate limit exceeded. Please try again shortly.",
                    )
                return
            except HTTPException:
                raise
            except Exception:
                pass

        self._prune_local(now)
        if key in self._local_buckets:
            bucket, _ = self._local_buckets[key]
            self._local_buckets.move_to_end(key)
        else:
            bucket = deque()

        cutoff = now - window
        while bucket and bucket[0] < cutoff:
            bucket.popleft()

        if len(bucket) >= limit:
            self._local_buckets[key] = (bucket, now + window)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please try again shortly.",
            )

        bucket.append(now)
        self._local_buckets[key] = (bucket, now + window)


rate_limiter = RateLimiter(max_requests=180, window_seconds=60)


async def enforce_rate_limit(request: Request, scope: str = "api", limit: int = 180, window: int = 60) -> None:
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check(f"{scope}:{client_ip}", max_requests=limit, window_seconds=window)
