from datetime import timedelta
from typing import Annotated
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.errors import (AuthServiceError, OrderNotFoundError, OutOfStockError, PaymentServiceError,
                             ProductNotFoundError)
from app.core.security import current_user
from app.db.database import get_db
from app.db.models import Order, Product
from app.schemas.order import OrderIn, OrderOut
from app.services import product_mapper
from app.services.order_jobs import finish, utc_now
from app.services.product_cache import ProductCache

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("", response_model=OrderOut, status_code=201, summary="Order a product and get the payment link")
async def place_order(body: OrderIn, request: Request, authorization: Annotated[str, Header()],
                      user: dict = Depends(current_user), db: AsyncSession = Depends(get_db)):
    cache = ProductCache(request.app.state.redis)
    # 0. Where do her emails go? We ask the user service with her own token, before we touch the stock.
    try:
        me = await request.app.state.http.get(f"{settings.user_service_url}/api/v1/users/me",
                                             headers={"Authorization": authorization})
        me.raise_for_status()
    except httpx.HTTPError as error:
        raise AuthServiceError("We could not reach your account right now. Please try again.") from error

    # 1. One short transaction: lock the product row, take the stock, save the order, refresh the copy in Redis.
    async with db.begin():
        product = await db.get(Product, body.product_id, with_for_update=True,
                               options=[selectinload(Product.category)])
        if product is None:
            raise ProductNotFoundError(f"Product {body.product_id} not found")
        if product.stock < body.quantity:
            raise OutOfStockError(f"Only {product.stock} left of {product.title}")
        product.stock -= body.quantity
        order = Order(user_id=user["sub"], email=me.json()["email"], product_id=product.id, title=product.title, quantity=body.quantity,
                      amount=int(product.price * 100) * body.quantity, status="RESERVED",
                      created_at=utc_now(), reserved_until=utc_now() + timedelta(minutes=settings.hold_minutes))
        db.add(order)
        await cache.save(product.id, product_mapper.to_dict(product))  # the row is still locked: Redis follows MySQL in order

    # 2. Ask the payment service for a link, with Asha's own token. The order id is the idempotency key.
    try:
        answer = await request.app.state.http.post(
            f"{settings.payment_service_url}/api/v1/payments",
            headers={"Authorization": authorization, "Idempotency-Key": str(order.id)},
            json={"order_ref": str(order.id), "amount": order.amount, "description": f"{order.quantity} x {order.title}",
                  "gateway": "STRIPE"})
        answer.raise_for_status()
    except httpx.HTTPError as error:
        await finish(order.id, "CANCELLED", "The payment service did not answer", cache)  # the stock goes back
        raise PaymentServiceError("Payments are not working right now. Please try again.") from error

    payment = answer.json()
    order.payment_id, order.payment_url = payment["id"], payment["payment_url"]
    await db.commit()
    return order


@router.get("/{order_id}", response_model=OrderOut, summary="See one of your orders")
async def get_order(order_id: UUID, user: dict = Depends(current_user), db: AsyncSession = Depends(get_db)):
    order = await db.get(Order, order_id)
    if order is None or order.user_id != user["sub"]:
        raise OrderNotFoundError(f"Order {order_id} not found")
    return order
