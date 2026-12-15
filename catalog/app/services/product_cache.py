import logging
import random
from uuid import UUID

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.schemas.product import ProductOut

log = logging.getLogger("uvicorn.error")  # so the warning shows in SERVER

LIFE_SECONDS = 600     # a product stays in Redis for ten minutes
NOTHING = "{}"         # what we save when there is no such product
NOTHING_SECONDS = 60   # and it stays for one minute only


class ProductCache:
    """All the talk with Redis about products is in this one class."""

    def __init__(self, redis: Redis):
        self.redis = redis

    def key(self, product_id: UUID) -> str:
        return f"shopnest:product:{product_id}"

    async def ask(self, question):
        """Send one question to Redis. If Redis fails, write one line in the log and go on as if it had nothing."""
        try:
            return await question
        except RedisError as error:
            log.warning("Redis did not help, so we go on without it: %s", error)
            return None

    async def get(self, product_id: UUID) -> dict | None:
        """None means Redis has nothing. An empty dict means we know that there is no such product."""
        text = await self.ask(self.redis.get(self.key(product_id)))
        if text is None:
            return None
        if text == NOTHING:
            return {}
        return ProductOut.model_validate_json(text).model_dump()

    async def save(self, product_id: UUID, product: dict) -> None:
        if not product:
            await self.ask(self.redis.set(self.key(product_id), NOTHING, ex=NOTHING_SECONDS))
            return
        text = ProductOut.model_validate(product).model_dump_json()
        life = LIFE_SECONDS + random.randrange(60)  # 0 to 59 extra seconds, so that keys do not all end together
        await self.ask(self.redis.set(self.key(product_id), text, ex=life))

    async def delete(self, product_id: UUID) -> None:
        await self.ask(self.redis.delete(self.key(product_id)))
