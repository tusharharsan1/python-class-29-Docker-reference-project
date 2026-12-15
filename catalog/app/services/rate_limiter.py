import logging
from typing import Annotated

from fastapi import Depends, Header, Request
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.errors import TooManySearchesError
from app.core.security import current_user

log = logging.getLogger("uvicorn.error")

LIMIT = 5             # this many searches
WINDOW_SECONDS = 60   # in this much time


class RateLimiter:
    def __init__(self, redis: Redis):
        self.redis = redis

    async def seconds_to_wait(self, caller: str) -> int:
        """0 means go on. Any other number is how many seconds the caller must wait."""
        key = f"shopnest:rate:search:{caller}"
        try:
            count = await self.redis.incr(key)
            if count == 1:  # the first call of this minute starts the clock
                await self.redis.expire(key, WINDOW_SECONDS)
            return 0 if count <= LIMIT else max(1, await self.redis.ttl(key))
        except RedisError as error:
            log.warning("No limit for now, because Redis did not help: %s", error)
            return 0


async def optional_user(authorization: Annotated[str | None, Header()] = None) -> dict | None:
    """The search is open for everybody. A caller who sends a token must send a good one."""
    return await current_user(authorization) if authorization else None


async def limit_searches(request: Request, user: dict | None = Depends(optional_user)) -> None:
    caller = f"user:{user['sub']}" if user else f"ip:{request.client.host}"
    wait = await RateLimiter(request.app.state.redis).seconds_to_wait(caller)
    if wait:
        raise TooManySearchesError(wait)
