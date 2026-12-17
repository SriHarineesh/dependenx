import httpx

from .config import ORDER_SERVICE_URL


async def fetch_order(order_id: int) -> dict:
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{ORDER_SERVICE_URL}/orders/{order_id}")
        resp.raise_for_status()
        return resp.json()
