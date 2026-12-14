import threading
import time
from typing import Optional

PENDING_MARKER = "__pending__"


class InMemoryStore:
    """Dev/test only. Not shared across processes."""

    def __init__(self):
        self._data: dict[str, tuple[str, float]] = {}
        self._lock = threading.Lock()

    def claim(self, key: str, ttl: int) -> bool:
        with self._lock:
            now = time.time()
            cur = self._data.get(key)
            if cur and cur[1] > now:
                return False
            self._data[key] = (PENDING_MARKER, now + ttl)
            return True

    def get(self, key: str) -> Optional[str]:
        cur = self._data.get(key)
        if cur and cur[1] > time.time():
            return cur[0]
        return None

    def set(self, key: str, value: str, ttl: int) -> None:
        with self._lock:
            self._data[key] = (value, time.time() + ttl)

    def release(self, key: str) -> None:
        with self._lock:
            self._data.pop(key, None)


class RedisStore:
    def __init__(self, url: str):
        import redis

        self.r = redis.Redis.from_url(url, decode_responses=True)

    def claim(self, key: str, ttl: int) -> bool:
        return bool(self.r.set(f"idem:{key}", PENDING_MARKER, nx=True, ex=ttl))

    def get(self, key: str) -> Optional[str]:
        return self.r.get(f"idem:{key}")

    def set(self, key: str, value: str, ttl: int) -> None:
        self.r.set(f"idem:{key}", value, ex=ttl)

    def release(self, key: str) -> None:
        self.r.delete(f"idem:{key}")


def make_store(redis_url: str):
    return RedisStore(redis_url) if redis_url else InMemoryStore()
