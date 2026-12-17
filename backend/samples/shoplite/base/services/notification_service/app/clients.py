import httpx

from .config import PAYMENT_SERVICE_URL


async def fetch_payment(payment_id: int) -> dict:
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{PAYMENT_SERVICE_URL}/payments/{payment_id}")
        resp.raise_for_status()
        return resp.json()
