from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class OrderIn(BaseModel):
    product_id: UUID
    quantity: int = Field(ge=1, le=10)


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    quantity: int
    amount: int
    status: str
    reason: str | None
    payment_url: str | None
