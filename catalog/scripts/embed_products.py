"""Makes the numbers for every product, once, ahead of time. Run it with: python -m scripts.embed_products"""
import asyncio
import json
import logging

import httpx
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.db.database import SessionLocal, engine
from app.db.models import Product, State
from app.services.embedding_client import EmbeddingClient

log = logging.getLogger("embed")
WAIT_SECONDS = 62


def text_of(product: Product) -> str:
    category = f" Category: {product.category.name}" if product.category else ""
    return f"{product.title}. {product.description}{category}"


async def embed_with_retry(client: EmbeddingClient, texts: list[str]) -> list[list[float]]:
    # The free key allows 100 texts a minute. When the numbers service says "too many requests", we wait and try again.
    for attempt in range(1, 4):
        try:
            return await client.embed(texts, "RETRIEVAL_DOCUMENT")
        except httpx.HTTPStatusError as error:
            if error.response.status_code != 429 or attempt == 3:
                raise
            log.info("Too many requests. Waiting %s seconds, then trying again.", WAIT_SECONDS)
            await asyncio.sleep(WAIT_SECONDS)


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    engine.echo = False
    client = EmbeddingClient(settings.gemini_api_key)
    async with SessionLocal() as session:
        stmt = select(Product).options(selectinload(Product.category)).where(Product.state == State.ACTIVE)
        products = list(await session.scalars(stmt))
        for start in range(0, len(products), 100):
            batch = products[start:start + 100]
            numbers = await embed_with_retry(client, [text_of(product) for product in batch])
            for product, vector in zip(batch, numbers):
                product.embedding = json.dumps(vector)
            await session.commit()
            log.info("Saved the numbers for %s products", start + len(batch))
    await client.close()
    log.info("Made the numbers for %s products", len(products))


if __name__ == "__main__":
    asyncio.run(main())
