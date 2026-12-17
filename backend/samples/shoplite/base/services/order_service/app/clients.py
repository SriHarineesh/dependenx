import httpx

from .config import PAYMENT_SERVICE_URL, USER_SERVICE_URL


async def fetch_user(user_id: int) -> dict:
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{USER_SERVICE_URL}/users/{user_id}")
        resp.raise_for_status()
        return resp.json()


async def charge(order_id: int, user_id: int, amount: float) -> dict:
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{PAYMENT_SERVICE_URL}/payments",
            json={"order_id": order_id, "user_id": user_id, "amount": amount},
        )
        resp.raise_for_status()
        return resp.json()
