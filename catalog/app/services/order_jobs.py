import asyncio
import json
import logging
from datetime import UTC, datetime

import httpx
from aiokafka import AIOKafkaProducer
from aiokafka.errors import KafkaError
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.db.database import SessionLocal
from app.db.models import Order, Product
from app.services import product_mapper
from app.services.product_cache import ProductCache

log = logging.getLogger("uvicorn.error")
GAVE_UP = ("FAILED", "EXPIRED", "CANCELLED")  # the payment will never be paid


def utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


async def finish(order_id, status: str, reason: str | None, cache: ProductCache) -> None:
    """Moves a RESERVED order to CONFIRMED or CANCELLED. A cancel gives the stock back."""
    async with SessionLocal() as db, db.begin():
        order = await db.get(Order, order_id, with_for_update=True)
        if order.status != "RESERVED":
            return  # somebody finished this order first: do nothing twice
        order.status, order.reason = status, reason  # sent_at stays NULL, so the relay will send the event
        if status == "CANCELLED":
            product = await db.get(Product, order.product_id, with_for_update=True,
                                   options=[selectinload(Product.category)])
            product.stock += order.quantity
            await cache.save(product.id, product_mapper.to_dict(product))
    log.info("Order %s is %s", order_id, status)


async def check_orders(http: httpx.AsyncClient, cache: ProductCache) -> None:
    """Asks the payment service about every order that still waits."""
    async with SessionLocal() as db:
        waiting = (await db.scalars(select(Order).where(Order.status == "RESERVED"))).all()
    for order in waiting:
        state = await payment_state(http, order.payment_id) if order.payment_id else None
        if state == "PAID":
            await finish(order.id, "CONFIRMED", None, cache)
        elif state in GAVE_UP:
            await finish(order.id, "CANCELLED", f"Payment {state.lower()}", cache)
        elif order.reserved_until < utc_now() and (state or not order.payment_id):
            await finish(order.id, "CANCELLED", "No payment in time", cache)  # never when we could not ask


async def payment_state(http: httpx.AsyncClient, payment_id: str) -> str | None:
    """PAID, PENDING, FAILED and so on. None when the payment service did not answer."""
    try:
        answer = await http.get(f"{settings.payment_service_url}/api/v1/payments/internal/{payment_id}",
                                headers={"X-Service-Key": settings.service_key})
        answer.raise_for_status()
        return answer.json()["status"]
    except httpx.HTTPError as error:
        log.warning("Could not ask about payment %s: %r", payment_id, error)
        return None


def event_of(order: Order) -> bytes:
    """The order event for the notification service. The same order and status always get the same event id."""
    return json.dumps({"event_id": f"{order.id}:{order.status}", "type": f"order.{order.status.lower()}",
                       "order_id": str(order.id), "user_id": order.user_id, "email": order.email, "title": order.title,
                       "quantity": order.quantity, "amount": order.amount, "reason": order.reason}).encode()


async def send_finished_orders(producer: AIOKafkaProducer) -> int:
    """The relay: the order row is the outbox. Up to 10 finished orders that are not sent yet."""
    async with SessionLocal() as db, db.begin():
        orders = (await db.scalars(
            select(Order).where(Order.status != "RESERVED", Order.sent_at.is_(None))
            .order_by(Order.created_at).limit(10).with_for_update(skip_locked=True))).all()
        for order in orders:
            await producer.send_and_wait("orders", key=str(order.id).encode(), value=event_of(order))
            order.sent_at = utc_now()
    return len(orders)


async def run_checker(app) -> None:
    """Every 5 seconds: ask about the waiting orders."""
    while True:
        try:
            await check_orders(app.state.http, ProductCache(app.state.redis))
        except Exception:
            log.exception("The order checker failed. It tries again in 5 seconds.")
        await asyncio.sleep(5)


async def run_relay() -> None:
    """Every second: send the events of finished orders. When Kafka is down, the events wait in MySQL."""
    producer = None
    try:
        while True:
            try:
                if producer is None:
                    producer = AIOKafkaProducer(bootstrap_servers=settings.kafka_servers, acks="all",
                                                enable_idempotence=True)
                    await producer.start()
                await send_finished_orders(producer)
            except KafkaError as error:
                log.warning("Kafka is not there (%r). The order events wait in MySQL.", error)
                try:
                    await asyncio.wait_for(producer.stop(), 3)
                except Exception:
                    pass
                producer = None
            except Exception:
                log.exception("The relay failed. It tries again in 1 second.")
            await asyncio.sleep(1)
    finally:  # the catalog is stopping: close the Kafka client politely
        if producer is not None:
            await asyncio.wait_for(producer.stop(), 3)
