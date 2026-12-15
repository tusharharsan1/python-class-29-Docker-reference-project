import enum
import uuid
from decimal import Decimal

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Numeric, String, Text, Uuid
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.core.ids import new_id


class State(enum.Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


class Base(DeclarativeBase):
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_id)
    state: Mapped[State] = mapped_column(default=State.ACTIVE)


class Category(Base):
    __tablename__ = "category"

    name: Mapped[str] = mapped_column(String(100))
    products: Mapped[list["Product"]] = relationship(back_populates="category")


class Product(Base):
    __tablename__ = "product"

    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    price: Mapped[Decimal] = mapped_column(Numeric(19, 2), index=True)
    stock: Mapped[int]
    image_url: Mapped[str | None] = mapped_column(String(500))
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("category.id"))
    category: Mapped[Category | None] = relationship(back_populates="products")
    embedding: Mapped[str | None] = mapped_column(Text)


class Order(Base):
    __tablename__ = "orders"  # "order" is a word of SQL, so the table has another name

    user_id: Mapped[str] = mapped_column(String(64))  # the "sub" of the login token
    email: Mapped[str] = mapped_column(String(255))  # where the emails of this order go: asked at order time
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("product.id"))
    title: Mapped[str] = mapped_column(String(200))  # what she bought, as it was named then: the invoice shows this
    quantity: Mapped[int]
    amount: Mapped[int] = mapped_column(BigInteger)  # in paise, like the payment service
    status: Mapped[str] = mapped_column(String(20))  # RESERVED, then CONFIRMED or CANCELLED
    reason: Mapped[str | None] = mapped_column(String(200))  # why it was cancelled
    payment_id: Mapped[str | None] = mapped_column(String(36))
    payment_url: Mapped[str | None] = mapped_column(String(2000))
    reserved_until: Mapped[datetime] = mapped_column(DateTime)  # the stock is held for her until this time
    created_at: Mapped[datetime] = mapped_column(DateTime)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, index=True)  # NULL: the relay has not sent the event yet
