import asyncio
from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from redis.asyncio import from_url
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import AppError
from app.core.handlers import handle_app_error
from app.core.observe import REQUEST_ID, request_id_middleware, setup_logs, setup_tracing
from app.db.database import engine, get_db
from app.routers import orders, products, search
from app.services.ai_service import AiService
from app.services.embedding_client import EmbeddingClient
from app.services.order_jobs import run_checker, run_relay


async def pass_request_id(request: httpx.Request) -> None:
    request.headers["X-Request-ID"] = REQUEST_ID.get()  # the next service sees the same id


@asynccontextmanager
async def lifespan(app: FastAPI):
    # one client for Groq, made once, closed once. It has its own time limits.
    groq_http = httpx.AsyncClient(timeout=httpx.Timeout(4.0, connect=1.0))
    app.state.ai = AiService(groq_http, settings.groq_api_key, settings.groq_url)
    app.state.embedder = EmbeddingClient(settings.gemini_api_key)
    # one client for Redis, made once. decode_responses: Redis gives us text, not bytes.
    app.state.redis = from_url(settings.redis_url, decode_responses=True,
                               socket_timeout=settings.redis_timeout_seconds,
                               socket_connect_timeout=settings.redis_timeout_seconds)
    # one client for the user service and the payment service, and the two order jobs that run next to the web part
    app.state.http = httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=1.0), event_hooks={"request": [pass_request_id]})
    jobs = [asyncio.create_task(run_checker(app)), asyncio.create_task(run_relay())]
    yield
    for job in jobs:
        job.cancel()
    await asyncio.gather(*jobs, return_exceptions=True)  # wait until the relay has closed its Kafka client
    await app.state.http.aclose()
    await groq_http.aclose()
    await app.state.embedder.close()
    await app.state.redis.aclose()
    await engine.dispose()


setup_logs("catalog")
app = FastAPI(lifespan=lifespan)
app.middleware("http")(request_id_middleware)
setup_tracing(app, "catalog", settings.send_traces)
app.include_router(search.router, prefix="/api/v1")
app.include_router(products.router, prefix="/api/v1")
app.include_router(orders.router, prefix="/api/v1")
app.add_exception_handler(AppError, handle_app_error)


@app.get("/metrics", include_in_schema=False)
async def metrics():
    """The numbers of this copy, as text, for Prometheus. The gateway has no route to it."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/health")
async def health(request: Request, db: AsyncSession = Depends(get_db)):
    await db.execute(text("SELECT 1"))
    try:
        await request.app.state.redis.ping()
        redis = "up"
    except RedisError:
        redis = "down"  # only a word: the shop works without Redis, so the status stays ok
    friends = {"groq": request.app.state.ai.breaker.state}
    return {"status": "ok", "supplier": settings.supplier_base_url, "database": "up",
            "redis": redis, "breakers": friends}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", reload=True)
