import math

from app.repositories.product_repository import ProductRepository
from app.schemas.search import SearchRequest
from app.services import product_mapper


class SearchService:
    def __init__(self, repo: ProductRepository):
        self.repo = repo

    async def search(self, request: SearchRequest) -> dict:
        text = (request.query or "").strip()
        word = f"%{text}%" if text else None
        page, size = request.page, request.size
        products, total = await self.repo.search_text(word, request.max_price, page, size, request.sort_by)
        return {
            "items": [product_mapper.to_dict(product) for product in products],
            "page": page, "size": size, "total": total, "total_pages": math.ceil(total / size),
        }
