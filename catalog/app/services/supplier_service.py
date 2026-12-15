import logging

import httpx

from app.core.errors import SupplierError
from app.schemas.supplier import SupplierProduct

logger = logging.getLogger(__name__)


class SupplierService:
    def __init__(self, base_url: str):
        self.base_url = base_url

    async def get_by_id(self, product_id: int) -> dict | None:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{self.base_url}/products/{product_id}")
            if response.status_code == 404:
                return None
            response.raise_for_status()
            item = SupplierProduct.model_validate(response.json())
            return item.model_dump()
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Supplier call failed for product %s: %r", product_id, exc)
            raise SupplierError("The supplier is not available right now") from exc
