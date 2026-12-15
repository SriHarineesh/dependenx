import httpx

from .config import INVENTORY_SERVICE_URL, USER_SERVICE_URL


async def fetch_user(user_id: int) -> dict:
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{USER_SERVICE_URL}/users/{user_id}")
        resp.raise_for_status()
        return resp.json()


async def reserve_stock(sku: str, quantity: int) -> dict:
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{INVENTORY_SERVICE_URL}/inventory/reserve",
            json={"sku": sku, "quantity": quantity},
        )
        resp.raise_for_status()
        return resp.json()
