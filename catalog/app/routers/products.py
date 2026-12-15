from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import current_user, require_admin
from app.db.database import get_db
from app.repositories.category_repository import CategoryRepository
from app.repositories.product_repository import ProductRepository
from app.schemas.product import PitchOut, ProductCreate, ProductOut, ProductQuery, ProductUpdate
from app.services.ai_service import AiService, fallback_pitch
from app.services.product_cache import ProductCache
from app.services.product_service import ProductService

router = APIRouter(prefix="/products", tags=["products"])


def get_ai_service(request: Request) -> AiService:
    return request.app.state.ai


def get_product_service(request: Request, db: AsyncSession = Depends(get_db)) -> ProductService:
    cache = ProductCache(request.app.state.redis)
    return ProductService(ProductRepository(db), CategoryRepository(db), cache)


@router.get("/{product_id}", response_model=ProductOut, summary="Get one product")
async def get_product(
    product_id: UUID,
    service: ProductService = Depends(get_product_service),
):
    return await service.get_by_id(product_id)


@router.get("", response_model=list[ProductOut], summary="List products, one page at a time")
async def list_products(
    query: Annotated[ProductQuery, Query()],
    service: ProductService = Depends(get_product_service),
):
    return await service.list_products(query)


@router.post("", response_model=ProductOut, status_code=201, summary="Create a product",
             dependencies=[Depends(require_admin)])
async def create_product(
    product: ProductCreate,
    service: ProductService = Depends(get_product_service),
):
    return await service.create(product)


@router.patch("/{product_id}", response_model=ProductOut, summary="Change a product",
              dependencies=[Depends(require_admin)])
async def update_product(
    product_id: UUID,
    change: ProductUpdate,
    service: ProductService = Depends(get_product_service),
):
    return await service.update(product_id, change)


@router.get("/{product_id}/pitch", response_model=PitchOut, summary="A short AI-written notification",
            dependencies=[Depends(current_user)])
async def get_pitch(
    product_id: UUID,
    db: AsyncSession = Depends(get_db),
    service: ProductService = Depends(get_product_service),
    ai: AiService = Depends(get_ai_service),
):
    product = await service.get_by_id(product_id)
    await db.close()  # give the database connection back before we wait for Groq
    notification = await ai.make_pitch(product)
    source = "ai"
    if notification is None:  # Groq did not help: say so, do not pretend
        notification, source = fallback_pitch(product), "fallback"
    return {"product_id": product_id, "notification": notification, "source": source}
