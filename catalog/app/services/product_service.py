from uuid import UUID

from app.core.errors import ProductNotFoundError
from app.db.models import Product
from app.schemas.product import ProductCreate, ProductQuery, ProductUpdate
from app.services import product_mapper


class ProductService:
    def __init__(self, repo, categories, cache):
        self.repo = repo
        self.categories = categories
        self.cache = cache

    async def get_by_id(self, product_id: UUID) -> dict:
        saved = await self.cache.get(product_id)
        if saved == {}:  # we asked before, and there is no such product
            raise ProductNotFoundError(f"Product {product_id} not found")
        if saved is not None:  # a hit: MySQL is not asked at all
            return saved
        product = await self.repo.get_by_id(product_id)  # a miss: ask MySQL
        if product is None:
            await self.cache.save(product_id, {})  # keep the empty answer too
            raise ProductNotFoundError(f"Product {product_id} not found")
        answer = product_mapper.to_dict(product)
        await self.cache.save(product_id, answer)  # and keep a copy for the next one
        return answer

    async def list_products(self, query: ProductQuery) -> list[dict]:
        products = await self.repo.search(query)
        return [product_mapper.to_dict(p) for p in products]

    async def create(self, data: ProductCreate) -> dict:
        category = None
        if data.category:
            category = await self.categories.get_or_create(data.category)
        product = Product(title=data.title, price=data.price, stock=data.stock, category=category)
        await self.repo.add(product)
        return product_mapper.to_dict(product)

    async def update(self, product_id: UUID, change: ProductUpdate) -> dict:
        product = await self.repo.get_by_id(product_id)
        if product is None:
            raise ProductNotFoundError(f"Product {product_id} not found")
        for name, value in change.model_dump(exclude_none=True).items():
            setattr(product, name, value)
        await self.repo.add(product)
        await self.cache.delete(product_id)  # after the save: the next read makes a fresh copy
        return product_mapper.to_dict(product)
