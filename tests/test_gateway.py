import httpx
import pytest

from app.main import app
from app.pool import Pool
from app.routes import service_for

A, B = "http://copy-a", "http://copy-b"


def test_a_route_matches_whole_parts_of_the_path():
    assert service_for("/api/v1/orders") == "catalog"
    assert service_for("/api/v1/orders/7") == "catalog"
    assert service_for("/api/v1/ordersX") is None
    assert service_for("/api/v1/users/me") == "users"
    assert service_for("/api/v1/payments/internal/1") is None  # never public


def gateway(answer, ready=(A, B)):
    """The gateway app with pretend copies: answer(request) plays every copy."""
    sent = []

    def copies(request):
        sent.append(request)
        return answer(request)
    app.state.http = httpx.AsyncClient(transport=httpx.MockTransport(copies))
    catalog = Pool("catalog", [A, B])
    catalog.set_ready(list(ready))
    app.state.pools = {"catalog": catalog, "users": Pool("users", [])}
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test"), sent


async def test_two_copies_take_turns():
    client, _ = gateway(lambda r: httpx.Response(200, json={"ok": True}))
    served = [(await client.get("/api/v1/products")).headers["X-Served-By"] for _ in range(4)]
    assert served == [A, B, A, B]


async def test_no_route_is_the_gateway_404_and_no_copy_is_called():
    client, sent = gateway(lambda r: httpx.Response(200))
    answer = await client.get("/api/v2/products")
    assert answer.status_code == 404 and answer.json()["error"]["message"] == "No route for /api/v2/products"
    assert sent == []


async def test_no_ready_copy_is_503():
    client, _ = gateway(lambda r: httpx.Response(200), ready=())
    assert (await client.get("/api/v1/products")).status_code == 503


async def test_a_refused_copy_is_marked_down_and_the_other_copy_answers():
    def answer(request):
        if request.url.host == "copy-b":
            raise httpx.ConnectError("refused", request=request)
        return httpx.Response(200, json={"ok": True})
    client, _ = gateway(answer, ready=(B, A))
    response = await client.get("/api/v1/products")
    assert response.status_code == 200 and response.headers["X-Served-By"] == A
    assert app.state.pools["catalog"].ready == [A]


async def test_a_timeout_is_504_and_the_request_is_sent_once():
    def answer(request):
        raise httpx.ReadTimeout("slow", request=request)
    client, sent = gateway(answer)
    response = await client.post("/api/v1/orders", json={"product_id": "x", "quantity": 1})
    assert response.status_code == 504 and len(sent) == 1  # it may have arrived: an order is never sent twice


async def test_the_copy_gets_the_path_query_body_token_and_request_id_but_not_our_host():
    client, sent = gateway(lambda r: httpx.Response(201, json={"id": "o1"}))
    await client.post("/api/v1/orders?x=1", json={"quantity": 1},
                      headers={"Authorization": "Bearer t", "X-Request-ID": "ab12cd34"})
    request = sent[0]
    assert str(request.url) == f"{A}/api/v1/orders?x=1"
    assert request.headers["authorization"] == "Bearer t" and request.headers["x-request-id"] == "ab12cd34"
    assert request.headers["host"] == "copy-a" and request.content == b'{"quantity":1}'


async def test_a_copy_that_comes_back_joins_again():
    pool = Pool("catalog", [A, B])
    up = {A: True, B: False}
    checks = httpx.AsyncClient(transport=httpx.MockTransport(
        lambda r: httpx.Response(200 if up[f"http://{r.url.host}"] else 503)))
    await pool.check(checks)
    assert pool.ready == [A]
    up[B] = True
    await pool.check(checks)
    assert pool.ready == [A, B]

