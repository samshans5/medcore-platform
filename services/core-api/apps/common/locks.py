from contextlib import contextmanager
import uuid
import redis
from config.settings import env

_RELEASE_LUA = """
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("del", KEYS[1])
else
    return 0
end
"""


class LockAcquisitionError(Exception):
    """Raised when a distributed lock cannot be acquired within timeout."""


def get_lock_redis() -> redis.Redis:
    return redis.from_url(env.REDIS_LOCK_URL, decode_responses=True)


@contextmanager
def distributed_lock(resource_key: str, ttl_ms: int = 5000, blocking_timeout_sec: float = 2.0):
    client = get_lock_redis()
    token = str(uuid.uuid4())
    lock = client.lock(
        name=f"lock:{resource_key}",
        timeout=ttl_ms / 1000.0,
        blocking=True,
        blocking_timeout=blocking_timeout_sec,
    )
    acquired = lock.acquire(token=token)
    if not acquired:
        raise LockAcquisitionError(f"Resource {resource_key} is currently locked.")
    try:
        yield token
    finally:
        client.eval(_RELEASE_LUA, 1, f"lock:{resource_key}", token)
