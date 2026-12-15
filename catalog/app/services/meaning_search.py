import json
import math

import httpx
from fastapi import Depends, Request
from prometheus_client import Counter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.observe import log  # our lines carry the id of the request
from app.db.database import get_db
from app.db.models import Product, State
from app.repositories.product_repository import ProductRepository
from app.schemas.search import SearchRequest
from app.services.embedding_client import EmbeddingClient
from app.services.query_vector_store import QueryVectorStore
from app.services.search_service import SearchService

FALLBACKS = Counter("search_fallback", "Meaning searches that used the plain search instead")


class MeaningSearchService:
    def __init__(self, session: AsyncSession, embedder: EmbeddingClient, plain: SearchService,
                 store: QueryVectorStore):
        self.session = session
        self.embedder = embedder
        self.plain = plain
        self.store = store

    async def search(self, text: str, k: int) -> list[dict]:
        """The numbers of the sentence against the saved numbers of every product. The closest k come back."""
        try:
            query = await self.numbers_of(text)
        except httpx.HTTPError as error:
            # The numbers service is down or slow. The customer still gets an answer, from the plain search.
            log.warning("Meaning search failed (%s). Using the plain search.", error)
            FALLBACKS.inc()
            page = await self.plain.search(SearchRequest(query=text, size=k))
            return [{"title": item["title"], "score": None} for item in page["items"]]
        stmt = select(Product).where(Product.state == State.ACTIVE, Product.embedding.is_not(None))
        hits = [{"title": product.title, "score": round(cosine(query, json.loads(product.embedding)), 2)}
                for product in await self.session.scalars(stmt)]
        hits.sort(key=lambda hit: hit["score"], reverse=True)
        return hits[:k]

    async def numbers_of(self, text: str) -> list[float]:
        saved = await self.store.get(text)
        if saved:
            return saved
        async with self.store.one_at_a_time(text):
            saved = await self.store.get(text)  # look again: the one before us may have saved it
            if saved:
                return saved
            log.info("Asking Gemini for the numbers of: %s", text)
            numbers = (await self.embedder.embed([text], "RETRIEVAL_QUERY"))[0]
            await self.store.save(text, numbers)  # only after Gemini answered, so a failure is never saved
            return numbers


def get_meaning_service(request: Request, db: AsyncSession = Depends(get_db)) -> MeaningSearchService:
    return MeaningSearchService(db, request.app.state.embedder, SearchService(ProductRepository(db)),
                                QueryVectorStore(request.app.state.redis))


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    length_a = math.sqrt(sum(x * x for x in a))
    length_b = math.sqrt(sum(y * y for y in b))
    return dot / (length_a * length_b)
