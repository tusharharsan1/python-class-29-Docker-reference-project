from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Product, State
from app.schemas.product import ProductQuery


class ProductRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, product_id: UUID) -> Product | None:
        return await self.session.get(Product, product_id, options=[selectinload(Product.category)])

    async def search(self, query: ProductQuery) -> list[Product]:
        stmt = select(Product).options(selectinload(Product.category))
        if query.keyword:
            stmt = stmt.where(Product.title.ilike(f"%{query.keyword}%"))
        if query.min_price is not None:
            stmt = stmt.where(Product.price >= query.min_price)
        if query.max_price is not None:
            stmt = stmt.where(Product.price <= query.max_price)
        column = getattr(Product, query.sort_by)
        if query.order == "desc":
            column = column.desc()
        stmt = stmt.order_by(column, Product.id).limit(query.size).offset(query.page * query.size)
        result = await self.session.scalars(stmt)
        return list(result)

    async def search_text(self, word: str | None, max_price: Decimal | None,
                          page: int, size: int, sort_by: str) -> tuple[list[Product], int]:
        conditions = [Product.state == State.ACTIVE]
        if word:
            conditions.append(or_(Product.title.like(word), Product.description.like(word)))
        if max_price is not None:
            conditions.append(Product.price <= max_price)
        stmt = (select(Product).options(selectinload(Product.category)).where(*conditions)
                .order_by(getattr(Product, sort_by), Product.id).limit(size).offset(page * size))
        products = list(await self.session.scalars(stmt))
        total = await self.session.scalar(select(func.count()).select_from(Product).where(*conditions))
        return products, total

    async def add(self, product: Product) -> Product:
        self.session.add(product)
        await self.session.commit()
        return product
