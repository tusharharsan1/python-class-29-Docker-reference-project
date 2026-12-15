from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.repositories.product_repository import ProductRepository
from app.schemas.meaning import MeaningHit
from app.schemas.search import SearchPage, SearchRequest
from app.services.meaning_search import MeaningSearchService, get_meaning_service
from app.services.rate_limiter import limit_searches
from app.services.search_service import SearchService

router = APIRouter(prefix="/products/search", tags=["search"])


def get_search_service(db: AsyncSession = Depends(get_db)) -> SearchService:
    return SearchService(ProductRepository(db))


@router.post("", response_model=SearchPage)
async def search(request: SearchRequest, service: SearchService = Depends(get_search_service)):
    return await service.search(request)


@router.get("", response_model=SearchPage)
async def search_by_address(request: Annotated[SearchRequest, Query()],
                            service: SearchService = Depends(get_search_service)):
    return await service.search(request)


@router.get("/meaning", response_model=list[MeaningHit], dependencies=[Depends(limit_searches)])
async def meaning(query: str, service: MeaningSearchService = Depends(get_meaning_service)):
    return await service.search(query, 5)
