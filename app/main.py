import asyncio
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

from app.core.config import settings
from app.core.observe import REQUEST_ID, log, request_id_middleware, setup_logs, setup_tracing
from app.pool import Pool
from app.routes import COPIES, service_for

SKIP = {"host", "content-length", "connection", "keep-alive", "transfer-encoding", "content-encoding"}  # httpx sets these again


async def keep_checking(pools: dict[str, Pool], http: httpx.AsyncClient) -> None:
    while True:
        await asyncio.sleep(settings.check_seconds)
        for pool in pools.values():
            await pool.check(http)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http = httpx.AsyncClient(timeout=settings.timeout_seconds)  # one client for every copy
    checks = httpx.AsyncClient()
    HTTPXClientInstrumentor.uninstrument_client(checks)  # health checks are not customer requests: no traces for them
    app.state.pools = {name: Pool(name, addresses) for name, addresses in COPIES.items()}
    for pool in app.state.pools.values():
        await pool.check(checks)  # know who is ready before the first customer comes
    checker = asyncio.create_task(keep_checking(app.state.pools, checks))
    yield
    checker.cancel()
    await checks.aclose()
    await app.state.http.aclose()


setup_logs("gateway")
app = FastAPI(title="ShopNest gateway", lifespan=lifespan)
app.middleware("http")(request_id_middleware)
setup_tracing(app, "gateway", settings.send_traces)


def error(code: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=code, content={"error": {"code": code, "message": message}})


@app.get("/gateway/pools", summary="Which copies are ready right now")
async def pools(request: Request):
    return {name: pool.ready for name, pool in request.app.state.pools.items()}


@app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def forward(request: Request):
    service = service_for(request.url.path)
    if service is None:
        return error(404, f"No route for {request.url.path}")
    pool = request.app.state.pools[service]
    copy = pool.pick()
    if copy is None:
        return error(503, f"No ready copy of {service}")
    headers = {name: value for name, value in request.headers.items() if name.lower() not in SKIP}
    headers["x-request-id"] = REQUEST_ID.get()  # the id travels with the request (Starlette gives header names in small letters)
    try:
        answer = await request.app.state.http.request(request.method, copy + request.url.path,
                                                     params=request.query_params, headers=headers,
                                                     content=await request.body())
    except httpx.ConnectError:  # the copy refused: the request never arrived, so another copy may take it
        log.warning("%s refused the connection. Marked down, trying another copy.", copy)
        pool.mark_down(copy)
        return await forward(request)
    except httpx.TimeoutException:  # it may have arrived: we never send it twice
        return error(504, f"{service} did not answer in {settings.timeout_seconds:g} seconds")
    except httpx.HTTPError as problem:  # the copy broke while it had our request: maybe it did the work, maybe not
        log.warning("%s broke during the request: %r", copy, problem)
        return error(502, f"{service} gave no proper answer")
    out = {name: value for name, value in answer.headers.items() if name.lower() not in SKIP}
    out["X-Served-By"] = copy
    return Response(answer.content, status_code=answer.status_code, headers=out)
