from decimal import Decimal

from pydantic import BaseModel, Field

from app.schemas.product import Dimensions


class SupplierProduct(BaseModel):
    id: int
    title: str
    description: str
    category: str
    price: Decimal
    stock: int
    image_url: str = Field(alias="thumbnail")
    discount_percentage: float = Field(alias="discountPercentage")
    dimensions: Dimensions | None = None
