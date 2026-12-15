"""The route table: the start of a path, and the service that owns it."""
from app.core.config import settings

ROUTES = {
    "/api/v1/products": "catalog",
    "/api/v1/orders": "catalog",
    "/api/v1/auth": "users",
    "/api/v1/users": "users",
}  # no payments: only our own services and Stripe talk to the payment service

COPIES = {
    "catalog": settings.catalog_copies.split(","),
    "users": settings.users_copies.split(","),
}


def service_for(path: str) -> str | None:
    """The service whose start matches whole parts of the path: /api/v1/orders/7 is orders, /api/v1/ordersX is nobody."""
    for start, service in ROUTES.items():
        if path == start or path.startswith(start + "/"):
            return service
    return None
