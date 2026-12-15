import json
import logging
from contextlib import asynccontextmanager

from redis.asyncio import Redis
from redis.exceptions import RedisError

log = logging.getLogger("uvicorn.error")

KEEP_SECONDS = 24 * 60 * 60  # the numbers of a sentence never change, so a copy is good for a day
LOCK_SECONDS = 15            # longer than the longest call to Gemini, or a second request starts the same work
WAIT_SECONDS = 6             # nobody waits for somebody else longer than this


class QueryVectorStore:
    """Every Redis call of the meaning search is here. If Redis fails, we log it and go on without it."""

    def __init__(self, redis: Redis):
        self.redis = redis

    def key(self, sentence: str) -> str:
        return f"shopnest:query:{sentence.strip().lower()}"

    async def get(self, sentence: str) -> list[float] | None:
        try:
            saved = await self.redis.get(self.key(sentence))
        except RedisError as error:
            log.warning("Redis did not help, so we ask Gemini: %s", error)
            return None
        return json.loads(saved) if saved else None

    async def save(self, sentence: str, numbers: list[float]) -> None:
        try:
            await self.redis.set(self.key(sentence), json.dumps(numbers), ex=KEEP_SECONDS)
        except RedisError as error:
            log.warning("Redis did not save the numbers: %s", error)

    @asynccontextmanager
    async def one_at_a_time(self, sentence: str):
        """One lock for each sentence. One request goes in, the others with the same sentence wait at the door."""
        # redis-py does what we did by hand: SET NX with our own name, and a Lua script that checks the name to unlock.
        lock = self.redis.lock(f"{self.key(sentence)}:lock", timeout=LOCK_SECONDS, blocking_timeout=WAIT_SECONDS)
        try:
            mine = await lock.acquire()
        except RedisError as error:
            log.warning("No lock, because Redis did not help: %s", error)
            mine = False
        try:
            yield
        finally:
            if mine:
                try:
                    await lock.release()
                except RedisError as error:  # the lock ended while we worked, or Redis is gone
                    log.warning("The lock was not ours any more: %s", error)
