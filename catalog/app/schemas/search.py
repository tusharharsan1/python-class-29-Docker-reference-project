from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.product import ProductOut


class SearchRequest(BaseModel):
    query: str | None = None
    max_price: Decimal | None = None
    page: int = Field(default=0, ge=0)
    size: int = Field(default=20, ge=1, le=50)
    sort_by: Literal["title", "price", "stock"] = "title"


class SearchPage(BaseModel):
    items: list[ProductOut]
    page: int
    size: int
    total: int
    total_pages: int
